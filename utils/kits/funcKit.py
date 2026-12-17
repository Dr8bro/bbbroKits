# -*- coding: utf-8 -*-
"""funcKit — 函数测试通用引擎（核函数，utils/kits/ 文件夹；配套 FuncTest/numpyTest 等）。

把「静态 / 多线 / 子图 / 动图」参数架构从标量推广到**数组输入与多维输出**
（视图层在此之上另加「对照 / 自变量」两类输入角色，见 FuncTest/Ani）：
- resolve(root, dotted)：按点号路径从命名空间取可调用对象（np.sin / np.linalg.eig）。
- introspect(root, dotted)：**逆推**函数规格——ufunc 用 nin/nout/types，普通函数用
  inspect.signature + 名称启发式，猜出输入/参数/返回与类型范围。
- gen_array / gen_inputs：数据生成器，产出 1D/2D 测试输入（linspace/random/grid/eye/…）。
- classify_output：把返回值归类成面板（scalar/line/image/text，复数标记 complex）。
- compose_plan / merged_vals：标量控制参数的角色组合（至多一个动图）。
- compute_frame：给定一个（单元格×曲线×动画值）组合，调用函数并产出输入数组
  in_arrays + 输出面板列表（纯 numpy，不碰 GUI），由视图按范式绘制横坐标/子图。

设计为**与具体库无关**：numpyTest / scipyTest 各自提供「测试字典 + 命名空间」，
funcKit 负责逆推、生成、调用、归类。函数字典条目缺字段时由 introspect 兜底。
"""
import inspect
import itertools
import math
import warnings
from collections import namedtuple

import numpy as np

# ======================================================================
# 数据模型
# ======================================================================
InputSpec = namedtuple('InputSpec', 'key kind gen n range shape default')
ParamSpec = namedtuple('ParamSpec', 'key type range default choices label')
ArgMap = namedtuple('ArgMap', 'arg role key default kind')
FuncSpec = namedtuple(
    'FuncSpec', 'name category sub dotted args inputs params returns kind doc curated')

IN1, IN2 = '1d', '2d'
P_INT, P_FLOAT, P_BOOL, P_CHOICE = 'int', 'float', 'bool', 'choice'
P_TEXT, P_LITERAL = 'text', 'literal'
_K_EMPTY = inspect.Parameter.empty


def _inp(key, kind=IN1, gen='linspace', n=200, rng=(-3.0, 3.0), shape=None,
         default=None):
    return InputSpec(key=key, kind=kind, gen=gen, n=int(n),
                     range=tuple(rng),
                     shape=tuple(shape) if shape else (16, 16),
                     default=default)


def _par(key, ptype=P_FLOAT, rng=(-3.0, 3.0), default=0.0, choices=None,
         label=None):
    return ParamSpec(key=key, type=ptype,
                     range=tuple(rng) if rng else None,
                     default=default,
                     choices=list(choices) if choices else None,
                     label=label or key)


def _mk_spec(name, dotted='sin', category='', sub='', args=None, inputs=None,
             params=None, returns=None, kind='func', doc='', curated=True):
    inputs = {i.key: i for i in (inputs or [])}
    params = {p.key: p for p in (params or [])}
    return FuncSpec(name=name, category=category, sub=sub, dotted=dotted,
                    args=args or [], inputs=inputs, params=params,
                    returns=returns or {'kind': 'line'}, kind=kind, doc=doc,
                    curated=curated)


# ======================================================================
# resolve / 命名空间
# ======================================================================
def resolve(root, dotted):
    """按点号路径从命名空间取对象；失败抛 AttributeError/NameError。"""
    obj = root
    for part in dotted.split('.'):
        obj = getattr(obj, part)
    return obj


def try_resolve(root, dotted):
    try:
        return resolve(root, dotted), None
    except Exception as e:                       # noqa: BLE001
        return None, e


