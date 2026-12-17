# -*- coding: utf-8 -*-
"""numpyTest — TextTest 维护的 NumPy 函数测试数据。

本文件只放测试字典，引擎逻辑在 ``utils/kits/funcKit.py``。统一 provider 接口：
catalog() 返回主类/子类/函数目录；spec(key) 返回 FuncSpec；resolve_fn(key)
返回可调用对象。视图按「脚本 → 主类 → 子类 → 函数」选择，并支持代码生成。

运行视图：python FuncTest/TextTest/TextTestGUI.py numpyTest；核心自测：python FuncTest/TextTest/TextTestCore/numpyTest.py
"""
import inspect
import pathlib
import sys

import numpy as np

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent.parent / 'utils' / 'kits'))
    import funcKit as fk

NP = np

SCRIPT_INFO = {'label': 'NumPy 函数'}
TOOL_INFO = {
    'desc': 'NumPy 代表函数测试数据：数学、线性代数、统计、形状、集合、逻辑与规约',
    'features': ['主类、子类与函数三级字典，统一 provider 接口',
                 '由 TextTest 静态注册，Manager 独立管理工具',
                 '支持输入生成、标量参数、多输出标签与缺字段逆推兜底',
                 '共享 funcKit 计算引擎与 utils/kits/ 组件'],
    'requires': ['numpy'],
}

# ======================================================================
# 主类别字典 / 子类别字典
# ======================================================================
MAIN = {
    '数学函数': ['三角函数', '双曲函数', '指数对数', '幂与开方',
                 '舍入取整', '复数', '特殊'],
    '多项式与拟合': ['多项式求值', '曲线拟合', '插值'],
    '线性代数': ['矩阵乘法', '矩阵分解', '求解与求逆', '范数行列式'],
    '统计': ['数字特征', '相关与协方差', '分位与直方'],
    '形状与切片': ['形状变换', '拼接与重复', '索引与裁剪'],
    '集合与排序': ['排序', '唯一与集合', '搜索与非零'],
    '逻辑与位运算': ['比较', '布尔', '位运算'],
    '聚合与规约': ['累计', '极值索引', '含nan规约'],
}

# ======================================================================
# 函数字典（键 = 显示名；call 默认同键）
# ======================================================================
_I1 = fk.IN1
_I2 = fk.IN2


def _in(gen='linspace', rng=(-3.0, 3.0), n=200, kind=_I1, shape=(16, 16)):
    return dict(gen=gen, range=list(rng), n=n, kind=kind, shape=list(shape))


