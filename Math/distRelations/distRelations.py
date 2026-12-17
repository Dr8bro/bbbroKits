# -*- coding: utf-8 -*-
"""分布家族关系图与对比核心（无 GUI 依赖，配套 distRelationsGUI.py）。

节点尽量覆盖所给分布家族图；SciPy 未直接实现的节点仍保留在关系图中，
但 comparison_data 只接受可在 scipy.stats 中求解的节点。边方向表示图中的
推导方向，邻域查询按无向关联处理，条件文本说明特例、变换、极限或贝叶斯关系。
"""
import math
from collections import deque

import numpy as np

try:
    import scipyDist as sd
except ModuleNotFoundError:
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                           / 'scipyDist'))
    import scipyDist as sd

TOOL_INFO = {
    'desc': '分布关联与对比：家族关系图、关系条件、邻域探索与 PDF/PMF/CDF 叠加',
    'features': ['依据分布家族图整理特例、变换、极限与贝叶斯关系',
                 '按中心分布和跳数查看局部关系图，保留条件与方向',
                 '支持的两个 SciPy 分布可编辑参数并叠加 PDF/PMF 与 CDF',
                 '可精确参数化的极限关系支持固定坐标范围的逐帧动画演示',
                 '图中未直接实现的分布仍可浏览，但明确标注为不可计算'],
    'requires': ['scipy'],
}

GROUPS = {
    '离散计数': '#8c564b',
    '正态与抽样': '#1f77b4',
    'Gamma 与 Beta': '#2ca02c',
    '正半轴': '#ff7f0e',
    '有界与均匀': '#9467bd',
    '极值与重尾': '#d62728',
    'Logistic 族': '#17becf',
    '其他': '#7f7f7f',
}
GROUP_LABELS_EN = {
    '离散计数': 'Discrete counts', '正态与抽样': 'Normal & sampling',
    'Gamma 与 Beta': 'Gamma & Beta', '正半轴': 'Positive support',
    '有界与均匀': 'Bounded & uniform', '极值与重尾': 'Extremes & heavy tails',
    'Logistic 族': 'Logistic family', '其他': 'Other',
}


def _node(label, group, scipy=None, note=''):
    return dict(label=label, group=group, scipy=scipy, note=note)


