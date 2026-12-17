# -*- coding: utf-8 -*-
"""codecBox 格式与标准库转换引擎。"""
import ast
import base64
import bz2
import codecs
import configparser
import csv
import datetime
import difflib
import gzip
import hashlib
import hmac
import html
import io
import ipaddress
import json
import keyword
import lzma
import plistlib
import pprint
import quopri
import re
import struct
import tarfile
import textwrap
import urllib.parse
import uuid
import xml.sax.saxutils as xml_sax
import zipfile
import zlib
from collections import namedtuple

try:
    import yaml
except ImportError:
    yaml = None

try:
    import tomllib
except ImportError:
    tomllib = None

try:
    import toml
except ImportError:
    toml = None

__all__ = (
    'Parameter', 'Operation', 'Sample', 'Format', 'GROUPS', 'FORMAT_GROUPS',
    'FORMAT_GROUP_LABELS', 'FORMAT_GROUP_BY_LABEL', 'DEFAULT_FORMAT_GROUP',
    'MAX_ARCHIVE_SIZE', 'OPERATIONS', 'BY_KEY', 'REVERSE_KEYS',
    'DEFAULT_SAMPLE', 'SAMPLES', 'FORMATS', 'FORMAT_BY_KEY', 'FORMAT_LABELS',
    'decode_input', 'binary_dump', 'encode_output', 'get_operation',
    'reverse_operation', 'sample_for', 'operations', 'convert', 'formats',
    'parse_format', 'encode_format', 'convert_formats', 'sample_for_format',
    'yaml', 'toml', 'tomllib',
)

Parameter = namedtuple('Parameter', 'key label default kind', defaults=('text',))
Operation = namedtuple(
    'Operation',
    'key group label help fn input_kind output_kind default_input '
    'default_output params aux_label',
    defaults=('text', 'text', 'text', 'text', (), ''))
Sample = namedtuple('Sample', 'text auxiliary params', defaults=('', ()))
Format = namedtuple('Format', 'key label kind parse_key encode_key sample_key')

GROUPS = ('字符编码', '文本转义', '字节编码与加密', '结构化数据',
          '压缩与封装', '二进制工具', '标准库工具')
FORMAT_GROUPS = (
    ('text', '文本与转义'),
    ('structured', '结构化数据'),
    ('bytes', '字节表示'),
)
FORMAT_GROUP_LABELS = dict(FORMAT_GROUPS)
FORMAT_GROUP_BY_LABEL = {label: key for key, label in FORMAT_GROUPS}
DEFAULT_FORMAT_GROUP = 'structured'
MAX_ARCHIVE_SIZE = 64 * 1024 * 1024
_OPERATIONS = []
_ESCAPES = {'n': '\n', 'r': '\r', 't': '\t', 'b': '\b', 'f': '\f',
            'v': '\v', 'a': '\a', '\\': '\\', '"': '"', "'": "'", '/': '/'}


def _add(key, group, label, help_text, fn, **kwargs):
    _OPERATIONS.append(Operation(key, group, label, help_text, fn, **kwargs))


def _text(data):
    if isinstance(data, bytes):
        try:
            return data.decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ValueError('输入字节不是有效的 UTF-8 文本') from exc
    if isinstance(data, str):
        return data
    raise TypeError('输入必须是文本或字节')


def _bytes(data):
    return data if isinstance(data, bytes) else _text(data).encode('utf-8')


def _hex_bytes(data):
    if isinstance(data, bytes):
        return data
    compact = re.sub(r'(?i)0x', '', _text(data))
    compact = re.sub(r'[\s,:;\-_]', '', compact)
    if not re.fullmatch(r'(?:[0-9a-fA-F]{2})*', compact):
        raise ValueError('十六进制输入必须由完整字节对组成')
    return bytes.fromhex(compact)


