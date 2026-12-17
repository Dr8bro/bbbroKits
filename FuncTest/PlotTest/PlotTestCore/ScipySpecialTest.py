# -*- coding: utf-8 -*-
"""SciPy special-function provider registered by PlotTest.

Only real ``scipy.special`` callables are exposed.  The curated entries supply
safe default domains and explicit input/parameter roles; funcKit.introspect is
used for the callable kind/documentation and as the fallback for dotted names
outside the catalog.  Run ``python ScipySpecialTest.py`` for the core self-test.
"""
import inspect
import pathlib
import sys

import numpy as np
import scipy.special as sp

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent.parent / 'utils' / 'kits'))
    import funcKit as fk

SCRIPT_INFO = {'label': 'SciPy 特殊函数'}
TOOL_INFO = {
    'desc': 'SciPy 特殊函数测试台：Gamma/Beta、误差函数、Bessel、椭圆积分、Zeta、正交多项式等',
    'features': ['精选真实 scipy.special 函数，默认输入域避开常见奇点',
                 '阶数、次数等标量参数独立于数组输入，支持多线与子图扫描',
                 'ellipj/airy/sici/fresnel/roots_legendre 多输出具有明确标签'],
    'requires': ['scipy'],
}

MAIN = {
    'Gamma 与 Beta': ['Gamma 函数', '正则化不完全函数'],
    '误差函数': ['实误差函数', '逆误差函数'],
    'Bessel 函数': ['第一二类 Bessel', '修正与缩放 Bessel',
                  'Hankel 函数', '球 Bessel 函数'],
    '椭圆函数': ['完全椭圆积分', '不完全椭圆积分', 'Carlson 积分'],
    '数论与统计': ['Zeta 函数', 'Logistic 与正态分布'],
    '正交多项式': ['多项式求值', '节点与权重'],
    '其他特殊函数': ['Airy 与三角函数', '指数积分', '超几何函数'],
}


def _input(rng=(-3.0, 3.0), n=240, kind=fk.IN1):
    return dict(range=list(rng), n=n, kind=kind)


def _param(key, ptype=fk.P_FLOAT, rng=(-3.0, 3.0), default=0.0,
           choices=None):
    return dict(type=ptype, range=list(rng), default=default,
                choices=choices)


def _entry(cat, sub, doc, args, inputs, params=None, call=None, outs=()):
    """A complete curated call layout; args are (key, 'in'/'param')."""
    return dict(cat=cat, sub=sub, doc=doc, call=call, args=args,
                inp=inputs, par=params or {}, outs=list(outs))


def _unary(cat, sub, doc, rng=(-3.0, 3.0), *, key='x', call=None, outs=()):
    return _entry(cat, sub, doc, [(key, 'in')], {key: _input(rng)},
                  call=call, outs=outs)


def _binary(cat, sub, doc, rng1, rng2, *, k1='a', k2='b', call=None):
    return _entry(cat, sub, doc, [(k1, 'in'), (k2, 'in')],
                  {k1: _input(rng1), k2: _input(rng2)}, call=call)


def _order(cat, sub, doc, *, rng=(0.05, 20.0), default=2,
           maximum=8, call=None, xkey='x'):
    """Bessel-style f(order, x), with order deliberately a scalar integer."""
    return _entry(cat, sub, doc, [('v', 'param'), (xkey, 'in')],
                  {xkey: _input(rng)},
                  {'v': _param('v', fk.P_INT, (0, maximum), default)},
                  call=call)


def _ternary(cat, sub, doc, ranges, keys=('x', 'y', 'z'), call=None):
    return _entry(cat, sub, doc, [(k, 'in') for k in keys],
                  {k: _input(r) for k, r in zip(keys, ranges)}, call=call)


