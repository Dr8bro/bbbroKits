# -*- coding: utf-8 -*-
"""remotePlot 多客户端 TCP 服务与测试 Client。"""
import math
import socket
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from remoteProtocol import ProtocolError, encode_message, recv_message


@dataclass
class ClientState:
    connection_id: str
    address: str
    client_id: str
    connected: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    messages: int = 0
    connection: object = None


class RemoteServer:
    def __init__(self, registry, events, host='127.0.0.1', port=8765):
        self.registry = registry
        self.events = events
        self.host = host
        self.port = int(port)
        self._state_lock = threading.RLock()
        self._clients_lock = threading.RLock()
        self._clients = {}
        self._banned_clients = set()
        self._stop_event = threading.Event()
        self._listener = None
        self._accept_thread = None
        self._threads = []
        self._threads_lock = threading.Lock()
        self._running = False

    @property
    def running(self):
        with self._state_lock:
            return self._running

    def start(self):
        with self._state_lock:
            if self._running:
                return
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((self.host, self.port))
            listener.listen(64)
            listener.settimeout(0.2)
            self.port = listener.getsockname()[1]
            self._listener = listener
            self._stop_event.clear()
            self._running = True
            self._accept_thread = threading.Thread(
                target=self._accept_loop, name='remotePlot-accept', daemon=True)
            self._accept_thread.start()
            self._emit('status', f'TCP 服务已启动：{self.host}:{self.port}')
            self._emit('server', self.snapshot())

    def stop(self):
        with self._state_lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            listener, self._listener = self._listener, None
            if listener is not None:
                try:
                    listener.close()
                except OSError:
                    pass
        with self._clients_lock:
            connections = [client.connection for client in self._clients.values()]
        for connection in connections:
            self._close_connection(connection)
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=1.0)
        with self._threads_lock:
            threads = list(self._threads)
        for thread in threads:
            thread.join(timeout=0.2)
        with self._threads_lock:
            self._threads.clear()
        self._emit('status', 'TCP 服务已停止')
        self._emit('server', self.snapshot())

    def snapshot(self):
        with self._clients_lock:
            clients = [{
                'connection_id': client.connection_id,
                'address': client.address,
                'client_id': client.client_id,
                'connected': client.connected,
                'last_seen': client.last_seen,
                'messages': client.messages,
            } for client in self._clients.values()]
        with self._state_lock:
            return {
                'running': self._running, 'host': self.host, 'port': self.port,
                'clients': clients, 'banned_clients': sorted(self._banned_clients),
            }

    def ban_client(self, identifier):
        identifier = str(identifier)
        with self._clients_lock:
            self._banned_clients.add(identifier)
            matched = [client for client in self._clients.values()
                       if identifier in (client.connection_id, client.client_id,
                                         client.address)]
            client_ids = {client.client_id for client in matched}
            for client in matched:
                self._close_connection(client.connection)
        removed = []
        for client_id in client_ids | {identifier}:
            removed.extend(self.registry.remove_client(client_id))
        self._emit('clients', self.snapshot()['clients'])
        self._emit('ban_client', {'identifier': identifier, 'plots': removed})
        self._emit('status', f'已封禁 Client：{identifier}')

    def unban_client(self, identifier):
        with self._clients_lock:
            self._banned_clients.discard(str(identifier))
        self._emit('clients', self.snapshot()['clients'])
        self._emit('status', f'已解除 Client 封禁：{identifier}')

    def ban_window(self, key):
        key = tuple(key)
        self.registry.ban_window(key)
        self._emit('status', f'已封禁图窗：{key[0]} / {key[1]} / {key[2]}')

    def unban_window(self, key):
        key = tuple(key)
        self.registry.unban_window(key)
        self._emit('status', f'已解除图窗封禁：{key[0]} / {key[1]} / {key[2]}')

    def _emit(self, kind, payload):
        self.events.put((kind, payload))

    def _accept_loop(self):
        while not self._stop_event.is_set():
            try:
                connection, address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            thread = threading.Thread(
                target=self._handle_connection, args=(connection, address),
                name=f'remotePlot-client-{address[0]}:{address[1]}', daemon=True)
            with self._threads_lock:
                self._threads.append(thread)
            thread.start()

    def _handle_connection(self, connection, address):
        address_text = f'{address[0]}:{address[1]}'
        state = ClientState(address_text, address_text, address[0],
                            connection=connection)
        with self._clients_lock:
            self._clients[address_text] = state
        self._emit('clients', self.snapshot()['clients'])
        self._emit('status', f'Client 已连接：{address_text}')
        connection.settimeout(0.5)
        next_report = 0.0
        try:
            while not self._stop_event.is_set():
                try:
                    message = recv_message(connection, self._stop_event)
                except socket.timeout:
                    continue
                kind = message.get('type')
                if kind == 'hello':
                    client_id = str(message.get('client', '')).strip()
                    if not client_id or len(client_id) > 128:
                        raise ProtocolError('hello.client 必须为 1～128 字符')
                    if client_id in self._banned_clients or address[0] in self._banned_clients:
                        self._emit('error', f'已封禁 Client：{client_id}')
                        break
                    state.client_id = client_id
                    state.last_seen = time.time()
                    self._emit('clients', self.snapshot()['clients'])
                elif kind == 'data':
                    requested = str(message.get('client') or state.client_id).strip()
                    if not requested or len(requested) > 128:
                        raise ProtocolError('data.client 必须为 1～128 字符')
                    if state.client_id == address[0]:
                        state.client_id = requested
                    if state.client_id in self._banned_clients or address[0] in self._banned_clients:
                        self._emit('error', f'已封禁 Client：{state.client_id}')
                        break
                    message = dict(message)
                    message['client'] = state.client_id
                    state.last_seen = time.time()
                    state.messages += 1
                    snapshot = self.registry.ingest(message)
                    if snapshot is not None:
                        self._emit('plot', snapshot)
                    now = time.monotonic()
                    if now >= next_report:
                        self._emit('clients', self.snapshot()['clients'])
                        next_report = now + 0.5
                elif kind == 'ping':
                    state.last_seen = time.time()
                elif kind == 'bye':
                    break
                else:
                    raise ProtocolError(f'未知消息类型：{kind}')
        except (ConnectionError, OSError):
            pass
        except ProtocolError as exc:
            self._emit('error', f'{address_text}：{exc}')
        finally:
            with self._clients_lock:
                self._clients.pop(address_text, None)
            self._close_connection(connection)
            self._emit('clients', self.snapshot()['clients'])
            self._emit('status', f'Client 已断开：{address_text}')
            with self._threads_lock:
                try:
                    self._threads.remove(threading.current_thread())
                except ValueError:
                    pass

    @staticmethod
    def _close_connection(connection):
        if connection is None:
            return
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            connection.close()
        except OSError:
            pass