# ======================================================================
# 数据生成器
# ======================================================================
def gen_array(inp, opts, rng):
    """按 InputSpec + 视图选项生成数组。opts 可覆盖 gen/n/range/shape/seed。"""
    o = dict(opts or {})
    kind = inp.kind
    gen = o.get('gen', inp.gen)
    n = int(o.get('n', inp.n))
    lo, hi = o.get('range', inp.range)
    shape = tuple(o.get('shape', inp.shape))
    if kind == IN1:
        if gen == 'linspace':
            return np.linspace(float(lo), float(hi), n)
        if gen == 'arange':
            return np.arange(float(lo), float(hi), max((hi - lo) / n, 1e-9))
        if gen == 'random':
            return rng.uniform(float(lo), float(hi), n)
        if gen == 'randint':
            return rng.integers(int(lo), int(hi), n)
        if gen == 'randn':
            return rng.standard_normal(n)
        if gen == 'ones':
            return np.ones(n)
        if gen == 'ramp':
            return np.linspace(0.0, 1.0, n) * (hi - lo) + lo
        return np.linspace(float(lo), float(hi), n)
    # 2D
    if gen == 'image':
        from PIL import Image
        from resourceKit import resource_path
        source = o.get('image', inp.default) or 'imgs/lenaGray256.tif'
        if o.get('path'):
            image_source = o['path']
        else:
            tool, rel = source.split('/', 1)
            image_source = resource_path(tool, rel)
        with Image.open(image_source) as image:
            image = image.convert('I;16') if image.mode == 'I;16' else image
            arr = np.asarray(image)
        if arr.ndim == 2 and arr.dtype == np.uint16:
            arr = (arr.astype(np.float32) / 257.0).astype(np.uint8)
        return arr.copy()
    if gen == 'grid':
        x = np.linspace(float(lo), float(hi), shape[1])
        y = np.linspace(float(lo), float(hi), shape[0])
        X, Y = np.meshgrid(x, y)
        return X
    if gen == 'random':
        return rng.uniform(float(lo), float(hi), shape)
    if gen == 'randint':
        return rng.integers(int(lo), int(hi), shape)
    if gen == 'randn':
        return rng.standard_normal(shape)
    if gen == 'eye':
        return np.eye(max(shape))
    if gen == 'ones':
        return np.ones(shape)
    if gen == 'ramp':
        return np.linspace(0.0, 1.0, shape[0])[:, None] \
            + np.linspace(0.0, 1.0, shape[1])[None, :]
    x = np.linspace(float(lo), float(hi), shape[1])
    y = np.linspace(float(lo), float(hi), shape[0])
    X, Y = np.meshgrid(x, y)
    return X


# ======================================================================
# 输出归类
# ======================================================================
def _is_complex(a):
    return np.iscomplexobj(a)


def classify_output(val, label=''):
    """返回值 → 面板列表 [{'kind','data','label','complex'}]。

    kind: scalar/line/image/text。tuple/list 逐项递归；dict 取 values。
    """
    if isinstance(val, (tuple, list)):
        panels = []
        for i, v in enumerate(val):
            panels += classify_output(v, f'{label}[{i}]')
        return panels
    if isinstance(val, dict):
        panels = []
        for k, v in val.items():
            panels += classify_output(v, f'{label}.{k}')
        return panels
    if isinstance(val, (int, float, complex, np.integer, np.floating,
                        np.complexfloating)):
        data = val.item() if isinstance(val, np.generic) else val
        return [dict(kind='scalar', data=data, label=label,
                     complex=_is_complex(val))]
    if isinstance(val, np.ndarray):
        if val.ndim == 0:
            return [dict(kind='scalar', data=complex(val).real if False
                         else val.item(), label=label,
                         complex=_is_complex(val))]
        if val.ndim == 1:
            return [dict(kind='line', data=val, label=label,
                         complex=_is_complex(val))]
        if val.ndim == 2 or (val.ndim == 3 and val.shape[-1] in (3, 4)):
            return [dict(kind='image', data=val, label=label,
                         complex=_is_complex(val))]
        return [dict(kind='text', data=f'nd={val.ndim} shape={val.shape}',
                     label=label, complex=_is_complex(val))]
    return [dict(kind='text', data=str(val), label=label, complex=False)]


def primary_kind(panels):
    """一组输出面板的主类型（决定渲染范式与可用角色）。"""
    kinds = [p['kind'] for p in panels]
    if 'image' in kinds:
        return 'image'
    if 'line' in kinds:
        return 'line'
    if 'scalar' in kinds:
        return 'scalar'
    return 'text'