def _base64_bytes(data, urlsafe=False):
    if isinstance(data, bytes):
        return data
    compact = ''.join(_text(data).split())
    try:
        return base64.b64decode(compact, altchars=b'-_' if urlsafe else None,
                                validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError('Base64 输入无效') from exc


def _dump_bytes(text):
    source = _text(text)
    if not source.strip() or source.strip() == '(空字节序列)':
        return b''
    result = bytearray()
    expected = 0
    for line_number, line in enumerate(source.splitlines(), 1):
        if not line.strip():
            continue
        match = re.fullmatch(r'([0-9a-fA-F]{8})  (.*?)  \|(.*)\|', line)
        if match is None:
            raise ValueError(f'第 {line_number} 行不是有效的二进制转储')
        offset = int(match.group(1), 16)
        if offset != expected:
            raise ValueError(f'第 {line_number} 行偏移不连续')
        tokens = match.group(2).split()
        if not tokens or any(not re.fullmatch(r'[0-9a-fA-F]{2}', token)
                             for token in tokens):
            raise ValueError(f'第 {line_number} 行含有无效十六进制字节')
        chunk = bytes.fromhex(''.join(tokens))
        if len(match.group(3)) != len(chunk):
            raise ValueError(f'第 {line_number} 行 ASCII 列长度不匹配')
        result.extend(chunk)
        expected += len(chunk)
    return bytes(result)


def decode_input(text, mode='text'):
    if mode == 'text':
        return text
    if mode == 'hex':
        return _hex_bytes(text)
    if mode == 'base64':
        return _base64_bytes(text)
    if mode == 'dump':
        return _dump_bytes(text)
    raise ValueError(f'未知输入格式：{mode}')


def binary_dump(data, width=16):
    data = _bytes(data)
    if not data:
        return '(空字节序列)'
    lines = []
    for start in range(0, len(data), width):
        chunk = data[start:start + width]
        hexes = ' '.join(f'{value:02x}' for value in chunk)
        ascii_text = ''.join(chr(value) if 32 <= value <= 126 else '.'
                             for value in chunk)
        lines.append(f'{start:08x}  {hexes:<{width * 3 - 1}}  |{ascii_text}|')
    return '\n'.join(lines)


def encode_output(data, mode='text'):
    if mode == 'text':
        return _text(data)
    raw = _bytes(data)
    if mode == 'hex':
        return raw.hex(' ')
    if mode == 'base64':
        return base64.b64encode(raw).decode('ascii')
    if mode == 'dump':
        return binary_dump(raw)
    raise ValueError(f'未知输出格式：{mode}')


def _hex_encode(data, encoding):
    return _text(data).encode(encoding).hex(' ')


def _hex_decode(data, encoding):
    return _hex_bytes(data).decode(encoding)


def _utf8_decode(data, auxiliary, params):
    return _bytes(data).decode('utf-8')


def _unicode_escape(text):
    result = []
    for char in _text(text):
        code = ord(char)
        if char == '\\':
            result.append('\\\\')
        elif char in '\n\r\t\b\f\v\a':
            result.append({'\n': '\\n', '\r': '\\r', '\t': '\\t',
                           '\b': '\\b', '\f': '\\f', '\v': '\\v',
                           '\a': '\\a'}[char])
        elif 32 <= code < 127:
            result.append(char)
        elif code <= 0xffff:
            result.append(f'\\u{code:04x}')
        else:
            result.append(f'\\U{code:08x}')
    return ''.join(result)


def _unicode_unescape(text):
    source = _text(text)
    result = []
    index = 0
    while index < len(source):
        char = source[index]
        if char != '\\':
            result.append(char)
            index += 1
            continue
        index += 1
        if index >= len(source):
            raise ValueError('Unicode 转义末尾存在孤立反斜杠')
        code = source[index]
        if code in _ESCAPES:
            result.append(_ESCAPES[code])
            index += 1
            continue
        if code in ('u', 'U', 'x'):
            size = {'u': 4, 'U': 8, 'x': 2}[code]
            digits = source[index + 1:index + 1 + size]
            if len(digits) != size or not re.fullmatch(r'[0-9a-fA-F]+', digits):
                raise ValueError(f'无效的 \\{code} 转义')
            value = int(digits, 16)
            index += size + 1
            if 0xd800 <= value <= 0xdbff:
                if source[index:index + 2] != '\\u':
                    raise ValueError('存在未配对的高代理项')
                low_digits = source[index + 2:index + 6]
                if not re.fullmatch(r'[0-9a-fA-F]{4}', low_digits):
                    raise ValueError('无效的低代理项')
                low = int(low_digits, 16)
                if not 0xdc00 <= low <= 0xdfff:
                    raise ValueError('存在未配对的高代理项')
                value = 0x10000 + ((value - 0xd800) << 10) + low - 0xdc00
                index += 6
            elif 0xdc00 <= value <= 0xdfff:
                raise ValueError('存在未配对的低代理项')
            result.append(chr(value))
            continue
        result.append('\\' + code)
        index += 1
    return ''.join(result)


def _base_encode(data, encoder):
    return encoder(_bytes(data)).decode('ascii')


def _base_decode(data, decoder, urlsafe=False):
    if decoder is base64.b64decode:
        return _base64_bytes(data, urlsafe=urlsafe)
    return decoder(_text(data))


def _xor(data, auxiliary, params):
    key = _text(auxiliary).encode('utf-8')
    if not key:
        raise ValueError('XOR 密钥不能为空')
    raw = _bytes(data)
    return bytes(value ^ key[index % len(key)] for index, value in enumerate(raw))


def _json_value(text):
    return json.loads(_text(text))


def _json_pretty(text, auxiliary, params):
    return json.dumps(_json_value(text), ensure_ascii=False,
                      indent=params['indent'])


def _json_minify(text, auxiliary, params):
    return json.dumps(_json_value(text), ensure_ascii=False,
                      separators=(',', ':'))


def _json_to_python(text, auxiliary, params):
    name = params['name'].strip()
    if not name.isidentifier() or keyword.iskeyword(name):
        raise ValueError('Python 变量名必须是合法标识符且不能是关键字')
    value = pprint.pformat(_json_value(text), width=88, indent=params['indent'],
                           sort_dicts=False)
    return f'{name} = {value}\n'


def _python_to_json(text, auxiliary, params):
    source = _text(text).strip()
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError('Python 输入存在语法错误') from exc
    if len(tree.body) == 1 and isinstance(tree.body[0], ast.Assign):
        statement = tree.body[0]
        if len(statement.targets) != 1 or not isinstance(
                statement.targets[0], ast.Name):
            raise ValueError('只支持单个变量赋值或 Python 字面量')
        value = ast.literal_eval(statement.value)
    else:
        value = ast.literal_eval(source)
    try:
        return json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    except (TypeError, ValueError) as exc:
        raise ValueError(f'Python 字面量无法转换为 JSON：{exc}') from exc


def _json_to_yaml(text, auxiliary, params):
    if yaml is None:
        raise ValueError('JSON → YAML 需要安装 PyYAML：python -m pip install pyyaml')
    return yaml.safe_dump(_json_value(text), allow_unicode=True,
                          sort_keys=False, default_flow_style=False)


def _yaml_to_json(text, auxiliary, params):
    if yaml is None:
        raise ValueError('YAML → JSON 需要安装 PyYAML：python -m pip install pyyaml')
    value = yaml.safe_load(_text(text))
    try:
        return json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    except TypeError as exc:
        raise ValueError('YAML 含有 JSON 不支持的数据类型') from exc


def _toml_load(text):
    if tomllib is not None:
        return tomllib.loads(text)
    if toml is not None:
        return toml.loads(text)
    raise ValueError('TOML → JSON 需要 Python 3.11+ 或安装 toml 库')


def _toml_to_json(text, auxiliary, params):
    value = _toml_load(_text(text))
    try:
        return json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    except TypeError as exc:
        raise ValueError('TOML 含有 JSON 不支持的数据类型（如日期时间）') from exc


def _json_to_toml(text, auxiliary, params):
    if toml is None:
        raise ValueError('JSON → TOML 需要安装 toml 库：python -m pip install toml')
    value = _json_value(text)
    if not isinstance(value, dict):
        raise ValueError('TOML 根节点必须是对象/字典')
    try:
        return toml.dumps(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'JSON 数据无法表示为 TOML：{exc}') from exc


def _compress(data, compressor, auxiliary, params):
    level = params['level']
    if compressor is gzip:
        return gzip.compress(_bytes(data), compresslevel=level, mtime=0)
    if compressor is lzma.compress:
        return lzma.compress(_bytes(data), preset=level)
    return compressor(_bytes(data), level)


def _decompress(data, decompressor, auxiliary, params):
    return decompressor(_bytes(data))


def _struct_pack(text, auxiliary, params):
    fmt = params['format'].strip()
    if not fmt:
        raise ValueError('struct 格式不能为空')
    source = _text(text).strip()
    if not source:
        raise ValueError('struct 打包值不能为空')
    try:
        values = ast.literal_eval('[' + source + ']')
    except (SyntaxError, ValueError) as exc:
        raise ValueError('打包值请输入 Python 字面量，用逗号分隔') from exc
    if not isinstance(values, (list, tuple)):
        raise ValueError('struct 打包值必须是列表')
    return struct.pack(fmt, *values)


def _struct_unpack(data, auxiliary, params):
    fmt = params['format'].strip()
    if not fmt:
        raise ValueError('struct 格式不能为空')
    values = struct.unpack(fmt, _bytes(data))
    lines = [f'格式：{fmt}', f'字节数：{struct.calcsize(fmt)}', '结果：']
    lines.extend(f'[{index}] {value!r}' for index, value in enumerate(values))
    return '\n'.join(lines)


def _bool_value(value, label):
    normalized = str(value).strip().lower()
    if normalized in ('1', 'true', 'yes', '是', '开启'):
        return True
    if normalized in ('0', 'false', 'no', '否', '关闭'):
        return False
    raise ValueError(f'{label}必须是 是/否')


def _delimiter(value):
    delimiter = str(value)
    if len(delimiter) != 1 or delimiter in '\r\n':
        raise ValueError('CSV 分隔符必须是单个非换行字符')
    return delimiter


def _byteorder(value):
    order = str(value).strip().lower()
    if order not in ('little', 'big'):
        raise ValueError('字节序必须是 little 或 big')
    return order


def _ip_version(value):
    version = str(value).strip().lower()
    if version in ('auto', '自动', ''):
        return None
    if version not in ('4', '6'):
        raise ValueError('IP 版本必须是 4、6 或 auto')
    return int(version)


def _hash_bytes(data, algorithm, params):
    digest = hashlib.new(algorithm, _bytes(data)).digest()
    output = str(params['format']).strip().lower()
    if output == 'hex':
        return digest.hex()
    if output == 'base64':
        return base64.b64encode(digest).decode('ascii')
    raise ValueError('摘要格式必须是 hex 或 base64')


def _hmac_bytes(data, auxiliary, params):
    key = _text(auxiliary).encode('utf-8')
    if not key:
        raise ValueError('HMAC 密钥不能为空')
    digest = hmac.new(key, _bytes(data), hashlib.sha256).digest()
    output = str(params['format']).strip().lower()
    if output == 'hex':
        return digest.hex()
    if output == 'base64':
        return base64.b64encode(digest).decode('ascii')
    raise ValueError('摘要格式必须是 hex 或 base64')


def _checksum(data, function, params):
    value = function(_bytes(data))
    output = str(params['format']).strip().lower()
    if output == 'hex':
        return f'{value:08x}'
    if output == 'dec':
        return str(value)
    raise ValueError('校验值格式必须是 hex 或 dec')


def _idna_encode(text, auxiliary, params):
    domain = _text(text).strip()
    trailing = domain.endswith('.')
    core = domain[:-1] if trailing else domain
    if not core or any(char.isspace() for char in core) or '://' in core:
        raise ValueError('请输入不含空白的域名')
    encoded = core.encode('idna').decode('ascii')
    return encoded + '.' if trailing else encoded


def _idna_decode(text, auxiliary, params):
    domain = _text(text).strip()
    trailing = domain.endswith('.')
    core = domain[:-1] if trailing else domain
    if not core:
        raise ValueError('请输入 Punycode 域名')
    decoded = core.encode('ascii').decode('idna')
    return decoded + '.' if trailing else decoded


def _csv_to_json(text, auxiliary, params):
    delimiter = _delimiter(params['delimiter'])
    has_header = _bool_value(params['header'], '表头')
    reader = csv.reader(io.StringIO(_text(text)), delimiter=delimiter)
    rows = [row for row in reader if row]
    if not rows:
        return '[]\n'
    if has_header:
        headers = rows[0]
        if any(not name for name in headers) or len(set(headers)) != len(headers):
            raise ValueError('CSV 表头不能为空或重复')
        records = []
        for line_number, row in enumerate(rows[1:], 2):
            if len(row) != len(headers):
                raise ValueError(f'CSV 第 {line_number} 行字段数与表头不一致')
            records.append(dict(zip(headers, row)))
    else:
        width = max(len(row) for row in rows)
        headers = [f'column{index + 1}' for index in range(width)]
        records = [dict(zip(headers, row + [''] * (width - len(row))))
                   for row in rows]
    return json.dumps(records, ensure_ascii=False, indent=2) + '\n'


def _json_to_csv(text, auxiliary, params):
    delimiter = _delimiter(params['delimiter'])
    value = _json_value(text)
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError('JSON 根节点必须是由对象组成的数组')
    if not value:
        return ''
    headers = list(dict.fromkeys(key for item in value for key in item))
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=headers, delimiter=delimiter,
                            lineterminator='\n', extrasaction='ignore')
    writer.writeheader()
    writer.writerows(value)
    return output.getvalue()


