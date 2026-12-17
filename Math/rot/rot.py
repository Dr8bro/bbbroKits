"""rot — 三维旋转数学核心，纯 numpy，无 GUI 依赖。

统一标准右手约定：Rx/Ry/Rz 均按右手逆时针（角度制），与 Rodrigues/四元数同约定。
- 基本旋转矩阵 Rx/Ry/Rz、叉乘矩阵 crossMatrix、归一化 norm
- 欧拉角/Tait-Bryan 合成 eulerMat（12 种轴序 × 内旋/外旋，角度按序列位置取值）
- 旋转矩阵→欧拉 mat_to_euler（12 轴序 × 内外旋，共轭化到规范 ZYX/ZXZ 反解）
- v→u 转轴 getRotAxis / 夹角 getRotAngle / 旋转矩阵 rotMatByUV
- 罗德里格斯 Rodrigues、轴角 aa_to_mat / mat_to_aa（0/180 度专用分支）
- 四元数 q_to_mat / mat_to_q（Shepperd 分支，规范 w>=0）
- 五表示枢纽互转 to_rt / from_rt（欧拉A/欧拉B/轴角/四元数/4x4 齐次矩阵）
- 4x4 齐次 mat4 / split4 / ortho_project(SVD) / invert；球面插值 q_slerp / slerp_rt
欧拉反解在万向锁处取规范回退；手输非正交矩阵经 SVD 投影。配套视图见 rotGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '三维旋转演示：双欧拉(12轴序)/轴角/四元数/4x4 + 物体动画',
    'features': ['五表示选基准互转', '12 轴序内旋/外旋双欧拉方案',
                 '立方体/球体贴图与步进平移旋转动画', '4x4 齐次位移与反演'],
    'resources': ['imgs/earth.png'],
}
import numpy as np

KINDS = ('eulerA', 'eulerB', 'aa', 'quat', 'mat4')
LABELS = {'eulerA': '欧拉A', 'eulerB': '欧拉B', 'aa': '轴角',
          'quat': '四元数', 'mat4': '4x4 矩阵'}
EULER_KEYS = ['zxz', 'xyx', 'yzy', 'zyz', 'xzx', 'yxy',
              'xyz', 'yzx', 'zxy', 'xzy', 'zyx', 'yxz']
DEF_EA = ('zyx', False)   # 欧拉A 默认：Tait-Bryan ZYX 内旋
DEF_EB = ('zxz', False)   # 欧拉B 默认：真欧拉 ZXZ 内旋

cos = lambda th: np.cos(np.deg2rad(th))
sin = lambda th: np.sin(np.deg2rad(th))

Rx = lambda th: np.array([
    [1, 0, 0],
    [0, cos(th), -sin(th)],
    [0, sin(th), cos(th)]])
Ry = lambda th: np.array([
    [cos(th), 0, sin(th)],
    [0, 1, 0],
    [-sin(th), 0, cos(th)]])
Rz = lambda th: np.array([
    [cos(th), -sin(th), 0],
    [sin(th), cos(th), 0],
    [0, 0, 1]])

norm = lambda v: np.sqrt(np.sum(np.asarray(v, float) ** 2))
crossMatrix = lambda n: np.array([
    [0, -n[2], n[1]],
    [n[2], 0, -n[0]],
    [-n[1], n[0], 0]])
_AX = {'x': 0, 'y': 1, 'z': 2}
_R = {'x': Rx, 'y': Ry, 'z': Rz}


def eulerMat(key, ex=False):
    """12 轴序合成，返回 ths -> R。角度按序列位置：ths[i] 绕 key[i]。

    内旋(ex=False) 顺序右乘 R = R_k0(ths0)·R_k1(ths1)·R_k2(ths2)；
    外旋(ex=True) 逆序左乘 R = R_k2(ths2)·R_k1(ths1)·R_k0(ths0)。
    """
    fs = [_R[k] for k in key]
    if ex:
        return lambda ths: fs[2](ths[2]) @ fs[1](ths[1]) @ fs[0](ths[0])
    return lambda ths: fs[0](ths[0]) @ fs[1](ths[1]) @ fs[2](ths[2])


def getRotAxis(v, u):
    n = crossMatrix(np.asarray(v, float)) @ np.asarray(u, float)
    return n / norm(n)


def getRotAngle(v, u):
    v, u = np.asarray(v, float), np.asarray(u, float)
    return np.arccos(np.clip(np.sum(v * u) / norm(v) / norm(u), -1, 1))


def Rodrigues(n, th):
    """单位轴 n、弧度 th → 旋转矩阵。"""
    n = np.asarray(n, float)
    n = n / norm(n)
    N = crossMatrix(n)
    return np.eye(3) + np.sin(th) * N + (1 - np.cos(th)) * (N @ N)


def rotMatByUV(v, u):
    return Rodrigues(getRotAxis(v, u), getRotAngle(v, u))


def aa_to_mat(axis, deg):
    axis = np.asarray(axis, float)
    if norm(axis) < 1e-12:
        return np.eye(3)
    return Rodrigues(axis, np.deg2rad(deg))


def mat_to_aa(R):
    """旋转矩阵 → [轴x,轴y,轴z,角度(度)]；0/180 度专用分支。"""
    c = np.clip((np.trace(R) - 1) / 2, -1.0, 1.0)
    th = np.arccos(c)
    if th < 1e-8:
        return np.array([0.0, 0.0, 1.0, 0.0])
    if np.pi - th < 1e-6:
        d = np.maximum(np.diag((R + np.eye(3)) / 2), 0.0)
        k = int(np.argmax(d))
        n = np.zeros(3)
        n[k] = np.sqrt(d[k])
        for j in range(3):
            if j != k:
                n[j] = R[k, j] / (2 * n[k])
        return np.array([n[0], n[1], n[2], 180.0])
    s = 2 * np.sin(th)
    n = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0],
                  R[1, 0] - R[0, 1]]) / s
    return np.array([n[0], n[1], n[2], np.degrees(th)])


def q_to_mat(q):
    """四元数 [w,x,y,z] → R（自动归一化，零四元数→单位阵）。"""
    q = np.asarray(q, float)
    if norm(q) < 1e-12:
        return np.eye(3)
    w, x, y, z = q / norm(q)
    return np.array([
        [1 - 2 * (y ** 2 + z ** 2), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x ** 2 + z ** 2), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x ** 2 + y ** 2)]])


def mat_to_q(R):
    """R → 单位四元数 [w,x,y,z]，Shepperd 最大分量分支，w>=0。"""
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = np.array([0.25 * s, (R[2, 1] - R[1, 2]) / s,
                      (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s])
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = np.array([(R[2, 1] - R[1, 2]) / s, 0.25 * s,
                      (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s])
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = np.array([(R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s,
                      0.25 * s, (R[1, 2] + R[2, 1]) / s])
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = np.array([(R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s,
                      (R[1, 2] + R[2, 1]) / s, 0.25 * s])
    if q[0] < 0:
        q = -q
    return q / norm(q)


def mat_to_eulerA(R):
    """R → ZYX 内旋位置角 [yaw,pitch,roll]（度）；pitch=±90 规范回退 yaw=0。"""
    p = np.arcsin(np.clip(-R[2, 0], -1.0, 1.0))
    if np.cos(p) > 1e-8:
        y = np.arctan2(R[1, 0], R[0, 0])
        r = np.arctan2(R[2, 1], R[2, 2])
    else:
        y = 0.0
        r = np.arctan2(-np.sign(R[2, 0]) * R[0, 1], R[1, 1])
    return np.degrees([y, p, r])


def mat_to_eulerB(R):
    """R → ZXZ 内旋位置角 [进动,章动,自旋]（度）；章动=0/180 规范回退 进动=0。"""
    cb = np.clip(R[2, 2], -1.0, 1.0)
    b = np.arccos(cb)
    if np.sin(b) > 1e-8:
        a = np.arctan2(R[0, 2], -R[1, 2])
        g = np.arctan2(R[2, 0], R[2, 1])
    elif cb > 0:
        a = 0.0
        g = np.arctan2(R[1, 0], R[0, 0])
    else:
        a = 0.0
        g = np.arctan2(-R[0, 1], R[0, 0])
    return np.degrees([a, b, g])


def eulerA_to_mat(v):
    return eulerMat('zyx', False)(v)


def eulerB_to_mat(v):
    return eulerMat('zxz', False)(v)


def mat_to_euler(R, key, ex=False):
    """R → 任意轴序(12)×内外旋的位置角（度）。

    外旋先化为逆序内旋；内旋用带符号置换 P(det=+1) 共轭到规范序
    （三轴各异→ZYX，两轴重复→ZXZ），复用规范反解，再按轴符号还原角度。
    """
    R = np.asarray(R, float)
    seq = key if not ex else key[::-1]
    i, j, k = [_AX[c] for c in seq]
    e = np.eye(3)
    if i == k:                      # 真欧拉 (i,j,i) → 规范 ZXZ
        m = 3 - i - j
        Q = np.column_stack([e[j], e[m], e[i]])
        s_m = round(np.linalg.det(Q))
        P = Q.copy()
        P[:, 1] *= s_m
        a, b, g = mat_to_eulerB(P.T @ R @ P)
        u = [a, b, g]
    else:                           # Tait-Bryan (i,j,k) → 规范 ZYX
        Q = np.column_stack([e[k], e[j], e[i]])
        s_k = round(np.linalg.det(Q))
        P = Q.copy()
        P[:, 0] *= s_k
        a, b, c = mat_to_eulerA(P.T @ R @ P)
        u = [a, b, s_k * c]
    u = np.asarray(u, float)
    return u[::-1] if ex else u


def ortho_project(R):
    """SVD 投影到最近旋转矩阵（det=+1）。"""
    U, _, Vt = np.linalg.svd(np.asarray(R, float))
    Q = U @ Vt
    if np.linalg.det(Q) < 0:
        U[:, -1] *= -1
        Q = U @ Vt
    return Q


def mat4(R, t):
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = np.asarray(t, float)
    return T


def split4(T):
    T = np.asarray(T, float).reshape(4, 4)
    return ortho_project(T[:3, :3]), T[:3, 3].copy()


def invert(R, t):
    R = np.asarray(R, float)
    return R.T, -R.T @ np.asarray(t, float)


def to_rt(kind, vals, ea=DEF_EA, eb=DEF_EB):
    """任一表示 → (R, t)。非矩阵表示 t=0；欧拉需 (order,ex) 规格 ea/eb。"""
    v = np.asarray(vals, float)
    if kind == 'eulerA':
        return eulerMat(*ea)(v), np.zeros(3)
    if kind == 'eulerB':
        return eulerMat(*eb)(v), np.zeros(3)
    if kind == 'aa':
        return aa_to_mat(v[:3], v[3]), np.zeros(3)
    if kind == 'quat':
        return q_to_mat(v), np.zeros(3)
    if kind == 'mat4':
        return split4(v)
    raise ValueError(f'未知表示: {kind}')


def from_rt(R, t, ea=DEF_EA, eb=DEF_EB):
    """(R,t) → 五表示值字典（欧拉按 ea/eb 规格反解）。"""
    return {'eulerA': mat_to_euler(R, *ea), 'eulerB': mat_to_euler(R, *eb),
            'aa': mat_to_aa(R), 'quat': mat_to_q(R),
            'mat4': mat4(R, t).ravel()}


def q_slerp(q0, q1, u):
    q0 = np.asarray(q0, float)
    q0 = q0 / norm(q0)
    q1 = np.asarray(q1, float)
    q1 = q1 / norm(q1)
    d = float(np.dot(q0, q1))
    if d < 0:
        q1, d = -q1, -d
    if d > 0.9995:
        q = q0 + u * (q1 - q0)
        return q / norm(q)
    th = np.arccos(np.clip(d, -1.0, 1.0))
    s = np.sin(th)
    return (np.sin((1 - u) * th) * q0 + np.sin(u * th) * q1) / s


def slerp_rt(R0, t0, R1, t1, u):
    q = q_slerp(mat_to_q(R0), mat_to_q(R1), u)
    t = (1 - u) * np.asarray(t0, float) + u * np.asarray(t1, float)
    return q_to_mat(q), t


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    I3 = np.eye(3)
    x, y, z = np.eye(3)
    check('Rz 标准右手：Rz(90)@x = y',
          np.allclose(Rz(90) @ x, y, atol=1e-12))
    check('Rx/Ry 标准右手', np.allclose(Rx(90) @ y, z, atol=1e-12)
          and np.allclose(Ry(90) @ z, x, atol=1e-12))
    for name, R in [('Rx', Rx), ('Ry', Ry), ('Rz', Rz)]:
        M = R(37.0)
        check(f'{name} 正交 det=+1 且 360°=I',
              np.allclose(M @ M.T, I3, atol=1e-12)
              and abs(np.linalg.det(M) - 1) < 1e-12
              and np.allclose(R(360.0), I3, atol=1e-12))

    # eulerMat 12 轴序 × 内外旋 与基本矩阵显式乘积一致（位置角）
    ths = np.array([11.0, 22.0, 33.0])
    for key in EULER_KEYS:
        fs = [_R[c] for c in key]
        Min = fs[0](ths[0]) @ fs[1](ths[1]) @ fs[2](ths[2])
        Mex = fs[2](ths[2]) @ fs[1](ths[1]) @ fs[0](ths[0])
        check(f'eulerMat {key} 内外旋乘积一致',
              np.allclose(eulerMat(key, False)(ths), Min, atol=1e-12)
              and np.allclose(eulerMat(key, True)(ths), Mex, atol=1e-12))

    # mat_to_euler 12 轴序 × 内外旋 往返重建
    rng = np.random.default_rng(7)
    samples = [(Rodrigues(rng.normal(size=3), rng.uniform(0, 2 * np.pi)),
                rng.normal(size=3)) for _ in range(12)]
    for key in EULER_KEYS:
        for ex in (False, True):
            good = all(np.allclose(
                eulerMat(key, ex)(mat_to_euler(R, key, ex)), R, atol=1e-8)
                for R, _ in samples)
            check(f'mat_to_euler {key} ex={ex} 往返（12 随机）', good)

    check('欧拉A 默认=ZYX 内旋', np.allclose(
        eulerA_to_mat([90, 0, 0]), Rodrigues(z, np.pi / 2), atol=1e-12))
    check('欧拉B 默认=ZXZ 内旋', np.allclose(
        eulerB_to_mat([90, 0, 0]), Rodrigues(z, np.pi / 2), atol=1e-12))
    check('Rodrigues 与 Rz 同约定',
          np.allclose(Rodrigues(z, np.pi / 2), Rz(90), atol=1e-12))

    for v in ([30, 90, 10], [-45, -90, 20]):
        R = eulerA_to_mat(v)
        check(f'欧拉A 万向锁 {v[1]}° 规范解可重建',
              np.allclose(eulerA_to_mat(mat_to_eulerA(R)), R, atol=1e-9))
    for v in ([20, 0, 40], [20, 180, 40]):
        R = eulerB_to_mat(v)
        check(f'欧拉B 万向锁 {v[1]}° 规范解可重建',
              np.allclose(eulerB_to_mat(mat_to_eulerB(R)), R, atol=1e-9))

    # v→u 转轴/夹角/旋转矩阵
    v, u = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    check('getRotAxis x->y 得 +z',
          np.allclose(getRotAxis(v, u), [0, 0, 1], atol=1e-12))
    check('getRotAngle x->y 得 pi/2 与非单位向量',
          abs(getRotAngle(v, u) - np.pi / 2) < 1e-12
          and abs(getRotAngle([2, 0, 0], [0, 3, 0]) - np.pi / 2) < 1e-12)
    Ruv = rotMatByUV(v, u)
    v2, u2 = np.array([1.0, 2, 3]), np.array([-2.0, 1, 0.5])
    R2 = rotMatByUV(v2, u2)
    check('rotMatByUV x->y 与一般保模长',
          np.allclose(Ruv @ v, u, atol=1e-12)
          and np.allclose(R2 @ v2 / norm(v2) * norm(u2), u2, atol=1e-10))

    aa = mat_to_aa(I3)
    check('mat_to_aa 单位阵：轴单位、角 0',
          abs(norm(aa[:3]) - 1) < 1e-12 and aa[3] == 0)
    aa = mat_to_aa(np.diag([1.0, -1, -1]))
    check('mat_to_aa 180°：轴 ±x、角 180',
          np.allclose(np.abs(aa[:3]), [1, 0, 0], atol=1e-9)
          and abs(aa[3] - 180) < 1e-9)
    check('aa 零轴→单位阵', np.allclose(aa_to_mat([0, 0, 0], 30), I3))
    n = rng.normal(size=3)
    R = Rodrigues(n, 0.7)
    aa = mat_to_aa(R)
    check('aa 一般往返', np.allclose(aa_to_mat(aa[:3], aa[3]), R, atol=1e-10))

    Rz90 = Rodrigues(z, np.pi / 2)
    check('mat_to_q 绕 z90 已知值',
          np.allclose(mat_to_q(Rz90), [np.sqrt(0.5), 0, 0, np.sqrt(0.5)],
                      atol=1e-12))
    check('mat_to_q 规范 w>=0（含 180° 各分支）',
          all(mat_to_q(M)[0] >= 0 for M in
              [np.diag([1., -1, -1]), np.diag([-1., 1, -1]),
               np.diag([-1., -1, 1]), R]))
    check('q 非归一输入与零输入',
          np.allclose(q_to_mat(3 * mat_to_q(R)), R, atol=1e-12)
          and np.allclose(q_to_mat([0, 0, 0, 0]), I3))
    check('q 往返重建（符号不敏感）',
          all(np.allclose(q_to_mat(mat_to_q(M)), M, atol=1e-10)
              for M in [R, Rz90, np.diag([1., -1, -1])]))

    # 五表示枢纽往返（默认欧拉规格）
    for kind in KINDS:
        good = True
        for R, t in samples:
            vals = from_rt(R, t)[kind]
            R2, t2 = to_rt(kind, vals)
            if kind != 'mat4':
                t2 = t
            good &= np.allclose(R2, R, atol=1e-8) and np.allclose(t2, t,
                                                                  atol=1e-8)
        check(f'{kind} 枢纽往返（12 随机旋转+位移）', good)

    t = np.array([1.0, -2, 0.5])
    R2, t2 = split4(mat4(R, t))
    check('mat4/split4 往返', np.allclose(R2, R) and np.allclose(t2, t))
    R3, _ = split4(mat4(R * 1.3 + 0.05, t))
    check('非正交输入 SVD 投影为正交 det+1',
          np.allclose(R3 @ R3.T, I3, atol=1e-12)
          and abs(np.linalg.det(R3) - 1) < 1e-12)
    Ri, ti = invert(R, t)
    check('反演 T·T^-1 = I4',
          np.allclose(mat4(R, t) @ mat4(Ri, ti), np.eye(4), atol=1e-12))
    check('反演两次回原', np.allclose(invert(Ri, ti)[0], R)
          and np.allclose(invert(Ri, ti)[1], t))
    check('from_rt 矩阵末行 0001',
          np.allclose(from_rt(R, t)['mat4'].reshape(4, 4)[3], [0, 0, 0, 1]))

    Rm, tm = slerp_rt(I3, np.zeros(3), Rz90, t, 0.5)
    check('slerp 中点 = Rz45 + 位移减半',
          np.allclose(Rm, Rz(45), atol=1e-12) and np.allclose(tm, t / 2))
    check('slerp 端点', np.allclose(slerp_rt(I3, np.zeros(3), Rz90, t, 0)[0],
                                    I3)
          and np.allclose(slerp_rt(I3, np.zeros(3), Rz90, t, 1)[0], Rz90))

    print(f'ROT_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()