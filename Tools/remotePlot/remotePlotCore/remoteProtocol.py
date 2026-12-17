# -*- coding: utf-8 -*-
"""remotePlot 传输协议、绘图数据模型与增量缓存。"""
import copy
import json
import math
import socket
import struct
import threading
import time
from dataclasses import dataclass

PROTOCOL_VERSION = 1
DEFAULT_PORT = 8765
MAX_MESSAGE_BYTES = 16 * 1024 * 1024

SCHEME_LABELS = {
    'line': '折线',
    'scatter': '散点',
    'multi_line': '多曲线',
    'subplots': '子图',
    'bar': '柱状图',
    'image': '图像',
    'heatmap': '热力图',
    'surface': '三维曲面',
    'mesh': '三维网格',
}
SCHEMES = tuple(SCHEME_LABELS)

DEFAULT_SETTINGS = {
    'refresh': 'replace',
    'range_mode': 'auto',
    'xmin': 0.0,
    'xmax': 1.0,
    'ymin': 0.0,
    'ymax': 1.0,
    'zmin': 0.0,
    'zmax': 1.0,
    'slide_span': 10.0,
    'fps': 20.0,
    'max_points': 20000,
    'line_width': 1.5,
    'marker_size': 4.0,
    'color': '#1f77b4',
    'colormap': 'viridis',
    'backend': 'auto',
    'camera': 'iso',
    'title': '',
    'grid': True,
    'legend': True,
    'equal_aspect': False,
}


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class PlotSnapshot:
    key: tuple
    client_id: str
    data_id: str
    window_id: str
    scheme: str
    data: dict
    settings: dict
    frames: int
    points: int
    updated: float


def encode_message(message):
    payload = json.dumps(message, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(payload) > MAX_MESSAGE_BYTES:
        raise ProtocolError(f'消息超过 {MAX_MESSAGE_BYTES} 字节上限')
    return struct.pack('>I', len(payload)) + payload


def decode_message(payload):
    try:
        message = json.loads(payload.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f'JSON 解析失败：{exc}') from exc
    if not isinstance(message, dict):
        raise ProtocolError('消息必须是 JSON 对象')
    return message


def _recv_exact(connection, size, stop_event=None):
    chunks = bytearray()
    while len(chunks) < size:
        if stop_event is not None and stop_event.is_set():
            raise ConnectionError('连接已停止')
        try:
            chunk = connection.recv(size - len(chunks))
        except socket.timeout:
            continue
        if not chunk:
            raise ConnectionError('连接已关闭')
        chunks.extend(chunk)
    return bytes(chunks)


def recv_message(connection, stop_event=None):
    header = _recv_exact(connection, 4, stop_event)
    size = struct.unpack('>I', header)[0]
    if size == 0 or size > MAX_MESSAGE_BYTES:
        raise ProtocolError(f'非法消息长度：{size}')
    return decode_message(_recv_exact(connection, size, stop_event))


def send_message(host, port, message, timeout=3.0):
    payload = encode_message(message)
    with socket.create_connection((host, int(port)), timeout=timeout) as connection:
        connection.sendall(payload)


def _identifier(value, fallback, limit=128):
    text = str(value if value not in (None, '') else fallback).strip()
    if not text or len(text) > limit:
        raise ProtocolError(f'标识符为空或超过 {limit} 字符')
    return text


def _clean_settings(settings):
    if not isinstance(settings, dict):
        raise ProtocolError('settings 必须是对象')
    choices = {
        'refresh': ('replace', 'append'),
        'range_mode': ('auto', 'fixed', 'sliding'),
        'backend': ('auto', 'matplotlib', 'pyvista'),
        'camera': ('iso', 'xy', 'xz', 'yz'),
    }
    limits = {
        'fps': (1.0, 120.0), 'max_points': (2, 1000000),
        'line_width': (0.1, 20.0), 'marker_size': (0.1, 50.0),
        'slide_span': (0.001, 1e9),
    }
    result = {}
    for key, value in settings.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if key in choices:
            if value not in choices[key]:
                raise ProtocolError(f'settings.{key} 的取值无效')
            result[key] = value
        elif key in ('grid', 'legend', 'equal_aspect'):
            if not isinstance(value, bool):
                raise ProtocolError(f'settings.{key} 必须是布尔值')
            result[key] = value
        elif key in ('title', 'color', 'colormap'):
            if not isinstance(value, str) or len(value) > (256 if key == 'title' else 64):
                raise ProtocolError(f'settings.{key} 字符串无效或过长')
            result[key] = value
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value):
                raise ProtocolError(f'settings.{key} 必须是有限数值')
            number = float(value)
            if key in limits:
                low, high = limits[key]
                if not low <= number <= high:
                    raise ProtocolError(f'settings.{key} 必须在 {low}～{high} 之间')
                number = int(number) if key == 'max_points' else number
            result[key] = number
    return result


