# -*- coding: utf-8 -*-
"""remotePlot — 基于 TCP 的远程数据绘图业务入口。"""
import copy
import pathlib
import queue
import socket
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'remotePlotCore'))
from remoteProtocol import (
    DEFAULT_PORT, DEFAULT_SETTINGS, MAX_MESSAGE_BYTES, PROTOCOL_VERSION,
    SCHEME_LABELS, SCHEMES, PlotRegistry, PlotSnapshot, ProtocolError,
    decode_message, encode_message, infer_scheme, recv_message, send_message)
from remoteServer import ClientState, RemoteServer, TestClient
from remoteRenderer import RenderError, backend_status, render_png

TOOL_INFO = {
    'desc': 'TCP 远程绘图：多客户端数据接入、动态图窗、增量刷新与可选三维渲染',
    'features': ['长度前缀 JSON 协议与多客户端并发接入',
                 '同一数据 ID 可打开多个独立图窗',
                 '折线、散点、多曲线、子图、柱状图、图像、热力图与三维方案',
                 '首次方案绑定、覆盖/增量刷新及双线程限流渲染',
                 'Client/图窗封禁、默认设置与内置测试 Client',
                 'pyvista 可用时优先三维渲染，否则使用 Matplotlib 三维后备'],
    'requires': ['numpy', 'matplotlib'],
}


def _wait_event(events, kind, timeout=4.0):
    deadline = time.monotonic() + timeout
    deferred = []
    try:
        while time.monotonic() < deadline:
            try:
                event_kind, payload = events.get(timeout=deadline - time.monotonic())
            except queue.Empty:
                break
            if event_kind == kind:
                return payload
            deferred.append((event_kind, payload))
    finally:
        for event in deferred:
            events.put(event)
    raise AssertionError(f'未收到 {kind} 事件')


def _protocol_self_test():
    message = {'type': 'hello', 'client': '协议测试', 'version': 1}
    assert decode_message(encode_message(message)[4:]) == message
    try:
        encode_message({'type': 'data', 'data': {'text': 'x' * MAX_MESSAGE_BYTES}})
    except ProtocolError:
        pass
    else:
        raise AssertionError('超过上限的消息未被拒绝')

    registry = PlotRegistry()
    base = {'type': 'data', 'client': 'c1', 'data_id': 'd1', 'window': 'main'}
    first = registry.ingest(dict(base, scheme='line', data={'x': [0], 'y': [1]}))
    assert first.scheme == 'line' and first.frames == 1
    second = registry.ingest(dict(base, scheme='scatter', data={'x': [1], 'y': [2]}))
    assert second.scheme == 'line' and second.data['y'] == [2]
    registry.configure(first.key, {'refresh': 'append', 'max_points': 3})
    third = registry.ingest(dict(base, data={'x': [2], 'y': [3]}))
    fourth = registry.ingest(dict(base, data={'x': [3], 'y': [4]}))
    assert third.data['y'] == [2, 3] and fourth.data['y'] == [2, 3, 4]
    assert len(registry.list()) == 1

    aux = registry.ingest(dict(base, window='aux', scheme='scatter',
                               data={'x': [0], 'y': [5]}))
    assert aux.key != first.key and len(registry.list()) == 2
    registry.ban_window(aux.key)
    assert registry.ingest(dict(base, window='aux', data={'x': [1], 'y': [6]})) is None
    registry.unban_window(aux.key)
    registry.set_scheme(aux.key, 'bar')
    registry.configure(aux.key, {'refresh': 'append'})
    registry.ingest(dict(base, window='aux', data={'labels': ['a'], 'values': [1]}))
    bars = registry.ingest(dict(base, window='aux', data={'values': [2]}))
    assert bars.data == {'labels': ['a', 1], 'values': [1, 2]}
    subplots = registry.ingest(dict(base, data_id='grid', window='main', data={
        'rows': 1, 'cols': 2, 'plots': [
            {'scheme': 'line', 'data': {'x': [0, 1], 'y': [1, 2]}},
            {'scheme': 'multi_line', 'data': {'series': [
                {'name': 'a', 'x': [0, 1], 'y': [2, 3]},
                {'name': 'b', 'x': [0, 1], 'y': [3, 4]},
                {'name': 'c', 'x': [0, 1], 'y': [4, 5]},
            ]}},
        ]}))
    assert subplots.scheme == 'subplots' and subplots.points == 8
    try:
        registry.ingest(dict(base, data_id='grid', data={
            'rows': 1, 'cols': 1, 'plots': [
                {'data': {'x': [0], 'y': [1]}},
                {'data': {'x': [0], 'y': [2]}},
            ]}))
    except ProtocolError:
        pass
    else:
        raise AssertionError('无效子图布局未被拒绝')
    registry.remove_client('c1')
    assert registry.list() == []
    return 14