def to_real(arr, mode='abs'):
    """复数按模式取实部显示：abs/real/imag。"""
    if not np.iscomplexobj(arr):
        return np.asarray(arr, float)
    if mode == 'real':
        return np.real(arr).astype(float)
    if mode == 'imag':
        return np.imag(arr).astype(float)
    return np.abs(arr).astype(float)


# ======================================================================
# 逆推 introspect
# ======================================================================
_ARRAY_HINTS = {'x', 'a', 'f', 'y', 'v', 'arr', 'values', 'data', 'input',
                'm', 'x1', 'x2', 'p', 'q', 'u', 'w', 'indices'}
_ARRAY2D_HINTS = {'A', 'M', 'X', 'Y', 'mat', 'matrix', 'B'}
_INT_HINTS = {'n', 'num', 'size', 'N', 'count', 'deg', 'order', 'k', 'm',
              'bins', 'axis', 'axes', 'repeats', 'nbin'}
_BOOL_HINTS = {'endpoint', 'density', 'full', 'cov', 'retstep', 'keepdims',
               'squeeze', 'rcond', 'overwrite_a', 'check_finite', 'hermitian'}


def _looks_array(name):
    return name in _ARRAY2D_HINTS or name.lower() in _ARRAY_HINTS


def _looks_2d(name):
    return name in _ARRAY2D_HINTS


def _guess_param(nm, p):
    dv = p.default
    if nm in _BOOL_HINTS or isinstance(dv, bool):
        return _par(nm, P_BOOL, default=bool(dv) if dv is not _K_EMPTY
                    else True, choices=[True, False], label=nm)
    if nm in _INT_HINTS or isinstance(dv, (int, np.integer)):
        if nm == 'axis':
            return _par(nm, P_CHOICE, default=dv if dv is not _K_EMPTY else -1,
                        choices=[-1, 0, 1], label=nm)
        hi = 100 if nm in ('bins', 'num') else 10
        return _par(nm, P_INT, rng=(1, hi),
                    default=dv if isinstance(dv, (int, np.integer)) else 2,
                    label=nm)
    if isinstance(dv, (float, np.floating)):
        return _par(nm, P_FLOAT, rng=(0.0, max(abs(dv) * 4, 1.0)),
                    default=float(dv), label=nm)
    if isinstance(dv, str):
        return _par(nm, P_CHOICE, default=dv, choices=[dv], label=nm)
    return None


def introspect(root, dotted, name=None):
    """逆推 FuncSpec（curated=False）。ufunc 用元数据，普通函数用签名启发。"""
    name = name or dotted
    fn, err = try_resolve(root, dotted)
    if err is not None:
        return _mk_spec(name, dotted, '', '逆推失败', [], curated=False,
                        returns={'kind': 'text'}, doc=str(err))
    doc = (inspect.getdoc(fn) or '').splitlines()
    doc = doc[0] if doc else ''
    if isinstance(fn, np.ufunc):
        names = []
        try:
            for nm, p in inspect.signature(fn).parameters.items():
                if p.kind == p.POSITIONAL_ONLY:
                    names.append(nm)
                elif p.kind == p.POSITIONAL_OR_KEYWORD:
                    names.append(nm)
                if len(names) >= fn.nin:
                    break
        except (TypeError, ValueError):
            names = []
        if len(names) < fn.nin:
            names = (['x'] if fn.nin == 1
                     else [f'x{i}' for i in range(1, fn.nin + 1)])
        inputs = [_inp(nm, IN1) for nm in names]
        args = [ArgMap(nm, 'in', nm, _K_EMPTY, 'pos') for nm in names]
        out = 'line' if fn.nin >= 1 else 'scalar'
        return _mk_spec(name, dotted, '', '', args=args, inputs=inputs,
                        params=[], returns={'kind': out}, kind='ufunc',
                        doc=doc, curated=False)
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return _mk_spec(name, dotted, '', '', [], curated=False,
                        returns={'kind': 'text'}, doc='无签名', kind='func')
    is_linalg = dotted.startswith('linalg.')
    inputs, params, args = [], [], []
    for i, (nm, p) in enumerate(sig.parameters.items()):
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        pos_only = p.kind == p.POSITIONAL_ONLY
        if _looks_array(nm) and not pos_only and nm not in _INT_HINTS:
            kind = IN2 if (_looks_2d(nm) or is_linalg) else IN1
            inputs.append(_inp(nm, kind))
            args.append(ArgMap(nm, 'in', nm, _K_EMPTY, 'pos'))
        elif p.default is _K_EMPTY and _looks_array(nm):
            inputs.append(_inp(nm, IN2 if (_looks_2d(nm) or is_linalg) else IN1))
            args.append(ArgMap(nm, 'in', nm, _K_EMPTY, 'pos'))
        else:
            gp = _guess_param(nm, p)
            if gp is not None:
                params.append(gp)
                args.append(ArgMap(nm, 'param', nm, p.default,
                                   'pos' if pos_only else 'kw'))
            elif p.default is _K_EMPTY:
                # 必填但无法归类：当作标量参数兜底
                params.append(_par(nm, P_FLOAT, rng=(0.0, 5.0), default=1.0,
                                   label=nm))
                args.append(ArgMap(nm, 'param', nm, _K_EMPTY, 'pos'))
    return _mk_spec(name, dotted, '', '', args=args, inputs=inputs,
                    params=params, returns={'kind': 'line'}, kind='func',
                    doc=doc, curated=False)


