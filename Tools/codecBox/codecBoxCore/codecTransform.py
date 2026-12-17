# -*- coding: utf-8 -*-
"""codecBox 方向性压缩与加密引擎。"""
import base64
import bz2
import gzip
import hashlib
import io
import lzma
import os
import struct
import tarfile
import zipfile
import zlib
from dataclasses import dataclass

import codecEngine


@dataclass(frozen=True)
class TransformParameter:
    key: str
    label: str
    default: str = ''
    kind: str = 'text'
    choices: tuple = ()
    minimum: int = None
    maximum: int = None
    help: str = ''


@dataclass(frozen=True)
class TransformGroup:
    key: str
    label: str
    source_label: str
    target_label: str
    description: str


@dataclass(frozen=True)
class TransformAlgorithm:
    key: str
    group: str
    subgroup: str
    label: str
    help: str
    params: tuple
    encode_fn: object
    decode_fn: object
    available_fn: object = None


DIRECTIONAL_GROUPS = (
    TransformGroup('compression', '压缩与解压', '原始数据', '压缩结果',
                   '左侧放原始数据，右侧放压缩结果；可双向转换。'),
    TransformGroup('encryption', '加密与解密', '原文', '密文',
                   '左侧放明文，右侧放密文；密码与算法参数随算法变化。'),
)
DIRECTIONAL_GROUP_BY_KEY = {group.key: group for group in DIRECTIONAL_GROUPS}
DIRECTIONAL_GROUP_LABELS = {group.key: group.label for group in DIRECTIONAL_GROUPS}
WORK_GROUPS = codecEngine.FORMAT_GROUPS + tuple(
    (group.key, group.label) for group in DIRECTIONAL_GROUPS)
WORK_GROUP_LABELS = dict(WORK_GROUPS)
WORK_GROUP_BY_LABEL = {label: key for key, label in WORK_GROUPS}

SUBGROUPS = {
    'compression': (
        ('stream', '流式压缩'),
        ('archive', '归档封装'),
    ),
    'encryption': (
        ('modern', '现代对称加密'),
        ('password', '密码封装'),
        ('classic', '经典与教学'),
    ),
}
SUBGROUP_LABELS = {
    group: dict(items) for group, items in SUBGROUPS.items()
}

_OUTPUT = TransformParameter('output', '输出编码', 'base64', 'choice',
                             ('base64', 'hex'), help='压缩或加密结果的文本编码')
_PASSWORD = TransformParameter('password', '密码', '', 'password',
                               help='密码不会写入结果或日志')
_KDF = TransformParameter('kdf', '密钥派生', 'pbkdf2', 'choice',
                          ('pbkdf2', 'scrypt'))
_PBKDF2 = TransformParameter('iterations', 'PBKDF2 迭代', '200000', 'int',
                             minimum=10000, maximum=1000000)
_SCRYPT = TransformParameter('scrypt_n', 'Scrypt N', '16384', 'int',
                             minimum=1024, maximum=1048576)
_XOR_KEY = TransformParameter('key', 'XOR 密钥', '', 'password',
                              help='XOR 仅用于教学，不能提供安全加密')
_LEVEL = TransformParameter('level', '压缩级别', '9', 'int',
                            minimum=0, maximum=9)
_LZMA_PRESET = TransformParameter('level', '压缩预设', '6', 'int',
                                  minimum=0, maximum=9)
_ARCHIVE_NAME = TransformParameter('name', '归档文件名', 'sample.txt')

_ALGORITHMS = []


def _add(key, group, subgroup, label, help_text, params, encode_fn, decode_fn,
         available_fn=None):
    _ALGORITHMS.append(TransformAlgorithm(
        key, group, subgroup, label, help_text, tuple(params), encode_fn,
        decode_fn, available_fn))


def _check(cancel):
    if cancel is not None:
        cancel.check()


def _crypto_available():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        from cryptography.fernet import Fernet
    except ImportError:
        return False
    return True


def _bytes(data):
    return data if isinstance(data, bytes) else str(data).encode('utf-8')


def _decode_output(text, encoding):
    source = ''.join(str(text).split())
    try:
        if encoding == 'base64':
            return base64.b64decode(source, validate=True)
        if encoding == 'hex':
            return bytes.fromhex(source)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError(f'{encoding.upper()} 输入无效') from exc
    raise ValueError('输出编码必须是 base64 或 hex')


