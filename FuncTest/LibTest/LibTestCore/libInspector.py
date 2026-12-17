"""libInspector — 未知库成员发现、签名转换与安全调用核心。

libraryProvider 先导入目标模块，再用 dir() 建立「模块函数 / 类 / 属性」
成员树；选中成员后由 inspect.signature() 生成 funcKit.FuncSpec。类实例方法
和属性会附加构造参数，调用包装器先构造对象再访问成员。本模块不依赖 Tk。
"""
import enum
import functools
import importlib
import importlib.util
import inspect
import pathlib
import pkgutil
import re
import sys
import types
import typing
import warnings
from dataclasses import dataclass, field

import numpy as np

try:
    import funcKit as fk
except ModuleNotFoundError:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]
                           / 'utils' / 'kits'))
    import funcKit as fk

_EMPTY = inspect.Parameter.empty
_DOTS = re.compile(r'<[^>]+>')
_MODULE_NAME = re.compile(r'^[A-Za-z_]\w*$')
_EXCLUDED_SUBMODULES = {'tests', 'test', 'conftest'}
_NON_OBJECT_CALLABLES = (types.FunctionType, types.BuiltinFunctionType,
                         types.MethodType, types.BuiltinMethodType,
                         types.WrapperDescriptorType,
                         types.MethodDescriptorType, types.ClassMethodDescriptorType)
_ARRAY1_HINTS = {
    'x', 'y', 'z', 'a', 'b', 'v', 'u', 't', 'arr', 'array', 'data', 'values',
    'signal', 'samples', 'series', 'points', 'p', 'q', 'x1', 'x2',
}
_ARRAY2_HINTS = {'A', 'M', 'X', 'Y', 'B', 'mat', 'matrix', 'img', 'image'}
_INT_HINTS = {'n', 'num', 'size', 'count', 'order', 'k', 'm', 'bins', 'axis',
              'axes', 'repeats', 'nbin', 'seed'}
_BOOL_HINTS = {'keepdims', 'density', 'endpoint', 'full', 'copy', 'inplace',
               'check_finite', 'hermitian', 'overwrite_a'}


@dataclass(frozen=True)
class CtorArg:
    synthetic: str
    actual: str
    kind: object
    default: object


@dataclass
class MemberRecord:
    key: str
    name: str
    main: str
    sub: str
    kind: str
    target: object
    dotted: str
    class_name: str = ''
    owner_class: object = None
    ctor: tuple = ()
    doc: str = ''
    raw: bool = False
    context_key: str = ''
    visual: bool = True


@dataclass
class ObjectRecord:
    key: str
    label: str
    code_expr: str
    obj: object
    origin_key: str
    depth: int
    seq: int


MAX_CHAIN_DEPTH = 3
MAX_OBJECTS = 8
_CONTEXT_NOISE = {
    'add', 'append', 'clear', 'copy', 'discard', 'extend', 'insert', 'pop',
    'remove', 'update', 'setdefault', 'sort', 'reverse', 'close', 'write',
    'read', 'seek', 'flush', 'release', 'acquire', 'join', 'start',
}
_CONTEXT_VISUAL = {
    'mean', 'sum', 'std', 'var', 'min', 'max', 'prod', 'cumsum', 'cumprod',
    'dot', 'reshape', 'ravel', 'flatten', 'transpose', 'real', 'imag', 'conj',
    'astype', 'clip', 'round', 'argsort', 'nonzero', 'diagonal', 'trace',
    'tolist', 'item', 'squeeze', 'swapaxes', 'argmin', 'argmax', 'cumsum',
    'ptp', 'sample', 'evaluate', 'predict', 'transform', 'score', 'value',
}


def _clean_doc(obj):
    doc = inspect.getdoc(obj) or ''
    lines = [line.strip() for line in doc.splitlines() if line.strip()]
    for line in lines:
        text = _DOTS.sub('', line).strip()
        if text and not set(text) <= set('=-~_'):
            return text
    return ''


def _safe_getattr(obj, name, default=None):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return getattr(obj, name)
    except Exception:                              # noqa: BLE001
        return default


def _resolve_union(annotation):
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(annotation) if a is not type(None)]
        if len(args) == 1:
            return args[0]
    if origin is typing.Annotated:
        args = typing.get_args(annotation)
        if args:
            return args[0]
    return annotation


def _literal_choices(annotation):
    annotation = _resolve_union(annotation)
    if typing.get_origin(annotation) is typing.Literal:
        return list(typing.get_args(annotation))
    if inspect.isclass(annotation) and issubclass(annotation, enum.Enum):
        return list(annotation)
    return None


def _annotation_text(annotation):
    return '' if annotation is _EMPTY else str(annotation).lower()


def _array_kind(annotation, default, name, guess_arrays):
    annotation = _resolve_union(annotation)
    text = _annotation_text(annotation)
    array_annotated = (
        annotation is np.ndarray
        or text in {'ndarray', 'numpy.ndarray', 'numpy.typing.ndarray',
                    'numpy.typing.arraylike', 'arraylike'}
        or 'ndarray' in text or 'arraylike' in text
    )
    if isinstance(default, np.ndarray):
        return fk.IN2 if default.ndim >= 2 else fk.IN1
    if not array_annotated and not guess_arrays:
        return None
    if not array_annotated and name not in _ARRAY1_HINTS \
            and name not in _ARRAY2_HINTS:
        return None
    return fk.IN2 if name in _ARRAY2_HINTS else fk.IN1


def _array_defaults(default, kind):
    shape = (16, 16)
    n = 100
    span = (-3.0, 3.0)
    if isinstance(default, np.ndarray):
        if default.ndim >= 2:
            shape = tuple(max(1, min(64, int(v))) for v in default.shape[:2])
            n = max(2, min(400, default.size))
        else:
            n = max(2, min(400, default.size)) if default.size else 100
        if np.iscomplexobj(default):
            span = (-3.0, 3.0)
        else:
            finite = np.asarray(default, dtype=float).ravel()
            finite = finite[np.isfinite(finite)]
            if finite.size:
                lo, hi = float(finite.min()), float(finite.max())
                if lo == hi:
                    lo, hi = lo - 1.0, hi + 1.0
                span = (lo, hi)
    return n, span, shape


