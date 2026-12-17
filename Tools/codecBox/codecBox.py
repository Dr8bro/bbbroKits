# -*- coding: utf-8 -*-
"""codecBox 业务流程：格式转换、压缩加密、后台任务与文件处理。"""
import os
import pathlib
import sys
import tempfile
import threading
from dataclasses import dataclass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'codecBoxCore'))

import codecEngine
import codecTransform
from codecEngine import (
    Parameter, Operation, Sample, Format, GROUPS, FORMAT_GROUPS,
    FORMAT_GROUP_LABELS, FORMAT_GROUP_BY_LABEL, DEFAULT_FORMAT_GROUP,
    MAX_ARCHIVE_SIZE, OPERATIONS, BY_KEY, REVERSE_KEYS, DEFAULT_SAMPLE,
    SAMPLES, FORMATS, FORMAT_BY_KEY, FORMAT_LABELS, decode_input,
    binary_dump, encode_output, get_operation, reverse_operation, sample_for,
    operations, convert, formats, parse_format, encode_format, convert_formats,
    sample_for_format, yaml, toml, tomllib)
from codecEngine import _self_test as _engine_self_test

TOOL_INFO = {
    'desc': '左右格式转换工作台：文本、结构化数据、字节表示、压缩解压与加密解密',
    'features': ['静态、自动刷新与自动示例三种工作模式',
                 '文本、结构化数据与字节表示按功能组同层互转',
                 '压缩解压支持 Zlib/Gzip/BZ2/LZMA/ZIP/TAR 与动态参数',
                 '加密解密支持 AES-GCM、ChaCha20-Poly1305、Fernet 与教学 XOR',
                 '耗时任务后台执行并可取消；大文件仅显示路径与元数据',
                 '算法集中于 Core，业务流程与界面分别由 codecBox.py 和 codecBoxGUI.py 承载'],
    'requires': [],
}

TransformParameter = codecTransform.TransformParameter
TransformGroup = codecTransform.TransformGroup
TransformAlgorithm = codecTransform.TransformAlgorithm
DIRECTIONAL_GROUPS = codecTransform.DIRECTIONAL_GROUPS
DIRECTIONAL_GROUP_BY_KEY = codecTransform.DIRECTIONAL_GROUP_BY_KEY
DIRECTIONAL_GROUP_LABELS = codecTransform.DIRECTIONAL_GROUP_LABELS
WORK_GROUPS = codecTransform.WORK_GROUPS
WORK_GROUP_LABELS = codecTransform.WORK_GROUP_LABELS
WORK_GROUP_BY_LABEL = codecTransform.WORK_GROUP_BY_LABEL
SUBGROUPS = codecTransform.SUBGROUPS
SUBGROUP_LABELS = codecTransform.SUBGROUP_LABELS
ALGORITHMS = codecTransform.ALGORITHMS
ALGORITHM_BY_KEY = codecTransform.ALGORITHM_BY_KEY

algorithms = codecTransform.algorithms
default_algorithm = codecTransform.default_algorithm
algorithm_available = codecTransform.algorithm_available
default_params = codecTransform.default_params
normalize_params = codecTransform.normalize_params
visible_parameters = codecTransform.visible_parameters
transform = codecTransform.transform
transform_raw = codecTransform.transform_raw
decode_text_output = codecTransform.decode_text_output
sample_for_transform = codecTransform.sample_for

INLINE_LIMIT = 2 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024 * 1024
_CHUNK_SIZE = 1024 * 1024


class Cancelled(Exception):
    pass


class CancelToken:
    def __init__(self):
        self._event = threading.Event()

    def cancel(self):
        self._event.set()

    def check(self):
        if self._event.is_set():
            raise Cancelled('任务已中断')


@dataclass(frozen=True)
class FileInfo:
    path: pathlib.Path
    size: int
    modified: float


@dataclass(frozen=True)
class JobResult:
    kind: str
    value: object
    size: int
    source_size: int


def file_info(path):
    source = pathlib.Path(path)
    stat = source.stat()
    if not source.is_file():
        raise ValueError('请选择文件')
    if stat.st_size > MAX_FILE_BYTES:
        raise ValueError(f'文件超过 {MAX_FILE_BYTES // (1024 * 1024)} MiB 上限')
    return FileInfo(source.resolve(), stat.st_size, stat.st_mtime)


def read_bytes(path, cancel=None):
    info = file_info(path)
    token = cancel or CancelToken()
    result = bytearray()
    with info.path.open('rb') as stream:
        while True:
            token.check()
            chunk = stream.read(_CHUNK_SIZE)
            if not chunk:
                break
            result.extend(chunk)
    token.check()
    return bytes(result)


