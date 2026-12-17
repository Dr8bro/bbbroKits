# -*- coding: utf-8 -*-
"""curveTraceCore — 参数曲线的纯数学核心。

本模块只定义 Parameter/Preset/Layer/Frame 数据模型、曲线引擎和 make_frame()，
不导入 curveTraceDict，也不依赖具体预设目录、Tk 或 matplotlib。调用方传入
Preset 与参数字典即可生成不可变帧快照；_self_test() 使用局部引擎夹具验证数学
恒等式和几何构造，不依赖任何命名预设。
"""

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Parameter:
    key: str
    label: str
    default: float
    rule: str = 'real'


@dataclass(frozen=True)
class Preset:
    name: str
    family: str
    engine: str
    formula: str
    description: str
    params: tuple
    t0: float
    t1: float
    samples: int = 1200
    projection: str = 'cartesian'
    equal: bool = True


@dataclass(frozen=True)
class Layer:
    x: object
    y: object
    label: str = ''
    color: str = '#9ca3af'
    linestyle: str = '-'
    linewidth: float = 1.0
    marker: str = ''
    zorder: int = 2


@dataclass(frozen=True)
class Frame:
    name: str
    formula: str
    projection: str
    t: float
    progress: float
    count: int
    total: int
    x: object
    y: object
    full_x: object
    full_y: object
    layers: tuple
    point_x: float
    point_y: float
    bounds: tuple
    text: str
    envelope_layers: tuple = ()


ENGINE_KEYS = (
    'circle', 'ellipse', 'hyperbola', 'parabola', 'trochoid', 'involute',
    'rolling', 'polar_conic', 'polar_conic_morph', 'witch', 'rose',
    'lissajous', 'archimedean', 'logarithmic', 'lemniscate', 'apollonius',
    'parabola_envelope', 'ladder_envelope', 'cissoid',
)


def available_engines():
    """返回 Core 支持的稳定数学引擎键顺序。"""
    return ENGINE_KEYS


def _circle(cx, cy, radius, n=240):
    q = np.linspace(0, 2 * math.pi, n)
    return cx + radius * np.cos(q), cy + radius * np.sin(q)


def _xy_layer(x, y, label='', **kwargs):
    return Layer(np.asarray(x, float), np.asarray(y, float), label, **kwargs)


def _validate_params(preset, params):
    if not isinstance(params, dict):
        raise ValueError('参数必须是字典')
    expected = {p.key for p in preset.params}
    missing = expected - set(params)
    extra = set(params) - expected
    if missing:
        raise ValueError('缺少参数：' + ', '.join(sorted(missing)))
    if extra:
        raise ValueError('未知参数：' + ', '.join(sorted(extra)))
    values = {}
    for spec in preset.params:
        try:
            value = float(params[spec.key])
        except (TypeError, ValueError) as exc:
            raise ValueError(f'{spec.label} 不是合法数字') from exc
        if not math.isfinite(value):
            raise ValueError(f'{spec.label} 必须是有限数值')
        if spec.rule == 'positive' and value <= 0:
            raise ValueError(f'{spec.label} 必须大于 0')
        if spec.rule == 'nonzero' and value == 0:
            raise ValueError(f'{spec.label} 不能为 0')
        if spec.rule == 'positive_int' and (value <= 0 or value != int(value)):
            raise ValueError(f'{spec.label} 必须是正整数')
        values[spec.key] = value
    if preset.engine == 'apollonius' and (values['k'] <= 0 or
                                          abs(values['k'] - 1) < 1e-12):
        raise ValueError('距离比 k 必须大于 0 且不等于 1')
    if preset.engine == 'rolling' and abs(values['a'] + values['b']) < 1e-12:
        raise ValueError('内滚时动圆半径不能等于定圆半径')
    if preset.engine == 'polar_conic' and values['e'] < 0:
        raise ValueError('离心率 e 不能为负')
    if preset.engine == 'polar_conic_morph' and values['emax'] <= 1:
        raise ValueError('终止离心率必须大于 1，才能覆盖三类圆锥曲线')
    return values