def _encode_output(data, encoding):
    if encoding == 'base64':
        return base64.b64encode(data).decode('ascii')
    if encoding == 'hex':
        return data.hex(' ')
    raise ValueError('输出编码必须是 base64 或 hex')


def _compress(data, kind, params, cancel):
    _check(cancel)
    raw = _bytes(data)
    if kind == 'zlib':
        return zlib.compress(raw, params['level'])
    if kind == 'gzip':
        return gzip.compress(raw, compresslevel=params['level'], mtime=0)
    if kind == 'bz2':
        return bz2.compress(raw, compresslevel=params['level'])
    if kind == 'lzma':
        return lzma.compress(raw, preset=params['level'])
    operation = codecEngine.get_operation(kind + '_pack')
    values = {parameter.key: params[parameter.key]
              for parameter in operation.params if parameter.key in params}
    result = codecEngine.convert(kind + '_pack', raw, params=values)
    _check(cancel)
    return result


def _decompress(data, kind, params, cancel):
    _check(cancel)
    operation_key = kind + '_unpack' if kind in ('zip', 'tar') else kind + '_decompress'
    result = codecEngine.convert(operation_key, _bytes(data))
    _check(cancel)
    return result


def _xor(data, key):
    if not key:
        raise ValueError('XOR 密钥不能为空')
    raw = _bytes(data)
    key_bytes = key.encode('utf-8')
    return bytes(value ^ key_bytes[index % len(key_bytes)]
                 for index, value in enumerate(raw))


def _derive_key(password, salt, kdf, iterations, scrypt_n, length):
    if not password:
        raise ValueError('密码不能为空')
    password_bytes = password.encode('utf-8')
    if kdf == 'pbkdf2':
        if not _PBKDF2.minimum <= iterations <= _PBKDF2.maximum:
            raise ValueError('PBKDF2 迭代次数超出允许范围')
        return hashlib.pbkdf2_hmac('sha256', password_bytes, salt,
                                   iterations, dklen=length)
    if kdf == 'scrypt':
        if not _SCRYPT.minimum <= scrypt_n <= _SCRYPT.maximum:
            raise ValueError('Scrypt N 超出允许范围')
        if scrypt_n & (scrypt_n - 1):
            raise ValueError('Scrypt N 必须是 2 的幂')
        return hashlib.scrypt(password_bytes, salt=salt, n=scrypt_n,
                              r=8, p=1, dklen=length,
                              maxmem=128 * 1024 * 1024)
    raise ValueError('未知密钥派生方式')


def _algorithm_id(key):
    return {
        'xor': 1,
        'aes128gcm': 2,
        'aes256gcm': 3,
        'chacha20poly1305': 4,
        'fernet': 5,
    }[key]


def _pack_envelope(algorithm, params, salt, nonce, payload):
    kdf = params.get('kdf', '')
    kdf_id = {'': 0, 'pbkdf2': 1, 'scrypt': 2}.get(kdf)
    if kdf_id is None:
        raise ValueError('未知密钥派生方式')
    iterations = int(params.get('iterations', 0) or 0)
    scrypt_n = int(params.get('scrypt_n', 0) or 0)
    return (b'CBX1' + bytes((_algorithm_id(algorithm), kdf_id)) +
            struct.pack('>II', iterations, scrypt_n) +
            bytes((len(salt),)) + salt + bytes((len(nonce),)) + nonce + payload)


def _unpack_envelope(data, algorithm):
    raw = _bytes(data)
    if len(raw) < 15 or raw[:4] != b'CBX1':
        raise ValueError('不是有效的 codecBox 加密信封')
    algorithm_id, kdf_id = raw[4], raw[5]
    if algorithm_id != _algorithm_id(algorithm):
        raise ValueError('加密信封与当前算法不匹配')
    iterations, scrypt_n = struct.unpack('>II', raw[6:14])
    salt_size = raw[14]
    offset = 15
    if offset + salt_size + 1 > len(raw):
        raise ValueError('加密信封长度不完整')
    salt = raw[offset:offset + salt_size]
    offset += salt_size
    nonce_size = raw[offset]
    offset += 1
    if offset + nonce_size > len(raw):
        raise ValueError('加密信封长度不完整')
    nonce = raw[offset:offset + nonce_size]
    offset += nonce_size
    kdf = {0: '', 1: 'pbkdf2', 2: 'scrypt'}.get(kdf_id)
    if kdf is None:
        raise ValueError('加密信封含有未知密钥派生方式')
    return kdf, iterations, scrypt_n, salt, nonce, raw[offset:]