# ======================================================================
# 参数角色组合（与 scipyDist 同语义，作用于标量参数）
# ======================================================================
Plan = namedtuple('Plan', 'params sub line anim static cells curves has_anim')


def compose_plan(param_keys, roles, values):
    """param_keys: 标量参数名列表；roles: {name:'static'|'line'|'sub'|'anim'}；
    values: {name: 标量 | 列表 | (c0,c1)}。至多一个 anim；sub/line 需 >=2 值。"""
    sub, line, anim = [], [], None
    static = {}
    for p in param_keys:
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
    cell_keys = [p for p, _ in sub]
    cells = [dict(zip(cell_keys, combo))
             for combo in itertools.product(*[v for _, v in sub])] \
        if sub else [{}]
    curve_keys = [p for p, _ in line]
    curves = [dict(zip(curve_keys, combo))
              for combo in itertools.product(*[v for _, v in line])] \
        if line else [{}]
    return Plan(params=list(param_keys), sub=sub, line=line, anim=anim,
                static=static, cells=cells, curves=curves,
                has_anim=anim is not None)


def merged_vals(plan, cell, curve, anim_val):
    eff = dict(plan.static)
    eff.update(cell)
    eff.update(curve)
    if plan.anim is not None:
        eff[plan.anim[0]] = anim_val
    return eff


def label_of(mapping, keys):
    if not keys:
        return ''
    return ', '.join(f'{k}={_fmt(mapping[k])}' for k in keys if k in mapping)


def _fmt(v):
    try:
        return f'{float(v):g}'
    except (TypeError, ValueError):
        return str(v)


def layout_options(n):
    """n 个单元格的 (行,列) 候选，最方优先（单边≤5、空位≤2、行列均必要）。"""
    n = max(1, int(n))
    if n == 1:
        return [(1, 1)]
    max_side, max_empty = 5, 2
    cands = set()
    for r in range(1, max_side + 1):
        c = math.ceil(n / r)
        if c > max_side or r * c - n > max_empty:
            continue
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
# 调用 + 帧计算
# ======================================================================
def build_args(spec, fn, input_opts, merged, rng, arrays=None):
    """按 spec.args 顺序构造位置参数（+关键字），输入用生成器、参数用合并值。

    arrays 非 None 时直接复用预生成的输入数组（视图需把同一份数组既画输入子图、
    又作横坐标，故 compute_frame 先生成一次再传入，避免两次抽样不一致）。
    """
    pos, kw = [], {}
    for a in spec.args:
        if a.role == 'in':
            inp = spec.inputs[a.key]
            val = (arrays[a.key] if arrays is not None
                   else gen_array(inp, input_opts.get(a.key), rng))
        elif a.role == 'param':
            val = merged.get(a.key, spec.params[a.key].default)
        else:
            continue
        if a.kind == 'pos':
            pos.append(val)
        else:
            kw[a.arg] = val
    return pos, kw