def _geometry(engine, t, p, current_index=None, morph_e=None):
    """返回整段坐标、静态层、当前构造层和读数。"""
    j = len(t) - 1 if current_index is None else min(
        max(int(current_index), 0), len(t) - 1)
    if engine == 'circle':
        r = p['r']
        x, y = _circle(0, 0, r, len(t))
        cx, cy = x[j], y[j]
        guides = [_xy_layer([-r, r], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-r, r], 'y 轴'),
                  _xy_layer([0], [0], '圆心', marker='o', color='#d62728')]
        current = [_xy_layer([0, cx], [0, cy], '半径', color='#ff7f0e')]
        text = f'r = {r:g}, x = {cx:.6g}, y = {cy:.6g}'
    elif engine == 'ellipse':
        a, b = p['a'], p['b']
        x, y = a * np.cos(t), b * np.sin(t)
        c = math.sqrt(abs(a * a - b * b))
        px, py = x[j], y[j]
        guides = [_xy_layer([-a, a], [0, 0], 'x 半轴'),
                  _xy_layer([0, 0], [-b, b], 'y 半轴')]
        if c > 1e-12:
            guides.append(_xy_layer([-c, c], [0, 0], '两焦点', marker='o',
                                    color='#d62728'))
            current = [_xy_layer([-c, px, c], [0, py, 0], '焦点连线',
                                 color='#ff7f0e')]
        else:
            current = [_xy_layer([0, px], [0, py], '半径', color='#ff7f0e')]
        d1 = math.hypot(px + c, py)
        d2 = math.hypot(px - c, py)
        text = (f'a = {a:g}, b = {b:g}, c = {c:g}, d₁ = {d1:.6g}, '
                f'd₂ = {d2:.6g}, d₁+d₂ = {d1 + d2:.6g}')
    elif engine == 'hyperbola':
        a, b = p['a'], p['b']
        x, y = a * np.cosh(t), b * np.sinh(t)
        c = math.hypot(a, b)
        px, py = x[j], y[j]
        guides = [_xy_layer([0, max(x)], [0, 0], '实轴'),
                  _xy_layer([-c, c], [0, 0], '两焦点', marker='o', color='#d62728')]
        current = [_xy_layer([-c, px, c], [0, py, 0], '焦点连线',
                             color='#ff7f0e')]
        d1 = math.hypot(px + c, py)
        d2 = math.hypot(px - c, py)
        text = (f'a = {a:g}, c = {c:g}, d₁ = {d1:.6g}, d₂ = {d2:.6g}, '
                f'|d₁-d₂| = {abs(d1 - d2):.6g}')
    elif engine == 'parabola':
        p0 = p['p']
        y = t.copy()
        x = y * y / (2 * p0)
        px, py = x[j], y[j]
        span = max(float(np.ptp(y)), 1.0)
        guides = [_xy_layer([-p0 / 2, -p0 / 2],
                            [float(y.min()) - .15 * span, float(y.max()) + .15 * span],
                            '准线', linestyle='--', color='#d62728'),
                  _xy_layer([-p0 / 2, max(x)], [0, 0], '对称轴'),
                  _xy_layer([p0 / 2], [0], '焦点', marker='o', color='#d62728')]
        current = [_xy_layer([p0 / 2, px, -p0 / 2], [0, py, py],
                             '等距构造', color='#ff7f0e')]
        text = f'p = {p0:g}, x = {px:.6g}, y = {py:.6g}'
    elif engine == 'trochoid':
        r1, r2 = p['r1'], p['r2']
        phi = -t / r2
        cx, cy = t.copy(), np.full_like(t, r2)
        x = cx + r1 * np.cos(phi)
        y = cy + r1 * np.sin(phi)
        guides = [_xy_layer([float(t[0]), float(t[-1])], [0, 0], '基线',
                            color='#6b7280')]
        cxc, cyc, phic = cx[j], cy[j], phi[j]
        ccx, ccy = _circle(cxc, cyc, r2)
        ux, uy = math.cos(phic), math.sin(phic)
        vx, vy = -uy, ux
        current = [_xy_layer(ccx, ccy, '滚动圆', linestyle='--', color='#1f77b4'),
                   _xy_layer([cxc - r2 * ux, cxc + r2 * ux],
                             [cyc - r2 * uy, cyc + r2 * uy],
                             '直径 1', color='#ff7f0e', linewidth=1.6),
                   _xy_layer([cxc - r2 * vx, cxc + r2 * vx],
                             [cyc - r2 * vy, cyc + r2 * vy],
                             '直径 2', color='#2ca02c', linewidth=1.6),
                   _xy_layer([cxc, x[j]], [cyc, y[j]], '半径',
                             linestyle=':', color='#8c564b'),
                   _xy_layer([cxc], [cyc], '圆心', marker='o', color='#d62728')]
        text = (f'r₁ = {r1:g}, r₂ = {r2:g}, φ = {phic:.6g}, '
                f'弧长 = {abs(r2 * phic):.6g} = |x|')
    elif engine == 'involute':
        a = p['a']
        px0, py0 = a * np.cos(t), a * np.sin(t)
        x = px0 + a * t * (-np.sin(t))
        y = py0 + a * t * np.cos(t)
        ccx, ccy = _circle(0, 0, a)
        guides = [_xy_layer(ccx, ccy, '基圆', linestyle='--', color='#1f77b4')]
        current = [_xy_layer([px0[j], x[j]], [py0[j], y[j]],
                             '展开切线段', color='#ff7f0e'),
                   _xy_layer([0, px0[j]], [0, py0[j]], '半径',
                             linestyle='--', color='#d62728')]
        text = f'a = {a:g}, 展开长度 = {a * t[j]:.6g}'
    elif engine == 'rolling':
        a, b = p['a'], p['b']
        x = (a + b) * np.cos(t) - b * np.cos((a + b) * t / b)
        y = (a + b) * np.sin(t) - b * np.sin((a + b) * t / b)
        ccx, ccy = _circle(0, 0, a)
        guides = [_xy_layer(ccx, ccy, '定圆', linestyle='--', color='#1f77b4')]
        cx, cy = (a + b) * math.cos(t[j]), (a + b) * math.sin(t[j])
        mx, my = _circle(cx, cy, abs(b))
        current = [_xy_layer(mx, my, '动圆', linestyle='--', color='#60a5fa'),
                   _xy_layer([0, cx], [0, cy], '连心线', linestyle=':', color='#d62728'),
                   _xy_layer([cx, x[j]], [cy, y[j]], '动圆半径', color='#ff7f0e'),
                   _xy_layer([cx], [cy], '动圆圆心', marker='o', color='#d62728')]
        text = (f'a = {a:g}, b = {b:g}（{"外滚" if b > 0 else "内滚"}）， '
                f'x = {x[j]:.6g}, y = {y[j]:.6g}')
    elif engine in ('polar_conic', 'polar_conic_morph'):
        p0 = p['p']
        morph = engine == 'polar_conic_morph'
        e = float(morph_e) if morph else p['e']

        def conic_curve(eccentricity):
            den = 1 - eccentricity * np.cos(t)
            threshold = p0 / 4 if morph else .04 * max(1.0, abs(eccentricity))
            bad = np.abs(den) < threshold
            radius = np.full_like(t, np.nan)
            np.divide(p0, den, out=radius, where=~bad)
            return radius * np.cos(t), radius * np.sin(t), radius

        x, y, r = conic_curve(e)
        guides = []
        if morph:
            for ref_e, color, style in ((.5, '#94a3b8', '--'),
                                        (1.0, '#f59e0b', '-'),
                                        (min(1.5, p['emax']), '#a78bfa', ':')):
                gx, gy, _ = conic_curve(ref_e)
                kind = '椭圆' if ref_e < 1 else ('抛物线' if ref_e == 1 else '双曲线')
                guides.append(_xy_layer(gx, gy, f'{kind}参考 e={ref_e:g}',
                                        linestyle=style, color=color,
                                        linewidth=1.1))
        valid = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        eligible = valid[valid <= j]
        j = int(eligible[-1]) if eligible.size else (
            int(valid[0]) if valid.size else 0)
        current = [_xy_layer([0, x[j]], [0, y[j]], '极径', color='#ff7f0e'),
                   _xy_layer([0], [0], '焦点', marker='o', color='#d62728')]
        finite_r = r[np.isfinite(r)]
        rmax = float(np.max(np.abs(finite_r))) if finite_r.size else 1.0
        if e > 1e-12:
            dx = p0 / e
            current.append(_xy_layer([dx, dx], [-rmax, rmax], '准线',
                                     linestyle='--', color='#d62728'))
        kind = ('圆' if abs(e) < 1e-12 else '椭圆' if e < 1 - 1e-12
                else '抛物线' if abs(e - 1) <= 1e-12 else '双曲线')
        text = (f'p = {p0:g}, e = {e:.6g}（{kind}）， '
                f'θ = {math.degrees(t[j]):.6g}°')
    elif engine == 'witch':
        a = p['a']
        x = 2 * a * np.tan(t)
        y = 2 * a * np.cos(t) ** 2
        ccx, ccy = _circle(0, 2 * a, 2 * a)
        guides = [_xy_layer(ccx, ccy, '构造圆', linestyle='--', color='#1f77b4')]
        phi = math.pi - 2 * t[j]
        ax, ay = 2 * a * math.sin(phi), 2 * a * (1 - math.cos(phi))
        bx, by = x[j], 0.0
        cx, cy = bx, ay
        current = [_xy_layer([ax, bx], [ay, by], '切线', color='#ff7f0e'),
                   _xy_layer([ax, cx], [ay, cy], '水平线',
                             linestyle='--', color='#d62728'),
                   _xy_layer([cx, bx], [cy, by], '中点构造',
                             linestyle='--', color='#2ca02c'),
                   _xy_layer([ax], [ay], '切点', marker='o', color='#d62728')]
        text = f'a = {a:g}, x = {x[j]:.6g}, y = {y[j]:.6g}'
    elif engine == 'rose':
        k = int(p['k'])
        r = np.cos(k * t)
        x, y = r * np.cos(t), r * np.sin(t)
        ccx, ccy = _circle(0, 0, 1, max(240, len(t)))
        qx, qy = math.cos((k + 1) * t[j]), math.sin((k + 1) * t[j])
        s = np.linspace(0.0, 1.0, 33)
        projection_x = qx + s * (x[j] - qx)
        projection_y = qy + s * (y[j] - qy)
        guides = [_xy_layer(ccx, ccy, '单位圆', linestyle='--', color='#1f77b4')]
        current = [_xy_layer([0, qx], [0, qy], '单位圆半径',
                             linestyle=':', color='#6b7280'),
                   _xy_layer(projection_x, projection_y, '正交投影',
                             linestyle='--', color='#2ca02c'),
                   _xy_layer([0, x[j]], [0, y[j]], '极径', color='#ff7f0e'),
                   _xy_layer([qx], [qy], '单位圆动点', marker='o', color='#1f77b4'),
                   _xy_layer([x[j]], [y[j]], '投影足', marker='o', color='#2ca02c'),
                   _xy_layer([0], [0], '极点', marker='o', color='#d62728')]
        text = (f'k = {k}, θ = {math.degrees(t[j]):.6g}°, '
                f'kθ = {math.degrees(k * t[j]):.6g}°, '
                f'(k+1)θ = {math.degrees((k + 1) * t[j]):.6g}°, '
                f'r = cos(kθ) = {r[j]:.6g}')
    elif engine == 'lissajous':
        a, b, d = p['a'], p['b'], p['delta']
        x, y = np.sin(a * t + d), np.sin(b * t)
        guides = [_xy_layer([-1.2, 1.2], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-1.2, 1.2], 'y 轴')]
        current = [_xy_layer([x[j], x[j]], [0, y[j]], 'X 投影',
                             linestyle='--', color='#ff7f0e'),
                   _xy_layer([0, x[j]], [y[j], y[j]], 'Y 投影',
                             linestyle='--', color='#2ca02c')]
        text = f'a = {a:g}, b = {b:g}, δ = {d:.6g}, x = {x[j]:.6g}, y = {y[j]:.6g}'
    elif engine == 'archimedean':
        a, b = p['a'], p['b']
        r = a + b * t
        x, y = r * np.cos(t), r * np.sin(t)
        px, py = x[j], y[j]
        theta = float(t[j])
        arc_t = np.linspace(0.0, theta, max(24, min(240, len(t))))
        arc_r = a + b * arc_t
        extent = max(float(np.max(np.abs(r))), a)
        guides = [_xy_layer([-extent, extent], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-extent, extent], 'y 轴'),
                  _xy_layer(*_circle(0, 0, a), '起始圆',
                            linestyle='--', color='#1f77b4'),
                  _xy_layer([0], [0], '极点', marker='o', color='#d62728')]
        current = [_xy_layer([0, px], [0, py], '极径', color='#ff7f0e'),
                   _xy_layer(arc_r * np.cos(arc_t), arc_r * np.sin(arc_t),
                             '等弧展开', color='#2ca02c', linewidth=1.8)]
        text = (f'a = {a:g}, b = {b:g}, θ = {math.degrees(theta):.6g}°, '
                f'r = a+bθ = {r[j]:.6g}, 弧长 bθ = {b * theta:.6g}')
    elif engine == 'logarithmic':
        r0, b = p['r0'], p['b']
        r = r0 * np.exp(np.clip(b * t, -700, 700))
        x, y = r * np.cos(t), r * np.sin(t)
        px, py = x[j], y[j]
        radius = float(r[j])
        tx = radius * (-math.sin(t[j]) + b * math.cos(t[j]))
        ty = radius * (math.cos(t[j]) + b * math.sin(t[j]))
        norm = math.hypot(tx, ty)
        ux, uy = tx / norm, ty / norm
        h = max(.5, radius * .38)
        tangent_angle = math.atan2(uy, ux)
        delta = (tangent_angle - float(t[j]) + math.pi) % (2 * math.pi) - math.pi
        arc_r = max(.14, radius * .18)
        angle_t = np.linspace(float(t[j]), float(t[j]) + delta, 48)
        extent = max(float(np.max(np.abs(r))), radius)
        guides = [_xy_layer([-extent, extent], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-extent, extent], 'y 轴'),
                  _xy_layer([0], [0], '极点', marker='o', color='#d62728')]
        current = [_xy_layer([0, px], [0, py], '极径', color='#ff7f0e'),
                   _xy_layer([px - h * ux, px + h * ux],
                             [py - h * uy, py + h * uy],
                             '定角切线', color='#2ca02c', linewidth=1.8),
                   _xy_layer(px + arc_r * np.cos(angle_t),
                             py + arc_r * np.sin(angle_t), '切角',
                             color='#9467bd', linewidth=1.6)]
        text = (f'r₀ = {r0:g}, b = {b:g}, θ = {math.degrees(t[j]):.6g}°, '
                f'r = {radius:.6g}, 切角 α = {math.degrees(math.atan(1 / b)):.6g}°')
    elif engine == 'lemniscate':
        a = p['a']
        s = np.sin(t)
        x = a * np.cos(t) / (1 + s * s)
        y = a * s * np.cos(t) / (1 + s * s)
        px, py = x[j], y[j]
        d1 = math.hypot(px + a, py)
        d2 = math.hypot(px - a, py)
        guides = [_xy_layer([-2 * a, 2 * a], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-2 * a, 2 * a], 'y 轴'),
                  _xy_layer([-a, a], [0, 0], '两焦点', marker='o',
                            color='#d62728')]
        current = [_xy_layer([-a, px, a], [0, py, 0], '焦点连线',
                             color='#ff7f0e')]
        text = (f'a = {a:g}, r₁ = {d1:.6g}, r₂ = {d2:.6g}, '
                f'r₁²r₂²+r⁴ = {d1*d1*d2*d2 + (px*px + py*py)**2:.6g}')
    elif engine == 'apollonius':
        k = p['k']
        center = (k * k + 1) / (k * k - 1)
        radius = abs(2 * k / (k * k - 1))
        inner = (k - 1) / (k + 1)
        outer = (k + 1) / (k - 1)
        x = center + radius * np.cos(t)
        y = radius * np.sin(t)
        px, py = x[j], y[j]
        d1 = math.hypot(px + 1, py)
        d2 = math.hypot(px - 1, py)
        guides = [_xy_layer([-2.5, 2.5], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-2.5, 2.5], 'y 轴'),
                  _xy_layer([-1, 1], [0, 0], '两定点', marker='o',
                            color='#d62728'),
                  _xy_layer([inner, outer], [0, 0], '内外分点直径',
                            linestyle='--', color='#1f77b4'),
                  _xy_layer([inner, outer], [0, 0], '内外分点', marker='o',
                            color='#1f77b4'),
                  _xy_layer([center], [0], '圆心', marker='o',
                            color='#6b7280')]
        current = [_xy_layer([-1, px, 1], [0, py, 0], '焦点连线',
                             color='#ff7f0e'),
                   _xy_layer([inner, px, outer], [0, py, 0],
                             '分点直角构造', color='#2ca02c'),
                   _xy_layer([center, px], [0, py], '半径',
                             linestyle=':', color='#6b7280')]
        text = (f'k = {k:g}, PA = {d1:.6g}, PB = {d2:.6g}, '
                f'PA/PB = {d1 / d2:.6g}, 圆心 = {center:.6g}, R = {radius:.6g}')
    elif engine == 'parabola_envelope':
        x = t.copy()
        y = x * x
        px, py = x[j], y[j]
        span = max(3.0, float(np.max(np.abs(x))))
        current_x = np.array([-span, span])
        current_y = 2 * x[j] * current_x - x[j] * x[j]
        guides = [_xy_layer([-span, span], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [0, span * span], 'y 轴')]
        current = [_xy_layer(current_x, current_y, '滑动切线',
                             color='#ff7f0e', linewidth=1.8),
                   _xy_layer([px], [py], '切点', marker='o', color='#2ca02c')]
        text = (f't = {x[j]:.6g}, 切点 = ({px:.6g}, {py:.6g}), '
                f'切线 y = {2*x[j]:.6g}x - {x[j]*x[j]:.6g}')
    elif engine == 'ladder_envelope':
        a = p['a']
        x = a * np.cos(t) ** 3
        y = a * np.sin(t) ** 3
        px, py = x[j], y[j]
        ax = a * math.cos(t[j])
        by = a * math.sin(t[j])
        guides = [_xy_layer([-a, a], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [-a, a], 'y 轴')]
        current = [_xy_layer([ax, 0], [0, by], '滑动梯子',
                             color='#ff7f0e', linewidth=2.0),
                   _xy_layer([ax], [0], 'x 轴端点', marker='o', color='#1f77b4'),
                   _xy_layer([0], [by], 'y 轴端点', marker='o', color='#1f77b4'),
                   _xy_layer([0, px], [0, py], '切点位置',
                             linestyle=':', color='#6b7280')]
        invariant = abs(px) ** (2 / 3) + abs(py) ** (2 / 3)
        text = (f'a = {a:g}, t = {math.degrees(t[j]):.6g}°, '
                f'切点 = ({px:.6g}, {py:.6g}), '
                f'|x|²ᐟ³+|y|²ᐟ³ = {invariant:.6g}')
    elif engine == 'cissoid':
        a = p['a']
        x = a * np.sin(t) ** 3 / np.cos(t)
        y = a * np.sin(t) ** 2
        slope = math.tan(t[j])
        qx, qy = a * slope, a
        bx, by = a * math.sin(t[j]) * math.cos(t[j]), y[j]
        ccx, ccy = _circle(0, a / 2, a / 2, 180)
        endpoint_slope = max(abs(math.tan(t[0])), abs(math.tan(t[-1])))
        span = max(float(np.max(np.abs(x[np.isfinite(x)]))), 2 * a,
                   a * endpoint_slope * 1.08)
        guides = [_xy_layer(ccx, ccy, '构造圆', linestyle='--', color='#1f77b4'),
                  _xy_layer([-span, span], [a, a], '渐近线 y=a',
                            linestyle='--', color='#d62728'),
                  _xy_layer([-span, span], [0, 0], 'x 轴'),
                  _xy_layer([0, 0], [0, 2 * a], 'y 轴'),
                  _xy_layer([0], [a], '直径端点', marker='o', color='#1f77b4')]
        current = [_xy_layer([0, qx], [0, qy], '生成射线', color='#ff7f0e'),
                   _xy_layer([0, bx], [0, by], '构造半径',
                             linestyle=':', color='#6b7280'),
                   _xy_layer([bx, x[j]], [by, y[j]], '水平投线',
                             linestyle='--', color='#2ca02c'),
                   _xy_layer([qx], [qy], '渐近线交点', marker='o', color='#d62728'),
                   _xy_layer([bx], [by], '圆上交点', marker='o', color='#1f77b4'),
                   _xy_layer([x[j]], [y[j]], '生成点', marker='o', color='#2ca02c')]
        text = (f'a = {a:g}, tan t = {slope:.6g}, '
                f'x = {x[j]:.6g}, y = {y[j]:.6g}')
    else:
        raise ValueError(f'未知曲线引擎：{engine}')
    return x, y, tuple(guides), tuple(current), text


