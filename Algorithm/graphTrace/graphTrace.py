# -*- coding: utf-8 -*-
"""graphTrace — 图问题工作台的纯计算核心与不可变动画快照。"""
TOOL_INFO = {
    'desc': '图问题工作台：最短路径、蚁群/旅行商与最小生成树，含坐标构图和可选图库后端',
    'features': ['自定义/NetworkX/rustworkx 三级算法选择', '有向/无向图与欧氏坐标构图',
                 '最短路径、蚁群 TSP、精确 TSP 与生成树', '可逆播放、结果回放与后端交叉自测'],
    'requires': ['numpy', 'matplotlib'],
}

import pathlib
import sys

sys.modules.setdefault('graphTrace', sys.modules[__name__])
_core_dir = str(pathlib.Path(__file__).resolve().parent / 'graphTraceCore')
if _core_dir not in sys.path:
    sys.path.insert(0, _core_dir)
import graphTraceCatalog as catalog
import graphTraceBackends as backends
import graphTraceGeometry as geometry

from collections import deque
from dataclasses import dataclass, replace
from types import MappingProxyType
import heapq
import itertools
import math
from typing import Mapping

import numpy as np


ALGORITHMS = ('Dijkstra', 'A*', 'Bellman-Ford', 'BFS')
_ALIASES = {
    'dijkstra': 'Dijkstra', 'astar': 'A*', 'a*': 'A*', 'a_star': 'A*',
    'bellman-ford': 'Bellman-Ford', 'bellman_ford': 'Bellman-Ford',
    'bf': 'Bellman-Ford', 'bfs': 'BFS',
}
EPS = 1e-12


@dataclass(frozen=True)
class Edge:
    u: str
    v: str
    weight: float = 1.0


@dataclass(frozen=True)
class Graph:
    nodes: tuple = ()
    edges: tuple = ()
    directed: bool = False
    weighted: bool = True
    positions: tuple = ()                 # ((node, x, y), ...)

    def __post_init__(self):
        object.__setattr__(self, 'nodes', tuple(str(n) for n in self.nodes))
        object.__setattr__(self, 'edges', tuple(
            e if isinstance(e, Edge) else Edge(*e) for e in self.edges))
        object.__setattr__(self, 'positions', tuple(
            tuple(p) for p in self.positions))


@dataclass(frozen=True)
class ACOOptions:
    ants: int = 24
    generations: int = 40
    alpha: float = 1.0
    beta: float = 3.0
    evaporation: float = 0.1
    deposit: float = 1.0
    seed: int = 7

    def __post_init__(self):
        for name, low, high in (('ants', 1, 200), ('generations', 1, 500),
                                ('seed', 0, 2**32 - 1)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f'ACO {name} 必须是整数')
            if not low <= value <= high:
                raise ValueError(f'ACO {name} 必须在 {low}~{high} 之间')
        for name in ('alpha', 'beta', 'evaporation', 'deposit'):
            value = _number(getattr(self, name), f'ACO {name}')
            object.__setattr__(self, name, value)
        if self.alpha < 0 or self.beta < 0:
            raise ValueError('ACO alpha/beta 不能为负数')
        if not 0 < self.evaporation < 1:
            raise ValueError('ACO 蒸发率必须在 (0,1) 内')
        if self.deposit <= 0:
            raise ValueError('ACO 沉积强度必须为正数')


@dataclass(frozen=True)
class Run:
    graph: Graph
    algorithm: str
    source: str
    target: object
    frames: tuple
    heuristic_name: str = ''
    path: tuple = ()
    path_cost: float = math.inf
    negative_cycle: tuple = ()
    relaxed_edges: tuple = ()
    task: str = 'shortest_path'
    backend: str = 'custom'
    playback: str = 'step_by_step'
    tour: tuple = ()
    tree: tuple = ()
    total_cost: float = math.inf
    details: Mapping = None

    def __post_init__(self):
        object.__setattr__(self, 'frames', tuple(self.frames))
        object.__setattr__(self, 'negative_cycle', tuple(self.negative_cycle))
        object.__setattr__(self, 'relaxed_edges', tuple(self.relaxed_edges))
        object.__setattr__(self, 'path', tuple(self.path))
        object.__setattr__(self, 'tour', tuple(self.tour))
        object.__setattr__(self, 'tree', tuple(self.tree))
        object.__setattr__(self, 'details', MappingProxyType(dict(self.details or {})))


@dataclass(frozen=True)
class Frame:
    index: int
    total: int
    algorithm: str
    source: str
    target: object
    nodes: tuple
    edges: tuple
    positions: tuple
    distances: Mapping
    predecessors: Mapping
    visited: tuple
    settled: tuple
    frontier: tuple
    current_node: object
    current_edge: object
    predecessor_tree: tuple
    path: tuple
    path_cost: float
    counters: tuple                   # (松弛次数, 扩展/出队次数, 边扫描次数, 轮次)
    event: str
    done: bool = False
    error: str = ''
    negative_cycle: tuple = ()
    last_relaxation: object = None
    task: str = 'shortest_path'
    backend: str = 'custom'
    playback: str = 'step_by_step'
    tour: tuple = ()
    tree: tuple = ()
    total_cost: float = math.inf
    details: Mapping = None

    def __post_init__(self):
        for name in ('nodes', 'edges', 'positions', 'visited', 'settled', 'frontier',
                     'predecessor_tree', 'path', 'negative_cycle', 'tour', 'tree',
                     'counters'):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(self, 'distances', MappingProxyType(dict(self.distances)))
        object.__setattr__(self, 'predecessors', MappingProxyType(dict(self.predecessors)))
        object.__setattr__(self, 'details', MappingProxyType(dict(self.details or {})))


def _fmt(value):
    if math.isinf(value):
        return '∞' if value > 0 else '-∞'
    return f'{value:.6g}'


def _algorithm_name(algorithm):
    key = str(algorithm).strip().lower()
    if key not in _ALIASES:
        raise ValueError('未知算法：' + str(algorithm))
    return _ALIASES[key]


def _number(value, label):
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label} 不是合法数字：{value!r}') from exc
    if not math.isfinite(result):
        raise ValueError(f'{label} 必须是有限数值')
    return result


def validate_graph(graph, algorithm=None):
    """校验并返回规范化的 Graph；算法专属的非负约束也在此检查。"""
    if not isinstance(graph, Graph):
        raise ValueError('graph 必须是 Graph 实例')
    if not graph.nodes:
        raise ValueError('图至少需要一个节点')
    if len(graph.nodes) > 100:
        raise ValueError('节点数不能超过 100')
    if any(not n.strip() for n in graph.nodes):
        raise ValueError('节点名称不能为空')
    if len(set(graph.nodes)) != len(graph.nodes):
        raise ValueError('节点名称不能重复')
    nodes = set(graph.nodes)
    seen = set()
    edges = []
    for edge in graph.edges:
        if edge.u not in nodes or edge.v not in nodes:
            raise ValueError(f'边 {edge.u}→{edge.v} 含有未知节点')
        key = (edge.u, edge.v) if graph.directed else tuple(sorted((edge.u, edge.v)))
        if key in seen:
            raise ValueError(f'重复边：{edge.u}—{edge.v}')
        seen.add(key)
        weight = _number(edge.weight, '边权')
        if not graph.weighted:
            weight = 1.0
        edges.append(Edge(edge.u, edge.v, weight))
    pos = {}
    for item in graph.positions:
        if len(item) != 3:
            raise ValueError('坐标应为 (节点, x, y)')
        node, x, y = item
        if node not in nodes:
            raise ValueError(f'坐标含有未知节点：{node}')
        if node in pos:
            raise ValueError(f'节点坐标重复：{node}')
        pos[node] = (_number(x, 'x 坐标'), _number(y, 'y 坐标'))
    result = Graph(graph.nodes, tuple(edges), bool(graph.directed),
                   bool(graph.weighted), tuple((n, *pos[n]) for n in graph.nodes
                                                if n in pos))
    name = _algorithm_name(algorithm) if algorithm is not None else None
    if name in ('Dijkstra', 'A*') and any(e.weight < 0 for e in result.edges):
        raise ValueError(f'{name} 仅适用于非负边权图；负权请使用 Bellman-Ford')
    if name == 'BFS' and result.weighted and any(
            abs(e.weight - 1.0) > EPS for e in result.edges):
        raise ValueError('BFS 仅适用于无权图，请关闭加权模式')
    return result


def layout_graph(graph, mode='circle'):
    """补齐确定性圆形布局；mode='grid' 可用于方阵节点。"""
    graph = validate_graph(graph)
    existing = {n: (float(x), float(y)) for n, x, y in graph.positions}
    n = len(graph.nodes)
    positions = []
    columns = max(1, int(math.ceil(math.sqrt(n)))) if mode == 'grid' else n
    for i, node in enumerate(graph.nodes):
        if node in existing:
            x, y = existing[node]
        elif mode == 'grid':
            row, col = divmod(i, columns)
            x, y = float(col), float(-row)
        else:
            angle = -math.pi / 2 + 2 * math.pi * i / n
            x, y = math.cos(angle), math.sin(angle)
        positions.append((node, x, y))
    return replace(graph, positions=tuple(positions))