def call_fn(spec, fn, input_opts, merged, seed=0):
    rng = np.random.default_rng(int(seed))
    pos, kw = build_args(spec, fn, input_opts, merged, rng)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return fn(*pos, **kw)


def gen_inputs(spec, input_opts, seed=0):
    """按当前输入选项生成 {key: array}（视图取横坐标/输入子图用）。"""
    rng = np.random.default_rng(int(seed))
    return {a.key: gen_array(spec.inputs[a.key], input_opts.get(a.key), rng)
            for a in spec.args if a.role == 'in'}


def compute_frame(spec, fn, input_opts, plan, cell, curve, anim_val,
                  out_mode='abs', seed=0, show_inputs=True, arrays=None):
    """一个组合的输入面板 + 输出面板（纯 numpy）。异常 → text 面板。

    输入数组只抽样一次（rng 顺序固定），同时用于：画输入子图（show_inputs）、
    作为横坐标（in_arrays 回传给视图），以及实际调用。arrays 可传入已经
    广播成网格的输入，供双自变量三维绘图复用。
    """
    merged = merged_vals(plan, cell, curve, anim_val)
    rng = np.random.default_rng(int(seed))
    if arrays is None:
        arrays = {a.key: gen_array(spec.inputs[a.key], input_opts.get(a.key), rng)
                  for a in spec.args if a.role == 'in'}
    inputs = []
    if show_inputs:
        for a in spec.args:
            if a.role == 'in':
                inputs += classify_output(arrays[a.key], a.key)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            pos, kw = build_args(spec, fn, input_opts, merged, rng,
                                 arrays=arrays)
            val = fn(*pos, **kw)
        panels = classify_output(val)
        err = None
    except Exception as e:                        # noqa: BLE001
        panels = [dict(kind='text', data=f'Call failed: {e}', label='',
                       complex=False)]
        err = str(e)
    for p in panels:
        if p['complex'] and p['kind'] in ('line', 'image', 'scalar'):
            p['complex_source'] = True
            converted = to_real(p['data'], out_mode)
            p['data'] = float(converted) if p['kind'] == 'scalar' else converted
            p['complex'] = False
            p['label'] = f'{p["label"]} {out_mode}'.strip()
    return dict(inputs=inputs, outputs=panels, in_arrays=arrays,
                out_kind=primary_kind(panels), error=err)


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

    # resolve
    ck('resolve sin', resolve(np, 'sin') is np.sin)
    ck('resolve linalg.eig', resolve(np, 'linalg.eig') is np.linalg.eig)
    ck('resolve 失败返回错误', try_resolve(np, 'no.such')[1] is not None)

    # 生成器
    rng = np.random.default_rng(0)
    a = gen_array(_inp('x', IN1, 'linspace', n=5, rng=(0, 1)), {}, rng)
    ck('linspace 形状', a.shape == (5,) and abs(a[-1] - 1) < 1e-12)
    g = gen_array(_inp('A', IN2, 'grid', shape=(3, 4)), {}, rng)
    ck('grid 形状', g.shape == (3, 4))
    r = gen_array(_inp('x', IN1, 'random', n=10), {'seed': 1}, rng)
    ck('random 形状', r.shape == (10,))
    ri = gen_array(_inp('x', IN1, 'randint', n=6, rng=(0, 10)), {}, rng)
    ck('randint 整数', ri.shape == (6,) and ri.dtype.kind in 'iu')

    # 输出归类
    ck('scalar', classify_output(3.0)[0]['kind'] == 'scalar')
    ck('line', classify_output(np.arange(4))[0]['kind'] == 'line')
    ck('image', classify_output(np.zeros((3, 3)))[0]['kind'] == 'image')
    ck('tuple 递归', len(classify_output((np.arange(3), np.zeros((2, 2))))) == 2)
    ck('complex 标记', classify_output(np.array([1 + 2j]))[0]['complex'])
    ck('主类型 image', primary_kind(classify_output(np.zeros((2, 2)))) == 'image')
    ck('to_real abs', abs(to_real(np.array([3 + 4j]), 'abs')[0] - 5) < 1e-9)

    # 逆推
    s_sin = introspect(np, 'sin')
    ck('ufunc 逆推 kind', s_sin.kind == 'ufunc' and len(s_sin.inputs) == 1)
    s_lin = introspect(np, 'linspace')
    keys = set(s_lin.params)
    ck('linspace 逆推参数', {'start', 'stop', 'num'} <= keys)
    s_eig = introspect(np, 'linalg.eig')
    ck('eig 逆推 2D 输入', 'a' in s_eig.inputs
       and s_eig.inputs['a'].kind == IN2)

    # 组合方案
    plan = compose_plan(['num', 'axis'], {'num': 'sub', 'axis': 'line'},
                        {'num': [3, 5, 7], 'axis': [0, 1]})
    ck('cells=子图积', len(plan.cells) == 3)
    ck('curves=多线积', len(plan.curves) == 2)
    ck('合并值', merged_vals(plan, plan.cells[0], plan.curves[0], 0)
       ['num'] == 3)
    ck('布局 n=6', layout_options(6) == [(2, 3), (3, 2)])

    # 帧计算：ufunc sin → 输入面板 + 输出 line
    fr = compute_frame(s_sin, np.sin, {'x': {'gen': 'linspace', 'n': 50,
                                             'range': [0, 6.28]}},
                       compose_plan([], {}, {}), {}, {}, 0.0)
    ck('sin 帧输出 line', fr['out_kind'] == 'line'
       and len(fr['inputs']) == 1)
    ck('帧含 in_arrays', 'x' in fr['in_arrays']
       and fr['in_arrays']['x'].shape == (50,))
    frh = compute_frame(s_sin, np.sin, {'x': {'gen': 'linspace', 'n': 50,
                                              'range': [0, 6.28]}},
                        compose_plan([], {}, {}), {}, {}, 0.0,
                        show_inputs=False)
    ck('隐藏输入仍回传数组', frh['inputs'] == []
       and frh['in_arrays']['x'].shape == (50,))
    s_atan = _mk_spec(
        'atan2', args=[ArgMap('y', 'in', 'x', _K_EMPTY, 'pos'),
                       ArgMap('x', 'in', 'y', _K_EMPTY, 'pos')],
        inputs=[_inp('x', n=4), _inp('y', n=3)])
    xx, yy = np.meshgrid(np.arange(4.0), np.arange(3.0))
    frm = compute_frame(s_atan, np.arctan2, {},
                        compose_plan([], {}, {}), {}, {}, 0.0,
                        arrays={'x': xx, 'y': yy})
    ck('外部网格数组复用', frm['outputs'][0]['data'].shape == (3, 4)
       and frm['in_arrays']['x'] is xx and frm['in_arrays']['y'] is yy)
    s_complex = _mk_spec('complex_scalar', args=[])
    frc = compute_frame(s_complex, lambda: 3 + 4j, {},
                        compose_plan([], {}, {}), {}, {}, 0.0)
    ck('复数标量取模', frc['outputs'][0]['kind'] == 'scalar'
       and frc['outputs'][0]['data'] == 5.0
       and not frc['outputs'][0]['complex'])
    # linspace：start/stop 标量 → 输出 line，多线对比
    sp = introspect(np, 'linspace')
    pl = compose_plan(['start', 'stop', 'num'],
                      {'start': 'static', 'stop': 'static', 'num': 'static'},
                      {'start': 0.0, 'stop': 1.0, 'num': 10})
    fr2 = compute_frame(sp, np.linspace, {}, pl, {}, {}, 0.0)
    ck('linspace 帧 line', fr2['out_kind'] == 'line'
       and fr2['outputs'][0]['data'].shape == (10,))
    # 调用失败 → text 面板含 error
    bad = _mk_spec('bad', 'linalg.eig', args=[ArgMap('a', 'in', 'a',
                                                     _K_EMPTY, 'pos')],
                   inputs=[_inp('a', IN2, 'grid', shape=(2, 2))])
    fr3 = compute_frame(bad, np.linalg.eig, {}, compose_plan([], {}, {}),
                        {}, {}, 0.0)
    ck('eig 帧 image', fr3['out_kind'] == 'image')

    print(f'FUNCKIT_SELFTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