def _write_temp(data, cancel=None):
    token = cancel or CancelToken()
    descriptor, name = tempfile.mkstemp(prefix='codecBox-', suffix='.bin')
    path = pathlib.Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            view = memoryview(data)
            for start in range(0, len(view), _CHUNK_SIZE):
                token.check()
                stream.write(view[start:start + _CHUNK_SIZE])
        token.check()
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _source_bytes(source, cancel=None):
    token = cancel or CancelToken()
    if isinstance(source, pathlib.Path):
        return read_bytes(source, token), file_info(source).size
    if isinstance(source, bytes):
        token.check()
        return source, len(source)
    if isinstance(source, str):
        token.check()
        raw = source.encode('utf-8')
        return raw, len(raw)
    raise TypeError('输入必须是文本、字节或文件路径')


def _text_result(rendered, source_size, force_file=False, cancel=None):
    token = cancel or CancelToken()
    raw = rendered.encode('utf-8')
    if force_file or len(raw) > INLINE_LIMIT:
        path = _write_temp(raw, token)
        return JobResult('file', path, len(raw), source_size)
    token.check()
    return JobResult('text', rendered, len(raw), source_size)


def _decode_result(raw, source_size, force_file=False, cancel=None):
    token = cancel or CancelToken()
    if force_file or len(raw) > INLINE_LIMIT:
        path = _write_temp(raw, token)
        return JobResult('file', path, len(raw), source_size)
    try:
        return JobResult('text', raw.decode('utf-8'), len(raw), source_size)
    except UnicodeDecodeError:
        return JobResult('bytes', raw, len(raw), source_size)


def run_format(source_key, target_key, source, cancel=None):
    token = cancel or CancelToken()
    source_spec = FORMAT_BY_KEY[source_key]
    target_spec = FORMAT_BY_KEY[target_key]
    if source_spec.kind != target_spec.kind:
        raise ValueError('不允许跨功能组转换')
    from_path = isinstance(source, pathlib.Path)
    if from_path:
        raw, source_size = _source_bytes(source, token)
        if source_spec.kind == 'bytes':
            text = encode_format(source_key, raw)
        else:
            try:
                text = raw.decode('utf-8')
            except UnicodeDecodeError as exc:
                raise ValueError('文本格式文件必须是 UTF-8') from exc
    else:
        text = source
        source_size = len(text.encode('utf-8')) if isinstance(text, str) else len(text)
        if isinstance(text, bytes):
            if source_spec.kind == 'bytes':
                text = encode_format(source_key, text)
            else:
                text = text.decode('utf-8')
    token.check()
    rendered = convert_formats(source_key, target_key, text)
    if from_path and target_spec.kind == 'bytes':
        raw = parse_format(target_key, rendered)
        return _decode_result(raw, source_size, True, token)
    return _text_result(rendered, source_size, from_path, token)


def run_transform(key, direction, source, params=None, cancel=None):
    token = cancel or CancelToken()
    from_path = isinstance(source, pathlib.Path)
    raw, source_size = _source_bytes(source, token)
    if from_path:
        rendered = transform_raw(key, direction, raw, params, token)
        if direction == 'encode':
            path = _write_temp(rendered, token)
            return JobResult('file', path, len(rendered), source_size)
        return _decode_result(rendered, source_size, True, token)
    value = source if direction == 'decode' and isinstance(source, str) else raw
    rendered = transform(key, direction, value, params, token)
    if direction == 'encode':
        return _text_result(rendered, source_size, False, token)
    if isinstance(rendered, str):
        rendered = rendered.encode('utf-8')
    return _decode_result(rendered, source_size, False, token)


def _same_file(source, destination):
    try:
        return os.path.samefile(source, destination)
    except OSError:
        return pathlib.Path(source).resolve() == pathlib.Path(destination).resolve()


def _atomic_write(destination, write, cancel=None):
    token = cancel or CancelToken()
    token.check()
    destination = pathlib.Path(destination)
    descriptor, name = tempfile.mkstemp(
        prefix=f'.{destination.name}.', suffix='.tmp', dir=destination.parent)
    temporary = pathlib.Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            write(stream, token)
        token.check()
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def copy_file(source, destination, cancel=None):
    token = cancel or CancelToken()
    info = file_info(source)
    destination = pathlib.Path(destination)
    if _same_file(info.path, destination):
        raise ValueError('源文件和目标文件不能相同')
    total = 0

    def write(stream, token):
        nonlocal total
        with info.path.open('rb') as src:
            while True:
                token.check()
                chunk = src.read(_CHUNK_SIZE)
                if not chunk:
                    break
                stream.write(chunk)
                total += len(chunk)

    _atomic_write(destination, write, token)
    return total