def graph_from_text(text, directed=False, weighted=True):
    """解析 N/E 格式。N name,x,y；E u,v,w；A,B,w 也可作为边。"""
    nodes, edges, positions = [], [], []
    for lineno, raw in enumerate(str(text).splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        head = line.split(None, 1)
        if len(head) == 2 and head[0].upper() in ('N', 'NODE', 'E', 'EDGE',
                                                   'H', 'HEURISTIC'):
            line = head[0] + ',' + head[1]
        fields = [x.strip() for x in line.replace('，', ',').split(',')]
        kind = fields[0].upper()
        try:
            if kind in ('N', 'NODE'):
                if len(fields) not in (2, 4):
                    raise ValueError('节点行应为 N name 或 N name,x,y')
                node = fields[1]
                if not node:
                    raise ValueError('节点名不能为空')
                nodes.append(node)
                if len(fields) == 4:
                    positions.append((node, float(fields[2]), float(fields[3])))
            elif kind in ('E', 'EDGE'):
                if len(fields) not in (3, 4):
                    raise ValueError('边行应为 E u,v 或 E u,v,weight')
                edges.append((fields[1], fields[2],
                              float(fields[3]) if len(fields) == 4 else 1.0))
            elif kind in ('H', 'HEURISTIC'):
                continue                       # 手动启发式由视图单独解析
            elif len(fields) in (2, 3):
                edges.append((fields[0], fields[1],
                              float(fields[2]) if len(fields) == 3 else 1.0))
            else:
                raise ValueError('无法识别该行')
        except (TypeError, ValueError) as exc:
            raise ValueError(f'第 {lineno} 行：{exc}') from exc
    if not nodes:
        for u, v, _ in edges:
            for node in (u, v):
                if node not in nodes:
                    nodes.append(node)
    for node, _, _ in positions:
        if node not in nodes:
            nodes.append(node)
    if not nodes:
        raise ValueError('没有节点')
    graph = Graph(tuple(nodes), tuple(Edge(*e) for e in edges), directed,
                  weighted, tuple(positions))
    return validate_graph(graph)


def heuristic_from_text(text, nodes):
    """解析 A=2, B=0 或 H A,2 形式，返回节点到数值的字典。"""
    values = {}
    if not str(text).strip():
        return values
    for raw in str(text).split(','):
        item = raw.strip()
        if not item:
            continue
        if '=' in item:
            key, value = item.split('=', 1)
        elif ':' in item:
            key, value = item.split(':', 1)
        elif len(item.split()) == 2:
            key, value = item.split()
        else:
            raise ValueError('手动启发式格式应为 A=2, B=0')
        key = key.strip()
        if key.upper() in ('H', 'HEURISTIC'):
            key = key[1:].strip()
        if key not in nodes:
            raise ValueError(f'启发式含有未知节点：{key}')
        values[key] = _number(value.strip(), f'{key} 的启发值')
    return values


def _outgoing(graph):
    result = {n: [] for n in graph.nodes}
    for edge in graph.edges:
        result[edge.u].append(edge)
        if not graph.directed:
            result[edge.v].append(Edge(edge.v, edge.u, edge.weight))
    for node in graph.nodes:
        result[node].sort(key=lambda e: (graph.nodes.index(e.v), e.weight))
    return result


def _heuristics(graph, algorithm, target, heuristic):
    if algorithm != 'A*':
        return {n: 0.0 for n in graph.nodes}, '未使用'
    if target is None:
        return {n: 0.0 for n in graph.nodes}, '0（最短路径树模式）'
    if heuristic is None:
        if len(graph.positions) != len(graph.nodes):
            raise ValueError('A* 默认欧氏启发需要所有节点坐标')
        pos = {n: (x, y) for n, x, y in graph.positions}
        tx, ty = pos[target]
        values = {n: math.hypot(pos[n][0] - tx, pos[n][1] - ty)
                  for n in graph.nodes}
        name = '欧氏距离'
    elif isinstance(heuristic, str):
        if heuristic.lower() in ('zero', '0', '零'):
            values = {n: 0.0 for n in graph.nodes}
            name = '零启发'
        elif heuristic.lower() in ('euclidean', 'euclid', '欧氏'):
            if len(graph.positions) != len(graph.nodes):
                raise ValueError('欧氏启发需要所有节点坐标')
            pos = {n: (x, y) for n, x, y in graph.positions}
            tx, ty = pos[target]
            values = {n: math.hypot(pos[n][0] - tx, pos[n][1] - ty)
                      for n in graph.nodes}
            name = '欧氏距离'
        else:
            raise ValueError('未知启发式：' + heuristic)
    elif isinstance(heuristic, (int, float)):
        value = _number(heuristic, '启发值')
        if value < 0:
            raise ValueError('启发值不能为负')
        values = {n: value for n in graph.nodes}
        values[target] = 0.0
        name = f'常数 {_fmt(value)}'
    elif isinstance(heuristic, Mapping) or callable(heuristic):
        values = {}
        for node in graph.nodes:
            value = heuristic.get(node, 0.0) if isinstance(heuristic, Mapping) \
                else heuristic(node, target)
            value = _number(value, f'{node} 的启发值')
            if value < 0:
                raise ValueError(f'{node} 的启发值不能为负')
            values[node] = value
        name = '手动'
    else:
        raise ValueError('heuristic 必须是 None、字符串、数值、字典或函数')
    if abs(values.get(target, 0.0)) > EPS:
        raise ValueError('目标节点的手动启发值必须为 0')
    for edge in graph.edges:
        pairs = ((edge.u, edge.v),) if graph.directed else (
            (edge.u, edge.v), (edge.v, edge.u))
        for u, v in pairs:
            if values[u] > values[v] + edge.weight + EPS:
                raise ValueError(f'启发式不一致：h({u}) > h({v}) + w({u},{v})')
    # 独立反向 Bellman-Ford 参考距离，额外验证可采纳性。
    reverse = _outgoing(Graph(graph.nodes, tuple(Edge(e.v, e.u, e.weight)
                              for e in graph.edges), True, graph.weighted,
                              graph.positions))
    exact = {n: math.inf for n in graph.nodes}
    exact[target] = 0.0
    for _ in range(len(graph.nodes) - 1):
        changed = False
        for u in graph.nodes:
            for edge in reverse[u]:
                candidate = exact[u] + edge.weight
                if candidate < exact[edge.v] - EPS:
                    exact[edge.v] = candidate
                    changed = True
        if not changed:
            break
    for node in graph.nodes:
        if math.isfinite(exact[node]) and values[node] > exact[node] + EPS:
            raise ValueError(f'启发式不可采纳：h({node}) 超过真实最短距离')
    return values, name


def _path(predecessors, target, source):
    if target is None:
        return ()
    if target == source:
        return (source,)
    if target not in predecessors:
        return ()
    result, seen = [], set()
    node = target
    while node is not None:
        if node == source:
            result.append(source)
            return tuple(reversed(result))
        if node in seen:
            return ()
        seen.add(node)
        result.append(node)
        node = predecessors.get(node)
    return ()


def _cost(path, graph):
    if not path:
        return math.inf
    lookup = {}
    for edge in graph.edges:
        lookup[(edge.u, edge.v)] = edge.weight
        if not graph.directed:
            lookup[(edge.v, edge.u)] = edge.weight
    total = 0.0
    for u, v in zip(path, path[1:]):
        if (u, v) not in lookup:
            return math.inf
        total += lookup[(u, v)]
    return total


def _tree(predecessors):
    return tuple(sorted((u, v) for v, u in predecessors.items() if u is not None))


def _snapshot(records, graph, algorithm, source, target, state):
    distances, predecessors, visited, settled, frontier, current_node, current_edge, \
        path, counters, event, done, error, cycle, last_relaxation = state
    tree = tuple((u, v, next(e.weight for e in graph.edges
                             if (e.u, e.v) == (u, v) or
                             (not graph.directed and (e.v, e.u) == (u, v))))
                 for u, v in _tree(predecessors))
    return Frame(len(records), len(records) + 1, algorithm, source, target,
                 graph.nodes, graph.edges, graph.positions,
                 MappingProxyType(dict(distances)), MappingProxyType(dict(predecessors)),
                 tuple(visited), tuple(settled), tuple(frontier), current_node,
                 current_edge, tree, tuple(path), _cost(path, graph),
                 tuple(counters), event, done, error, tuple(cycle), last_relaxation)


def _freeze(records, graph, algorithm, source, target, heuristic_name,
            negative_cycle=(), relaxed=(), task='shortest_path', backend='custom',
            playback='step_by_step', tour=(), tree=(), total_cost=math.inf,
            details=None):
    total = len(records)
    final = records[-1]
    frames = tuple(replace(f, total=total, task=task, backend=backend,
                           playback=playback) for f in records)
    return Run(graph, algorithm, source, target, frames, heuristic_name,
               final.path, final.path_cost, tuple(negative_cycle), tuple(relaxed),
               task, backend, playback, tuple(tour), tuple(tree), total_cost,
               details or {})


def _base_state(nodes, source):
    return ({n: (0.0 if n == source else math.inf) for n in nodes}, {},
            (), (), (source,), source, None, (), (0, 0, 0, 0),
            f'初始化：{source} 的距离设为 0', False, '', (), None)


def _task_name(task):
    aliases = {'shortest_path': 'shortest_path', 'shortest-path': 'shortest_path',
               'shortest path': 'shortest_path', 'traveling_salesman': 'traveling_salesman',
               'traveling-salesman': 'traveling_salesman', 'tsp': 'traveling_salesman',
               'minimum_spanning_tree': 'minimum_spanning_tree', 'mst': 'minimum_spanning_tree'}
    key = str(task).strip().lower()
    if key not in aliases:
        raise ValueError(f'未知任务：{task}')
    return aliases[key]


def _backend_name(backend):
    aliases = {'custom': 'custom', 'networkx': 'networkx', 'nx': 'networkx',
               'rustworkx': 'rustworkx', 'rx': 'rustworkx'}
    key = str(backend).strip().lower()
    if key not in aliases:
        raise ValueError(f'未知实现来源：{backend}')
    return aliases[key]


def _algorithm_key(task, algorithm, backend):
    allowed = catalog.algorithms_for(backend, task)
    if not allowed:
        raise ValueError(f'{backend} 不可用或不支持任务 {task}')
    key = str(algorithm).strip().lower()
    aliases = {'a*': 'astar', 'a-star': 'astar', 'a_star': 'astar',
               'bellman-ford': 'bellman_ford', 'bf': 'bellman_ford',
               'nearest neighbor + 2-opt': 'nearest_neighbor_2opt',
               'held-karp': 'held_karp', 'greedy tsp': 'greedy_tsp',
               'aco': 'ant_colony', 'ant colony': 'ant_colony',
               'ant colony / aco': 'ant_colony'}
    key = aliases.get(key, key)
    if key not in allowed:
        raise ValueError(f'{backend} 不支持算法 {algorithm}')
    return key


def _undirect(graph):
    """有向图转无向：反向弧合并为一条边并取较小权重。"""
    index, edges, merged = {}, [], 0
    for edge in graph.edges:
        pair = tuple(sorted((edge.u, edge.v)))
        if pair not in index:
            index[pair] = len(edges)
            edges.append(edge)
        else:
            merged += 1
            position = index[pair]
            if edge.weight < edges[position].weight:
                edges[position] = Edge(edges[position].u, edges[position].v,
                                       edge.weight)
    return replace(graph, edges=tuple(edges), directed=False), merged


def _components(graph):
    adjacency = {node: set() for node in graph.nodes}
    for edge in graph.edges:
        if edge.u != edge.v:
            adjacency[edge.u].add(edge.v)
            adjacency[edge.v].add(edge.u)
    order = {node: i for i, node in enumerate(graph.nodes)}
    seen, components = set(), []
    for node in graph.nodes:
        if node in seen:
            continue
        stack, component = [node], []
        seen.add(node)
        while stack:
            current = stack.pop()
            component.append(current)
            for neighbour in adjacency[current]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
        components.append(sorted(component, key=order.__getitem__))
    return components


def _connect_components(graph):
    """无向图补连不连通分量：有坐标按最小欧氏距离桥接，否则按权重 1 成链。"""
    components = _components(graph)
    if len(components) <= 1:
        return graph, 0, ''
    positions = {node: (x, y) for node, x, y in graph.positions}
    edges, added = list(graph.edges), 0
    if len(positions) == len(graph.nodes):
        component_of = {node: i for i, component in enumerate(components)
                        for node in component}
        parent = list(range(len(components)))

        def find(item):
            while parent[item] != item:
                parent[item] = parent[parent[item]]
                item = parent[item]
            return item

        candidates = []
        for i in range(len(graph.nodes)):
            for j in range(i + 1, len(graph.nodes)):
                u, v = graph.nodes[i], graph.nodes[j]
                if component_of[u] != component_of[v]:
                    x1, y1 = positions[u]
                    x2, y2 = positions[v]
                    candidates.append((math.hypot(x1 - x2, y1 - y2), i, j))
        candidates.sort()
        for distance, i, j in candidates:
            u, v = graph.nodes[i], graph.nodes[j]
            a, b = find(component_of[u]), find(component_of[v])
            if a != b:
                parent[a] = b
                edges.append(Edge(u, v, distance))
                added += 1
                if added == len(components) - 1:
                    break
        method = '欧氏距离'
    else:
        representatives = [component[0] for component in components]
        for u, v in zip(representatives, representatives[1:]):
            edges.append(Edge(u, v, 1.0))
            added += 1
        method = '默认权重 1'
    return replace(graph, edges=tuple(edges)), added, method


def _shortest_closure(graph, nodes, index):
    """非负边权图的全源最短路矩阵；存在负权时返回 None。"""
    if any(edge.weight < 0 for edge in graph.edges):
        return None
    count = len(nodes)
    matrix = [[math.inf] * count for _ in range(count)]
    for i in range(count):
        matrix[i][i] = 0.0
    for edge in graph.edges:
        if edge.u == edge.v:
            continue
        i, j = index[edge.u], index[edge.v]
        if edge.weight < matrix[i][j]:
            matrix[i][j] = edge.weight
            if not graph.directed:
                matrix[j][i] = edge.weight
    for k in range(count):
        row_k = matrix[k]
        for i in range(count):
            through = matrix[i][k]
            if math.isinf(through):
                continue
            row_i = matrix[i]
            for j in range(count):
                candidate = through + row_k[j]
                if candidate < row_i[j]:
                    row_i[j] = candidate
    return matrix


def _complete_graph(graph):
    """补全缺失边/弧：有坐标取欧氏距离，否则取最短路距离，不可达取 1。"""
    nodes = graph.nodes
    count = len(nodes)
    index = {node: i for i, node in enumerate(nodes)}
    if graph.directed:
        present = {(edge.u, edge.v) for edge in graph.edges if edge.u != edge.v}
        missing = [(i, j) for i in range(count) for j in range(count)
                   if i != j and (nodes[i], nodes[j]) not in present]
    else:
        present = {tuple(sorted((index[edge.u], index[edge.v])))
                   for edge in graph.edges if edge.u != edge.v}
        missing = [(i, j) for i in range(count) for j in range(i + 1, count)
                   if (i, j) not in present]
    if not missing:
        return graph, 0, ''
    positions = {node: (x, y) for node, x, y in graph.positions}
    added = []
    if len(positions) == count:
        for i, j in missing:
            x1, y1 = positions[nodes[i]]
            x2, y2 = positions[nodes[j]]
            added.append(Edge(nodes[i], nodes[j], math.hypot(x1 - x2, y1 - y2)))
        method = '欧氏距离'
    else:
        closure = _shortest_closure(graph, nodes, index)
        unreachable = False
        for i, j in missing:
            distance = None if closure is None else closure[i][j]
            if distance is None or not math.isfinite(distance):
                unreachable = True
                distance = 1.0
            added.append(Edge(nodes[i], nodes[j], distance))
        if closure is None:
            method = '默认权重 1'
        elif unreachable:
            method = '最短路距离（不可达时取 1）'
        else:
            method = '最短路距离'
    return (replace(graph, edges=tuple(graph.edges) + tuple(added)),
            len(added), method)


def _adapt_graph(graph, task, key, backend, target=None):
    """按任务/算法要求自动调整图，返回 (图, 算法键, 说明元组)。"""
    notes = []
    if task == 'minimum_spanning_tree':
        if graph.directed:
            graph, merged = _undirect(graph)
            suffix = f'，合并 {merged} 对反向边' if merged else ''
            notes.append(f'MST 需要无向图：已自动转为无向图{suffix}')
        graph, added, method = _connect_components(graph)
        if added:
            notes.append(f'MST 需要连通图：已自动补连 {added} 条桥边（{method}）')
    elif task == 'traveling_salesman':
        if backend == 'networkx' and graph.directed:
            graph, merged = _undirect(graph)
            suffix = f'，合并 {merged} 对反向边' if merged else ''
            notes.append(f'NetworkX TSP 仅支持无向图：已自动转为无向图{suffix}')
        graph, added, method = _complete_graph(graph)
        if added:
            notes.append(f'TSP 需要完全图：已自动补全 {added} 条缺失边（{method}）')
        if key == 'ant_colony':
            weights = [edge.weight for edge in graph.edges]
            if weights and min(weights) < 0:
                shift = -min(weights)
                graph = replace(graph, edges=tuple(
                    Edge(edge.u, edge.v, edge.weight + shift)
                    for edge in graph.edges))
                notes.append(f'ACO 需要非负边权：已为全部边权整体平移 +{_fmt(shift)}'
                             f'（最优回路不变，成本含偏移）')
    else:
        if key == 'bfs' and graph.weighted and any(
                abs(edge.weight - 1.0) > EPS for edge in graph.edges):
            graph = replace(graph, weighted=False, edges=tuple(
                Edge(edge.u, edge.v, 1.0) for edge in graph.edges))
            notes.append('BFS 按最少跳数计算：已自动忽略边权')
        if key in ('dijkstra', 'astar') and any(
                edge.weight < 0 for edge in graph.edges):
            label = catalog.algorithm_label(backend, task, key)
            key = 'bellman_ford'
            notes.append(f'检测到负权边：{label} 不适用，已自动改用 Bellman-Ford')
        if backend == 'rustworkx' and key == 'astar' and target is None:
            key = 'dijkstra'
            notes.append('rustworkx A* 需要指定终点：全树模式已自动改用 Dijkstra')
    return graph, key, tuple(notes)


def adapt_graph(graph, task, algorithm=None, backend='custom', target=None):
    """按任务/算法要求自动调整图，返回 (调整后图, 算法键, 说明元组)。

    TSP 自动补全完全图（优先欧氏距离，其次最短路距离，不可达取 1），
    NetworkX TSP 与 MST 自动转为无向图，MST 自动补连桥边，BFS 自动忽略
    边权，负权边下 Dijkstra/A* 自动改用 Bellman-Ford，ACO 负权整体平移。
    """
    task = _task_name(task)
    backend = _backend_name(backend)
    if algorithm is None:
        allowed = catalog.algorithms_for(backend, task)
        if not allowed:
            raise ValueError(f'{backend} 不可用或不支持任务 {task}')
        key = allowed[0]
    else:
        key = _algorithm_key(task, algorithm, backend)
    graph = validate_graph(graph)
    return _adapt_graph(graph, task, key, backend, target)


def build_run(graph, algorithm, source, target=None, heuristic=None):
    """兼容旧接口：使用自定义后端执行最短路径任务。"""
    labels = {'dijkstra': 'Dijkstra', 'astar': 'A*', 'bellman_ford': 'Bellman-Ford',
              'bfs': 'BFS'}
    name = labels.get(str(algorithm).lower(), algorithm)
    return build_task_run(graph, 'shortest_path', name, source, target,
                          backend='custom', heuristic=heuristic)


def build_task_run(graph, task, algorithm, source=None, target=None, backend='custom',
                   heuristic=None, aco=None):
    """按“实现来源 / 任务 / 算法”构建不可变动画或明确标注的结果回放。

    图不满足任务/算法要求时会自动调整（补全完全图、转为无向、补连桥边、
    忽略边权或改用 Bellman-Ford），说明写入 Run.details['adjustments']。
    """
    task = _task_name(task)
    backend = _backend_name(backend)
    key = _algorithm_key(task, algorithm, backend)
    graph = validate_graph(graph)
    if task == 'shortest_path':
        if source not in graph.nodes:
            raise ValueError(f'未知起点：{source}')
        if target is not None and target not in graph.nodes:
            raise ValueError(f'未知终点：{target}')
        graph, key, notes = _adapt_graph(graph, task, key, backend, target)
        if backend != 'custom':
            if key == 'astar':
                heuristic, _ = _heuristics(layout_graph(graph), 'A*', target, heuristic)
            result = backends.solve_backend(graph, task, key, backend, source,
                                            target, heuristic)
            run = _replay_run(graph, task, key, source, target, backend, result)
        else:
            run = _build_shortest_run(graph, key, source, target, heuristic)
    else:
        if source is not None and source not in graph.nodes:
            raise ValueError(f'未知起点：{source}')
        graph, key, notes = _adapt_graph(graph, task, key, backend, target)
        if backend != 'custom':
            result = backends.solve_backend(graph, task, key, backend, source,
                                            target, heuristic)
            run = _replay_run(graph, task, key, source, target, backend, result)
        else:
            run = _build_custom_task_run(graph, task, key, source, aco)
    if notes:
        details = dict(run.details)
        details['adjustments'] = '；'.join(notes)
        run = replace(run, details=details)
    return run


def _build_shortest_run(graph, algorithm, source, target=None, heuristic=None):
    name = _algorithm_name(algorithm)
    graph = validate_graph(graph, name)
    if source not in graph.nodes:
        raise ValueError(f'未知起点：{source}')
    if target is not None and target not in graph.nodes:
        raise ValueError(f'未知终点：{target}')
    graph = layout_graph(graph)
    h, heuristic_name = _heuristics(graph, name, target, heuristic)
    outgoing = _outgoing(graph)
    records = []
    relaxed = []

    def emit(state):
        records.append(_snapshot(records, graph, name, source, target, state))

    if name in ('Dijkstra', 'A*'):
        state = list(_base_state(graph.nodes, source))
        distances, predecessors, visited, settled, frontier, current, current_edge, \
            path, counters, event, done, error, cycle, last_relaxation = state
        heap, sequence = [], 0
        heapq.heappush(heap, (h[source], sequence, source))
        emit(tuple(state))
        while heap:
            priority, _, u = heapq.heappop(heap)
            if u in settled:
                continue
            distances[u] = priority if name == 'Dijkstra' else distances[u]
            settled = tuple((*settled, u))
            counters = (counters[0], counters[1] + 1, counters[2], counters[3])
            frontier = tuple(n for n in graph.nodes
                             if n not in settled and math.isfinite(distances[n]))
            current, current_edge = u, None
            event = f'取出{"最小 f" if name == "A*" else "最小距离"}节点 {u}，标记已确定'
            emit((distances, predecessors, visited, settled, frontier, current,
                  current_edge, path, counters, event, False, error, cycle,
                  last_relaxation))
            if target is not None and u == target:
                path = _path(predecessors, target, source)
                event = f'目标 {target} 已确定，最短距离 {_fmt(distances[target])}'
                emit((distances, predecessors, visited, settled, frontier, current,
                      None, path, counters, event, True, '', (), last_relaxation))
                break
            for edge in outgoing[u]:
                if edge.v in settled:
                    continue
                counters = (counters[0], counters[1], counters[2] + 1, counters[3])
                current_edge = edge
                candidate = distances[u] + edge.weight
                event = (f'检查 {u}→{edge.v}：{_fmt(distances[u])} + '
                         f'{_fmt(edge.weight)} = {_fmt(candidate)}')
                emit((distances, predecessors, visited, settled, frontier, current,
                      current_edge, path, counters, event, False, '', (),
                      last_relaxation))
                if candidate < distances[edge.v] - EPS:
                    old = distances[edge.v]
                    distances[edge.v] = candidate
                    predecessors[edge.v] = u
                    visited = tuple(n for n in graph.nodes if n not in visited and
                                    math.isfinite(distances[n]))
                    counters = (counters[0] + 1, counters[1], counters[2], counters[3])
                    relaxed.append(edge)
                    last_relaxation = edge
                    sequence += 1
                    heapq.heappush(heap, (candidate + h[edge.v], sequence, edge.v))
                    frontier = tuple(n for n in graph.nodes if n not in settled and
                                     math.isfinite(distances[n]))
                    event = (f'松弛成功 {u}→{edge.v}：{_fmt(old)} → '
                             f'{_fmt(candidate)}')
                    emit((distances, predecessors, visited, settled, frontier,
                          current, current_edge, path, counters, event, False, '',
                          (), last_relaxation))
                else:
                    event = f'{u}→{edge.v} 未改进当前距离'
                    emit((distances, predecessors, visited, settled, frontier,
                          current, current_edge, path, counters, event, False, '',
                          (), last_relaxation))
        else:
            path = _path(predecessors, target, source)
            event = ('搜索结束：存在不可达节点' if target is not None and not path
                     else '搜索结束：最短路径树已完成')
            emit((distances, predecessors, visited, settled, (), current, None,
                  path, counters, event, True, '', (), last_relaxation))
            return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)
        return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)

    if name == 'BFS':
        state = list(_base_state(graph.nodes, source))
        distances, predecessors, visited, settled, frontier, current, current_edge, \
            path, counters, event, done, error, cycle, last_relaxation = state
        queue = deque([source])
        visited = (source,)
        emit((distances, predecessors, visited, settled, frontier, current,
              current_edge, path, counters, event, False, '', (), None))
        while queue:
            u = queue.popleft()
            settled = tuple((*settled, u))
            counters = (counters[0], counters[1] + 1, counters[2], counters[3])
            current, current_edge = u, None
            frontier = tuple(queue)
            event = f'出队 {u}，按跳数 {distances[u]:g} 扩展'
            emit((distances, predecessors, visited, settled, frontier, current,
                  current_edge, path, counters, event, False, '', (),
                  last_relaxation))
            if target is not None and u == target:
                path = _path(predecessors, target, source)
                emit((distances, predecessors, visited, settled, frontier, current,
                      None, path, counters, f'目标 {target} 已到达，最少跳数 '
                      f'{distances[target]:g}', True, '', (), last_relaxation))
                return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)
            for edge in outgoing[u]:
                counters = (counters[0], counters[1], counters[2] + 1, counters[3])
                current_edge = edge
                event = f'检查 {u}—{edge.v}（BFS 忽略边权）'
                emit((distances, predecessors, visited, settled, frontier, current,
                      current_edge, path, counters, event, False, '', (),
                      last_relaxation))
                if edge.v not in visited:
                    distances[edge.v] = distances[u] + 1.0
                    predecessors[edge.v] = u
                    visited = tuple((*visited, edge.v))
                    queue.append(edge.v)
                    frontier = tuple(queue)
                    counters = (counters[0] + 1, counters[1], counters[2], counters[3])
                    last_relaxation = edge
                    event = f'首次发现 {edge.v}，跳数 = {distances[edge.v]:g}'
                    emit((distances, predecessors, visited, settled, frontier,
                          current, current_edge, path, counters, event, False, '',
                          (), last_relaxation))
                else:
                    emit((distances, predecessors, visited, settled, frontier,
                          current, current_edge, path, counters,
                          f'{edge.v} 已发现，BFS 不重复入队', False, '', (),
                          last_relaxation))
        path = _path(predecessors, target, source)
        event = ('搜索结束：目标不可达' if target is not None and not path
                 else '搜索结束：最短跳数树已完成')
        emit((distances, predecessors, visited, settled, (), current, None, path,
              counters, event, True, '', (), last_relaxation))
        return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)

    # Bellman-Ford：每轮每条有向边都产生检查/松弛事件，最后独立检测负环。
    arcs = tuple(edge for e in graph.edges for edge in (
        (e, Edge(e.v, e.u, e.weight)) if not graph.directed else (e,)))
    state = list(_base_state(graph.nodes, source))
    distances, predecessors, visited, settled, frontier, current, current_edge, \
        path, counters, event, done, error, cycle, last_relaxation = state
    emit(tuple(state))
    for pass_index in range(1, len(graph.nodes)):
        changed = False
        counters = (counters[0], counters[1], counters[2], pass_index)
        for edge in arcs:
            if not math.isfinite(distances[edge.u]):
                continue
            counters = (counters[0], counters[1], counters[2] + 1, pass_index)
            current, current_edge = edge.u, edge
            candidate = distances[edge.u] + edge.weight
            event = (f'第 {pass_index} 轮检查 {edge.u}→{edge.v}：'
                     f'{_fmt(candidate)}')
            emit((distances, predecessors, visited, settled, frontier, current,
                  current_edge, path, counters, event, False, '', (),
                  last_relaxation))
            if candidate < distances[edge.v] - EPS:
                old = distances[edge.v]
                distances[edge.v] = candidate
                predecessors[edge.v] = edge.u
                visited = tuple(n for n in graph.nodes if n not in visited and
                                math.isfinite(distances[n]))
                counters = (counters[0] + 1, counters[1], counters[2], pass_index)
                relaxed.append(edge)
                last_relaxation = edge
                changed = True
                event = (f'第 {pass_index} 轮松弛 {edge.u}→{edge.v}：'
                         f'{_fmt(old)} → {_fmt(candidate)}')
                emit((distances, predecessors, visited, settled, frontier, current,
                      current_edge, path, counters, event, False, '', (),
                      last_relaxation))
        if not changed:
            path = _path(predecessors, target, source)
            event = f'第 {pass_index} 轮无更新，Bellman-Ford 收敛'
            emit((distances, predecessors, visited, settled, (), current, None,
                  path, counters, event, True, '', (), last_relaxation))
            return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)
    # 第 n 轮仍可松弛即存在从 source 可达的负环。
    for edge in arcs:
        if math.isfinite(distances[edge.u]) and \
                distances[edge.u] + edge.weight < distances[edge.v] - EPS:
            node = edge.v
            for _ in graph.nodes:
                node = predecessors.get(node)
                if node is None:
                    break
            cycle_nodes, seen = [], set()
            while node is not None and node not in seen:
                seen.add(node)
                cycle_nodes.append(node)
                node = predecessors.get(node)
            cycle_edges = []
            if node is not None:
                for a, b in zip(cycle_nodes, cycle_nodes[1:]):
                    found = next((e for e in graph.edges if
                                  (e.u, e.v) == (b, a) or
                                  (not graph.directed and
                                   (e.v, e.u) == (b, a))), None)
                    if found is not None:
                        cycle_edges.append(found)
                found = next((e for e in graph.edges if
                              (e.u, e.v) == (node, cycle_nodes[-1]) or
                              (not graph.directed and
                               (e.v, e.u) == (node, cycle_nodes[-1]))), None)
                if found is not None:
                    cycle_edges.append(found)
            emit((distances, predecessors, visited, settled, (), edge.u, edge,
                  (), counters, f'负环检测：{edge.u}→{edge.v} 仍可松弛',
                  True, '检测到从起点可达的负权环，最短距离无有限定义',
                  tuple(cycle_edges), edge))
            return _freeze(records, graph, name, source, target, heuristic_name,
                           tuple(cycle_edges), relaxed)
    path = _path(predecessors, target, source)
    emit((distances, predecessors, visited, settled, (), current, None, path,
          counters, '完成全部轮次，未检测到负环', True, '', (), last_relaxation))
    return _freeze(records, graph, name, source, target, heuristic_name,
                       relaxed=relaxed)


