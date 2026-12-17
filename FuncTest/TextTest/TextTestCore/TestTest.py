# -*- coding: utf-8 -*-
"""TestTest — TextTest 维护的参数及输出多样性测试数据。

统一 provider 接口：catalog() / spec(key) / resolve_fn(key)。这些函数专门用于
验证统一参数表、输入角色、参数角色与多输出选择，不承担业务计算。

运行视图：python FuncTest/TextTest/TextTestGUI.py TestTest；核心自测：python FuncTest/TextTest/TextTestCore/TestTest.py
"""
import inspect
import operator
import pathlib
import sys

import numpy as np

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent.parent / 'utils' / 'kits'))
    import funcKit as fk

SCRIPT_INFO = {'label': '测试架构自检'}
TOOL_INFO = {
    'desc': 'TextTest 架构测试：0–10 参数、混合输入、二维数组、多输出与关键字参数',
    'features': ['0–10 个标量参数，十参数场景用于验证参数区滚动',
                 '三参数覆盖标量/数组/字符串/布尔/枚举的多种组合',
                 '一维/二维输入、位置/关键字/仅位置参数',
                 '标量/曲线/热图/复数/布尔/文本/无输出及嵌套多输出'],
    'requires': ['numpy'],
}

_EMPTY = inspect.Parameter.empty


def _inp(key, kind=fk.IN1, gen='linspace', n=80, rng=(-3.0, 3.0),
         shape=(8, 8)):
    return fk.InputSpec(key, kind, gen, n, tuple(rng), tuple(shape), None)


def _par(key, ptype=fk.P_FLOAT, default=1.0, choices=None, rng=(-3.0, 3.0)):
    return fk.ParamSpec(key, ptype, tuple(rng) if rng else None, default,
                        list(choices) if choices else None, key)


def _arg(name, role='param', kind='pos'):
    return fk.ArgMap(name, role, name, _EMPTY, kind)


def _spec(key, category, sub, args, inputs=(), params=(), labels=(),
          ret='line'):
    return fk.FuncSpec(
        name=key, category=category, sub=sub, dotted=key, args=list(args),
        inputs={x.key: x for x in inputs}, params={x.key: x for x in params},
        returns={'kind': ret, 'labels': list(labels)}, kind='func',
        doc=f'{category}/{sub}：{key}', curated=True)


def _zero():
    return 1.0


def _many_parameters(n):
    weights = np.arange(1.0, n + 1.0)
    phase = np.linspace(0.0, 2.0 * np.pi, 64)

    def fn(*values):
        vals = np.asarray(values, dtype=float)
        return np.sum(vals[:, None] * weights[:, None]
                      * np.sin(phase[None, :] * np.arange(1, n + 1)[:, None]),
                      axis=0)

    fn.__name__ = f'parameters_{n}'
    fn.__doc__ = f'{n} 个标量参数 → 曲线'
    return fn


def _three_scalars(a, b, c):
    return a + b + c, a * b * c, a - b - c


def _scalar_array_array(scale, x, y):
    x, y = np.asarray(x), np.asarray(y)
    return scale * x + y, x * y


def _scalar_scalar_array(offset, gain, x):
    return offset + gain * np.asarray(x)


def _array_array_scalar(x, y, scale):
    return scale * np.asarray(x) + np.asarray(y)


def _scalar_two_strings(level, left, right):
    return f'{left}{level:g}{right}'


def _two_arrays_string(x, y, mode):
    x, y = np.asarray(x), np.asarray(y)
    if mode == '差':
        return x - y, f'{mode}: {float(np.linalg.norm(x - y)):.4g}'
    if mode == '积':
        return x * y, f'{mode}: {float(np.linalg.norm(x * y)):.4g}'
    return x + y, f'{mode}: {float(np.linalg.norm(x + y)):.4g}'


def _array_string_choice(x, label, kind):
    values = np.asarray(x)
    if kind == '平方':
        values = values ** 2
    elif kind == '绝对值':
        values = np.abs(values)
    return values, f'{label} / {kind}'


def _scalar_bool_choice(scale, enabled, method):
    t = np.linspace(-3.0, 3.0, 80)
    if method == 'cos':
        line = scale * np.cos(t)
    else:
        line = scale * np.sin(t)
    return line if enabled else np.zeros_like(line), enabled, method


def _matrix_scalar_matrix(A, alpha, B):
    return alpha * np.asarray(A) + np.asarray(B)


