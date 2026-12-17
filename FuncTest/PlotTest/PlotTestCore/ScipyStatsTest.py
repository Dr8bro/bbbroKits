# -*- coding: utf-8 -*-
"""SciPy stats provider registered by PlotTest.

The catalog contains real ``scipy.stats`` distribution methods and statistical
functions.  Distribution shape/location/scale arguments are scalar parameters,
while evaluation points are array inputs with finite default domains.  SciPy
result objects are admitted only when they are numeric tuples (for example,
``chi2_contingency``); the four values are exposed with explicit output labels.

Unlisted dotted names fall back to ``funcKit.introspect(stats, key)``.  Run
``python ScipyStatsTest.py`` for the catalog/default-frame self-test.
"""
import inspect
import pathlib
import sys

import numpy as np
import scipy.stats as stats

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent.parent / 'utils' / 'kits'))
    import funcKit as fk

SCRIPT_INFO = {'label': 'SciPy 统计'}
TOOL_INFO = {
    'desc': 'SciPy 统计函数测试台：连续/离散分布、描述统计、熵与距离、列联分析',
    'features': ['精选真实 scipy.stats 分布方法与统计函数，默认输入域安全有限',
                 '分布形状参数、位置与尺度独立于数组输入，支持参数扫描',
                 'chi2_contingency 的统计量、p 值、自由度和期望频数分别标注',
                 '未收录名称通过 funcKit.introspect(stats, key) 兜底'],
    'requires': ['scipy'],
}

MAIN = {
    '连续分布': ['正态与 t 分布', 'Gamma 与 Beta', '指数与对数正态',
                 '均匀与卡方'],
    '离散分布': ['Poisson 分布', '二项与负二项', '几何分布'],
    '描述统计': ['偏度与峰度', '标准化与秩', '稳健统计'],
    '分布比较': ['熵与距离'],
    '列联分析': ['卡方检验'],
}


def _input(rng=(-3.0, 3.0), n=240, kind=fk.IN1, gen='linspace',
           shape=(16, 16)):
    return dict(range=list(rng), n=n, kind=kind, gen=gen,
                shape=list(shape))


def _param(key, ptype=fk.P_FLOAT, rng=(-3.0, 3.0), default=0.0,
           choices=None):
    return dict(type=ptype, range=list(rng) if rng is not None else None,
                default=default, choices=choices)


def _entry(cat, sub, doc, args, inputs, params=None, call=None, outs=(),
           kw=()):
    """A curated call layout; args are (key, 'in'/'param') in call order."""
    return dict(cat=cat, sub=sub, doc=doc, call=call, args=args,
                inp=inputs, par=params or {}, outs=list(outs), kw=list(kw))


def _loc_scale():
    return {
        'loc': _param('loc', rng=(-2.0, 2.0), default=0.0),
        'scale': _param('scale', rng=(0.25, 3.0), default=1.0),
    }


# Shape parameters intentionally remain scalars.  ``x``/``q`` are generated
# arrays; discrete k domains use randint so logpmf never sees non-integers.
CONTINUOUS = {
    'norm': dict(sub='正态与 t 分布', label='正态', shape={}, x=(-4.0, 4.0)),
    't': dict(sub='正态与 t 分布', label='Student t',
              shape={'df': _param('df', fk.P_INT, (2, 20), 5)},
              x=(-5.0, 5.0)),
    'gamma': dict(sub='Gamma 与 Beta', label='Gamma',
                  shape={'a': _param('a', rng=(0.5, 6.0), default=2.0)},
                  x=(0.05, 12.0)),
    'beta': dict(sub='Gamma 与 Beta', label='Beta',
                 shape={'a': _param('a', rng=(0.5, 5.0), default=2.0),
                        'b': _param('b', rng=(0.5, 5.0), default=3.0)},
                 x=(0.01, 0.99)),
    'expon': dict(sub='指数与对数正态', label='指数', shape={},
                  x=(0.0, 8.0)),
    'lognorm': dict(sub='指数与对数正态', label='对数正态',
                    shape={'s': _param('s', rng=(0.2, 2.0), default=0.7)},
                    x=(0.02, 8.0)),
    'uniform': dict(sub='均匀与卡方', label='均匀', shape={},
                    x=(0.05, 0.95)),
    'chi2': dict(sub='均匀与卡方', label='卡方',
                 shape={'df': _param('df', fk.P_INT, (1, 10), 3)},
                 x=(0.05, 12.0)),
}

