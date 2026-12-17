# -*- coding: utf-8 -*-
"""electronCloudCore — 氢样轨道波函数、概率密度与电子云采样实现。"""

from dataclasses import dataclass
import math
import operator

import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.special import eval_genlaguerre, gammaln, lpmv


ANGULAR_MOMENTA = 'spdfgh'
DEFAULT_EXTENT_QUANTILE = 0.9999



def _integer(value, label, low, high):
    try:
        result = operator.index(value)
    except TypeError as exc:
        raise ValueError(f'{label} 必须是整数') from exc
    if isinstance(value, bool) or not low <= result <= high:
        raise ValueError(f'{label} 必须在 {low}~{high} 之间')
    return result


def _finite(value, label, low=None, high=None):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{label} 不是合法数字') from exc
    if not math.isfinite(result):
        raise ValueError(f'{label} 必须是有限数值')
    if low is not None and result < low:
        raise ValueError(f'{label} 不能小于 {low}')
    if high is not None and result > high:
        raise ValueError(f'{label} 不能大于 {high}')
    return result


def orbital(n, l, m, Z=1):
    """校验并返回规范化的 (n, l, m, Z)；长度单位为 Bohr 半径。"""
    n = _integer(n, '主量子数 n', 1, 12)
    l = _integer(l, '角量子数 l', 0, n - 1)
    m = _integer(m, '磁量子数 m', -l, l)
    Z = _integer(Z, '原子序数 Z', 1, 30)
    return n, l, m, Z


def orbital_label(n, l, m):
    """返回实轨道名称，例如 2px、3dz²。"""
    n, l, m, _ = orbital(n, l, m)
    if l == 0:
        return f'{n}s'
    base = ANGULAR_MOMENTA[l] if l < len(ANGULAR_MOMENTA) else f'l{l}'
    names = {
        0: 'z', 1: 'x', -1: 'y', 2: 'xy', -2: 'x²−y²',
        3: 'x(x²−3y²)', -3: 'y(3x²−y²)',
    }
    return f'{n}{base}' + (names.get(m, '') if m else 'z')


def mean_radius(n, l, Z=1):
    """氢样轨道精确平均半径 <r> = (3n²−l(l+1)) a₀/(2Z)。"""
    n, l, _, Z = orbital(n, l, 0, Z)
    return (3 * n * n - l * (l + 1)) / (2.0 * Z)


def energy_ev(n, Z=1):
    """氢样轨道能量 E_n = −13.6 Z²/n² eV。"""
    n, _, _, Z = orbital(n, 0, 0, Z)
    return -13.6 * Z * Z / (n * n)


def radial_wavefunction(n, l, Z, r):
    """氢样径向函数 R_nl(r)，使用 SciPy 广义拉盖尔多项式。"""
    n, l, _, Z = orbital(n, l, 0, Z)
    radius = np.asarray(r, dtype=float)
    if np.any(~np.isfinite(radius)) or np.any(radius < 0):
        raise ValueError('半径必须为有限非负数')
    rho = 2.0 * Z * radius / n
    # 对数阶乘避免高 n 时中间阶乘溢出。
    normalization = ((2 * Z / n) ** 1.5 *
                     math.exp(.5 * (gammaln(n - l) - math.log(2 * n) -
                                    gammaln(n + l + 1))))
    return (normalization * np.exp(-rho / 2) * rho ** l *
            eval_genlaguerre(n - l - 1, 2 * l + 1, rho))


def angular_wavefunction(l, m, theta, phi):
    """实球谐函数：m>0 为 cos(mφ)，m<0 为 sin(|m|φ)，包含 Condon–Shortley 相位。"""
    try:
        l = operator.index(l)
        m = operator.index(m)
    except TypeError as exc:
        raise ValueError('l/m 必须是整数') from exc
    if isinstance(l, bool) or isinstance(m, bool) or not 0 <= l <= 11 or abs(m) > l:
        raise ValueError('球谐函数要求 0≤l≤11 且 |m|≤l')
    polar = np.asarray(theta, dtype=float)
    azimuth = np.asarray(phi, dtype=float)
    if np.any(~np.isfinite(polar)) or np.any(~np.isfinite(azimuth)):
        raise ValueError('角度必须是有限数值')
    order = abs(m)
    normalization = math.exp(.5 * (math.log((2 * l + 1) / (4 * math.pi)) +
                                   gammaln(l - order + 1) -
                                   gammaln(l + order + 1)))
    associated = lpmv(order, l, np.cos(polar))
    if m == 0:
        return normalization * associated
    phase = np.cos(order * azimuth) if m > 0 else np.sin(order * azimuth)
    return math.sqrt(2) * ((-1) ** order) * normalization * associated * phase