# ======================================================================
# Curated catalog.  All ranges below are real, finite, and safe by default.
# ======================================================================
FUNC = {
    # Gamma / beta
    'gamma': _unary('Gamma 与 Beta', 'Gamma 函数', 'Gamma 函数 Γ(x)',
                    (0.2, 8.0)),
    'gammaln': _unary('Gamma 与 Beta', 'Gamma 函数', 'log|Γ(x)|，避免直接溢出',
                      (0.05, 30.0)),
    'rgamma': _unary('Gamma 与 Beta', 'Gamma 函数', '倒数 Gamma 函数 1/Γ(x)',
                     (-4.5, 8.0)),
    'beta': _binary('Gamma 与 Beta', 'Gamma 函数', 'Beta 函数 B(a,b)',
                    (0.2, 5.0), (0.2, 5.0)),
    'betaln': _binary('Gamma 与 Beta', 'Gamma 函数', 'log|B(a,b)|',
                      (0.05, 20.0), (0.05, 20.0)),
    'digamma': _unary('Gamma 与 Beta', 'Gamma 函数', 'Psi 双伽马函数 ψ(x)',
                      (0.1, 12.0)),
    'polygamma': _entry(
        'Gamma 与 Beta', 'Gamma 函数', 'n 阶双伽马函数 ψ⁽ⁿ⁾(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((0.2, 10.0))},
        {'n': _param('n', fk.P_INT, (0, 6), 1)}),
    'gammainc': _binary('Gamma 与 Beta', '正则化不完全函数',
                        '正则化下不完全 Gamma P(a,x)',
                        (0.2, 6.0), (0.05, 12.0)),
    'gammaincc': _binary('Gamma 与 Beta', '正则化不完全函数',
                         '正则化上不完全 Gamma Q(a,x)',
                         (0.2, 6.0), (0.05, 12.0)),
    'betainc': _entry(
        'Gamma 与 Beta', '正则化不完全函数', '正则化不完全 Beta I_x(a,b)',
        [('a', 'in'), ('b', 'param'), ('x', 'in')],
        {'a': _input((0.2, 5.0)), 'x': _input((0.01, 0.99))},
        {'b': _param('b', rng=(0.2, 6.0), default=2.0)}),
    'betaincc': _entry(
        'Gamma 与 Beta', '正则化不完全函数', '正则化不完全 Beta 的补函数',
        [('a', 'in'), ('b', 'param'), ('x', 'in')],
        {'a': _input((0.2, 5.0)), 'x': _input((0.01, 0.99))},
        {'b': _param('b', rng=(0.2, 6.0), default=2.0)}),

    # Real error functions
    'erf': _unary('误差函数', '实误差函数', '误差函数 erf(x)', (-5.0, 5.0)),
    'erfc': _unary('误差函数', '实误差函数', '补误差函数 erfc(x)',
                   (-5.0, 5.0)),
    'erfcx': _unary('误差函数', '实误差函数', '缩放补误差函数 exp(x²)erfc(x)',
                    (-4.0, 8.0)),
    'erfi': _unary('误差函数', '实误差函数', '虚误差函数 erfi(x)', (-2.0, 2.0)),
    'erfinv': _unary('误差函数', '逆误差函数', '误差函数反函数 erf⁻¹(x)',
                     (-0.99, 0.99)),
    'erfcinv': _unary('误差函数', '逆误差函数', '补误差函数反函数 erfc⁻¹(x)',
                      (0.01, 0.99)),

    # Bessel
    'jv': _order('Bessel 函数', '第一二类 Bessel', 'v 阶第一类 Bessel J_v(x)'),
    'yv': _order('Bessel 函数', '第一二类 Bessel', 'v 阶第二类 Bessel Y_v(x)',
                 rng=(0.05, 20.0)),
    'j0': _unary('Bessel 函数', '第一二类 Bessel', '零阶第一类 Bessel J₀(x)',
                 (0.05, 20.0)),
    'j1': _unary('Bessel 函数', '第一二类 Bessel', '一阶第一类 Bessel J₁(x)',
                 (0.05, 20.0)),
    'y0': _unary('Bessel 函数', '第一二类 Bessel', '零阶第二类 Bessel Y₀(x)',
                 (0.05, 20.0)),
    'y1': _unary('Bessel 函数', '第一二类 Bessel', '一阶第二类 Bessel Y₁(x)',
                 (0.05, 20.0)),
    'iv': _order('Bessel 函数', '修正与缩放 Bessel', 'v 阶修正第一类 Bessel I_v(x)',
                 rng=(0.05, 10.0)),
    'kv': _order('Bessel 函数', '修正与缩放 Bessel', 'v 阶修正第二类 Bessel K_v(x)',
                 rng=(0.05, 8.0)),
    'ive': _order('Bessel 函数', '修正与缩放 Bessel', '指数缩放 I_v(x)exp(-|x|)',
                  rng=(0.05, 30.0)),
    'kve': _order('Bessel 函数', '修正与缩放 Bessel', '指数缩放 K_v(x)exp(x)',
                  rng=(0.05, 30.0)),
    'hankel1': _order('Bessel 函数', 'Hankel 函数', '第一类 Hankel H¹_v(x)',
                      rng=(0.05, 20.0)),
    'hankel2': _order('Bessel 函数', 'Hankel 函数', '第二类 Hankel H²_v(x)',
                      rng=(0.05, 20.0)),
    'jn': _order('Bessel 函数', '球 Bessel 函数', 'n 阶球 Bessel j_n(x)',
                 rng=(0.05, 20.0), xkey='z'),
    'yn': _order('Bessel 函数', '球 Bessel 函数', 'n 阶球 Bessel y_n(x)',
                 rng=(0.05, 20.0), xkey='z'),

    # Elliptic
    'ellipk': _unary('椭圆函数', '完全椭圆积分', '第一类完全椭圆积分 K(m)，m=1 为奇点',
                     (0.0, 0.98), key='m'),
    'ellipe': _unary('椭圆函数', '完全椭圆积分', '第二类完全椭圆积分 E(m)',
                     (0.0, 0.98), key='m'),
    'ellipj': _entry(
        '椭圆函数', '完全椭圆积分', 'Jacobi 椭圆函数 (sn, cn, dn, ph)',
        [('u', 'in'), ('m', 'param')], {'u': _input((-6.0, 6.0))},
        {'m': _param('m', rng=(0.0, 0.95), default=0.5)},
        outs=('sn', 'cn', 'dn', 'ph')),
    'ellipkm1': _unary('椭圆函数', '完全椭圆积分', 'K(m)，参数 p=1-m，近 m=1 更稳定',
                       (0.001, 0.99), key='p'),
    'ellipkinc': _entry(
        '椭圆函数', '不完全椭圆积分', '第一类不完全椭圆积分 F(φ,m)',
        [('phi', 'in'), ('m', 'param')], {'phi': _input((-1.5, 1.5))},
        {'m': _param('m', rng=(0.0, 0.95), default=0.5)}),
    'ellipeinc': _entry(
        '椭圆函数', '不完全椭圆积分', '第二类不完全椭圆积分 E(φ,m)',
        [('phi', 'in'), ('m', 'param')], {'phi': _input((-1.5, 1.5))},
        {'m': _param('m', rng=(0.0, 0.95), default=0.5)}),
    'elliprf': _ternary('椭圆函数', 'Carlson 积分', 'Carlson 对称积分 R_F(x,y,z)',
                        [(0.2, 5.0)] * 3),
    'elliprd': _ternary('椭圆函数', 'Carlson 积分', 'Carlson 对称积分 R_D(x,y,z)',
                        [(0.2, 5.0)] * 3),
    'elliprc': _binary('椭圆函数', 'Carlson 积分', 'Carlson 退化积分 R_C(x,y)',
                       (0.2, 5.0), (0.2, 5.0), k1='x', k2='y'),
    'elliprj': _entry(
        '椭圆函数', 'Carlson 积分', 'Carlson 对称积分 R_J(x,y,z,p)',
        [('x', 'in'), ('y', 'in'), ('z', 'in'), ('p', 'param')],
        {k: _input((0.2, 5.0)) for k in ('x', 'y', 'z')},
        {'p': _param('p', rng=(0.1, 6.0), default=1.0)}),

    # Zeta / statistics
    'zeta': _entry(
        '数论与统计', 'Zeta 函数', 'Hurwitz Zeta ζ(x,q)，q>0',
        [('x', 'in'), ('q', 'param')], {'x': _input((1.05, 12.0))},
        {'q': _param('q', rng=(1.0, 8.0), default=2.0)}),
    'expit': _unary('数论与统计', 'Logistic 与正态分布', 'Logistic sigmoid 1/(1+exp(-x))',
                    (-12.0, 12.0)),
    'logit': _unary('数论与统计', 'Logistic 与正态分布', 'Logistic 反函数 log(x/(1-x))',
                    (0.01, 0.99)),
    'log_expit': _unary('数论与统计', 'Logistic 与正态分布', 'log(expit(x))，避免下溢',
                        (-30.0, 8.0)),
    'ndtr': _unary('数论与统计', 'Logistic 与正态分布', '标准正态分布 CDF Φ(x)',
                   (-7.0, 7.0)),
    'ndtri': _unary('数论与统计', 'Logistic 与正态分布', '标准正态分布分位数 Φ⁻¹(p)',
                    (0.001, 0.999)),
    'log_ndtr': _unary('数论与统计', 'Logistic 与正态分布', 'log Φ(x)，避免下溢',
                       (-12.0, 7.0)),
    'softmax': _entry(
        '数论与统计', 'Logistic 与正态分布', '沿指定轴的 softmax',
        [('x', 'in'), ('axis', 'param')], {'x': _input((-4.0, 4.0))},
        {'axis': _param('axis', fk.P_INT, (-2, 1), 0)}),

    # Orthogonal polynomials
    'eval_legendre': _entry(
        '正交多项式', '多项式求值', 'Legendre 多项式 P_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((-1.0, 1.0))},
        {'n': _param('n', fk.P_INT, (0, 12), 3)}),
    'eval_chebyt': _entry(
        '正交多项式', '多项式求值', '第一类 Chebyshev 多项式 T_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((-1.0, 1.0))},
        {'n': _param('n', fk.P_INT, (0, 12), 3)}),
    'eval_hermite': _entry(
        '正交多项式', '多项式求值', '物理学家 Hermite 多项式 H_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((-4.0, 4.0))},
        {'n': _param('n', fk.P_INT, (0, 10), 3)}),
    'eval_hermitenorm': _entry(
        '正交多项式', '多项式求值', '概率学家 Hermite 多项式 He_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((-4.0, 4.0))},
        {'n': _param('n', fk.P_INT, (0, 10), 3)}),
    'eval_laguerre': _entry(
        '正交多项式', '多项式求值', 'Laguerre 多项式 L_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((0.05, 12.0))},
        {'n': _param('n', fk.P_INT, (0, 10), 3)}),
    'eval_genlaguerre': _entry(
        '正交多项式', '多项式求值', '广义 Laguerre 多项式 L_n^(α)(x)',
        [('n', 'param'), ('alpha', 'param'), ('x', 'in')],
        {'x': _input((0.05, 12.0))},
        {'n': _param('n', fk.P_INT, (0, 10), 3),
         'alpha': _param('alpha', rng=(0.0, 3.0), default=0.5)}),
    'eval_jacobi': _entry(
        '正交多项式', '多项式求值', 'Jacobi 多项式 P_n^(α,β)(x)',
        [('n', 'param'), ('alpha', 'param'), ('beta', 'param'), ('x', 'in')],
        {'x': _input((-1.0, 1.0))},
        {'n': _param('n', fk.P_INT, (0, 10), 3),
         'alpha': _param('alpha', rng=(0.0, 2.0), default=0.25),
         'beta': _param('beta', rng=(0.0, 2.0), default=0.5)}),
    'roots_legendre': _entry(
        '正交多项式', '节点与权重', 'Legendre-Gauss 节点 x 与权重 w',
        [('n', 'param')], {},
        {'n': _param('n', fk.P_INT, (2, 32), 8)}, outs=('x', 'w')),

    # Other families
    'airy': _unary('其他特殊函数', 'Airy 与三角函数',
                   'Airy 函数 (Ai, Aip, Bi, Bip)', (-8.0, 4.0),
                   outs=('Ai', 'Aip', 'Bi', 'Bip')),
    'sici': _unary('其他特殊函数', 'Airy 与三角函数',
                   '正弦积分与余弦积分 (Si, Ci)', (0.1, 30.0),
                   outs=('Si', 'Ci')),
    'fresnel': _unary('其他特殊函数', 'Airy 与三角函数',
                      'Fresnel 积分 (S, C)', (-8.0, 8.0),
                      outs=('S', 'C')),
    'expn': _entry(
        '其他特殊函数', '指数积分', '广义指数积分 E_n(x)',
        [('n', 'param'), ('x', 'in')], {'x': _input((0.1, 12.0))},
        {'n': _param('n', fk.P_INT, (1, 12), 2)}),
    'hyp1f1': _entry(
        '其他特殊函数', '超几何函数', '合流超几何函数 ₁F₁(a;b;x)',
        [('a', 'param'), ('b', 'param'), ('x', 'in')],
        {'x': _input((-4.0, 4.0))},
        {'a': _param('a', rng=(-2.0, 4.0), default=2.0),
         'b': _param('b', rng=(0.5, 6.0), default=3.0)}),
    'hyp2f1': _entry(
        '其他特殊函数', '超几何函数', 'Gauss 超几何函数 ₂F₁(a,b;c;x)',
        [('a', 'param'), ('b', 'param'), ('c', 'param'), ('x', 'in')],
        {'x': _input((-0.8, 0.8))},
        {'a': _param('a', rng=(-2.0, 4.0), default=2.0),
         'b': _param('b', rng=(-2.0, 4.0), default=2.0),
         'c': _param('c', rng=(2.5, 6.0), default=3.0)}),
}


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
    """Curated FuncSpec, or funcKit.introspect(sp, key) for an unlisted name."""
    entry = FUNC.get(key)
    if entry is None:
        return fk.introspect(sp, key, name=key)
    dotted = entry['call'] or key
    base = fk.introspect(sp, dotted, name=key)
    args, inputs, params = [], {}, {}
    for name, role in entry['args']:
        if role == 'in':
            inputs[name] = _merge_input(base, name, entry['inp'].get(name))
            args.append(fk.ArgMap(name, 'in', name, inspect.Parameter.empty,
                                  'pos'))
        else:
            params[name] = _merge_param(base, name, entry['par'].get(name))
            args.append(fk.ArgMap(name, 'param', name,
                                  inspect.Parameter.empty, 'pos'))
    return fk.FuncSpec(name=key, category=entry['cat'], sub=entry['sub'],
                       dotted=dotted, args=args, inputs=inputs, params=params,
                       returns={'kind': 'line', 'labels': entry['outs']},
                       kind=base.kind, doc=entry['doc'], curated=True)