DISCRETE = {
    'poisson': dict(sub='Poisson 分布', label='Poisson',
                    shape={'mu': _param('mu', rng=(0.5, 10.0), default=3.0)},
                    x=(0, 25)),
    'binom': dict(sub='二项与负二项', label='二项',
                  shape={'n': _param('n', fk.P_INT, (10, 30), 10),
                         'p': _param('p', rng=(0.05, 0.95), default=0.35)},
                  x=(0, 11)),
    'nbinom': dict(sub='二项与负二项', label='负二项',
                   shape={'n': _param('n', fk.P_INT, (1, 15), 5),
                          'p': _param('p', rng=(0.05, 0.95), default=0.4)},
                   x=(0, 30)),
    'geom': dict(sub='几何分布', label='几何',
                 shape={'p': _param('p', rng=(0.05, 0.95), default=0.35)},
                 x=(1, 25)),
}

_METHOD_DOC = {
    'pdf': '概率密度 PDF', 'pmf': '概率质量 PMF',
    'cdf': '累积分布 CDF', 'ppf': '分位数 PPF',
    'logpdf': '对数概率密度 logpdf', 'logpmf': '对数概率质量 logpmf',
}


def _distribution(name, method, info, continuous):
    key = f'{name}.{method}'
    value_key = 'q' if method == 'ppf' else ('k' if not continuous else 'x')
    domain = (0.001, 0.999) if method == 'ppf' else info['x']
    inp = _input(domain, gen='linspace' if continuous or method == 'ppf'
                 else 'randint')
    params = dict(info['shape'])
    if continuous:
        params.update(_loc_scale())
    else:
        params['loc'] = _param('loc', rng=(-2.0, 2.0), default=0.0)
    args = [(value_key, 'in')] + [(p, 'param') for p in params]
    return _entry('连续分布' if continuous else '离散分布', info['sub'],
                  f'{info["label"]}分布{_METHOD_DOC[method]}', args,
                  {value_key: inp}, params, call=key)


def _sample_stat(key, sub, doc, *, arg='a', params=None):
    params = params or {}
    args = [(arg, 'in')] + [(name, 'param') for name in params]
    return _entry('描述统计', sub, doc, args,
                  {arg: _input(gen='randn', n=200)}, params, call=key)


def _axis(default=None):
    return _param('axis', fk.P_CHOICE, None, default, [None, 0, -1])


# ======================================================================
# Curated catalog.  Every default frame is finite and non-text.
# ======================================================================
FUNC = {}
for _name, _info in CONTINUOUS.items():
    for _method in ('pdf', 'cdf', 'ppf', 'logpdf'):
        FUNC[f'{_name}.{_method}'] = _distribution(
            _name, _method, _info, True)
for _name, _info in DISCRETE.items():
    for _method in ('pmf', 'cdf', 'ppf', 'logpmf'):
        FUNC[f'{_name}.{_method}'] = _distribution(
            _name, _method, _info, False)

FUNC.update({
    'skew': _sample_stat('skew', '偏度与峰度', '样本偏度（可选轴与有偏校正）',
                         params={'axis': _axis(),
                                 'bias': _param('bias', fk.P_BOOL, None,
                                                True, [True, False])}),
    'kurtosis': _sample_stat('kurtosis', '偏度与峰度',
                             '样本峰度，可选 Fisher/超额峰度',
                             params={'axis': _axis(),
                                     'fisher': _param('fisher', fk.P_BOOL,
                                                      None, True,
                                                      [True, False]),
                                     'bias': _param('bias', fk.P_BOOL, None,
                                                    True, [True, False])}),
    'zscore': _sample_stat('zscore', '标准化与秩', '沿轴标准化为零均值单位标准差',
                           params={'axis': _axis(),
                                   'ddof': _param('ddof', fk.P_INT,
                                                  (0, 3), 0)}),
    'rankdata': _entry(
        '描述统计', '标准化与秩', '元素秩，支持平均/最小/最大/稠密/序数',
        [('a', 'in'), ('method', 'param')],
        {'a': _input(gen='randn', n=200)},
        {'method': _param('method', fk.P_CHOICE, None, 'average',
                          ['average', 'min', 'max', 'dense', 'ordinal'])},
        call='rankdata'),
    'trim_mean': _sample_stat(
        'trim_mean', '稳健统计', '按比例裁剪两端后的均值',
        params={'proportiontocut': _param('proportiontocut',
                                          rng=(0.0, 0.45), default=0.1),
                'axis': _axis()}),
    'sem': _sample_stat('sem', '稳健统计', '均值标准误',
                        params={'axis': _axis(),
                                'ddof': _param('ddof', fk.P_INT,
                                               (0, 3), 1)}),
    'iqr': _entry(
        '描述统计', '稳健统计', '四分位距，可选计算轴',
        [('x', 'in'), ('axis', 'param')],
        {'x': _input(gen='randn', n=200)},
        {'axis': _axis()}, call='iqr'),
    'entropy': _entry(
        '分布比较', '熵与距离', '离散概率数组的熵，可指定底数与轴',
        [('pk', 'in'), ('base', 'param'), ('axis', 'param')],
        {'pk': _input(rng=(0.05, 1.0), gen='random', n=200)},
        {'base': _param('base', fk.P_CHOICE, None, None, [None, 2.0, 10.0]),
         'axis': _axis()}, call='entropy', kw=('base', 'axis')),
    'wasserstein_distance': _entry(
        '分布比较', '熵与距离', '两个一维样本的 Wasserstein 距离',
        [('u_values', 'in'), ('v_values', 'in')],
        {'u_values': _input(gen='randn', n=160),
         'v_values': _input(gen='randn', n=160)},
        call='wasserstein_distance'),
    'energy_distance': _entry(
        '分布比较', '熵与距离', '两个一维样本的能量距离',
        [('u_values', 'in'), ('v_values', 'in')],
        {'u_values': _input(gen='randn', n=160),
         'v_values': _input(gen='randn', n=160)},
        call='energy_distance'),
    'chi2_contingency': _entry(
        '列联分析', '卡方检验', '列联表独立性卡方检验的四个数值结果',
        [('observed', 'in'), ('correction', 'param')],
        {'observed': _input(rng=(1, 30), n=16, kind=fk.IN2,
                            gen='randint', shape=(4, 4))},
        {'correction': _param('correction', fk.P_BOOL, None, True,
                              [True, False])}, call='chi2_contingency',
        outs=('statistic', 'pvalue', 'dof', 'expected_freq')),
})