def export_pane(group, source, destination, format_key=None,
                algorithm_key=None, role='source', params=None, cancel=None):
    token = cancel or CancelToken()
    destination = pathlib.Path(destination)
    if group in DIRECTIONAL_GROUP_BY_KEY:
        if isinstance(source, pathlib.Path):
            return copy_file(source, destination, token)
        if role == 'target' and algorithm_key:
            values = normalize_params(algorithm_key, params)
            raw = decode_text_output(source, values['output'])
        else:
            raw = source.encode('utf-8') if isinstance(source, str) else source
    else:
        spec = FORMAT_BY_KEY[format_key]
        if isinstance(source, pathlib.Path):
            raw = read_bytes(source, token)
            if spec.kind == 'bytes':
                payload = parse_format(format_key, encode_format(format_key, raw))
            else:
                payload = raw
        elif spec.kind == 'bytes':
            payload = parse_format(format_key, source)
        elif spec.kind == 'text':
            payload = parse_format(format_key, source).encode('utf-8')
        else:
            payload = source.encode('utf-8') if isinstance(source, str) else source
        raw = payload
    total = 0

    def write(stream, token):
        nonlocal total
        view = memoryview(raw)
        for start in range(0, len(view), _CHUNK_SIZE):
            token.check()
            chunk = view[start:start + _CHUNK_SIZE]
            stream.write(chunk)
            total += len(chunk)

    _atomic_write(destination, write, token)
    return total


def cleanup_result(result):
    if isinstance(result, JobResult) and result.kind == 'file':
        pathlib.Path(result.value).unlink(missing_ok=True)


def _job_self_test():
    sample = '中文 ABC 😀\n第二行'
    token = CancelToken()
    result = run_format('json', 'yaml', '{"name":"中文"}', token)
    assert result.kind == 'text'
    assert parse_format('yaml', result.value) == {'name': '中文'}
    params = {'key': '测试密钥', 'output': 'base64'}
    encoded = run_transform('xor', 'encode', sample, params, token)
    decoded = run_transform('xor', 'decode', encoded.value, params, token)
    assert decoded.kind == 'text' and decoded.value == sample
    with tempfile.TemporaryDirectory() as folder:
        source = pathlib.Path(folder) / 'source.bin'
        source.write_bytes(sample.encode('utf-8'))
        large = run_transform('xor', 'encode', source, params, token)
        assert large.kind == 'file' and large.value.exists()
        restored = run_transform('xor', 'decode', large.value, params, token)
        assert restored.kind == 'file'
        output = pathlib.Path(folder) / 'output.bin'
        assert export_pane('encryption', restored.value, output, cancel=token) == len(sample.encode('utf-8'))
        assert output.read_bytes() == sample.encode('utf-8')
        cleanup_result(large)
        cleanup_result(restored)
        raw_source = pathlib.Path(folder) / 'raw.bin'
        raw_source.write_bytes(b'ABC\x00')
        converted = run_format('hex', 'base64', raw_source, token)
        assert converted.kind == 'file'
        assert converted.value.read_bytes() == b'ABC\x00'
        raw_output = pathlib.Path(folder) / 'raw-output.bin'
        assert export_pane('bytes', converted.value, raw_output,
                           format_key='base64', role='target', cancel=token) == 4
        assert raw_output.read_bytes() == b'ABC\x00'
        cleanup_result(converted)
        protected = pathlib.Path(folder) / 'protected.bin'
        original = b'ORIGINAL-DATA' * 1000
        protected.write_bytes(original)
        try:
            copy_file(protected, protected)
        except ValueError:
            pass
        else:
            raise AssertionError('same-file copy was accepted')
        assert protected.read_bytes() == original
        cancelled_export = CancelToken()
        cancelled_export.cancel()
        try:
            export_pane('encryption', b'NEW', protected,
                        algorithm_key='xor', role='source', params=params,
                        cancel=cancelled_export)
        except Cancelled:
            pass
        else:
            raise AssertionError('cancelled export was accepted')
        assert protected.read_bytes() == original
    cancelled = CancelToken()
    cancelled.cancel()
    try:
        run_format('json', 'yaml', '{}', cancelled)
    except Cancelled:
        pass
    else:
        raise AssertionError('cancelled job was accepted')
    print('CODECBOX_JOB_SELFTEST_OK')
    return 11


def _self_test():
    count = _engine_self_test()
    count += codecTransform._self_test()
    count += _job_self_test()
    return count


if __name__ == '__main__':
    _self_test()