FUNC = {
    # ---------------- 数学函数 ----------------
    'sin': dict(cat='数学函数', sub='三角函数', ret='line', doc='逐元素正弦',
                inp={'x': _in(rng=(-6.283, 6.283), n=400)}),
    'cos': dict(cat='数学函数', sub='三角函数', ret='line', doc='逐元素余弦',
                inp={'x': _in(rng=(-6.283, 6.283), n=400)}),
    'tan': dict(cat='数学函数', sub='三角函数', ret='line', doc='逐元素正切',
                inp={'x': _in(rng=(-1.5, 1.5), n=400)}),
    'arctan2': dict(cat='数学函数', sub='三角函数', ret='line',
                    doc='四象限反正切 atan2(y, x)',
                    inp={'x1': _in(rng=(-3, 3)), 'x2': _in(rng=(-3, 3))}),
    'sinh': dict(cat='数学函数', sub='双曲函数', ret='line', doc='双曲正弦',
                 inp={'x': _in(rng=(-3, 3))}),
    'cosh': dict(cat='数学函数', sub='双曲函数', ret='line', doc='双曲余弦',
                 inp={'x': _in(rng=(-3, 3))}),
    'tanh': dict(cat='数学函数', sub='双曲函数', ret='line', doc='双曲正切',
                 inp={'x': _in(rng=(-5, 5), n=400)}),
    'exp': dict(cat='数学函数', sub='指数对数', ret='line', doc='自然指数',
                inp={'x': _in(rng=(-3, 3))}),
    'log': dict(cat='数学函数', sub='指数对数', ret='line', doc='自然对数',
                inp={'x': _in(rng=(0.01, 10))}),
    'log10': dict(cat='数学函数', sub='指数对数', ret='line', doc='常用对数',
                  inp={'x': _in(rng=(0.01, 100))}),
    'expm1': dict(cat='数学函数', sub='指数对数', ret='line',
                  doc='exp(x)-1，小 x 高精度', inp={'x': _in(rng=(-1e-3, 1e-3))}),
    'sqrt': dict(cat='数学函数', sub='幂与开方', ret='line', doc='平方根',
                 inp={'x': _in(rng=(0, 10))}),
    'power': dict(cat='数学函数', sub='幂与开方', ret='line', doc='逐元素幂 x1**x2',
                  inp={'x1': _in(rng=(0.1, 3)), 'x2': _in(rng=(0, 3))}),
    'floor': dict(cat='数学函数', sub='舍入取整', ret='line', doc='向下取整',
                  inp={'x': _in(rng=(-3, 3), n=40)}),
    'round_': dict(cat='数学函数', sub='舍入取整', call='round', ret='line',
                   doc='四舍六入五成双', inp={'a': _in(rng=(-3, 3), n=40)}),
    'around': dict(cat='数学函数', sub='舍入取整', ret='line', doc='指定小数位舍入',
                   inp={'a': _in(rng=(-3, 3), n=40)},
                   par={'decimals': dict(type='int', range=[0, 6], default=2)}),
    'abs': dict(cat='数学函数', sub='复数', ret='line', doc='绝对值/复数模',
                inp={'x': _in(rng=(-5, 5))}),
    'angle': dict(cat='数学函数', sub='复数', ret='line', doc='复数辐角',
                  args=[('z', 'in'), ('deg', 'param')],
                  inp={'z': _in(gen='randn', n=200)},
                  par={'deg': dict(type='bool', default=False)}),
    'sinc': dict(cat='数学函数', sub='特殊', ret='line', doc='归一化采样函数',
                 inp={'x': _in(rng=(-15, 15), n=600)}),

    # ---------------- 多项式与拟合 ----------------
    'polyval': dict(cat='多项式与拟合', sub='多项式求值', ret='line',
                    doc='多项式 p 在 x 处求值',
                    inp={'p': _in(gen='linspace', rng=(-1, 1), n=4),
                        'x': _in(rng=(-2, 2), n=300)}),
    'roots': dict(cat='多项式与拟合', sub='多项式求值', ret='line',
                  doc='求多项式根（复数）',
                  inp={'p': _in(gen='random', rng=(-2, 2), n=4)}),
    'polyfit': dict(cat='多项式与拟合', sub='曲线拟合', ret='line',
                    doc='最小二乘多项式拟合系数',
                    inp={'x': _in(rng=(-1, 1), n=50), 'y': _in(gen='randn', n=50)},
                    par={'deg': dict(type='int', range=[1, 6], default=3)}),
    'interp': dict(cat='多项式与拟合', sub='插值', ret='line',
                    doc='一维线性插值',
                    inp={'x': _in(rng=(0, 10), n=200),
                        'xp': _in(gen='arange', rng=(0, 11), n=11),
                        'fp': _in(gen='randn', n=11)}),

    # ---------------- 线性代数 ----------------
    'matmul': dict(cat='线性代数', sub='矩阵乘法', ret='image',
                   doc='矩阵乘积 A@B', args=[('x1', 'in'), ('x2', 'in')],
                   inp={'x1': _in(kind=_I2, gen='random'),
                       'x2': _in(kind=_I2, gen='random')}),
    'dot': dict(cat='线性代数', sub='矩阵乘法', ret='image', doc='点积/矩阵乘',
                args=[('a', 'in'), ('b', 'in')],
                inp={'a': _in(kind=_I2, gen='random'),
                    'b': _in(kind=_I2, gen='random')}),
    'inner': dict(cat='线性代数', sub='矩阵乘法', ret='image', doc='内积',
                  args=[('a', 'in'), ('b', 'in')],
                  inp={'a': _in(kind=_I2, gen='random'),
                      'b': _in(kind=_I2, gen='random')}),
    'outer': dict(cat='线性代数', sub='矩阵乘法', ret='image', doc='外积',
                  inp={'a': _in(gen='randn', n=12), 'b': _in(gen='randn', n=12)}),
    'kron': dict(cat='线性代数', sub='矩阵乘法', ret='image', doc='克罗内克积',
                 inp={'a': _in(kind=_I2, gen='random', shape=(4, 4)),
                     'b': _in(kind=_I2, gen='random', shape=(4, 4))}),
    'linalg.eig': dict(cat='线性代数', sub='矩阵分解', call='linalg.eig',
                       ret='image', doc='特征值(复)与特征向量',
                       inp={'a': _in(kind=_I2, gen='random', shape=(5, 5))}),
    'linalg.eigh': dict(cat='线性代数', sub='矩阵分解', call='linalg.eigh',
                        ret='image', doc='厄米矩阵特征分解',
                        inp={'a': _in(kind=_I2, gen='random', shape=(5, 5))}),
    'linalg.svd': dict(cat='线性代数', sub='矩阵分解', call='linalg.svd',
                       ret='image', doc='奇异值分解 (U, s, Vh)',
                       inp={'a': _in(kind=_I2, gen='randn', shape=(6, 5))}),
    'linalg.qr': dict(cat='线性代数', sub='矩阵分解', call='linalg.qr',
                      ret='image', doc='QR 分解',
                      inp={'a': _in(kind=_I2, gen='randn', shape=(6, 4))}),
    'linalg.cholesky': dict(cat='线性代数', sub='矩阵分解',
                            call='linalg.cholesky', ret='image',
                            doc='Cholesky 分解（需正定）',
                            inp={'a': _in(kind=_I2, gen='eye', shape=(5, 5))}),
    'linalg.inv': dict(cat='线性代数', sub='求解与求逆', call='linalg.inv',
                       ret='image', doc='矩阵求逆',
                       inp={'a': _in(kind=_I2, gen='random', shape=(4, 4))}),
    'linalg.solve': dict(cat='线性代数', sub='求解与求逆', call='linalg.solve',
                         ret='image', doc='解线性方程组 Ax=b',
                         inp={'a': _in(kind=_I2, gen='random', shape=(4, 4)),
                             'b': _in(kind=_I2, gen='randn', shape=(4, 2))}),
    'linalg.det': dict(cat='线性代数', sub='范数行列式', call='linalg.det',
                       ret='scalar', doc='行列式',
                       inp={'a': _in(kind=_I2, gen='random', shape=(4, 4))}),
    'linalg.matrix_rank': dict(cat='线性代数', sub='范数行列式',
                               call='linalg.matrix_rank', ret='scalar',
                               doc='矩阵秩',
                               inp={'A': _in(kind=_I2, gen='randn', shape=(6, 6))}),
    'linalg.norm': dict(cat='线性代数', sub='范数行列式', call='linalg.norm',
                        ret='scalar', doc='矩阵/向量范数',
                        inp={'x': _in(kind=_I2, gen='randn', shape=(5, 5))},
                        par={'ord': dict(type='choice', choices=[None, 1, 2, 'fro', 'inf'], default=None),
                             'axis': dict(type='choice', choices=[None, 0, 1], default=None)}),
    'trace': dict(cat='线性代数', sub='范数行列式', ret='scalar', doc='矩阵迹',
                  inp={'a': _in(kind=_I2, gen='randn', shape=(5, 5))}),

    # ---------------- 统计 ----------------
    'mean': dict(cat='统计', sub='数字特征', ret='scalar', doc='均值',
                 inp={'a': _in(gen='randn', n=200)},
                 par={'axis': dict(type='choice', choices=[None, 0, 1], default=None)}),
    'std': dict(cat='统计', sub='数字特征', ret='scalar', doc='标准差',
                inp={'a': _in(gen='randn', n=200)}),
    'var': dict(cat='统计', sub='数字特征', ret='scalar', doc='方差',
                inp={'a': _in(gen='randn', n=200)}),
    'median': dict(cat='统计', sub='数字特征', ret='scalar', doc='中位数',
                   inp={'a': _in(gen='randn', n=200)}),
    'amax': dict(cat='统计', sub='数字特征', ret='scalar', doc='最大值',
                 inp={'a': _in(gen='randn', n=200)}),
    'amin': dict(cat='统计', sub='数字特征', ret='scalar', doc='最小值',
                 inp={'a': _in(gen='randn', n=200)}),
    'corrcoef': dict(cat='统计', sub='相关与协方差', ret='image',
                     doc='相关系数矩阵',
                     inp={'x': _in(gen='randn', n=80)}),
    'cov': dict(cat='统计', sub='相关与协方差', ret='image', doc='协方差矩阵',
                inp={'m': _in(gen='randn', n=80)}),
    'percentile': dict(cat='统计', sub='分位与直方', ret='scalar',
                       doc='第 q 百分位数',
                       inp={'a': _in(gen='randn', n=500)},
                       par={'q': dict(type='float', range=[0, 100], default=50)}),
    'histogram': dict(cat='统计', sub='分位与直方', ret='line',
                      doc='直方图 (counts, edges)',
                      inp={'a': _in(gen='randn', n=2000)},
                      par={'bins': dict(type='int', range=[2, 100], default=40)}),
    'digitize': dict(cat='统计', sub='分位与直方', ret='line',
                     doc='将 x 分箱到 bins 区间索引',
                     inp={'x': _in(gen='randn', n=200),
                         'bins': _in(gen='linspace', rng=(-2, 2), n=8)}),

    # ---------------- 形状与切片 ----------------
    'reshape': dict(cat='形状与切片', sub='形状变换', ret='image', doc='重塑形状',
                    inp={'a': _in(gen='arange', rng=(0, 24), n=24)},
                    par={'newshape': dict(type='choice', choices=[[4, 6], [6, 4], [3, 8], [24]], default=[4, 6], label='shape')}),
    'ravel': dict(cat='形状与切片', sub='形状变换', ret='line', doc='展平',
                  inp={'a': _in(kind=_I2, gen='random', shape=(4, 6))}),
    'transpose': dict(cat='形状与切片', sub='形状变换', ret='image', doc='转置',
                      inp={'a': _in(kind=_I2, gen='random', shape=(4, 6))}),
    'squeeze': dict(cat='形状与切片', sub='形状变换', ret='image', doc='去单维',
                    inp={'a': _in(kind=_I2, gen='random', shape=(4, 6))}),
    'tile': dict(cat='形状与切片', sub='拼接与重复', ret='image', doc='平铺',
                 inp={'A': _in(kind=_I2, gen='random', shape=(2, 3))},
                 par={'reps': dict(type='choice', choices=[[2, 3], [3, 2], [2, 2]], default=[2, 3])}),
    'repeat': dict(cat='形状与切片', sub='拼接与重复', ret='line', doc='元素重复',
                   inp={'a': _in(gen='arange', rng=(0, 10), n=10)},
                   par={'repeats': dict(type='int', range=[1, 6], default=3)}),
    'take': dict(cat='形状与切片', sub='索引与裁剪', ret='line', doc='按索引取值',
                 inp={'a': _in(gen='randn', n=50),
                     'indices': _in(gen='randint', rng=(0, 49), n=20)}),
    'clip': dict(cat='形状与切片', sub='索引与裁剪', ret='line', doc='裁剪到区间',
                 inp={'a': _in(gen='randn', n=200)},
                 par={'a_min': dict(type='float', range=[-3, 0], default=-1.0),
                      'a_max': dict(type='float', range=[0, 3], default=1.0)}),
    'where': dict(cat='形状与切片', sub='索引与裁剪', ret='line',
                  doc='条件选择 where(cond, x, y)', args=[('condition', 'in'),
                  ('x', 'in'), ('y', 'in')],
                  inp={'condition': _in(gen='random', rng=(0, 1), n=200),
                      'x': _in(gen='randn', n=200),
                      'y': _in(gen='randn', n=200)}),

    # ---------------- 集合与排序 ----------------
    'sort': dict(cat='集合与排序', sub='排序', ret='line', doc='排序',
                 inp={'a': _in(gen='randn', n=200)},
                 par={'axis': dict(type='choice', choices=[None, -1, 0, 1], default=-1)}),
    'argsort': dict(cat='集合与排序', sub='排序', ret='line', doc='排序索引',
                    inp={'a': _in(gen='randn', n=200)}),
    'unique': dict(cat='集合与排序', sub='唯一与集合', ret='line', doc='去重排序',
                   inp={'ar': _in(gen='random', rng=(0, 10), n=200)}),
    'intersect1d': dict(cat='集合与排序', sub='唯一与集合', ret='line',
                        doc='交集',
                        inp={'ar1': _in(gen='random', rng=(0, 20), n=40),
                            'ar2': _in(gen='random', rng=(0, 20), n=40)}),
    'searchsorted': dict(cat='集合与排序', sub='搜索与非零', ret='line',
                         doc='有序数组中插入位置',
                         inp={'a': _in(gen='linspace', rng=(0, 10), n=20),
                             'v': _in(gen='random', rng=(0, 10), n=40)}),
    'nonzero': dict(cat='集合与排序', sub='搜索与非零', ret='line',
                    doc='非零元素索引',
                    inp={'a': _in(gen='random', rng=(-1, 1), n=200)}),

    # ---------------- 逻辑与位运算 ----------------
    'isclose': dict(cat='逻辑与位运算', sub='比较', ret='line', doc='近似相等',
                    inp={'a': _in(gen='randn', n=200),
                        'b': _in(gen='randn', n=200)},
                    par={'rtol': dict(type='float', range=[1e-9, 1e-1], default=1e-5),
                         'atol': dict(type='float', range=[1e-12, 1e-1], default=1e-8)}),
    'allclose': dict(cat='逻辑与位运算', sub='比较', ret='scalar', doc='全部近似相等',
                     inp={'a': _in(gen='randn', n=200), 'b': _in(gen='randn', n=200)}),
    'any': dict(cat='逻辑与位运算', sub='布尔', ret='scalar', doc='存在真值',
                inp={'a': _in(gen='random', rng=(0, 1), n=200)}),
    'all': dict(cat='逻辑与位运算', sub='布尔', ret='scalar', doc='全为真值',
                inp={'a': _in(gen='random', rng=(0, 1), n=200)}),
    'logical_and': dict(cat='逻辑与位运算', sub='布尔', ret='line', doc='逻辑与',
                        inp={'x1': _in(gen='random', rng=(0, 1), n=200),
                            'x2': _in(gen='random', rng=(0, 1), n=200)}),
    'bitwise_and': dict(cat='逻辑与位运算', sub='位运算', ret='line', doc='按位与',
                        inp={'x1': _in(gen='randint', rng=(0, 255), n=100),
                            'x2': _in(gen='randint', rng=(0, 255), n=100)}),
    'left_shift': dict(cat='逻辑与位运算', sub='位运算', ret='line', doc='左移',
                       inp={'x1': _in(gen='randint', rng=(0, 15), n=100),
                           'x2': _in(gen='randint', rng=(0, 4), n=100)}),

    # ---------------- 聚合与规约 ----------------
    'cumsum': dict(cat='聚合与规约', sub='累计', ret='line', doc='累计和',
                   inp={'a': _in(gen='randn', n=200)}),
    'cumprod': dict(cat='聚合与规约', sub='累计', ret='line', doc='累计积',
                    inp={'a': _in(gen='linspace', rng=(0.9, 1.1), n=100)}),
    'argmax': dict(cat='聚合与规约', sub='极值索引', ret='scalar', doc='最大值索引',
                   inp={'a': _in(gen='randn', n=200)}),
    'argmin': dict(cat='聚合与规约', sub='极值索引', ret='scalar', doc='最小值索引',
                   inp={'a': _in(gen='randn', n=200)}),
    'nanmean': dict(cat='聚合与规约', sub='含nan规约', ret='scalar',
                     doc='忽略 nan 的均值',
                     inp={'a': _in(gen='randn', n=200)}),
    'nansum': dict(cat='聚合与规约', sub='含nan规约', ret='scalar',
                   doc='忽略 nan 的和', inp={'a': _in(gen='randn', n=200)}),
    'average': dict(cat='聚合与规约', sub='含nan规约', ret='scalar',
                    doc='（加权）均值', inp={'a': _in(gen='randn', n=200)}),

    # ---------------- 构造（供参数扫描，类似 linspace） ----------------
    'linspace': dict(cat='聚合与规约', sub='累计', ret='line',
                     doc='等间隔序列 start..stop',
                     par={'start': dict(type='float', range=[-10, 0], default=0.0),
                          'stop': dict(type='float', range=[0, 10], default=1.0),
                          'num': dict(type='int', range=[2, 200], default=50)}),
}