def build_sub():
    return {sub: [k for k, e in FUNC.items() if e['sub'] == sub]
            for subs in MAIN.values() for sub in subs}


SUB = build_sub()


def catalog():
    """Return [(main, [(sub, [function keys]), ...]), ...]."""
    return [(main, [(sub, SUB[sub]) for sub in subs if SUB.get(sub)])
            for main, subs in MAIN.items() if any(SUB.get(s) for s in subs)]


def _merge_input(base, key, override):
    b = base.inputs.get(key)
    d = dict(gen=b.gen if b else 'linspace',
             range=list(b.range) if b else [-3.0, 3.0],
             n=b.n if b else 200, shape=list(b.shape) if b else [16, 16],
             kind=b.kind if b else fk.IN1)
    d.update(override or {})
    return fk.InputSpec(key=key, kind=d['kind'], gen=d['gen'], n=int(d['n']),
                        range=tuple(d['range']), shape=tuple(d['shape']),
                        default=None)


def _merge_param(base, key, override):
    b = base.params.get(key)
    d = dict(type=b.type if b else fk.P_FLOAT,
             range=list(b.range) if b and b.range else [0.0, 10.0],
             default=b.default if b else 0.0,
             choices=list(b.choices) if b and b.choices else None)
    d.update(override or {})
    return fk.ParamSpec(key=key, type=d['type'],
                        range=tuple(d['range']) if d['range'] else None,
                        default=d['default'], choices=d['choices'], label=key)


def spec(key):
    """Curated FuncSpec, or funcKit.introspect(stats, key) for an unlisted name."""
    entry = FUNC.get(key)
    if entry is None:
        return fk.introspect(stats, key, name=key)
    dotted = entry['call'] or key
    base = fk.introspect(stats, dotted, name=key)
    args, inputs, params = [], {}, {}
    for name, role in entry['args']:
        if role == 'in':
            inputs[name] = _merge_input(base, name, entry['inp'].get(name))
            args.append(fk.ArgMap(name, 'in', name, inspect.Parameter.empty,
                                  'pos'))
        else:
            params[name] = _merge_param(base, name, entry['par'].get(name))
            args.append(fk.ArgMap(name, 'param', name,
                                  inspect.Parameter.empty,
                                  'kw' if name in entry.get('kw', ()) else 'pos'))
    return fk.FuncSpec(name=key, category=entry['cat'], sub=entry['sub'],
                       dotted=dotted, args=args, inputs=inputs, params=params,
                       returns={'kind': 'line', 'labels': entry['outs']},
                       kind=base.kind, doc=entry['doc'], curated=True)


def resolve_fn(key):
    dotted = (FUNC[key]['call'] or key) if key in FUNC else key
    return fk.resolve(stats, dotted)