def _input_spec(name, kind, default):
    n, span, shape = _array_defaults(default, kind)
    return fk.InputSpec(key=name, kind=kind, gen='linspace', n=int(n),
                        range=span, shape=shape, default=None)


def _required_default(name, annotation, inherited):
    annotation = _resolve_union(annotation)
    choices = _literal_choices(annotation)
    if choices:
        return choices[0]
    text = _annotation_text(annotation)
    if annotation is bool or text == 'bool':
        return False
    if annotation is int or text == 'int':
        return 1
    if annotation in (float, complex, np.number) \
            or text in {'float', 'complex', 'number'}:
        return 1.0
    if annotation is str or text == 'str':
        return ''
    if annotation in (list, tuple, set, dict) \
            or text in {'list', 'tuple', 'set', 'dict'}:
        return [] if annotation in (list, tuple) else {}
    if name in _BOOL_HINTS:
        return False
    if name in _INT_HINTS:
        return 2
    if inherited is not _EMPTY:
        return inherited
    return 1.0


def _param_spec(name, parameter, allow_arrays=True, guess_arrays=False,
                key=None):
    key = key or name
    annotation = _resolve_union(parameter.annotation)
    default = parameter.default
    if allow_arrays:
        kind = _array_kind(annotation, default, name, guess_arrays)
        if kind:
            return 'in', _input_spec(name, kind, default)
    choices = _literal_choices(annotation)
    if choices is not None:
        if default is not _EMPTY and default not in choices:
            choices = [default, *choices]
        value = default if default is not _EMPTY else choices[0]
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_CHOICE, range=None, default=value,
            choices=choices, label=name)
    text = _annotation_text(annotation)
    if annotation is bool or text == 'bool' \
            or (default is not _EMPTY and isinstance(default, bool)):
        value = default if isinstance(default, bool) else _required_default(
            name, annotation, default)
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_BOOL, range=None, default=bool(value),
            choices=[True, False], label=name)
    if annotation is int or text == 'int' \
            or (default is not _EMPTY and isinstance(default, int)
                and not isinstance(default, bool)):
        value = default if isinstance(default, int) \
            and not isinstance(default, bool) else _required_default(
                name, annotation, default)
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_INT, range=(0, 100), default=int(value),
            choices=None, label=name)
    if annotation in (float, complex, np.number) \
            or text in {'float', 'complex', 'np.float64', 'np.floating'} \
            or (default is not _EMPTY and isinstance(
                default, (float, np.floating))):
        value = default if isinstance(default, (float, np.floating)) \
            else _required_default(name, annotation, default)
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_FLOAT, range=(0.0, max(abs(float(value)) * 4, 1.0)),
            default=float(value), choices=None, label=name)
    if default is not _EMPTY and isinstance(default, (tuple, list, dict, set)):
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_LITERAL, range=None, default=default,
            choices=None, label=name)
    if annotation is str or text == 'str' \
            or (default is not _EMPTY and isinstance(default, str)):
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_TEXT, range=None,
            default=default if default is not _EMPTY else '',
            choices=None, label=name)
    if default is None:
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_TEXT, range=None, default=None,
            choices=None, label=name)
    if annotation is _EMPTY and name in _BOOL_HINTS:
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_BOOL, range=None, default=False,
            choices=[True, False], label=name)
    if annotation is _EMPTY and name in _INT_HINTS:
        return 'param', fk.ParamSpec(
            key=key, type=fk.P_INT, range=(0, 100),
            default=int(_required_default(name, annotation, default)),
            choices=None, label=name)
    return 'param', fk.ParamSpec(
        key=key, type=fk.P_FLOAT, range=(0.0, 10.0),
        default=float(_required_default(name, annotation, default)),
        choices=None, label=name)


def _signature_params(signature, allow_arrays=True, guess_arrays=False,
                      prefix='', skip_first=False):
    args, inputs, params, notes = [], {}, {}, []
    skip = skip_first
    for index, (name, parameter) in enumerate(signature.parameters.items()):
        if parameter.kind in (parameter.VAR_POSITIONAL,
                              parameter.VAR_KEYWORD):
            notes.append(f'*{name}' if parameter.kind ==
                         parameter.VAR_POSITIONAL else f'**{name}')
            continue
        if skip:
            skip = False
            if name in ('self', 'cls'):
                continue
        key = f'{prefix}{name}'
        role, spec = _param_spec(name, parameter, allow_arrays,
                                 guess_arrays, key=key)
        if role == 'in':
            inputs[key] = spec
            args.append(fk.ArgMap(arg=name, role='in', key=key,
                                  default=parameter.default,
                                  kind='pos' if parameter.kind ==
                                  parameter.POSITIONAL_ONLY else 'kw'))
        else:
            params[key] = spec
            if prefix:
                argument, kind = f'_init_{index}', 'kw'
            else:
                argument = name
                kind = 'pos' if parameter.kind == \
                    parameter.POSITIONAL_ONLY else 'kw'
            args.append(fk.ArgMap(arg=argument, role='param', key=key,
                                  default=parameter.default, kind=kind))
    return args, inputs, params, notes


def _safe_signature(obj):
    try:
        return inspect.signature(obj), None
    except (TypeError, ValueError) as exc:
        return None, str(exc)


def _return_panels(obj, kind, annotation=_EMPTY):
    if annotation is _EMPTY:
        signature, _ = _safe_signature(obj)
        annotation = signature.return_annotation if signature else _EMPTY
    annotation = _resolve_union(annotation)
    origin = typing.get_origin(annotation)
    if origin in (tuple, typing.Tuple):
        items = typing.get_args(annotation)
        if items and items[-1] is not Ellipsis:
            panels = [_return_panel(item) for item in items]
            return panels
    return [_return_panel(annotation, kind)]