def _server_self_test():
    registry = PlotRegistry()
    events = queue.Queue()
    server = RemoteServer(registry, events, host='127.0.0.1', port=0)
    server.start()
    try:
        message = {'type': 'data', 'client': 'loopback', 'data_id': 'wave',
                   'window': 'main', 'data': {'x': [0, 1], 'y': [2, 3]}}
        with socket.create_connection(('127.0.0.1', server.port), timeout=2.0) as connection:
            connection.sendall(encode_message(message))
            snapshot = _wait_event(events, 'plot')
        assert snapshot.client_id == 'loopback' and snapshot.data['y'] == [2, 3]
        clients = _wait_event(events, 'clients')
        assert clients and clients[0]['client_id'] == 'loopback'
        state = server.snapshot()
        assert state['running'] and state['port'] > 0
        for _ in range(100):
            with server._threads_lock:
                thread_count = len(server._threads)
            if thread_count == 0:
                break
            time.sleep(0.01)
        assert thread_count == 0
        server.ban_client('loopback')
        assert server.snapshot()['banned_clients'] == ['loopback']
        server.unban_client('loopback')
        assert registry.get(snapshot.key) is None
    finally:
        server.stop()
    return 7


def _renderer_self_test():
    cases = {
        'line': {'x': [0, 1, 2], 'y': [0, 1, 0]},
        'scatter': {'x': [0, 1, 2], 'y': [2, 1, 0]},
        'multi_line': {'series': [
            {'name': 'a', 'x': [0, 1, 2], 'y': [0, 1, 0]},
            {'name': 'b', 'x': [0, 1, 2], 'y': [2, 1, 2]}]},
        'subplots': {'rows': 1, 'cols': 2, 'plots': [
            {'title': '中文折线', 'data': {'x': [0, 1, 2], 'y': [0, 1, 0]}},
            {'title': '多线', 'data': {'series': [
                {'name': '甲', 'x': [0, 1, 2], 'y': [2, 1, 2]},
                {'name': '乙', 'x': [0, 1, 2], 'y': [1, 2, 1]}]}},
        ]},
        'bar': {'labels': ['a', 'b', 'c'], 'values': [1, 3, 2]},
        'image': {'z': [[0, 1, 2], [2, 1, 0]]},
        'heatmap': {'x': [0, 1, 2], 'y': [0, 1],
                    'z': [[0, 1, 2], [2, 1, 0]]},
        'surface': {'x': [0, 1, 2], 'y': [0, 1],
                    'z': [[0, 1, 2], [2, 1, 0]]},
        'mesh': {'vertices': [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
                 'faces': [[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]]},
    }
    checks = 0
    for scheme, data in cases.items():
        registry = PlotRegistry()
        snapshot = registry.ingest({
            'type': 'data', 'client': 'render-test', 'data_id': scheme,
            'window': 'main', 'scheme': scheme, 'data': data})
        png, backend = render_png(snapshot, 'matplotlib')
        assert backend == 'matplotlib' and png.startswith(b'\x89PNG\r\n\x1a\n')
        assert len(png) > 1000
        checks += 2
        if scheme in ('line', 'scatter', 'multi_line'):
            updated = copy.deepcopy(data)
            if scheme == 'multi_line':
                updated['series'][0]['y'] = [2, 0, 2]
            else:
                updated['y'] = [2, 0, 2]
            snapshot = registry.ingest({
                'type': 'data', 'client': 'render-test', 'data_id': scheme,
                'window': 'main', 'scheme': scheme, 'data': updated})
            next_png, backend = render_png(snapshot, 'matplotlib')
            assert backend == 'matplotlib' and next_png != png
            checks += 1
    return checks


def _self_test():
    count = (_protocol_self_test() + _server_self_test()
             + _renderer_self_test())
    print(f'REMOTEPLOT_SELFTEST_OK {count}')


if __name__ == '__main__':
    _self_test()