def _ini_scalar(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if value is None:
        return ''
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return str(value)


def _json_to_ini(text, auxiliary, params):
    value = _json_value(text)
    if not isinstance(value, dict):
        raise ValueError('INI 对应的 JSON 根节点必须是对象')
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    for key, item in value.items():
        if not str(key).strip():
            raise ValueError('INI 节名不能为空')
        if isinstance(item, dict):
            if key == 'DEFAULT':
                section = parser['DEFAULT']
            else:
                if not parser.has_section(str(key)):
                    parser.add_section(str(key))
                section = parser[str(key)]
            for option, option_value in item.items():
                section[str(option)] = _ini_scalar(option_value)
        else:
            parser['DEFAULT'][str(key)] = _ini_scalar(item)
    output = io.StringIO()
    parser.write(output)
    return output.getvalue()


def _ini_to_json(text, auxiliary, params):
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        parser.read_string(_text(text))
    except configparser.Error as exc:
        raise ValueError(f'INI 输入无效：{exc}') from exc
    value = dict(parser.defaults())
    value.update({section: dict(parser.items(section, raw=True))
                  for section in parser.sections()})
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def _plist_to_json(text, auxiliary, params):
    try:
        value = plistlib.loads(_bytes(text))
        return json.dumps(value, ensure_ascii=False, indent=2) + '\n'
    except (TypeError, ValueError, plistlib.InvalidFileException) as exc:
        raise ValueError(f'Plist 无效或含有 JSON 不支持的类型：{exc}') from exc


def _json_to_plist(text, auxiliary, params):
    value = _json_value(text)
    try:
        return plistlib.dumps(value, fmt=plistlib.FMT_XML,
                              sort_keys=False).decode('utf-8')
    except (TypeError, ValueError) as exc:
        raise ValueError(f'JSON 无法表示为 Plist：{exc}') from exc


def _json_to_query(text, auxiliary, params):
    value = _json_value(text)
    if not isinstance(value, dict):
        raise ValueError('查询字符串对应的 JSON 根节点必须是对象')
    return urllib.parse.urlencode(value, doseq=True, encoding='utf-8', errors='strict')


def _query_to_json(text, auxiliary, params):
    try:
        value = urllib.parse.parse_qs(
            _text(text), keep_blank_values=True, encoding='utf-8', errors='strict')
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f'查询字符串无效：{exc}') from exc
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def _json_to_jsonl(text, auxiliary, params):
    value = _json_value(text)
    if not isinstance(value, list):
        raise ValueError('JSON Lines 对应的 JSON 根节点必须是数组')
    return ''.join(json.dumps(item, ensure_ascii=False, separators=(',', ':')) + '\n'
                   for item in value)


def _jsonl_to_json(text, auxiliary, params):
    values = []
    for line_number, line in enumerate(_text(text).splitlines(), 1):
        if not line.strip():
            continue
        try:
            values.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f'JSON Lines 第 {line_number} 行无效：{exc.msg}') from exc
    return json.dumps(values, ensure_ascii=False, indent=2) + '\n'


def _wrap_text(text, auxiliary, params):
    width = int(params['width'])
    if width <= 0:
        raise ValueError('换行宽度必须为正数')
    return textwrap.fill(_text(text), width=width)


def _unified_diff(text, auxiliary, params):
    parts = _text(text).split('\n---\n', 1)
    if len(parts) != 2:
        raise ValueError('请用单独一行 --- 分隔修改前后文本')
    context = int(params['context'])
    if context < 0:
        raise ValueError('上下文行数不能为负数')
    lines = difflib.unified_diff(
        parts[0].splitlines(), parts[1].splitlines(),
        fromfile='before', tofile='after', n=context, lineterm='')
    return '\n'.join(lines)


def _uuid_to_bytes(text, auxiliary, params):
    try:
        return uuid.UUID(_text(text).strip()).bytes
    except (ValueError, AttributeError) as exc:
        raise ValueError('UUID 输入无效') from exc


def _uuid_from_bytes(data, auxiliary, params):
    raw = _bytes(data)
    if len(raw) != 16:
        raise ValueError('UUID 必须正好是 16 字节')
    return str(uuid.UUID(bytes=raw))


def _ip_to_integer(text, auxiliary, params):
    version = _ip_version(params['version'])
    try:
        address = ipaddress.ip_address(_text(text).strip())
    except ValueError as exc:
        raise ValueError('IP 地址输入无效') from exc
    if version is not None and address.version != version:
        raise ValueError(f'输入不是 IPv{version} 地址')
    return str(int(address))


def _integer_to_ip(text, auxiliary, params):
    version = _ip_version(params['version'])
    try:
        value = int(_text(text).strip(), 0)
    except ValueError as exc:
        raise ValueError('IP 整数输入无效') from exc
    if version is None:
        version = 4 if 0 <= value < 2**32 else 6
    cls = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address
    try:
        return str(cls(value))
    except ipaddress.AddressValueError as exc:
        raise ValueError(f'整数超出 IPv{version} 范围') from exc


def _datetime_to_unix(text, auxiliary, params):
    source = _text(text).strip()
    try:
        value = datetime.datetime.fromisoformat(source.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('请输入 ISO 8601 日期时间') from exc
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    timestamp = value.timestamp()
    return f'{timestamp:.9f}'.rstrip('0').rstrip('.')


def _unix_to_datetime(text, auxiliary, params):
    try:
        timestamp = float(_text(text).strip())
        value = datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc)
    except (ValueError, OverflowError, OSError) as exc:
        raise ValueError('Unix 时间戳输入无效或超出范围') from exc
    return value.isoformat().replace('+00:00', 'Z')


def _archive_name(value):
    name = str(value).strip().replace('\\', '/')
    if not name or name.startswith('/') or any(part in ('', '..') for part in name.split('/')):
        raise ValueError('归档文件名必须是非空相对路径，且不能包含 ..')
    return name


def _zip_pack(data, auxiliary, params):
    name = _archive_name(params['name'])
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o600 << 16
        archive.writestr(info, _bytes(data))
    return output.getvalue()


def _zip_unpack(data, auxiliary, params):
    raw = _bytes(data)
    try:
        with zipfile.ZipFile(io.BytesIO(raw), 'r') as archive:
            members = [info for info in archive.infolist() if not info.is_dir()]
            if len(members) != 1:
                raise ValueError('ZIP 必须正好包含一个文件')
            if members[0].file_size > MAX_ARCHIVE_SIZE:
                raise ValueError(f'ZIP 单文件解压上限为 {MAX_ARCHIVE_SIZE} 字节')
            return archive.read(members[0])
    except zipfile.BadZipFile as exc:
        raise ValueError('ZIP 输入无效') from exc


def _tar_pack(data, auxiliary, params):
    name = _archive_name(params['name'])
    raw = _bytes(data)
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w') as archive:
        info = tarfile.TarInfo(name)
        info.size = len(raw)
        info.mtime = 0
        info.mode = 0o600
        archive.addfile(info, io.BytesIO(raw))
    return output.getvalue()


def _tar_unpack(data, auxiliary, params):
    raw = _bytes(data)
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:*') as archive:
            members = [info for info in archive.getmembers() if info.isfile()]
            if len(members) != 1:
                raise ValueError('TAR 必须正好包含一个普通文件')
            if members[0].size > MAX_ARCHIVE_SIZE:
                raise ValueError(f'TAR 单文件解压上限为 {MAX_ARCHIVE_SIZE} 字节')
            stream = archive.extractfile(members[0])
            if stream is None:
                raise ValueError('无法读取 TAR 文件')
            return stream.read()
    except tarfile.TarError as exc:
        raise ValueError('TAR 输入无效') from exc


def _bytes_to_bits(data, auxiliary, params):
    bits = [f'{value:08b}' for value in _bytes(data)]
    separator = ' ' if _bool_value(params['spacing'], '字节分组') else ''
    return separator.join(bits)


def _bits_to_bytes(text, auxiliary, params):
    compact = ''.join(_text(text).split())
    if not compact or len(compact) % 8 or not re.fullmatch(r'[01]+', compact):
        raise ValueError('二进制位必须由 0/1 组成，且长度为 8 的倍数')
    return bytes(int(compact[index:index + 8], 2)
                 for index in range(0, len(compact), 8))


def _int_to_bytes(text, auxiliary, params):
    try:
        value = int(_text(text).strip(), 0)
    except ValueError as exc:
        raise ValueError('整数输入无效') from exc
    length = int(params['length'])
    if not 1 <= length <= 1024:
        raise ValueError('字节长度必须在 1～1024 之间')
    signed = _bool_value(params['signed'], '有符号')
    try:
        return value.to_bytes(length, _byteorder(params['byteorder']), signed=signed)
    except OverflowError as exc:
        raise ValueError('整数超出指定字节长度或有符号范围') from exc


def _bytes_to_int(data, auxiliary, params):
    signed = _bool_value(params['signed'], '有符号')
    return str(int.from_bytes(_bytes(data), _byteorder(params['byteorder']), signed=signed))


_add('utf8_hex', '字符编码', '文本 → UTF-8 Hex',
     '把 Unicode 文本编码为 UTF-8 字节，再按字节显示十六进制。',
     lambda data, aux, params: _hex_encode(data, 'utf-8'))
_add('utf8_unhex', '字符编码', 'UTF-8 Hex → 文本',
     '解析十六进制字节并按 UTF-8 还原文本。',
     lambda data, aux, params: _hex_decode(data, 'utf-8'))
_add('utf8_encode', '字符编码', '文本 → UTF-8 字节',
     '把文本编码为 UTF-8 字节；可按 Hex、Base64 或二进制转储查看。',
     lambda data, aux, params: _bytes(data), output_kind='bytes',
     default_output='hex')
_add('utf8_decode', '字符编码', 'UTF-8 字节 → 文本',
     '把输入字节按 UTF-8 还原；无效字节会给出明确错误。',
     _utf8_decode, input_kind='any', default_input='hex')
