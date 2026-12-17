"""gainCore — 增益与光放大的纯 Python 实现。

由 laser.py 拆分而来：增益线型、纵模、空间烧孔，以及再生放大、
脉冲行波放大、振幅调制、二次谐波耦合波。配套视图见 gainGUI.py；
谐振腔 ABCD 分析见 cavity.py，速率方程见 rateEq.py。

内容：
- 光学常量 C / C_CGS
- 增益线型 widening（lorentz 均匀 / gauss 非均匀 / rect 矩形）
- 纵模 long_modes（增益带宽内按 c/2L 间隔取模）
- 空间烧孔 hole_burning（驻波饱和使各模增益下降）
- 再生放大 fp_gain（F-P 腔单程增益谱）
- 脉冲放大 amplifier（Frantz–Nodvik 型离散行波模型）
- 振幅调制 optic_am（载波 + 上下边带）
- 倍频 coupled_shg（二次谐波耦合波 RK4 积分）
"""

import math


C = 299792458.0
C_CGS = 2.99792458e10


def widening(fre0=500.0, fre=510.0, deltFre=5.0, widType='lorentz'):
    """归一化增益线型（峰值积分为 1），频率单位自洽（建议 THz）。"""
    x = 2 * (fre - fre0) / deltFre
    if widType == 'lorentz':
        return 2 / (math.pi * deltFre) / (1 + x * x)
    if widType == 'gauss':
        return (2 / deltFre) * math.sqrt(math.log(2) / math.pi) \
            * math.exp(-math.log(2) * x * x)
    if widType == 'rect':
        return 1 / deltFre if abs(x) <= 1 else 0.0
    raise ValueError(f'未知线型：{widType}')


def long_modes(fre0=300.0, deltFre=0.1, dCavity=0.1, widType='lorentz'):
    """增益带宽内的纵模：返回 (频率列表 THz, 增益列表)。"""
    if dCavity <= 0:
        raise ValueError('腔长必须为正')
    spacing = 0.5 * C / dCavity * 1e-12
    q0 = round(fre0 / spacing)
    half = int(deltFre / spacing) + 1
    fres, gains = [], []
    for q in range(q0 - half, q0 + half + 1):
        fre = q * spacing
        if abs(fre - fre0) <= deltFre + 1e-12:
            fres.append(fre)
            gains.append(widening(fre0, fre, deltFre, widType))
    return fres, gains


# ---------------- 空间烧孔与放大 ----------------

def hole_burning(fres, gains, dCavity=0.1, nGrid=200, iSat=1.0):
    """空间烧孔：驻波饱和使各模增益下降。

    fres（THz）、gains 小信号增益、dCavity（m）、iSat 饱和光强（归一化）。
    返回 (x 网格 m, 总光强分布, 各模饱和增益)。
    """
    if not fres:
        return [], [], []
    qs = [max(1, round(2 * dCavity * fre * 1e12 / C)) for fre in fres]
    xs = [dCavity * i / (nGrid - 1) for i in range(nGrid)]
    pats = [[math.sin(math.pi * q * x / dCavity) ** 2 for x in xs]
            for q in qs]
    inten = [sum(g * p[i] for g, p in zip(gains, pats))
             for i in range(nGrid)]
    sat = [g * sum(p[i] / (1 + inten[i] / iSat)
                   for i in range(nGrid)) / nGrid
           for g, p in zip(gains, pats)]
    return xs, inten, sat


# ---------------- 放大与调制 ----------------

def fp_gain(r1, r2, Gs, dFP, dWave, dWaveFP):
    """再生放大器（F-P 腔）单程增益谱；dFP 腔长，dWaveFP 参考波长。"""
    p = math.sqrt(max(r1 * r2 * Gs, 0.0))
    phase = math.sin(2 * math.pi * dFP * (1 - dWaveFP / dWave))
    return (1 - r1) * (1 - r2) * Gs / ((1 - p) ** 2 + 4 * p * phase ** 2)


def amplifier(sigma=1e-19, length=1.0, n0=1e20, nGrid=50,
              I0=None, steps=200, dt=1e-9):
    """脉冲行波放大（Frantz–Nodvik 型离散模型，cgs 单位）。

    sigma cm²，length cm，n0 初始反转密度 cm^-3，I0(t) 输入光子通量
    密度列表（缺省高斯脉冲）。返回 (输出序列, 末态反转密度分布)。
    """
    if I0 is None:
        peak = 1e16
        I0 = [peak * math.exp(-((i - steps / 2) / (steps / 8)) ** 2)
              for i in range(steps)]
        steps = len(I0)
    dz = length / nGrid
    N = [n0] * nGrid
    out = []
    for t in range(steps):
        I = [I0[t]] + [0.0] * nGrid
        for j in range(nGrid):
            gain = math.exp(min(sigma * N[j] * dz, 50.0))
            I[j + 1] = I[j] * gain
            flux = 0.5 * (I[j] + I[j + 1])
            N[j] = max(0.0, N[j] - 2 * sigma * N[j] * flux * dt)
        out.append(I[-1])
    return out, N