def _edge_for(graph, u, v):
    for edge in graph.edges:
        if (edge.u, edge.v) == (u, v) or (not graph.directed and
                                        (edge.v, edge.u) == (u, v)):
            return edge
    raise ValueError(f'图中不存在边：{u}—{v}')


def _tour_cost(tour, graph):
    if len(tour) < 2 or tour[0] != tour[-1]:
        return math.inf
    return _cost(tour, graph)


def _require_complete(graph, directed_ok=True):
    if not directed_ok and graph.directed:
        raise ValueError('该任务仅支持无向图')
    adjacency = _outgoing(graph)
    if any(len({edge.v for edge in adjacency[node] if edge.v != node})
           != len(graph.nodes) - 1 for node in graph.nodes):
        raise ValueError('TSP 需要完全图；坐标构图请选择“完全图”')


def _task_snapshot(records, graph, algorithm, source, target, task, backend,
                   playback, distances, predecessors, visited, settled, frontier,
                   current_node, current_edge, path, tree, counters, event, done,
                   error='', total_cost=math.inf, details=None):
    tree_data = tuple((edge.u, edge.v, edge.weight) for edge in tree)
    frame_data = Frame(
        len(records), len(records) + 1, algorithm, source, target, graph.nodes,
        graph.edges, graph.positions, distances, predecessors, visited, settled,
        frontier, current_node, current_edge, tree_data, path,
        _cost(path, graph) if task == 'shortest_path' else math.inf,
        counters, event, done, error, (), current_edge, task, backend, playback,
        path if task == 'traveling_salesman' else (), tree, total_cost,
        details or {})
    records.append(frame_data)
    return frame_data