NODES = {
    'zipf': _node('Zipf', '离散计数', 'zipf'),
    'discrete_uniform': _node('Discrete uniform', '离散计数', 'randint'),
    'zeta': _node('Zeta', '离散计数', None, '图中节点；SciPy 无同名分布'),
    'rectangular': _node('Rectangular', '离散计数', None,
                         '图中为离散矩形分布；不与连续 uniform 混同'),
    'beta_binomial': _node('Beta-binomial', '离散计数', None),
    'neg_hypergeom': _node('Negative hypergeometric', '离散计数', None),
    'hypergeom': _node('Hypergeometric', '离散计数', 'hypergeom'),
    'logarithmic': _node('Logarithmic', '离散计数', 'logser'),
    'power_series': _node('Power series', '离散计数', None),
    'bernoulli': _node('Bernoulli', '离散计数', 'bernoulli'),
    'binomial': _node('Binomial', '离散计数', 'binom'),
    'poisson': _node('Poisson', '离散计数', 'poisson'),
    'geometric': _node('Geometric', '离散计数', 'geom'),
    'nbinom': _node('Negative binomial', '离散计数', 'nbinom'),
    'discrete_weibull': _node('Discrete Weibull', '离散计数', None),
    'beta_pascal': _node('Beta-Pascal', '离散计数', None),
    'gamma_poisson': _node('Gamma-Poisson', '离散计数', 'nbinom',
                           '按 Gamma 混合 Poisson 的参数化理解'),
    'normal': _node('Normal', '正态与抽样', 'norm'),
    'std_normal': _node('Standard normal', '正态与抽样', 'norm'),
    'gamma': _node('Gamma', 'Gamma 与 Beta', 'gamma'),
    'lognormal': _node('Log normal', '正半轴', 'lognorm'),
    'loggamma': _node('Log gamma', '正半轴', None),
    'invgamma': _node('Inverted gamma', '正半轴', 'invgamma'),
    'gamma_normal': _node('Gamma-normal', '正态与抽样', None),
    'noncentral_beta': _node('Noncentral beta', 'Gamma 与 Beta', None),
    'beta': _node('Beta', 'Gamma 与 Beta', 'beta'),
    'arcsine': _node('Arcsine', 'Gamma 与 Beta', 'arcsine'),
    'invbeta': _node('Inverted beta', 'Gamma 与 Beta', 'betaprime'),
    'chi2': _node('Chi-square', '正态与抽样', 'chi2'),
    'noncentral_chi2': _node('Noncentral chi-square', '正态与抽样', 'ncx2'),
    'noncentral_t': _node('Noncentral t', '正态与抽样', 'nct'),
    'doubly_noncentral_t': _node('Doubly noncentral t', '正态与抽样', None),
    't': _node('Student t', '正态与抽样', 't'),
    'noncentral_f': _node('Noncentral F', '正态与抽样', 'ncf'),
    'doubly_noncentral_f': _node('Doubly noncentral F', '正态与抽样', None),
    'f': _node('F', '正态与抽样', 'f'),
    'chi': _node('Chi', '正态与抽样', 'chi'),
    'cauchy': _node('Cauchy', '正态与抽样', 'cauchy'),
    'std_cauchy': _node('Standard Cauchy', '正态与抽样', 'cauchy'),
    'arctangent': _node('Arctangent', '正态与抽样', 'cauchy'),
    'hypsecant': _node('Hyperbolic-secant', '正态与抽样', 'hypsecant'),
    'invgauss': _node('Inverse Gaussian', '正半轴', 'invgauss'),
    'wald': _node('Wald', '正半轴', 'invgauss', 'Wald 与 inverse Gaussian 同族'),
    'exponential': _node('Exponential', '正半轴', 'expon'),
    'hypoexponential': _node('Hypoexponential', '正半轴', None),
    'erlang': _node('Erlang', '正半轴', 'gamma'),
    'logistic_exponential': _node('Logistic-exponential', 'Logistic 族', None),
    'genlogistic': _node('Generalized logistic', 'Logistic 族', 'genlogistic'),
    'error': _node('Error (normal)', '正态与抽样', 'norm'),
    'logistic': _node('Logistic', 'Logistic 族', 'logistic'),
    'std_uniform': _node('Standard uniform', '有界与均匀', 'uniform'),
    'uniform': _node('Uniform', '有界与均匀', 'uniform'),
    'triangular': _node('Triangular', '有界与均匀', 'triang'),
    'std_power': _node('Standard power', '有界与均匀', 'powerlaw'),
    'power': _node('Power', '有界与均匀', 'powerlaw'),
    'minimax': _node('Minimax', '有界与均匀', None),
    'rayleigh': _node('Rayleigh', '正半轴', 'rayleigh'),
    'laplace': _node('Laplace', '极值与重尾', 'laplace'),
    'muth': _node('Muth', '极值与重尾', None, '图中节点；当前 SciPy 未提供'),
    'pareto': _node('Pareto', '极值与重尾', 'pareto'),
    'weibull': _node('Weibull', '极值与重尾', 'weibull_min'),
    'loglogistic': _node('Log logistic', 'Logistic 族', 'fisk'),
    'lomax': _node('Lomax', '极值与重尾', 'lomax'),
    'gumbel': _node('Gumbel', '极值与重尾', 'gumbel_r'),
    'gompertz': _node('Gompertz', '极值与重尾', None),
    'makeham': _node('Makeham', '极值与重尾', None),
    'benford': _node('Benford', '其他', None),
    'vonmises': _node('von Mises', '其他', 'vonmises'),
    'ks': _node('Kolmogorov-Smirnov', '其他', None),
    'tsp': _node('TSP', '其他', None),
    'gev': _node('Generalized extreme value', '极值与重尾', 'genextreme'),
    'genpareto': _node('Generalized Pareto', '极值与重尾', 'genpareto'),
}

SPECIAL, TRANSFORM, LIMIT, BAYES = 'special', 'transform', 'limit', 'bayes'
EDGE_TYPES = (SPECIAL, TRANSFORM, LIMIT, BAYES)
EDGE_LABELS = {
    SPECIAL: 'Special case', TRANSFORM: 'Transformation',
    LIMIT: 'Limiting case', BAYES: 'Bayesian / mixture',
}
EDGE_LABELS_ZH = {
    SPECIAL: '特例', TRANSFORM: '变换', LIMIT: '极限', BAYES: '贝叶斯/混合',
}


def _edge(src, dst, kind, label, condition):
    return dict(src=src, dst=dst, kind=kind, label=label, condition=condition)