def _envelope_family(engine, p, t0, t1):
    if engine == 'parabola_envelope':
        times = np.linspace(t0, t1, 41)
        span = max(3.0, float(np.max(np.abs(times))))
        xs = np.array([-span, span])
        return tuple(_xy_layer(
            xs, 2 * value * xs - value * value, '包络切线族',
            color='#94a3b8', linewidth=.65, zorder=1.5)
            for value in times)
    if engine == 'ladder_envelope':
        a = p['a']
        times = np.linspace(t0, t1, 41)
        return tuple(_xy_layer(
            [a * math.cos(value), 0], [0, a * math.sin(value)], '包络滑梯族',
            color='#94a3b8', linewidth=.65, zorder=1.5)
            for value in times)
    return ()


def _bounds(preset, full_x, full_y, layers, t0, t1, radial_limit=None):
    if preset.projection == 'polar':
        radial_chunks = [np.asarray(full_y, float)]
        radial_chunks.extend(np.hypot(layer.x, layer.y) for layer in layers)
        radial = np.concatenate(radial_chunks)
        radial = radial[np.isfinite(radial)]
        if not radial.size:
            return math.degrees(t0), math.degrees(t1), -1.2, 1.2
        r1 = float(radial_limit) if radial_limit is not None else float(
            np.max(np.abs(radial)))
        margin = max(r1 * .08, .08, 1e-6)
        return math.degrees(t0), math.degrees(t1), 0.0, r1 + margin
    chunks_x, chunks_y = [full_x], [full_y]
    for layer in layers:
        chunks_x.append(layer.x)
        chunks_y.append(layer.y)
    x = np.concatenate(chunks_x)
    y = np.concatenate(chunks_y)
    finite = np.isfinite(x) & np.isfinite(y)
    if not finite.any():
        return (-1.0, 1.0, -1.0, 1.0)
    x0, x1 = float(np.min(x[finite])), float(np.max(x[finite]))
    y0, y1 = float(np.min(y[finite])), float(np.max(y[finite]))
    px = max((x1 - x0) * .08, max(abs(x1), abs(x0), 1.0) * .03, 1e-6)
    py = max((y1 - y0) * .08, max(abs(y1), abs(y0), 1.0) * .03, 1e-6)
    return x0 - px, x1 + px, y0 - py, y1 + py


