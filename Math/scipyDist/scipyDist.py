# -*- coding: utf-8 -*-
"""scipyDist — scipy 概率分布演示纯数学核心（无 GUI，配套 scipyDistGUI.py）。

职责：
- 枚举 scipy 连续 / 离散分布（stats._continuous_distns / _discrete_distns 的
  _distn_names），按「主类（连续/离散）→ 类别（手工形态族 + 支撑集兜底）→
  分布函数」三级组织。
- describe(name)：解析形状参数名，用「候选值 × 有效性扫描」自动给出合法默认
  参数（不逐分布硬编码）；返回支撑区间。
- 绘图助手：x_grid / value_grid / pdf / sample / hist（连续 PDF、离散整数 PMF，
  直方图按总样本数归一，截断范围不改变概率质量）。
- layout_options(n)：子图网格的「视觉协调」候选（单边≤5、空位≤2、默认最方）。
- compose_plan(...)：把每个参数的角色（静态 static / 多线 line / 子图 sub /
  动图 anim）组合成「单元格 × 曲线 × 动画」结构，供视图绘制。

三种对比方案是「跨参数组合」而非互斥：子图参数的取值笛卡尔积决定网格单元格，
多线参数的取值笛卡尔积决定每格内的多条曲线（图例），至多一个动图参数沿
[c0,c1] 连续扫描、实时重绘整幅图。视图将动图录值解释为 a,b,n：
n 是步长绝对值，b<a 时反向；n>abs(b-a) 时 n 为等分步数。
每个参数至多担任一种角色。
"""

# 自诉字典：manager 以 AST 读取；requires 触发环境检测（本机无 scipy 时提示）
TOOL_INFO = {
    'desc': 'scipy 概率分布演示：PDF 曲线 + 采样直方图，参数多线/子图/动图三方案组合',
    'features': ['连续/离散 → 形态族 → 分布函数三级选择',
                 '每参数可选 静态/多线/子图/动图 角色，跨参数组合成 网格×曲线×实时扫描',
                 'PDF 曲线与随机采样直方图叠加（可开关，截断范围不重复归一）',
                 '各曲线独立配色，半透明直方图与对应 PDF 同色',
                 '公共 x 范围与 hist 范围/bins 统一控制；可生成独立绘图脚本',
                 '子图网格视觉协调布局候选；动图参数沿区间实时变化'],
    'requires': ['scipy'],
}

import colorsys
import itertools
import math
import warnings
from collections import namedtuple

import numpy as np

from scipy import stats
import scipy.stats._continuous_distns as _cd
import scipy.stats._discrete_distns as _dd

CONT_NAMES = list(_cd._distn_names)
DISC_NAMES = list(_dd._distn_names)

# 位置/尺度参数：连续含 loc/scale；离散 scipy 不接受 scale（仅 loc）
COMMON_PARAMS = ('loc', 'scale')
COMMON_CONT = ('loc', 'scale')
COMMON_DISC = ('loc',)

CURVE_COLORS = (
    '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
    '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
    '#393b79', '#637939', '#8c6d31', '#843c39', '#7b4173',
    '#3182bd', '#e6550d', '#31a354', '#756bb1', '#636363')


def curve_color(index):
    """稳定曲线配色；前 20 色固定，更多曲线按黄金角生成不同色相。"""
    i = max(0, int(index))
    if i < len(CURVE_COLORS):
        return CURVE_COLORS[i]
    hue = (0.13 + (i - len(CURVE_COLORS)) * 0.618033988749895) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.62, 0.82)
    return f'#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}'


def dist_obj(name):
    """按名取 scipy 分布生成器实例。"""
    return getattr(stats, name)


def is_discrete(name):
    return name in DISC_NAMES


def main_class(name):
    return '离散' if is_discrete(name) else '连续'


def shape_names(dist):
    s = dist.shapes
    if not s:
        return []
    return [p.strip() for p in s.split(',') if p.strip()]


def common_params(name):
    return COMMON_DISC if is_discrete(name) else COMMON_CONT


def all_params(name):
    """该分布的全部可调参数名：形状参数 + loc（离散）/ + loc + scale（连续）。"""
    return shape_names(dist_obj(name)) + list(common_params(name))