_add('unicode_escape', '字符编码', '文本 → Unicode 转义',
     '非 ASCII 字符写成 \\uXXXX 或 \\UXXXXXXXX，控制字符同步转义。',
     lambda data, aux, params: _unicode_escape(data))
_add('unicode_unescape', '字符编码', 'Unicode 转义 → 文本',
     '解析 \\u、\\U、\\x 和常用控制字符转义，支持代理项对。',
     lambda data, aux, params: _unicode_unescape(data))
_add('idna_encode', '字符编码', 'Unicode 域名 → IDNA/Punycode',
     '使用 Python 内置 IDNA 编解码器转换国际化域名。', _idna_encode)
_add('idna_decode', '字符编码', 'IDNA/Punycode → Unicode 域名',
     '把 ASCII Punycode 域名还原为 Unicode。', _idna_decode)
_add('rot13', '字符编码', 'ROT13 文本轮换',
     '使用标准库 codecs 的 rot_13 编解码器；仅对 ASCII 字母轮换。',
     lambda data, aux, params: codecs.encode(_text(data), 'rot_13'))
for _encoding, _label in (('utf-16-le', 'UTF-16 LE'), ('utf-16-be', 'UTF-16 BE'),
                          ('utf-32-le', 'UTF-32 LE'), ('utf-32-be', 'UTF-32 BE')):
    _key = _encoding.replace('-', '')
    _add(_key + '_hex', '字符编码', f'文本 → {_label} Hex',
         f'按 {_label} 编码并显示字节十六进制。',
         lambda data, aux, params, encoding=_encoding:
         _hex_encode(data, encoding))
    _add(_key + '_unhex', '字符编码', f'{_label} Hex → 文本',
         f'解析十六进制字节并按 {_label} 还原文本。',
         lambda data, aux, params, encoding=_encoding:
         _hex_decode(data, encoding))
_add('url_encode', '文本转义', 'URL 百分号编码',
     '把文本编码为 URL 路径/查询组件，空格转为 %20。',
     lambda data, aux, params: urllib.parse.quote(_text(data), safe=''))
_add('url_decode', '文本转义', 'URL 百分号解码',
     '把 %XX 百分号序列还原为 UTF-8 文本。',
     lambda data, aux, params: urllib.parse.unquote(
         _text(data), encoding='utf-8', errors='strict'))
_add('html_escape', '文本转义', 'HTML 实体编码',
     '转义 HTML 中的 &、<、>、引号等字符。',
     lambda data, aux, params: html.escape(_text(data), quote=True))
_add('html_unescape', '文本转义', 'HTML 实体解码',
     '把 &amp;、&#...; 等 HTML 实体还原为字符。',
     lambda data, aux, params: html.unescape(_text(data)))
_add('xml_escape', '文本转义', 'XML 实体编码',
     '使用 xml.sax.saxutils 转义 XML 中的 &、<、> 等字符。',
     lambda data, aux, params: xml_sax.escape(_text(data)))
_add('xml_unescape', '文本转义', 'XML 实体解码',
     '还原 XML 实体及引号实体。',
     lambda data, aux, params: xml_sax.unescape(
         _text(data), {'&quot;': '"', '&apos;': "'"}))

_add('base64_encode', '字节编码与加密', '字节/文本 → Base64',
     '把 UTF-8 文本或输入字节编码为标准 Base64。',
     lambda data, aux, params: _base_encode(data, base64.b64encode),
     input_kind='any')
_add('base64_decode', '字节编码与加密', 'Base64 → 字节',
     '解码标准 Base64；结果可能不是文本，可切换 Hex 或转储查看。',
     lambda data, aux, params: _base_decode(data, base64.b64decode),
     output_kind='bytes', default_output='hex')
_add('base64url_encode', '字节编码与加密', '字节/文本 → Base64URL',
     '使用 - 和 _ 替代 + 和 /，适合 URL 与文件名。',
     lambda data, aux, params: _base_encode(data, base64.urlsafe_b64encode),
     input_kind='any')
_add('base64url_decode', '字节编码与加密', 'Base64URL → 字节',
     '解码 URL 安全 Base64。',
     lambda data, aux, params: _base_decode(
         data, base64.b64decode, urlsafe=True),
     output_kind='bytes', default_output='hex')
_add('base32_encode', '字节编码与加密', '字节/文本 → Base32',
     '按 RFC 4648 标准 Base32 编码。',
     lambda data, aux, params: _base_encode(data, base64.b32encode),
     input_kind='any')
_add('base32_decode', '字节编码与加密', 'Base32 → 字节',
     '解码标准 Base32。',
     lambda data, aux, params: _base_decode(data, base64.b32decode),
     output_kind='bytes', default_output='hex')
_add('ascii85_encode', '字节编码与加密', '字节/文本 → Ascii85',
     '使用 ASCII 85 字符集编码字节。',
     lambda data, aux, params: _base_encode(data, base64.a85encode),
     input_kind='any')
_add('ascii85_decode', '字节编码与加密', 'Ascii85 → 字节',
     '解码 Ascii85；支持 <~ ~> 包装。',
     lambda data, aux, params: _base_decode(data, base64.a85decode),
     output_kind='bytes', default_output='hex')
_add('quoted_printable', '字节编码与加密', '字节/文本 → Quoted-Printable',
     '使用标准库 quopri 编码，适合邮件与只允许 ASCII 的通道。',
     lambda data, aux, params: quopri.encodestring(
         _bytes(data), quotetabs=_bool_value(params['quotetabs'], '编码制表符'),
         header=False).decode('ascii'),
     input_kind='any', params=(Parameter('quotetabs', '编码制表符', '否'),))
_add('quoted_printable_decode', '字节编码与加密', 'Quoted-Printable → 字节',
     '使用 quopri 解码 =XX 转义。',
     lambda data, aux, params: quopri.decodestring(_bytes(data)),
     output_kind='bytes', default_output='hex')
_add('base16_encode', '字节编码与加密', '字节/文本 → Base16',
     '按 RFC 4648 输出大写 Base16。',
     lambda data, aux, params: _base_encode(data, base64.b16encode),
     input_kind='any')
_add('base16_decode', '字节编码与加密', 'Base16 → 字节',
     '解码 Base16，允许大小写字母。',
     lambda data, aux, params: base64.b16decode(
         ''.join(_text(data).split()), casefold=True),
     output_kind='bytes', default_output='hex')
_add('hex_encode', '字节编码与加密', '字节/文本 → Hex',
     '把输入字节写成带空格分组的十六进制。',
     lambda data, aux, params: _bytes(data).hex(' '), input_kind='any')
_add('hex_decode', '字节编码与加密', 'Hex → 字节',
     '解析带空格、冒号或连字符分隔的十六进制字节。',
     lambda data, aux, params: _hex_bytes(data),
     output_kind='bytes', default_output='hex')
_add('xor_encode', '字节编码与加密', 'XOR 教学加密',
     '字节与循环 UTF-8 密钥逐位异或；仅用于学习，不是安全加密。',
     _xor, input_kind='any', output_kind='bytes', default_output='base64',
     aux_label='XOR 密钥')
_add('xor_decode', '字节编码与加密', 'XOR 教学解密',
     '默认读取 Base64，并使用相同密钥还原 XOR 结果。',
     _xor, input_kind='any', output_kind='bytes', default_input='base64',
     default_output='text', aux_label='XOR 密钥')

_add('json_pretty', '结构化数据', 'JSON 格式化',
     '解析 JSON 并输出可读缩进，保留中文字符。',
     _json_pretty, params=(Parameter('indent', '缩进空格', '2', 'int'),))
_add('json_minify', '结构化数据', 'JSON 压缩',
     '解析 JSON 并移除无意义空白，保留字符串内容。',
     _json_minify)
_add('json_to_python', '结构化数据', 'JSON → Python 构建代码',
     '生成合法赋值代码；对象/数组转为 dict/list，不执行输入代码。',
     _json_to_python, params=(Parameter('name', '变量名', 'data'),
                             Parameter('indent', '缩进空格', '4', 'int')))
_add('python_to_json', '结构化数据', 'Python 字面量 → JSON',
     '用 ast.literal_eval 解析字典/列表字面量，不执行任意代码。',
     _python_to_json)
_add('json_to_yaml', '结构化数据', 'JSON → YAML',
     '需要 PyYAML；保留中文与对象顺序。', _json_to_yaml)
_add('yaml_to_json', '结构化数据', 'YAML → JSON',
     '需要 PyYAML；使用 safe_load，不构造任意 Python 对象。', _yaml_to_json)
_add('json_to_toml', '结构化数据', 'JSON → TOML',
     '需要 toml 库；JSON 根节点必须是对象，null 等需可表示。', _json_to_toml)
_add('toml_to_json', '结构化数据', 'TOML → JSON',
     '优先使用标准库 tomllib；日期时间等非 JSON 类型会明确报错。',
     _toml_to_json)
_add('csv_to_json', '结构化数据', 'CSV → JSON',
     '使用 csv.DictReader；字段值保留为字符串，可配置分隔符和表头。',
     _csv_to_json, params=(Parameter('delimiter', '分隔符', ','),
                          Parameter('header', '首行是表头', '是')))