EDGES = tuple(_edge(*row) for row in (
    ('zipf', 'discrete_uniform', SPECIAL, 'Zipf → discrete uniform', 'α=0，a=1，b=n'),
    ('zipf', 'zeta', LIMIT, 'Zipf → Zeta', 'n → ∞'),
    ('discrete_uniform', 'rectangular', TRANSFORM, 'Discrete uniform → rectangular', 'a=0，b=n'),
    ('rectangular', 'beta_binomial', SPECIAL, 'Rectangular → beta-binomial', 'a=b=1'),
    ('beta_binomial', 'neg_hypergeom', SPECIAL, 'Beta-binomial → negative hypergeometric', 'n=n1，a=n3，b=n2'),
    ('beta_binomial', 'binomial', SPECIAL, 'Beta-binomial → binomial', 'a=b=1'),
    ('neg_hypergeom', 'hypergeom', LIMIT, 'Negative hypergeometric → hypergeometric', 'n1/n3 → ∞，n2,n3 → ∞'),
    ('binomial', 'bernoulli', SPECIAL, 'Binomial → Bernoulli', 'n=1'),
    ('binomial', 'poisson', LIMIT, 'Binomial → Poisson', 'n → ∞，p → 0，np=μ'),
    ('binomial', 'normal', LIMIT, 'Binomial → normal', 'n → ∞'),
    ('binomial', 'nbinom', BAYES, 'Binomial / negative binomial', 'p 的先验取 Beta'),
    ('nbinom', 'poisson', LIMIT, 'Negative binomial → Poisson', 'n → ∞'),
    ('nbinom', 'normal', LIMIT, 'Negative binomial → normal', 'n → ∞'),
    ('nbinom', 'gamma_poisson', TRANSFORM, 'Negative binomial → Gamma-Poisson', 'μ=n(1-p)/p'),
    ('gamma_poisson', 'poisson', BAYES, 'Gamma-Poisson → Poisson', 'μ ~ Gamma'),
    ('gamma_poisson', 'gamma', LIMIT, 'Gamma-Poisson → Gamma', 'μ → ∞'),
    ('poisson', 'normal', LIMIT, 'Poisson → normal', 'μ → ∞'),
    ('poisson', 'binomial', TRANSFORM, 'Poisson → binomial', 'μ=np'),
    ('bernoulli', 'binomial', TRANSFORM, 'Bernoulli → binomial', 'n 个独立同分布变量求和'),
    ('geometric', 'nbinom', SPECIAL, 'Geometric → negative binomial', 'n=1'),
    ('geometric', 'exponential', LIMIT, 'Geometric → exponential', 'p → 0，pX → Exp(1)'),
    ('geometric', 'discrete_weibull', SPECIAL, 'Geometric → discrete Weibull', 'β=1'),
    ('beta_pascal', 'geometric', BAYES, 'Beta-Pascal / geometric', 'p ~ Beta'),
    ('beta_pascal', 'nbinom', BAYES, 'Beta-Pascal / negative binomial', 'p ~ Beta'),
    ('logarithmic', 'power_series', SPECIAL, 'Logarithmic → power series', 'p_k=c^k/k'),
    ('power_series', 'discrete_uniform', SPECIAL, 'Power series → discrete uniform', 'c=1'),
    ('normal', 'std_normal', TRANSFORM, 'Normal → standard normal', 'μ=0，σ=1'),
    ('normal', 'cauchy', LIMIT, 'Normal → Cauchy', 'σ → ∞'),
    ('normal', 't', TRANSFORM, 'Normal → Student t', '标准正态样本的 t 统计量'),
    ('normal', 'chi2', TRANSFORM, 'Normal → chi-square', 'Σ((Xi-μ)/σ)²'),
    ('normal', 'noncentral_chi2', TRANSFORM, 'Normal → noncentral chi-square', 'Σ((Xi-μ)/σ)²，δ≠0'),
    ('normal', 'lognormal', TRANSFORM, 'Normal → log normal', 'log X ~ Normal'),
    ('normal', 'invgamma', BAYES, 'Normal / inverted gamma', 'σ² 的逆 Gamma 先验'),
    ('std_normal', 'chi', SPECIAL, 'Standard normal → chi', 'X=|Z|'),
    ('std_normal', 'chi2', SPECIAL, 'Standard normal → chi-square', 'X=Z²'),
    ('std_normal', 'cauchy', TRANSFORM, 'Standard normal → Cauchy', 'X1/X2'),
    ('std_normal', 'rayleigh', TRANSFORM, 'Standard normal → Rayleigh', 'sqrt(X²+Y²)'),
    ('std_normal', 'arctangent', TRANSFORM, 'Standard normal → arctangent', 'tan(π(X-1/2))'),
    ('std_normal', 'hypsecant', LIMIT, 'Inverse Gaussian → standard normal', 'λ → ∞；图中 hyperbolic-secant 为中间族'),
    ('t', 'cauchy', SPECIAL, 'Student t → Cauchy', 'n=1'),
    ('t', 'normal', LIMIT, 'Student t → normal', 'n → ∞'),
    ('chi2', 'gamma', SPECIAL, 'Chi-square → Gamma', 'α=n/2，β=1/2'),
    ('chi2', 'chi', TRANSFORM, 'Chi-square → chi', 'X=√Y'),
    ('chi2', 'exponential', SPECIAL, 'Chi-square → exponential', 'n=2'),
    ('chi2', 'normal', LIMIT, 'Chi-square → normal', 'n → ∞'),
    ('chi2', 'invgamma', TRANSFORM, 'Chi-square → inverted gamma', 'X → 1/X'),
    ('chi2', 'f', TRANSFORM, 'Chi-square → F', '(X1/n1)/(X2/n2)'),
    ('chi2', 'lognormal', LIMIT, 'Chi-square → log normal', 'log X，n → ∞'),
    ('chi2', 'loggamma', TRANSFORM, 'Chi-square → log gamma', 'log X'),
    ('noncentral_chi2', 'chi2', LIMIT, 'Noncentral chi-square → chi-square', 'δ → 0'),
    ('noncentral_t', 't', LIMIT, 'Noncentral t → t', 'δ → 0'),
    ('doubly_noncentral_t', 'noncentral_t', LIMIT, 'Doubly noncentral t → noncentral t', 'γ → 0'),
    ('noncentral_f', 'f', LIMIT, 'Noncentral F → F', 'δ → 0'),
    ('doubly_noncentral_f', 'noncentral_f', LIMIT, 'Doubly noncentral F → noncentral F', 'γ → 0'),
    ('gamma', 'exponential', SPECIAL, 'Gamma → exponential', 'α=1'),
    ('gamma', 'erlang', SPECIAL, 'Gamma → Erlang', 'α=n 为整数'),
    ('gamma', 'chi2', TRANSFORM, 'Gamma → chi-square', 'α=n/2，β=1/2'),
    ('gamma', 'lognormal', LIMIT, 'Gamma → log normal', 'log X，α → ∞'),
    ('gamma', 'invgamma', TRANSFORM, 'Gamma → inverted gamma', 'X → 1/X'),
    ('gamma', 'loggamma', TRANSFORM, 'Gamma → log gamma', 'log X'),
    ('gamma', 'beta', TRANSFORM, 'Gamma → Beta', 'X1/(X1+X2)'),
    ('beta', 'arcsine', SPECIAL, 'Beta → arcsine', 'α=β=1/2'),
    ('beta', 'uniform', SPECIAL, 'Beta → uniform', 'α=β=1'),
    ('beta', 'noncentral_beta', LIMIT, 'Noncentral beta → Beta', 'δ → 0'),
    ('invbeta', 'beta', TRANSFORM, 'Inverted beta → Beta', 'X/(1+X)'),
    ('invbeta', 'invgamma', SPECIAL, 'Inverted beta → inverted gamma', 'β=1'),
    ('lognormal', 'normal', TRANSFORM, 'Log normal → normal', 'log X'),
    ('lognormal', 'genlogistic', TRANSFORM, 'Log normal → generalized logistic', 'e^X，β → ∞'),
    ('lognormal', 'invgamma', BAYES, 'Log normal / inverted gamma', 'σ 的逆 Gamma 先验'),
    ('invgamma', 'gamma', TRANSFORM, 'Inverted gamma → Gamma', 'X → 1/X'),
    ('invgamma', 'lomax', SPECIAL, 'Inverted gamma → Lomax', 'α=1'),
    ('genpareto', 'pareto', LIMIT, 'Generalized Pareto → Pareto', 'κ → 0'),
    ('gev', 'gumbel', SPECIAL, 'GEV → Gumbel', 'ξ=0'),
    ('gumbel', 'gompertz', TRANSFORM, 'Gumbel → Gompertz', 'log[1-(log X)(log κ)/δ]/log κ'),
    ('makeham', 'gompertz', SPECIAL, 'Makeham → Gompertz', 'δ=0'),
    ('pareto', 'lomax', SPECIAL, 'Pareto → Lomax', 'κ=1'),
    ('pareto', 'muth', TRANSFORM, 'Pareto → Muth', 'X²，β=2'),
    ('lomax', 'loglogistic', TRANSFORM, 'Lomax → log logistic', 'log X'),
    ('loglogistic', 'logistic', SPECIAL, 'Log logistic → logistic', 'κ=1'),
    ('loglogistic', 'gumbel', TRANSFORM, 'Log logistic → Gumbel', 'log X'),
    ('weibull', 'exponential', SPECIAL, 'Weibull → exponential', 'β=1'),
    ('weibull', 'rayleigh', SPECIAL, 'Weibull → Rayleigh', 'α=2'),
    ('exponential', 'erlang', TRANSFORM, 'Exponential → Erlang', 'n 个独立同分布变量求和'),
    ('exponential', 'gamma', TRANSFORM, 'Exponential → Gamma', 'n 个独立同分布变量求和'),
    ('exponential', 'hypoexponential', TRANSFORM, 'Exponential → hypoexponential', '不同率参数的混合/串联'),
    ('exponential', 'weibull', TRANSFORM, 'Exponential → Weibull', 'X^(1/β)'),
    ('exponential', 'pareto', TRANSFORM, 'Exponential → Pareto', 'λe^X'),
    ('exponential', 'laplace', TRANSFORM, 'Exponential → Laplace', '两个指数样本之差'),
    ('std_uniform', 'uniform', TRANSFORM, 'Standard uniform → uniform', 'a+(b-a)X'),
    ('std_uniform', 'triangular', TRANSFORM, 'Standard uniform → triangular', 'a+(b-a)X'),
    ('std_uniform', 'power', TRANSFORM, 'Standard uniform → power', 'X^(1/β)'),
    ('power', 'std_power', SPECIAL, 'Power → standard power', 'b=1'),
    ('std_power', 'beta', SPECIAL, 'Standard power → Beta', 'β=1'),
    ('rayleigh', 'weibull', SPECIAL, 'Rayleigh → Weibull', 'α=2'),
    ('rayleigh', 'chi2', TRANSFORM, 'Rayleigh → chi-square', 'X²'),
    ('cauchy', 'std_cauchy', SPECIAL, 'Cauchy → standard Cauchy', 'loc=0，scale=1'),
    ('invgauss', 'wald', TRANSFORM, 'Inverse Gaussian → Wald', '参数记号对应'),
    ('invgauss', 'std_normal', LIMIT, 'Inverse Gaussian → standard normal', 'λ → ∞'),
    ('hypsecant', 'std_normal', LIMIT, 'Hyperbolic-secant → standard normal', 'λ → ∞'),
    ('logistic', 'std_uniform', TRANSFORM, 'Logistic → standard uniform', '概率积分变换 F(X)'),
    ('vonmises', 'normal', LIMIT, 'von Mises → normal', 'κ → ∞'),
    ('vonmises', 'std_uniform', LIMIT, 'von Mises → standard uniform', 'κ → 0'),
    ('genpareto', 'exponential', LIMIT, 'Generalized Pareto → exponential', 'κ → 0'),
    ('hypoexponential', 'exponential', SPECIAL, 'Hypoexponential → exponential', '各率参数相等'),
    ('loggamma', 'lognormal', LIMIT, 'Log gamma → log normal', 'α → ∞'),
    ('error', 'std_normal', SPECIAL, 'Error → standard normal', 'Error 分布即正态分布'),
    ('gamma_normal', 'normal', LIMIT, 'Gamma-normal → normal', 'α → ∞'),
))