def wavefunction(n, l, m, Z, points):
    """在 (...,3) 笛卡尔坐标上求实轨道 ψ；Z=1 时坐标以 a₀ 为单位。"""
    n, l, m, Z = orbital(n, l, m, Z)
    xyz = np.asarray(points, dtype=float)
    if xyz.shape[-1:] != (3,) or np.any(~np.isfinite(xyz)):
        raise ValueError('points 的最后一维必须是三个有限坐标')
    radius = np.linalg.norm(xyz, axis=-1)
    theta = np.arccos(np.clip(xyz[..., 2] / np.maximum(radius, 1e-300), -1, 1))
    phi = np.arctan2(xyz[..., 1], xyz[..., 0])
    return radial_wavefunction(n, l, Z, radius) * angular_wavefunction(l, m, theta, phi)


def probability_density(n, l, m, Z, points):
    """返回 |ψ|²；概率微元为 |ψ|² d³r。"""
    return np.square(wavefunction(n, l, m, Z, points))


def radial_distribution(n, l, Z, r):
    """径向概率密度 P(r)=r²|R_nl(r)|²，满足 ∫P(r)dr=1。"""
    radius = np.asarray(r, dtype=float)
    return radius ** 2 * np.square(radial_wavefunction(n, l, Z, radius))


def distribution_grids(n, l, m, Z=1, size=4097):
    """构造归一化径向/极角逆 CDF 所需的确定性网格。"""
    n, l, m, Z = orbital(n, l, m, Z)
    size = _integer(size, '网格点数', 1025, 16385)
    r_max = (n * n + 12 * n + 20) / Z
    radius = np.linspace(0.0, r_max, size)
    radial_pdf = radial_distribution(n, l, Z, radius)
    radial_cdf = cumulative_trapezoid(radial_pdf, radius, initial=0.0)
    radial_cdf /= radial_cdf[-1]
    mu = np.linspace(-1.0, 1.0, size)
    reference_phi = 0.0 if m >= 0 else math.pi / (2 * abs(m))
    angular_pdf = (2 if m == 0 else 1) * math.pi * np.square(
        angular_wavefunction(l, m, np.arccos(mu), reference_phi))
    angular_cdf = cumulative_trapezoid(angular_pdf, mu, initial=0.0)
    angular_cdf /= angular_cdf[-1]
    return radius, radial_pdf, radial_cdf, mu, angular_pdf, angular_cdf


def default_extent(n, l, Z=1, quantile=DEFAULT_EXTENT_QUANTILE):
    """返回覆盖径向概率 ``quantile`` 分位数的默认显示半径（a₀）。

    使用与逆 CDF 采样相同的确定性径向网格，避免高 n 轨道被固定 ±8a₀ 截断。
    该范围随 n、l、Z 变化；界面可另外纳入样本坐标包络，用户也可手动覆盖。
    """
    n, l, _, Z = orbital(n, l, 0, Z)
    probability = _finite(quantile, '径向概率分位数', 0.0, 1.0)
    if not 0.0 < probability < 1.0:
        raise ValueError('径向概率分位数必须在 0~1 之间')
    radius = np.linspace(0.0, (n * n + 12 * n + 20) / Z, 4097)
    radial_cdf = cumulative_trapezoid(
        radial_distribution(n, l, Z, radius), radius, initial=0.0)
    radial_cdf /= radial_cdf[-1]
    return float(np.interp(probability, radial_cdf, radius))


def density_slice(n, l, m, Z=1, plane='xy', extent=None, size=161):
    """计算过原点的 xy/xz/yz 平面 |ψ|² 网格；默认使用动态概率范围。"""
    if plane not in ('xy', 'xz', 'yz'):
        raise ValueError('plane 必须是 xy、xz 或 yz')
    size = _integer(size, '截面网格点数', 33, 401)
    if extent is None:
        extent = default_extent(n, l, Z)
    extent = _finite(extent, '截面范围', 1e-6)
    axis = np.linspace(-extent, extent, size)
    first, second = np.meshgrid(axis, axis, indexing='xy')
    zeros = np.zeros_like(first)
    coordinates = {'xy': (first, second, zeros), 'xz': (first, zeros, second),
                   'yz': (zeros, first, second)}[plane]
    density = probability_density(n, l, m, Z, np.stack(coordinates, axis=-1))
    density.setflags(write=False)
    return axis, density


def _readonly(*arrays):
    for array in arrays:
        array.setflags(write=False)
    return arrays


@dataclass(frozen=True)
class CloudFrame:
    index: int
    total: int
    count: int
    mean_radius: float
    rms_radius: float
    mean_z: float
    mean_z2: float
    done: bool