# 手工形态族（连续）：常见分布显式归类，其余按支撑集兜底
_CONT_FAMILY = {
    'norm': '对称单峰', 'logistic': '对称单峰', 'cauchy': '对称单峰',
    'laplace': '对称单峰', 'hyperbolic_secant': '对称单峰',
    'uniform': '有界族', 'beta': '有界族', 'arcsine': '有界族',
    'triang': '有界族', 'powerlaw': '有界族', 'reciprocal': '有界族',
    'cosine': '有界族', 'crystallography': '有界族',
    'expon': '正半轴单峰', 'gamma': '正半轴单峰', 'chi2': '正半轴单峰',
    'erlang': '正半轴单峰', 'chi': '正半轴单峰', 'rayleigh': '正半轴单峰',
    'maxwell': '正半轴单峰', 'weibull_min': '正半轴单峰',
    'loggamma': '正半轴单峰', 'moyal': '正半轴单峰',
    'lognormal': '正半轴重尾', 'pareto': '正半轴重尾',
    'lomax': '正半轴重尾', 'genpareto': '正半轴重尾', 'burr': '正半轴重尾',
    'burr12': '正半轴重尾', 'fisk': '正半轴重尾', 'invgamma': '正半轴重尾',
    'invweibull': '正半轴重尾', 'invgauss': '正半轴重尾',
    'levy': '正半轴重尾', 'levy_stable': '正半轴重尾',
    'gengamma': '广义多参', 'genbeta': '广义多参', 'genlogistic': '广义多参',
    'gennorm': '广义多参', 'genhyperbolic': '广义多参', 'johnsonsb': '广义多参',
    'johnsonsu': '广义多参', 'powernorm': '广义多参', 'skewnorm': '广义多参',
    'norminvgauss': '广义多参', 'truncnorm': '广义多参',
    'gumbel_r': '极值/次序', 'gumbel_l': '极值/次序',
    'frechet_r': '极值/次序', 'frechet_l': '极值/次序',
    'genextreme': '极值/次序', 'gompertz': '极值/次序',
    'gompertz_r': '极值/次序', 'weibull_max': '极值/次序',
    'ksone': '极值/次序', 'kstwo': '极值/次序', 'kstwobign': '极值/次序',
    'studentized_range': '极值/次序',
    't': '位置尺度·尾部', 'ncf': '位置尺度·尾部', 'ncx2': '位置尺度·尾部',
    'nct': '位置尺度·尾部', 'alpha': '位置尺度·尾部',
}
# 手工形态族（离散）
_DISC_FAMILY = {
    'poisson': '计数族', 'nbinom': '计数族', 'geom': '计数族',
    'logser': '计数族', 'poisson_binom': '计数族', 'skellam': '计数族',
    'yulesimon': '计数族', 'planck': '计数族',
    'binom': '有限支撑', 'betabinom': '有限支撑', 'betanbinom': '有限支撑',
    'hypergeom': '有限支撑', 'nhypergeom': '有限支撑',
    'nchypergeom_fisher': '有限支撑', 'nchypergeom_wallenius': '有限支撑',
    'randint': '有限支撑', 'zipf': '有限支撑', 'zipfian': '有限支撑',
    'dlaplace': '有界整数', 'bernoulli': '有界整数',
    'boltzmann': '计数族',
}

# 候选默认值（顺序即优先级：先试简单值）。同时含浮点与整数候选，
# 让有效性扫描自动筛掉类型不符者（如二项 n 需整数、p 需 (0,1)）。
_CANDIDATES = [2.0, 1.0, 0.5, 3.0, 1.5, 5, 10, 0.3, 0.7, 4.0, 7, 0.1, 2, 3, 6]


def _support_ok(dist, args):
    try:
        lo, hi = dist.support(*args)
    except Exception:
        return None
    if not (np.isfinite(lo) or np.isneginf(lo)) or hi == lo:
        return None
    if hi <= lo:
        return None
    return lo, hi


def _interior(lo, hi):
    if np.isfinite(lo) and np.isfinite(hi):
        return 0.5 * (lo + hi)
    if np.isfinite(lo):
        return lo + 1.0
    if np.isfinite(hi):
        return hi - 1.0
    return 0.0