def make_frame(preset, params, progress=0.0, samples=None, show_full=True,
               t0=None, t1=None, show_envelope=False):
    """生成一帧纯数据快照；progress∈[0,1] 控制已生成轨迹的比例。"""
    p = _validate_params(preset, params)
    try:
        q = float(progress)
    except (TypeError, ValueError) as exc:
        raise ValueError('进度必须是数值') from exc
    if not math.isfinite(q):
        raise ValueError('进度必须是有限数值')
    q = min(1.0, max(0.0, q))
    if samples is None:
        n = preset.samples
    else:
        try:
            raw_n = float(samples)
        except (TypeError, ValueError) as exc:
            raise ValueError('采样点数必须是整数') from exc
        if not math.isfinite(raw_n) or raw_n != int(raw_n):
            raise ValueError('采样点数必须是整数')
        n = int(raw_n)
    if n < 2 or n > 20000:
        raise ValueError('采样点数必须在 2–20000 之间')
    t0 = float(preset.t0 if t0 is None else t0)
    t1 = float(preset.t1 if t1 is None else t1)
    if not (math.isfinite(t0) and math.isfinite(t1) and t0 < t1):
        raise ValueError('参数区间必须有限且 t0<t1')
    times = np.linspace(t0, t1, n)
    count = max(1, int(round((n - 1) * q)) + 1)
    morph_e = p['emax'] * q if preset.engine == 'polar_conic_morph' else None
    x, y, guides, current, text = _geometry(
        preset.engine, times, p, current_index=count - 1, morph_e=morph_e)
    if preset.projection == 'polar':
        radial = x * np.cos(times) + y * np.sin(times)
        x, y = np.degrees(times), radial
    valid = np.flatnonzero(np.isfinite(x[:count]) & np.isfinite(y[:count]))
    if valid.size:
        j = int(valid[-1])
    else:
        valid_full = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        j = int(valid_full[0]) if valid_full.size else 0
    px = float(x[j]) if preset.projection == 'cartesian' else float(
        math.degrees(times[j]))
    py = float(y[j])
    layers = guides + current
    envelope_layers = (_envelope_family(preset.engine, p, t0, t1)
                       if show_envelope else ())
    return Frame(
        name=preset.name, formula=preset.formula, projection=preset.projection,
        t=float(times[j]), progress=q, count=count, total=n,
        x=x[:count], y=y[:count],
        full_x=x if show_full else np.empty(0),
        full_y=y if show_full else np.empty(0),
        layers=layers, point_x=px, point_y=py,
        bounds=_bounds(preset, x, y, guides, t0, t1,
                       radial_limit=4 * p['p'] if preset.engine == 'polar_conic_morph'
                       else None), text=text, envelope_layers=envelope_layers)