def _return_panel(annotation, kind='line'):
    annotation = _resolve_union(annotation)
    text = _annotation_text(annotation)
    if annotation is None or annotation is type(None) \
            or text in {'none', 'nonetype', 'none type'}:
        return {'kind': 'text', 'data': None, 'label': '', 'complex': False}
    if annotation in (int, float, complex, bool, np.number) \
            or text in {'int', 'float', 'complex', 'bool'}:
        return {'kind': 'scalar', 'data': None, 'label': '',
                'complex': annotation is complex or text == 'complex'}
    if annotation is str or text == 'str':
        return {'kind': 'text', 'data': None, 'label': '', 'complex': False}
    if kind in ('property', 'attribute', 'class'):
        return {'kind': 'text', 'data': None, 'label': '', 'complex': False}
    return {'kind': 'line', 'data': None, 'label': '', 'complex': False}


def _value_panels(value):
    if isinstance(value, np.ndarray):
        if value.ndim == 0:
            kind = 'scalar'
        elif value.ndim == 2:
            kind = 'image'
        else:
            kind = 'line'
        return [{'kind': kind, 'data': None, 'label': '',
                 'complex': np.iscomplexobj(value)}]
    if isinstance(value, (bool, int, float, np.number)):
        return [{'kind': 'scalar', 'data': None, 'label': '',
                 'complex': isinstance(value, (complex, np.complexfloating))}]
    if isinstance(value, complex):
        return [{'kind': 'scalar', 'data': None, 'label': '', 'complex': True}]
    return [{'kind': 'text', 'data': None, 'label': '', 'complex': False}]


def _code_repr(value, depth=0):
    if isinstance(value, np.ndarray):
        if value.size <= 24:
            return f'np.array({value.tolist()!r})'
        return f'np.zeros({tuple(int(v) for v in value.shape)!r})'
    if isinstance(value, (list, tuple)) and depth < 2 and len(value) <= 8:
        body = ', '.join(_code_repr(item, depth + 1) for item in value)
        if isinstance(value, tuple):
            return f'({body}{"," if len(value) == 1 else ""})'
        return f'[{body}]'
    if isinstance(value, dict) and depth < 2 and len(value) <= 8:
        body = ', '.join(f'{_code_repr(k, depth + 1)}: '
                         f'{_code_repr(v, depth + 1)}'
                         for k, v in value.items())
        return '{' + body + '}'
    if isinstance(value, str):
        text = value if len(value) <= 80 else value[:77] + '...'
        return repr(text)
    if value is None or isinstance(value, (bool, int, float, complex)):
        return repr(value)
    if isinstance(value, np.generic):
        return repr(value.item())
    return repr(value)[:80]


def _code_call(args, kwargs):
    parts = [_code_repr(value) for value in args]
    parts += [f'{key}={_code_repr(value)}' for key, value in kwargs.items()]
    return ', '.join(parts)


def _visual_value(value):
    return isinstance(value, (bool, int, float, complex, str, np.ndarray,
                              np.number, list, tuple))


def _visual_callable(name, fn):
    if name in _CONTEXT_VISUAL:
        return True
    if name in _CONTEXT_NOISE:
        return False
    try:
        signature = inspect.signature(fn)
    except (TypeError, ValueError):
        return True
    annotation = _resolve_union(signature.return_annotation)
    if annotation is _EMPTY:
        return True
    text = _annotation_text(annotation)
    return (annotation is np.ndarray or annotation in (int, float, complex,
                                                       bool, str, np.number)
            or 'ndarray' in text or 'arraylike' in text)


def _vararg_only(signature, skip_first=False):
    """签名缺失或只含 *args/**kwargs 时返回 True（改用原始参数模式）。"""
    if signature is None:
        return True
    values = list(signature.parameters.values())
    if skip_first and values:
        first = values[0]
        if first.name in ('self', 'cls') and first.kind not in (
                first.VAR_POSITIONAL, first.VAR_KEYWORD):
            values = values[1:]
    return bool(values) and all(
        item.kind in (item.VAR_POSITIONAL, item.VAR_KEYWORD)
        for item in values)


def _raw_parts():
    params = {
        'args': fk.ParamSpec(
            key='args', type=fk.P_LITERAL, range=None, default=(),
            choices=None, label='*args（元组/列表字面量）'),
        'kwargs': fk.ParamSpec(
            key='kwargs', type=fk.P_LITERAL, range=None, default={},
            choices=None, label='**kwargs（字典字面量）'),
    }
    args = [fk.ArgMap(arg='args', role='param', key='args',
                      default=(), kind='kw'),
            fk.ArgMap(arg='kwargs', role='param', key='kwargs',
                      default={}, kind='kw')]
    return args, params


def _expand_raw(kwargs):
    """从关键字实参中取出 args/kwargs 字面量并展开。"""
    pos = kwargs.pop('args', ())
    extra = kwargs.pop('kwargs', {})
    if not isinstance(pos, (tuple, list)):
        pos = (pos,)
    if not isinstance(extra, dict):
        extra = {}
    return tuple(pos), extra


def _record_raw(record):
    signature, _ = _safe_signature(record.target)
    return _vararg_only(signature,
                        skip_first=record.kind == 'instance_method')


def _drillable_value(value):
    if value is None or isinstance(value, (bool, int, float, complex, str,
                                           bytes, bytearray, list, tuple,
                                           dict, set, frozenset, range)):
        return False
    if isinstance(value, np.generic):
        return False
    if inspect.ismodule(value) or inspect.isclass(value):
        return False
    if isinstance(value, np.ndarray):
        return True
    if isinstance(value, _NON_OBJECT_CALLABLES):
        return False
    return hasattr(value, '__dict__') or bool(
        getattr(type(value), '__slots__', ()))


def _ctor_meta(cls):
    signature, _ = _safe_signature(cls)
    if signature is None:
        return ()
    meta = []
    for index, (name, parameter) in enumerate(signature.parameters.items()):
        if parameter.kind in (parameter.VAR_POSITIONAL,
                              parameter.VAR_KEYWORD):
            continue
        if index == 0 and name in ('self', 'cls'):
            continue
        meta.append(CtorArg(synthetic=f'_init_{index}', actual=name,
                            kind=parameter.kind,
                            default=parameter.default))
    return tuple(meta)


def _construct(cls, ctor, values):
    pos, kw = [], {}
    for item in ctor:
        value = values.get(item.synthetic, _EMPTY)
        if value is _EMPTY:
            value = item.default if item.default is not _EMPTY else None
        if item.kind == inspect.Parameter.KEYWORD_ONLY:
            kw[item.actual] = value
        else:
            pos.append(value)
    return cls(*pos, **kw)