def _valid_args(dist, args):
    """参数组合是否给出一个非退化、可求值的分布。"""
    sp = _support_ok(dist, args)
    if sp is None:
        return False
    fn = dist.pmf if is_discrete(dist.name) else dist.pdf
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            if is_discrete(dist.name):
                points = dist.ppf(np.array([0.1, 0.5, 0.9]), *args)
                y = fn(points, *args)
                lo, hi = sp
                if np.isfinite(lo) and np.isfinite(hi):
                    ends = fn(np.array([lo, hi]), *args)
                    if not np.all(np.isfinite(ends) & (ends > 0)):
                        return False
            else:
                x = _interior(*sp)
                y = fn(x, *args)
                y2 = fn(np.array([x, x]), *args)
        except Exception:
            return False
    if is_discrete(dist.name):
        points = np.asarray(points)
        y = np.asarray(y)
        return bool(points[0] < points[-1] and
                    np.any(np.isfinite(y) & (y > 0)))
    return bool(np.all(np.isfinite(y2)) and np.any(np.asarray(y) > 0))


def default_shape_args(name):
    """扫描候选值积，返回首个有效的形状参数元组；无解返回 None。"""
    dist = dist_obj(name)
    ns = len(shape_names(dist))
    if ns == 0:
        return ()
    for combo in itertools.product(_CANDIDATES, repeat=ns):
        if _valid_args(dist, combo):
            return combo
    return None


def family(name):
    """类别：手工族优先，否则按支撑集兜底。"""
    if is_discrete(name):
        if name in _DISC_FAMILY:
            return _DISC_FAMILY[name]
        return '其他离散'
    if name in _CONT_FAMILY:
        return _CONT_FAMILY[name]
    dist = dist_obj(name)
    args = default_shape_args(name)
    sp = _support_ok(dist, args) if args is not None else None
    if sp is None:
        return '其他连续'
    lo, hi = sp
    if np.isfinite(lo) and np.isfinite(hi):
        return '有界族'
    if np.isfinite(lo) and not np.isfinite(hi):
        return '正半轴族' if lo >= 0 else '右半轴族'
    if not np.isfinite(lo) and np.isfinite(hi):
        return '左半轴族'
    return '全域族'


_Doc = namedtuple('DistDoc', 'name main family shapes params defaults '
                             'support discrete ok')


def describe(name):
    """选中分布的完整描述（视图据此建参数行）。"""
    dist = dist_obj(name)
    shp = shape_names(dist)
    defaults = default_shape_args(name)
    ok = defaults is not None
    common = list(common_params(name))
    params = shp + common
    if ok:
        full = tuple(defaults) + ((0.0, 1.0) if common == list(COMMON_CONT)
                                  else (0.0,))
        sp = _support_ok(dist, tuple(defaults))
    else:
        full = None
        sp = None
    return _Doc(name=name, main=main_class(name), family=family(name),
                shapes=shp, params=params, defaults=full, support=sp,
                discrete=is_discrete(name), ok=ok)


def catalog():
    """三级目录：[(main, [(family, [name,...]), ...]), ...]，族内按名排序。"""
    groups = {'连续': {}, '离散': {}}
    for nm in CONT_NAMES:
        groups['连续'].setdefault(family(nm), []).append(nm)
    for nm in DISC_NAMES:
        groups['离散'].setdefault(family(nm), []).append(nm)
    out = []
    for main in ('连续', '离散'):
        fams = sorted(groups[main])
        out.append((main, [(f, sorted(groups[main][f])) for f in fams]))
    return out


# ======================================================================
# 绘图助手
# ======================================================================
def x_grid(support, interval=None, n=600):
    """x 采样网格：默认取支撑的 [0.0005,0.9995] 分位，或用户给定区间。"""
    lo, hi = interval if interval is not None else support
    if not (np.isfinite(lo) and np.isfinite(hi)) or hi <= lo:
        lo, hi = -5.0, 5.0
    return np.linspace(lo, hi, int(n))


def quantile_range(dist, args, q=(0.0005, 0.9995)):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        try:
            lo, hi = dist.ppf(np.array(q), *args)
        except Exception:
            sp = _support_ok(dist, args)
            if sp is None:
                return -5.0, 5.0
            lo, hi = sp
    if not (np.isfinite(lo) and np.isfinite(hi)) or hi <= lo:
        sp = _support_ok(dist, args)
        lo, hi = sp if sp else (-5.0, 5.0)
    return float(lo), float(hi)