def node_ids():
    return tuple(NODES)


def supported_nodes():
    return tuple(key for key, node in NODES.items() if node['scipy'])


def relations(edge_types=None):
    allowed = set(edge_types or EDGE_TYPES)
    return tuple(edge for edge in EDGES if edge['kind'] in allowed)


def neighborhood(focus, depth=1, edge_types=None, max_nodes=32):
    """返回与 focus 关联 depth 跳内的节点和内部边；距离用于分层布局。"""
    if focus not in NODES:
        raise KeyError(focus)
    if depth < 0:
        raise ValueError('depth 必须非负')
    edges = relations(edge_types)
    incident = {key: [] for key in NODES}
    for edge in edges:
        incident[edge['src']].append(edge['dst'])
        incident[edge['dst']].append(edge['src'])
    distance = {focus: 0}
    queue = deque([focus])
    while queue:
        cur = queue.popleft()
        if distance[cur] >= depth:
            continue
        for nxt in incident[cur]:
            if nxt not in distance:
                distance[nxt] = distance[cur] + 1
                queue.append(nxt)
    selected = set(distance)
    if len(selected) > max_nodes:
        keep = {focus}
        for d in range(1, depth + 1):
            layer = [key for key, dist in distance.items() if dist == d]
            for key in layer:
                if len(keep) >= max_nodes:
                    break
                keep.add(key)
        selected = keep
        distance = {key: dist for key, dist in distance.items() if key in keep}
    kept_edges = tuple(edge for edge in edges
                       if edge['src'] in selected and edge['dst'] in selected)
    return tuple(sorted(selected, key=lambda key: (distance[key], key))), \
        kept_edges, distance