def _default_plan(s):
    values = {key: p.default for key, p in s.params.items()}
    return fk.compose_plan(list(s.params), {}, values)


def _finite_numeric_frame(frame):
    return (frame['error'] is None and bool(frame['outputs']) and
            all(p['kind'] != 'text' for p in frame['outputs']) and
            all(np.all(np.isfinite(p['data'])) for p in frame['outputs']))


def _self_test():
    ok = 0

    def ck(name, cond):
        nonlocal ok
        assert cond, name
        ok += 1
        print('OK', name)

    ck('脚本标签', SCRIPT_INFO.get('label') == 'SciPy 统计')
    ck('依赖仅声明 scipy', TOOL_INFO.get('requires') == ['scipy'])

    cat = catalog()
    flat = [key for _, pairs in cat for _, keys in pairs for key in keys]
    ck('目录无遗漏', len(flat) == len(FUNC) and set(flat) == set(FUNC))
    ck('目录无重复', len(flat) == len(set(flat)))
    bad_cat = [key for key, e in FUNC.items()
               if e['cat'] not in MAIN or e['sub'] not in MAIN[e['cat']]]
    ck('分类合法', not bad_cat)
    ck('所有子类非空', all(SUB[sub] for subs in MAIN.values() for sub in subs))
    ck('全部是真实 scipy.stats 可调用对象',
       all(callable(resolve_fn(key)) and
           fk.resolve(stats, FUNC[key]['call'] or key) == resolve_fn(key)
           for key in FUNC))

    frames = {}
    for key in FUNC:
        s = spec(key)
        fr = fk.compute_frame(s, resolve_fn(key), {}, _default_plan(s), {}, {},
                              0.0)
        ck('默认帧 ' + key, s.curated and _finite_numeric_frame(fr))
        frames[key] = fr

    expected = {'chi2_contingency':
                ('statistic', 'pvalue', 'dof', 'expected_freq')}
    for key, labels in expected.items():
        s = spec(key)
        ck('多输出标签 ' + key,
           tuple(s.returns['labels']) == labels and
           len(frames[key]['outputs']) == len(labels))
    ck('未设标签的函数为单输出',
       all(len(frames[k]['outputs']) == 1 for k, e in FUNC.items()
           if not e['outs']))

    shape_bad = []
    for name, info in list(CONTINUOUS.items()) + list(DISCRETE.items()):
        s = spec(f'{name}.pdf' if name in CONTINUOUS else f'{name}.pmf')
        for p in info['shape']:
            if p not in s.params or p in s.inputs:
                shape_bad.append((name, p))
    ck('分布形状参数均为标量参数', not shape_bad)
    ck('二项默认整数输入不越界',
       spec('binom.pmf').inputs['k'].gen == 'randint' and
       spec('binom.pmf').inputs['k'].range == (0, 11))
    ck('统计目录覆盖指定示例',
       {'skew', 'kurtosis', 'zscore', 'rankdata', 'trim_mean', 'sem', 'iqr',
        'entropy', 'wasserstein_distance', 'energy_distance',
        'chi2_contingency'} <= set(FUNC))

    s = spec('gamma.pdf')
    values = {'a': [0.5, 1.0, 2.0, 4.0], 'loc': 0.0, 'scale': 1.0}
    plan = fk.compose_plan(list(s.params), {'a': 'line'}, values)
    scan = [fk.compute_frame(s, resolve_fn('gamma.pdf'), {}, plan, {},
                             curve, 0.0) for curve in plan.curves]
    ck('gamma.pdf 形状参数 a 多线扫描',
       len(plan.curves) == 4 and all(fr['out_kind'] == 'line' and
                                    _finite_numeric_frame(fr)
                                    for fr in scan))

    se = spec('entropy')
    pk = np.array([[0.2, 0.3, 0.5], [0.5, 0.5, 0.0]])
    pos, kw = fk.build_args(se, resolve_fn('entropy'), {},
                            {'base': 2.0, 'axis': 0},
                            np.random.default_rng(0), arrays={'pk': pk})
    actual = resolve_fn('entropy')(*pos, **kw)
    prob = pk / pk.sum(axis=0)
    expected = -np.sum(prob * np.log2(prob, where=prob > 0,
                                      out=np.zeros_like(prob)), axis=0)
    ck('entropy 可选参数按关键字传递',
       [a.kind for a in se.args] == ['pos', 'kw', 'kw'] and
       np.allclose(actual, expected))

    fallback = spec('gmean')
    ck('未收录名称逆推兜底',
       fallback.dotted == 'gmean' and not fallback.curated and
       callable(resolve_fn('gmean')))

    print(f'SCIPYSTATSTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
