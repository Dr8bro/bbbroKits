"""spectrum — 波长/颜色与辐射谱核心，纯 numpy，无 GUI 依赖。

涵盖：
- 普朗克黑体辐射 planck、维恩位移 wien_peak、斯特藩-玻尔兹曼常数
- CIE 1931 配色函数解析拟合 cie_cmfs（Wyman 2013 分段高斯）
- 色度坐标 xyz_to_xy、单色光 wavelength_xy、黑体 blackbody_xy
- 普朗克轨迹 planckian_locus、sRGB 色域 srgb_gamut_xy
- 色度->sRGB xy_to_rgb（含伽马）、sRGB 线性化互转
- 波长->RGB 近似 wavelength_rgb（使用通用分段颜色插值）
- CIE 单色光 monochromatic_rgb
- 六类氢原子线系 hydrogen_lines / series_limit（含示意相对强度）
- 颜色叠加 mix_xyz / mix_rgb（加色混合）

配套动图视图见 spectrumGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '波长颜色与辐射谱：黑体/色度图/六类氢原子线系/加色混合',
    'features': ['CIE 色度图与 sRGB 色域', '黑体辐射与普朗克轨迹',
                 '六类氢原子线系、示意相对强度与加色混合'],
}
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from colorKit import piecewise_rgb

trapezoid = np.trapezoid if hasattr(np, 'trapezoid') else np.trapz


C = 299792458.0
K_B = 1.380649e-23       # J/K
H_PLANCK = 6.62607015e-34  # Js
SIGMA_SB = 5.670374419e-8  # W/(m^2 K^4)
WIEN_B = 2.8977719e-3    # m K
R_H = 1.09677583e7     # 氢里德伯常量（约化质量修正）1/m
N_AIR = 1.000277       # 可见光波段空气折射率（真空波长->空气波长）
D65_XY = (0.3127, 0.3290)
_WAVE_STOPS = (380, 440, 490, 510, 580, 645, 780)
_WAVE_COLORS = ((1, 0, 1), (0, 0, 1), (0, 1, 1), (0, 1, 0),
                (1, 1, 0), (1, 0, 0), (1, 0, 0))
_WAVE_FADES = ((380, 420, 0.3, 1.0), (700, 780, 1.0, 0.3))


def wavelength_rgb(dWave_nm, maxPix=255, gamma=1.0):
    """可见光波长(nm) -> RGB 近似；不可见光返回 (0,0,0)。"""
    return piecewise_rgb(dWave_nm, _WAVE_STOPS, _WAVE_COLORS,
                         max_value=maxPix, gamma=gamma, fades=_WAVE_FADES)


# ---------------- 黑体辐射 ----------------
def planck(dWave, T):
    """普朗克光谱辐射亮度 B_lambda (W m^-3 sr^-1)，dWave 单位 m。"""
    dWave = np.asarray(dWave, dtype=float)
    with np.errstate(over='ignore', divide='ignore'):
        x = H_PLANCK * C / (dWave * K_B * T)
        return 2 * H_PLANCK * C ** 2 / dWave ** 5 / np.expm1(x)


def wien_peak(T):
    """维恩位移定律峰值波长 lambda_max = b/T (m)。"""
    return WIEN_B / T


def blackbody_xyz(T, nSamples=401):
    """黑体在可见光波段 (380-780nm) 的 CIE XYZ 三刺激值。"""
    lam = np.linspace(380e-9, 780e-9, nSamples)
    B = planck(lam, T)
    cm = cie_cmfs(lam * 1e9)
    return np.array([trapezoid(B * c, lam) for c in cm])


def blackbody_xy(T):
    return xyz_to_xy(*blackbody_xyz(T))


def planckian_locus(Tmin=1000.0, Tmax=25000.0, n=120):
    """普朗克轨迹：黑体色度随温度 (K) 的轨迹，返回 (T, xs, ys)。"""
    T = np.linspace(Tmin, Tmax, n)
    xy = np.array([blackbody_xy(t) for t in T])
    return T, xy[:, 0], xy[:, 1]


# ---------------- CIE 配色函数 ----------------
def _g(x, mu, s1, s2):
    s = np.where(x < mu, s1, s2)
    return np.exp(-(x - mu) ** 2 / (2 * s ** 2))


def cie_cmfs(lam_nm):
    """CIE 1931 2° 配色函数 (x_bar, y_bar, z_bar)，Wyman 2013 拟合。"""
    x = np.asarray(lam_nm, dtype=float)
    xb = 1.056 * _g(x, 599.8, 37.9, 31.0) + \
        0.362 * _g(x, 442.0, 16.0, 26.7) - \
        0.065 * _g(x, 501.1, 20.4, 26.2)
    yb = 0.821 * _g(x, 568.8, 46.9, 40.5) + \
        0.286 * _g(x, 530.9, 16.3, 31.1)
    zb = 1.217 * _g(x, 437.0, 11.8, 36.0) + \
        0.681 * _g(x, 459.0, 26.0, 13.8)
    return xb, yb, zb


def xyz_to_xy(X, Y, Z):
    """XYZ -> 色度坐标 (x, y)。"""
    s = X + Y + Z
    if s <= 0:
        return 0.0, 0.0
    return float(X / s), float(Y / s)


def wavelength_xy(lam_nm):
    """单色光的色度坐标（光谱轨迹，CIE 1931 标准表插值）。"""
    x = np.interp(lam_nm, _LOCUS_NM, _LOCUS_X)
    y = np.interp(lam_nm, _LOCUS_NM, _LOCUS_Y)
    return float(x), float(y)


def spectral_locus(n=401):
    """光谱轨迹稠密采样 (xs, ys)，380-780 nm。"""
    lam = np.linspace(380, 780, n)
    return (np.interp(lam, _LOCUS_NM, _LOCUS_X),
            np.interp(lam, _LOCUS_NM, _LOCUS_Y))


# CIE 1931 2° 光谱轨迹色度坐标标准表（10 nm 步长）；
# 解析配色函数拟合在红/紫端尾部失真，色度一律以此表为准。
_LOCUS_NM = np.arange(380, 781, 10)
_LOCUS_X = np.array([
    0.1741, 0.1740, 0.1733, 0.1726, 0.1714, 0.1689, 0.1644, 0.1566,
    0.1440, 0.1241, 0.0913, 0.0454, 0.0082, 0.0139, 0.0743, 0.1547,
    0.2296, 0.3016, 0.3731, 0.4441, 0.5125, 0.5752, 0.6270, 0.6658,
    0.6915, 0.7079, 0.7190, 0.7250, 0.7283, 0.7300, 0.7311, 0.7320,
    0.7347, 0.7347, 0.7347, 0.7347, 0.7347, 0.7347, 0.7347, 0.7347,
    0.7347])
_LOCUS_Y = np.array([
    0.0050, 0.0050, 0.0048, 0.0048, 0.0051, 0.0069, 0.0109, 0.0177,
    0.0297, 0.0578, 0.1327, 0.2950, 0.5384, 0.7502, 0.8338, 0.8059,
    0.7543, 0.6923, 0.6245, 0.5547, 0.4866, 0.4242, 0.3725, 0.3340,
    0.3083, 0.2920, 0.2809, 0.2750, 0.2717, 0.2700, 0.2689, 0.2680,
    0.2653, 0.2653, 0.2653, 0.2653, 0.2653, 0.2653, 0.2653, 0.2653,
    0.2653])


def srgb_gamut_xy():
    """sRGB 三基色与 D65 白点色度，返回 dict。"""
    return {'R': (0.64, 0.33), 'G': (0.30, 0.60), 'B': (0.15, 0.06),
            'W': D65_XY}


# ---------------- sRGB 转换 ----------------
_M_XYZ2RGB = np.array([[3.2406, -1.5372, -0.4986],
                       [-0.9689, 1.8758, 0.0415],
                       [0.0557, -0.2040, 1.0570]])


def _gamma(c):
    c = np.clip(c, 0, 1)
    return np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055,
                    12.92 * c)


def _degamma(c):
    c = np.clip(c, 0, 1)
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4,
                    c / 12.92)


def xy_to_rgb(x, y, Y=1.0):
    """色度 (x,y) 亮度 Y -> sRGB (0..1)，超色域分量截断。"""
    if y <= 0:
        return (0.0, 0.0, 0.0)
    X, Z = x / y * Y, (1 - x - y) / y * Y
    rgb = _M_XYZ2RGB @ np.array([X, Y, Z])
    return tuple(float(v) for v in _gamma(rgb))


def rgb_to_linear(rgb):
    return _degamma(np.asarray(rgb, dtype=float))


def linear_to_rgb(lin):
    return tuple(float(v) for v in _gamma(np.asarray(lin, dtype=float)))


def monochromatic_rgb(lam_nm):
    """单色光波长 (nm) -> sRGB (0..1)，可见范围外返回黑色。"""
    if not 380 <= lam_nm <= 780:
        return (0.0, 0.0, 0.0)
    x, y = wavelength_xy(lam_nm)
    return xy_to_rgb(x, y)


# ---------------- 原子谱线 ----------------
# dict 的插入顺序即线系展示顺序：Lyman 到 Humphreys。
SERIES = {
    'lyman': {'label': '赖曼系', 'lower': 1, 'color': '#0072B2'},
    'balmer': {'label': '巴耳末系', 'lower': 2, 'color': '#D55E00'},
    'paschen': {'label': '帕邢系', 'lower': 3, 'color': '#009E73'},
    'brackett': {'label': '布拉开系', 'lower': 4, 'color': '#CC79A7'},
    'pfund': {'label': '普丰德系', 'lower': 5, 'color': '#E69F00'},
    'humphreys': {'label': '汉弗莱斯系', 'lower': 6, 'color': '#56B4E9'},
}


def hydrogen_lines(lower=2, nMax=9):
    """氢原子线系：返回 [(n, wavelength_nm, relative_intensity), ...]。

    n 从 lower+1 到 nMax（含端点），波长使用 R_H 与 N_AIR 空气折射修正。
    相对强度沿用巴耳末示意规则 (lower/n)^3；这是跨线系归一化前的
    示意强度，不是精确爱因斯坦系数。
    """
    out = []
    for n in range(lower + 1, nMax + 1):
        lam = 1 / (R_H * (1 / lower ** 2 - 1 / n ** 2)) / N_AIR
        out.append((n, lam * 1e9, (lower / n) ** 3))
    return out


def series_limit(lower):
    """氢原子线系下能级为 lower 时的系限空气波长 (nm)。"""
    return 1 / (R_H / lower ** 2) / N_AIR * 1e9


def balmer_lines(nMax=9):
    """氢巴尔末系 (n>=3 -> 2)：返回 [(n, lambda_nm), ...]，空气波长。"""
    return [(n, lam) for n, lam, _ in hydrogen_lines(lower=2, nMax=nMax)]


def balmer_limit():
    """巴尔末系限波长 (nm，空气)。"""
    return series_limit(2)


# ---------------- 加色混合 ----------------
def mix_xyz(xyzs, weights=None):
    """XYZ 三刺激值加权叠加（加色混合）。"""
    xyzs = np.asarray(xyzs, dtype=float)
    w = np.ones(len(xyzs)) if weights is None else \
        np.asarray(weights, dtype=float)
    return np.sum(xyzs * w[:, None], axis=0)


def mix_rgb(rgbs, weights=None):
    """sRGB 颜色在线性空间加权平均，返回 sRGB。"""
    lin = np.array([rgb_to_linear(c) for c in rgbs])
    w = np.ones(len(lin)) if weights is None else \
        np.asarray(weights, dtype=float)
    w = w / w.sum()
    return linear_to_rgb(np.sum(lin * w[:, None], axis=0))


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    check('维恩位移', abs(wien_peak(5800) * 1e9 - 499.6) < 0.5)
    lam = np.linspace(100e-9, 3e-6, 4000)
    B = planck(lam, 5800)
    check('普朗克峰位', abs(lam[np.argmax(B)] - wien_peak(5800)) <
          0.02 * wien_peak(5800))
    check('普朗克温度单调', np.all(planck(500e-9, 6000) >
          planck(500e-9, 5000)))
    lw = np.logspace(-9, -3, 40000)
    tot = trapezoid(np.pi * planck(lw, 300), lw)
    check('斯特藩-玻尔兹曼', abs(tot - SIGMA_SB * 300 ** 4) <
          0.01 * SIGMA_SB * 300 ** 4)

    lm = np.linspace(380, 780, 801)
    xb, yb, zb = cie_cmfs(lm)
    check('y_bar 峰值', abs(lm[np.argmax(yb)] - 555) < 6 and
          abs(yb.max() - 1) < 0.05)
    check('配色函数非负', xb.min() > -0.01 and yb.min() >= 0 and
          zb.min() >= 0)
    x555, y555 = wavelength_xy(555)
    check('555nm 色度', y555 > 0.5 and 0.2 < x555 < 0.4)
    check('光谱轨迹红端', abs(wavelength_xy(700)[0] - 0.7347) < 1e-9 and
          abs(wavelength_xy(700)[1] - 0.2653) < 1e-9)
    check('光谱轨迹紫端', abs(wavelength_xy(380)[0] - 0.1741) < 1e-9 and
          abs(wavelength_xy(380)[1] - 0.0050) < 1e-9)
    xd, yd = blackbody_xy(6500)
    check('6500K 近 D65', abs(xd - D65_XY[0]) < 0.02 and
          abs(yd - D65_XY[1]) < 0.02)
    T, xs, ys = planckian_locus(n=30)
    check('普朗克轨迹红->蓝', xs[0] > xs[-1] and ys[0] > 0.3)
    rgb = xy_to_rgb(*D65_XY)
    check('D65 -> 白', all(abs(v - 1) < 0.02 for v in rgb))
    rg = xy_to_rgb(0.30, 0.60)
    check('绿色度主 G', rg[1] > rg[0] and rg[1] > rg[2])
    lin = rgb_to_linear((0.5, 0.5, 0.5))
    back = linear_to_rgb(lin)
    check('伽马往返', np.allclose(back, 0.5, atol=1e-9))

    check('波长颜色', wavelength_rgb(550)[1] > wavelength_rgb(550)[0] and
          wavelength_rgb(650)[0] > wavelength_rgb(650)[1] and
          wavelength_rgb(800) == (0, 0, 0))

    mono_rgb = np.array([monochromatic_rgb(l) for l in (380, 450, 532, 650, 780)])
    check('单色光 RGB 有限且归一化', mono_rgb.shape == (5, 3) and
          np.all(np.isfinite(mono_rgb)) and
          np.all((mono_rgb >= 0) & (mono_rgb <= 1)))
    blue = monochromatic_rgb(450)
    red = monochromatic_rgb(650)
    check('单色光可见光颜色', blue[2] > blue[1] and red[0] > red[1])
    check('长波单色光保持红色', all(
        rgb[0] > .95 and rgb[1] < .05 and rgb[2] < .05
        for rgb in (monochromatic_rgb(l) for l in (750, 760, 770, 780))))
    check('单色光不可见返回黑', monochromatic_rgb(379) == (0.0, 0.0, 0.0) and
          monochromatic_rgb(781) == (0.0, 0.0, 0.0))

    series_keys = ('lyman', 'balmer', 'paschen', 'brackett', 'pfund', 'humphreys')
    check('六线系有序元数据', tuple(SERIES) == series_keys and
          [SERIES[k]['lower'] for k in series_keys] == list(range(1, 7)) and
          all(SERIES[k]['label'] and isinstance(SERIES[k]['color'], str)
              for k in series_keys))
    limits = np.array([series_limit(SERIES[k]['lower']) for k in series_keys])
    reference_limits = [91.151, 364.604, 820.360, 1458.417, 2278.777, 3281.439]
    check('六线系极限波长', np.allclose(limits, reference_limits, atol=0.001))
    check('六线系极限单调', np.all(np.diff(limits) > 0))
    wrapped = balmer_lines(9)
    check('巴耳末包装兼容', all(len(line) == 2 for line in wrapped) and
          np.allclose(wrapped, [(n, lam) for n, lam, _ in hydrogen_lines()]) and
          balmer_limit() == series_limit(2))
    all_lines = [hydrogen_lines(info['lower'], info['lower'] + 2)
                 for info in SERIES.values()]
    check('氢谱线 n 范围', all([line[0] for line in lines] ==
          [info['lower'] + 1, info['lower'] + 2]
          for lines, info in zip(all_lines, SERIES.values())))
    check('氢谱线强度为正且符合示意规则', all(
        np.isclose(line[2], (info['lower'] / line[0]) ** 3) and line[2] > 0
        for lines, info in zip(all_lines, SERIES.values()) for line in lines))

    bl = dict(balmer_lines(6))
    check('H alpha', abs(bl[3] - 656.3) < 0.2)
    check('H beta', abs(bl[4] - 486.1) < 0.2)
    check('巴尔末系限', abs(balmer_limit() - 364.6) < 0.2)
    check('巴尔末单调', all(bl[n] > bl[n + 1] for n in (3, 4, 5)))

    xyzR = np.array(cie_cmfs(650))
    xyzG = np.array(cie_cmfs(530))
    m = mix_xyz([xyzR, xyzG])
    check('XYZ 线性叠加', np.allclose(m, xyzR + xyzG))
    mr = mix_rgb([(1, 0, 0), (0, 1, 0)])
    check('红绿等量混合偏黄', mr[0] > 0.4 and mr[1] > 0.4 and mr[2] < 0.1)
    check('权重混合端点', np.allclose(mix_rgb([(1, 0, 0), (0, 0, 1)],
          [1, 0]), (1, 0, 0), atol=1e-9))
    print(f'SPECTRUM_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()