_add('json_to_csv', '结构化数据', 'JSON → CSV',
     '把对象数组写为 CSV；字段取并集，缺失值写为空。',
     _json_to_csv, params=(Parameter('delimiter', '分隔符', ','),))
_add('ini_to_json', '结构化数据', 'INI → JSON',
     '使用 configparser 读取节和选项；所有值保留为字符串。', _ini_to_json)
_add('json_to_ini', '结构化数据', 'JSON → INI',
     '对象对应 INI 节；标量位于 DEFAULT，列表/对象编码为 JSON 文本。',
     _json_to_ini)
_add('plist_to_json', '结构化数据', 'Plist → JSON',
     '使用 plistlib 读取 XML 或二进制 Plist；日期/字节等非 JSON 类型会报错。',
     _plist_to_json, input_kind='any', default_input='text')
_add('json_to_plist', '结构化数据', 'JSON → XML Plist',
     '使用 plistlib 输出可读 XML Plist。', _json_to_plist)
_add('query_to_json', '结构化数据', 'URL 查询字符串 → JSON',
     '使用 urllib.parse.parse_qs；重复参数保留为数组。', _query_to_json)
_add('json_to_query', '结构化数据', 'JSON → URL 查询字符串',
     '使用 urllib.parse.urlencode；数组会展开为重复参数。', _json_to_query)
_add('jsonl_to_json', '结构化数据', 'JSON Lines → JSON 数组',
     '逐行解析非空 JSON，错误会指出行号。', _jsonl_to_json)
_add('json_to_jsonl', '结构化数据', 'JSON 数组 → JSON Lines',
     '每个数组元素输出为一行紧凑 JSON。', _json_to_jsonl)

for _key, _label, _compressor, _decompressor, _default in (
        ('zlib', 'zlib', zlib.compress, zlib.decompress, '9'),
        ('gzip', 'gzip', gzip.compress, gzip.decompress, '9'),
        ('bz2', 'bz2', bz2.compress, bz2.decompress, '9'),
        ('lzma', 'lzma', lzma.compress, lzma.decompress, '6')):
    _add(_key + '_compress', '压缩与封装', f'文本/字节 → {_label} + Base64',
         f'使用 {_label} 压缩并输出 Base64，便于文本传输。',
         lambda data, aux, params, compressor=_compressor:
         _compress(data, compressor, aux, params),
         input_kind='any', output_kind='bytes', default_output='base64',
         params=(Parameter('level', '压缩级别', _default, 'int'),))
    _add(_key + '_decompress', '压缩与封装', f'{_label} + Base64 → 原始数据',
         f'默认把 Base64 文本解码为 {_label} 字节并解压。',
         lambda data, aux, params, decompressor=_decompressor:
         _decompress(data, decompressor, aux, params),
         input_kind='any', output_kind='bytes', default_input='base64',
         default_output='text')
_add('zip_pack', '压缩与封装', '单文件 → ZIP + Base64',
     '使用 zipfile 在内存中打包一个文件，不解压到磁盘。', _zip_pack,
     input_kind='any', output_kind='bytes', default_output='base64',
     params=(Parameter('name', '归档文件名', 'sample.txt'),))
_add('zip_unpack', '压缩与封装', 'ZIP + Base64 → 单文件',
     '读取恰好一个文件的 ZIP；限制解压上限为 64 MiB。', _zip_unpack,
     input_kind='any', default_input='base64')
_add('tar_pack', '压缩与封装', '单文件 → TAR + Base64',
     '使用 tarfile 在内存中生成确定性单文件 TAR。', _tar_pack,
     input_kind='any', output_kind='bytes', default_output='base64',
     params=(Parameter('name', '归档文件名', 'sample.txt'),))
_add('tar_unpack', '压缩与封装', 'TAR + Base64 → 单文件',
     '读取恰好一个普通文件的 TAR；不会写入磁盘。', _tar_unpack,
     input_kind='any', default_input='base64')

_add('struct_pack', '二进制工具', 'struct 打包',
     '格式示例 <i4sh；值用 Python 字面量逗号分隔，如 42, b\'abc\', -3。',
     _struct_pack, output_kind='bytes', default_output='hex',
     params=(Parameter('format', 'struct 格式', '<i4sh'),))
_add('struct_unpack', '二进制工具', 'struct 解包',
     '按格式解释字节并列出全部字段；字节数必须与格式匹配。',
     _struct_unpack, input_kind='any', default_input='hex',
     params=(Parameter('format', 'struct 格式', '<i4sh'),))
_add('binary_dump', '二进制工具', '二进制转储查看',
     '显示偏移、十六进制字节与可打印 ASCII；输入可选文本、Hex 或 Base64。',
     lambda data, aux, params: binary_dump(data), input_kind='any',
     default_input='text')
_add('binary_undump', '二进制工具', '二进制转储 → 字节',
     '选择二进制转储输入格式，解析偏移、Hex 与 ASCII 列还原字节。',
     lambda data, aux, params: _bytes(data), input_kind='any',
     default_input='dump', output_kind='bytes', default_output='hex')
_add('bytes_to_bits', '二进制工具', '字节 → 二进制位',
     '按字节输出 0/1 位串，可选择字节间空格。', _bytes_to_bits,
     input_kind='any', params=(Parameter('spacing', '字节分组', '是'),))
_add('bits_to_bytes', '二进制工具', '二进制位 → 字节',
     '解析 0/1 位串，每 8 位还原一个字节。', _bits_to_bytes,
     output_kind='bytes', default_output='hex')
_add('int_to_bytes', '二进制工具', '整数 → 定长字节',
     '使用 int.to_bytes，可配置长度、字节序和符号。', _int_to_bytes,
     output_kind='bytes', default_output='hex',
     params=(Parameter('length', '字节长度', '4', 'int'),
             Parameter('byteorder', '字节序', 'little'),
             Parameter('signed', '有符号', '否')))
_add('bytes_to_int', '二进制工具', '字节 → 整数',
     '使用 int.from_bytes，可配置字节序和符号。', _bytes_to_int,
     input_kind='any', default_input='hex',
     params=(Parameter('byteorder', '字节序', 'little'),
             Parameter('signed', '有符号', '否')))

for _algorithm, _label in (
        ('md5', 'MD5'), ('sha1', 'SHA-1'), ('sha256', 'SHA-256'),
        ('sha512', 'SHA-512'), ('blake2b', 'BLAKE2b'), ('blake2s', 'BLAKE2s')):
    _add(_algorithm + '_digest', '标准库工具', f'{_label} 摘要',
         f'使用 hashlib.{_algorithm} 计算摘要；MD5/SHA-1 仅用于兼容与教学。',
         lambda data, aux, params, algorithm=_algorithm:
         _hash_bytes(data, algorithm, params),
         input_kind='any', params=(Parameter('format', '输出格式', 'hex'),))
_add('hmac_sha256', '标准库工具', 'HMAC-SHA-256',
     '使用 hmac 计算带密钥消息认证码；密钥不会在结果中显示。', _hmac_bytes,
     input_kind='any', aux_label='HMAC 密钥',
     params=(Parameter('format', '输出格式', 'hex'),))
_add('crc32', '标准库工具', 'CRC-32 校验',
     '使用 zlib.crc32 输出 8 位十六进制或十进制校验值。',
     lambda data, aux, params: _checksum(data, zlib.crc32, params),
     input_kind='any', params=(Parameter('format', '输出格式', 'hex'),))
_add('adler32', '标准库工具', 'Adler-32 校验',
     '使用 zlib.adler32 输出校验值。',
     lambda data, aux, params: _checksum(data, zlib.adler32, params),
     input_kind='any', params=(Parameter('format', '输出格式', 'hex'),))
_add('uuid_to_bytes', '标准库工具', 'UUID → 16 字节',
     '使用 uuid.UUID 输出标准字节序。', _uuid_to_bytes,
     output_kind='bytes', default_output='hex')
_add('uuid_from_bytes', '标准库工具', '16 字节 → UUID',
     '把 16 字节还原为标准 UUID 字符串。', _uuid_from_bytes,
     input_kind='any', default_input='hex')
_add('ip_to_integer', '标准库工具', 'IP 地址 → 整数',
     '使用 ipaddress 转换 IPv4/IPv6 地址。', _ip_to_integer,
     params=(Parameter('version', 'IP 版本', 'auto'),))
_add('integer_to_ip', '标准库工具', '整数 → IP 地址',
     'auto 模式按整数范围选择 IPv4 或 IPv6。', _integer_to_ip,
     params=(Parameter('version', 'IP 版本', 'auto'),))
_add('datetime_to_unix', '标准库工具', 'ISO 时间 → Unix 时间戳',
     'naive 时间按 UTC 处理；支持 Z 和显式时区。', _datetime_to_unix)
_add('unix_to_datetime', '标准库工具', 'Unix 时间戳 → ISO 时间',
     '按 UTC 输出 ISO 8601 时间。', _unix_to_datetime)