def _selected_distances(graph, edges, source):
    adjacency = {node: [] for node in graph.nodes}
    for edge in edges:
        adjacency[edge.u].append((edge.v, edge.weight))
        if not graph.directed:
            adjacency[edge.v].append((edge.u, edge.weight))
    distances = {node: math.inf for node in graph.nodes}
    predecessors = {}
    if source not in distances:
        return distances, predecessors
    distances[source] = 0.0
    predecessors[source] = None
    queue = deque([source])
    while queue:
        u = queue.popleft()
        for v, weight in adjacency[u]:
            if math.isinf(distances[v]):
                distances[v] = distances[u] + weight
                predecessors[v] = u
                queue.append(v)
    return distances, predecessors


def _replay_run(graph, task, algorithm, source, target, backend, result):
    records = []
    start = graph.nodes[0] if source is None else source
    route = (start,) if task == 'traveling_salesman' else ()
    tree = ()
    _task_snapshot(records, graph, algorithm, source, target, task, backend,
                   'result_replay', {}, {}, (), (), (), None, None, route, tree,
                   (0, 0, 0, 0), f'{backend} 已完成计算；以下按结果顺序回放，不冒充搜索过程',
                   False, details=result.details)
    for index, edge in enumerate(result.edges):
        if task == 'traveling_salesman':
            route += (edge.v,)
            total = _cost(route, graph)
        else:
            total = sum(e.weight for e in tree) + edge.weight \
                if task == 'minimum_spanning_tree' else math.inf
        tree = (*tree, edge)
        distances, predecessors = _selected_distances(graph, tree, start) \
            if task == 'shortest_path' else ({}, {})
        visited = tuple(node for node in graph.nodes if any(
            node in (e.u, e.v) for e in tree))
        _task_snapshot(records, graph, algorithm, source, target, task, backend,
                       'result_replay', distances, predecessors, visited, visited,
                       (), edge.v, edge, route, tree, (0, 0, index + 1, 0),
                       f'结果回放 {index + 1}/{len(result.edges)}：{edge.u}—{edge.v}',
                       False, total_cost=total, details=result.details)
    if task == 'shortest_path':
        final_path = result.path
        final_cost = result.cost
        final_tree = result.edges
        final_total = math.inf
        distances, predecessors = _selected_distances(graph, final_tree, start)
        if final_path:
            distances = {node: math.inf for node in graph.nodes}
            predecessors = {final_path[0]: None}
            for i, (u, v) in enumerate(zip(final_path, final_path[1:]), 1):
                distances[v] = distances[u] + _edge_for(graph, u, v).weight
                predecessors[v] = u
    elif task == 'traveling_salesman':
        final_path = result.tour
        final_cost = math.inf
        final_tree = result.edges
        final_total = result.total_cost
        distances, predecessors = {}, {}
    else:
        final_path = ()
        final_cost = math.inf
        final_tree = result.edges
        final_total = result.total_cost
        distances, predecessors = {}, {}
    visited = tuple(node for node in graph.nodes if any(
        node in (e.u, e.v) for e in final_tree))
    _task_snapshot(records, graph, algorithm, source, target, task, backend,
                   'result_replay', distances, predecessors, visited, visited, (),
                   None, None, final_path, final_tree, (0, 0, len(final_tree), 0),
                   '结果回放完成', True, total_cost=final_total,
                   details=result.details)
    return Run(graph, algorithm, source, target,
               tuple(replace(f, total=len(records)) for f in records),
               '', final_path, final_cost, (), (), task, backend,
               'result_replay', result.tour, final_tree, final_total,
               result.details)


