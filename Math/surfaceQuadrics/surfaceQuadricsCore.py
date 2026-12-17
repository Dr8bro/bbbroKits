# -*- coding: utf-8 -*-
"""surfaceQuadricsCore — 二次曲面的截面/母线生成机制，纯 NumPy 数学核心。

本模块不导入 Tk、Matplotlib 或 surfaceQuadricsDict。预设目录与 GUI 文案由
surfaceQuadricsDict 提供；本模块的公开计算函数只接受 Preset 实例。
make_frame() 返回冻结的 Frame：完整参考网格、按进度增长的网格、随进度运动的
截面/母线/当前点、方程、读数和有限坐标范围。所有数组在快照中设为只读。
"""
from dataclasses import dataclass
import math

import numpy as np


__all__ = [
    'TAU', 'K_MIN', 'K_MAX', 'Parameter', 'Preset', 'Mesh', 'Layer', 'Frame',
    'default_params', 'classify_family', 'forbidden_interval',
    'family_radius_squared', 'validate_params', 'equation_residual', 'make_frame',
]


TAU = 2.0 * math.pi
K_MIN, K_MAX = -1.25, 1.25


@dataclass(frozen=True)
class Parameter:
    key: str
    label: str
    default: float
    rule: str = 'positive'


@dataclass(frozen=True)
class Preset:
    key: str
    name: str
    family: str
    engine: str
    formula: str
    description: str
    params: tuple


@dataclass(frozen=True)
class Mesh:
    x: object
    y: object
    z: object
    u: object
    v: object
    label: str = ''

    def __post_init__(self):
        for key in ('x', 'y', 'z', 'u', 'v'):
            arr = np.asarray(getattr(self, key), dtype=float)
            arr.setflags(write=False)
            object.__setattr__(self, key, arr)


@dataclass(frozen=True)
class Layer:
    x: object
    y: object
    z: object
    label: str = ''
    color: str = '#ff7f0e'
    linestyle: str = '-'
    linewidth: float = 1.6

    def __post_init__(self):
        arrays = []
        for key in ('x', 'y', 'z'):
            arr = np.asarray(getattr(self, key), dtype=float).reshape(-1)
            arr.setflags(write=False)
            arrays.append(arr)
            object.__setattr__(self, key, arr)
        if len({a.size for a in arrays}) != 1:
            raise ValueError('构造层的 x/y/z 点数必须相同')


@dataclass(frozen=True)
class Frame:
    preset_key: str
    name: str
    kind: str
    equation: str
    params: tuple
    k: float
    progress: float
    u: float
    v: float
    count: int
    total: int
    full_meshes: tuple
    meshes: tuple
    section_layers: tuple
    generator_layers: tuple
    layers: tuple
    point: tuple
    bounds: tuple
    forbidden_interval: tuple
    parameter_domain: str
    readout: str


def _require_preset(preset):
    """明确核心边界：配置 key 的解析属于兼容聚合入口。"""
    if not isinstance(preset, Preset):
        raise TypeError('preset 必须是 Preset 实例；字符串 key 请使用 surfaceQuadrics 兼容入口')
    return preset


def default_params(preset):
    """返回 Preset 的独立默认参数字典；只接受 Preset 实例。"""
    p = _require_preset(preset)
    return {spec.key: spec.default for spec in p.params}


def classify_family(k):
    """按符号严格分类；只有 k=0 才是锥，不使用模糊阈值混淆三类。"""
    k = float(k)
    if not math.isfinite(k):
        raise ValueError('k 必须是有限数值')
    return 'hyperboloid_two' if k < 0 else ('cone' if k == 0 else 'hyperboloid_one')


def forbidden_interval(k, c):
    """双叶的禁止区域 |z| < c*sqrt(-k)；其余类型返回空区间 (0,0)。"""
    k, c = float(k), float(c)
    if not math.isfinite(k) or not math.isfinite(c) or c <= 0:
        raise ValueError('k 必须有限，c 必须大于 0')
    if k >= 0:
        return (0.0, 0.0)
    z0 = c * math.sqrt(-k)
    return (-z0, z0)


def family_radius_squared(z, k, a, b, c=1.0):
    """双叶/单叶水平截面的半径平方；禁止区域直接拒绝，绝不对负数开方。"""
    z, k, a, b, c = map(float, (z, k, a, b, c))
    if not all(map(math.isfinite, (z, k, a, b, c))) or min(a, b, c) <= 0:
        raise ValueError('坐标和半轴必须有限，半轴必须大于 0')
    lo, hi = forbidden_interval(k, c)
    if k < 0 and lo < z < hi:
        raise ValueError(f'z={z:g} 位于双叶禁止区域 ({lo:g}, {hi:g})')
    radial2 = (z/c)**2 + k
    rx2 = a * a * radial2
    ry2 = b * b * radial2
    return max(0.0, rx2), max(0.0, ry2)


