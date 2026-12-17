"""Python 标准库函数测试 provider：按数学、统计、文本、集合、迭代器、日期等分类。"""
import bisect
import collections
import datetime
import functools
import hashlib
import heapq
import inspect
import itertools
import math
import operator
import pathlib
import random
import statistics
import sys

import numpy as np

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent.parent / 'utils' / 'kits'))
    import funcKit as fk

SCRIPT_INFO = {'label': 'Python 标准库'}
TOOL_INFO = {
    'desc': 'Python 标准库代表函数：math/statistics/文本/集合/迭代器/日期/路径/随机',
    'features': ['10 类标准库真实函数与薄包装，统一 spec 接口',
                 '数组输入由标准库迭代器处理，日期/字符串使用有限候选',
                 '固定种子随机操作，支持文本统计与参数扫描'],
    'requires': ['numpy'],
}

def _inp(key, gen='linspace', n=80, rng=(-3.0, 3.0)):
    return fk.InputSpec(key, fk.IN1, gen, n, tuple(rng), (8, 8), None)


def _par(key, default, choices=None, ptype=fk.P_FLOAT, rng=(-3.0, 3.0)):
    return fk.ParamSpec(key, ptype, tuple(rng) if rng else None, default,
                        list(choices) if choices else None, key)


def _arg(name, role='param', kind='pos'):
    return fk.ArgMap(name, role, name, inspect.Parameter.empty, kind)


def _vector(fn):
    def wrapped(x):
        return np.asarray([fn(float(value)) for value in np.asarray(x).ravel()])
    return wrapped


def _gamma(x): return _vector(math.gamma)(x)
def _lgamma(x): return _vector(math.lgamma)(x)
def _erf(x): return _vector(math.erf)(x)
def _isclose(x): return _vector(lambda value: math.isclose(value, round(value), rel_tol=0.2))(x)
def _dist(x): return np.asarray([math.dist(np.asarray(x), np.asarray(x)[::-1])])
def _comb(x): return _vector(lambda value: math.comb(int(abs(value)), 2))(x)
def _perm(x): return _vector(lambda value: math.perm(int(abs(value)), 2))(x)
def _fsum(x): return math.fsum(float(value) for value in np.asarray(x).ravel())
def _prod(x): return math.prod(float(value) for value in np.asarray(x).ravel())
def _mean(x): return statistics.mean(float(value) for value in np.asarray(x).ravel())
def _median(x): return statistics.median(float(value) for value in np.asarray(x).ravel())
def _stdev(x): return statistics.stdev(float(value) for value in np.asarray(x).ravel())
def _pstdev(x): return statistics.pstdev(float(value) for value in np.asarray(x).ravel())
def _correlation(x): return statistics.correlation(np.asarray(x).ravel(), np.asarray(x).ravel()[::-1])
def _upper(text): return text.upper()
def _lower(text): return text.lower()
def _swapcase(text): return text.swapcase()
def _split(text): return ' | '.join(text.split())
def _replace(text): return text.replace('a', 'A').replace('_', ' ')
def _translate(text): return text.translate(str.maketrans('aeiou', 'AEIOU'))
def _counter(x): return collections.Counter(int(value) for value in np.asarray(x).ravel()).most_common(3)
def _deque(x):
    values = collections.deque((int(value) for value in np.asarray(x).ravel()), maxlen=6)
    values.rotate(2)
    return list(values)
def _accumulate(x): return np.fromiter(itertools.accumulate(np.asarray(x).ravel()), dtype=float)
def _chain(x): return np.fromiter(itertools.chain(np.asarray(x).ravel(), np.asarray(x).ravel()[::-1]), dtype=float)
def _pairwise(x): return np.asarray(list(itertools.pairwise(np.asarray(x).ravel())))
def _compress(x): return np.asarray(list(itertools.compress(np.asarray(x).ravel(), np.arange(x.size) % 2 == 0)))
def _reduce(x, mode):
    values = np.asarray(x).ravel()
    return functools.reduce(operator.add if mode == 'sum' else operator.mul, values, 0 if mode == 'sum' else 1)
def _date(text):
    value = datetime.date.fromisoformat(text)
    return value.isoformat(), value.toordinal(), value.strftime('%A')