def _build_custom_task_run(graph, task, algorithm, source, aco=None):
    graph = layout_graph(graph)
    start = graph.nodes[0] if source is None else source
    if task == 'minimum_spanning_tree':
        return _custom_mst_run(graph, algorithm, start)
    return _custom_tsp_run(graph, algorithm, start, aco)


def _custom_mst_run(graph, algorithm, source):
    if graph.directed:
        raise ValueError('MST 仅支持无向图')
    outgoing = _outgoing(graph)
    reached = {source}
    stack = [source]
    while stack:
        for edge in outgoing[stack.pop()]:
            if edge.v not in reached:
                reached.add(edge.v)
                stack.append(edge.v)
    if len(reached) != len(graph.nodes):
        raise ValueError('MST 仅支持连通无向图')
    records, tree = [], []
    total = 0.0
    _task_snapshot(records, graph, algorithm, source, None, 'minimum_spanning_tree',
                   'custom', 'step_by_step', {}, {}, (), (), (), source, None, (),
                   (), (0, 0, 0, 0), f'初始化：从 {source} 开始构造最小生成树', False)
    if algorithm == 'kruskal':
        parent = {node: node for node in graph.nodes}

        def find(node):
            while parent[node] != node:
                parent[node] = parent[parent[node]]
                node = parent[node]
            return node

        arcs = sorted(graph.edges, key=lambda e: (
            e.weight, graph.nodes.index(e.u), graph.nodes.index(e.v)))
        for index, edge in enumerate(arcs, 1):
            a, b = find(edge.u), find(edge.v)
            accepted = a != b
            if accepted:
                parent[a] = b
                tree.append(edge)
                total += edge.weight
            visited = tuple(node for node in graph.nodes if any(
                node in (e.u, e.v) for e in tree))
            _task_snapshot(records, graph, algorithm, source, None,
                           'minimum_spanning_tree', 'custom', 'step_by_step', {}, {},
                           visited, visited, (), edge.u, edge, (), tuple(tree),
                           (len(tree), 0, index, 0),
                           f'{"加入" if accepted else "跳过会成环的边"} {edge.u}—{edge.v}',
                           accepted and len(tree) == len(graph.nodes) - 1,
                           total_cost=total)
            if len(tree) == len(graph.nodes) - 1:
                break
    else:
        distances = {node: math.inf for node in graph.nodes}
        best = {node: None for node in graph.nodes}
        distances[source] = 0.0
        reached = set()
        scans = 0
        while len(tree) < len(graph.nodes) - 1:
            candidates = [node for node in graph.nodes if node not in reached and
                          math.isfinite(distances[node])]
            if not candidates:
                raise ValueError('Prim 无法连接全部节点')
            u = min(candidates, key=lambda node: (distances[node],
                                                  graph.nodes.index(node)))
            reached.add(u)
            edge = best[u]
            if edge is not None:
                tree.append(edge)
                total += edge.weight
            visited = tuple(node for node in graph.nodes if node in reached)
            _task_snapshot(records, graph, algorithm, source, None,
                           'minimum_spanning_tree', 'custom', 'step_by_step',
                           dict(distances), {}, visited, visited, tuple(candidates),
                           u, edge, (), tuple(tree), (len(tree), len(reached), scans, 0),
                           f'Prim 确定 {u}，当前键值 {_fmt(distances[u])}', False,
                           total_cost=total)
            for candidate in outgoing[u]:
                scans += 1
                if candidate.v in reached:
                    continue
                improved = candidate.weight < distances[candidate.v] - EPS
                if improved:
                    distances[candidate.v] = candidate.weight
                    best[candidate.v] = candidate
                frontier = tuple(node for node in graph.nodes if node not in reached and
                                 math.isfinite(distances[node]))
                _task_snapshot(records, graph, algorithm, source, None,
                               'minimum_spanning_tree', 'custom', 'step_by_step',
                               dict(distances), {}, visited, visited, frontier, u,
                               candidate, (), tuple(tree),
                               (len(tree), len(reached), scans, 0),
                               f'{"更新" if improved else "保留"}到 {candidate.v} 的候选边',
                               False, total_cost=total)
        records[-1] = replace(records[-1], done=True, current_edge=None,
                              event='Prim 完成：生成树覆盖全部节点')
    return Run(graph, algorithm, source, None,
               tuple(replace(f, total=len(records), task='minimum_spanning_tree')
                     for f in records), '', (), math.inf, (), (),
               'minimum_spanning_tree', 'custom', 'step_by_step', (),
               tuple(tree), total, {})


def _custom_tsp_run(graph, algorithm, source, aco=None):
    _require_complete(graph)
    if len(graph.nodes) < 2:
        raise ValueError('TSP 至少需要 2 个节点')
    if algorithm == 'held_karp':
        if len(graph.nodes) > 12:
            raise ValueError('Held-Karp 精确算法最多支持 12 个节点')
        return _held_karp_run(graph, source)
    if algorithm == 'ant_colony':
        return _ant_colony_run(graph, source, aco)
    return _nearest_neighbor_run(graph, source)


def _held_karp_run(graph, source):
    nodes = graph.nodes
    n = len(nodes)
    index = {node: i for i, node in enumerate(nodes)}
    weights = {(e.u, e.v): e.weight for e in graph.edges}
    if not graph.directed:
        weights.update({(e.v, e.u): e.weight for e in graph.edges})
    start = index[source]
    dp = {(1 << start, start): 0.0}
    parents = {}
    records = []
    _task_snapshot(records, graph, 'held_karp', source, None, 'traveling_salesman',
                   'custom', 'milestones', {}, {}, (), (), (), source, None,
                   (source,), (), (0, 0, 0, 0), '初始化 Held-Karp 子集动态规划', False)
    full = (1 << n) - 1
    for size in range(2, n + 1):
        masks = [mask for mask in range(1 << n) if mask.bit_count() == size and
                 mask & (1 << start)]
        for mask in masks:
            for last in range(n):
                if last == start or not mask & (1 << last):
                    continue
                previous = mask ^ (1 << last)
                choices = [(dp[(previous, j)] + weights[(nodes[j], nodes[last])], j)
                           for j in range(n) if (previous, j) in dp]
                if choices:
                    value, parent = min(choices)
                    dp[(mask, last)] = value
                    parents[(mask, last)] = parent
        best = min((value, last) for (mask, last), value in dp.items()
                   if mask.bit_count() == size)
        _task_snapshot(records, graph, 'held_karp', source, None, 'traveling_salesman',
                       'custom', 'milestones', {}, {}, (), (), (), nodes[best[1]],
                       None, (), (), (len(dp), 0, 0, size),
                       f'已求解 {len(masks)} 个大小为 {size} 的子集；当前局部最优 '
                       f'{_fmt(best[0])}', size == n, total_cost=best[0])
    value, last = min((value + weights[(nodes[j], source)], j)
                      for (mask, j), value in dp.items() if mask == full)
    body = [nodes[last]]
    mask = full
    while last != start:
        last = parents[(mask, last)]
        body.append(nodes[last])
        mask ^= 1 << index[body[-2]]
    body.reverse()
    tour = tuple(body + [source])
    total = _tour_cost(tour, graph)
    records[-1] = _task_snapshot(records, graph, 'held_karp', source, None,
                                 'traveling_salesman', 'custom', 'milestones', {}, {},
                                 nodes, nodes, (), None, None, tour, (),
                                 (len(dp), 0, 0, n), 'Held-Karp 完成：回溯得到精确最优回路',
                                 True, total_cost=total)
    return Run(graph, 'held_karp', source, None,
               tuple(replace(f, total=len(records), task='traveling_salesman')
                     for f in records), '', tour, total, (), (),
               'traveling_salesman', 'custom', 'milestones', tour, (), total, {})


def _nearest_neighbor_run(graph, source):
    outgoing = _outgoing(graph)
    records, route = [], [source]
    remaining = set(graph.nodes) - {source}
    current = source
    scans = 0
    _task_snapshot(records, graph, 'nearest_neighbor_2opt', source, None,
                   'traveling_salesman', 'custom', 'step_by_step', {}, {}, (), (),
                   (), current, None, tuple(route), (), (0, 0, 0, 0),
                   f'最近邻构造从 {source} 出发', False)
    while remaining:
        candidates = [edge for edge in outgoing[current] if edge.v in remaining]
        if not candidates:
            raise ValueError('最近邻构造进入死路；请使用完全图')
        edge = min(candidates, key=lambda e: (e.weight,
                                              graph.nodes.index(e.v)))
        scans += 1
        current = edge.v
        remaining.remove(current)
        route.append(current)
        _task_snapshot(records, graph, 'nearest_neighbor_2opt', source, None,
                       'traveling_salesman', 'custom', 'step_by_step', {}, {},
                       tuple(route), tuple(route), tuple(remaining), current, edge,
                       tuple(route), (), (0, 0, scans, 0),
                       f'选择最近未访问节点 {current}，边长 {_fmt(edge.weight)}', False,
                       total_cost=_cost(route, graph))
    closing = _edge_for(graph, current, source)
    route.append(source)
    _task_snapshot(records, graph, 'nearest_neighbor_2opt', source, None,
                   'traveling_salesman', 'custom', 'step_by_step', {}, {}, graph.nodes,
                   graph.nodes, (), source, closing, tuple(route), (),
                   (0, 0, scans + 1, 0), '闭合最近邻回路，开始局部改进', False,
                   total_cost=_tour_cost(route, graph))
    improvements = 0
    if graph.directed:
        records[-1] = replace(records[-1], done=True,
                              event='最近邻回路完成；有向图不执行反向 2-opt')
    else:
        changed = True
        while changed:
            changed = False
            body = route[:-1]
            for i in range(1, len(body) - 1):
                for j in range(i + 1, len(body)):
                    a, b, c, d = body[i - 1], body[i], body[j], body[(j + 1) % len(body)]
                    old = _edge_for(graph, a, b).weight + _edge_for(graph, c, d).weight
                    new = _edge_for(graph, a, c).weight + _edge_for(graph, b, d).weight
                    if new < old - EPS:
                        body[i:j + 1] = reversed(body[i:j + 1])
                        route = body + [body[0]]
                        improvements += 1
                        changed = True
                        _task_snapshot(records, graph, 'nearest_neighbor_2opt', source,
                                       None, 'traveling_salesman', 'custom',
                                       'step_by_step', {}, {}, graph.nodes, graph.nodes,
                                       (), b, _edge_for(graph, a, c), tuple(route), (),
                                       (improvements, 0, scans, improvements),
                                       f'2-opt 改进 {improvements}：成本降至 '
                                       f'{_fmt(_tour_cost(route, graph))}', False,
                                       total_cost=_tour_cost(route, graph))
                        break
                if changed:
                    break
        records[-1] = replace(records[-1], done=True, current_edge=None,
                              event=f'2-opt 完成：{improvements} 次改进，回路成本 '
                                    f'{_fmt(_tour_cost(route, graph))}')
    total = _tour_cost(route, graph)
    return Run(graph, 'nearest_neighbor_2opt', source, None,
               tuple(replace(f, total=len(records), task='traveling_salesman')
                     for f in records), '', route, total, (), (),
               'traveling_salesman', 'custom', 'step_by_step', route, (), total, {})