def _secure_available():
    return _crypto_available()


def _encrypt(data, algorithm, params, cancel):
    _check(cancel)
    raw = _bytes(data)
    if algorithm == 'xor':
        payload = _xor(raw, params['key'])
        return _pack_envelope(algorithm, {}, b'', b'', payload)
    if not _crypto_available():
        raise ValueError('此加密算法需要安装 cryptography')
    from cryptography.hazmat.primitives.ciphers.aead import (
        AESGCM, ChaCha20Poly1305)
    from cryptography.fernet import Fernet
    salt = os.urandom(16)
    key_length = 16 if algorithm == 'aes128gcm' else 32
    key = _derive_key(params['password'], salt, params['kdf'],
                      params['iterations'], params['scrypt_n'], key_length)
    _check(cancel)
    if algorithm in ('aes128gcm', 'aes256gcm'):
        nonce = os.urandom(12)
        payload = AESGCM(key).encrypt(nonce, raw, None)
    elif algorithm == 'chacha20poly1305':
        nonce = os.urandom(12)
        payload = ChaCha20Poly1305(key).encrypt(nonce, raw, None)
    elif algorithm == 'fernet':
        nonce = b''
        token_key = base64.urlsafe_b64encode(key)
        payload = Fernet(token_key).encrypt(raw)
    else:
        raise ValueError(f'未知加密算法：{algorithm}')
    _check(cancel)
    return _pack_envelope(algorithm, params, salt, nonce, payload)


def _decrypt(data, algorithm, params, cancel):
    _check(cancel)
    kdf, iterations, scrypt_n, salt, nonce, payload = _unpack_envelope(
        data, algorithm)
    if algorithm == 'xor':
        result = _xor(payload, params['key'])
        _check(cancel)
        return result
    if not _crypto_available():
        raise ValueError('此解密算法需要安装 cryptography')
    from cryptography.exceptions import InvalidTag
    from cryptography.fernet import InvalidToken
    from cryptography.hazmat.primitives.ciphers.aead import (
        AESGCM, ChaCha20Poly1305)
    from cryptography.fernet import Fernet
    derived_params = dict(params, kdf=kdf, iterations=iterations,
                          scrypt_n=scrypt_n)
    key_length = 16 if algorithm == 'aes128gcm' else 32
    try:
        key = _derive_key(params['password'], salt, kdf, iterations,
                          scrypt_n, key_length)
    except ValueError as exc:
        if 'Scrypt' in str(exc):
            raise
        raise
    _check(cancel)
    try:
        if algorithm in ('aes128gcm', 'aes256gcm'):
            return AESGCM(key).decrypt(nonce, payload, None)
        if algorithm == 'chacha20poly1305':
            return ChaCha20Poly1305(key).decrypt(nonce, payload, None)
        if algorithm == 'fernet':
            return Fernet(base64.urlsafe_b64encode(key)).decrypt(payload)
    except (InvalidTag, InvalidToken) as exc:
        raise ValueError('密码错误或密文已被篡改') from exc
    raise ValueError(f'未知加密算法：{algorithm}')


for _key, _label, _param in (
        ('zlib', 'Zlib', _LEVEL), ('gzip', 'Gzip', _LEVEL),
        ('bz2', 'BZ2', _LEVEL), ('lzma', 'LZMA', _LZMA_PRESET)):
    _add(_key, 'compression', 'stream', _label,
         f'使用 {_label} 压缩；解压不修改左侧参数。',
         (_param, _OUTPUT),
         lambda data, params, cancel, kind=_key: _compress(
             data, kind, params, cancel),
         lambda data, params, cancel, kind=_key: _decompress(
             data, kind, params, cancel))
for _key, _label in (('zip', 'ZIP'), ('tar', 'TAR')):
    _add(_key, 'compression', 'archive', _label,
         f'把单个文件封装为 {_label}；归档名必须为安全相对路径。',
         (_ARCHIVE_NAME, _OUTPUT),
         lambda data, params, cancel, kind=_key: _compress(
             data, kind, params, cancel),
         lambda data, params, cancel, kind=_key: _decompress(
             data, kind, params, cancel))