def _keyword_demo(x, *, scale=1.0, mode='sin'):
    if mode == 'cos':
        return scale * np.cos(np.asarray(x))
    return scale * np.sin(np.asarray(x))


def _positional_only(x, scale, /):
    return scale * np.asarray(x)


def _no_output(x):
    _ = np.asarray(x)


def _multi_scalar(a, b, c):
    return {'和': a + b + c, '平方和': a * a + b * b + c * c,
            '均值': (a + b + c) / 3.0}


def _nested_outputs(x):
    x = np.asarray(x)
    return {'曲线': x, '统计': {'均值': float(np.mean(x)),
                              '标准差': float(np.std(x))},
            '外积': np.outer(x, x)}


def _complex_outputs(x):
    x = np.asarray(x)
    return np.exp(1j * x), x + 1j


def _boolean_outputs(x):
    positive = np.asarray(x) > 0
    return positive, np.logical_not(positive), bool(np.any(positive))


def _mixed_outputs(x):
    x = np.asarray(x)
    return np.sin(x), float(np.mean(x)), np.outer(x, x)


def _tensor_output(x):
    return np.zeros((2, 3, 4), dtype=float) + float(np.mean(x))


FUNCTIONS = {
    'zero': _zero,
    'one': np.square,
    'two': np.add,
    **{f'parameters_{n}': _many_parameters(n) for n in range(3, 11)},
    'three_scalars': _three_scalars,
    'scalar_array_array': _scalar_array_array,
    'scalar_scalar_array': _scalar_scalar_array,
    'array_array_scalar': _array_array_scalar,
    'scalar_two_strings': _scalar_two_strings,
    'two_arrays_string': _two_arrays_string,
    'array_string_choice': _array_string_choice,
    'scalar_bool_choice': _scalar_bool_choice,
    'matrix_add': np.add,
    'matrix_scalar_matrix': _matrix_scalar_matrix,
    'keyword_demo': _keyword_demo,
    'positional_only': _positional_only,
    'no_output': _no_output,
    'multi_scalar': _multi_scalar,
    'nested_outputs': _nested_outputs,
    'complex_outputs': _complex_outputs,
    'boolean_outputs': _boolean_outputs,
    'mixed_outputs': _mixed_outputs,
    'tensor_output': _tensor_output,
    'text_output': operator.mul,
    'array_count': np.repeat,
}