def graph_layout(nodes, edges, focus, distance, mode='radial'):
    """确定性手工布局，返回 node -> (x, y)，不依赖 networkx。"""
    layers = {}
    for key in nodes:
        layers.setdefault(distance[key], []).append(key)
    pos = {}
    if mode == 'layered':
        for depth, keys in layers.items():
            keys = sorted(keys)
            for i, key in enumerate(keys):
                pos[key] = (float(depth), float(i) - (len(keys) - 1) / 2)
        return pos
    pos[focus] = (0.0, 0.0)
    for depth in sorted(k for k in layers if k > 0):
        keys = sorted(layers[depth])
        radius = 1.65 * depth
        for i, key in enumerate(keys):
            angle = 2 * math.pi * i / len(keys) + (depth - 1) * 0.27
            pos[key] = (radius * math.cos(angle), radius * math.sin(angle))
    return pos


def default_args(key):
    node = NODES[key]
    if not node['scipy']:
        return None
    doc = sd.describe(node['scipy'])
    if not doc.ok or doc.defaults is None:
        return None
    return dict(zip(doc.params, map(float, doc.defaults)))


def _arg_tuple(key, args):
    name = NODES[key]['scipy']
    return sd.merged_args(
        sd.compose_plan(sd.all_params(name), {}, args), {}, {}, 0.0, name)


def _demo_args(key, **updates):
    args = default_args(key)
    if args is None:
        raise ValueError(f'{NODES[key]["label"]} 暂不可计算')
    args.update(updates)
    return args


def _geom(start, end, t):
    return start * (end / start) ** t