def _aco_options(aco):
    if aco is None:
        return ACOOptions()
    if isinstance(aco, ACOOptions):
        return aco
    if not isinstance(aco, Mapping):
        raise ValueError('aco 必须是 ACOOptions 或参数字典')
    fields = ACOOptions.__dataclass_fields__
    unknown = set(aco) - set(fields)
    if unknown:
        raise ValueError('未知 ACO 参数：' + ', '.join(sorted(map(str, unknown))))
    values = dict(aco)
    for name in ('ants', 'generations', 'seed'):
        if name in values:
            try:
                values[name] = int(values[name])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f'ACO {name} 必须是整数') from exc
    return ACOOptions(**values)


def _ant_colony_run(graph, source, aco=None):
    options = _aco_options(aco)
    nodes = graph.nodes
    n = len(nodes)
    if n > 50:
        raise ValueError('ACO 演示最多支持 50 个节点')
    if options.ants * options.generations * max(1, n - 1) > 500000:
        raise ValueError('ACO 转移次数过多，请减少蚂蚁数或代数')
    weights = geometry.distance_matrix(graph)
    if any(not math.isfinite(weights[i][j]) or weights[i][j] < 0
           for i in range(n) for j in range(n) if i != j):
        raise ValueError('ACO 需要有限非负边权完全图')
    start = nodes.index(source)
    rng = np.random.default_rng(options.seed)
    initial_cost = 0.0
    current = start
    remaining = set(range(n)) - {start}
    while remaining:
        nxt = min(remaining, key=lambda j: (weights[current][j], j))
        initial_cost += weights[current][nxt]
        current = nxt
        remaining.remove(nxt)
    initial_cost += weights[current][start]
    tau0 = 1.0 / (options.evaporation * max(initial_cost, EPS))
    pheromone = np.full((n, n), tau0, dtype=float)
    eta = np.ones((n, n), dtype=float)
    for i in range(n):
        for j in range(n):
            if i != j:
                eta[i, j] = 1.0 / max(weights[i][j], EPS)

    records = []
    best_tour, best_cost = (), math.inf
    transitions = 0

    def emit(route, generation, ant, event, cost=math.inf, done=False,
             extra=None):
        details = {
            'generation': generation, 'ant': ant,
            'phase': extra.get('phase', 'ant') if extra else 'initial',
            'best_tour': tuple(nodes[i] for i in best_tour),
            'best_cost': best_cost, 'transitions': transitions,
            'tau_range': (float(pheromone.min()), float(pheromone.max())),
            'alpha': options.alpha, 'beta': options.beta,
            'evaporation': options.evaporation,
        }
        if extra:
            details.update(extra)
        names = tuple(nodes[i] for i in route)
        _task_snapshot(records, graph, 'ant_colony', source, None,
                       'traveling_salesman', 'custom', 'step_by_step', {}, {},
                       names[:-1] if len(names) > 1 else names, names[:-1],
                       tuple(nodes[i] for i in set(range(n)) - set(route)),
                       names[-1], None, names, (), (generation, ant, transitions, 0),
                       event, done, total_cost=best_cost, details=details)

    emit([start], 0, 0, f'初始化 {options.ants} 只蚂蚁、{options.generations} 代；'
                       f'初始信息素 {_fmt(tau0)}')
    for generation in range(1, options.generations + 1):
        ant_tours, ant_costs = [], []
        for ant in range(1, options.ants + 1):
            route, unvisited = [start], set(range(n)) - {start}
            current = start
            while unvisited:
                candidates = np.array(sorted(unvisited), dtype=int)
                logs = (options.alpha * np.log(pheromone[current, candidates]) +
                        options.beta * np.log(eta[current, candidates]))
                probabilities = np.exp(logs - logs.max())
                probabilities /= probabilities.sum()
                nxt = int(rng.choice(candidates, p=probabilities))
                transitions += 1
                route.append(nxt)
                unvisited.remove(nxt)
                current = nxt
            route.append(start)
            cost = float(sum(weights[i][j] for i, j in zip(route, route[1:])))
            ant_tours.append(route)
            ant_costs.append(cost)
            if cost < best_cost - EPS:
                best_tour, best_cost = tuple(route), cost
            emit(route, generation, ant,
                 f'第 {generation} 代蚂蚁 {ant}/{options.ants}：'
                 f'回路成本 {_fmt(cost)}；全局最优 {_fmt(best_cost)}',
                 extra={'ant_cost': cost, 'ant_tour': tuple(nodes[i] for i in route)})

        iteration_best = int(np.argmin(ant_costs))
        pheromone *= 1.0 - options.evaporation
        for rank, route in enumerate((ant_tours[iteration_best], best_tour), 1):
            amount = options.deposit * (n / len(route[:-1])) / \
                (ant_costs[iteration_best] if route is ant_tours[iteration_best]
                 else best_cost)
            for i, j in zip(route, route[1:]):
                pheromone[i, j] += amount
                if not graph.directed:
                    pheromone[j, i] += amount
        extra = {'phase': 'update', 'iteration_best': ant_costs[iteration_best],
                 'pheromone': tuple(tuple(float(v) for v in row)
                                    for row in pheromone)}
        emit(best_tour or [start], generation, options.ants,
             f'第 {generation} 代信息素更新：蒸发率 {options.evaporation:g}，'
             f'强化本代最优与历史最优；最优成本 {_fmt(best_cost)}',
             done=generation == options.generations, extra=extra)

    tour = tuple(nodes[i] for i in best_tour)
    total = _tour_cost(tour, graph)
    details = {'ants': options.ants, 'generations': options.generations,
               'seed': options.seed, 'best_cost': total,
               'pheromone': tuple(tuple(float(v) for v in row)
                                  for row in pheromone)}
    return Run(graph, 'ant_colony', source, None,
               tuple(replace(f, total=len(records), task='traveling_salesman')
                     for f in records), '', tour, total, (), (),
               'traveling_salesman', 'custom', 'step_by_step', tour, (), total,
               details)


def frame(run, index):
    """按索引取快照；索引必须是 [0, total_frames) 内的整数。"""
    if not isinstance(run, Run):
        raise ValueError('run 必须是 Run 实例')
    index = int(index)
    if index < 0 or index >= len(run.frames):
        raise IndexError(f'帧索引越界：{index}')
    return run.frames[index]