_add('textwrap_wrap', '标准库工具', '文本自动换行',
     '使用 textwrap.fill 按指定宽度换行。', _wrap_text,
     params=(Parameter('width', '换行宽度', '24', 'int'),))
_add('textwrap_dedent', '标准库工具', '去除文本公共缩进',
     '使用 textwrap.dedent 去除每行公共前导空白。',
     lambda data, aux, params: textwrap.dedent(_text(data)))
_add('unified_diff', '标准库工具', '生成 Unified Diff',
     '用单独一行 --- 分隔前后文本，再使用 difflib 生成补丁。',
     _unified_diff, params=(Parameter('context', '上下文行数', '3', 'int'),))

OPERATIONS = tuple(_OPERATIONS)
BY_KEY = {operation.key: operation for operation in OPERATIONS}

REVERSE_KEYS = {
    'utf8_hex': 'utf8_unhex', 'utf8_unhex': 'utf8_hex',
    'utf8_encode': 'utf8_decode', 'utf8_decode': 'utf8_encode',
    'unicode_escape': 'unicode_unescape', 'unicode_unescape': 'unicode_escape',
    'idna_encode': 'idna_decode', 'idna_decode': 'idna_encode',
    'rot13': 'rot13',
    'url_encode': 'url_decode', 'url_decode': 'url_encode',
    'html_escape': 'html_unescape', 'html_unescape': 'html_escape',
    'xml_escape': 'xml_unescape', 'xml_unescape': 'xml_escape',
    'base64_encode': 'base64_decode', 'base64_decode': 'base64_encode',
    'base64url_encode': 'base64url_decode', 'base64url_decode': 'base64url_encode',
    'base32_encode': 'base32_decode', 'base32_decode': 'base32_encode',
    'ascii85_encode': 'ascii85_decode', 'ascii85_decode': 'ascii85_encode',
    'quoted_printable': 'quoted_printable_decode',
    'quoted_printable_decode': 'quoted_printable',
    'base16_encode': 'base16_decode', 'base16_decode': 'base16_encode',
    'hex_encode': 'hex_decode', 'hex_decode': 'hex_encode',
    'xor_encode': 'xor_decode', 'xor_decode': 'xor_encode',
    'json_pretty': 'json_minify', 'json_minify': 'json_pretty',
    'json_to_python': 'python_to_json', 'python_to_json': 'json_to_python',
    'json_to_yaml': 'yaml_to_json', 'yaml_to_json': 'json_to_yaml',
    'json_to_toml': 'toml_to_json', 'toml_to_json': 'json_to_toml',
    'csv_to_json': 'json_to_csv', 'json_to_csv': 'csv_to_json',
    'ini_to_json': 'json_to_ini', 'json_to_ini': 'ini_to_json',
    'plist_to_json': 'json_to_plist', 'json_to_plist': 'plist_to_json',
    'query_to_json': 'json_to_query', 'json_to_query': 'query_to_json',
    'jsonl_to_json': 'json_to_jsonl', 'json_to_jsonl': 'jsonl_to_json',
    'zlib_compress': 'zlib_decompress', 'zlib_decompress': 'zlib_compress',
    'gzip_compress': 'gzip_decompress', 'gzip_decompress': 'gzip_compress',
    'bz2_compress': 'bz2_decompress', 'bz2_decompress': 'bz2_compress',
    'lzma_compress': 'lzma_decompress', 'lzma_decompress': 'lzma_compress',
    'zip_pack': 'zip_unpack', 'zip_unpack': 'zip_pack',
    'tar_pack': 'tar_unpack', 'tar_unpack': 'tar_pack',
    'struct_pack': 'struct_unpack', 'struct_unpack': 'struct_pack',
    'binary_dump': 'binary_undump', 'binary_undump': 'binary_dump',
    'bytes_to_bits': 'bits_to_bytes', 'bits_to_bytes': 'bytes_to_bits',
    'int_to_bytes': 'bytes_to_int', 'bytes_to_int': 'int_to_bytes',
    'uuid_to_bytes': 'uuid_from_bytes', 'uuid_from_bytes': 'uuid_to_bytes',
    'ip_to_integer': 'integer_to_ip', 'integer_to_ip': 'ip_to_integer',
    'datetime_to_unix': 'unix_to_datetime', 'unix_to_datetime': 'datetime_to_unix',
}
for _key in ('utf16le_hex', 'utf16be_hex', 'utf32le_hex', 'utf32be_hex'):
    _reverse = _key[:-3] + 'unhex'
    REVERSE_KEYS[_key] = _reverse
    REVERSE_KEYS[_reverse] = _key

DEFAULT_SAMPLE = '中文 ABC café Ω\n第二行：codecBox 标准库转换测试。\n'
SAMPLES = {}


def _set_sample(key, text, auxiliary='', params=None):
    SAMPLES[key] = Sample(text, auxiliary, tuple((params or {}).items()))


def _set_pair_samples(encode_key, decode_key, text, auxiliary='', params=None):
    params = params or {}
    _set_sample(encode_key, text, auxiliary, params)
    encoded = convert(encode_key, text, auxiliary, params)
    decode_operation = BY_KEY[decode_key]
    decode_params = {parameter.key: params[parameter.key]
                     for parameter in decode_operation.params
                     if parameter.key in params}
    _set_sample(decode_key, encode_output(encoded, decode_operation.default_input),
                auxiliary, decode_params)


def get_operation(key):
    return BY_KEY[key]


def reverse_operation(key):
    reverse_key = REVERSE_KEYS.get(key)
    return BY_KEY[reverse_key] if reverse_key else None


def sample_for(key):
    sample = SAMPLES.get(key, Sample(DEFAULT_SAMPLE))
    return sample.text, sample.auxiliary, dict(sample.params)


def operations(group=None):
    if group is None:
        return OPERATIONS
    if group not in GROUPS:
        raise ValueError(f'未知功能组：{group}')
    return tuple(operation for operation in OPERATIONS if operation.group == group)


def convert(key, data, auxiliary='', params=None):
    operation = get_operation(key)
    values = {parameter.key: parameter.default for parameter in operation.params}
    if params:
        unknown = set(params) - set(values)
        if unknown:
            raise ValueError(f'未知参数：{", ".join(sorted(unknown))}')
        values.update(params)
    for parameter in operation.params:
        if parameter.kind == 'int':
            try:
                values[parameter.key] = int(values[parameter.key])
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{parameter.label}必须是整数') from exc
    return operation.fn(data, auxiliary, values)


FORMATS = (
    Format('text', '文本', 'text', None, None, None),
    Format('json', 'JSON', 'structured', None, None, 'json_pretty'),
    Format('yaml', 'YAML', 'structured', 'yaml_to_json', 'json_to_yaml', 'yaml_to_json'),
    Format('toml', 'TOML', 'structured', 'toml_to_json', 'json_to_toml', 'toml_to_json'),
    Format('csv', 'CSV', 'structured', 'csv_to_json', 'json_to_csv', 'csv_to_json'),
    Format('ini', 'INI', 'structured', 'ini_to_json', 'json_to_ini', 'ini_to_json'),
    Format('plist', 'Plist', 'structured', 'plist_to_json', 'json_to_plist', 'plist_to_json'),
    Format('query', 'URL 查询字符串', 'structured', 'query_to_json', 'json_to_query',
           'query_to_json'),
    Format('jsonl', 'JSON Lines', 'structured', 'jsonl_to_json', 'json_to_jsonl',
           'jsonl_to_json'),
    Format('python', 'Python 字面量', 'structured', 'python_to_json', 'json_to_python',
           'python_to_json'),
    Format('unicode', 'Unicode 转义', 'text', 'unicode_unescape', 'unicode_escape',
           'unicode_unescape'),
    Format('url', 'URL 百分号编码', 'text', 'url_decode', 'url_encode', 'url_decode'),
    Format('html', 'HTML 实体', 'text', 'html_unescape', 'html_escape', 'html_unescape'),
    Format('xml', 'XML 实体', 'text', 'xml_unescape', 'xml_escape', 'xml_unescape'),
    Format('idna', 'IDNA/Punycode', 'text', 'idna_decode', 'idna_encode', 'idna_decode'),
    Format('rot13', 'ROT13', 'text', 'rot13', 'rot13', 'rot13'),
    Format('hex', 'Hex', 'bytes', 'hex_decode', 'hex_encode', 'hex_decode'),
    Format('base64', 'Base64', 'bytes', 'base64_decode', 'base64_encode', 'base64_decode'),
    Format('base64url', 'Base64URL', 'bytes', 'base64url_decode', 'base64url_encode',
           'base64url_decode'),
    Format('base32', 'Base32', 'bytes', 'base32_decode', 'base32_encode', 'base32_decode'),
    Format('ascii85', 'Ascii85', 'bytes', 'ascii85_decode', 'ascii85_encode',
           'ascii85_decode'),
    Format('base16', 'Base16', 'bytes', 'base16_decode', 'base16_encode', 'base16_decode'),
    Format('quoted', 'Quoted-Printable', 'bytes', 'quoted_printable_decode',
           'quoted_printable', 'quoted_printable_decode'),
    Format('dump', '二进制转储', 'bytes', None, None, 'binary_undump'),
    Format('bits', '二进制位', 'bytes', 'bits_to_bytes', 'bytes_to_bits', 'bits_to_bytes'),
)
FORMAT_BY_KEY = {item.key: item for item in FORMATS}
FORMAT_LABELS = {item.key: item.label for item in FORMATS}