def _self_test():
    """运行不依赖具体预设目录的数学与几何自测，返回检查数。"""
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    def fixture(engine, params=(), t0=0.0, t1=2 * math.pi, samples=1200,
                projection='cartesian', equal=True):
        specs = tuple(Parameter(key, key, float(default), rule)
                      for key, default, rule in params)
        return Preset('selftest', 'selftest', engine, '', '', specs,
                      t0, t1, samples, projection, equal)

    circle = fixture('circle', (('r', 1, 'positive'),), samples=100)
    para = fixture('parabola', (('p', 1, 'positive'),))
    hyp = fixture('hyperbola', (('a', 4, 'positive'), ('b', 2, 'positive')),
                  -3, 3)
    inv = fixture('involute', (('a', 1, 'positive'),))
    polar = fixture('polar_conic', (('p', 1, 'positive'), ('e', .5, 'real')),
                    projection='polar', equal=False)
    trochoid = fixture('trochoid', (('r1', 1, 'positive'), ('r2', 1, 'positive')))
    cissoid = fixture('cissoid', (('a', 1.2, 'positive'),),
                      -1.1, 1.1, equal=False)
    arch = fixture('archimedean', (('a', 1, 'positive'), ('b', .18, 'positive')),
                   t1=4 * math.pi, equal=False)
    log = fixture('logarithmic', (('r0', 1, 'positive'), ('b', .14, 'nonzero')),
                 t1=4 * math.pi, equal=False)
    lem = fixture('lemniscate', (('a', 2, 'positive'),))
    apo = fixture('apollonius', (('k', 2, 'real'),))
    env = fixture('parabola_envelope', t0=-2.4, t1=2.4, equal=False)
    ladder = fixture('ladder_envelope', (('a', 3, 'positive'),))
    rose = fixture('rose', (('k', 3, 'positive_int'),),
                   projection='polar', equal=False)
    morph = fixture('polar_conic_morph',
                    (('p', 1, 'positive'), ('emax', 2, 'real')),
                    projection='polar', equal=False)

    fc = make_frame(circle, {'r': 2}, 1, samples=100)
    check(np.allclose(fc.x ** 2 + fc.y ** 2, 4), '圆方程')
    fp = make_frame(para, {'p': 2}, 1, samples=101)
    check(np.allclose(fp.y ** 2, 4 * fp.x), '抛物线方程')
    fh = make_frame(hyp, {'a': 3, 'b': 2}, 1)
    check(np.allclose(fh.x ** 2 / 9 - fh.y ** 2 / 4, 1), '双曲线未误用椭圆引擎')
    differences = []
    for q in np.linspace(0, 1, 9):
        frame = make_frame(hyp, {'a': 3, 'b': 2}, float(q), samples=257)
        c = math.hypot(3, 2)
        d1 = math.hypot(frame.point_x + c, frame.point_y)
        d2 = math.hypot(frame.point_x - c, frame.point_y)
        differences.append(abs(d1 - d2))
        check(f'|d₁-d₂| = {differences[-1]:.6g}' in frame.text,
              f'双曲线 {q:.2f} 焦点距离读数')
    check(np.allclose(differences, 6, rtol=1e-10, atol=1e-10),
          '双曲线距离差恒为 2a')
    fi = make_frame(inv, {'a': 2}, 1)
    radial = np.array([2 * math.cos(fi.t), 2 * math.sin(fi.t)])
    tangent = np.array([fi.point_x, fi.point_y]) - radial
    check(abs(float(np.dot(radial, tangent))) < 1e-10, '渐开线切线段垂直于半径')
    fpol = make_frame(polar, {'p': 1, 'e': 1.5}, 1)
    check(np.isnan(fpol.full_y).any(), '极坐标双曲线奇点断开')

    ft = make_frame(trochoid, {'r1': 1, 'r2': 2}, .43, samples=257)
    diameter1 = next(layer for layer in ft.layers if layer.label == '直径 1')
    diameter2 = next(layer for layer in ft.layers if layer.label == '直径 2')
    v1 = np.array([diameter1.x[1] - diameter1.x[0],
                   diameter1.y[1] - diameter1.y[0]])
    v2 = np.array([diameter2.x[1] - diameter2.x[0],
                   diameter2.y[1] - diameter2.y[0]])
    check(abs(float(np.dot(v1, v2))) < 1e-10 and
          np.allclose([np.linalg.norm(v1), np.linalg.norm(v2)], [4, 4]),
          '摆线两条直径互相垂直且等于 2r₂')
    check(np.allclose([(diameter1.x.sum() + diameter2.x.sum()) / 4,
                       (diameter1.y.sum() + diameter2.y.sum()) / 4],
                      [ft.t, 2]), '摆线直径中点跟随圆心')
    labels = {layer.label for layer in ft.layers}
    check('接触点' not in labels and '接触半径' not in labels and
          {'滚动圆', '直径 1', '直径 2', '半径', '圆心'} <= labels,
          '摆线仅保留滚动圆、直径、追踪半径与圆心')
    check('弧长' in ft.text and '= |x|' in ft.text, '摆线无滑动弧长读数')

    fciss = make_frame(cissoid, {'a': 1.5}, .43, samples=257)
    radius = next(layer for layer in fciss.layers if layer.label == '构造半径')
    circle_point = np.array([radius.x[1], radius.y[1]])
    point = np.array([fciss.point_x, fciss.point_y])
    projection = next(layer for layer in fciss.layers if layer.label == '水平投线')
    check(np.allclose(radius.x[0], 0) and np.isclose(circle_point[1], point[1]) and
          np.isclose(circle_point[0] ** 2 + circle_point[1] ** 2,
                     1.5 * circle_point[1]) and
          np.isclose(point[0], point[1] * math.tan(fciss.t)) and
          np.allclose([projection.x[0], projection.y[0]], circle_point),
          '蔓叶线 X/Y 倒置后由固定圆、构造半径和水平投线生成')

    fa = make_frame(arch, {'a': 1, 'b': .18}, .61, samples=301)
    check(np.isclose(math.hypot(fa.point_x, fa.point_y) - 1, .18 * fa.t) and
          '弧长 bθ' in fa.text, '阿基米德螺线极径增量等于等弧展开长度')
    fl = make_frame(log, {'r0': 1, 'b': .14}, .61, samples=301)
    tangent = next(layer for layer in fl.layers if layer.label == '定角切线')
    radial = np.array([fl.point_x, fl.point_y])
    direction = np.array([tangent.x[1] - tangent.x[0],
                          tangent.y[1] - tangent.y[0]])
    cosine = abs(float(np.dot(radial, direction) /
                       (np.linalg.norm(radial) * np.linalg.norm(direction))))
    check(np.isclose(cosine, .14 / math.hypot(1, .14)) and
          '切角 α' in fl.text, '等角螺线切线与极径夹角恒定')
    identities = []
    for q in (.1, .3, .5, .7, .9):
        frame = make_frame(lem, {'a': 2}, q, samples=301)
        d1 = math.hypot(frame.point_x + 2, frame.point_y)
        d2 = math.hypot(frame.point_x - 2, frame.point_y)
        identities.append(d1*d1*d2*d2 + (frame.point_x**2 + frame.point_y**2)**2)
    check(np.allclose(identities, 16), '伯努利双纽线焦点距离恒等式')
    fapo = make_frame(apo, {'k': 2}, .61, samples=301)
    triangle = next(layer for layer in fapo.layers if layer.label == '分点直角构造')
    v1 = np.array([fapo.point_x - triangle.x[0], fapo.point_y - triangle.y[0]])
    v2 = np.array([triangle.x[2] - fapo.point_x, triangle.y[2] - fapo.point_y])
    d1 = math.hypot(fapo.point_x + 1, fapo.point_y)
    d2 = math.hypot(fapo.point_x - 1, fapo.point_y)
    check(abs(float(np.dot(v1, v2))) < 1e-10 and np.isclose(d1 / d2, 2),
          '阿波罗尼斯圆保持距离比且内外分点夹角为直角')
    fe = make_frame(env, {}, .61, samples=301)
    tangent = next(layer for layer in fe.layers if layer.label == '滑动切线')
    check(np.isclose(fe.point_y, fe.point_x**2) and
          np.isclose(tangent.y[0] - tangent.y[1],
                     2 * fe.t * (tangent.x[0] - tangent.x[1])) and
          '切线' in fe.text, '抛物线切线随切点移动并包络原曲线')
    fad = make_frame(ladder, {'a': 3}, .61, samples=301)
    segment = next(layer for layer in fad.layers if layer.label == '滑动梯子')
    length = math.hypot(segment.x[0], segment.y[1])
    invariant = abs(fad.point_x)**(2/3) + abs(fad.point_y)**(2/3)
    check(np.isclose(length, 3) and np.isclose(invariant, 3**(2/3)),
          '滑梯长度固定且各位置切线包络星形线')
    overlay = make_frame(env, {}, .61, samples=301, show_envelope=True)
    check(len(overlay.envelope_layers) == 41 and
          all(layer.label == '包络切线族' for layer in overlay.envelope_layers) and
          not fe.envelope_layers, '包络线叠加模式生成整族切线且默认关闭')
    overlay_ad = make_frame(ladder, {'a': 3}, .61, samples=301,
                            show_envelope=True)
    check(len(overlay_ad.envelope_layers) == 41 and
          all(np.isclose(math.hypot(layer.x[0], layer.y[1]), 3)
              for layer in overlay_ad.envelope_layers),
          '滑梯叠加族保持每根滑梯长度不变')

    frose = make_frame(rose, {'k': 3}, .43, samples=257)
    qlayer = next(layer for layer in frose.layers if layer.label == '单位圆动点')
    theta = math.radians(frose.point_x)
    direction = np.array([math.cos(theta), math.sin(theta)])
    rose_point = frose.point_y * direction
    qpoint = np.array([qlayer.x[0], qlayer.y[0]])
    check(np.isclose(np.linalg.norm(qpoint), 1) and
          abs(float(np.dot(rose_point - qpoint, direction))) < 1e-10,
          '玫瑰线是单位圆动点在极径上的正交投影')

    morph_frames = [make_frame(morph, {'p': 1, 'emax': 2}, q, samples=257)
                    for q in (.25, .5, .75)]
    check(all('（椭圆）' in frame.text for frame in morph_frames[:1]) and
          '（抛物线）' in morph_frames[1].text and
          '（双曲线）' in morph_frames[2].text,
          '极坐标圆锥随 e 连续经历椭圆/抛物线/双曲线')
    check(all(frame.bounds == morph_frames[0].bounds for frame in morph_frames),
          '极坐标圆锥互变期间坐标范围固定')
    labels = {layer.label for layer in morph_frames[0].layers}
    check({'椭圆参考 e=0.5', '抛物线参考 e=1', '双曲线参考 e=1.5'} <= labels,
          '极坐标圆锥互变显示三类参考曲线')

    check(make_frame(circle, {'r': 1}, -5).count == 1 and
          make_frame(circle, {'r': 1}, 5).count == circle.samples, '进度夹取')
    check(make_frame(circle, {'r': 1}, 1, show_full=False).full_x.size == 0,
          '可关闭完整参考轨迹')
    for bad in ({}, {'r': 0}, {'r': float('nan')}):
        try:
            make_frame(circle, bad)
        except ValueError:
            pass
        else:
            raise AssertionError('非法参数未拒绝')
    check(True, '非法参数拒绝')
    return len(checks)


if __name__ == '__main__':
    print(f'CURVETRACE_CORE_SELFTEST_OK {_self_test()}')