def _binomial_poisson(t):
    n = int(round(_geom(5.0, 300.0, t)))
    mu = 4.0
    return (_demo_args('binomial', n=float(n), p=mu / n, loc=0.0),
            _demo_args('poisson', mu=mu, loc=0.0),
            f'n={n}, p={mu / n:.4g}, μ={mu:g}')


def _nbinom_poisson(t):
    n = int(round(_geom(2.0, 300.0, t)))
    mu = 4.0
    return (_demo_args('nbinom', n=float(n), p=n / (n + mu), loc=0.0),
            _demo_args('poisson', mu=mu, loc=0.0),
            f'n={n}, p={n / (n + mu):.4g}, μ={mu:g}')


def _poisson_normal(t):
    mu = _geom(4.0, 100.0, t)
    return (_demo_args('poisson', mu=mu, loc=0.0),
            _demo_args('normal', loc=100.0, scale=10.0),
            f'μ={mu:.4g}')


def _t_normal(t):
    df = _geom(5.0, 300.0, t)
    return (_demo_args('t', df=df, loc=0.0, scale=1.0),
            _demo_args('normal', loc=0.0, scale=1.0),
            f'df={df:.4g}')


def _chi2_normal(t):
    df = float(int(round(_geom(2.0, 200.0, t))))
    return (_demo_args('chi2', df=df, loc=0.0, scale=1.0),
            _demo_args('normal', loc=200.0, scale=20.0),
            f'df={df:g}')


def _noncentral_chi2(t):
    nc = 6.0 * (1.0 - t) ** 2
    return (_demo_args('noncentral_chi2', df=3.0, nc=nc, loc=0.0, scale=1.0),
            _demo_args('chi2', df=3.0, loc=0.0, scale=1.0),
            f'δ={nc:.4g}')


def _noncentral_t(t):
    nc = 6.0 * (1.0 - t) ** 2
    return (_demo_args('noncentral_t', df=5.0, nc=nc, loc=0.0, scale=1.0),
            _demo_args('t', df=5.0, loc=0.0, scale=1.0),
            f'δ={nc:.4g}')


def _noncentral_f(t):
    nc = 6.0 * (1.0 - t) ** 2
    return (_demo_args('noncentral_f', dfn=5.0, dfd=10.0, nc=nc,
                       loc=0.0, scale=1.0),
            _demo_args('f', dfn=5.0, dfd=10.0, loc=0.0, scale=1.0),
            f'δ={nc:.4g}')


def _genpareto_exponential(t):
    c = 0.8 * (1.0 - t) ** 2
    return (_demo_args('genpareto', c=c, loc=0.0, scale=1.0),
            _demo_args('exponential', loc=0.0, scale=1.0),
            f'κ={c:.4g}')


def _vonmises_normal(t):
    kappa = _geom(10.0, 100.0, t)
    return (_demo_args('vonmises', kappa=kappa, loc=0.0),
            _demo_args('normal', loc=0.0, scale=0.1),
            f'κ={kappa:.4g}')


def _vonmises_uniform(t):
    kappa = max(1e-8, 10.0 * (1.0 - t) ** 2)
    return (_demo_args('vonmises', kappa=kappa, loc=0.0),
            _demo_args('uniform', loc=-math.pi, scale=2.0 * math.pi),
            f'κ={kappa:.4g}')


_DEMO_SPECS = {
    ('binomial', 'poisson'): dict(
        parameter='n', start='n=5, p=0.8', end='n=300, p≈0.0133',
        note='固定 μ=np=4', fn=_binomial_poisson),
    ('nbinom', 'poisson'): dict(
        parameter='n', start='n=2, p=1/3', end='n=300, p≈0.9868',
        note='固定均值 μ=4', fn=_nbinom_poisson),
    ('poisson', 'normal'): dict(
        parameter='μ', start='μ=4', end='μ=100',
        note='目标 Normal 固定为 N(100,10²)', fn=_poisson_normal),
    ('t', 'normal'): dict(
        parameter='df', start='df=5', end='df=300',
        note='标准位置与尺度保持不变', fn=_t_normal),
    ('chi2', 'normal'): dict(
        parameter='df', start='df=2', end='df=200',
        note='目标 Normal 固定为 N(200,20²)', fn=_chi2_normal),
    ('noncentral_chi2', 'chi2'): dict(
        parameter='δ', start='δ=6', end='δ=0',
        note='固定 df=3', fn=_noncentral_chi2),
    ('noncentral_t', 't'): dict(
        parameter='δ', start='δ=6', end='δ=0',
        note='固定 df=5', fn=_noncentral_t),
    ('noncentral_f', 'f'): dict(
        parameter='δ', start='δ=6', end='δ=0',
        note='固定 dfn=5、dfd=10', fn=_noncentral_f),
    ('genpareto', 'exponential'): dict(
        parameter='κ', start='κ=0.8', end='κ=0',
        note='固定 loc=0、scale=1', fn=_genpareto_exponential),
    ('vonmises', 'normal'): dict(
        parameter='κ', start='κ=10', end='κ=100',
        note='目标 Normal 固定为 N(0,0.1²)', fn=_vonmises_normal),
    ('vonmises', 'std_uniform'): dict(
        parameter='κ', start='κ=10', end='κ≈0',
        note='目标均匀分布固定在 [-π,π]', fn=_vonmises_uniform),
}


