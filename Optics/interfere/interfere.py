"""interfere — 简化算法波动光学（干涉）核心，纯 numpy，无 GUI 依赖。

涵盖：
- 双光束叠加 wave_add / 可见度 visibility
- 杨氏双缝/双孔 young、菲涅尔双镜 fresnel_mirrors、洛埃镜 lloyd（半波损失）
- 多缝干涉 n_slit（相量求和 + 单缝包络）
- 等厚干涉：牛顿环 newton_rings、劈尖 wedge_fringes
- 迈克尔逊扫描 michelson_scan（高斯谱相干包络）与相干长度 coherence_length
- 法布里-珀罗标准具 fp_etalon（Airy 透射）与精细度 fp_finesse
- 时域叠加：拍频 superpose_time、驻波 standing_wave

配套动图视图见 interfereGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '干涉演示：杨氏/洛埃/牛顿环/迈克尔逊/FP 等 11 组',
    'features': ['11 组干涉演示参数往返动画', '反射/透射观察切换', '波长到颜色的配色映射'],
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


def _ax(n, dx):
    return np.arange(-n, n + 1, dtype=float) * dx


# ---------------- 双光束基础 ----------------
def wave_add(I1, I2, delta):
    """双光束干涉强度 I1+I2+2 sqrt(I1 I2) cos(delta)。"""
    return I1 + I2 + 2 * np.sqrt(I1 * I2) * np.cos(delta)


def visibility(I1, I2):
    """条纹可见度 V = 2 sqrt(I1 I2)/(I1+I2)。"""
    return 2 * np.sqrt(I1 * I2) / (I1 + I2)


def slit_phase(dSlit, px, py, pz, theta=0, n=1, dWave=1.06e-6):
    """间距 dSlit 的双孔到屏上点 (px,py,pz) 的相位差；theta 为屏倾角。"""
    pz = pz + px * np.sin(theta)
    pvar = px ** 2 + py ** 2 + pz ** 2 + 0.25 * dSlit ** 2
    return 2 * np.pi * n / dWave * (np.sqrt(pvar + px * dSlit) -
                                    np.sqrt(pvar - px * dSlit))


def fringe_spacing(dSlit, dScreen, dWave, n=1):
    """杨氏条纹间距 Δx = z λ/(n d)。"""
    return dScreen * dWave / n / dSlit


# ---------------- 分波前干涉 ----------------
def young(dSlit=1e-3, dScreen=1, n=1, I1=1, I2=1, dWave=1.06e-6,
          nGrid=500, dGrid=1e-4, theta=0, flag='line'):
    """杨氏干涉。flag='line' 双缝返回 (x, None, I)；'pane' 双孔返回 (X, Y, I)。"""
    if flag == 'line':
        x = _ax(nGrid, dGrid)
        delta = slit_phase(dSlit, x, 0.0, dScreen, theta, n, dWave)
        return x, None, wave_add(I1, I2, delta)
    x, y = np.meshgrid(_ax(nGrid, dGrid), _ax(nGrid, dGrid))
    delta = slit_phase(dSlit, x, y, dScreen, theta, n, dWave)
    return x, y, wave_add(I1, I2, delta)


def fresnel_mirrors(alpha=1e-3, dSA=1e-3, dScreen=1, n=1, I1=1, I2=1,
                    dWave=1.06e-6, nGrid=500, dGrid=1e-4, theta=0):
    """菲涅尔双镜：锐角 alpha 等效双光源间距 2 dSA sin(alpha)。"""
    return young(2 * dSA * np.sin(alpha), dScreen, n, I1, I2,
                 dWave, nGrid, dGrid, theta, 'line')


def lloyd_region(dHigh, dMirror, dMS, dScreen):
    """洛埃镜干涉区上下边界：镜近端/远端边缘反射线在屏上的高度。"""
    y0 = dHigh * dMS / (dScreen - dMS)
    y1 = dHigh * (dScreen / dMirror - 1)
    return y0, y1


def lloyd(dHigh=1e-4, dScreen=3, dMirror=1, dMS=1, n=1, I1=1, I2=1,
          dWave=1.06e-6, nGrid=200, dGrid=1e-5):
    """洛埃镜：直射光与镜面反射光（镜像源 + pi 半波损失）干涉。"""
    y0, y1 = lloyd_region(dHigh, dMirror, dMS, dScreen)
    if y1 <= y0:
        raise ValueError('洛埃镜几何无干涉区：需 dMirror < dScreen - dMS')
    ny = max(2, int(round((y1 - y0) / dGrid)))
    y = y0 + np.arange(ny + 1) * (y1 - y0) / ny
    x, Y = np.meshgrid(_ax(nGrid, dGrid), y)
    k = 2 * np.pi * n / dWave
    r1 = np.sqrt(x ** 2 + (Y - dHigh) ** 2 + dScreen ** 2)
    r2 = np.sqrt(x ** 2 + (Y + dHigh) ** 2 + dScreen ** 2)
    return x, Y, wave_add(I1, I2, k * (r2 - r1) + np.pi)


def n_slit(dSlit=1e-3, N=5, dScreen=1, n=1, I0=1, dWave=1.06e-6,
           nGrid=500, dGrid=1e-4, theta=0, b=0.0):
    """N 缝夫琅禾费干涉：沿观察方向 sin(theta) 的等幅相量求和。

    b>0 时乘单缝 sinc^2 包络。返回 (x, I)。
    主极大 I = N^2 I0，相邻主极大间有 N-1 个零点。
    """
    x = _ax(nGrid, dGrid)
    z = dScreen + x * np.sin(theta)
    k = 2 * np.pi * n / dWave
    sin_t = x / np.sqrt(x ** 2 + z ** 2)
    pos = (np.arange(N) - (N - 1) / 2) * dSlit
    u = np.sum(np.exp(1j * k * pos[None, :] * sin_t[:, None]), axis=1)
    I = I0 * np.abs(u) ** 2
    if b > 0:
        I *= np.sinc(b * sin_t / dWave) ** 2
    return x, I


# ---------------- 等厚干涉 ----------------
def newton_rings(R=1.0, dWave=632.8e-9, n=1, nGrid=200, dGrid=5e-5,
                 reflected=True):
    """牛顿环：平凸透镜曲率半径 R 贴平板，空气隙 t=r^2/(2R)。

    反射观察含半波损失（中心暗斑）；透射相反。返回 (X, Y, I)。
    """
    x, y = np.meshgrid(_ax(nGrid, dGrid), _ax(nGrid, dGrid))
    delta = 2 * np.pi * n * (x ** 2 + y ** 2) / (dWave * R)
    if reflected:
        delta = delta + np.pi
    return x, y, wave_add(1, 1, delta)


def newton_radius(m, R, dWave, n=1, reflected=True):
    """第 m 级暗环半径（反射）r_m = sqrt(m lambda R/n)；透射为亮环。"""
    return np.sqrt(m * dWave * R / n)


def wedge_fringes(alpha=1e-4, dWave=632.8e-9, n=1, nGrid=500,
                  dGrid=1e-5, reflected=True):
    """劈尖等厚干涉：厚度 t=alpha x，条纹间距 lambda/(2 n alpha)。

    x 自接触棱边起算。返回 (x, I)。
    """
    x = np.arange(nGrid + 1) * dGrid
    delta = 4 * np.pi * n * alpha * x / dWave
    if reflected:
        delta = delta + np.pi
    return x, wave_add(1, 1, delta)


def wedge_spacing(alpha, dWave, n=1):
    return dWave / (2 * n * alpha)


# ---------------- 分振幅干涉 ----------------
def coherence_length(dWave, dLambda):
    """相干长度 Lc = lambda^2/Delta lambda（Delta lambda 为谱宽 FWHM）。"""
    return dWave ** 2 / dLambda


def michelson_scan(dWave=632.8e-9, dLambda=1e-9, I0=1, nGrid=2000,
                   span=None):
    """迈克尔逊动镜扫描：高斯谱相干包络下的条纹强度随光程差 2d 变化。

    返回 (d, I)，d 为动镜位移；包络 exp(-pi^2 d^2/(ln2 Lc^2))。
    """
    Lc = coherence_length(dWave, dLambda)
    if span is None:
        span = 1.5 * Lc
    d = np.linspace(0, span, nGrid)
    env = np.exp(-np.pi ** 2 * d ** 2 / (np.log(2) * Lc ** 2))
    return d, 2 * I0 * (1 + env * np.cos(4 * np.pi * d / dWave))


def fp_finesse(R):
    """法布里-珀罗精细度 F_finesse = pi sqrt(R)/(1-R)。"""
    return np.pi * np.sqrt(R) / (1 - R)


def fp_etalon(R=0.9, d=1e-3, dWave=632.8e-9, n=1.5, thetaMax=0.05,
              nGrid=500):
    """法布里-珀罗标准具 Airy 透射率随外入射角变化（等倾干涉）。

    delta = 4 pi n d cos(theta_t)/lambda，T = 1/(1+F sin^2(delta/2))。
    返回 (theta, T)。
    """
    theta = np.linspace(0, thetaMax, nGrid)
    ct = np.sqrt(1 - (np.sin(theta) / n) ** 2)
    delta = 4 * np.pi * n * d * ct / dWave
    F = 4 * R / (1 - R) ** 2
    return theta, 1 / (1 + F * np.sin(delta / 2) ** 2)


# ---------------- 时域叠加 ----------------
def superpose_time(f1=440.0, f2=444.0, duration=1.0, nSamples=4000,
                   A1=1.0, A2=1.0):
    """两频率时域叠加（拍频）。返回 (t, y, envelope)。

    envelope = |A1 exp(i2pi f1 t)+A2 exp(i2pi f2 t)|，拍周期 1/|f1-f2|。
    """
    t = np.linspace(0, duration, nSamples)
    y = A1 * np.cos(2 * np.pi * f1 * t) + A2 * np.cos(2 * np.pi * f2 * t)
    env = np.sqrt(A1 ** 2 + A2 ** 2 +
                  2 * A1 * A2 * np.cos(2 * np.pi * (f1 - f2) * t))
    return t, y, env


def standing_wave(x, t, dWave=1.06e-6, f=1.0, A=1.0):
    """驻波 2A sin(kx) cos(omega t)：等幅反向行波叠加。x、t 可广播。"""
    k = 2 * np.pi / dWave
    return 2 * A * np.sin(k * np.asarray(x)) * \
        np.cos(2 * np.pi * f * np.asarray(t))


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    check('wave_add 极值', abs(wave_add(1, 1, 0) - 4) < 1e-12 and
          abs(wave_add(1, 1, np.pi)) < 1e-12)
    check('可见度', abs(visibility(1, 1) - 1) < 1e-12 and
          abs(visibility(1, 0)) < 1e-12 and
          abs(visibility(4, 1) - 0.8) < 1e-12)
    p = [1.0, 2.0, 3.0]
    slit_phase(1e-3, p[0], p[1], p[2])
    check('slit_phase 不改输入', p == [1.0, 2.0, 3.0])
    x, _, I = young(1e-3, 1, dWave=1e-6, nGrid=400, dGrid=1e-5)
    sp = fringe_spacing(1e-3, 1, 1e-6)
    i0 = np.argmin(abs(x))
    ih = np.argmin(abs(x - sp / 2))
    check('杨氏条纹间距', I[i0] > 3.9 and I[ih] < 0.1)
    X, Y, IP = young(1e-3, 1, nGrid=20, dGrid=1e-4, flag='pane')
    check('杨氏双孔形状', IP.shape == (41, 41) and X.shape == (41, 41))
    xm, _, Im = fresnel_mirrors(1e-3, 0.5e-3, dWave=1e-6,
                                nGrid=100, dGrid=1e-5)
    xy, _, Iy = young(2 * 0.5e-3 * np.sin(1e-3), 1, dWave=1e-6,
                      nGrid=100, dGrid=1e-5)
    check('菲涅尔双镜等效', np.allclose(Im, Iy))
    y0, y1 = lloyd_region(1e-4, 1, 1, 3)
    check('洛埃干涉区', abs(y0 - 1e-4 / 2) < 1e-12 and
          abs(y1 - 2e-4) < 1e-12)
    XL, YL, IL = lloyd(nGrid=30, dGrid=2e-6)
    check('洛埃镜半波损失', IL[0, 0] < 0.2 and IL.shape == XL.shape)

    xn, In = n_slit(1e-3, N=2, dWave=1e-6, nGrid=400, dGrid=1e-5)
    sin_t = xn / np.sqrt(xn ** 2 + 1)
    I2a = wave_add(1, 1, 2 * np.pi / 1e-6 * 1e-3 * sin_t)
    check('N=2 双缝解析式', np.allclose(In, I2a, atol=1e-9))
    xn5, In5 = n_slit(1e-3, N=5, dWave=1e-6, nGrid=2000, dGrid=2e-6)
    c = np.argmin(abs(xn5))
    zero = np.argmin(abs(xn5 - 1e-6 / (5 * 1e-3)))
    check('5缝主极大与零点', abs(In5[c] - 25) < 1e-6 and In5[zero] < 1e-3)
    xb, Ib = n_slit(1e-3, N=5, dWave=1e-6, nGrid=2000, dGrid=2e-6, b=5e-4)
    i1b = np.argmin(abs(xb - 1e-3))
    i1n = np.argmin(abs(xn5 - 1e-3))
    check('单缝包络调制', Ib[c] > 24.9 and Ib[i1b] < 0.5 * In5[i1n])

    Xr, Yr, Ir = newton_rings(R=1.0, dWave=600e-9, nGrid=150, dGrid=2e-5)
    cc = Ir.shape[0] // 2
    r2 = newton_radius(2, 1.0, 600e-9)
    i2 = np.argmin(abs(Xr[cc] - r2))
    check('牛顿环中心暗', Ir[cc, cc] < 1e-9)
    check('牛顿环暗环半径', Ir[cc, i2] < 0.05)
    _, _, It = newton_rings(R=1.0, dWave=600e-9, nGrid=50, dGrid=2e-5,
                            reflected=False)
    check('透射牛顿环中心亮', It[50, 50] > 3.99)

    xw, Iw = wedge_fringes(alpha=1e-4, dWave=600e-9, nGrid=600, dGrid=1e-5)
    sw = wedge_spacing(1e-4, 600e-9)
    peaks = np.where((Iw[1:-1] > Iw[:-2]) & (Iw[1:-1] > Iw[2:]))[0] + 1
    check('劈尖条纹间距', abs(np.mean(np.diff(xw[peaks])) - sw) < 0.02 * sw
          and Iw[0] < 1e-9)

    Lc = coherence_length(600e-9, 1e-9)
    check('相干长度', abs(Lc - 3.6e-4) < 1e-12)
    dm, Imch = michelson_scan(600e-9, 1e-9, nGrid=4000)
    check('迈克尔逊零程差', abs(Imch[0] - 4) < 1e-9)
    check('迈克尔逊包络衰减', np.max(Imch[-200:]) < 2.2 and
          np.min(Imch[-200:]) > 1.8)

    R = 0.9
    th, T = fp_etalon(R=R, d=1e-3, dWave=600e-9, n=1.0, thetaMax=0.05,
                      nGrid=4000)
    F = 4 * R / (1 - R) ** 2
    check('FP 峰值透射', abs(T.max() - 1) < 1e-3)
    check('FP 谷值透射', abs(T.min() - 1 / (1 + F)) < 1e-3)
    check('FP 精细度', abs(fp_finesse(R) - np.pi * np.sqrt(R) / (1 - R))
          < 1e-12)

    t, y, env = superpose_time(440, 444, duration=1.0, nSamples=20000)
    check('拍频包络周期', abs(env[0] - 2) < 1e-9 and
          abs(env[np.argmin(abs(t - 0.25))] - 2) < 0.01 and
          env[np.argmin(abs(t - 0.125))] < 0.05)
    check('拍频幅值界限', np.max(abs(y)) <= 2 + 1e-9)
    xs = np.linspace(0, 2e-6, 101)
    ys = standing_wave(xs, 0.0, dWave=1e-6)
    check('驻波节点', abs(ys[0]) < 1e-12 and abs(ys[50]) < 1e-12 and
          abs(standing_wave(0.25e-6, 0.0, dWave=1e-6) - 2) < 1e-9)
    print(f'INTERFERE_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()