def _normalize_file_target(target):
    path = pathlib.Path(target).expanduser()
    if path.suffix.lower() == '.py' or path.is_file():
        if not path.is_file():
            raise FileNotFoundError(f'找不到 Python 文件：{target}')
        return path.resolve()
    return None


def import_library(target):
    """按模块名或 .py 路径导入，返回 (模块, 源路径或 None)。"""
    target = str(target).strip()
    if not target:
        raise ValueError('请输入库名或 Python 文件路径')
    path = _normalize_file_target(target)
    if path is None:
        return importlib.import_module(target), None
    module_name = f'_libtest_{path.stem}'
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'无法为 {path} 创建导入规格')
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module, path


def module_available(target):
    """不执行模块，仅判断能否定位到导入规格。"""
    target = str(target).strip()
    if not target:
        return False
    try:
        return importlib.util.find_spec(target) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def list_submodules(target):
    """按包路径列出公开子模块名；不导入父包，非包返回空。"""
    target = str(target).strip()
    if not target:
        return []
    try:
        spec = importlib.util.find_spec(target)
    except (ImportError, ValueError, AttributeError):
        return []
    if spec is None or not spec.submodule_search_locations:
        return []
    locations = list(spec.submodule_search_locations)
    names = set()
    for info in pkgutil.iter_modules(locations):
        name = info.name
        if name.startswith('_') or name in _EXCLUDED_SUBMODULES:
            continue
        names.add(name)
    return sorted(names, key=str.casefold)


def list_installed_libraries():
    """列出当前环境可导入的顶层库（标准库与已安装包）。"""
    names = set(sys.stdlib_module_names)
    for info in pkgutil.iter_modules():
        names.add(info.name)
    return sorted((name for name in names
                   if _MODULE_NAME.match(name)
                   and not name.startswith('_') and name != 'test'),
                  key=str.casefold)