# ======================================================================
# 子类别字典：由 MAIN + FUNC 派生（显式校验，缺函数会暴露）
# ======================================================================
def build_sub():
    sub = {}
    for _main, subs in MAIN.items():
        for s in subs:
            sub[s] = [k for k, e in FUNC.items() if e.get('sub') == s]
    return sub


SUB = build_sub()


# ======================================================================
# provider
# ======================================================================
def catalog():
    """三级目录 [(主类, [(子类, [函数键])]), ...]，仅含已收录函数。"""
    out = []
    for main, subs in MAIN.items():
        pairs = [(s, SUB.get(s, [])) for s in subs if SUB.get(s)]
        if pairs:
            out.append((main, pairs))
    return out


def _merge_input(base, nm, ov):
    b = base.inputs.get(nm)
    d = dict(gen=b.gen if b else 'linspace',
             range=list(b.range) if b else [-3.0, 3.0],
             n=b.n if b else 200, shape=list(b.shape) if b else [16, 16],
             kind=b.kind if b else _I1)
    if isinstance(ov, dict):
        d.update(ov)
    return fk.InputSpec(key=nm, kind=d['kind'], gen=d['gen'], n=int(d['n']),
                        range=tuple(d['range']), shape=tuple(d['shape']),
                        default=None)