def formats(group=None):
    if group is None:
        return FORMATS
    if group not in FORMAT_GROUP_LABELS:
        raise ValueError(f'未知格式功能组：{group}')
    return tuple(spec for spec in FORMATS if spec.kind == group)


def _format_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def parse_format(key, text):
    spec = FORMAT_BY_KEY[key]
    if spec.kind == 'structured':
        if key == 'json':
            return json.loads(_text(text))
        return json.loads(convert(spec.parse_key, text))
    if key == 'dump':
        return _dump_bytes(text)
    if spec.parse_key:
        return convert(spec.parse_key, text)
    return _text(text)


def encode_format(key, value):
    spec = FORMAT_BY_KEY[key]
    if spec.kind == 'structured':
        if key == 'json':
            return _format_json(value)
        return convert(spec.encode_key, _format_json(value))
    if key == 'dump':
        return binary_dump(value)
    if spec.encode_key:
        return convert(spec.encode_key, value)
    return _text(value)


def convert_formats(source_key, target_key, text):
    source = FORMAT_BY_KEY[source_key]
    target = FORMAT_BY_KEY[target_key]
    if source.kind != target.kind:
        raise ValueError(
            f'{source.label} → {target.label}：不允许跨功能组转换'
            f'（{FORMAT_GROUP_LABELS[source.kind]} ↔ '
            f'{FORMAT_GROUP_LABELS[target.kind]}）')
    try:
        value = parse_format(source_key, text)
        return encode_format(target_key, value)
    except Exception as exc:
        raise ValueError(f'{source.label} → {target.label}：{exc}') from exc


def sample_for_format(key):
    spec = FORMAT_BY_KEY[key]
    return sample_for(spec.sample_key)[0] if spec.sample_key else DEFAULT_SAMPLE


_set_pair_samples('utf8_hex', 'utf8_unhex', DEFAULT_SAMPLE)
_set_pair_samples('utf8_encode', 'utf8_decode', DEFAULT_SAMPLE)
_set_pair_samples('unicode_escape', 'unicode_unescape', DEFAULT_SAMPLE)
_set_pair_samples('idna_encode', 'idna_decode', 'münich.example')
_set_sample('rot13', 'Hello, codecBox!')
for _encoding in ('utf-16-le', 'utf-16-be', 'utf-32-le', 'utf-32-be'):
    _key = _encoding.replace('-', '')
    _set_pair_samples(_key + '_hex', _key + '_unhex', DEFAULT_SAMPLE)
_set_pair_samples('url_encode', 'url_decode', '中文 ABC & x=1\n')
_set_pair_samples('html_escape', 'html_unescape', '<p class="demo">中文 & ABC</p>')
_set_pair_samples('xml_escape', 'xml_unescape', '<root a="1">中文 & ABC</root>')
for _prefix in ('base64', 'base64url', 'base32', 'ascii85', 'hex'):
    _set_pair_samples(_prefix + '_encode', _prefix + '_decode', DEFAULT_SAMPLE)
_set_pair_samples('quoted_printable', 'quoted_printable_decode', DEFAULT_SAMPLE,
                  params={'quotetabs': '否'})
_set_pair_samples('base16_encode', 'base16_decode', DEFAULT_SAMPLE)
_set_pair_samples('xor_encode', 'xor_decode', DEFAULT_SAMPLE, auxiliary='密钥')

_JSON_SAMPLE = '{"name":"中文","items":[1,true,null],"nested":{"x":2.5}}'
for _key in ('json_pretty', 'json_minify'):
    _set_sample(_key, _JSON_SAMPLE)
_set_pair_samples('json_to_python', 'python_to_json', _JSON_SAMPLE,
                  params={'name': 'data', 'indent': '4'})
_set_sample('json_to_yaml', _JSON_SAMPLE)
_set_sample('yaml_to_json', 'name: 中文\nitems:\n  - 1\n  - true\n  - null\nnested:\n  x: 2.5\n')
_TOML_SAMPLE = 'title = "demo"\n[owner]\nname = "Ada"\n'
_set_sample('toml_to_json', _TOML_SAMPLE)
_set_sample('json_to_toml', '{"title":"demo","owner":{"name":"Ada"}}')
_set_pair_samples('json_to_csv', 'csv_to_json',
                  '[{"name":"Ada","city":"北京"},{"name":"Lin","city":"上海"}]',
                  params={'delimiter': ','})
_set_pair_samples('json_to_ini', 'ini_to_json',
                  '{"title":"demo","owner":{"name":"Ada"},"ports":[8000,8001]}')
_set_pair_samples('json_to_plist', 'plist_to_json',
                  '{"name":"中文","items":[1,true],"nested":{"x":2.5}}')
_set_pair_samples('json_to_query', 'query_to_json',
                  '{"q":"中文 ABC","tag":["a","b"],"empty":""}')
_set_pair_samples('json_to_jsonl', 'jsonl_to_json',
                  '[{"id":1,"name":"Ada"},{"id":2,"name":"中文"}]')
for _prefix in ('zlib', 'gzip', 'bz2', 'lzma'):
    _set_pair_samples(_prefix + '_compress', _prefix + '_decompress', DEFAULT_SAMPLE,
                      params={'level': BY_KEY[_prefix + '_compress'].params[0].default})
_set_pair_samples('zip_pack', 'zip_unpack', DEFAULT_SAMPLE,
                  params={'name': '测试文本.txt'})
_set_pair_samples('tar_pack', 'tar_unpack', DEFAULT_SAMPLE,
                  params={'name': '测试文本.txt'})
_set_pair_samples('struct_pack', 'struct_unpack', "42, b'abc', -3",
                  params={'format': '<i4sh'})
_set_sample('binary_dump', 'ABC\x00中文\n')
_set_sample('binary_undump', binary_dump('ABC\x00中文\n'.encode('utf-8')))
_set_pair_samples('bytes_to_bits', 'bits_to_bytes', DEFAULT_SAMPLE,
                  params={'spacing': '是'})
_set_pair_samples('int_to_bytes', 'bytes_to_int', '3735928559',
                  params={'length': '4', 'byteorder': 'little', 'signed': '否'})
_set_pair_samples('uuid_to_bytes', 'uuid_from_bytes', '12345678-1234-5678-1234-567812345678')
_set_pair_samples('ip_to_integer', 'integer_to_ip', '192.0.2.1',
                  params={'version': 'auto'})
_set_pair_samples('datetime_to_unix', 'unix_to_datetime', '2024-01-01T00:00:00Z')
_set_sample('hmac_sha256', DEFAULT_SAMPLE, auxiliary='测试密钥')
_set_sample('textwrap_wrap', 'Python 标准库 textwrap 可以根据指定宽度自动换行。')
_set_sample('textwrap_dedent', '    first line\n      second line\n    third line\n')
_set_sample('unified_diff', 'alpha\nbeta\n---\nalpha\ngamma\n')
for _key in BY_KEY:
    SAMPLES.setdefault(_key, Sample(DEFAULT_SAMPLE))