class LibraryProvider:
    """testViewKit 所需的动态 provider：catalog / spec / resolve_fn。"""

    def __init__(self):
        self.__name__ = '未导入'
        self.__file__ = None
        self.SCRIPT_INFO = {'label': '未知库'}
        self.module = None
        self.target = ''
        self.source_path = None
        self.show_private = False
        self.show_attrs = False
        self.guess_arrays = False
        self._records = {}
        self._specs = {}
        self._notes = {}
        self._catalog = ()
        self._module_stem = ''
        self.capture_enabled = True
        self._pending = None
        self._objects = {}
        self._context_records = {}
        self._obj_seq = 0

    def load_target(self, target, show_private=False, show_attrs=False,
                    guess_arrays=False):
        module, path = import_library(target)
        self.load_module(module, target=str(target).strip(), source_path=path,
                         show_private=show_private, show_attrs=show_attrs,
                         guess_arrays=guess_arrays)
        return self

    def load_module(self, module, target=None, source_path=None,
                    show_private=False, show_attrs=False,
                    guess_arrays=False):
        self.module = module
        self.__name__ = getattr(module, '__name__', target or 'library')
        self.__file__ = source_path or getattr(module, '__file__', None)
        self.target = target or self.__name__
        self.source_path = source_path
        self.show_private = bool(show_private)
        self.show_attrs = bool(show_attrs)
        self.guess_arrays = bool(guess_arrays)
        self.SCRIPT_INFO = {'label': self.target}
        self._module_stem = pathlib.Path(
            str(self.__file__)).stem if self.__file__ else 'lib'
        self._records = {}
        self._specs = {}
        self._notes = {}
        self._pending = None
        self._objects = {}
        self._context_records = {}
        self._obj_seq = 0
        self._scan()
        return self

    def _scan(self):
        module = self.module
        functions, classes, attributes = [], [], []
        for name in sorted(dir(module), key=str.casefold):
            if not self.show_private and name.startswith('_'):
                continue
            value = _safe_getattr(module, name, _EMPTY)
            if value is _EMPTY or inspect.ismodule(value):
                continue
            if inspect.isclass(value):
                classes.append((name, value))
            elif callable(value):
                functions.append((name, value))
            elif self.show_attrs:
                attributes.append((name, value))
        records = {}
        if functions:
            keys = []
            for name, value in functions:
                kind = 'ufunc' if isinstance(value, np.ufunc) else 'function'
                records[name] = MemberRecord(
                    key=name, name=name, main='模块函数', sub='全部函数',
                    kind=kind, target=value, dotted=name,
                    doc=_clean_doc(value))
                keys.append(name)
            self._records_append(records, keys)
        for name, value in classes:
            self._scan_class(name, value, records)
        if attributes:
            keys = []
            for name, value in attributes:
                records[name] = MemberRecord(
                    key=name, name=name, main='模块属性', sub='全部属性',
                    kind='attribute', target=value, dotted=name)
                keys.append(name)
            self._records_append(records, keys)
        self._records = records
        self._specs = {}
        self._notes = {}
        self._catalog = self._build_catalog()

    def _records_append(self, records, keys):
        # 成员先登记；catalog 在全部记录完成后统一生成。
        return records, keys

    def _scan_class(self, name, cls, records):
        class_label = getattr(cls, '__name__', name)
        main = f'类 · {class_label}'
        ctor = _ctor_meta(cls)
        ctor_keys = []
        ctor_key = f'{name}()'
        records[ctor_key] = MemberRecord(
            key=ctor_key, name=ctor_key, main=main, sub='构造/实例化',
            kind='class', target=cls, dotted=ctor_key,
            class_name=name, owner_class=cls, ctor=ctor,
            doc=_clean_doc(cls))
        ctor_keys.append(ctor_key)
        groups = {'类/静态方法': [], '实例方法': [], '属性': []}
        for member in sorted(dir(cls), key=str.casefold):
            if not self.show_private and member.startswith('_'):
                continue
            if member in ('__class__',):
                continue
            raw = _safe_getattr(cls, member, _EMPTY)
            if raw is _EMPTY:
                continue
            static = inspect.getattr_static(cls, member, _EMPTY)
            key = f'{name}.{member}'
            if isinstance(static, property):
                records[key] = MemberRecord(
                    key=key, name=member, main=main, sub='属性',
                    kind='property', target=static,
                    dotted=f'{class_label}.{member}',
                    class_name=name, owner_class=cls, ctor=ctor,
                    doc=_clean_doc(static.fget))
                groups['属性'].append(key)
                continue
            if callable(raw):
                if isinstance(static, (staticmethod, classmethod)):
                    group, kind = '类/静态方法', (
                        'classmethod' if isinstance(static, classmethod)
                        else 'staticmethod')
                else:
                    group, kind = '实例方法', 'instance_method'
                records[key] = MemberRecord(
                    key=key, name=member, main=main, sub=group, kind=kind,
                    target=raw, dotted=f'{class_label}.{member}',
                    class_name=name, owner_class=cls,
                    ctor=() if group == '类/静态方法' else ctor,
                    doc=_clean_doc(raw))
                groups[group].append(key)
            elif self.show_attrs:
                records[key] = MemberRecord(
                    key=key, name=member, main=main, sub='属性',
                    kind='class_attribute', target=raw,
                    dotted=f'{class_label}.{member}',
                    class_name=name, owner_class=cls, ctor=(),
                    doc='')
                groups['属性'].append(key)
        self._class_groups = getattr(self, '_class_groups', {})
        self._class_groups[main] = (ctor_keys, groups)

    def _build_catalog(self):
        order = ('模块函数', '模块属性')
        main_map = {}
        for record in self._records.values():
            main_map.setdefault(record.main, {}).setdefault(
                record.sub, []).append(record.key)
        catalog = []
        for main in order:
            if main not in main_map:
                continue
            pairs = [(sub, sorted(keys, key=str.casefold))
                     for sub, keys in main_map[main].items()]
            catalog.append((main, pairs))
        class_mains = [main for main in main_map
                       if main.startswith('类 · ')]
        for main in sorted(class_mains, key=str.casefold):
            pairs = [(sub, sorted(keys, key=str.casefold))
                     for sub, keys in main_map[main].items()]
            catalog.append((main, pairs))
        return tuple(catalog)

    def catalog(self):
        return self._catalog

    def summary(self):
        if self.module is None:
            return '尚未导入库'
        counts = {'function': 0, 'class': 0, 'attribute': 0}
        mains = set()
        for record in self._records.values():
            if record.kind in ('function', 'ufunc'):
                counts['function'] += 1
            elif record.kind == 'class':
                counts['class'] += 1
            elif record.kind in ('attribute', 'class_attribute'):
                counts['attribute'] += 1
            mains.add(record.main)
        source = str(self.source_path or self.__file__ or self.target)
        return (f'{self.__name__}  ·  {len(mains)} 个范围  ·  '
                f'函数 {counts["function"]} · 类 {counts["class"]} · '
                f'属性 {counts["attribute"]}\n{source}')

    def record(self, key):
        if key not in self._records:
            raise KeyError(f'未知成员：{key}')
        return self._records[key]

    def is_raw(self, key):
        """该成员是否使用 *args/**kwargs 原始参数模式。"""
        record = self.record(key)
        if record.kind not in ('function', 'ufunc', 'class',
                               'instance_method', 'context_method'):
            return False
        return _record_raw(record)

    def spec_note(self, key):
        """签名读取结果的补充说明：原始参数模式或忽略的变参。"""
        self.spec(key)
        return self._notes.get(key, '')

    def spec(self, key):
        if key in self._specs:
            return self._specs[key]
        record = self.record(key)
        args, inputs, params, notes = [], {}, {}, []
        raw = False
        if record.kind in ('property', 'attribute', 'class_attribute',
                           'context_property', 'context_attribute'):
            for index, item in enumerate(record.ctor):
                role, spec = _param_spec(
                    item.actual,
                    inspect.Parameter(item.actual, item.kind,
                                      default=item.default),
                    allow_arrays=False, key=f'init.{item.actual}')
                spec = spec._replace(label=f'构造 {item.actual}')
                params[spec.key] = spec
                args.append(fk.ArgMap(arg=item.synthetic, role='param',
                                      key=spec.key,
                                      default=item.default, kind='kw'))
        else:
            signature, _ = _safe_signature(record.target)
            raw = _vararg_only(
                signature, skip_first=record.kind == 'instance_method')
            if raw:
                args, params = _raw_parts()
                notes.append('无可用签名，启用 *args/**kwargs 原始参数')
            else:
                allow_arrays = record.kind != 'class'
                args, inputs, params, notes = _signature_params(
                    signature, allow_arrays=allow_arrays,
                    guess_arrays=self.guess_arrays,
                    skip_first=record.kind == 'instance_method')
            if record.kind == 'instance_method':
                ctor_args, ctor_inputs, ctor_params, _ = [], {}, {}, []
                for index, item in enumerate(record.ctor):
                    role, spec = _param_spec(
                        item.actual,
                        inspect.Parameter(item.actual, item.kind,
                                          default=item.default),
                        allow_arrays=False, key=f'init.{item.actual}')
                    spec = spec._replace(label=f'构造 {item.actual}')
                    ctor_params[spec.key] = spec
                    ctor_args.append(fk.ArgMap(
                        arg=item.synthetic, role='param', key=spec.key,
                        default=item.default, kind='kw'))
                args = ctor_args + args
                params = {**ctor_params, **params}
        if record.kind in ('context_property', 'context_attribute'):
            value = _safe_getattr(
                self._objects[record.context_key].obj, record.name, _EMPTY) \
                if record.context_key in self._objects else _EMPTY
            panels = _value_panels(None if value is _EMPTY else value)
        else:
            return_target = (record.target.fget
                             if record.kind == 'property' else record.target)
            panels = _return_panels(return_target, record.kind)
        labels = [f'Output {index}' for index in range(len(panels))]
        for panel, label in zip(panels, labels):
            panel['label'] = label
        if not notes:
            note = ''
        elif raw:
            note = f'  （{"；".join(notes)}）'
        else:
            note = f'  （忽略变参：{", ".join(notes)}）'
        self._notes[key] = ('；'.join(notes)) if notes else ''
        spec = fk.FuncSpec(
            name=record.dotted, category=record.main, sub=record.sub,
            dotted=record.dotted, args=args, inputs=inputs, params=params,
            returns={'kind': fk.primary_kind(panels), 'labels': labels},
            kind=record.kind, doc=(record.doc or '') + note, curated=False)
        self._specs[key] = spec
        return spec

    def resolve_fn(self, key):
        record = self.record(key)
        owner = self.code_owner_expr(key)
        if record.kind == 'instance_method':
            ctor = record.ctor
            class_expr = f'lib.{record.class_name}'
            raw = _record_raw(record)

            def invoke(*args, **kwargs):
                values = {item.synthetic: kwargs.pop(item.synthetic,
                                                     item.default)
                          for item in ctor}
                obj = _construct(record.owner_class, ctor, values)
                if raw:
                    call_args, call_kw = _expand_raw(kwargs)
                    call_args = tuple(args) + call_args
                else:
                    call_args, call_kw = args, kwargs
                result = getattr(obj, record.name)(*call_args, **call_kw)
                if self.capture_enabled:
                    ctor_text = _code_call(
                        [values.get(item.synthetic, item.default)
                         for item in ctor
                         if item.kind != inspect.Parameter.KEYWORD_ONLY],
                        {item.actual: values.get(item.synthetic, item.default)
                         for item in ctor
                         if item.kind == inspect.Parameter.KEYWORD_ONLY})
                    expr = (f'{class_expr}({ctor_text})'
                            f'.{record.name}({_code_call(call_args, call_kw)})')
                    self._capture(result, key, expr)
                return result

            invoke.__name__ = record.name
            invoke.__doc__ = record.target.__doc__
            return invoke
        if record.kind in ('property', 'class_attribute'):
            ctor = record.ctor
            class_expr = f'lib.{record.class_name}'

            def read_property(**kwargs):
                values = {item.synthetic: kwargs.pop(item.synthetic,
                                                     item.default)
                          for item in ctor}
                obj = _construct(record.owner_class, ctor, values)
                result = getattr(obj, record.name)
                if self.capture_enabled:
                    ctor_text = _code_call(
                        [values.get(item.synthetic, item.default)
                         for item in ctor
                         if item.kind != inspect.Parameter.KEYWORD_ONLY],
                        {item.actual: values.get(item.synthetic, item.default)
                         for item in ctor
                         if item.kind == inspect.Parameter.KEYWORD_ONLY})
                    self._capture(result, key,
                                  f'{class_expr}({ctor_text}).{record.name}')
                return result

            read_property.__name__ = record.name
            read_property.__doc__ = getattr(record.target, '__doc__', '')
            return read_property
        if record.kind == 'context_method':
            raw = _record_raw(record)

            def invoke_context(*args, **kwargs):
                if raw:
                    call_args, call_kw = _expand_raw(kwargs)
                    call_args = tuple(args) + call_args
                else:
                    call_args, call_kw = args, kwargs
                result = record.target(*call_args, **call_kw)
                if self.capture_enabled:
                    self._capture(result, key,
                                  f'{owner}({_code_call(call_args, call_kw)})')
                return result

            invoke_context.__name__ = record.name
            invoke_context.__doc__ = getattr(record.target, '__doc__', '')
            return invoke_context
        if record.kind in ('context_property', 'context_attribute'):
            obj = self._objects[record.context_key].obj

            def read_context(**_kwargs):
                result = getattr(obj, record.name)
                if self.capture_enabled:
                    self._capture(result, key, owner)
                return result

            read_context.__name__ = record.name
            return read_context
        if record.kind in ('attribute', 'class_attribute'):

            def read_attr(**_kwargs):
                result = record.target
                if self.capture_enabled:
                    self._capture(result, key, owner)
                return result

            return read_attr

        raw = _record_raw(record)

        def invoke_plain(*args, **kwargs):
            if raw:
                call_args, call_kw = _expand_raw(kwargs)
                call_args = tuple(args) + call_args
            else:
                call_args, call_kw = args, kwargs
            result = record.target(*call_args, **call_kw)
            if self.capture_enabled:
                self._capture(result, key,
                              f'{owner}({_code_call(call_args, call_kw)})')
            return result

        try:
            functools.update_wrapper(invoke_plain, record.target)
        except (AttributeError, TypeError):
            invoke_plain.__name__ = record.name
        return invoke_plain

    # ------------------------------------------------------------------
    # 返回值对象上下文
    # ------------------------------------------------------------------
    def _capture(self, result, origin_key, code_expr):
        self._pending = None
        if not _drillable_value(result):
            return
        depth = 1
        base = self._records.get(origin_key)
        if base is not None and base.context_key in self._objects:
            depth = self._objects[base.context_key].depth + 1
        if depth > MAX_CHAIN_DEPTH:
            return
        self._pending = (result, origin_key, code_expr)

    def take_pending(self):
        pending, self._pending = self._pending, None
        return pending

    def add_object(self, obj, origin_key, code_expr):
        if not _drillable_value(obj):
            return None
        depth = 1
        base = self._records.get(origin_key)
        if base is not None and base.context_key in self._objects:
            depth = self._objects[base.context_key].depth + 1
        if depth > MAX_CHAIN_DEPTH:
            return None
        existing = next((key for key, rec in self._objects.items()
                         if rec.code_expr == code_expr), None)
        if existing is not None:
            self._drop_object(existing)
        self._obj_seq += 1
        key = f'@obj{self._obj_seq}'
        origin = self._records.get(origin_key)
        name = origin.name if origin is not None else str(origin_key)
        label = f'{name} → {type(obj).__name__}'
        self._objects[key] = ObjectRecord(
            key=key, label=label, code_expr=code_expr, obj=obj,
            origin_key=origin_key, depth=depth, seq=self._obj_seq)
        self._scan_context(key)
        while len(self._objects) > MAX_OBJECTS:
            oldest = min(self._objects.values(), key=lambda rec: rec.seq)
            self._drop_object(oldest.key)
        return key

    def objects(self):
        return [self._objects[key] for key in sorted(
            self._objects, key=lambda item: self._objects[item].seq)]

    def clear_objects(self):
        self._objects = {}
        self._context_records = {}
        self._pending = None

    def _drop_object(self, key):
        record = self._objects.pop(key, None)
        if record is None:
            return
        for member_key in self._context_records.pop(key, ()):
            self._records.pop(member_key, None)
            self._specs.pop(member_key, None)
            self._notes.pop(member_key, None)
        for other in list(self._objects):
            if self._objects[other].origin_key.startswith(key + '.'):
                self._drop_object(other)

    def _scan_context(self, object_key):
        record = self._objects[object_key]
        obj = record.obj
        keys = set()
        for name in sorted(dir(obj), key=str.casefold):
            if name.startswith('_'):
                continue
            value = _safe_getattr(obj, name, _EMPTY)
            if value is _EMPTY:
                continue
            static = inspect.getattr_static(obj, name, _EMPTY)
            member_key = f'{object_key}.{name}'
            if isinstance(static, property):
                kind = 'context_property'
                target = static
                visual = _visual_value(value)
                doc = _clean_doc(static.fget)
            elif callable(value):
                kind = 'context_method'
                target = value
                visual = _visual_callable(name, value)
                doc = _clean_doc(value)
            else:
                kind = 'context_attribute'
                target = value
                visual = _visual_value(value)
                doc = ''
            self._records[member_key] = MemberRecord(
                key=member_key, name=name, main='对象成员',
                sub='方法' if kind == 'context_method' else '属性',
                kind=kind, target=target,
                dotted=f'{record.label}.{name}', context_key=object_key,
                doc=doc, visual=visual)
            keys.add(member_key)
        self._context_records[object_key] = keys

    def context_catalog(self, object_key, show_all=False):
        tree = {}
        for member_key in sorted(self._context_records.get(object_key, ()),
                                 key=str.casefold):
            record = self._records[member_key]
            if not show_all and not record.visual:
                continue
            tree.setdefault(record.sub, {})[record.name] = {}
        return tree

    def context_key(self, object_key, name):
        member_key = f'{object_key}.{name}'
        return member_key if member_key in self._records else None

    def context_chain(self, key):
        record = self._records.get(key)
        if record is None or not record.context_key:
            return ''
        return record.dotted

    def code_import_lines(self, variable='lib'):
        if self.source_path is not None:
            return [
                'import importlib.util',
                f"_spec = importlib.util.spec_from_file_location('_libtest_target', {str(self.source_path)!r})",
                f'{variable} = importlib.util.module_from_spec(_spec)',
                '_spec.loader.exec_module(' + variable + ')',
            ]
        return [f'import {self.target} as {variable}']

    def code_owner_expr(self, key, variable='lib'):
        record = self.record(key)
        if record.context_key:
            obj = self._objects.get(record.context_key)
            base = obj.code_expr if obj is not None else variable
            return f'{base}.{record.name}'
        if record.kind in ('class',):
            return f'{variable}.{record.class_name}'
        if record.kind in ('function', 'ufunc', 'attribute'):
            return f'{variable}.{record.name}'
        return f'{variable}.{record.class_name}.{record.name}'