SPECS = {
    'zero': _spec('zero', '参数数量', '0 个', [], ret='scalar',
                  labels=['常量']),
    'one': _spec('one', '参数数量', '1 个', [_arg('a')],
                 params=[_par('a')], ret='scalar', labels=['平方']),
    'two': _spec('two', '参数数量', '2 个', [_arg('a'), _arg('b')],
                 params=[_par('a'), _par('b')], ret='scalar', labels=['和']),
    'three_scalars': _spec(
        'three_scalars', '混合签名', '三个标量',
        [_arg('a'), _arg('b'), _arg('c')],
        params=[_par('a'), _par('b'), _par('c')], ret='scalar',
        labels=['和', '积', '差']),
    'scalar_array_array': _spec(
        'scalar_array_array', '混合签名', '标量 + 数组 + 数组',
        [_arg('scale'), _arg('x', 'in'), _arg('y', 'in')],
        inputs=[_inp('x'), _inp('y', rng=(-1.0, 1.0))],
        params=[_par('scale')], labels=['线性组合', '逐元素积']),
    'scalar_scalar_array': _spec(
        'scalar_scalar_array', '混合签名', '标量 + 标量 + 数组',
        [_arg('offset'), _arg('gain'), _arg('x', 'in')],
        inputs=[_inp('x')], params=[_par('offset'), _par('gain')],
        labels=['仿射曲线']),
    'array_array_scalar': _spec(
        'array_array_scalar', '混合签名', '数组 + 数组 + 标量',
        [_arg('x', 'in'), _arg('y', 'in'), _arg('scale')],
        inputs=[_inp('x'), _inp('y', rng=(-1.0, 1.0))],
        params=[_par('scale')], labels=['加权曲线']),
    'scalar_two_strings': _spec(
        'scalar_two_strings', '混合签名', '标量 + 字符串 + 字符串',
        [_arg('level'), _arg('left'), _arg('right')],
        params=[_par('level'),
                _par('left', fk.P_CHOICE, '前缀',
                     choices=['前缀', '测试', 'NumPy']),
                _par('right', fk.P_CHOICE, '后缀',
                     choices=['后缀', '结果', 'OK'])],
        ret='text', labels=['拼接文本']),
    'two_arrays_string': _spec(
        'two_arrays_string', '混合签名', '数组 + 数组 + 字符串',
        [_arg('x', 'in'), _arg('y', 'in'), _arg('mode')],
        inputs=[_inp('x'), _inp('y', rng=(-1.0, 1.0))],
        params=[_par('mode', fk.P_CHOICE, '和', choices=['和', '差', '积'])],
        labels=['曲线', '范数文本']),
    'array_string_choice': _spec(
        'array_string_choice', '混合签名', '数组 + 字符串 + 枚举',
        [_arg('x', 'in'), _arg('label'), _arg('kind')],
        inputs=[_inp('x')],
        params=[_par('label', fk.P_CHOICE, '样本',
                     choices=['样本', '信号', '数组']),
                _par('kind', fk.P_CHOICE, '原值',
                     choices=['原值', '平方', '绝对值'])],
        labels=['变换曲线', '说明文本']),
    'scalar_bool_choice': _spec(
        'scalar_bool_choice', '混合签名', '标量 + 布尔 + 枚举',
        [_arg('scale'), _arg('enabled'), _arg('method')],
        params=[_par('scale'),
                _par('enabled', fk.P_BOOL, True, choices=[True, False]),
                _par('method', fk.P_CHOICE, 'sin', choices=['sin', 'cos'])],
        labels=['曲线', '启用', '方法']),
    'matrix_add': _spec(
        'matrix_add', '数组与输出', '两个二维输入',
        [_arg('A', 'in'), _arg('B', 'in')],
        inputs=[_inp('A', fk.IN2, 'grid'), _inp('B', fk.IN2, 'random')],
        ret='image', labels=['矩阵和']),
    'matrix_scalar_matrix': _spec(
        'matrix_scalar_matrix', '数组与输出', '矩阵 + 标量 + 矩阵',
        [_arg('A', 'in'), _arg('alpha'), _arg('B', 'in')],
        inputs=[_inp('A', fk.IN2, 'grid'), _inp('B', fk.IN2, 'random')],
        params=[_par('alpha')], ret='image', labels=['仿射矩阵']),
    'keyword_demo': _spec(
        'keyword_demo', '参数传递', '仅关键字参数',
        [_arg('x', 'in'), _arg('scale', 'param', 'kw'),
         _arg('mode', 'param', 'kw')],
        inputs=[_inp('x')],
        params=[_par('scale'),
                _par('mode', fk.P_CHOICE, 'sin', choices=['sin', 'cos'])],
        labels=['关键字曲线']),
    'positional_only': _spec(
        'positional_only', '参数传递', '仅位置参数',
        [_arg('x', 'in'), _arg('scale')], inputs=[_inp('x')],
        params=[_par('scale')], labels=['仅位置曲线']),
    'no_output': _spec(
        'no_output', '输出类型', '无返回值',
        [_arg('x', 'in')], inputs=[_inp('x')], ret='text', labels=['无输出']),
    'multi_scalar': _spec(
        'multi_scalar', '输出类型', '多个标量',
        [_arg('a'), _arg('b'), _arg('c')],
        params=[_par('a'), _par('b'), _par('c')], ret='scalar',
        labels=['和', '平方和', '均值']),
    'nested_outputs': _spec(
        'nested_outputs', '输出类型', '嵌套字典',
        [_arg('x', 'in')], inputs=[_inp('x')], ret='image',
        labels=['曲线', '均值', '标准差', '外积']),
    'complex_outputs': _spec(
        'complex_outputs', '输出类型', '复数多输出',
        [_arg('x', 'in')], inputs=[_inp('x')],
        labels=['复指数', '复线性']),
    'boolean_outputs': _spec(
        'boolean_outputs', '输出类型', '布尔多输出',
        [_arg('x', 'in')], inputs=[_inp('x')],
        labels=['正数掩码', '非正数掩码', '存在正数']),
    'mixed_outputs': _spec(
        'mixed_outputs', '输出类型', '曲线 + 标量 + 热图',
        [_arg('x', 'in')], inputs=[_inp('x')], ret='image',
        labels=['正弦', '均值', '外积']),
    'tensor_output': _spec(
        'tensor_output', '输出类型', '三维张量',
        [_arg('x', 'in')], inputs=[_inp('x')], ret='text',
        labels=['张量描述']),
    'text_output': _spec(
        'text_output', '输出类型', '字符串',
        [_arg('text'), _arg('count')],
        params=[_par('text', fk.P_CHOICE, '测试',
                     choices=['测试', 'FuncTest', 'Python']),
                _par('count', fk.P_INT, 3, choices=None, rng=(0, 10))],
        ret='text', labels=['重复文本']),
    'array_count': _spec(
        'array_count', '输出类型', '重复数组',
        [_arg('x', 'in'),
         fk.ArgMap('repeats', 'param', 'count', _EMPTY, 'pos')],
        inputs=[_inp('x')],
        params=[_par('count', fk.P_INT, 2, choices=None, rng=(0, 4))],
        labels=['重复曲线']),
}