def validate_params(preset, params, k=None):
    p = _require_preset(preset)
    if not isinstance(params, dict):
        raise ValueError('参数必须是字典')
    expected = {spec.key for spec in p.params}
    if set(params) != expected:
        missing, extra = expected - set(params), set(params) - expected
        detail = []
        if missing:
            detail.append('缺少 ' + ', '.join(sorted(missing)))
        if extra:
            detail.append('未知 ' + ', '.join(sorted(extra)))
        raise ValueError('；'.join(detail))
    values = {}
    for spec in p.params:
        try:
            value = float(params[spec.key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{spec.label} 不是合法数字') from exc
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f'{spec.label} 必须是大于 0 的有限数值')
        values[spec.key] = value
    if p.engine == 'family':
        k = 0.65 if k is None else float(k)
        if not math.isfinite(k) or not K_MIN <= k <= K_MAX:
            raise ValueError(f'连续族 k 必须在 [{K_MIN:g}, {K_MAX:g}] 内')
    return values, k


def equation_residual(preset, params, x, y, z, k=None):
    """返回方程左侧减右侧；数组或标量均可，用于独立验证参数化。"""
    p = _require_preset(preset)
    a, b, c = params.get('a'), params.get('b'), params.get('c')
    x, y, z = np.asarray(x, float), np.asarray(y, float), np.asarray(z, float)
    e = p.engine
    if e == 'sphere':
        return x*x + y*y + z*z - a*a
    if e == 'ellipsoid':
        return x*x/(a*a) + y*y/(b*b) + z*z/(c*c) - 1.0
    if e in ('cone', 'hyperboloid_one', 'hyperboloid_two', 'family'):
        rhs = {'cone': 0.0, 'hyperboloid_one': 1.0,
               'hyperboloid_two': -1.0}.get(e, k)
        return x*x/(a*a) + y*y/(b*b) - z*z/(c*c) - rhs
    if e == 'elliptic_paraboloid':
        return z - c * (x*x/(a*a) + y*y/(b*b))
    if e == 'hyperbolic_paraboloid':
        return z - c * (x*x/(a*a) - y*y/(b*b))
    if e == 'elliptic_cylinder':
        return x*x/(a*a) + y*y/(b*b) - 1.0
    if e == 'circular_cylinder':
        return x*x + y*y - a*a
    if e == 'hyperbolic_cylinder':
        return x*x/(a*a) - y*y/(b*b) - 1.0
    if e == 'parabolic_cylinder':
        return y*y - 2.0 * params['p'] * x
    raise ValueError('未知曲面引擎：' + e)


def _readonly(*arrays):
    result = []
    for arr in arrays:
        arr = np.asarray(arr, dtype=float)
        arr.setflags(write=False)
        result.append(arr)
    return tuple(result)


def _mesh(x, y, z, u, v, label=''):
    x, y, z, u, v = _readonly(x, y, z, u, v)
    return Mesh(x, y, z, u, v, label)


def _layer(x, y, z, label, color='#ff7f0e', linestyle='-', linewidth=1.7):
    x, y, z = _readonly(np.atleast_1d(x), np.atleast_1d(y), np.atleast_1d(z))
    return Layer(x, y, z, label, color, linestyle, linewidth)


def _grid(nu, nv, v0, v1):
    u = np.linspace(0.0, 1.0, nu)
    v = np.linspace(v0, v1, nv)
    return np.meshgrid(u, v, indexing='ij')


def _revolution_mesh(engine, p, nu, nv, k=None):
    a, b, c = p['a'], p.get('b', p['a']), p.get('c', p['a'])
    U, V = _grid(nu, nv, 0.0, TAU)
    phi = TAU * V
    if engine in ('sphere', 'ellipsoid'):
        theta = math.pi * U
        rxy = np.sin(theta)
        x = a * rxy * np.cos(phi)
        y = b * rxy * np.sin(phi)
        z = c * np.cos(theta)
        return (_mesh(x, y, z, U, V, '完整网格'),)
    if engine == 'cone':
        z = c * (2.0 * U - 1.0)
        x = a * (2.0 * U - 1.0) * np.cos(phi)
        y = b * (2.0 * U - 1.0) * np.sin(phi)
        return (_mesh(x, y, z, U, V, '完整网格'),)
    if engine == 'hyperboloid_one':
        z = c * (2.0 * U - 1.0)
        radius = np.sqrt(1.0 + (2.0 * U - 1.0)**2)
        x = a * radius * np.cos(phi)
        y = b * radius * np.sin(phi)
        return (_mesh(x, y, z, U, V, '完整网格'),)
    if engine == 'family' and k > 0:
        z = c * (2.0 * U - 1.0)
        radius = np.sqrt((2.0 * U - 1.0)**2 + k)
        return (_mesh(a*radius*np.cos(phi), b*radius*np.sin(phi),
                      z, U, V, '完整网格'),)
    if engine in ('hyperboloid_two', 'family') and k < 0:
        z0 = c * math.sqrt(-k)
        z = z0 + (2.0*c - z0) * U
        radius = np.sqrt(np.maximum(0.0, (z/c)**2 + k))
        meshes = []
        for sign, label in ((1.0, '上叶'), (-1.0, '下叶')):
            zz = sign * z
            meshes.append(_mesh(a*radius*np.cos(phi), b*radius*np.sin(phi),
                                zz, U, V, label))
        return tuple(meshes)
    raise ValueError('不支持的旋转参数化：' + engine)


def _construction(engine, p, progress, nu, nv, k):
    """返回移动截面、移动母线、静态引导、当前点和附加说明。"""
    a = p.get('a', 1.0)
    b, c = p.get('b', a), p.get('c', a)
    q = float(np.clip(progress, 0.0, 1.0))
    closed = engine in ('sphere', 'ellipsoid', 'cone', 'hyperboloid_one',
                        'hyperboloid_two', 'elliptic_cylinder', 'circular_cylinder')
    vv = TAU * q if closed else math.sin(TAU * q)
    sections, generators, guides = [], [], []
    note = ''
    u_desc = 'u=进度'

    if engine in ('sphere', 'ellipsoid'):
        theta = math.pi * q
        phi = vv
        t = np.linspace(0.0, math.pi, nu)
        z = c * math.cos(theta)
        radius = math.sqrt(max(0.0, 1.0 - math.cos(theta)**2))
        v = np.linspace(0.0, TAU, nv)
        sections.append(_layer(a*radius*np.cos(v), b*radius*np.sin(v),
                               np.full(nv, z), '移动水平截面'))
        generators.append(_layer(a*np.sin(t)*math.cos(phi),
                                 b*np.sin(t)*math.sin(phi), c*np.cos(t),
                                 '旋转经线', '#2ca02c', '--'))
        arc = t <= theta + 1e-12
        generators.append(_layer(a*np.sin(t[arc])*math.cos(phi),
                                 b*np.sin(t[arc])*math.sin(phi), c*np.cos(t[arc]),
                                 '已扫过经线', '#9467bd', '-', 2.2))
        px, py = a*radius*math.cos(phi), b*radius*math.sin(phi)
        guides.append(_layer([0.0, px], [0.0, py], [z, z], '截面半径', '#9ca3af'))
        point = (px, py, z)
        u_desc, v_desc = f'θ={theta:.5g} rad', f'φ={phi:.5g} rad'

    elif engine == 'cone':
        z = c * (2.0*q - 1.0)
        phi = vv
        u = np.linspace(-1.0, 1.0, nu)
        v = np.linspace(0.0, TAU, nv)
        r = abs(2.0*q - 1.0)
        sections.append(_layer(a*r*np.cos(v), b*r*np.sin(v),
                               np.full(nv, z), '当前圆锥截面'))
        for j in (0.0, math.pi):
            generators.append(_layer(a*u*math.cos(phi+j), b*u*math.sin(phi+j),
                                     c*u, f'直线母线 {int(j/math.pi)+1}',
                                     '#2ca02c', '--'))
        px, py = a*(2.0*q-1.0)*math.cos(phi), b*(2.0*q-1.0)*math.sin(phi)
        guides.append(_layer([0.0, px], [0.0, py], [z, z], '截面半径', '#9ca3af'))
        point = (px, py, z)
        u_desc, v_desc = f'z/c={2.0*q-1.0:.5g}', f'φ={phi:.5g} rad'

    elif engine in ('hyperboloid_one', 'hyperboloid_two', 'family'):
        family_k = k if engine == 'family' else (-1.0 if engine == 'hyperboloid_two' else 1.0)
        mode = classify_family(family_k)
        phi = vv
        u = np.linspace(-1.0, 1.0, nu) if mode == 'hyperboloid_one' else np.linspace(0.0, 1.0, nu)
        v = np.linspace(0.0, TAU, nv)
        if mode == 'hyperboloid_one':
            z = c * (2.0*q - 1.0)
            zz = c * u
            radius = math.sqrt((z/c)**2 + family_k)
            sections.append(_layer(a*radius*np.cos(v), b*radius*np.sin(v),
                                   np.full(nv, z), '当前单叶圆环'))
            for j in (0.0, math.pi):
                rr = np.sqrt((zz/c)**2 + family_k)
                generators.append(_layer(a*rr*math.cos(phi+j), b*rr*np.sin(phi+j),
                                         zz, f'双曲线母线 {int(j/math.pi)+1}',
                                         '#2ca02c', '--'))
            px, py = a*radius*math.cos(phi), b*radius*math.sin(phi)
            point = (px, py, z)
            u_desc, v_desc = f'z/c={2.0*q-1.0:.5g}', f'φ={phi:.5g} rad'
        elif mode == 'cone':
            z = c * (2.0*q - 1.0)
            r = abs(2.0*q - 1.0)
            sections.append(_layer(a*r*np.cos(v), b*r*np.sin(v),
                                   np.full(nv, z), '当前锥截面'))
            for j in (0.0, math.pi):
                generators.append(_layer(a*u*math.cos(phi+j), b*u*math.sin(phi+j),
                                         c*u, f'锥母线 {int(j/math.pi)+1}',
                                         '#2ca02c', '--'))
            px, py = a*(2.0*q-1.0)*math.cos(phi), b*(2.0*q-1.0)*math.sin(phi)
            point = (px, py, z)
            u_desc, v_desc = f'z/c={2.0*q-1.0:.5g}', f'φ={phi:.5g} rad'
        else:
            z0 = c * math.sqrt(-family_k)
            z = z0 + (2.0*c-z0)*q
            for sign, label in ((1.0, '上'), (-1.0, '下')):
                zz = sign*z
                rx2, ry2 = family_radius_squared(z, family_k, a, b, c)
                sections.append(_layer(math.sqrt(rx2)*np.cos(v),
                                       math.sqrt(ry2)*np.sin(v), np.full(nv, zz),
                                       f'当前{label}叶圆环'))
                generator_u = np.linspace(1.0, 2.0, nu)
                gen_z = sign*c*generator_u
                rr = np.sqrt(np.maximum(0.0, generator_u*generator_u+family_k))
                generators.append(_layer(a*rr*np.cos(phi), b*rr*np.sin(phi),
                                         gen_z, f'{label}叶双曲线母线',
                                         '#2ca02c', '--'))
            rx, ry = family_radius_squared(z, family_k, a, b, c)
            px, py = math.sqrt(rx)*math.cos(phi), math.sqrt(ry)*math.sin(phi)
            point = (px, py, z)
            note = f'禁止区域：{z0:.6g} < |z|；当前同时生成上下两片'
            u_desc, v_desc = f'|z|={z:.5g}', f'φ={phi:.5g} rad'

    elif engine in ('elliptic_paraboloid', 'hyperbolic_paraboloid'):
        uu = 2.0*q - 1.0
        v = np.linspace(-1.0, 1.0, nv)
        u = np.linspace(-1.0, 1.0, nu)
        sign = 1.0 if engine == 'elliptic_paraboloid' else -1.0
        xs, ys = a*uu, b*v
        zs = c*(uu*uu + sign*v*v)
        sections.append(_layer(np.full(nv, xs), ys, zs, 'x 固定：平移抛物线截面'))
        xg, yg = a*u, b*vv
        zg = c*(u*u + sign*vv*vv)
        generators.append(_layer(xg, np.full(nu, yg), zg,
                                 'y 当前：对应抛物线母线', '#2ca02c', '--'))
        px, py = a*uu, b*vv
        pz = c*(uu*uu + sign*vv*vv)
        guides.append(_layer([px, px], [py, py], [0.0, pz], '竖直投影', '#9ca3af', ':'))
        point = (px, py, pz)
        u_desc, v_desc = f'x/a={uu:.5g}', f'y/b={vv:.5g}'

    elif engine in ('elliptic_cylinder', 'circular_cylinder', 'hyperbolic_cylinder',
                    'parabolic_cylinder'):
        z = c*(2.0*q-1.0)
        if engine == 'elliptic_cylinder':
            v = np.linspace(0.0, TAU, nv)
            x, y, point_xy = a*np.cos(v), b*np.sin(v), (a*math.cos(vv), b*math.sin(vv))
            base_x, base_y = x, y
        elif engine == 'circular_cylinder':
            v = np.linspace(0.0, TAU, nv)
            x, y, point_xy = a*np.cos(v), a*np.sin(v), (a*math.cos(vv), a*math.sin(vv))
            base_x, base_y = x, y
        elif engine == 'hyperbolic_cylinder':
            v = np.linspace(-1.6, 1.6, nv)
            x, y = a*np.cosh(v), b*np.sinh(v)
            point_xy = (a*math.cosh(vv), b*math.sinh(vv))
            base_x, base_y = x, y
        else:
            v = np.linspace(-2.0, 2.0, nv)
            y = v
            x = p['p']*v*v/2.0
            point_xy = (p['p']*vv*vv/2.0, vv)
            base_x, base_y = x, y
        sections.append(_layer(x, y, np.full(nv, z), '沿 z 平移的当前截面'))
        generators.append(_layer(x, y, np.full(nv, z), '平移后的生成曲线',
                                 '#2ca02c', '--', 2.0))
        guides.append(_layer(base_x, base_y, np.full(nv, -c), '起始生成曲线',
                             '#9ca3af', ':', 1.0))
        guides.append(_layer([point_xy[0], point_xy[0]], [point_xy[1], point_xy[1]],
                             [-c, z], '平移路径', '#9ca3af', ':'))
        point = (point_xy[0], point_xy[1], z)
        u_desc, v_desc = f'z/c={2.0*q-1.0:.5g}', f'v={vv:.5g}'
    else:
        raise ValueError('未知曲面引擎：' + engine)

    return (tuple(sections), tuple(generators), tuple(guides), point,
            u_desc, v_desc, note, float(vv))


def _cylinder_mesh(engine, p, nu, nv):
    U, V = _grid(nu, nv, 0.0, 1.0)
    z = p['c']*(2.0*U-1.0)
    if engine == 'elliptic_cylinder':
        v = TAU*V
        x, y = p['a']*np.cos(v), p['b']*np.sin(v)
    elif engine == 'circular_cylinder':
        v = TAU*V
        x, y = p['a']*np.cos(v), p['a']*np.sin(v)
    elif engine == 'hyperbolic_cylinder':
        v = -1.6 + 3.2*V
        x, y = p['a']*np.cosh(v), p['b']*np.sinh(v)
    else:
        v = -2.0 + 4.0*V
        x, y = p['p']*v*v/2.0, v
    return (_mesh(x, y, z, U, V, '完整网格'),)


def _paraboloid_mesh(engine, p, nu, nv):
    U, V = _grid(nu, nv, -1.0, 1.0)
    x, y = p['a']*U, p['b']*V
    sign = 1.0 if engine == 'elliptic_paraboloid' else -1.0
    z = p['c']*(U*U + sign*V*V)
    return (_mesh(x, y, z, U, V, '完整网格'),)


def _full_geometry(preset, p, nu, nv, k):
    if preset.engine in ('sphere', 'ellipsoid', 'cone', 'hyperboloid_one'):
        return _revolution_mesh(preset.engine, p, nu, nv)
    if preset.engine == 'hyperboloid_two':
        return _revolution_mesh('hyperboloid_two', p, nu, nv, -1.0)
    if preset.engine == 'family':
        mode = classify_family(k)
        if mode == 'hyperboloid_two':
            return _revolution_mesh('family', p, nu, nv, k)
        return _revolution_mesh('family' if mode == 'hyperboloid_one' else mode,
                                p, nu, nv, k)
    if preset.engine in ('elliptic_cylinder', 'circular_cylinder',
                         'hyperbolic_cylinder', 'parabolic_cylinder'):
        return _cylinder_mesh(preset.engine, p, nu, nv)
    return _paraboloid_mesh(preset.engine, p, nu, nv)


def _bounds_from_arrays(arrays):
    points = [np.asarray(a, float).reshape(-1) for a in arrays]
    points = [a[np.isfinite(a)] for a in points]
    if not points or any(a.size == 0 for a in points):
        raise ValueError('无法从空网格计算范围')
    result = []
    for axis in range(3):
        coords = np.concatenate([a for a in points])
        lo, hi = float(coords.min()), float(coords.max())
        span = max(hi-lo, 1.0)
        pad = 0.09*span
        result.extend((lo-pad, hi+pad))
    if not all(math.isfinite(v) for v in result):
        raise ValueError('坐标范围不是有限数值')
    return tuple(result)


def _data_bounds(meshes, layers):
    xyz = []
    for mesh in meshes:
        xyz.append(np.column_stack((mesh.x.ravel(), mesh.y.ravel(), mesh.z.ravel())))
    for layer in layers:
        xyz.append(np.column_stack((layer.x, layer.y, layer.z)))
    return _bounds_from_arrays(xyz)


def _family_bounds(p):
    # 所有允许的 k 共用范围，滑块形变时相机范围不跳动。
    radius = math.sqrt(4.0-K_MIN)
    xyz = np.array([[sx*p['a']*radius, sy*p['b']*radius, sz*2.0*p['c']]
                    for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    return _bounds_from_arrays((xyz,))


def make_frame(preset, params, progress=0.0, samples=49, v_samples=73,
               k=None, show_full=True):
    """生成不可变帧快照。preset 只接受 Preset 实例。

    progress 控制截面 u，当前 v 也随进度运动。samples 是 u 方向截面数，
    v_samples 是截面内采样数。完整参考网格始终参与自动范围计算；
    show_full=False 只控制视图显示，不改变数学计算。
    """
    pset = _require_preset(preset)
    p, k = validate_params(pset, params, k)
    progress = float(progress)
    if not math.isfinite(progress):
        raise ValueError('进度必须是有限数值')
    q = float(np.clip(progress, 0.0, 1.0))
    for value, name, lo, hi in ((samples, '截面数', 2, 301),
                                (v_samples, '截面采样数', 5, 257)):
        if not isinstance(value, (int, np.integer)) or not lo <= value <= hi:
            raise ValueError(f'{name}必须是 {lo}–{hi} 的整数')
    nu, nv = int(samples), int(v_samples)
    full = _full_geometry(pset, p, nu, nv, k)
    # 至少保留两行，便于 Matplotlib 在进度 0 也能绘制网格面。
    count = max(2, int(math.ceil(q*(nu-1))) + 1)
    generated = tuple(Mesh(m.x[:count], m.y[:count], m.z[:count],
                           m.u[:count], m.v[:count], m.label) for m in full)
    sections, generators, guides, point, u_desc, v_desc, note, current_v = _construction(
        pset.engine, p, q, max(nu, 41), max(nv, 97), k)
    layers = sections + generators + guides
    kind = classify_family(k) if pset.engine == 'family' else pset.engine
    names = {'hyperboloid_two': '双叶双曲面', 'cone': '椭圆锥面',
             'hyperboloid_one': '单叶双曲面'}
    name = f"{pset.name}（{names[kind]}）" if pset.engine == 'family' else pset.name
    equation = (f'x²/a² + y²/b² − z²/c² = {k:.6g}'
                if pset.engine == 'family' else pset.formula)
    domain = 'u∈[0,1]，v∈[0,2π]'
    if pset.engine in ('elliptic_paraboloid', 'hyperbolic_paraboloid'):
        domain = 'u,v∈[−1,1]；u 对应 x/a，v 对应 y/b'
    elif pset.engine == 'hyperbolic_cylinder':
        domain = 'u∈[0,1] 对应 z/c，v∈[−1.6,1.6]'
    elif pset.engine == 'parabolic_cylinder':
        domain = 'u∈[0,1] 对应 z/c，v∈[−2,2] 对应 y'
    elif pset.engine not in ('sphere', 'ellipsoid', 'cone', 'hyperboloid_one',
                             'hyperboloid_two', 'elliptic_cylinder', 'circular_cylinder'):
        domain = 'u∈[0,1]，v∈[0,2π]'
    if pset.engine in ('sphere', 'ellipsoid'):
        domain = 'θ=πu∈[0,π]，φ=2πv；闭合经线包含端点'
    elif pset.engine in ('cone', 'hyperboloid_one', 'hyperboloid_two'):
        domain = 'u∈[0,1] 对应 z/c 的生成方向，φ=2πv'
    elif pset.engine in ('elliptic_cylinder', 'circular_cylinder'):
        domain = 'u∈[0,1] 对应 z/c，φ=2πv'
    forbidden = forbidden_interval(k if pset.engine == 'family' else
                                   (-1.0 if pset.engine == 'hyperboloid_two' else 0.0),
                                   p.get('c', p.get('a', 1.0)))
    # 只按完整网格定界：旋转母线/投影不会造成自动范围随进度跳动。
    bounds = _family_bounds(p) if pset.engine == 'family' else _data_bounds(full, ())
    readout = (f'{equation}\n{u_desc}；{v_desc}\n'
               f'当前点 ({point[0]:.6g}, {point[1]:.6g}, {point[2]:.6g})\n'
               f'已生成 {count}/{nu} 个截面（每截面 {nv} 点）')
    if note:
        readout += '\n' + note
    # 冻结嵌套容器与标量字段；数组已由 Mesh/Layer 设置为只读。
    return Frame(pset.key, name, kind, equation, tuple(sorted(p.items())),
                 float(k) if k is not None else None,
                 q, q, current_v, count, nu,
                 tuple(full) if show_full else tuple(), generated,
                 sections, generators, layers, tuple(float(x) for x in point),
                 bounds, forbidden, domain, readout)


def _self_test(presets=None):
    """执行纯核心回归；默认使用本地通用 Preset，不依赖预设目录。

    兼容聚合入口可注入具体 PRESETS，从而保留原有目录参数的回归覆盖。
    """
    checks = 0

    def ck(condition, message):
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)

    def finite_arrays(layers):
        return all(np.isfinite(a).all() for layer in layers
                   for a in (layer.x, layer.y, layer.z))

    # 用本地通用 Preset 覆盖全部引擎，不导入 Dict 或任何具体预设目录。
    engines = ('sphere', 'ellipsoid', 'cone', 'hyperboloid_one', 'hyperboloid_two',
               'elliptic_paraboloid', 'hyperbolic_paraboloid', 'elliptic_cylinder',
               'circular_cylinder', 'hyperbolic_cylinder', 'parabolic_cylinder', 'family')

    def test_preset(engine):
        keys = ('a',) if engine == 'sphere' else (('a', 'c') if engine == 'circular_cylinder'
                else (('p', 'c') if engine == 'parabolic_cylinder' else ('a', 'b', 'c')))
        params = tuple(Parameter(key, key, 1.0) for key in keys)
        return Preset('test_' + engine, engine, 'test', engine, 'test equation', '', params)

    if presets is None:
        presets = tuple(test_preset(engine) for engine in engines)
    else:
        presets = tuple(presets)
    ck(len(presets) == 12, '应覆盖 11 种独立引擎和连续族')
    ck(any(p.engine == 'family' for p in presets), '缺少连续族引擎')
    for preset in presets:
        params = default_params(preset)
        k = 0.65 if preset.engine == 'family' else None
        previous_count, previous_bounds = 0, None
        for q in (0.0, 0.37, 1.0):
            frame = make_frame(preset, params, q, samples=25, v_samples=41, k=k)
            ck(frame.full_meshes and frame.meshes, f'{preset.engine} 网格为空')
            ck(len(frame.meshes) == len(frame.full_meshes), f'{preset.engine} 分支数量错误')
            ck(frame.count >= previous_count, f'{preset.engine} 生成进度倒退')
            previous_count = frame.count
            if previous_bounds is not None:
                ck(frame.bounds == previous_bounds, f'{preset.engine} 自动范围跳动')
            previous_bounds = frame.bounds
            ck(len(frame.bounds) == 6 and np.isfinite(frame.bounds).all(),
               f'{preset.engine} bounds 非有限')
            ck(all(frame.bounds[i] < frame.bounds[i+1] for i in (0, 2, 4)),
               f'{preset.engine} bounds 顺序错误')
            ck(finite_arrays(frame.layers), f'{preset.engine} 构造层出现 NaN/Inf')
            ck(len(frame.point) == 3 and np.isfinite(frame.point).all(),
               f'{preset.engine} 当前点非有限')
            for mesh in frame.full_meshes:
                ck(mesh.x.shape == mesh.y.shape == mesh.z.shape == (25, 41),
                   f'{preset.engine} 网格形状错误')
                ck(np.isfinite(mesh.x).all() and np.isfinite(mesh.y).all()
                   and np.isfinite(mesh.z).all(), f'{preset.engine} 网格出现 NaN/Inf')
                residual = equation_residual(preset, params, mesh.x, mesh.y, mesh.z, k)
                ck(np.max(np.abs(residual)) < 2e-10,
                   f'{preset.engine} 方程残差过大：{np.max(np.abs(residual))}')
            residual = equation_residual(preset, params, *frame.point, k=k)
            ck(abs(float(residual)) < 2e-10, f'{preset.engine} 当前点不在曲面上')
            ck(not frame.full_meshes[0].x.flags.writeable
               and not frame.layers[0].x.flags.writeable, f'{preset.engine} 数组可写')

        # 动态机制：截面、母线和当前点都必须随三个不同进度变化。
        frames = [make_frame(preset, params, q, samples=25, v_samples=41, k=k)
                  for q in (0.2, 0.55, 0.85)]
        for left, right in zip(frames, frames[1:]):
            ck(any(not np.allclose(a.x, b.x) or not np.allclose(a.y, b.y)
                   or not np.allclose(a.z, b.z)
                   for a, b in zip(left.section_layers, right.section_layers)),
               f'{preset.engine} 截面不随进度变化')
            ck(any(not np.allclose(a.x, b.x) or not np.allclose(a.y, b.y)
                   or not np.allclose(a.z, b.z)
                   for a, b in zip(left.generator_layers, right.generator_layers)),
               f'{preset.engine} 母线不随进度变化')
            ck(not np.allclose(left.point, right.point), f'{preset.engine} 当前点不移动')
            ck(left.readout != right.readout, f'{preset.engine} 读数不更新')
            ck(left.count < right.count, f'{preset.engine} 已生成网格不增长')

    two = next(p for p in presets if p.engine == 'hyperboloid_two')
    p2 = default_params(two)
    f2 = make_frame(two, p2, 0.55, samples=31, v_samples=49)
    ck(len(f2.full_meshes) == 2 and len(f2.meshes) == 2, '双叶必须显式保留两支')
    ck(f2.full_meshes[0].z.min() > 0 and f2.full_meshes[1].z.max() < 0,
       '双叶上下分支错误')
    z0 = p2['c']
    ck(f2.full_meshes[0].z.min() >= z0-1e-12
       and f2.full_meshes[1].z.max() <= -z0+1e-12, '双叶侵入禁止区域')
    ck(len(f2.section_layers) == 2, '双叶同一高度必须显示两个截面环')
    ck(not np.isclose(f2.section_layers[0].z[0], f2.section_layers[1].z[0]),
       '双叶两个截面错误地连在一起')
    ck(np.isfinite(np.concatenate([f2.section_layers[0].z,
                                   f2.section_layers[1].z])).all(), '双叶截面 NaN')

    family = next(p for p in presets if p.engine == 'family')
    pf = default_params(family)
    for k, expected in ((-1.2, 'hyperboloid_two'), (-0.01, 'hyperboloid_two'),
                        (0.0, 'cone'), (0.01, 'hyperboloid_one'),
                        (1.2, 'hyperboloid_one')):
        ck(classify_family(k) == expected, f'k={k} 分类错误')
        frame = make_frame(family, pf, 0.4, samples=25, v_samples=41, k=k)
        ck(frame.k == k and frame.kind == expected, '连续族快照符号/类型错误')
        ck(len(frame.full_meshes) == (2 if k < 0 else 1), '连续族分支数错误')
        ck(np.isfinite(frame.point).all() and finite_arrays(frame.layers),
           f'连续族 k={k} 出现 NaN')
        for mesh in frame.full_meshes:
            ck(np.max(np.abs(equation_residual(family, pf, mesh.x, mesh.y, mesh.z, k))) < 2e-10,
               f'连续族 k={k} 残差错误')
    ck(np.allclose(forbidden_interval(-1.0, 2.0), (-2.0, 2.0)), '禁止区计算错误')
    ck(forbidden_interval(0.0, 2.0) == (0.0, 0.0), '锥不应有禁止区')
    for bad_z in (-0.99, -0.5, 0.0, 0.5, 0.99):
        try:
            family_radius_squared(bad_z, -1.0, 1.0, 1.0)
        except ValueError:
            checks += 1
        else:
            raise AssertionError(f'双叶未拒绝禁止区 z={bad_z}')
    ck(family_radius_squared(1.0, -1.0, 1.0, 1.0) == (0.0, 0.0),
       '双叶喉圆半径应为 0')
    family_bounds_a = make_frame(family, pf, 0.2, k=-1.25).bounds
    family_bounds_b = make_frame(family, pf, 0.2, k=1.25).bounds
    ck(family_bounds_a == family_bounds_b
       and np.isfinite(family_bounds_a).all(), '连续族范围不固定或非有限')

    for bad in (float('nan'), float('inf'), K_MIN-0.01, K_MAX+0.01):
        try:
            make_frame(family, pf, k=bad)
        except ValueError:
            checks += 1
        else:
            raise AssertionError('连续族接受了非法 k')
    try:
        make_frame(two, dict(p2, c=0.0))
    except ValueError:
        checks += 1
    else:
        raise AssertionError('接受了非法半轴')
    ck(make_frame(two, p2, -3.0).progress == 0.0, '负进度未夹取')
    ck(make_frame(two, p2, 3.0).progress == 1.0, '超范围进度未夹取')
    empty = make_frame(two, p2, 0.5, show_full=False)
    ck(not empty.full_meshes and empty.meshes, '参考网格开关影响生成网格')
    try:
        empty.params = ()
    except Exception:
        checks += 1
    else:
        raise AssertionError('Frame 不是冻结 dataclass')
    return checks


if __name__ == '__main__':
    print(f'SURFACEQUADRICS_CORE_SELFTEST_OK {_self_test()}')