def _self_test():
    checks = []

    def check(condition, label):
        assert condition, label
        checks.append(label)

    def scaling(x, gain=2.0, mode='linear'):
        values = np.asarray(x, float) * gain
        return values if mode == 'linear' else values ** 2

    def smooth(x: np.ndarray, scale: float = 1.0):
        return scale * np.asarray(x, float)

    def plain(x):
        return x

    def raw_sum(*args, **kwargs):
        return float(sum(args) + sum(kwargs.values()))

    def mixed(x: np.ndarray, gain: float = 1.0, *rest, **opts):
        return np.asarray(x, float) * gain

    class Box:
        def __init__(self, size=3.0):
            self.size = size

        def area(self, factor=1.0):
            return self.size * self.size * factor

        @classmethod
        def make(cls, size=2.0):
            return cls(size)

        @staticmethod
        def label():
            return 'box'

        @property
        def value(self):
            return self.size

    module = types.ModuleType('demoLib')
    module.__file__ = None
    module.scaling = scaling
    module.smooth = smooth
    module.plain = plain
    module.raw_sum = raw_sum
    module.mixed = mixed
    module.raw_max = max
    module.Box = Box
    module.VALUE = 3.5
    module._hidden = lambda: 1

    provider = LibraryProvider().load_module(module)
    mains = {main for main, _ in provider.catalog()}
    check('模块函数' in mains and '类 · Box' in mains, '目录发现函数与类')
    check(provider.spec('scaling').params['mode'].type == fk.P_TEXT,
          '字符串默认值使用文本参数')
    smooth_spec = provider.spec('smooth')
    check(smooth_spec.inputs['x'].kind == fk.IN1, 'ndarray 注解识别为输入')
    plain_spec = provider.spec('plain')
    check('x' in plain_spec.params, '未开启数组猜测时未知参数按标量')
    frame = fk.compute_frame(
        provider.spec('scaling'), provider.resolve_fn('scaling'), {},
        fk.compose_plan(['gain', 'mode'], {},
                        {'gain': 2.0, 'mode': 'linear'}), {}, {}, 0.0,
        show_inputs=False)
    check(frame['outputs'][0]['kind'] == 'scalar' or
          frame['outputs'][0]['kind'] == 'text', '模块函数可调用')
    class_spec = provider.spec('Box()')
    check(class_spec.kind == 'class', '类构造规格')
    method_spec = provider.spec('Box.area')
    check({'init.size', 'factor'} <= set(method_spec.params),
          '实例方法合并构造参数')
    method_frame = fk.compute_frame(
        method_spec, provider.resolve_fn('Box.area'), {},
        fk.compose_plan(list(method_spec.params), {},
                        {key: value.default
                         for key, value in method_spec.params.items()}),
        {}, {}, 0.0, show_inputs=False)
    check(method_frame['outputs'][0]['data'] == 9.0, '实例方法构造并调用')
    class_frame = fk.compute_frame(
        provider.spec('Box.make'), provider.resolve_fn('Box.make'), {},
        fk.compose_plan(list(provider.spec('Box.make').params), {},
                        {key: value.default for key, value in
                         provider.spec('Box.make').params.items()}),
        {}, {}, 0.0, show_inputs=False)
    check(class_frame['outputs'][0]['kind'] == 'text', '类方法可调用')
    prop = provider.spec('Box.value')
    check({'init.size'} <= set(prop.params), '属性附加构造参数')
    prop_frame = fk.compute_frame(
        prop, provider.resolve_fn('Box.value'), {},
        fk.compose_plan(list(prop.params), {},
                        {key: value.default for key, value in
                         prop.params.items()}), {}, {}, 0.0,
        show_inputs=False)
    check(prop_frame['outputs'][0]['data'] == 3.0, '属性读取')
    check('VALUE' not in provider._records, '默认隐藏非调用属性')
    check('_hidden' not in provider._records, '默认隐藏私有成员')
    provider.load_module(module, show_attrs=True)
    check('VALUE' in provider._records, '可显示模块属性')
    provider.load_module(module, guess_arrays=True)
    check('x' in provider.spec('plain').inputs, '数组猜测开关生效')

    raw_spec = provider.spec('raw_sum')
    check({'args', 'kwargs'} <= set(raw_spec.params)
          and raw_spec.params['args'].type == fk.P_LITERAL
          and raw_spec.params['kwargs'].type == fk.P_LITERAL,
          '变参函数启用原始参数')
    check(provider.is_raw('raw_sum') and not provider.is_raw('scaling'),
          '原始参数模式标记')
    raw_fn = provider.resolve_fn('raw_sum')
    check(raw_fn(args=(1.0, 2.0), kwargs={'k': 3.0}) == 6.0,
          '原始参数展开调用')
    raw_frame = fk.compute_frame(
        raw_spec, raw_fn, {},
        fk.compose_plan(list(raw_spec.params), {},
                        {'args': [(1.0, 2.0)], 'kwargs': [{'k': 3.0}]}),
        {}, {}, 0.0, show_inputs=False)
    check(raw_frame['outputs'][0]['data'] == 6.0, '原始参数经计划调用')
    check('原始参数' in provider.spec_note('raw_sum'), '原始参数说明可读取')
    check(provider.spec_note('mixed') == '*rest；**opts'
          and 'rest' not in provider.spec('mixed').params, '忽略变参说明可读取')
    check(provider.spec_note('scaling') == '', '完整签名无补充说明')
    max_spec = provider.spec('raw_max')
    check(provider.is_raw('raw_max'), '无签名内建函数启用原始参数')
    max_frame = fk.compute_frame(
        max_spec, provider.resolve_fn('raw_max'), {},
        fk.compose_plan(list(max_spec.params), {},
                        {'args': [[4, 9, 2]], 'kwargs': [{}]}),
        {}, {}, 0.0, show_inputs=False)
    check(max_frame['outputs'][0]['data'] == 9, '无签名内建函数调用')
    np_provider = LibraryProvider().load_target('numpy')
    check(np_provider.is_raw('add'), 'ufunc 使用原始参数模式')
    check(np_provider.code_owner_expr('add', 'lib') == 'lib.add',
          'ufunc 代码归属表达式')
    check(not _drillable_value(np.ufunc), '类型对象不入上下文')
    import statistics
    check(_drillable_value(statistics.NormalDist()), 'slots 实例可下钻')

    math_provider = LibraryProvider().load_target('math')
    math_spec = math_provider.spec('sin')
    sin_frame = fk.compute_frame(
        math_spec, math_provider.resolve_fn('sin'), {},
        fk.compose_plan(list(math_spec.params), {},
                        {key: 0.5 for key in math_spec.params}), {}, {}, 0.0,
        show_inputs=False)
    check(abs(sin_frame['outputs'][0]['data'] - np.sin(0.5)) < 1e-12,
          '导入标准库并计算')

    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        path = pathlib.Path(temp) / 'unknown_lib.py'
        path.write_text('def double(value: float = 2.0):\n'
                        '    return value * 2\n', encoding='utf-8')
        file_provider = LibraryProvider().load_target(str(path))
        file_spec = file_provider.spec('double')
        file_frame = fk.compute_frame(
            file_spec, file_provider.resolve_fn('double'), {},
            fk.compose_plan(list(file_spec.params), {},
                            {'value': 4.0}), {}, {}, 0.0,
            show_inputs=False)
        check(file_frame['outputs'][0]['data'] == 8.0, '按文件路径导入并调用')

    submodules = list_submodules('numpy')
    check('linalg' in submodules and 'fft' in submodules,
          '列出 numpy 公开子模块')
    check(not any(name.startswith('_') for name in submodules),
          '过滤私有子模块')
    check(list_submodules('math') == [], '非包模块无子模块')
    installed = list_installed_libraries()
    check('math' in installed and 'numpy' in installed, '列出环境顶层库')
    check(module_available('math') and not module_available(
        'libtest_missing_library_xyz'), '探测模块是否存在')

    provider.resolve_fn('Box()')(size=2.0)
    pending = provider.take_pending()
    check(pending is not None, '捕获构造返回的对象')
    object_key = provider.add_object(*pending)
    context_tree = provider.context_catalog(object_key)
    check('area' in context_tree.get('方法', {}), '对象方法进入上下文')
    check('value' in context_tree.get('属性', {}), '对象属性进入上下文')
    area_key = provider.context_key(object_key, 'area')
    area_spec = provider.spec(area_key)
    area_frame = fk.compute_frame(
        area_spec, provider.resolve_fn(area_key), {},
        fk.compose_plan(list(area_spec.params), {},
                        {key: ps.default for key, ps in
                         area_spec.params.items()}), {}, {}, 0.0,
        show_inputs=False)
    check(area_frame['outputs'][0]['data'] == 4.0, '对象方法调用')
    check('Box(size=2.0).area' in provider.code_owner_expr(area_key),
          '对象上下文调用链代码')
    check(provider.take_pending() is None, '标量返回值不入上下文')
    provider.clear_objects()
    check(provider.objects() == [], '清空对象上下文')

    print(f'LIBTEST_SELFTEST_OK {len(checks)}')
    return len(checks)


if __name__ == '__main__':
    _self_test()
