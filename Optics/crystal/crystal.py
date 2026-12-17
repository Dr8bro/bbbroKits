"""crystal — 晶体光学与偏振核心，纯 numpy，无 GUI 依赖。

涵盖：
- 折射率椭球圆截面法线 optic_axes（光轴方向）
- 任意传播方向的椭球截面本征 index_section（统一单轴/双轴）
- 单轴非常光折射率 uniaxial_ne、离散角 walkoff
- 相位延迟 retardation、琼斯矩阵 polarizer/waveplate/rotator
- 偏振椭圆 ellipse_params/ellipse_curve、斯托克斯参量 stokes、马吕斯 malus
- 锥光干涉图 conoscopic（正交偏振片，会聚光）
- 双折射分束角 birefringent_split（光轴垂直表面、入射面含光轴）

配套动图视图见 crystalGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '晶体光学与偏振：椭球/波片/锥光干涉/马吕斯',
    'features': ['折射率椭球与单轴离散角', '波片偏振椭圆动画', '锥光干涉图样与双折射分束'],
}
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from colorKit import piecewise_rgb

_WAVE_STOPS = (380, 440, 490, 510, 580, 645, 780)
_WAVE_COLORS = ((1, 0, 1), (0, 0, 1), (0, 1, 1), (0, 1, 0),
                (1, 1, 0), (1, 0, 0), (1, 0, 0))
_WAVE_FADES = ((380, 420, 0.3, 1.0), (700, 780, 1.0, 0.3))


def wavelength_rgb(dWave_nm, maxPix=255, gamma=1.0):
    """可见光波长(nm) -> RGB 近似；不可见光返回 (0,0,0)。"""
    return piecewise_rgb(dWave_nm, _WAVE_STOPS, _WAVE_COLORS,
                         max_value=maxPix, gamma=gamma, fades=_WAVE_FADES)


# ---------------- 折射率椭球 ----------------
def optic_axes(abc):
    """椭球 x^2/a^2+y^2/b^2+z^2/c^2=1 圆截面法线（光轴方向）。

    各向同性返回 None；单轴返回唯一轴；双轴返回两个方向。
    """
    a, b, c = (float(v) for v in abc)
    vals = sorted((a, b, c))
    lo, mid, hi = vals
    if lo == hi:
        return None
    if lo == mid or mid == hi:
        if a == b:
            return [(0.0, 0.0, 1.0)]
        if a == c:
            return [(0.0, 1.0, 0.0)]
        return [(1.0, 0.0, 0.0)]
    t = hi / lo * np.sqrt((mid ** 2 - lo ** 2) / (hi ** 2 - mid ** 2))
    i_lo = (a, b, c).index(lo)
    i_hi = (a, b, c).index(hi)
    axes_dir = []
    for s in (1, -1):
        v = [0.0, 0.0, 0.0]
        v[i_lo] = s * t
        v[i_hi] = 1.0
        axes_dir.append(tuple(v))
    return axes_dir


def index_section(abc, kdir):
    """垂直于传播方向 kdir 的椭球截面：两个主折射率与快轴方位角。

    返回 (n_fast, n_slow, psi)。psi 为快轴在截面基 (e1,e2) 中的角度，
    e1 取 x 轴在截面内的投影（kdir 平行 x 时退化为 y 投影）。
    """
    k = np.asarray(kdir, dtype=float)
    k = k / np.linalg.norm(k)
    ref = np.array([1.0, 0, 0])
    if abs(k @ ref) > 0.99:
        ref = np.array([0, 1.0, 0])
    e1 = ref - (ref @ k) * k
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(k, e1)
    M = np.diag(1 / np.asarray(abc, dtype=float) ** 2)
    B = np.array([[e1 @ M @ e1, e1 @ M @ e2],
                  [e2 @ M @ e1, e2 @ M @ e2]])
    w, V = np.linalg.eigh(B)
    n = 1 / np.sqrt(w[::-1])
    V = V[:, ::-1]
    psi = np.arctan2(V[1, 0], V[0, 0])
    return float(n[0]), float(n[1]), float(psi)


def uniaxial_ne(no, ne, theta):
    """单轴晶体非常光波法线折射率 ne(theta)，theta 为与光轴夹角。"""
    return 1 / np.sqrt(np.cos(theta) ** 2 / no ** 2 +
                       np.sin(theta) ** 2 / ne ** 2)


def walkoff(no, ne, theta):
    """单轴晶体 e 光离散角 rho(theta)：坡印廷矢量与波法线夹角。"""
    r = (no / ne) ** 2
    s, c = np.sin(theta), np.cos(theta)
    return np.arctan2((r - 1) * s * c, r * s ** 2 + c ** 2)


def retardation(d, dn, dWave):
    """相位延迟 Gamma = 2 pi d Delta n / lambda。"""
    return 2 * np.pi * d * dn / dWave


# ---------------- 琼斯 calculus ----------------
def jones_polarizer(theta):
    """透光轴方位角 theta 的理想线偏振片琼斯矩阵。"""
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[c * c, c * s], [c * s, s * s]])


def jones_waveplate(Gamma, theta=0.0):
    """快轴方位角 theta、延迟量 Gamma 的波片琼斯矩阵（略全局相位）。"""
    f = np.array([np.cos(theta), np.sin(theta)])
    s = np.array([-np.sin(theta), np.cos(theta)])
    return np.outer(f, f) + np.exp(1j * Gamma) * np.outer(s, s)


def jones_rotator(theta):
    """坐标旋转矩阵 R(theta)。"""
    c, s = np.cos(theta), np.sin(theta)
    return np.array([[c, -s], [s, c]])


def malus(I0, theta):
    """马吕斯定律 I = I0 cos^2(theta)。"""
    return I0 * np.cos(theta) ** 2


# ---------------- 偏振态 ----------------
def stokes(Ex, Ey):
    """斯托克斯参量 (S0,S1,S2,S3)。"""
    S0 = abs(Ex) ** 2 + abs(Ey) ** 2
    S1 = abs(Ex) ** 2 - abs(Ey) ** 2
    S2 = 2 * np.real(Ex * np.conj(Ey))
    S3 = 2 * np.imag(Ex * np.conj(Ey))
    return np.array([S0, S1, S2, S3])


def ellipse_params(Ex, Ey):
    """偏振椭圆 (psi, chi, ax, ay)：方位角、椭圆率角、两轴幅值。

    chi>0 左旋（S3>0 约定），|chi|=pi/4 为圆偏振。
    """
    ax, ay = abs(Ex), abs(Ey)
    S0, S1, S2, S3 = stokes(Ex, Ey)
    psi = 0.5 * np.arctan2(S2, S1)
    chi = 0.5 * np.arcsin(np.clip(S3 / S0, -1, 1)) if S0 > 0 else 0.0
    return float(psi), float(chi), float(ax), float(ay)


def ellipse_curve(Ex, Ey, nPts=200):
    """偏振椭圆轨迹 (x(t), y(t))，t 扫过一个光学周期。"""
    t = np.linspace(0, 2 * np.pi, nPts)
    return np.real(Ex * np.exp(-1j * t)), np.real(Ey * np.exp(-1j * t))


# ---------------- 锥光干涉 ----------------
def conoscopic_factors(abc, nGrid=80, sinMax=0.6, polarizer=0.0):
    """锥光干涉几何因子：返回 (KX, KY, A, DN)。

    A = sin^2(2 psi')（psi' 为截面快轴相对起偏器夹角），DN = n_slow-n_fast。
    厚度 d 处的强度 I = A sin^2(pi d DN/lambda)，几何部分可缓存复用。
    """
    s = np.linspace(-sinMax, sinMax, 2 * nGrid + 1)
    KX, KY = np.meshgrid(s, s)
    KZ = np.sqrt(np.clip(1 - KX ** 2 - KY ** 2, 0, 1))
    A = np.zeros_like(KX)
    DN = np.zeros_like(KX)
    cp, sp = np.cos(polarizer), np.sin(polarizer)
    for i in range(KX.shape[0]):
        for j in range(KX.shape[1]):
            k = np.array([KX[i, j], KY[i, j], KZ[i, j]])
            if np.linalg.norm(k) < 1e-9:
                continue
            n1, n2, psi = index_section(abc, k)
            kk = k / np.linalg.norm(k)
            ref = np.array([1.0, 0, 0])
            if abs(kk @ ref) > 0.99:
                ref = np.array([0, 1.0, 0])
            e1 = ref - (ref @ kk) * kk
            e1 /= np.linalg.norm(e1)
            e2 = np.cross(kk, e1)
            v = np.cos(psi) * e1 + np.sin(psi) * e2
            ang = np.arctan2(v @ np.array([-sp, cp, 0.0]),
                             v @ np.array([cp, sp, 0.0]))
            A[i, j] = np.sin(2 * ang) ** 2
            DN[i, j] = n2 - n1
    return KX, KY, A, DN


def conoscopic(abc, d, dWave, nGrid=80, sinMax=0.6, polarizer=0.0):
    """正交偏振片间的锥光干涉图 I = sin^2(2 psi') sin^2(Gamma/2)。

    kdir 在 sin(theta)<=sinMax 的锥内取方阵。返回 (kx, ky, I)。
    """
    KX, KY, A, DN = conoscopic_factors(abc, nGrid, sinMax, polarizer)
    return KX, KY, A * np.sin(np.pi * d * DN / dWave) ** 2


# ---------------- 双折射分束 ----------------
def birefringent_split(no, ne, theta_i):
    """光轴垂直表面时的 o/e 折射：返回 (theta_o, theta_e_wave, theta_e_ray)。

    e 波法线由 ne(theta) sin(theta)=sin(theta_i) 数值求解；
    e 光线方向 tan(theta_S)=(no/ne)^2 tan(theta)。
    """
    si = np.sin(theta_i)
    theta_o = np.arcsin(np.clip(si / no, -1, 1))
    lo, hi = 0.0, np.pi / 2 - 1e-9
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if uniaxial_ne(no, ne, mid) * np.sin(mid) < si:
            lo = mid
        else:
            hi = mid
    theta_e = 0.5 * (lo + hi)
    theta_s = np.arctan((no / ne) ** 2 * np.tan(theta_e))
    return float(theta_o), float(theta_e), float(theta_s)


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    for v in optic_axes((1.5, 1.6, 1.7)):
        v = np.array(v)
        v /= np.linalg.norm(v)
        n1, n2, _ = index_section((1.5, 1.6, 1.7), v)
        check('双轴圆截面', abs(n1 - n2) < 1e-10)
    check('单轴光轴', optic_axes((1.5, 1.5, 1.6)) == [(0.0, 0.0, 1.0)])
    check('各向同性', optic_axes((1.5, 1.5, 1.5)) is None)
    n1, n2, _ = index_section((1.5, 1.5, 1.6), (1, 0, 0))
    check('单轴截面折射率', abs(n1 - 1.5) < 1e-12 and
          abs(n2 - 1.6) < 1e-12)
    n1, n2, _ = index_section((1.5, 1.5, 1.6), (0, 0, 1))
    check('沿光轴截面简并', abs(n1 - n2) < 1e-12)

    no, ne = 1.658, 1.486
    check('ne(0)=no', abs(uniaxial_ne(no, ne, 0) - no) < 1e-12)
    check('ne(pi/2)=ne', abs(uniaxial_ne(no, ne, np.pi / 2) - ne) < 1e-12)
    check('离散角零点', abs(walkoff(no, ne, 0)) < 1e-12 and
          abs(walkoff(no, ne, np.pi / 2)) < 1e-12)
    check('方解石离散角', abs(np.degrees(walkoff(no, ne, np.pi / 4)) -
          6.2) < 0.3)
    check('正单轴离散反号', walkoff(1.5, 1.6, np.pi / 4) < 0)

    lam = 600e-9
    check('四分之一波片延迟', abs(retardation(lam / 4 / 0.01, 0.01, lam)
          - np.pi / 2) < 1e-12)
    E = np.array([1.0, 0.0])
    Ep = jones_polarizer(np.pi / 3) @ E
    check('马吕斯定律', abs(np.vdot(Ep, Ep).real -
          malus(1, np.pi / 3)) < 1e-12)
    E45 = np.array([1, 1]) / np.sqrt(2)
    Ec = jones_waveplate(np.pi / 2, 0) @ E45
    S = stokes(*Ec)
    check('QWP 线变圆', abs(abs(S[3]) / S[0] - 1) < 1e-9 and
          abs(S[1]) < 1e-9 and abs(S[2]) < 1e-9)
    psi, chi, _, _ = ellipse_params(*Ec)
    check('圆偏振椭圆率', abs(abs(chi) - np.pi / 4) < 1e-9)
    Elin = np.array([np.cos(0.3), np.sin(0.3)])
    Eh = jones_waveplate(np.pi, 0.5) @ Elin
    psih, chih, _, _ = ellipse_params(*Eh)
    check('HWP 旋转 2theta', abs(psih - (2 * 0.5 - 0.3)) < 1e-9 and
          abs(chih) < 1e-9)
    Sr = stokes(*E45)
    check('斯托克斯归一', abs(Sr[0] ** 2 - np.sum(Sr[1:] ** 2)) < 1e-12)
    ex, ey = ellipse_curve(1.0, 1j)
    check('圆偏振轨迹', np.allclose(ex ** 2 + ey ** 2, 1, atol=1e-9))

    KX, KY, IC = conoscopic((1.5, 1.5, 1.6), 3e-5, 600e-9, nGrid=30,
                            sinMax=0.5)
    c = IC.shape[0] // 2
    check('锥光中心暗', IC[c, c] < 1e-12)
    check('锥光十字消光', np.max(IC[c, :]) < 1e-9 and
          np.max(IC[:, c]) < 1e-9)
    check('锥光对称', np.allclose(IC, IC[::-1, :], atol=1e-9) and
          np.allclose(IC, IC[:, ::-1], atol=1e-9) and IC.max() > 0.1)
    KB = conoscopic((1.5, 1.6, 1.7), 3e-5, 600e-9, nGrid=20, sinMax=0.8)[2]
    check('双轴锥光非 trivial', KB.max() > 0.1)

    to, tew, ter = birefringent_split(no, ne, np.radians(30))
    check('分束正常入射', all(abs(v) < 1e-9 for v in
          birefringent_split(no, ne, 0)))
    check('o 光斯涅尔', abs(np.sin(to) * no - 0.5) < 1e-9)
    check('e 波法线方程', abs(uniaxial_ne(no, ne, tew) * np.sin(tew) -
          0.5) < 1e-9)
    check('e 光线偏离波法线', abs(ter - tew -
          walkoff(no, ne, tew)) < 1e-6 and ter > to)
    print(f'CRYSTAL_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()