def animatable_relations():
    return tuple(edge for edge in EDGES if edge['kind'] == LIMIT
                 and (edge['src'], edge['dst']) in _DEMO_SPECS)


def limit_demo(src, dst):
    spec = _DEMO_SPECS.get((src, dst))
    if spec is None:
        return None
    edge = next((e for e in EDGES if e['src'] == src and e['dst'] == dst
                 and e['kind'] == LIMIT), None)
    if edge is None:
        return None
    return dict(src=src, dst=dst, condition=edge['condition'],
                parameter=spec['parameter'], start=spec['start'],
                end=spec['end'], note=spec['note'])


def demo_args(src, dst, progress):
    spec = _DEMO_SPECS.get((src, dst))
    if spec is None:
        raise ValueError('该关系暂未配置数值动画')
    t = float(progress)
    if not np.isfinite(t) or not 0.0 <= t <= 1.0:
        raise ValueError('动画进度必须在 0–1 之间')
    return spec['fn'](t)


def demo_range(src, dst):
    ranges = []
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        args_a, args_b, _ = demo_args(src, dst, t)
        for key, args in ((src, args_a), (dst, args_b)):
            dist = sd.dist_obj(NODES[key]['scipy'])
            ranges.append(sd.quantile_range(dist, _arg_tuple(key, args)))
    lo = min(r[0] for r in ranges)
    hi = max(r[1] for r in ranges)
    if not np.isfinite([lo, hi]).all() or not lo < hi:
        raise ValueError('无法得到有限的动画坐标范围')
    return float(lo), float(hi)


def comparison_data(key_a, args_a, key_b, args_b, n=500, show_cdf=True,
                    x_range=None):
    """两个可计算分布的曲线；连续/离散混合时各自使用正确的 x 网格。"""
    node_a, node_b = NODES[key_a], NODES[key_b]
    if not node_a['scipy'] or not node_b['scipy']:
        missing = [NODES[k]['label'] for k in (key_a, key_b)
                   if not NODES[k]['scipy']]
        raise ValueError('SciPy 暂不可计算：' + ', '.join(missing))
    dist_a, dist_b = sd.dist_obj(node_a['scipy']), sd.dist_obj(node_b['scipy'])
    tuple_a = _arg_tuple(key_a, args_a)
    tuple_b = _arg_tuple(key_b, args_b)
    if x_range is None:
        ra, rb = sd.quantile_range(dist_a, tuple_a), sd.quantile_range(dist_b, tuple_b)
        xlo, xhi = min(ra[0], rb[0]), max(ra[1], rb[1])
    else:
        xlo, xhi = map(float, x_range)
    if not np.isfinite([xlo, xhi]).all() or not xlo < xhi:
        raise ValueError('无法得到有限的公共坐标范围')
    xa = sd.value_grid(dist_a, tuple_a, xlo, xhi, n)
    xb = sd.value_grid(dist_b, tuple_b, xlo, xhi, n)
    ya, yb = sd.pdf_curve(dist_a, tuple_a, xa), sd.pdf_curve(dist_b, tuple_b, xb)
    cdf_a = sd.dist_obj(node_a['scipy']).cdf(xa, *tuple_a) if show_cdf else None
    cdf_b = sd.dist_obj(node_b['scipy']).cdf(xb, *tuple_b) if show_cdf else None
    return dict(
        xa=xa, xb=xb, ya=ya, yb=yb, cdf_a=cdf_a, cdf_b=cdf_b,
        discrete_a=sd.is_discrete(dist_a.name),
        discrete_b=sd.is_discrete(dist_b.name),
        xlo=float(xlo), xhi=float(xhi), show_cdf=show_cdf,
        ymax=max(float(np.nanmax(ya)), float(np.nanmax(yb))))


def demo_frame(src, dst, progress, n=500, show_cdf=True, x_range=None):
    args_a, args_b, text = demo_args(src, dst, progress)
    frame = comparison_data(src, args_a, dst, args_b, n=n,
                            show_cdf=show_cdf, x_range=x_range)
    frame.update(demo=True, progress=float(progress), demo_text=text,
                 args_a=dict(args_a), args_b=dict(args_b))
    return frame