def resolve_fn(key):
    dotted = (FUNC[key]['call'] or key) if key in FUNC else key
    return fk.resolve(sp, dotted)


def _default_plan(s):
    values = {key: p.default for key, p in s.params.items()}
    return fk.compose_plan(list(s.params), {}, values)


def _self_test():
    ok = 0

    def ck(name, cond):
        nonlocal ok
        assert cond, name
        ok += 1
        print('OK', name)

    ck('脚本标签', SCRIPT_INFO.get('label') == 'SciPy 特殊函数')
    ck('依赖仅声明 scipy', TOOL_INFO.get('requires') == ['scipy'])

    cat = catalog()
    flat = [key for _, pairs in cat for _, keys in pairs for key in keys]
    ck('目录无遗漏', len(flat) == len(FUNC) and set(flat) == set(FUNC))
    ck('目录无重复', len(flat) == len(set(flat)))
    bad_cat = [key for key, e in FUNC.items()
               if e['cat'] not in MAIN or e['sub'] not in MAIN[e['cat']]]
    ck('分类合法', not bad_cat)
    ck('所有子类非空', all(SUB[sub] for subs in MAIN.values() for sub in subs))
    ck('全部是真实 scipy 函数',
       all(callable(resolve_fn(key)) and
           getattr(sp, FUNC[key]['call'] or key) is resolve_fn(key)
           for key in FUNC))

    frames = {}
    for key in FUNC:
        s = spec(key)
        fn = resolve_fn(key)
        fr = fk.compute_frame(s, fn, {}, _default_plan(s), {}, {}, 0.0)
        ck('默认帧 ' + key,
           s.curated and fr['error'] is None and bool(fr['outputs']) and
           all(p['kind'] != 'text' for p in fr['outputs']) and
           all(np.all(np.isfinite(p['data'])) for p in fr['outputs']))
        frames[key] = fr

    expected = {
        'ellipj': ('sn', 'cn', 'dn', 'ph'),
        'airy': ('Ai', 'Aip', 'Bi', 'Bip'),
        'sici': ('Si', 'Ci'),
        'fresnel': ('S', 'C'),
        'roots_legendre': ('x', 'w'),
    }
    for key, labels in expected.items():
        s = spec(key)
        ck('多输出标签 ' + key,
           tuple(s.returns['labels']) == labels and
           len(frames[key]['outputs']) == len(labels))
    ck('未设标签的函数为单输出',
       all(not e['outs'] or e['outs'] for e in FUNC.values()) and
       all(len(frames[k]['outputs']) == 1 for k, e in FUNC.items()
           if not e['outs']))

    sjv = spec('jv')
    ck('jv 阶数是整数标量',
       sjv.params['v'].type == fk.P_INT and 'v' not in sjv.inputs and
       [(a.key, a.role) for a in sjv.args] == [('v', 'param'), ('x', 'in')])
    plan = fk.compose_plan(['v'], {'v': 'line'}, {'v': [0, 1, 2]})
    fr = fk.compute_frame(sjv, resolve_fn('jv'), {}, plan, {}, plan.curves[1],
                          0.0)
    ck('jv 多线阶数扫描', fr['error'] is None and fr['out_kind'] == 'line')

    fallback = spec('exp2')
    ck('未收录名称逆推兜底',
       fallback.dotted == 'exp2' and not fallback.curated and
       callable(resolve_fn('exp2')))

    print(f'SCIPYSPECIALTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