_add('aes256gcm', 'encryption', 'modern', 'AES-256-GCM',
     '认证加密；随机盐和 nonce 随密文保存，密码错误或篡改会报错。',
     (_PASSWORD, _KDF, _PBKDF2, _SCRYPT, _OUTPUT),
     lambda data, params, cancel: _encrypt(data, 'aes256gcm', params, cancel),
     lambda data, params, cancel: _decrypt(data, 'aes256gcm', params, cancel),
     _secure_available)
_add('aes128gcm', 'encryption', 'modern', 'AES-128-GCM',
     '认证加密；使用 128 位密钥，其余行为与 AES-256-GCM 相同。',
     (_PASSWORD, _KDF, _PBKDF2, _SCRYPT, _OUTPUT),
     lambda data, params, cancel: _encrypt(data, 'aes128gcm', params, cancel),
     lambda data, params, cancel: _decrypt(data, 'aes128gcm', params, cancel),
     _secure_available)
_add('chacha20poly1305', 'encryption', 'modern', 'ChaCha20-Poly1305',
     '认证加密；适合软件实现，随机盐和 nonce 随密文保存。',
     (_PASSWORD, _KDF, _PBKDF2, _SCRYPT, _OUTPUT),
     lambda data, params, cancel: _encrypt(
         data, 'chacha20poly1305', params, cancel),
     lambda data, params, cancel: _decrypt(
         data, 'chacha20poly1305', params, cancel),
     _secure_available)
_add('fernet', 'encryption', 'password', 'Fernet',
     '带时间戳的认证加密令牌；密码经 PBKDF2 派生密钥。',
     (_PASSWORD, _KDF, _PBKDF2, _SCRYPT, _OUTPUT),
     lambda data, params, cancel: _encrypt(data, 'fernet', params, cancel),
     lambda data, params, cancel: _decrypt(data, 'fernet', params, cancel),
     _secure_available)
_add('xor', 'encryption', 'classic', 'XOR（教学）',
     '循环密钥异或；不具备机密性和认证能力，仅用于学习。',
     (_XOR_KEY, _OUTPUT),
     lambda data, params, cancel: _encrypt(data, 'xor', params, cancel),
     lambda data, params, cancel: _decrypt(data, 'xor', params, cancel),
     lambda: True)

ALGORITHMS = tuple(_ALGORITHMS)
ALGORITHM_BY_KEY = {algorithm.key: algorithm for algorithm in ALGORITHMS}


def algorithms(group=None, subgroup=None):
    if group is not None and group not in SUBGROUPS:
        raise ValueError(f'未知方向性功能组：{group}')
    if subgroup is not None and subgroup not in SUBGROUP_LABELS[group]:
        raise ValueError(f'未知子功能组：{subgroup}')
    return tuple(algorithm for algorithm in ALGORITHMS
                 if (group is None or algorithm.group == group)
                 and (subgroup is None or algorithm.subgroup == subgroup))


def default_algorithm(group):
    items = algorithms(group)
    for algorithm in items:
        if algorithm_available(algorithm.key):
            return algorithm.key
    return items[0].key


def algorithm_available(key):
    algorithm = ALGORITHM_BY_KEY[key]
    return bool(algorithm.available_fn()) if algorithm.available_fn else True


def default_params(key):
    algorithm = ALGORITHM_BY_KEY[key]
    return {parameter.key: parameter.default for parameter in algorithm.params}