def _self_test():
    ok = 0

    def ck(name, cond):
        nonlocal ok
        assert cond, name
        ok += 1
        print('OK', name)

    ck('工具声明', TOOL_INFO['requires'] == ['scipy'])
    ck('节点覆盖家族图', len(NODES) >= 70)
    ck('关系数量充足', len(EDGES) >= 90)
    bad = [(e['src'], e['dst']) for e in EDGES
           if e['src'] not in NODES or e['dst'] not in NODES]
    ck('关系端点存在', not bad)
    ck('关系类型合法', all(e['kind'] in EDGE_TYPES for e in EDGES))
    ck('关系条件和说明非空', all(e['label'] and e['condition'] for e in EDGES))
    ck('颜色分组合法', all(n['group'] in GROUPS for n in NODES.values()))
    bad_scipy = [key for key in supported_nodes() if NODES[key]['scipy']
                 not in set(sd.CONT_NAMES) | set(sd.DISC_NAMES)]
    ck('SciPy 映射有效', not bad_scipy)
    ck('所有节点默认值可解析', all(default_args(key) is not None
                                 for key in supported_nodes()))
    baseline = default_args('normal')
    bad_frames = []
    for key in supported_nodes():
        try:
            frame = comparison_data(key, default_args(key), 'normal', baseline,
                                    n=80)
            if not (np.all(np.isfinite(frame['ya'])) and
                    np.all(np.isfinite(frame['yb']))):
                bad_frames.append(key)
        except Exception:
            bad_frames.append(key)
    ck('所有可计算节点默认对比有限', not bad_frames)
    nodes, edges, distance = neighborhood('normal', 1)
    ck('一跳邻域包含中心', 'normal' in nodes and distance['normal'] == 0)
    ck('一跳邻域距离正确', all(distance[k] <= 1 for k in nodes))
    ck('邻域边均在节点内', all(e['src'] in nodes and e['dst'] in nodes
                             for e in edges))
    nodes2, _, distance2 = neighborhood('normal', 2, max_nodes=32)
    ck('节点上限生效', len(nodes2) <= 32)
    ck('中心与节点顺序', nodes2[0] == 'normal')
    pos = graph_layout(nodes2, (), 'normal', distance2)
    ck('布局覆盖所有节点', set(pos) == set(nodes2))
    ck('特殊关系筛选', all(e['kind'] == SPECIAL
                           for e in relations([SPECIAL])))
    args_a, args_b = default_args('normal'), default_args('cauchy')
    frame = comparison_data('normal', args_a, 'cauchy', args_b)
    ck('连续对比数据有限', np.all(np.isfinite(frame['ya'])) and
       np.all(np.isfinite(frame['yb'])) and frame['xlo'] < frame['xhi'])
    discrete = comparison_data('bernoulli', default_args('bernoulli'),
                               'binomial', default_args('binomial'))
    ck('离散对比使用整数网格',
       np.array_equal(discrete['xa'], discrete['xa'].astype(int)) and
       np.array_equal(discrete['xb'], discrete['xb'].astype(int)))
    ck('伯努利 PMF 归一', np.isclose(discrete['ya'].sum(), 1.0))
    demos = animatable_relations()
    ck('极限动画覆盖主要关系', len(demos) >= 10 and
       all(e['kind'] == LIMIT and limit_demo(e['src'], e['dst'])
           for e in demos))
    bad_demos = []
    for edge in demos:
        try:
            fixed = demo_range(edge['src'], edge['dst'])
            for t in (0.0, 0.5, 1.0):
                fr = demo_frame(edge['src'], edge['dst'], t, n=80,
                                x_range=fixed)
                if not (np.all(np.isfinite(fr['ya'])) and
                        np.all(np.isfinite(fr['yb'])) and
                        (fr['xlo'], fr['xhi']) == fixed):
                    bad_demos.append((edge['src'], edge['dst'], t))
        except Exception:
            bad_demos.append((edge['src'], edge['dst'], 'error'))
    ck('全部极限动画帧有限且坐标固定', not bad_demos)
    a0, b0, _ = demo_args('binomial', 'poisson', 0.0)
    a1, b1, _ = demo_args('binomial', 'poisson', 1.0)
    ck('二项极限路径保持均值', a0['n'] == 5 and a1['n'] == 300 and
       np.isclose(a0['n'] * a0['p'], 4.0) and
       np.isclose(a1['n'] * a1['p'], 4.0) and b0 == b1)
    t0, _, _ = demo_args('t', 'normal', 0.0)
    t1, _, _ = demo_args('t', 'normal', 1.0)
    ck('t 极限路径自由度递增', t0['df'] == 5 and t1['df'] == 300)
    nc0, _, _ = demo_args('noncentral_t', 't', 0.0)
    nc1, _, _ = demo_args('noncentral_t', 't', 1.0)
    ck('非中心极限路径趋于中心分布', nc0['nc'] == 6 and nc1['nc'] == 0)
    try:
        demo_args('normal', 'cauchy', 1.5)
    except ValueError:
        ck('动画进度边界校验', True)
    else:
        raise AssertionError('动画进度越界应报错')
    try:
        comparison_data('zeta', {}, 'normal', default_args('normal'))
    except ValueError as exc:
        ck('不可计算节点明确报错', 'Zeta' in str(exc))
    else:
        raise AssertionError('不可计算节点应报错')
    print(f'DISTRELATIONS_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