@dataclass(frozen=True)
class CloudSample:
    n: int
    l: int
    m: int
    Z: int
    seed: int
    points: np.ndarray
    radii: np.ndarray
    phase: np.ndarray

    def __post_init__(self):
        _readonly(self.points, self.radii, self.phase)


@dataclass(frozen=True)
class CloudModel:
    quantum: tuple
    label: str
    sample: CloudSample
    radius_grid: np.ndarray
    radial_pdf: np.ndarray
    radial_cdf: np.ndarray
    frames: tuple
    extent: float
    exact_mean_radius: float

    def __post_init__(self):
        object.__setattr__(self, 'frames', tuple(self.frames))
        _readonly(self.radius_grid, self.radial_pdf, self.radial_cdf)


def sample_orbitals(n, l, m, count=12000, Z=1, seed=7):
    """用径向/极角逆 CDF 与均匀方位角从 |ψ|² 精确抽样。"""
    n, l, m, Z = orbital(n, l, m, Z)
    count = _integer(count, '采样点数', 1, 200000)
    seed = _integer(seed, '随机种子', 0, 2**32 - 1)
    radius, _, radial_cdf, mu, _, angular_cdf = distribution_grids(n, l, m, Z)
    rng = np.random.default_rng(seed)
    radii = np.interp(rng.random(count), radial_cdf, radius)
    cosine = np.interp(rng.random(count), angular_cdf, mu)
    phi = rng.uniform(0.0, 2 * math.pi, count)
    sine = np.sqrt(np.maximum(0.0, 1.0 - cosine ** 2))
    points = np.column_stack((radii * sine * np.cos(phi),
                              radii * sine * np.sin(phi), radii * cosine))
    phase = np.sign(wavefunction(n, l, m, Z, points))
    _readonly(points, radii, phase)
    return CloudSample(n, l, m, Z, seed, points, radii, phase)


def build_cloud(n, l, m, count=12000, Z=1, seed=7, increment=80):
    """构建采样、解析曲线与逐批累积统计帧。"""
    n, l, m, Z = orbital(n, l, m, Z)
    count = _integer(count, '采样点数', 10, 200000)
    increment = _integer(increment, '每帧新增点数', 1, count)
    sample = sample_orbitals(n, l, m, count, Z, seed)
    radius, radial_pdf, radial_cdf, _, _, _ = distribution_grids(n, l, m, Z)
    radii, points = sample.radii, sample.points
    sum_r = np.concatenate(([0.0], np.cumsum(radii)))
    sum_r2 = np.concatenate(([0.0], np.cumsum(radii ** 2)))
    sum_z = np.concatenate(([0.0], np.cumsum(points[:, 2])))
    sum_z2 = np.concatenate(([0.0], np.cumsum(points[:, 2] ** 2)))
    counts = list(range(0, count, increment)) + [count]
    frames = []
    for index, current in enumerate(counts):
        divisor = max(current, 1)
        frames.append(CloudFrame(
            index, len(counts), current, sum_r[current] / divisor,
            math.sqrt(sum_r2[current] / divisor), sum_z[current] / divisor,
            sum_z2[current] / divisor, current == count))
    return CloudModel((n, l, m, Z), orbital_label(n, l, m), sample,
                      radius, radial_pdf, radial_cdf, tuple(frames),
                      float(np.interp(DEFAULT_EXTENT_QUANTILE, radial_cdf, radius)),
                      mean_radius(n, l, Z))


def animation_frame(model, index):
    if not isinstance(model, CloudModel):
        raise ValueError('model 必须是 CloudModel 实例')
    index = int(index)
    if not 0 <= index < len(model.frames):
        raise IndexError('电子云帧索引越界')
    return model.frames[index]