def _merge_param(base, nm, ov):
    b = base.params.get(nm)
    d = dict(type=b.type if b else fk.P_FLOAT,
             range=list(b.range) if (b and b.range) else [0.0, 10.0],
             default=b.default if b else 0.0,
             choices=list(b.choices) if (b and b.choices) else None,
             label=nm)
    if isinstance(ov, dict):
        d.update(ov)
    return fk.ParamSpec(key=nm, type=d['type'],
                        range=tuple(d['range']) if d['range'] else None,
                        default=d['default'],
                        choices=list(d['choices']) if d['choices'] else None,
                        label=d.get('label', nm))


def spec(key):
    """取 FuncSpec：curated 覆盖 introspect 基线；未收录则纯逆推。"""
    e = FUNC.get(key)
    if e is None:
        return fk.introspect(NP, key, name=key)
    call = e.get('call', key)
    base = fk.introspect(NP, call, name=key)
    in_ov = e.get('inp', {}) or {}
    par_ov = e.get('par', {}) or {}
    args_override = e.get('args')
    inputs, params = dict(base.inputs), dict(base.params)
    if args_override:
        args = []
        inputs, params = {}, {}
        for nm, role in args_override:
            if role == 'in':
                inputs[nm] = _merge_input(base, nm, in_ov.get(nm))
                args.append(fk.ArgMap(nm, 'in', nm, inspect.Parameter.empty,
                                      'pos'))
            else:
                params[nm] = _merge_param(base, nm, par_ov.get(nm))
                args.append(fk.ArgMap(nm, 'param', nm,
                                      inspect.Parameter.empty, 'pos'))
    elif base.kind == 'ufunc':
        args = list(base.args)
        for nm, ov in in_ov.items():
            if nm in inputs:
                inputs[nm] = _merge_input(base, nm, ov)
    elif not in_ov and not par_ov:
        args = list(base.args)
    else:
        args = []
        inputs, params = {}, {}
        try:
            sig = inspect.signature(fk.resolve(NP, call))
        except (TypeError, ValueError):
            args, inputs, params = list(base.args), dict(base.inputs), \
                dict(base.params)
            sig = None
        if sig is not None:
            for nm, p in sig.parameters.items():
                if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                    continue
                if nm in in_ov:
                    inputs[nm] = _merge_input(base, nm, in_ov[nm])
                    args.append(fk.ArgMap(nm, 'in', nm, p.default, 'pos'))
                elif nm in par_ov:
                    params[nm] = _merge_param(base, nm, par_ov[nm])
                    kind = 'kw' if p.kind == p.KEYWORD_ONLY else 'pos'
                    args.append(fk.ArgMap(nm, 'param', nm, p.default, kind))
    ret = e.get('ret') or base.returns.get('kind', 'line')
    return fk.FuncSpec(name=key, category=e.get('cat', ''),
                       sub=e.get('sub', ''), dotted=call, args=args,
                       inputs=inputs, params=params,
                       returns={'kind': ret, 'labels': list(e.get('outs') or [])},
                       kind=base.kind,
                       doc=e.get('doc', base.doc), curated=True)


