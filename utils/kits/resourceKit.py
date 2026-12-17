"""resourceKit — 工具外部资源的统一定位与内嵌资源还原。

资源目录约定：utils/resources/imgs 存图片、utils/resources/texts 存文本，
工具专属资源仍可放 utils/resources/<工具名>/。视图按文件夹名调用
resource_path('imgs', 'earth.png')、resource_path('texts', 'maoSelectedWorksVol1.txt')、
resource_path('imgs', 'maoMask.png')，不拼工作区绝对路径。Manager 的文件夹导出
会复制为 <导出目录>/resources/<文件夹名>/...；单文件与 exe 导出可把同一批资源
Base64 内嵌到 _tk_atomic_resources.RESOURCES，运行前再还原到临时目录。
"""
import base64
import importlib
import os
import pathlib
import sys
import tempfile

RESOURCE_ROOT_NAME = 'resources'
EMBEDDED_MODULE = '_tk_atomic_resources'


def _safe_parts(*values):
    parts = []
    for value in values:
        path = pathlib.PurePosixPath(str(value).replace('\\', '/'))
        if path.is_absolute() or '..' in path.parts or not path.parts:
            raise ValueError(f'资源路径必须是非绝对、无 .. 的相对路径: {value}')
        parts.extend(path.parts)
    return parts


def _candidate_roots():
    here = pathlib.Path(__file__).resolve()
    roots = []
    env_root = os.environ.get('TKATOMIC_RESOURCE_ROOT')
    if env_root:
        roots.append(pathlib.Path(env_root))
    if getattr(sys, 'frozen', False):
        roots.append(pathlib.Path(sys.executable).resolve().parent)
    roots.append(pathlib.Path(sys.argv[0]).resolve().parent)
    roots.append(here.parent)
    roots.append(here.parent.parent)
    roots.append(here.parents[2])
    ordered = []
    for root in roots:
        candidate = root / RESOURCE_ROOT_NAME
        if candidate not in ordered:
            ordered.append(candidate)
    return ordered


def _canonical_root():
    """仓库规范资源目录：utils/resources（本文件同级 kits 的父目录）。"""
    return pathlib.Path(__file__).resolve().parent.parent / RESOURCE_ROOT_NAME


def _embedded_resources():
    try:
        module = importlib.import_module(EMBEDDED_MODULE)
    except ImportError:
        return {}
    value = getattr(module, 'RESOURCES', {})
    return value if isinstance(value, dict) else {}


def _materialize(key, payload):
    cache = pathlib.Path(tempfile.gettempdir()) / 'tkAtomicResources'
    target = cache.joinpath(*_safe_parts(key)).resolve()
    if not target.is_relative_to(cache.resolve()):
        raise ValueError(f'内嵌资源路径越界: {key}')
    if not target.exists():
        data = base64.b64decode(str(payload), validate=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + '.tmp')
        temp.write_bytes(data)
        temp.replace(target)
    return target


def resource_path(tool, filename):
    """返回资源的实际可打开路径；优先文件夹，其次 Base64 内嵌资源。"""
    key_parts = _safe_parts(tool, filename)
    key = '/'.join(key_parts)
    candidates = [root.joinpath(*key_parts) for root in _candidate_roots()]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    payload = _embedded_resources().get(key)
    if payload is not None:
        return _materialize(key, payload)
    # 未找到时仍返回仓库规范路径，让调用方以 exists() 判断并给出明确回退。
    return _canonical_root().joinpath(*key_parts)


def has_resource(tool, filename):
    """资源是否存在；内嵌资源会按需还原，保证后续能直接打开。"""
    return resource_path(tool, filename).is_file()