def _timedelta(days): return (datetime.date(2024, 1, 1) + datetime.timedelta(days=days)).isoformat()
def _bisect(x): return bisect.bisect_left(np.sort(np.asarray(x)).tolist(), 0.0)
def _nsmallest(x): return heapq.nsmallest(3, np.asarray(x).ravel().tolist())
def _nlargest(x): return heapq.nlargest(3, np.asarray(x).ravel().tolist())
def _path(text):
    value = pathlib.PurePosixPath(text)
    return value.name, value.suffix, value.parent.as_posix(), value.parts
def _sha256(text): return hashlib.sha256(text.encode('utf-8')).hexdigest()
def _random_sample(x, seed):
    values = np.asarray(x).ravel().tolist()
    return random.Random(int(seed)).sample(values, 3)
def _random_shuffle(x, seed):
    values = np.asarray(x).ravel().tolist()
    random.Random(int(seed)).shuffle(values)
    return values


SPECS = {}
FUNCTIONS = {}
MAIN = {
    '数学与数值': ['特殊函数', '数值工具', '求和与乘积'],
    '统计': ['位置与尺度', '相关性'],
    '文本处理': ['大小写', '分割替换', '字符映射'],
    '集合与容器': ['计数', '双端队列'],
    '迭代器': ['累计连接', '分组过滤'],
    '函数式编程': ['归约'],
    '日期时间': ['日期解析', '日期运算'],
    '查找与排序': ['二分查找', '堆选择'],
    '路径与哈希': ['路径解析', 'SHA-256'],
    '随机数': ['抽样', '洗牌'],
}


def _add(key, category, sub, fn, inputs=(), params=(), labels=(), ret='line'):
    FUNCTIONS[key] = fn
    SPECS[key] = fk.FuncSpec(
        key, category, sub, key,
        [_arg(item.key, 'in') for item in inputs] +
        [_arg(item.key) for item in params],
        {item.key: item for item in inputs},
        {item.key: item for item in params},
        {'kind': ret, 'labels': list(labels)}, 'func', category + '/' + sub, True)


for key, fn, rng in (('gamma', _gamma, (0.2, 5.0)),
                     ('lgamma', _lgamma, (0.2, 5.0)),
                     ('erf', _erf, (-3.0, 3.0)),
                     ('isclose', _isclose, (-3.0, 3.0))):
    _add(key, '数学与数值', '特殊函数', fn, [_inp('x', rng=rng)])
_add('dist', '数学与数值', '数值工具', _dist, [_inp('x')], ret='scalar')
_add('comb', '数学与数值', '数值工具', _comb, [_inp('x', 'randint', 30, (1, 12))])
_add('perm', '数学与数值', '数值工具', _perm, [_inp('x', 'randint', 30, (1, 12))])
for key, fn in (('fsum', _fsum), ('prod', _prod)):
    _add(key, '数学与数值', '求和与乘积', fn, [_inp('x', 'randn')], ret='scalar')
for key, fn in (('mean', _mean), ('median', _median)):
    _add(key, '统计', '位置与尺度', fn, [_inp('x', 'randn')], ret='scalar')
for key, fn in (('stdev', _stdev), ('pstdev', _pstdev)):
    _add(key, '统计', '位置与尺度', fn, [_inp('x', 'randn')], ret='scalar')
_add('correlation', '统计', '相关性', _correlation, [_inp('x', 'randn')], ret='scalar')
for key, fn in (('upper', _upper), ('lower', _lower), ('swapcase', _swapcase)):
    _add(key, '文本处理', '大小写', fn,
         params=[_par('text', 'Python_Standard_Library',
                      ['Python_Standard_Library', 'Times_New_Roman', 'abc_DEF'], fk.P_CHOICE)],
         ret='text')
_add('split', '文本处理', '分割替换', _split,
     params=[_par('text', 'alpha_beta_gamma', ['alpha_beta_gamma', 'one,two,three'], fk.P_CHOICE)], ret='text')
_add('replace', '文本处理', '分割替换', _replace,
     params=[_par('text', 'alpha_beta', ['alpha_beta', 'data_science'], fk.P_CHOICE)], ret='text')
