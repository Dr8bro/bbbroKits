"""diffraction — 单帧衍射与傅里叶光学核心，纯 numpy，无 GUI 依赖。

涵盖：
- 网格与孔径：axes/grid、矩形/圆/多边形掩模、波带片、光栅、高斯光束
- 基尔霍夫直接积分 kirchhoff
- 自由传播 fresnel_propagate：单 FFT / 双 FFT / 角谱 / 菲涅尔卷积
- 菲涅尔数 fresnel_number、艾里斑半径 airy_radius
- 薄透镜相位 lens_phase、透镜傅里叶变换 fraunhofer_lens
- 掩模+透镜+传播序列系统 FourierSystem
- 单缝夫琅禾费解析图样 single_slit_pattern

配套视图见 diffractionGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '单帧衍射工作台：四种传播算法+基尔霍夫/透镜傅里叶',
    'features': ['角谱/菲涅尔/夫琅禾费/基尔霍夫传播', '透镜傅里叶变换面', '多算法耗时对比'],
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


# ---------------- 网格与孔径 ----------------
def axes(n, dx):
    """以 0 为中心、半宽 n 格的坐标轴，共 2n+1 点。"""
    return np.arange(-n, n + 1, dtype=float) * dx


def grid(n, dx):
    return np.meshgrid(axes(n, dx), axes(n, dx))


def rect_mask(x, y, wx, wy):
    return ((np.abs(x) <= wx / 2) & (np.abs(y) <= wy / 2)).astype(float)


def circle_mask(x, y, r):
    return (x ** 2 + y ** 2 <= r ** 2).astype(float)


def polygon_mask(x, y, points):
    """偶奇规则的多边形掩模（向量化射线 casting）。"""
    inside = np.zeros(np.shape(x), dtype=bool)
    pts = list(points)
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if y1 == y2:
            continue
        cond = ((y1 > y) != (y2 > y)) & \
               (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
        inside ^= cond
    return inside.astype(float)


def zone_plate_mask(x, y, dWave, f, kind='amp'):
    """菲涅尔波带片：环带边界 r_n^2 = n lambda f（近轴）。

    kind='amp' 振幅型（奇数带透光）；'phase' 相位型（偶数带附加 pi）。
    """
    n = np.floor((x ** 2 + y ** 2) / (dWave * f)).astype(int) + 1
    odd = n % 2 == 1
    if kind == 'phase':
        return np.where(odd, 1.0, -1.0).astype(complex)
    return odd.astype(float)


def grating_mask(x, y, period, duty=0.5, axis='x', dx=None):
    """朗奇光栅：周期 period、占空比 duty 的透射条纹（缝中心对齐网格原点）。

    dx 给定时按像素面积平均（抗锯齿），避免粗网格下二值采样混叠。
    """
    v = x if axis == 'x' else y
    phi = np.mod(v + duty * period / 2, period) / period
    if dx is None:
        return (phi < duty).astype(float)
    w = dx / period

    def cum(t):
        k = np.floor(t)
        return k * duty + np.clip(t - k, 0, duty)

    return (cum(phi + w) - cum(phi)) / w


def gaussian_field(x, y, w0, R=None, dWave=1.06e-6):
    """基模高斯光束复振幅 exp(-r^2/w0^2)，可选曲率半径 R 的球面相位。"""
    r2 = x ** 2 + y ** 2
    u = np.exp(-r2 / w0 ** 2).astype(complex)
    if R:
        u *= np.exp(-1j * np.pi / (dWave * R) * r2)
    return u


# ---------------- 衍射积分与传播 ----------------
def kirchhoff(xh, yh, mask, xs, ys, dSource, dScreen, dWave):
    """基尔霍夫-菲涅尔直接积分。mask 为孔面透过率，点光源在孔前 dSource。"""
    k = 2 * np.pi / dWave
    s = np.sqrt(xh ** 2 + yh ** 2 + dSource ** 2)
    dA = abs((xh[0, 1] - xh[0, 0]) * (yh[1, 0] - yh[0, 0]))
    xf, yf = xs.ravel(), ys.ravel()
    out = np.empty(xf.size, dtype=complex)
    step = 4096
    for i in range(0, xf.size, step):
        xc, yc = xf[i:i + step], yf[i:i + step]
        r = np.sqrt((xc[:, None] - xh.ravel()[None, :]) ** 2 +
                    (yc[:, None] - yh.ravel()[None, :]) ** 2 + dScreen ** 2)
        incl = 0.5 * (dSource / s.ravel()[None, :] + dScreen / r)
        out[i:i + step] = np.sum(
            mask.ravel()[None, :] * np.exp(1j * k * (s.ravel()[None, :] + r))
            * incl / (s.ravel()[None, :] * r), axis=1) * dA / (1j * dWave)
    return out.reshape(xs.shape)


def fresnel_propagate(u, dx, z, dWave, method='d'):
    """自由空间传播。返回 (场, 输出网格间距)。

    method: 's' 单 FFT（输出间距由采样关系决定）；'d' 双 FFT 菲涅尔传递函数；
            'a' 角谱（含倏逝波衰减）；'t' 菲涅尔卷积（零填充线性卷积）。
    'd'/'a'/'t' 保持输入网格。
    """
    u = np.asarray(u, dtype=complex)
    N = u.shape[0]
    k = 2 * np.pi / dWave
    if method == 's':
        dxo = dWave * z / (N * dx)
        xi = (np.arange(N) - N // 2) * dx
        xo = (np.arange(N) - N // 2) * dxo
        XI, YI = np.meshgrid(xi, xi)
        XO, YO = np.meshgrid(xo, xo)
        chirp_in = np.exp(1j * k / (2 * z) * (XI ** 2 + YI ** 2))
        out = np.exp(1j * k * z) / (1j * dWave * z) * \
            np.exp(1j * k / (2 * z) * (XO ** 2 + YO ** 2)) * \
            np.fft.fftshift(np.fft.fft2(np.fft.ifftshift(u * chirp_in))) * dx * dx
        return out, dxo
    if method == 't':
        M = 2 * N - 1
        d = (np.arange(M) - M // 2) * dx
        X, Y = np.meshgrid(d, d)
        h = np.exp(1j * k * z) / (1j * dWave * z) * \
            np.exp(1j * k * (X ** 2 + Y ** 2) / (2 * z)) * dx * dx
        pad = N + M - 1
        c = np.fft.ifft2(np.fft.fft2(u, s=(pad, pad)) *
                         np.fft.fft2(h, s=(pad, pad)))
        return c[N - 1:2 * N - 1, N - 1:2 * N - 1], dx
    f = np.fft.fftfreq(N, dx)
    FX, FY = np.meshgrid(f, f)
    if method == 'd':
        H = np.exp(1j * k * z - 1j * np.pi * dWave * z * (FX ** 2 + FY ** 2))
    elif method == 'a':
        q = 1 - (dWave * FX) ** 2 - (dWave * FY) ** 2
        prop = q > 0
        qs = np.where(prop, q, 1.0)
        qe = np.where(prop, 0.0, -q)
        H = np.where(prop, np.exp(1j * k * z * np.sqrt(qs)),
                     np.exp(-k * z * np.sqrt(qe)))
    else:
        raise ValueError(f'未知传播方法: {method}')
    return np.fft.ifft2(np.fft.fft2(u) * H), dx


def fresnel_number(a, L, dWave):
    """菲涅尔数 N_F = a^2/(lambda L)。"""
    return a ** 2 / (dWave * L)


def airy_radius(f, D, dWave):
    """艾里斑第一暗环半径 r = 1.22 lambda f/D。"""
    return 1.22 * dWave * f / D


def single_slit_pattern(b, dWave, dScreen=1, nGrid=500, dGrid=1e-4):
    """单缝夫琅禾费解析强度 sinc^2(b x/(lambda z))，中心归一为 1。"""
    x = axes(nGrid, dGrid)
    return x, np.sinc(b * x / (dWave * dScreen)) ** 2


# ---------------- 傅里叶光学 ----------------
def lens_phase(x, y, k, f, flag='c'):
    """薄透镜透过率相位。flag: 'c' 球面, 'x'/'y' 柱面。"""
    r2 = {'c': x ** 2 + y ** 2, 'x': x ** 2, 'y': y ** 2}[flag]
    return np.exp(-1j * k / (2 * f) * r2)


def fraunhofer_lens(u, dx, f, dWave, flag='c'):
    """透镜后焦面场 = 入射场的缩放傅里叶变换（单 FFT，z=f）。

    返回 (U, dxo)，dxo = lambda f/(N dx)。
    """
    N = u.shape[0]
    x, y = grid(N // 2, dx)
    u = np.asarray(u, dtype=complex) * lens_phase(x, y, 2 * np.pi / dWave,
                                                 f, flag)
    return fresnel_propagate(u, dx, f, dWave, 's')


class FourierSystem:
    """掩模/透镜/自由传播序列。add 的 z 为到上一元件的距离。"""

    def __init__(self, n, dx):
        self.n, self.dx = n, dx
        self.x, self.y = grid(n, dx)
        self.elements = []

    def add(self, z, mask=None, f=None, flag='c'):
        self.elements.append({'z': z, 'mask': mask, 'f': f, 'flag': flag})

    def remove(self, i):
        del self.elements[i]

    def clear(self):
        self.elements = []

    def run(self, u, dWave, method='d'):
        dx = self.dx
        k = 2 * np.pi / dWave
        for e in self.elements:
            if e['z']:
                u, dx = fresnel_propagate(u, dx, e['z'], dWave, method)
            if e['mask'] is not None:
                u = u * e['mask']
            if e['f']:
                u = u * lens_phase(self.x, self.y, k, e['f'], e['flag'])
        return u, dx


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    n = 80
    xg, yg = grid(n, 1e-5)
    u = circle_mask(xg, yg, 3e-4) * np.exp(-((xg / 4e-4) ** 2 +
                                            (yg / 4e-4) ** 2))
    for m in ('d', 'a'):
        v, dxo = fresnel_propagate(u, 1e-5, 0.05, 1e-6, m)
        check(f'传播{m} 能量守恒', abs(np.sum(abs(v) ** 2) -
              np.sum(abs(u) ** 2)) < 1e-6 * np.sum(abs(u) ** 2))
    ug = gaussian_field(xg, yg, 2e-4)
    vt, _ = fresnel_propagate(ug, 1e-5, 0.05, 1e-6, 't')
    check('传播t 能量守恒', abs(np.sum(abs(vt) ** 2) -
          np.sum(abs(ug) ** 2)) < 1e-6 * np.sum(abs(ug) ** 2))
    zR = np.pi * (2e-4) ** 2 / 1e-6
    w = 2e-4 * np.sqrt(1 + (0.05 / zR) ** 2)
    ana = (2e-4 / w) * np.exp(-(xg ** 2 + yg ** 2) / w ** 2) * \
        np.exp(1j * (2 * np.pi / 1e-6 * 0.05 - np.arctan(0.05 / zR) +
                     2 * np.pi / 1e-6 * (xg ** 2 + yg ** 2) /
                     (2 * (0.05 + zR ** 2 / 0.05))))
    check('卷积法对解析高斯光束', np.max(abs(vt - ana)) /
          np.max(abs(ana)) < 1e-6)
    check('高斯光束 1/e^2 半径', abs(abs(ug[80, 100]) ** 2 - np.exp(-2))
          < 1e-3 and abs(ug[80, 80] - 1) < 1e-12)
    dxs = np.sqrt(1e-6 * 0.05 / (2 * n + 1))
    xs, ys = grid(n, dxs)
    us = gaussian_field(xs, ys, 2e-4)
    vs, _ = fresnel_propagate(us, dxs, 0.05, 1e-6, 's')
    vd, _ = fresnel_propagate(us, dxs, 0.05, 1e-6, 'd')
    err = np.max(abs(vs - vd)) / np.max(abs(vd))
    check('单FFT与双FFT一致', err < 0.05)

    xh, yh = grid(20, 5e-5)
    mh = rect_mask(xh, yh, 2e-4, 2e-4)
    xs2, ys2 = grid(40, 2e-4)
    Uk = kirchhoff(xh, yh, mh, xs2, ys2, 0.1, 1.0, 1e-6)
    Ik = abs(Uk) ** 2
    c = Ik.shape[0] // 2
    check('基尔霍夫对称与中心亮', Ik[c, c] == Ik.max() and
          np.allclose(Ik, Ik[::-1, :], atol=1e-9 * Ik.max()) and
          np.allclose(Ik, Ik[:, ::-1], atol=1e-9 * Ik.max()))

    fs = FourierSystem(100, 2e-5)
    xf, yf = fs.x, fs.y
    ap = circle_mask(xf, yf, 1e-3)
    fs.add(0, mask=ap, f=0.2)
    fs.add(0.2)
    uf, _ = fs.run(np.ones_like(xf), 1e-6, 't')
    If = abs(uf) ** 2
    check('透镜会聚', np.unravel_index(np.argmax(If), If.shape) ==
          (If.shape[0] // 2, If.shape[1] // 2) and If.max() > 100)

    nz = 150
    xz, yz = grid(nz, 1e-5)
    zp = zone_plate_mask(xz, yz, 1e-6, 0.05)
    check('波带片二值与占空', set(np.unique(zp)) <= {0.0, 1.0} and
          0.3 < zp.mean() < 0.7)
    uz, _ = fresnel_propagate(zp.astype(complex), 1e-5, 0.05, 1e-6, 't')
    Iz = abs(uz) ** 2
    cz = Iz.shape[0] // 2
    check('波带片聚焦', np.unravel_index(np.argmax(Iz), Iz.shape) ==
          (cz, cz) and Iz[cz, cz] > 20 * Iz.mean())
    zpp = zone_plate_mask(xz, yz, 1e-6, 0.05, kind='phase')
    upz, _ = fresnel_propagate(zpp, 1e-5, 0.05, 1e-6, 't')
    Ipz = abs(upz) ** 2
    check('相位波带片更亮', Ipz[cz, cz] > Iz[cz, cz])

    gm = grating_mask(xz, yz, 2e-4, duty=0.4)
    check('光栅占空比', abs(gm.mean() - 0.4) < 0.02 and
          set(np.unique(gm)) <= {0.0, 1.0})
    gmy = grating_mask(xz, yz, 2e-4, duty=0.4, axis='y')
    check('光栅方向', np.allclose(gmy, gm.T))

    ns = 200
    xsl, ysl = grid(ns, 1e-5)
    usl = rect_mask(xsl, ysl, 2e-4, 4e-3).astype(complex)
    Uf, dxo = fraunhofer_lens(usl, 1e-5, 0.2, 1e-6)
    Ifl = abs(Uf) ** 2
    cf = Ifl.shape[0] // 2
    x0 = 1e-6 * 0.2 / 2e-4
    i0 = int(round(x0 / dxo))
    check('透镜傅里叶单缝零点', np.argmax(Ifl[cf]) == cf and
          Ifl[cf, cf + i0] < 0.01 * Ifl[cf, cf] and
          abs(dxo - 1e-6 * 0.2 / (401 * 1e-5)) < 1e-15)
    xa, Ia = single_slit_pattern(2e-4, 1e-6, 1, nGrid=500, dGrid=1e-5)
    iz = np.argmin(abs(xa - 5e-3))
    check('单缝解析图样', abs(Ia[500] - 1) < 1e-12 and Ia[iz] < 1e-6)
    check('艾里斑半径', abs(airy_radius(0.2, 2e-3, 1e-6) -
          1.22e-4) < 1e-12)

    xm, ym = grid(10, 1.0)
    pm = polygon_mask(xm, ym, [(-5, -5), (5, -5), (0, 5)])
    check('多边形掩模', pm[10, 10] == 1 and pm[0, 0] == 0 and
          40 < pm.sum() < 60)
    print(f'DIFFRACTION_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()