def normalize_params(key, values=None):
    algorithm = ALGORITHM_BY_KEY[key]
    supplied = dict(values or {})
    unknown = set(supplied) - {parameter.key for parameter in algorithm.params}
    if unknown:
        raise ValueError(f'未知参数：{", ".join(sorted(unknown))}')
    result = default_params(key)
    result.update(supplied)
    for parameter in algorithm.params:
        value = result[parameter.key]
        if parameter.kind == 'int':
            try:
                value = int(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{parameter.label}必须是整数') from exc
            if parameter.minimum is not None and value < parameter.minimum:
                raise ValueError(f'{parameter.label}不能小于 {parameter.minimum}')
            if parameter.maximum is not None and value > parameter.maximum:
                raise ValueError(f'{parameter.label}不能大于 {parameter.maximum}')
            result[parameter.key] = value
        elif parameter.kind == 'choice':
            value = str(value)
            if value not in parameter.choices:
                raise ValueError(f'{parameter.label}可选值：{", ".join(parameter.choices)}')
            result[parameter.key] = value
        else:
            result[parameter.key] = str(value)
    return result


def visible_parameters(key, direction='encode', values=None):
    algorithm = ALGORITHM_BY_KEY[key]
    params = normalize_params(key, values)
    if algorithm.group == 'compression':
        return algorithm.params if direction == 'encode' else ()
    if algorithm.key == 'xor':
        return (_XOR_KEY,) if direction == 'decode' else algorithm.params
    result = [_PASSWORD, _KDF]
    if params['kdf'] == 'scrypt':
        result.append(_SCRYPT)
    else:
        result.append(_PBKDF2)
    if direction == 'encode':
        result.append(_OUTPUT)
    return tuple(result)


def transform_raw(key, direction, data, params=None, cancel=None):
    if direction not in ('encode', 'decode'):
        raise ValueError('转换方向必须是 encode 或 decode')
    algorithm = ALGORITHM_BY_KEY[key]
    values = normalize_params(key, params)
    if not algorithm_available(key):
        raise ValueError(f'{algorithm.label} 需要安装 cryptography')
    if direction == 'encode':
        return algorithm.encode_fn(data, values, cancel)
    if isinstance(data, str):
        data = _decode_output(data, values['output'])
    return algorithm.decode_fn(data, values, cancel)


def transform(key, direction, data, params=None, cancel=None):
    values = normalize_params(key, params)
    raw = transform_raw(key, direction, data, values, cancel)
    if direction == 'encode':
        return _encode_output(raw, values['output'])
    return raw


def decode_text_output(text, encoding):
    return _decode_output(text, encoding)


def sample_for(key, direction='encode', params=None):
    algorithm = ALGORITHM_BY_KEY[key]
    values = normalize_params(key, params)
    if direction == 'encode':
        return codecEngine.DEFAULT_SAMPLE
    if algorithm.key == 'xor' and not values['key']:
        values['key'] = '示例密钥'
    elif algorithm.key != 'xor' and not values['password']:
        values['password'] = '示例密码'
    return transform(key, 'encode', codecEngine.DEFAULT_SAMPLE, values)


def cleanup_params(key, params):
    return {parameter.key: params[parameter.key]
            for parameter in ALGORITHM_BY_KEY[key].params
            if parameter.key in params}


def _self_test():
    sample = '中文 ABC 😀\n第二行'.encode('utf-8')
    tested = 0
    for algorithm in ALGORITHMS:
        if not algorithm_available(algorithm.key):
            continue
        params = default_params(algorithm.key)
        if algorithm.group == 'encryption':
            if algorithm.key == 'xor':
                params['key'] = '测试密钥'
            else:
                params['password'] = '测试密码'
                params['kdf'] = 'pbkdf2'
                params['iterations'] = 10000
        for output in ('base64', 'hex'):
            values = dict(params, output=output)
            encoded = transform(algorithm.key, 'encode', sample, values)
            decoded = transform(algorithm.key, 'decode', encoded, values)
            assert decoded == sample, (algorithm.key, output)
            tested += 1
        if algorithm.group == 'encryption' and algorithm.key != 'xor':
            params['password'] = '错误密码'
            try:
                transform(algorithm.key, 'decode',
                          transform(algorithm.key, 'encode', sample,
                                    default_params(algorithm.key) |
                                    {'password': '测试密码', 'iterations': 10000}),
                          params)
            except ValueError:
                pass
            else:
                raise AssertionError(f'wrong password accepted: {algorithm.key}')
    for kdf, iterations, scrypt_n in (
            ('pbkdf2', 0xffffffff, 0), ('scrypt', 0, 0xffffffff)):
        try:
            _derive_key('pw', b'salt', kdf, iterations, scrypt_n, 32)
        except ValueError:
            pass
        else:
            raise AssertionError(f'unsafe KDF parameters accepted: {kdf}')
    assert default_algorithm('compression') == 'zlib'
    assert algorithms('encryption', 'classic')[0].key == 'xor'
    assert set(ALGORITHM_BY_KEY) == {item.key for item in ALGORITHMS}
    print(f'CODECBOX_TRANSFORM_SELFTEST_OK {tested}')
    return tested


if __name__ == '__main__':
    _self_test()