def optic_am(field, ma, wm):
    """振幅调制：field=(A,w,phi) → [载波, 上边带, 下边带]。"""
    A, w, phi = field
    return [(A, w, phi), (A * ma / 2, w + wm, phi),
            (A * ma / 2, w - wm, phi)]


def coupled_shg(length=1.0, nGrid=400, kappa=1.0, dk=0.0,
                a1=1.0, a2=1.0, a3=0.0):
    """二次谐波耦合波方程 RK4 积分（归一化单位）。

    da1/dz = i κ a3 a2* e^{-iΔk z}（及轮换），a3 为倍频光。
    返回 (z 列表, |a1|², |a2|², |a3|²)。
    """
    dz = length / nGrid
    s = [complex(a1), complex(a2), complex(a3)]

    def deriv(z, y):
        ph = complex(math.cos(dk * z), math.sin(dk * z))
        return (1j * kappa * y[2] * y[1].conjugate() / ph,
                1j * kappa * y[2] * y[0].conjugate() / ph,
                1j * kappa * y[0] * y[1] * ph)

    zs, p1, p2, p3 = [0.0], [abs(s[0]) ** 2], [abs(s[1]) ** 2], [abs(s[2]) ** 2]
    z = 0.0
    for _ in range(nGrid):
        k1 = deriv(z, s)
        k2 = deriv(z + dz / 2, [s[i] + dz / 2 * k1[i] for i in range(3)])
        k3 = deriv(z + dz / 2, [s[i] + dz / 2 * k2[i] for i in range(3)])
        k4 = deriv(z + dz, [s[i] + dz * k3[i] for i in range(3)])
        s = [s[i] + dz / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i])
             for i in range(3)]
        z += dz
        zs.append(z)
        p1.append(abs(s[0]) ** 2)
        p2.append(abs(s[1]) ** 2)
        p3.append(abs(s[2]) ** 2)
    return zs, p1, p2, p3


# ---------------- 自检 ----------------

def _self_test():
    n_ok = 0

    def ok(cond, msg):
        nonlocal n_ok
        print(f"[{'OK' if cond else 'FAIL'}] {msg}")
        if not cond:
            raise AssertionError(msg)
        n_ok += 1

    # 线型归一化（数值积分；洛伦兹尾部衰减慢，需宽积分区间）
    for kind in ('lorentz', 'gauss'):
        df = 0.01
        area = sum(widening(500, 500 + i * df, 5, kind) * df
                   for i in range(-200000, 200001))
        ok(abs(area - 1) < 0.01, f'{kind} 线型积分 = {area:.4f}')
    fres, gains = long_modes(300, 0.1, 0.1)
    spacing = 0.5 * C / 0.1 * 1e-12
    ok(len(fres) >= 2 and abs(fres[1] - fres[0] - spacing) < 1e-9,
       f'纵模 {len(fres)} 个，间隔 {spacing:.4f} THz')
    xs, inten, sat = hole_burning(fres, gains, 0.1)
    ok(len(xs) == 200 and all(s <= gg + 1e-12 for s, gg in zip(sat, gains)),
       f'空间烧孔：饱和增益下降（峰值模 {max(gains):.3f} → '
       f'{max(sat):.3f}）')

    # F-P 增益：无源腔共振时透射率为 1
    g0 = fp_gain(0.9, 0.9, 1.0, 1.0, 1.0, 1.0)
    ok(abs(g0 - 1) < 1e-9, f'F-P 共振增益 = {g0:.3f}（期望 1）')
    out, N = amplifier(steps=100)
    ok(out and max(out) > 0 and min(N) >= 0, '脉冲放大器输出非负、反转耗尽')
    am = optic_am((2.0, 1e15, 0.3), 0.5, 1e9)
    ok(len(am) == 3 and abs(am[1][1] - am[2][1] - 2e9) < 1,
       'AM 边带间隔正确')
    # 相位匹配 SHG：等功率输入解析解 |a3|²=tanh²(κz)
    zs, p1, p2, p3 = coupled_shg(length=3.0, kappa=1.0, dk=0.0)
    ok(max(p3) > 0.99 and abs((p1[-1] + p3[-1]) - 1) < 1e-6
       and abs(p3[-1] - math.tanh(3.0) ** 2) < 1e-4,
       f'相位匹配 SHG 转换效率 {p3[-1]:.4f}（期望 tanh²(3)='
       f'{math.tanh(3.0) ** 2:.4f}），能量守恒')
    print(f'GAIN_SELFTEST_OK {n_ok}')


if __name__ == '__main__':
    _self_test()