for _n in range(3, 11):
    _key = f'parameters_{_n}'
    SPECS[_key] = _spec(
        _key, '参数数量', f'{_n} 个', [_arg(f'p{i}') for i in range(1, _n + 1)],
        params=[_par(f'p{i}', default=float(i)) for i in range(1, _n + 1)],
        labels=[f'{_n} 参数曲线'])

MAIN = {
    '参数数量': ['0 个', '1 个', '2 个', '3 个', '4 个', '5 个',
                 '6 个', '7 个', '8 个', '9 个', '10 个'],
    '混合签名': ['三个标量', '标量 + 数组 + 数组', '标量 + 标量 + 数组',
                 '数组 + 数组 + 标量', '标量 + 字符串 + 字符串',
                 '数组 + 数组 + 字符串', '数组 + 字符串 + 枚举',
                 '标量 + 布尔 + 枚举'],
    '数组与输出': ['两个二维输入', '矩阵 + 标量 + 矩阵'],
    '参数传递': ['仅关键字参数', '仅位置参数'],
    '输出类型': ['无返回值', '多个标量', '嵌套字典', '复数多输出',
                 '布尔多输出', '曲线 + 标量 + 热图', '三维张量',
                 '字符串', '重复数组'],
}
SUB = {sub: [k for k, s in SPECS.items() if s.sub == sub]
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

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print('OK', name)

    cat = catalog()
    listed = [key for _, pairs in cat for _, keys in pairs for key in keys]
    check('目录无空子类', all(keys for _, pairs in cat for _, keys in pairs))
    check('目录函数唯一且完整', len(listed) == len(set(listed))
          and set(listed) == set(SPECS) == set(FUNCTIONS))
    for n in range(11):
        key = 'zero' if n == 0 else ('one' if n == 1 else
                                    ('two' if n == 2 else f'parameters_{n}'))
        check(f'{n} 参数函数存在', len(SPECS[key].params) == n)
    for key, sp in SPECS.items():
        check(f'{key} 参数映射自洽',
              all(a.key in (sp.inputs if a.role == 'in' else sp.params)
                  for a in sp.args)
              and set(sp.inputs) | set(sp.params) == {a.key for a in sp.args})
        vals = {k: (v.default[0] if isinstance(v.default, (list, tuple))
                    and v.default else v.default)
                for k, v in sp.params.items()}
        plan = fk.compose_plan(list(sp.params), {}, vals)
        fr = fk.compute_frame(sp, FUNCTIONS[key], {}, plan, {}, {}, 0.0,
                              show_inputs=False)
        check(f'{key} 默认调用成功', fr['error'] is None)
        labels = sp.returns.get('labels') or []
        check(f'{key} 输出标签数量匹配',
              len(labels) == len(fr['outputs']))

    check('三标量输出三个面板',
          len(fk.classify_output(FUNCTIONS['three_scalars'](1, 2, 3))) == 3)
    check('标量数组数组为双曲线',
          [p['kind'] for p in fk.classify_output(
              FUNCTIONS['scalar_array_array'](2, np.arange(3), np.arange(3)))]
          == ['line', 'line'])
    check('两个二维输入输出热图',
          fk.classify_output(FUNCTIONS['matrix_add'](np.eye(2), np.eye(2)))[0]
          ['kind'] == 'image')
    check('无返回值归类文本', FUNCTIONS['no_output'](None) is None
          and fk.classify_output(None)[0]['kind'] == 'text')
    check('嵌套输出展平顺序',
          [p['kind'] for p in fk.classify_output(
              FUNCTIONS['nested_outputs'](np.arange(3.0)))]
          == ['line', 'scalar', 'scalar', 'image'])
    check('关键字参数规格', [a.kind for a in SPECS['keyword_demo'].args]
          == ['pos', 'kw', 'kw'])
    check('仅位置参数规格', all(a.kind == 'pos'
                                 for a in SPECS['positional_only'].args))
    print(f'TESTTEST_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