def _self_test():
    from scipy.integrate import quad

    checks = 0

    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    def rejects(call, message):
        nonlocal checks
        try:
            call()
        except ValueError:
            checks += 1
        else:
            raise AssertionError(message)

    check(orbital_label(2, 1, 1) == '2px' and orbital_label(3, 2, -2) == '3dx²−y²',
          '轨道名称错误')
    check(mean_radius(1, 0) == 1.5 and mean_radius(3, 2) == 10.5,
          '精确平均半径错误')
    check(math.isclose(energy_ev(2, 2), -13.6), '轨道能量错误')
    check(math.isclose(probability_density(1, 0, 0, 1, (0, 0, 0)), 1 / math.pi,
                       rel_tol=1e-12), '1s 原点密度错误')
    expected_2p = math.exp(-1) / (32 * math.pi)
    check(math.isclose(probability_density(2, 1, 0, 1, (0, 0, 1)), expected_2p,
                       rel_tol=1e-12), '2pz 密度公式错误')
    check(angular_wavefunction(1, 1, math.pi / 2, 0) > 0 and
          math.isclose(angular_wavefunction(1, 1, math.pi / 2, math.pi / 2), 0,
                       abs_tol=1e-14), '实 px 轨道相位错误')
    check(probability_density(2, 1, 1, 1, (1, 0, 0)) >
          probability_density(2, 1, 1, 1, (0, 0, 1)), 'px 瓣方向错误')

    for z in (1, 2):
        check(math.isclose(probability_density(1, 0, 0, z, (0, 0, 0)),
                           z ** 3 / math.pi, rel_tol=1e-12), 'Z 缩放错误')

    first = sample_orbitals(1, 0, 0, count=12000, seed=19)
    second = sample_orbitals(1, 0, 0, count=12000, seed=19)
    check(np.array_equal(first.points, second.points), '相同种子采样不可复现')
    check(not first.points.flags.writeable and not first.radii.flags.writeable,
          '采样数组应只读')
    check(first.points.shape == (12000, 3) and np.all(first.radii >= 0),
          '采样坐标错误')
    check(abs(float(first.radii.mean()) - 1.5) < .08,
          '1s 采样平均半径偏离精确值')
    check(np.all(first.phase == 1), '1s 波函数相位应全为正')
    pz = sample_orbitals(2, 1, 0, count=12000, seed=5)
    cosine2 = np.mean((pz.points[:, 2] / pz.radii) ** 2)
    check(abs(float(cosine2) - .6) < .025, '2pz 角度采样偏离 |Y_10|²')
    radius_grid, radial_pdf, radial_cdf, _, _, angular_cdf = distribution_grids(2, 1, 0)
    check(radial_cdf[0] == 0 and radial_cdf[-1] == 1 and
          np.all(np.diff(radial_cdf) >= 0) and angular_cdf[-1] == 1,
          '逆 CDF 网格错误')
    extent_1s = default_extent(1, 0)
    extent_12s = default_extent(12, 0)
    check(extent_1s < 8 < extent_12s and
          math.isclose(default_extent(12, 0, Z=2), extent_12s / 2),
          '默认显示范围未随 n/Z 动态缩放')
    check(default_extent(12, 11) < extent_12s,
          '默认显示范围未考虑角量子数')
    high_axis, high_density = density_slice(12, 0, 0, size=65)
    check(high_axis[0] == -extent_12s and high_axis[-1] == extent_12s and
          high_density.shape == (65, 65), '高轨道默认截面范围错误')
    high_model = build_cloud(12, 0, 0, count=1000, seed=3, increment=137)
    check(high_model.extent == extent_12s and high_model.frames[-1].done and
          float(high_model.sample.radii.max()) <= high_model.extent,
          '高轨道模型默认范围未覆盖采样')
    for plane in ('xy', 'xz', 'yz'):
        axis, density = density_slice(2, 1, 0, plane=plane, extent=4, size=81)
        check(axis.shape == (81,) and density.shape == (81, 81) and
              np.all(density >= 0) and not density.flags.writeable,
              f'{plane} 截面错误')

    model = build_cloud(1, 0, 0, count=1000, seed=3, increment=137)
    check(model.frames[0].count == 0 and model.frames[-1].done and
          model.frames[-1].count == 1000, '累积帧边界错误')
    for current in model.frames:
        radii = model.sample.radii[:current.count]
        wanted = float(radii.mean()) if current.count else 0.0
        check(math.isclose(current.mean_radius, wanted, abs_tol=1e-12),
              '动态读数未跟随当前累计点')
    check(all(f.total == len(model.frames) for f in model.frames), '帧总数错误')
    try:
        animation_frame(model, -1)
    except IndexError:
        checks += 1
    else:
        raise AssertionError('负帧索引未拒绝')

    for call in (
        lambda: orbital(0, 0, 0), lambda: orbital(2, 2, 0),
        lambda: orbital(2, 1, 2), lambda: orbital(1, 0, 0, 0),
        lambda: radial_wavefunction(1, 0, 1, (-1,)),
        lambda: wavefunction(1, 0, 0, 1, (1, 2)),
        lambda: probability_density(1, 0, 0, 1, (np.nan, 0, 0)),
        lambda: sample_orbitals(1, 0, 0, count=0),
        lambda: density_slice(1, 0, 0, plane='bad'),
        lambda: default_extent(1, 0, quantile=1),
        lambda: build_cloud(1, 0, 0, count=20, increment=0),
    ):
        rejects(call, '非法输入未拒绝')
    print(f'ELECTRONCLOUD_SELFTEST_OK {checks}')


if __name__ == '__main__':
    _self_test()