def pdf_curve(dist, args, x):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        if is_discrete(dist.name):
            y = dist.pmf(x, *args)
        else:
            y = dist.pdf(x, *args)
    return np.nan_to_num(np.asarray(y, float), nan=0.0, posinf=0.0, neginf=0.0)


def value_grid(dist, args, xlo, xhi, n=600, max_points=5000):
    """连续分布用线性网格；离散分布只取支撑内的整数点。"""
    if not (np.isfinite(xlo) and np.isfinite(xhi)) or xhi <= xlo:
        xlo, xhi = quantile_range(dist, args)
    if not is_discrete(dist.name):
        return np.linspace(xlo, xhi, int(n))
    lo = int(math.ceil(xlo))
    hi = int(math.floor(xhi))
    if hi - lo + 1 <= max_points:
        return np.arange(lo, hi + 1, dtype=float)
    qlo, qhi = quantile_range(dist, args)
    lo = max(lo, int(math.ceil(qlo)))
    hi = min(hi, int(math.floor(qhi)))
    if hi - lo + 1 <= max_points:
        return np.arange(lo, hi + 1, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        vals = np.unique(dist.ppf(np.linspace(0.001, 0.999, int(n)), *args))
    vals = vals[np.isfinite(vals) & (vals >= xlo) & (vals <= xhi)]
    return np.unique(np.rint(vals)).astype(float)


def sample(dist, args, n, seed=0):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return dist.rvs(*args, size=int(n), random_state=int(seed))


def hist_of(dist, args, n, bins, rng, seed=0):
    """采样直方图；高度按总样本数归一，截断范围不会被人为放大到面积 1。"""
    n = int(n)
    xs = np.asarray(sample(dist, args, n, seed), float)
    xs = xs[np.isfinite(xs)]
    counts, edges = np.histogram(xs, bins=int(bins), range=rng)
    widths = np.diff(edges)
    heights = np.divide(counts.astype(float), n * widths,
                        out=np.zeros_like(widths, dtype=float),
                        where=widths > 0)
    return edges[:-1], widths, heights


# ======================================================================
# 子图网格：视觉协调布局候选
# ======================================================================
def layout_options(n):
    """n 个单元格的 (行,列) 候选，最方优先。规则：单边≤5、空位≤2，且行列均必要
    （去掉任一行/列就放不下 n），故 n=2→1x2/2x1，6→2x3/3x2，7→2x4/4x2/3x3，
    12→3x4/4x3；超限（n>25）回退近方。"""
    n = max(1, int(n))
    if n == 1:
        return [(1, 1)]
    max_side, max_empty = 5, 2
    cands = set()
    for r in range(1, max_side + 1):
        c = math.ceil(n / r)
        if c > max_side:
            continue
        if r * c - n > max_empty:
            continue
        # 行列均必要：少一行或少一列都装不下 n
        if (r - 1) * c < n and r * (c - 1) < n:
            cands.add((r, c))
            cands.add((c, r))
    if not cands:
        r = math.ceil(math.sqrt(n))
        c = math.ceil(n / r)
        cands = {(r, c), (c, r)}

    def key(rc):
        r, c = rc
        return (abs(r - c), r * c - n, r * c, r)
    return sorted(cands, key=key)


# ======================================================================
# 组合方案：每参数角色 → 单元格 × 曲线 × 动画
# ======================================================================
Plan = namedtuple('Plan', 'params sub line anim static cells curves has_anim')


def compose_plan(params, roles, values):
    """params: 参数名列表；roles: {name:'static'|'line'|'sub'|'anim'}；
    values: {name: 静态值 或 值列表 或 (c0,c1)}。返回 Plan。
    约束：至多一个 anim；sub/line 需 >=2 值方有意义（<2 退化为 static）。"""
    sub, line, anim = [], [], None
    static = {}
    for p in params:
        role = roles.get(p, 'static')
        val = values.get(p)
        if role == 'anim' and anim is None and isinstance(val, (tuple, list)) \
                and len(val) == 2:
            anim = (p, float(val[0]), float(val[1]))
        elif role == 'sub' and isinstance(val, (list, tuple)) and len(val) >= 2:
            sub.append((p, list(val)))
        elif role == 'line' and isinstance(val, (list, tuple)) and len(val) >= 2:
            line.append((p, list(val)))
        else:
            static[p] = val[0] if isinstance(val, (list, tuple)) and val else val
    # 笛卡尔积
    cell_keys = [p for p, _ in sub]
    cell_vals = [v for _, v in sub]
    cells = [dict(zip(cell_keys, combo))
             for combo in itertools.product(*cell_vals)] if sub else [{}]
    curve_keys = [p for p, _ in line]
    curve_vals = [v for _, v in line]
    curves = [dict(zip(curve_keys, combo))
              for combo in itertools.product(*curve_vals)] if line else [{}]
    return Plan(params=list(params), sub=sub, line=line, anim=anim,
                static=static, cells=cells, curves=curves,
                has_anim=anim is not None)


def merged_args(plan, cell, curve, anim_val, dist_name):
    """某单元格某曲线在某动画值下的完整参数元组（形状参数 + loc[/scale]）。"""
    dist = dist_obj(dist_name)
    order = shape_names(dist) + list(common_params(dist_name))
    eff = dict(plan.static)
    eff.update(cell)
    eff.update(curve)
    if plan.anim is not None:
        eff[plan.anim[0]] = anim_val
    return tuple(eff.get(p, 0.0 if p == 'loc' else 1.0) for p in order)


def label_of(mapping, keys):
    if not keys:
        return ''
    return ', '.join(f'{k}={_fmt(mapping[k])}' for k in keys)


def _fmt(v):
    try:
        return f'{float(v):g}'
    except (TypeError, ValueError):
        return str(v)


# ======================================================================
# 自测
# ======================================================================
def _self_test():
    ok = 0
    def ck(name, cond):
        nonlocal ok
        assert cond, name
        ok += 1
        print('OK', name)

    ck('枚举数量', len(CONT_NAMES) >= 100 and len(DISC_NAMES) >= 15)
    colors = [curve_color(i) for i in range(64)]
    ck('曲线配色稳定', colors == [curve_color(i) for i in range(64)])
    ck('曲线配色合法且唯一', len(set(colors)) == 64 and
       all(len(c) == 7 and c.startswith('#') for c in colors))
    ck('norm 无形状', shape_names(stats.norm) == [])
    ck('gamma 形状 a', shape_names(stats.gamma) == ['a'])
    ck('beta 形状 a,b', shape_names(stats.beta) == ['a', 'b'])

    # 默认参数扫描：常见分布应有效且落在支撑内
    for nm in ['norm', 'gamma', 'beta', 'lognorm', 'chi2', 'expon',
               'weibull_min', 'uniform', 't']:
        d = describe(nm)
        ck(f'{nm} 默认有效', d.ok and d.support is not None)
        dist = dist_obj(nm)
        ck(f'{nm} 默认 pdf>0',
           _valid_args(dist, d.defaults[:-2]))

    # 离散：binom 需整数 n，扫描应给合法组合；离散仅 loc 无 scale
    db = describe('binom')
    ck('binom 默认有效', db.ok)
    ck('binom 参数顺序', db.params == ['n', 'p', 'loc'])
    ck('离散无 scale', 'scale' not in db.params)
    # 离散采样/求值不因 scale 报错
    dk = describe('poisson')
    ck('poisson 仅 loc', dk.params == ['mu', 'loc'])
    spk = merged_args(
        compose_plan(dk.params, {'mu': 'static'},
                     {'mu': dk.defaults[0], 'loc': 0.0}),
        {}, {}, 0.0, 'poisson')
    ck('poisson 合并长度2', len(spk) == 2)
    ck('poisson pmf 可求', float(stats.poisson.pmf(1.0, *spk)) > 0)
    dbn = describe('bernoulli')
    ck('bernoulli 默认有效', dbn.ok and dbn.defaults is not None)
    ck('bernoulli 无 scale', 'scale' not in dbn.params)
    bargs = tuple(dbn.defaults)
    bx = value_grid(stats.bernoulli, bargs, 0.0, 1.0)
    by = pdf_curve(stats.bernoulli, bargs, bx)
    ck('离散网格只取整数', np.array_equal(bx, [0.0, 1.0]))
    ck('bernoulli PMF 非全零', np.all(by > 0) and abs(float(by.sum()) - 1) < 1e-12)
    dn = describe('nbinom')
    ck('nbinom 默认非退化', dn.ok and dn.defaults[1] < 1.0)
    nq = quantile_range(stats.nbinom, tuple(dn.defaults))
    ck('nbinom 默认分位有限', np.isfinite(nq).all() and nq[0] < nq[1])

    # 三级目录：连续/离散都在，族非空，分布归入某族
    cat = catalog()
    mains = [m for m, _ in cat]
    ck('目录含连续与离散', mains == ['连续', '离散'])
    fams_c = dict(cat[0][1])
    ck('对称单峰含 norm', 'norm' in fams_c.get('对称单峰', []))
    ck('有界族含 beta', 'beta' in fams_c.get('有界族', []))
    total = sum(len(ns) for _, fl in cat for _, ns in fl)
    ck('目录覆盖全部分布', total == len(CONT_NAMES) + len(DISC_NAMES))

    # 布局候选：复现需求示例
    def pairs(n):
        return set(layout_options(n))
    ck('n=2 布局', pairs(2) == {(1, 2), (2, 1)})
    ck('n=6 布局仅 2x3/3x2', pairs(6) == {(2, 3), (3, 2)})
    ck('n=12 布局仅 3x4/4x3', pairs(12) == {(3, 4), (4, 3)})
    ck('n=5 含 1x5 与 2x3', {(1, 5), (5, 1), (2, 3), (3, 2)} <= pairs(5))
    ck('n=7 拒绝 1x7', (1, 7) not in pairs(7) and (7, 1) not in pairs(7))
    ck('n=7 含 2x4/3x3', {(2, 4), (3, 3)} <= pairs(7))
    ck('n=1 布局', layout_options(1) == [(1, 1)])
    ck('默认布局最方', layout_options(12)[0] in [(3, 4), (4, 3)])

    # 组合方案：子图×多线×动画
    params = ['a', 'loc', 'scale']
    roles = {'a': 'sub', 'loc': 'line', 'scale': 'anim'}
    vals = {'a': [1.0, 2.0, 3.0], 'loc': [-1.0, 0.0],
            'scale': (0.5, 2.0)}
    plan = compose_plan(params, roles, vals)
    ck('单元格数=子图积', len(plan.cells) == 3)
    ck('曲线数=多线积', len(plan.curves) == 2)
    ck('有动画', plan.has_anim and plan.anim[0] == 'scale')
    ck('静态含 scale 退化否', 'scale' not in plan.static)
    args = merged_args(plan, plan.cells[0], plan.curves[0], 1.0, 'gamma')
    ck('合并参数长度', len(args) == 3)
    ck('合并取到子图 a', args[0] == 1.0)
    ck('合并取到多线 loc', args[1] == -1.0)
    ck('合并取到动画 scale', args[2] == 1.0)

    # 约束：至多一个动画；sub/line 值不足退化为静态
    plan2 = compose_plan(['a', 'b'], {'a': 'anim', 'b': 'anim'},
                         {'a': (0, 1), 'b': (0, 1)})
    ck('仅一个动画生效', plan2.anim[0] == 'a' and 'b' in plan2.static)
    plan3 = compose_plan(['a'], {'a': 'line'}, {'a': [1.0]})
    ck('单值多线退化静态', plan3.curves == [{}] and plan3.static['a'] == 1.0)

    # 直方图 density 归一：面积≈1
    rng = quantile_range(stats.gamma, (2.0, 0.0, 1.0))
    left, w, h = hist_of(stats.gamma, (2.0, 0.0, 1.0), 4000, 40, rng, seed=1)
    ck('直方图面积≈1', abs(float(np.sum(h * w)) - 1.0) < 0.15)
    cut = (-1.0, 1.0)
    left, w, h = hist_of(stats.norm, (0.0, 1.0), 20000, 40, cut, seed=2)
    mass = float(np.sum(h * w))
    expected = float(stats.norm.cdf(1.0) - stats.norm.cdf(-1.0))
    ck('截断直方图不重复归一', abs(mass - expected) < 0.02)

    # pdf 与采样一致性：均值接近
    xs = sample(stats.norm, (0.0, 1.0), 20000, seed=3)
    ck('norm 采样均值≈0', abs(float(np.mean(xs))) < 0.05)

    print(f'SCIPYDIST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()