def _self_test():
    """独立参考实现 + API/动画不变量测试。"""
    checks = 0

    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    def close(a, b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)

    def reference(graph, source):
        # 与产品算法不同的 Floyd-Warshall 参考。
        n = len(graph.nodes)
        idx = {node: i for i, node in enumerate(graph.nodes)}
        d = [[math.inf] * n for _ in range(n)]
        for i in range(n):
            d[i][i] = 0.0
        for e in graph.edges:
            i, j = idx[e.u], idx[e.v]
            d[i][j] = min(d[i][j], e.weight)
            if not graph.directed:
                d[j][i] = min(d[j][i], e.weight)
        for k in range(n):
            for i in range(n):
                for j in range(n):
                    d[i][j] = min(d[i][j], d[i][k] + d[k][j])
        return {node: d[idx[source]][idx[node]] for node in graph.nodes}

    weighted = Graph(('A', 'B', 'C', 'D', 'E'), (
        Edge('A', 'B', 5), Edge('A', 'C', 1), Edge('C', 'B', 3),
        Edge('B', 'D', 1), Edge('C', 'D', 5), Edge('D', 'E', 3)), True, True,
        (('A', 0, 0), ('B', 2, 0), ('C', 0, 2), ('D', 3, 0), ('E', 4, 0)))
    expected = reference(weighted, 'A')
    check(expected['E'] == 8, '参考距离错误')
    for algorithm in ('Dijkstra', 'A*', 'Bellman-Ford'):
        run = build_run(weighted, algorithm, 'A', 'E')
        last = frame(run, run.frames[-1].index)
        check(last.done and not last.error, algorithm + ' 未正常完成')
        check(all(close(last.distances[n], expected[n]) for n in weighted.nodes),
              algorithm + ' 距离与 Floyd-Warshall 不符')
        check(last.path == ('A', 'C', 'B', 'D', 'E'), algorithm + ' 路径错误')
        check(close(last.path_cost, 8), algorithm + ' 路径成本错误')
        check(last.total == len(run.frames), algorithm + ' 总帧数错误')
        previous = (-1, -1, -1, -1)
        for f in run.frames:
            check(f.total == len(run.frames), '每帧总帧数不一致')
            check(all(a <= b for a, b in zip(previous, f.counters)),
                  algorithm + ' 计数器倒退')
            check(tuple(f.distances) == weighted.nodes, '距离节点不完整')
            check(isinstance(f.nodes, tuple) and isinstance(f.edges, tuple),
                  '节点/边不是不可变元组')
            previous = f.counters
        again = build_run(weighted, algorithm, 'A', 'E')
        check(run == again, algorithm + ' 不确定')
    a_star = build_run(weighted, 'A*', 'A', 'E')
    check(a_star.heuristic_name == '欧氏距离', '默认启发式不是欧氏')
    check(frame(a_star, 0).frontier == ('A',), '初始前沿错误')
    check(frame(a_star, a_star.frames[-1].index).path_cost == 8, 'A* 成本错误')
    tree = build_run(weighted, 'A*', 'A')
    check(tree.target is None and tree.frames[-1].done, '无目标 A* 树失败')
    check(tree.heuristic_name.startswith('0'), '无目标时应使用零启发')
    for algorithm in ('Dijkstra', 'A*', 'Bellman-Ford'):
        same = build_run(weighted, algorithm, 'A', 'A')
        check(same.path == ('A',) and same.path_cost == 0,
              algorithm + ' 起点即终点处理错误')
    same_bfs = build_run(replace(weighted, weighted=False,
                                 edges=tuple(replace(e, weight=1.0)
                                             for e in weighted.edges)),
                         'BFS', 'A', 'A')
    check(same_bfs.path == ('A',) and same_bfs.path_cost == 0,
          'BFS 起点即终点处理错误')

    undirected = replace(weighted, directed=False)
    reference_undirected = reference(undirected, 'E')
    run_u = build_run(undirected, 'Dijkstra', 'E')
    check(all(close(run_u.frames[-1].distances[n], reference_undirected[n])
              for n in undirected.nodes), '无向图距离错误')
    check(run_u.frames[-1].path_cost == math.inf, '无目标不应显示路径')
    run_bf_u = build_run(undirected, 'Bellman-Ford', 'E')
    check(all(close(run_bf_u.frames[-1].distances[n], reference_undirected[n])
              for n in undirected.nodes), 'Bellman-Ford 无向边必须双向松弛')
    undirected_cycle = Graph(('S', 'A'), (Edge('S', 'A', -2),), False)
    check(build_run(undirected_cycle, 'Bellman-Ford', 'S').frames[-1].error,
          '无向负边应形成长度为二的负环')

    disconnected = Graph(('S', 'A', 'T'), (Edge('S', 'A', 2),), True)
    for algorithm in ('Dijkstra', 'A*', 'Bellman-Ford', 'BFS'):
        g = disconnected if algorithm != 'BFS' else replace(disconnected, weighted=False)
        run = build_run(g, algorithm, 'S', 'T')
        check(run.frames[-1].done and run.frames[-1].path == (), '不可达处理错误')
        check(math.isinf(run.frames[-1].distances['T']), '不可达距离应为无穷')

    bfs_graph = Graph(('S', 'A', 'B', 'T'), (
        Edge('S', 'A', 100), Edge('S', 'B', 1), Edge('A', 'B', 1),
        Edge('B', 'T', 50), Edge('A', 'T', 1)), True, False)
    bfs = build_run(bfs_graph, 'BFS', 'S', 'T')
    check(bfs.path == ('S', 'A', 'T') and bfs.path_cost == 2,
          'BFS 未按跳数或未忽略权')
    check(bfs.frames[-1].distances['T'] == 2, 'BFS 距离不是跳数')

    negative = Graph(('S', 'A', 'B', 'T'), (
        Edge('S', 'A', 5), Edge('S', 'B', 2), Edge('B', 'A', -4),
        Edge('A', 'T', 1), Edge('B', 'T', 8)), True, True,
        (('S', 0, 0), ('A', 1, 0), ('B', 0, 1), ('T', 2, 0)))
    run_n = build_run(negative, 'Bellman-Ford', 'S', 'T')
    check(run_n.path == ('S', 'B', 'A', 'T') and run_n.path_cost == -1,
          '负边 Bellman-Ford 错误')
    check(not run_n.frames[-1].error, '负边被误判为负环')
    check(any('松弛' in f.event for f in run_n.frames), 'BF 缺少松弛事件')
    check(run_n.relaxed_edges, 'BF 未记录松弛边')

    cycle = Graph(('S', 'A', 'B'), (
        Edge('S', 'A', 1), Edge('A', 'B', -3), Edge('B', 'A', 1)), True)
    run_c = build_run(cycle, 'Bellman-Ford', 'S')
    check(run_c.frames[-1].error and run_c.negative_cycle,
          '负环未被检测')
    check(run_c.frames[-1].path == (), '负环不应产生有限路径')
    far_cycle = Graph(('S', 'X', 'A', 'B'), (
        Edge('X', 'A', 1), Edge('A', 'B', -2), Edge('B', 'A', 1)), True)
    check(not build_run(far_cycle, 'Bellman-Ford', 'S').frames[-1].error,
          '不可达负环不应被报告')

    for bad in (
        lambda: build_run(weighted, 'Dijkstra', 'missing'),
        lambda: build_run(weighted, 'A*', 'A', 'E', {'A': -1}),
        lambda: build_run(weighted, 'A*', 'A', 'E', {'A': 100}),
        lambda: build_run(weighted, 'A*', 'A', 'E', {'A': 2, 'B': 0, 'C': 0,
                                                    'D': 0, 'E': 1}),
    ):
        try:
            bad()
        except ValueError:
            checks += 1
        else:
            raise AssertionError('非法输入未被拒绝')

    consistent = {'A': 4, 'B': 0, 'C': 3, 'D': 3, 'E': 0}
    check(build_run(weighted, 'A*', 'A', 'E', consistent).path_cost == 8,
          '一致手动启发式失败')

    adapted = build_run(negative, 'Dijkstra', 'S', 'T')
    check(adapted.algorithm == 'Bellman-Ford' and
          adapted.path == ('S', 'B', 'A', 'T') and close(adapted.path_cost, -1) and
          'Bellman-Ford' in adapted.details.get('adjustments', ''),
          '负权 Dijkstra 未自动改用 Bellman-Ford')
    adapted_star = build_run(negative, 'A*', 'S', 'T')
    check(adapted_star.algorithm == 'Bellman-Ford' and
          adapted_star.path == ('S', 'B', 'A', 'T') and
          'Bellman-Ford' in adapted_star.details.get('adjustments', ''),
          '负权 A* 未自动改用 Bellman-Ford')
    try:
        validate_graph(negative, 'Dijkstra')
    except ValueError:
        checks += 1
    else:
        raise AssertionError('底层 validate_graph 仍应严格拒绝负权 Dijkstra')
    adapted_bfs = build_run(weighted, 'BFS', 'A', 'E')
    check(not adapted_bfs.graph.weighted and
          all(edge.weight == 1.0 for edge in adapted_bfs.graph.edges) and
          adapted_bfs.path == ('A', 'B', 'D', 'E') and
          close(adapted_bfs.path_cost, 3) and
          '忽略边权' in adapted_bfs.details.get('adjustments', ''),
          '加权图 BFS 未自动忽略边权')

    sparse_points = (('A', 0, 0), ('B', 1, 0), ('C', 2, 0), ('D', 3, 0))
    sparse = Graph(('A', 'B', 'C', 'D'), (
        Edge('A', 'B', 1), Edge('B', 'C', 1), Edge('A', 'C', 4), Edge('C', 'D', 1)),
        False, True, sparse_points)
    adapted_tsp = build_task_run(sparse, 'traveling_salesman',
                                 'nearest_neighbor_2opt')
    check(adapted_tsp.graph.nodes == sparse.nodes and
          len(adapted_tsp.graph.edges) == 6 and
          close(_edge_for(adapted_tsp.graph, 'A', 'D').weight, 3.0) and
          adapted_tsp.tour[0] == adapted_tsp.tour[-1] == 'A' and
          len(set(adapted_tsp.tour[:-1])) == 4 and
          close(adapted_tsp.total_cost,
                _tour_cost(adapted_tsp.tour, adapted_tsp.graph)) and
          adapted_tsp.frames[-1].done and
          '完全图' in adapted_tsp.details.get('adjustments', ''),
          '稀疏图 TSP 未自动补全完全图')
    again_graph, again_key, again_notes = adapt_graph(
        adapted_tsp.graph, 'traveling_salesman', 'nearest_neighbor_2opt')
    check(again_graph == adapted_tsp.graph and
          again_key == 'nearest_neighbor_2opt' and again_notes == (),
          '完全图二次适配应保持无变化')
    directed_sparse = Graph(('A', 'B', 'C'), (
        Edge('A', 'B', 2), Edge('B', 'C', 2)), True, True,
        (('A', 0, 0), ('B', 1, 0), ('C', 2, 0)))
    directed_tsp = build_task_run(directed_sparse, 'traveling_salesman',
                                  'nearest_neighbor_2opt')
    check(directed_tsp.graph.directed and len(directed_tsp.graph.edges) == 6 and
          all((u, v) in {(edge.u, edge.v) for edge in directed_tsp.graph.edges}
              for i, u in enumerate(directed_tsp.graph.nodes)
              for j, v in enumerate(directed_tsp.graph.nodes) if i != j) and
          directed_tsp.frames[-1].done and
          '完全图' in directed_tsp.details.get('adjustments', ''),
          '有向稀疏图 TSP 未自动补全有向完全图')
    nopos = Graph(('A', 'B', 'C'), (Edge('A', 'B', 2), Edge('B', 'C', 3)),
                  False, True)
    closure_tsp = build_task_run(nopos, 'traveling_salesman', 'held_karp')
    check(len(closure_tsp.graph.edges) == 3 and
          close(_edge_for(closure_tsp.graph, 'A', 'C').weight, 5.0) and
          close(closure_tsp.total_cost, 10.0) and closure_tsp.frames[-1].done and
          '最短路距离' in closure_tsp.details.get('adjustments', ''),
          '无坐标 TSP 未按最短路距离补全')
    isolated = Graph(('A', 'B', 'C'), (Edge('A', 'B', 1),), False, True)
    isolated_tsp = build_task_run(isolated, 'traveling_salesman', 'held_karp')
    check(len(isolated_tsp.graph.edges) == 3 and
          close(isolated_tsp.total_cost, 3.0) and isolated_tsp.frames[-1].done and
          '不可达时取 1' in isolated_tsp.details.get('adjustments', ''),
          '含孤立节点 TSP 未自动补全')
    pair = Graph(('A', 'B'), (Edge('A', 'B', 2),), False, True,
                 (('A', 0, 0), ('B', 3, 4)))
    for pair_algorithm in ('nearest_neighbor_2opt', 'held_karp'):
        pair_run = build_task_run(pair, 'traveling_salesman', pair_algorithm)
        check(pair_run.frames[-1].done and pair_run.tour == ('A', 'B', 'A') and
              close(pair_run.total_cost, 4.0),
              f'{pair_algorithm} 两节点 TSP 失败')
    neg_tsp = Graph(('A', 'B', 'C'), (
        Edge('A', 'B', -2), Edge('B', 'C', 1), Edge('A', 'C', 3)), False, True)
    shifted_aco = build_task_run(neg_tsp, 'traveling_salesman', 'ant_colony', 'A',
                                 aco={'ants': 4, 'generations': 2, 'seed': 7})
    check(shifted_aco.frames[-1].done and
          close(min(edge.weight for edge in shifted_aco.graph.edges), 0.0) and
          '平移' in shifted_aco.details.get('adjustments', ''),
          'ACO 负权边未自动整体平移')
    directed_mst_graph = Graph(('A', 'B', 'C'), (
        Edge('A', 'B', 2), Edge('B', 'A', 3), Edge('B', 'C', 1)), True, True)
    merged_mst = build_task_run(directed_mst_graph, 'minimum_spanning_tree',
                                'kruskal')
    check(not merged_mst.graph.directed and len(merged_mst.tree) == 2 and
          close(merged_mst.total_cost, 3.0) and merged_mst.frames[-1].done and
          '无向图' in merged_mst.details.get('adjustments', ''),
          '有向图 MST 未自动转为无向图')
    split = Graph(('A', 'B', 'C', 'D'), (Edge('A', 'B', 1), Edge('C', 'D', 1)),
                  False, True,
                  (('A', 0, 0), ('B', 1, 0), ('C', 5, 0), ('D', 6, 0)))
    bridged = build_task_run(split, 'minimum_spanning_tree', 'prim')
    check(len(bridged.tree) == 3 and close(bridged.total_cost, 6.0) and
          bridged.frames[-1].done and
          '桥边' in bridged.details.get('adjustments', ''),
          '非连通图 MST 未自动补连桥边')
    split_nopos = Graph(('A', 'B', 'C'), (Edge('A', 'B', 1),), False, True)
    chained = build_task_run(split_nopos, 'minimum_spanning_tree', 'kruskal')
    check(len(chained.tree) == 2 and close(chained.total_cost, 2.0) and
          chained.frames[-1].done and
          '默认权重 1' in chained.details.get('adjustments', ''),
          '无坐标非连通图 MST 未按默认权重补连')
    parsed = graph_from_text('N A,0,0\nN B,2,0\nE A,B,3\nH B,0',
                             directed=True, weighted=True)
    check(parsed.nodes == ('A', 'B') and parsed.edges[0].weight == 3,
          '文本图解析失败')
    check(heuristic_from_text('A=2, B:0', ('A', 'B')) == {'A': 2.0, 'B': 0.0},
          '手动启发式解析失败')
    check(layout_graph(Graph(('B', 'A'), ())).positions[0][0] == 'B',
          '布局必须保持节点顺序')
    try:
        frame(build_run(weighted, 'Dijkstra', 'A'), -1)
    except IndexError:
        checks += 1
    else:
        raise AssertionError('负帧索引未拒绝')
    points = geometry.points_from_text('A,0,0\nB,2,0\nC,2,2\nD,0,2\nE,1,1')
    metric = geometry.graph_from_points(points)
    check(len(metric.nodes) == 5 and len(metric.edges) == 10,
          '坐标完全图构建错误')
    check(close(_edge_for(metric, 'A', 'B').weight, 2.0),
          '坐标距离不是欧氏距离')
    knn = geometry.graph_from_points(points, mode='knn', k=2)
    check(len(knn.edges) >= 5 and all(e.weight == math.dist(
        dict((n, (x, y)) for n, x, y in points)[e.u],
        dict((n, (x, y)) for n, x, y in points)[e.v]) for e in knn.edges),
        'KNN 坐标构图错误')

    mst_expected = 4.0 * math.sqrt(2.0)
    for mst_algorithm in ('kruskal', 'prim'):
        mst = build_task_run(metric, 'minimum_spanning_tree', mst_algorithm)
        check(mst.frames[-1].done and close(mst.total_cost, mst_expected),
              mst_algorithm + ' MST 成本错误')
        check(len(mst.tree) == len(metric.nodes) - 1, mst_algorithm + ' 树边数错误')
        check(all(f.task == 'minimum_spanning_tree' for f in mst.frames),
              'MST 帧任务标记错误')

    exact = build_task_run(metric, 'traveling_salesman', 'held_karp')
    heuristic_tsp = build_task_run(metric, 'traveling_salesman',
                                   'nearest_neighbor_2opt')
    check(exact.frames[-1].done and exact.tour[0] == exact.tour[-1],
          'Held-Karp 回路错误')
    check(len(set(exact.tour[:-1])) == len(metric.nodes), 'TSP 未访问全部节点')
    check(close(exact.total_cost, _tour_cost(exact.tour, metric)),
          'TSP 总成本与回路不一致')
    check(heuristic_tsp.total_cost + EPS >= exact.total_cost,
          '2-opt 结果不应优于精确最优解')
    body = metric.nodes
    brute = min(_cost((body[0], *permutation, body[0]), metric)
                for permutation in itertools.permutations(body[1:]))
    check(close(exact.total_cost, brute), 'Held-Karp 与暴力枚举不一致')
    try:
        too_many = Graph(tuple(f'N{i}' for i in range(13)), tuple(
            Edge(f'N{i}', f'N{j}', 1.0) for i in range(13) for j in range(i + 1, 13)))
        build_task_run(too_many, 'traveling_salesman', 'held_karp')
    except ValueError:
        checks += 1
    else:
        raise AssertionError('Held-Karp 节点上限未生效')

    for source_name in catalog.available_sources():
        if source_name == 'custom':
            continue
        for backend_algorithm in ('dijkstra', 'bellman_ford', 'bfs'):
            native = build_task_run(weighted, 'shortest_path', backend_algorithm,
                                    'A', 'E', backend=source_name)
            expected_cost = 3.0 if backend_algorithm == 'bfs' else 8.0
            valid_path = len(native.path) - 1 == expected_cost if backend_algorithm == 'bfs' \
                else native.path == ('A', 'C', 'B', 'D', 'E')
            check(native.frames[-1].done and valid_path,
                  f'{source_name}/{backend_algorithm} 路径交叉验证失败')
            check(close(native.path_cost, expected_cost),
                  f'{source_name}/{backend_algorithm} 成本交叉验证失败')
            check(native.playback == 'result_replay' and all(
                f.playback == 'result_replay' for f in native.frames),
                '库算法必须明确标为结果回放')
        for mst_algorithm in catalog.algorithms_for(source_name,
                                                    'minimum_spanning_tree'):
            native_mst = build_task_run(metric, 'minimum_spanning_tree',
                                        mst_algorithm, backend=source_name)
            check(close(native_mst.total_cost, mst_expected),
                  f'{source_name}/{mst_algorithm} MST 交叉验证失败')
        if 'traveling_salesman' in catalog.tasks_for(source_name):
            native_tsp = build_task_run(metric, 'traveling_salesman',
                                        'christofides', backend=source_name)
            check(native_tsp.tour[0] == native_tsp.tour[-1] and
                  len(set(native_tsp.tour[:-1])) == len(metric.nodes) and
                  close(native_tsp.total_cost, _tour_cost(native_tsp.tour, metric)) and
                  native_tsp.total_cost + EPS >= exact.total_cost,
                  f'{source_name} Christofides 回路交叉验证失败')
            adapted_native = build_task_run(directed_sparse, 'traveling_salesman',
                                            'christofides', backend=source_name)
            adjustments = adapted_native.details.get('adjustments', '')
            check(not adapted_native.graph.directed and
                  len(adapted_native.graph.edges) == 3 and
                  adapted_native.tour[0] == adapted_native.tour[-1] and
                  len(set(adapted_native.tour[:-1])) == 3 and
                  adapted_native.frames[-1].done and
                  '无向图' in adjustments and '完全图' in adjustments,
                  f'{source_name} 有向稀疏图 Christofides 未自动适配')
            pair_native = build_task_run(pair, 'traveling_salesman',
                                         'christofides', backend=source_name)
            check(pair_native.tour == ('A', 'B', 'A') and
                  close(pair_native.total_cost, 4.0) and
                  pair_native.frames[-1].done,
                  f'{source_name} 两节点 TSP 失败')

    bfs_backend = replace(weighted, weighted=False)
    for source_name in catalog.available_sources():
        if source_name != 'custom':
            bfs_native = build_task_run(bfs_backend, 'shortest_path', 'bfs',
                                        'A', 'E', backend=source_name)
            check(bfs_native.path_cost == float(len(bfs_native.path) - 1),
                  f'{source_name} BFS 必须按跳数计成本')

    aco_options = {'ants': 12, 'generations': 12, 'alpha': 1.2, 'beta': 2.5,
                   'evaporation': .15, 'deposit': 1.5, 'seed': 42}
    aco = build_task_run(metric, 'traveling_salesman', 'ant_colony', 'A',
                         aco=aco_options)
    repeated = build_task_run(metric, 'traveling_salesman', 'ACO', 'A',
                              aco=aco_options)
    check(aco.tour == repeated.tour and aco.total_cost == repeated.total_cost and
          tuple((f.event, dict(f.details)) for f in aco.frames) ==
          tuple((f.event, dict(f.details)) for f in repeated.frames),
          '相同种子的 ACO 快照必须完全可复现')
    check(aco.playback == 'step_by_step' and aco.frames[-1].done,
          'ACO 必须展示真实算法过程')
    check(aco.tour[0] == aco.tour[-1] == 'A' and
          len(set(aco.tour[:-1])) == len(metric.nodes), 'ACO 回路未覆盖全部节点')
    check(close(aco.total_cost, _tour_cost(aco.tour, metric)) and
          aco.total_cost + EPS >= exact.total_cost, 'ACO 成本不合法或优于精确解')
    check(all(f.total == len(aco.frames) and f.task == 'traveling_salesman'
              for f in aco.frames), 'ACO 帧不变量错误')
    previous_best = math.inf
    previous_tau = None
    for f in aco.frames:
        best = f.details['best_cost']
        check(best <= previous_best + EPS, 'ACO 全局最优不能变差')
        previous_best = min(previous_best, best)
        if 'pheromone' in f.details:
            matrix = f.details['pheromone']
            check(len(matrix) == len(metric.nodes) and all(
                len(row) == len(matrix) and all(math.isfinite(v) and v > 0
                                                for v in row) for row in matrix),
                'ACO 信息素矩阵必须有限且为正')
            if previous_tau is not None:
                check(matrix != previous_tau, '每代信息素必须实际更新')
            previous_tau = matrix
        if f.details['phase'] == 'ant':
            check(math.isfinite(f.details['ant_cost']) and
                  f.details['ant_cost'] > 0, 'ACO 蚂蚁必须完成合法回路')
    check(sum('pheromone' in f.details for f in aco.frames) ==
          aco_options['generations'], 'ACO 应逐代输出信息素快照')
    changed_seed = build_task_run(metric, 'traveling_salesman', 'ant_colony', 'A',
                                  aco={**aco_options, 'seed': 43})
    check(tuple(f.event for f in aco.frames) != tuple(f.event for f in changed_seed.frames),
          '不同种子应改变随机构造过程')
    directed_metric = Graph(metric.nodes, tuple(
        arc for e in metric.edges for arc in (e, Edge(e.v, e.u, e.weight))),
        True, True, metric.positions)
    directed_aco = build_task_run(directed_metric, 'traveling_salesman',
                                  'ant_colony', 'A',
                                  aco={'ants': 4, 'generations': 2})
    check(directed_aco.frames[-1].done, '有向完全图 ACO 失败')
    for bad in ({'ants': 0}, {'generations': 501}, {'evaporation': 1},
                {'alpha': -1}, {'deposit': 0}, {'seed': -1}, {'unknown': 1}):
        try:
            build_task_run(metric, 'traveling_salesman', 'ant_colony', 'A', aco=bad)
        except ValueError:
            checks += 1
        else:
            raise AssertionError(f'非法 ACO 参数未拒绝：{bad}')

    check(catalog.backend_available('networkx') ==
          backends.backend_available('networkx'), '目录与后端可用性检测不一致')
    print(f'GRAPHTRACE_SELFTEST_OK {checks}')


if __name__ == '__main__':
    _self_test()