def resolve_fn(key):
    e = FUNC.get(key)
    call = e.get('call', key) if e else key
    return fk.resolve(NP, call)


# ======================================================================
# 全量枚举（「最大懒值」开关）
# ======================================================================
def enumerate_all():
    """走 dir(np) + fft/linalg 子模块，逆推每个可调用，返回 FUNC 风格 dict。"""
    found = {}
    for nm in dir(NP):
        if nm.startswith('_'):
            continue
        obj = getattr(NP, nm)
        if isinstance(obj, np.ufunc):
            found[nm] = dict(cat='全量枚举', sub='ufunc', call=nm,
                             ret='line', doc='ufunc')
        elif callable(obj) and isinstance(obj, type(np.sin)) is False:
            found[nm] = dict(cat='全量枚举', sub='函数', call=nm,
                             ret='line', doc='函数')
    for sub, mod in (('fft', np.fft), ('linalg', np.linalg)):
        for nm in dir(mod):
            if nm.startswith('_') or not callable(getattr(mod, nm)):
                continue
            found[f'{sub}.{nm}'] = dict(cat='全量枚举', sub=sub,
                                        call=f'{sub}.{nm}', ret='line',
                                        doc=f'{sub}.{nm}')
    return found


# ======================================================================
# 自测：字典结构 + 每个收录函数可调用（端到端）
# ======================================================================
def _self_test():
    ok = 0

    def ck(name, cond):
        nonlocal ok
        assert cond, name
        ok += 1
        print('OK', name)

    cat = catalog()
    mains = [m for m, _ in cat]
    ck('主类齐全', set(mains) == set(MAIN))
    total = sum(len(ks) for _, pairs in cat for _, ks in pairs)
    ck('目录覆盖全部收录函数', total == len(FUNC))
    # 每个 sub 的函数 cat 一致
    bad = [k for k, e in FUNC.items()
           if e.get('cat') not in MAIN or e.get('sub') not in MAIN.get(e['cat'], [])]
    ck('函数 cat/sub 合法', not bad)

    # 端到端：每个收录函数 build spec + resolve + compute_frame 无错误
    empty_plan = fk.compose_plan([], {}, {})
    errs = []
    for key in FUNC:
        try:
            sp = spec(key)
            fn = resolve_fn(key)
            fr = fk.compute_frame(sp, fn, {}, empty_plan, {}, {}, 0.0)
            if fr['error'] is not None:
                errs.append((key, fr['error']))
        except Exception as ex:                # noqa: BLE001
            errs.append((key, repr(ex)))
    ck('全部收录函数可调用', not errs)
    if errs:
        for k, e in errs[:8]:
            print('   ERR', k, '->', e)

    # 逆推兜底：未收录名走 introspect
    sp = spec('np-trick-not-curated') if False else fk.introspect(NP, 'exp2')
    ck('逆推 ufunc exp2', sp.kind == 'ufunc' and len(sp.inputs) == 1)

    # 参数扫描：polyfit deg 子图
    sp = spec('polyfit')
    plan = fk.compose_plan(['deg'], {'deg': 'sub'}, {'deg': [1, 2, 3]})
    fn = resolve_fn('polyfit')
    fr = fk.compute_frame(sp, fn, {}, plan, plan.cells[0], {}, 0.0)
    ck('polyfit 子图帧 line', fr['out_kind'] == 'line' and fr['error'] is None)

    # 2D 输出范式：matmul → image
    sp = spec('matmul')
    fr = fk.compute_frame(sp, resolve_fn('matmul'), {}, empty_plan, {}, {}, 0.0)
    ck('matmul 帧 image', fr['out_kind'] == 'image')

    # 全量枚举可用
    allf = enumerate_all()
    ck('全量枚举非空', len(allf) > 100 and 'sin' in allf)

    print(f'NUMPYTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