def _self_test():
    tested = set()
    sample = '中文 ABC 😀\n第二行'

    def run(key, data, expected=None, auxiliary='', params=None):
        value = convert(key, data, auxiliary, params)
        tested.add(key)
        if expected is not None:
            assert value == expected, (key, value, expected)
        return value

    encoded = run('utf8_hex', sample)
    assert run('utf8_unhex', encoded) == sample
    assert run('utf8_decode', run('utf8_encode', sample)) == sample
    escaped = run('unicode_escape', sample)
    assert run('unicode_unescape', escaped) == sample
    for encoding in ('utf-16-le', 'utf-16-be', 'utf-32-le', 'utf-32-be'):
        key = encoding.replace('-', '')
        assert run(key + '_unhex', run(key + '_hex', sample)) == sample
    assert run('url_decode', run('url_encode', sample)) == sample
    assert run('html_unescape', run('html_escape', sample)) == sample
    for prefix in ('base64', 'base64url', 'base32', 'ascii85'):
        raw = run(prefix + '_encode', sample)
        assert run(prefix + '_decode', raw) == sample.encode('utf-8')
    raw_hex = run('hex_encode', sample)
    assert run('hex_decode', raw_hex) == sample.encode('utf-8')
    encrypted = run('xor_encode', sample, auxiliary='密钥')
    assert run('xor_decode', encrypted, auxiliary='密钥') == sample.encode('utf-8')

    document = {'name': '中文', 'items': [1, True, None], 'nested': {'x': 2.5}}
    source = json.dumps(document, ensure_ascii=False)
    assert json.loads(run('json_pretty', source)) == document
    assert json.loads(run('json_minify', run('json_pretty', source))) == document
    code = run('json_to_python', source)
    tree = ast.parse(code)
    assert ast.literal_eval(tree.body[0].value) == document
    assert json.loads(run('python_to_json', code)) == document
    if yaml is not None:
        assert json.loads(run('yaml_to_json', run('json_to_yaml', source))) == document
    else:
        tested.update(('json_to_yaml', 'yaml_to_json'))
    if toml is not None:
        toml_document = {'title': 'demo', 'owner': {'name': 'Ada'},
                         'ports': [8000, 8001], 'enabled': True}
        toml_source = toml.dumps(toml_document)
        assert json.loads(run('toml_to_json', toml_source)) == toml_document
        run('json_to_toml', json.dumps(toml_document))
    else:
        tested.update(('json_to_toml', 'toml_to_json'))

    for prefix in ('zlib', 'gzip', 'bz2', 'lzma'):
        packed = run(prefix + '_compress', sample)
        assert run(prefix + '_decompress', packed) == sample.encode('utf-8')
    packed = run('struct_pack', "42, b'abc', -3", params={'format': '<i4sh'})
    unpacked = run('struct_unpack', packed, params={'format': '<i4sh'})
    assert "[0] 42" in unpacked and "[1] b'abc\\x00'" in unpacked and '[2] -3' in unpacked
    assert '00000000' in run('binary_dump', b'ABC\x00')
    dumped = run('binary_dump', 'ABC\x00中文\n'.encode('utf-8'))
    assert run('binary_undump', decode_input(dumped, 'dump')) \
        == 'ABC\x00中文\n'.encode('utf-8')

    assert run('rot13', run('rot13', 'Hello, codecBox!')) == 'Hello, codecBox!'
    assert run('idna_decode', run('idna_encode', 'münich.example')) == 'münich.example'
    quoted = run('quoted_printable', sample)
    assert run('quoted_printable_decode', quoted) == sample.encode('utf-8')
    assert run('base16_decode', run('base16_encode', sample)) == sample.encode('utf-8')
    xml_source = '<root a="1">中文 & ABC</root>'
    assert run('xml_unescape', run('xml_escape', xml_source)) == xml_source

    csv_source = 'name,city\nAda,北京\nLin,上海\n'
    csv_records = json.loads(run('csv_to_json', csv_source))
    assert csv_records == [{'name': 'Ada', 'city': '北京'},
                           {'name': 'Lin', 'city': '上海'}]
    assert json.loads(run('csv_to_json', run(
        'json_to_csv', json.dumps(csv_records, ensure_ascii=False)))) == csv_records
    ini_source = '[owner]\nname = Ada\nports = 8000\n'
    ini_value = json.loads(run('ini_to_json', ini_source))
    assert ini_value['owner']['name'] == 'Ada'
    assert json.loads(run('ini_to_json', run(
        'json_to_ini', json.dumps(ini_value)))) == ini_value
    plist_source = '{"name":"中文","items":[1,true],"nested":{"x":2.5}}'
    assert json.loads(run('plist_to_json', run('json_to_plist', plist_source))) \
        == json.loads(plist_source)
    query_value = json.loads(run('query_to_json', run(
        'json_to_query', '{"q":"中文 ABC","tag":["a","b"],"empty":""}')))
    assert query_value == {'q': ['中文 ABC'], 'tag': ['a', 'b'], 'empty': ['']}
    jsonl_value = [{'id': 1, 'name': 'Ada'}, {'id': 2, 'name': '中文'}]
    assert json.loads(run('jsonl_to_json', run(
        'json_to_jsonl', json.dumps(jsonl_value, ensure_ascii=False)))) == jsonl_value

    for algorithm in ('md5', 'sha1', 'sha256', 'sha512', 'blake2b', 'blake2s'):
        assert run(algorithm + '_digest', sample) == hashlib.new(
            algorithm, sample.encode('utf-8')).hexdigest()
    assert run('hmac_sha256', sample, auxiliary='测试密钥') == hmac.new(
        '测试密钥'.encode('utf-8'), sample.encode('utf-8'), hashlib.sha256).hexdigest()
    assert run('crc32', sample) == f'{zlib.crc32(sample.encode("utf-8")):08x}'
    assert run('adler32', sample) == f'{zlib.adler32(sample.encode("utf-8")):08x}'
    uuid_source = '12345678-1234-5678-1234-567812345678'
    assert run('uuid_from_bytes', run('uuid_to_bytes', uuid_source)) == uuid_source
    assert run('integer_to_ip', run('ip_to_integer', '192.0.2.1'),
               params={'version': '4'}) == '192.0.2.1'
    assert run('integer_to_ip', run('ip_to_integer', '2001:db8::1',
                                   params={'version': '6'}),
               params={'version': '6'}) == '2001:db8::1'
    assert run('unix_to_datetime', run(
        'datetime_to_unix', '2024-01-01T00:00:00Z')) == '2024-01-01T00:00:00Z'
    assert run('textwrap_dedent', '    a\n      b\n') == 'a\n  b\n'
    diff_text = run('unified_diff', 'alpha\nbeta\n---\nalpha\ngamma\n')
    assert '-beta' in diff_text and '+gamma' in diff_text

    for prefix in ('zip', 'tar'):
        packed = run(prefix + '_pack', sample, params={'name': '测试文本.txt'})
        assert run(prefix + '_unpack', packed) == sample.encode('utf-8')
    bits = run('bytes_to_bits', b'ABC')
    assert bits == '01000001 01000010 01000011'
    assert run('bits_to_bytes', bits) == b'ABC'
    packed_int = run('int_to_bytes', '3735928559',
                     params={'length': '4', 'byteorder': 'little', 'signed': '否'})
    assert packed_int == b'\xef\xbe\xad\xde'
    assert run('bytes_to_int', packed_int,
               params={'byteorder': 'little', 'signed': '否'}) == '3735928559'

    assert set(REVERSE_KEYS) <= set(BY_KEY)
    assert set(REVERSE_KEYS.values()) <= set(BY_KEY)
    for key, reverse_key in REVERSE_KEYS.items():
        assert REVERSE_KEYS[reverse_key] == key, (key, reverse_key)
    assert set(SAMPLES) == set(BY_KEY)
    optional = {'json_to_yaml', 'yaml_to_json', 'json_to_toml', 'toml_to_json'}
    for key, operation in BY_KEY.items():
        if key in optional:
            continue
        text, auxiliary, params = sample_for(key)
        raw = decode_input(text, operation.default_input)
        run(key, raw, auxiliary=auxiliary, params=params)

    assert encode_output(b'ABC', 'hex') == '41 42 43'
    assert encode_output(b'ABC', 'base64') == 'QUJD'
    assert decode_input('41 42 43', 'hex') == b'ABC'
    assert decode_input('QUJD', 'base64') == b'ABC'
    assert decode_input(binary_dump(b'ABC'), 'dump') == b'ABC'
    for invalid in ('gg', '0x1', 'a'):
        try:
            decode_input(invalid, 'hex')
        except ValueError:
            pass
        else:
            raise AssertionError(f'invalid hex accepted: {invalid}')
    assert tested == set(BY_KEY), sorted(set(BY_KEY) - tested)

    assert set(FORMAT_BY_KEY) == {spec.key for spec in FORMATS}
    assert formats() == FORMATS
    for group_key, group_label in FORMAT_GROUPS:
        group_formats = formats(group_key)
        assert group_formats, group_label
        assert all(spec.kind == group_key for spec in group_formats)
        assert group_formats == tuple(spec for spec in FORMATS
                                      if spec.kind == group_key)
    try:
        formats('unknown')
    except ValueError:
        pass
    else:
        raise AssertionError('unknown format group accepted')
    optional_formats = {'yaml': yaml is None, 'toml': toml is None}
    for spec in FORMATS:
        if optional_formats.get(spec.key):
            continue
        text = sample_for_format(spec.key)
        value = parse_format(spec.key, text)
        rendered = encode_format(spec.key, value)
        assert parse_format(spec.key, rendered) == value, spec.key

    text_bytes = sample_for_format('text').encode('utf-8')
    escaped_text = convert_formats('text', 'unicode', sample_for_format('text'))
    assert convert_formats('unicode', 'text', escaped_text) == sample_for_format('text')
    hex_sample = encode_format('hex', text_bytes)
    base64_sample = convert_formats('hex', 'base64', hex_sample)
    assert parse_format('base64', base64_sample) == text_bytes
    for source_spec in FORMATS:
        for target_spec in FORMATS:
            if source_spec.kind == target_spec.kind:
                continue
            try:
                convert_formats(source_spec.key, target_spec.key,
                                sample_for_format(source_spec.key))
            except ValueError as exc:
                assert '不允许跨功能组转换' in str(exc)
            else:
                raise AssertionError(
                    f'cross-group conversion accepted: '
                    f'{source_spec.key} → {target_spec.key}')

    json_sample = sample_for_format('json')
    document = json.loads(json_sample)
    if yaml is not None:
        yaml_sample = convert_formats('json', 'yaml', json_sample)
        assert json.loads(convert_formats('yaml', 'json', yaml_sample)) == document
    try:
        convert_formats('json', 'yaml', 'this is not JSON')
    except ValueError as exc:
        assert 'JSON → YAML' in str(exc)
    else:
        raise AssertionError('invalid JSON accepted')
    print(f'CODECBOX_SELFTEST_OK {len(tested)}')
    return len(tested)


if __name__ == '__main__':
    _self_test()
