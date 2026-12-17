"""谐振腔核心（纯 Python，无第三方依赖）。

由 laser.py 拆分而来：ABCD 矩阵工具与 Cavity 线性谐振腔模型。
配套视图见 cavityGUI.py；增益/纵模/放大部分见 gain.py。

内容：
- ABCD 矩阵：mat_mul / mat_gap / mat_lens / mat_mirror，元件折叠 _fold
- 复 q 参数变换 _apply_q 与光斑半径 beam_w
- Cavity：往返矩阵、稳定性判据、自洽高斯模、单程光斑包络、
  两镜光斑、等效空腔（antiABCD 修正版）、等效共焦腔、
  g 参数（稳定性图）、远场发散角
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '谐振腔工作台：ABCD 矩阵/高斯模/稳定性图',
    'features': ['ABCD 往返矩阵与 g 参数稳定性', '高斯模包络与束腰演化', '经典预设腔型与参数扫描'],
}
import math

EPS = 1e-9
INF = float('inf')


# ---------------- ABCD 矩阵 ----------------

def mat_mul(m1, m2):
    return ((m1[0][0] * m2[0][0] + m1[0][1] * m2[1][0],
             m1[0][0] * m2[0][1] + m1[0][1] * m2[1][1]),
            (m1[1][0] * m2[0][0] + m1[1][1] * m2[1][0],
             m1[1][0] * m2[0][1] + m1[1][1] * m2[1][1]))


def mat_gap(d):
    return ((1.0, d), (0.0, 1.0))


def mat_lens(f):
    return ((1.0, 0.0), (-1.0 / f, 1.0))


def mat_mirror(R):
    c = 0.0 if R == INF or abs(R) > 1e15 else -2.0 / R
    return ((1.0, 0.0), (c, 1.0))


def _elem_mat(kind, val):
    if kind == 'gap':
        return mat_gap(val)
    if kind == 'lens':
        return mat_lens(val)
    if kind == 'mirror':
        return mat_mirror(val)
    if kind == 'matrix':
        return tuple(tuple(float(x) for x in row) for row in val)
    raise ValueError(f'未知元件类型：{kind}')


def _fold(seq):
    m = ((1.0, 0.0), (0.0, 1.0))
    for kind, val in seq:
        m = mat_mul(_elem_mat(kind, val), m)
    return m


def _apply_q(m, q):
    return (m[0][0] * q + m[0][1]) / (m[1][0] * q + m[1][1])


def _csqrt(x):
    return complex(x, 0) ** 0.5


def beam_w(q, lam):
    """由复 q 参数求光斑半径：1/q = 1/R - i λ/(π w²)。"""
    inv = 1 / q
    return math.sqrt(lam / (math.pi * max(-inv.imag, EPS)))


class Cavity:
    """线性谐振腔：元件序列，首尾须为反射镜。

    elements: [('mirror', R), ('gap', d), ('lens', f),
               ('matrix', [[A,B],[C,D]]), ..., ('mirror', R)]
    长度单位自洽（建议 mm），波长同单位；平面镜 R 用 inf。
    """

    def __init__(self, elements=None):
        self.elements = [self._norm(e) for e in elements] if elements else [
            ('mirror', 1000.0), ('gap', 300.0), ('mirror', 1000.0)]

    @staticmethod
    def _norm(e):
        kind, val = e[0], e[1]
        if kind == 'matrix':
            return (kind, tuple(tuple(float(x) for x in row) for row in val))
        return (kind, float(val))

    @property
    def length(self):
        return sum(v for k, v in self.elements if k == 'gap')

    def _check(self):
        if len(self.elements) < 2 or (self.elements[0][0] != 'mirror'
                                      or self.elements[-1][0] != 'mirror'):
            raise ValueError('谐振腔首尾必须为反射镜')

    def one_way(self):
        """镜1 → 镜2（不含两端镜）的传输矩阵。"""
        return _fold(self.elements[1:-1])

    def round_trip(self):
        """自镜1出发的往返矩阵 T = M1 · S_rev · M2 · S。"""
        self._check()
        mid = self.elements[1:-1]
        S = _fold(mid)
        S_rev = _fold(list(reversed(mid)))
        M1 = mat_mirror(self.elements[0][1])
        M2 = mat_mirror(self.elements[-1][1])
        return mat_mul(M1, mat_mul(S_rev, mat_mul(M2, S)))

    def stability(self):
        T = self.round_trip()
        return 0.5 * (T[0][0] + T[1][1])

    def is_stable(self):
        return abs(self.stability()) <= 1 + 1e-9

    def gaussian(self, lam):
        """自洽高斯模：返回 q（镜1处）、zR、w0、束腰位置（距镜1）。"""
        T = self.round_trip()
        A, B = T[0]
        C, D = T[1]
        if abs(C) < EPS:
            return None
        disc = (D - A) ** 2 + 4 * B * C
        sq = _csqrt(disc)
        roots = [(A - D + sq) / (2 * C), (A - D - sq) / (2 * C)]
        q = next((r for r in roots if r.imag > 0), None)
        if q is None:
            return None
        zR = q.imag
        w0 = math.sqrt(lam * zR / math.pi)
        return {'q': q, 'zR': zR, 'w0': w0, 'waist_at': -q.real}

    def beam_profile(self, lam, samples=200):
        """单程方向 (x, w) 采样列表；无自洽模返回 None。"""
        g = self.gaussian(lam)
        if g is None:
            return None
        q = g['q']
        pts = [(0.0, beam_w(q, lam))]
        x = 0.0
        items = self.elements[1:-1]
        ngap = max(sum(1 for k, _ in items if k == 'gap'), 1)
        per = max(samples // ngap, 2)
        for kind, val in items:
            if kind == 'gap':
                for i in range(1, per + 1):
                    z = val * i / per
                    pts.append((x + z, beam_w(q + z, lam)))
                x += val
                q = q + val
            else:
                q = _apply_q(_elem_mat(kind, val), q)
                pts.append((x, beam_w(q, lam)))
        return pts

    def mirror_spots(self, lam):
        """两镜处光斑半径 (w1, w2)。"""
        g = self.gaussian(lam)
        if g is None:
            return None
        q1 = g['q']
        q2 = _apply_q(self.one_way(), q1)
        return beam_w(q1, lam), beam_w(q2, lam)

    def equivalent(self):
        """由往返矩阵逆推等效两镜空腔（修正的 antiABCD）。

        返回 {'L', 'R1', 'R2'}；平面镜为 inf。临界/退化情形抛 ValueError。
        """
        T = self.round_trip()
        A, B = T[0]
        Cc, D = T[1]
        if abs(1 + A) < 1e-9:
            raise ValueError('共焦型退化腔（T≈-I），等效腔不唯一')
        L = B / (1 + A)
        if L <= 0:
            raise ValueError('等效腔长非正，无法逆推')
        if abs(1 - A) < 1e-9:
            R2 = INF
            R1 = INF if abs(1 - D) < 1e-9 else 2 * B / (1 - D)
        elif abs(A) < 1e-9:
            R2 = 2 * B
            if abs(D) < 1e-9:
                raise ValueError('D=0，等效前镜无法确定')
            R1 = -2 * B / D
        else:
            R2 = 2 * L / (1 - A)
            den = Cc * R2 + 2
            if abs(den) < 1e-9:
                R1 = INF
            else:
                R1 = 2 * (2 * L - R2) / den
        return {'L': L, 'R1': R1, 'R2': R2}

    def confocal_equiv(self, lam):
        """等效共焦腔参数：束腰为原点，两镜坐标 z1/z2，共焦参数 f=zR。

        返回 {'z1', 'z2', 'f', 'w0', 'L_conf'}；无自洽模返回 None。
        """
        g = self.gaussian(lam)
        if g is None:
            return None
        L = self.length
        return {'z1': -g['waist_at'], 'z2': L - g['waist_at'],
                'f': g['zR'], 'w0': g['w0'], 'L_conf': 2 * g['zR']}

    def g_parameters(self):
        """等效两镜腔的 g 参数 (g1, g2)，g_i = 1 - L/R_i。

        稳定判据 0 ≤ g1·g2 ≤ 1，且 m = (A+D)/2 = 2·g1·g2 - 1；
        平面镜 R=inf → g=1。退化腔（无法逆推等效腔）返回 None。
        """
        try:
            eq = self.equivalent()
        except ValueError:
            return None
        L, R1, R2 = eq['L'], eq['R1'], eq['R2']
        g1 = 1.0 if R1 == INF or abs(R1) > 1e15 else 1 - L / R1
        g2 = 1.0 if R2 == INF or abs(R2) > 1e15 else 1 - L / R2
        return g1, g2

    def divergence(self, lam):
        """远场发散半角 θ = λ/(π w0)（rad）；无自洽模返回 None。"""
        g = self.gaussian(lam)
        if g is None:
            return None
        return lam / (math.pi * g['w0'])


# ---------------- 自检 ----------------

def _self_test():
    n_ok = 0

    def ok(cond, msg):
        nonlocal n_ok
        print(f"[{'OK' if cond else 'FAIL'}] {msg}")
        if not cond:
            raise AssertionError(msg)
        n_ok += 1

    # 对称稳定腔
    cav = Cavity([('mirror', 1000.0), ('gap', 300.0), ('mirror', 1000.0)])
    g = cav.gaussian(1064e-6)
    zR_expect = math.sqrt(850.0 * 150.0)
    ok(abs(g['zR'] - zR_expect) < 1e-6,
       f"对称腔 zR = {g['zR']:.3f}（期望 {zR_expect:.3f}），束腰距镜1 "
       f"{g['waist_at']:.1f}（期望 150）")
    ok(cav.is_stable(), f'稳定性 m = {cav.stability():.3f}（期望 -0.02）')
    conf = Cavity([('mirror', 300.0), ('gap', 300.0), ('mirror', 300.0)])
    ok(conf.is_stable() and conf.gaussian(1e-3) is None,
       f'共焦腔临界稳定 m = {conf.stability():.3f}')

    # g 参数与稳定性图判据
    gp = cav.g_parameters()
    ok(gp is not None and abs(gp[0] - 0.7) < 1e-9
       and abs(gp[1] - 0.7) < 1e-9,
       f'g 参数 g1 = g2 = {gp[0]:.3f}（期望 0.7），'
       f'g1·g2 = {gp[0] * gp[1]:.3f}')
    ok(abs((cav.stability() + 1) / 2 - gp[0] * gp[1]) < 1e-9,
       'm = 2·g1·g2 − 1 与往返矩阵一致')
    ok(conf.g_parameters() is None, '共焦退化腔 g 参数返回 None（不崩溃）')
    th = cav.divergence(1064e-6)
    ok(th is not None and abs(th - 1064e-6 / (math.pi * g['w0'])) < 1e-15,
       f'远场发散半角 θ = {th * 1e3:.4f} mrad')

    # 等效腔逆推：往返矩阵应复现
    eq = cav.equivalent()
    cav2 = Cavity([('mirror', eq['R1']), ('gap', eq['L']),
                   ('mirror', eq['R2'])])
    T1, T2 = cav.round_trip(), cav2.round_trip()
    ok(all(abs(T1[i][j] - T2[i][j]) < 1e-6 for i in range(2)
           for j in range(2)),
       f"等效腔 L={eq['L']:.1f}, R1={eq['R1']:.1f}, R2={eq['R2']:.1f} "
       '往返矩阵一致')
    ce = cav.confocal_equiv(1064e-6)
    ok(abs(ce['z1'] + 150) < 1e-6 and abs(ce['z2'] - 150) < 1e-6,
       f"等效共焦参数 f = {ce['f']:.1f}，镜坐标 {ce['z1']:.0f}/"
       f"{ce['z2']:.0f}")
    # 含透镜腔 + 自定义矩阵元件
    cav3 = Cavity([('mirror', 500.0), ('gap', 100.0), ('lens', 200.0),
                   ('gap', 100.0), ('matrix', ((1, 0), (0, 1))),
                   ('mirror', 500.0)])
    ok(cav3.is_stable() and cav3.gaussian(1e-3) is not None,
       '含透镜/自定义矩阵腔有自洽模')
    # 平凹腔：平面镜 g=1
    pc = Cavity([('mirror', INF), ('gap', 300.0), ('mirror', 500.0)])
    gpc = pc.g_parameters()
    ok(gpc is not None and abs(gpc[0] - 1.0) < 1e-9
       and abs(gpc[1] - 0.4) < 1e-9,
       f'平凹腔 g1 = {gpc[0]:.3f}（平面镜=1），g2 = {gpc[1]:.3f}')
    print(f'CAVITY_SELFTEST_OK {n_ok}')


if __name__ == '__main__':
    _self_test()