def infer_scheme(data):
    if isinstance(data.get('plots'), list):
        return 'subplots'
    if isinstance(data.get('series'), list):
        return 'multi_line'
    if 'vertices' in data or 'faces' in data:
        return 'mesh'
    if 'z' in data:
        z = data.get('z')
        if isinstance(z, list) and z and isinstance(z[0], list) and 'x' in data and 'y' in data:
            return 'surface'
        return 'image'
    if 'x' in data and 'y' in data:
        return 'line'
    if 'values' in data:
        return 'bar'
    raise ProtocolError('无法根据数据推断绘图方案，请首次显式提供 scheme')


def _validate_subplots(data):
    plots = data.get('plots')
    if not isinstance(plots, list) or not 1 <= len(plots) <= 25:
        raise ProtocolError('subplots.plots 必须是 1～25 项数组')
    for index, item in enumerate(plots):
        if not isinstance(item, dict) or not isinstance(item.get('data'), dict):
            raise ProtocolError(f'subplots.plots[{index}] 必须包含 data 对象')
        scheme = str(item.get('scheme') or infer_scheme(item['data']))
        if scheme not in SCHEME_LABELS or scheme == 'subplots':
            raise ProtocolError(f'subplots.plots[{index}].scheme 无效')
        if item.get('settings') is not None:
            _clean_settings(item['settings'])
    layout = {}
    for name in ('rows', 'cols'):
        value = data.get(name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 25:
            raise ProtocolError(f'subplots.{name} 必须是 1～25 的整数')
        layout[name] = value
    rows = layout.get('rows', math.ceil(math.sqrt(len(plots))))
    cols = layout.get('cols', math.ceil(len(plots) / rows))
    if rows * cols < len(plots):
        raise ProtocolError('subplots.rows × cols 小于 plots 数量')


def _list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _trim(values, limit):
    if limit > 0 and len(values) > limit:
        return values[-limit:]
    return values


def _append_xy(old, new, limit):
    old_y, new_y = _list(old.get('y')), _list(new.get('y'))
    old_x, new_x = _list(old.get('x')), _list(new.get('x'))
    if not new_x:
        start = 0
        if old_x and isinstance(old_x[-1], (int, float)):
            start = old_x[-1] + 1
        elif old_y:
            start = len(old_y)
        new_x = list(range(start, start + len(new_y)))
    if not old_x:
        old_x = list(range(len(old_y)))
    size = len(new_y) if not old_y else min(len(old_x), len(old_y),
                                             len(new_x), len(new_y))
    return {
        'x': _trim(old_x + new_x[:size], limit),
        'y': _trim(old_y + new_y[:size], limit),
    }


def _append_bar(old, new, limit):
    old_values, new_values = _list(old.get('values')), _list(new.get('values'))
    old_labels, new_labels = _list(old.get('labels')), _list(new.get('labels'))
    size = len(new_values) if not old_values else min(len(old_values),
                                                       len(new_values))
    if not old_values:
        old_labels = []
    elif not old_labels:
        old_labels = list(range(len(old_values)))
    if not new_labels:
        start = len(old_labels)
        new_labels = list(range(start, start + size))
    if old_values:
        size = min(size, len(old_labels), len(new_labels))
    return {
        'labels': _trim(old_labels + new_labels[:size], limit),
        'values': _trim(old_values + new_values[:size], limit),
    }


def _append_series(old, new, limit):
    old_series = old.get('series') if isinstance(old.get('series'), list) else []
    new_series = new.get('series') if isinstance(new.get('series'), list) else []
    names = {}
    result = []
    for item in old_series + new_series:
        if not isinstance(item, dict):
            continue
        name = str(item.get('name', len(names)))
        if name not in names:
            names[name] = {'name': name, 'x': [], 'y': []}
            result.append(names[name])
        merged = _append_xy(names[name], item, limit)
        names[name].update(merged)
    return {'series': result}


def _point_count(scheme, data):
    if scheme == 'subplots':
        return sum(_point_count(str(item.get('scheme') or infer_scheme(item['data'])),
                                item['data'])
                   for item in data.get('plots', []) if isinstance(item, dict))
    if scheme == 'multi_line':
        return sum(len(_list(item.get('y'))) for item in data.get('series', [])
                   if isinstance(item, dict))
    if scheme in ('surface', 'mesh'):
        if 'vertices' in data:
            return len(_list(data.get('vertices')))
        return len(_list(data.get('x'))) * len(_list(data.get('y')))
    if scheme in ('image', 'heatmap'):
        z = data.get('z')
        if isinstance(z, list) and z and isinstance(z[0], list):
            return sum(len(row) for row in z)
        return len(_list(z))
    return len(_list(data.get('y', data.get('values'))))


class PlotRegistry:
    def __init__(self, defaults=None):
        self._lock = threading.RLock()
        self._records = {}
        self._banned_windows = set()
        self._defaults = copy.deepcopy(DEFAULT_SETTINGS)
        self.set_defaults(defaults or {})

    def set_defaults(self, settings):
        cleaned = _clean_settings(settings)
        with self._lock:
            self._defaults.update(cleaned)
        return copy.deepcopy(self._defaults)

    def ingest(self, message):
        if not isinstance(message, dict) or message.get('type') != 'data':
            raise ProtocolError('registry 只接收 data 消息')
        data = message.get('data')
        if not isinstance(data, dict):
            raise ProtocolError('data 必须是对象')
        client_id = _identifier(message.get('client'), 'unknown')
        data_id = _identifier(message.get('data_id'), 'data')
        window_id = _identifier(message.get('window', message.get('window_id')), 'main')
        key = (client_id, data_id, window_id)
        with self._lock:
            if key in self._banned_windows:
                return None
            record = self._records.get(key)
            scheme = record['scheme'] if record is not None else str(
                message.get('scheme') or infer_scheme(data))
            if scheme not in SCHEME_LABELS:
                raise ProtocolError(f'未知绘图方案：{scheme}')
            if scheme == 'subplots':
                _validate_subplots(data)
            if record is None:
                settings = copy.deepcopy(self._defaults)
                incoming = message.get('settings')
                if incoming is not None:
                    settings.update(_clean_settings(incoming))
                record = {
                    'key': key, 'client_id': client_id, 'data_id': data_id,
                    'window_id': window_id, 'scheme': scheme,
                    'settings': settings, 'data': {}, 'frames': 0,
                    'points': 0, 'updated': time.time(),
                }
                self._records[key] = record
            settings = record['settings']
            if settings.get('refresh') == 'append' and record['scheme'] in (
                    'line', 'scatter', 'bar', 'multi_line'):
                if record['scheme'] == 'multi_line':
                    record['data'] = _append_series(
                        record['data'], data, int(settings.get('max_points', 20000)))
                elif record['scheme'] == 'bar':
                    record['data'] = _append_bar(
                        record['data'], data, int(settings.get('max_points', 20000)))
                else:
                    record['data'] = _append_xy(
                        record['data'], data, int(settings.get('max_points', 20000)))
            else:
                record['data'] = data
            record['frames'] += 1
            record['points'] = _point_count(record['scheme'], record['data'])
            record['updated'] = time.time()
            return self._snapshot(record)

    def _snapshot(self, record):
        return PlotSnapshot(
            record['key'], record['client_id'], record['data_id'],
            record['window_id'], record['scheme'], record['data'],
            copy.deepcopy(record['settings']), record['frames'],
            record['points'], record['updated'])

    def get(self, key):
        with self._lock:
            record = self._records.get(tuple(key))
            return None if record is None else self._snapshot(record)

    def list(self):
        with self._lock:
            return [self._snapshot(record) for record in self._records.values()]

    def configure(self, key, settings):
        cleaned = _clean_settings(settings)
        with self._lock:
            record = self._records.get(tuple(key))
            if record is None:
                return None
            record['settings'].update(cleaned)
            return self._snapshot(record)

    def set_scheme(self, key, scheme):
        if scheme not in SCHEME_LABELS:
            raise ProtocolError(f'未知绘图方案：{scheme}')
        with self._lock:
            record = self._records.get(tuple(key))
            if record is None:
                return None
            record['scheme'] = scheme
            record['data'] = {}
            record['points'] = 0
            return self._snapshot(record)

    def clear_data(self, key):
        with self._lock:
            record = self._records.get(tuple(key))
            if record is None:
                return None
            record['data'] = {}
            record['frames'] = 0
            record['points'] = 0
            return self._snapshot(record)

    def remove(self, key):
        with self._lock:
            record = self._records.pop(tuple(key), None)
            return None if record is None else self._snapshot(record)

    def remove_client(self, client_id):
        with self._lock:
            keys = [key for key in self._records if key[0] == client_id]
            for key in keys:
                self._records.pop(key, None)
            return keys

    def ban_window(self, key):
        with self._lock:
            self._banned_windows.add(tuple(key))

    def unban_window(self, key):
        with self._lock:
            self._banned_windows.discard(tuple(key))

    def banned_windows(self):
        with self._lock:
            return set(self._banned_windows)