_add('translate', '文本处理', '字符映射', _translate,
     params=[_par('text', 'aeiou', ['aeiou', 'standard library'], fk.P_CHOICE)], ret='text')
_add('Counter.most_common', '集合与容器', '计数', _counter,
     [_inp('x', 'randint', 80, (0, 6))], ret='text')
_add('deque.rotate', '集合与容器', '双端队列', _deque, [_inp('x', 'randint', 80, (0, 20))])
_add('itertools.accumulate', '迭代器', '累计连接', _accumulate, [_inp('x', 'randn')])
_add('itertools.chain', '迭代器', '累计连接', _chain, [_inp('x', 'randn')])
_add('itertools.pairwise', '迭代器', '分组过滤', _pairwise, [_inp('x', 'randn')], ret='image')
_add('itertools.compress', '迭代器', '分组过滤', _compress, [_inp('x', 'randn')])
_add('functools.reduce', '函数式编程', '归约', _reduce, [_inp('x', 'randn', 20, (0.8, 1.2))],
     [_par('mode', 'sum', ['sum', 'product'], fk.P_CHOICE)], ret='scalar')
_add('date.fromisoformat', '日期时间', '日期解析', _date,
     params=[_par('text', '2024-02-29', ['2024-02-29', '2026-11-25'], fk.P_CHOICE)],
     labels=['ISO date', 'Ordinal', 'Weekday'], ret='text')
_add('timedelta', '日期时间', '日期运算', _timedelta,
     params=[_par('days', 30, None, fk.P_INT, (0, 365))], ret='text')
_add('bisect_left', '查找与排序', '二分查找', _bisect, [_inp('x', 'randn')], ret='scalar')
_add('heapq.nsmallest', '查找与排序', '堆选择', _nsmallest, [_inp('x', 'randn')])
_add('heapq.nlargest', '查找与排序', '堆选择', _nlargest, [_inp('x', 'randn')])
_add('PurePosixPath', '路径与哈希', '路径解析', _path,
     params=[_par('text', 'docs/report.csv', ['docs/report.csv', 'a/b/file.py', 'README.md'], fk.P_CHOICE)],
     labels=['Name', 'Suffix', 'Parent', 'Parts'], ret='text')
_add('hashlib.sha256', '路径与哈希', 'SHA-256', _sha256,
     params=[_par('text', 'tkAtomic', ['tkAtomic', 'Python', 'Times New Roman'], fk.P_CHOICE)], ret='text')
_add('random.sample', '随机数', '抽样', _random_sample, [_inp('x', 'randint', 30, (0, 100))],
     [_par('seed', 7, None, fk.P_INT, (0, 2**32 - 1))])
_add('random.shuffle', '随机数', '洗牌', _random_shuffle, [_inp('x', 'randint', 30, (0, 100))],
     [_par('seed', 7, None, fk.P_INT, (0, 2**32 - 1))])

SUB = {sub: [key for key, spec in SPECS.items() if spec.sub == sub]
       for subs in MAIN.values() for sub in subs}

def catalog():
    return [(main, [(sub, SUB[sub]) for sub in subs if SUB[sub]])
            for main, subs in MAIN.items()]


def spec(key):
    return SPECS[key]


def resolve_fn(key):
    return FUNCTIONS[key]


def _self_test():
    ok = 0
    listed = [key for _, pairs in catalog() for _, keys in pairs for key in keys]
    assert set(listed) == set(SPECS) and len(listed) == len(set(listed))
    for key, spec in SPECS.items():
        values = {name: (value.default[0] if isinstance(value.default, (list, tuple))
                         and value.default else value.default)
                  for name, value in spec.params.items()}
        plan = fk.compose_plan(list(spec.params), {}, values)
        frame = fk.compute_frame(spec, resolve_fn(key), {}, plan, {}, {}, 0.0,
                                 show_inputs=False)
        assert frame['error'] is None, (key, frame['error'])
        ok += 1
    assert resolve_fn('random.sample')(np.arange(20), 7) == resolve_fn('random.sample')(np.arange(20), 7)
    assert resolve_fn('PurePosixPath')('a/b.txt')[1] == '.txt'
    print(f'STDLIBTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