class TestClient:
    def __init__(self, host, port, client='test-client', data_id='sine',
                 windows=2, frames=120, interval=0.05, scheme='line'):
        self.host = host
        self.port = int(port)
        self.client = client
        self.data_id = data_id
        self.windows = max(1, int(windows))
        self.frames = max(1, int(frames))
        self.interval = max(0.0, float(interval))
        self.scheme = scheme
        self._stop_event = threading.Event()
        self._thread = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, on_error=None, on_done=None):
        if self.running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, args=(on_error, on_done),
                                        name='remotePlot-test-client', daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()

    def _payload(self, phase, window):
        if self.scheme in ('line', 'scatter'):
            x = [index * 0.1 for index in range(120)]
            return {'x': x, 'y': [math.sin(value + phase + window * 0.6)
                                  + 0.15 * math.cos(2 * value) for value in x]}
        if self.scheme == 'multi_line':
            x = [index * 0.15 for index in range(100)]
            return {'series': [
                {'name': 'sin', 'x': x,
                 'y': [math.sin(value + phase + window * 0.6) for value in x]},
                {'name': 'cos', 'x': x,
                 'y': [math.cos(value + phase + window * 0.6) for value in x]},
            ]}
        if self.scheme == 'bar':
            return {'labels': [f'{index:02d}' for index in range(16)],
                    'values': [math.sin(index * 0.5 + phase + window)
                               for index in range(16)]}
        if self.scheme in ('image', 'heatmap'):
            x = np.linspace(-3.0, 3.0, 48)
            y = np.linspace(-2.0, 2.0, 32)
            z = [[math.sin(value + phase + window)
                  * math.cos(row * 1.3) for value in x] for row in y]
            return {'x': x.tolist(), 'y': y.tolist(), 'z': z}
        if self.scheme == 'surface':
            x = np.linspace(-3.0, 3.0, 48)
            y = np.linspace(-2.0, 2.0, 32)
            z = [[math.sin(value + phase + window)
                  * math.cos(row * 1.3) for value in x] for row in y]
            return {'x': x.tolist(), 'y': y.tolist(), 'z': z}
        if self.scheme == 'subplots':
            x = [index * 0.2 for index in range(30)]
            return {'rows': 2, 'cols': 2, 'plots': [
                {'title': '折线', 'scheme': 'line',
                 'data': {'x': x, 'y': [math.sin(value + phase + window)
                                        for value in x]}},
                {'title': '多线', 'scheme': 'multi_line',
                 'data': {'series': [
                     {'name': 'sin', 'x': x,
                      'y': [math.sin(value + phase + window) for value in x]},
                     {'name': 'cos', 'x': x,
                      'y': [math.cos(value + phase + window) for value in x]},
                 ]}},
                {'title': '柱状图', 'scheme': 'bar',
                 'data': {'labels': ['A', 'B', 'C', 'D', 'E'],
                          'values': [math.cos(index + phase + window)
                                     for index in range(5)]}},
                {'title': '热力图', 'scheme': 'heatmap',
                 'data': {'x': [0, 1, 2, 3], 'y': [0, 1, 2],
                          'z': [[math.sin(col + phase + window) * row
                                 for col in range(4)] for row in range(3)]}},
            ]}
        if self.scheme == 'mesh':
            rows, cols = 16, 22
            vertices = [[(col - cols / 2) * 0.18, (row - rows / 2) * 0.18,
                         math.sin(col * 0.3 + phase + window)
                         * math.cos(row * 0.35)] for row in range(rows)
                        for col in range(cols)]
            faces = []
            for row in range(rows - 1):
                for col in range(cols - 1):
                    a = row * cols + col
                    faces.extend(([a, a + 1, a + cols + 1],
                                  [a, a + cols + 1, a + cols]))
            return {'vertices': vertices, 'faces': faces}
        raise ValueError(f'不支持的测试方案：{self.scheme}')

    def _run(self, on_error, on_done=None):
        try:
            with socket.create_connection((self.host, self.port), timeout=3.0) as connection:
                connection.sendall(encode_message({
                    'type': 'hello', 'client': self.client, 'version': 1}))
                for frame in range(self.frames):
                    if self._stop_event.is_set():
                        break
                    phase = frame * 0.08
                    for window in range(self.windows):
                        name = 'main' if window == 0 else f'aux-{window}'
                        message = {
                            'type': 'data', 'client': self.client,
                            'data_id': self.data_id, 'window': name,
                            'data': self._payload(phase, window),
                        }
                        if frame == 0:
                            message['scheme'] = self.scheme
                        connection.sendall(encode_message(message))
                    if self.interval:
                        self._stop_event.wait(self.interval)
                connection.sendall(encode_message({'type': 'bye'}))
        except Exception as exc:
            if on_error is not None and not self._stop_event.is_set():
                on_error(exc)
        finally:
            if on_done is not None:
                on_done()
