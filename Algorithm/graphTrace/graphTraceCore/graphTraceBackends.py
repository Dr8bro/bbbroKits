# -*- coding: utf-8 -*-
"""Optional NetworkX/rustworkx adapters for graphTrace.

The optional libraries and the graphTrace data model are deliberately not
imported at module import time.  Adapter results contain the original Edge
objects from the input graph, so this module is safe to import from the core.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, FrozenInstanceError
import importlib
import math


_BACKENDS = {
    'networkx': 'networkx',
    'nx': 'networkx',
    'rustworkx': 'rustworkx',
    'rx': 'rustworkx',
}
_TASKS = {
    'shortest_path': 'shortest_path',
    'shortest-path': 'shortest_path',
    'shortest path': 'shortest_path',
    'minimum_spanning_tree': 'minimum_spanning_tree',
    'minimum-spanning-tree': 'minimum_spanning_tree',
    'minimum spanning tree': 'minimum_spanning_tree',
    'mst': 'minimum_spanning_tree',
    'traveling_salesman': 'traveling_salesman',
    'traveling-salesman': 'traveling_salesman',
    'traveling salesman': 'traveling_salesman',
    'tsp': 'traveling_salesman',
}
_ALGORITHMS = {
    'shortest_path': {
        'dijkstra': 'dijkstra',
        'astar': 'astar',
        'a*': 'astar',
        'a-star': 'astar',
        'a_star': 'astar',
        'bellman_ford': 'bellman_ford',
        'bellman-ford': 'bellman_ford',
        'bellman ford': 'bellman_ford',
        'bf': 'bellman_ford',
        'bfs': 'bfs',
    },
    'minimum_spanning_tree': {
        'kruskal': 'kruskal',
        'prim': 'prim',
        'boruvka': 'boruvka',
        'borůvka': 'boruvka',
    },
    'traveling_salesman': {
        'christofides': 'christofides',
        'greedy_tsp': 'greedy_tsp',
        'greedy-tsp': 'greedy_tsp',
        'greedy tsp': 'greedy_tsp',
        'greedy': 'greedy_tsp',
    },
}
_SUPPORTED = {
    ('networkx', 'shortest_path'): ('dijkstra', 'astar', 'bellman_ford', 'bfs'),
    ('networkx', 'minimum_spanning_tree'): ('kruskal', 'prim', 'boruvka'),
    ('networkx', 'traveling_salesman'): ('christofides', 'greedy_tsp'),
    ('rustworkx', 'shortest_path'): ('dijkstra', 'astar', 'bellman_ford', 'bfs'),
    ('rustworkx', 'minimum_spanning_tree'): ('kruskal',),
}


@dataclass(frozen=True)
class BackendResult:
    """A task-neutral, immutable backend result.

    ``details`` is copied into a normal dict and every value is converted to
    text.  Numeric costs remain available in ``cost`` and ``total_cost``.
    """

    path: tuple = ()
    cost: float = math.inf
    edges: tuple = ()
    tour: tuple = ()
    total_cost: float = math.inf
    details: dict = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, 'path', tuple(str(node) for node in self.path))
        object.__setattr__(self, 'tour', tuple(str(node) for node in self.tour))
        object.__setattr__(self, 'edges', tuple(self.edges))
        object.__setattr__(self, 'cost', float(self.cost))
        object.__setattr__(self, 'total_cost', float(self.total_cost))
        object.__setattr__(self, 'details', {
            str(key): str(value) for key, value in self.details.items()
        })


@dataclass(frozen=True)
class _GraphView:
    nodes: tuple
    edges: tuple
    directed: bool
    weighted: bool
    index: dict
    lookup: dict
    weights: dict


def _key(value):
    return str(value).strip().lower()


def backend_available(name):
    """Return whether an optional backend can be imported, without raising."""
    backend = _BACKENDS.get(_key(name)) if isinstance(name, str) else None
    if backend is None:
        return False
    try:
        importlib.import_module(backend)
    except Exception:
        # Broken installations can fail with OSError as well as ImportError.
        return False
    return True


def _load_backend(name):
    backend = _BACKENDS.get(_key(name)) if isinstance(name, str) else None
    if backend is None:
        raise ValueError(f'未知后端：{name!r}')
    try:
        return importlib.import_module(backend)
    except Exception as exc:
        raise ValueError(f'后端不可用：{backend}（{exc}）') from exc


def _normalise_request(task, algorithm, backend):
    task_name = _TASKS.get(_key(task)) if isinstance(task, str) else None
    if task_name is None:
        raise ValueError(f'未知任务：{task!r}')
    backend_name = _BACKENDS.get(_key(backend)) if isinstance(backend, str) else None
    if backend_name is None:
        raise ValueError(f'未知后端：{backend!r}')
    algorithm_name = _ALGORITHMS[task_name].get(_key(algorithm)) \
        if isinstance(algorithm, str) else None
    if algorithm_name is None:
        raise ValueError(f'未知算法：task={task!r}, algorithm={algorithm!r}')
    supported = _SUPPORTED.get((backend_name, task_name), ())
    if algorithm_name not in supported:
        if backend_name == 'rustworkx' and task_name == 'traveling_salesman':
            raise ValueError('rustworkx 不支持 TSP；请使用 NetworkX 或自定义后端')
        raise ValueError(
            f'后端 {backend_name} 不支持 {task_name}/{algorithm_name}')
    return backend_name, task_name, algorithm_name


def _pair_key(u, v, directed):
    return (u, v) if directed else tuple(sorted((u, v)))


def _graph_view(graph):
    """Validate the attributes used by the adapters without importing core."""
    nodes = tuple(str(node) for node in getattr(graph, 'nodes', ()))
    if not nodes:
        raise ValueError('图至少需要一个节点')
    if len(set(nodes)) != len(nodes):
        raise ValueError('节点名称不能重复')
    node_set = set(nodes)
    directed = bool(getattr(graph, 'directed', False))
    weighted = bool(getattr(graph, 'weighted', True))
    edges = tuple(getattr(graph, 'edges', ()))
    seen = set()
    lookup = {}
    weights = {}
    original_edges = []
    for edge in edges:
        u, v = str(edge.u), str(edge.v)
        if u not in node_set or v not in node_set:
            raise ValueError(f'边 {u}→{v} 含有未知节点')
        key = _pair_key(u, v, directed)
        if key in seen:
            raise ValueError(f'重复边：{u}—{v}')
        seen.add(key)
        try:
            weight = float(edge.weight)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'边权不是合法数字：{edge.weight!r}') from exc
        if not math.isfinite(weight):
            raise ValueError('边权必须是有限数值')
        effective = weight if weighted else 1.0
        original_edges.append(edge)
        lookup[(u, v)] = edge
        weights[(u, v)] = effective
        if not directed:
            lookup[(v, u)] = edge
            weights[(v, u)] = effective
    return _GraphView(nodes, tuple(original_edges), directed, weighted,
                      {node: i for i, node in enumerate(nodes)}, lookup, weights)


def _positions(graph, view):
    positions = {}
    for item in getattr(graph, 'positions', ()):
        if len(item) != 3:
            raise ValueError('坐标应为 (节点, x, y)')
        node, x, y = str(item[0]), item[1], item[2]
        if node not in view.index or node in positions:
            raise ValueError(f'无效或重复坐标：{item!r}')
        try:
            x, y = float(x), float(y)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'坐标不是合法数字：{item!r}') from exc
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('坐标必须是有限数值')
        positions[node] = (x, y)
    return positions


def _euclidean_heuristic(graph, view, target):
    positions = _positions(graph, view)
    if len(positions) != len(view.nodes) or target not in positions:
        raise ValueError('欧氏启发需要所有节点坐标')
    tx, ty = positions[target]
    return {node: math.hypot(positions[node][0] - tx,
                             positions[node][1] - ty)
            for node in view.nodes}


def _heuristic_values(graph, view, target, heuristic):
    # With no goal there is no meaningful Euclidean estimate.  This mirrors the
    # core's zero-heuristic shortest-path-tree mode.
    if target is None:
        return {node: 0.0 for node in view.nodes}, '0'
    if heuristic is None:
        return _euclidean_heuristic(graph, view, target), 'euclidean'
    if isinstance(heuristic, str):
        name = heuristic.strip().lower()
        if name in ('zero', '0', '零'):
            return {node: 0.0 for node in view.nodes}, 'zero'
        if name in ('euclidean', 'euclid', '欧氏'):
            return _euclidean_heuristic(graph, view, target), 'euclidean'
        raise ValueError(f'未知启发式：{heuristic}')
    if isinstance(heuristic, (int, float)):
        value = float(heuristic)
        if not math.isfinite(value) or value < 0:
            raise ValueError('启发值必须是非负有限数值')
        values = {node: value for node in view.nodes}
        values[target] = 0.0
        return values, 'constant'
    if isinstance(heuristic, Mapping) or callable(heuristic):
        values = {}
        for node in view.nodes:
            raw = heuristic.get(node, 0.0) if isinstance(heuristic, Mapping) \
                else heuristic(node, target)
            try:
                value = float(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{node} 的启发值不是合法数字：{raw!r}') from exc
            if not math.isfinite(value) or value < 0:
                raise ValueError('启发值必须是非负有限数值')
            values[node] = value
        if values[target] != 0.0:
            raise ValueError('目标节点的启发值必须为 0')
        return values, 'manual'
    raise ValueError('heuristic 必须是 None、字符串、数值、字典或函数')


def _endpoints(view, source, target):
    if source is None:
        raise ValueError('最短路径必须指定起点 source')
    source = str(source)
    target = None if target is None else str(target)
    if source not in view.index:
        raise ValueError(f'未知起点：{source}')
    if target is not None and target not in view.index:
        raise ValueError(f'未知终点：{target}')
    return source, target


def _route(view, raw_nodes):
    route = tuple(str(node) for node in raw_nodes)
    if any(node not in view.index for node in route):
        raise ValueError('后端返回了未知节点')
    for u, v in zip(route, route[1:]):
        if (u, v) not in view.lookup:
            raise ValueError(f'后端返回的路径包含不存在的边：{u}→{v}')
    return route


def _route_cost(view, route):
    if not route:
        return math.inf
    return float(sum(view.weights[(u, v)] for u, v in zip(route, route[1:])))


def _route_pairs(route, closed=False):
    pairs = tuple(zip(route, route[1:]))
    return pairs + ((route[-1], route[0]),) if closed and route else pairs


def _result_edges(view, pairs, route_order=False):
    """Resolve pairs to the exact Edge instances owned by the input graph."""
    if route_order:
        try:
            return tuple(view.lookup[pair] for pair in pairs)
        except KeyError as exc:
            raise ValueError(f'后端返回了不存在的边：{exc.args[0]!r}') from exc
    selected = {_pair_key(u, v, view.directed) for u, v in pairs}
    result = tuple(edge for edge in view.edges
                   if _pair_key(edge.u, edge.v, view.directed) in selected)
    if len(result) != len(selected):
        raise ValueError('后端返回的边无法映射回输入图')
    return result


def _predecessors_from_paths(view, paths, source):
    predecessors = {}
    for raw_node, raw_path in paths.items():
        node = str(raw_node)
        path = _route(view, raw_path)
        if not path or path[0] != source or path[-1] != node:
            raise ValueError('后端返回了无效的单源路径')
        if len(set(path)) != len(path):
            raise ValueError('后端返回的单源路径含有重复节点')
        if node != source:
            predecessors[node] = path[-2]
    predecessors[source] = None
    return predecessors


def _tree_pairs(view, predecessors, source):
    pairs = []
    for node, parent in predecessors.items():
        if node == source:
            continue
        if parent is None or parent not in view.index or node not in view.index:
            raise ValueError('后端返回了无效的前驱树')
        if (parent, node) not in view.lookup:
            raise ValueError(f'前驱树包含不存在的边：{parent}→{node}')
        pairs.append((parent, node))
    return tuple(pairs)


def _details(backend, task, algorithm, **values):
    result = {'backend': backend, 'task': task, 'algorithm': algorithm}
    result.update(values)
    return result


def _nx_graph(nx, view):
    graph = nx.DiGraph() if view.directed else nx.Graph()
    graph.add_nodes_from(view.nodes)
    for edge in view.edges:
        u, v = str(edge.u), str(edge.v)
        graph.add_edge(u, v, weight=view.weights[(u, v)])
    return graph


def _nx_shortest_path(nx, model, graph, view, algorithm, source, target, heuristic):
    weighted = view.weighted
    weight = 'weight' if weighted else None
    details = {'mode': 'path' if target is not None else 'tree',
               'weight': 'weight' if weighted else 'none'}
    if algorithm in ('dijkstra', 'astar') and any(
            value < 0 for value in view.weights.values()):
        raise ValueError(f'{algorithm} 要求非负边权')

    if algorithm == 'bfs':
        # BFS always means fewest hops, including when the input graph happens
        # to carry a weight attribute.
        if target is None:
            paths = nx.shortest_path(graph, source, weight=None)
            predecessors = _predecessors_from_paths(view, paths, source)
            pairs = _tree_pairs(view, predecessors, source)
            return BackendResult(edges=_result_edges(view, pairs),
                                 details=_details('networkx', 'shortest_path',
                                                  algorithm, **details))
        try:
            path = _route(view, nx.shortest_path(
                graph, source, target, weight=None))
        except nx.NetworkXNoPath as exc:
            raise ValueError(f'目标 {target} 不可达') from exc
        pairs = _route_pairs(path)
        return BackendResult(path=path, cost=float(len(path) - 1),
                             edges=_result_edges(view, pairs, route_order=True),
                             details=_details('networkx', 'shortest_path',
                                              algorithm, **details))

    if algorithm == 'dijkstra':
        if target is None:
            # NetworkX 3.5 changed single_source_dijkstra's second return
            # value from predecessors to paths.  The explicit path API is
            # stable across versions and still yields a genuine native tree.
            paths = nx.single_source_dijkstra_path(graph, source, weight=weight)
            predecessors = _predecessors_from_paths(view, paths, source)
        else:
            try:
                raw = nx.dijkstra_path(graph, source, target, weight=weight)
            except nx.NetworkXNoPath as exc:
                raise ValueError(f'目标 {target} 不可达') from exc
            path = _route(view, raw)
            pairs = _route_pairs(path)
            return BackendResult(path=path, cost=_route_cost(view, path),
                                 edges=_result_edges(view, pairs, route_order=True),
                                 details=_details('networkx', 'shortest_path',
                                                  algorithm, **details))
    elif algorithm == 'astar':
        estimates, heuristic_name = _heuristic_values(
            model, view, target, heuristic)
        details['heuristic'] = heuristic_name

        def estimate(u, _target):
            return estimates[u]

        if target is None:
            # There is no single_source_astar in NetworkX 3.5.  Build the
            # tree from native A* paths (zero heuristic in all-tree mode),
            # rather than fabricating search events or predecessor data.
            paths = {}
            for node in view.nodes:
                if node == source:
                    paths[node] = [source]
                    continue
                try:
                    paths[node] = nx.astar_path(
                        graph, source, node, heuristic=estimate)
                except nx.NetworkXNoPath:
                    pass
            predecessors = _predecessors_from_paths(view, paths, source)
        else:
            try:
                raw = nx.astar_path(graph, source, target, heuristic=estimate)
            except nx.NetworkXNoPath as exc:
                raise ValueError(f'目标 {target} 不可达') from exc
            path = _route(view, raw)
            pairs = _route_pairs(path)
            return BackendResult(path=path, cost=_route_cost(view, path),
                                 edges=_result_edges(view, pairs, route_order=True),
                                 details=_details('networkx', 'shortest_path',
                                                  algorithm, **details))
    else:  # bellman_ford
        if target is None:
            try:
                paths = nx.single_source_bellman_ford_path(
                    graph, source, weight=weight)
            except nx.NetworkXUnbounded as exc:
                raise ValueError('起点可达的负环使最短路径不存在') from exc
            predecessors = _predecessors_from_paths(view, paths, source)
        else:
            try:
                raw = nx.bellman_ford_path(graph, source, target, weight=weight)
            except nx.NetworkXNoPath as exc:
                raise ValueError(f'目标 {target} 不可达') from exc
            except nx.NetworkXUnbounded as exc:
                raise ValueError('起点可达的负环使最短路径不存在') from exc
            path = _route(view, raw)
            pairs = _route_pairs(path)
            return BackendResult(path=path, cost=_route_cost(view, path),
                                 edges=_result_edges(view, pairs, route_order=True),
                                 details=_details('networkx', 'shortest_path',
                                                  algorithm, **details))

    pairs = _tree_pairs(view, predecessors, source)
    return BackendResult(edges=_result_edges(view, pairs),
                         details=_details('networkx', 'shortest_path',
                                          algorithm, **details))


def _rx_graph(rx, view):
    graph = rx.PyDiGraph() if view.directed else rx.PyGraph()
    # rustworkx uses integer node indices; node data is the original string.
    graph.add_nodes_from(view.nodes)
    for edge in view.edges:
        u, v = str(edge.u), str(edge.v)
        graph.add_edge(view.index[u], view.index[v],
                       view.weights[(u, v)])
    return graph


def _rx_node_path(view, raw_path):
    try:
        return _route(view, (view.nodes[int(index)] for index in raw_path))
    except (IndexError, TypeError, ValueError) as exc:
        raise ValueError('rustworkx 返回了无效的节点索引') from exc


def _rx_predecessors(rx, view, paths, source):
    predecessors = {}
    for raw_node, raw_path in paths.items():
        node = view.nodes[int(raw_node)]
        path = _rx_node_path(view, raw_path)
        if not path or path[0] != source or path[-1] != node:
            raise ValueError('rustworkx 返回了无效的单源路径')
        if len(set(path)) != len(path):
            raise ValueError('rustworkx 返回的单源路径含有重复节点')
        if node != source:
            predecessors[node] = path[-2]
    predecessors[source] = None
    return predecessors


def _rx_astar_function(rx):
    # rustworkx 0.18 exposes the singular name.  Keep a fallback for releases
    # using the plural spelling without importing rustworkx at module load.
    function = getattr(rx, 'astar_shortest_path', None)
    if function is None:
        function = getattr(rx, 'astar_shortest_paths', None)
    if function is None:
        raise ValueError('当前 rustworkx 版本不提供 A* 最短路径接口')
    return function


def _rx_shortest_path(rx, model, graph, view, algorithm, source, target, heuristic):
    source_index = view.index[source]
    target_index = None if target is None else view.index[target]
    weight_fn = (lambda value: float(value)) if view.weighted else None
    details = {'mode': 'path' if target is not None else 'tree',
               'weight': 'weight' if view.weighted else 'none'}
    if algorithm in ('dijkstra', 'astar') and any(
            value < 0 for value in view.weights.values()):
        raise ValueError(f'{algorithm} 要求非负边权')

    if algorithm == 'astar':
        if target is None:
            # rustworkx A* requires a goal_fn.  A never-true goal is an error,
            # so a full shortest-path tree cannot be represented by this API.
            raise ValueError('rustworkx A* 仅支持指定目标，不支持全树模式')
        estimates, heuristic_name = _heuristic_values(
            model, view, target, heuristic)
        details['heuristic'] = heuristic_name
        astar = _rx_astar_function(rx)
        try:
            raw = astar(
                graph, source_index,
                goal_fn=lambda node: node == target,
                edge_cost_fn=weight_fn or (lambda _value: 1.0),
                estimate_cost_fn=lambda node: estimates[node],
            )
        except Exception as exc:
            # Current releases raise NoPathFound; older adapters returned [].
            if type(exc).__name__ in ('NoPathFound', 'NoPath'):
                raise ValueError(f'目标 {target} 不可达') from exc
            raise
        path = _rx_node_path(view, raw)
        if not path:
            raise ValueError(f'目标 {target} 不可达')
        pairs = _route_pairs(path)
        return BackendResult(path=path, cost=_route_cost(view, path),
                             edges=_result_edges(view, pairs, route_order=True),
                             details=_details('rustworkx', 'shortest_path',
                                              algorithm, **details))

    if algorithm == 'bfs':
        class PredecessorVisitor(rx.visit.BFSVisitor):
            def __init__(self):
                self.predecessors = {source: None}
                self.depth = {source: 0}
                self.layers = {0: [source]}

            def tree_edge(self, edge):
                u, v, _weight = edge
                self.predecessors[view.nodes[int(v)]] = view.nodes[int(u)]
                self.depth[view.nodes[int(v)]] = self.depth[view.nodes[int(u)]] + 1

            def discover_vertex(self, vertex):
                if vertex == source_index:
                    return
                node = view.nodes[int(vertex)]
                layer = self.depth[node]
                self.layers.setdefault(layer, []).append(node)
                if node == target and target is not None:
                    raise rx.visit.PruneSearch

        visitor = PredecessorVisitor()
        rx.bfs_search(graph, [source_index], visitor)
        if target is not None and target not in visitor.predecessors:
            raise ValueError(f'目标 {target} 不可达')
        if target is not None:
            path = []
            node = target
            while node is not None:
                path.append(node)
                node = visitor.predecessors[node]
            path.reverse()
            path = tuple(path)
            pairs = _route_pairs(path)
            return BackendResult(path=path, cost=float(len(path) - 1),
                                 edges=_result_edges(view, pairs, route_order=True),
                                 details=_details('rustworkx', 'shortest_path',
                                                  algorithm, **details))
        pairs = _tree_pairs(view, visitor.predecessors, source)
        return BackendResult(edges=_result_edges(view, pairs),
                             details=_details('rustworkx', 'shortest_path',
                                              algorithm, **details))

    function = rx.dijkstra_shortest_paths if algorithm == 'dijkstra' \
        else rx.bellman_ford_shortest_paths
    try:
        paths = function(graph, source_index, target=target_index,
                         weight_fn=weight_fn, default_weight=1.0)
    except rx.NegativeCycle as exc:
        raise ValueError('起点可达的负环使最短路径不存在') from exc
    if target is not None:
        # rustworkx's mapping APIs may omit the source entry even when it is
        # also the requested target; the zero-length path is still valid.
        raw = (source_index,) if target_index == source_index else (
            paths[target_index] if target_index in paths else ())
        path = _rx_node_path(view, raw)
        if not path:
            raise ValueError(f'目标 {target} 不可达')
        pairs = _route_pairs(path)
        return BackendResult(path=path, cost=_route_cost(view, path),
                             edges=_result_edges(view, pairs, route_order=True),
                             details=_details('rustworkx', 'shortest_path',
                                              algorithm, **details))
    predecessors = _rx_predecessors(rx, view, paths, source)
    pairs = _tree_pairs(view, predecessors, source)
    return BackendResult(edges=_result_edges(view, pairs),
                         details=_details('rustworkx', 'shortest_path',
                                          algorithm, **details))


def _check_undirected_connected(view):
    if view.directed:
        raise ValueError('MST 仅支持无向图')
    adjacency = {node: [] for node in view.nodes}
    for edge in view.edges:
        adjacency[edge.u].append(edge.v)
        adjacency[edge.v].append(edge.u)
    seen = {view.nodes[0]}
    stack = [view.nodes[0]]
    while stack:
        for node in adjacency[stack.pop()]:
            if node not in seen:
                seen.add(node)
                stack.append(node)
    if len(seen) != len(view.nodes):
        raise ValueError('MST 仅支持连通图')


def _mst_cost(view, pairs):
    return float(sum(view.weights[(u, v)] for u, v in pairs))


def _nx_mst(nx, graph, view, algorithm):
    _check_undirected_connected(view)
    weight = 'weight'
    tree = nx.minimum_spanning_tree(graph, weight=weight, algorithm=algorithm)
    pairs = tuple((str(u), str(v)) for u, v in tree.edges())
    if len(pairs) != len(view.nodes) - 1:
        raise ValueError('NetworkX 返回的生成树不是覆盖所有节点的树')
    edges = _result_edges(view, pairs)
    total = _mst_cost(view, pairs)
    return BackendResult(edges=edges, total_cost=total,
                         details=_details('networkx', 'minimum_spanning_tree',
                                          algorithm, edge_count=len(edges),
                                          total_cost=total))


def _rx_mst(rx, graph, view, algorithm):
    _check_undirected_connected(view)
    if hasattr(rx, 'is_connected'):
        connected = rx.is_connected(graph)
    else:
        connected = len(rx.connected_components(graph)) == 1
    if not connected:
        raise ValueError('MST 仅支持连通图')
    weight_fn = (lambda value: float(value)) if view.weighted else None
    tree = rx.minimum_spanning_tree(graph, weight_fn=weight_fn,
                                    default_weight=1.0)
    pairs = tuple((view.nodes[int(u)], view.nodes[int(v)])
                  for u, v, _weight in tree.weighted_edge_list())
    if len(pairs) != len(view.nodes) - 1:
        raise ValueError('rustworkx 返回的生成树不是覆盖所有节点的树')
    edges = _result_edges(view, pairs)
    total = _mst_cost(view, pairs)
    return BackendResult(edges=edges, total_cost=total,
                         details=_details('rustworkx', 'minimum_spanning_tree',
                                          algorithm, edge_count=len(edges),
                                          total_cost=total))


def _check_complete_undirected(view):
    if view.directed:
        raise ValueError('TSP 适配仅支持无向图')
    if len(view.nodes) < 2:
        raise ValueError('TSP 至少需要 2 个节点')
    expected = len(view.nodes) * (len(view.nodes) - 1) // 2
    actual = sum(1 for edge in view.edges if edge.u != edge.v)
    if actual != expected:
        raise ValueError('TSP 适配仅支持无向完全图')


def _canonical_tour(view, raw_tour):
    tour = _route(view, raw_tour)
    count = len(view.nodes)
    if len(tour) != count + 1 or tour[0] != tour[-1]:
        raise ValueError('NetworkX 返回的 TSP 回路未闭合')
    body = tour[:-1]
    if len(set(body)) != count or set(body) != set(view.nodes):
        raise ValueError('NetworkX 返回的 TSP 回路未恰好访问所有节点一次')
    # A cycle has no intrinsic starting point or direction.  Rotate it to the
    # first Graph.nodes entry, then use Graph.nodes order to choose direction.
    start = view.nodes[0]
    offset = body.index(start)
    body = body[offset:] + body[:offset]
    if view.index[body[1]] > view.index[body[-1]]:
        body = (body[0], *reversed(body[1:]))
    result = body + (start,)
    for u, v in _route_pairs(result):
        if (u, v) not in view.lookup:
            raise ValueError(f'TSP 回路包含不存在的边：{u}→{v}')
    return result


def _nx_tsp(nx, graph, view, algorithm):
    _check_complete_undirected(view)
    # Import the functions lazily as well.  NetworkX 3.5's dispatcher can reject
    # method strings even though its public docstring still advertises them;
    # callable methods work across the supported versions.
    from networkx.algorithms.approximation import traveling_salesman as tsp_module
    approximation = nx.algorithms.approximation
    method = approximation.christofides if algorithm == 'christofides' \
        else approximation.greedy_tsp
    raw = tsp_module.traveling_salesman_problem(
        graph, cycle=True, method=method)
    tour = _canonical_tour(view, raw)
    pairs = _route_pairs(tour)
    total = _route_cost(view, tour)
    return BackendResult(tour=tour, total_cost=total,
                         edges=_result_edges(view, pairs, route_order=True),
                         details=_details('networkx', 'traveling_salesman',
                                          algorithm, cycle_closed=True,
                                          node_count=len(view.nodes),
                                          total_cost=total))


def solve_backend(graph, task, algorithm, backend, source=None, target=None,
                  heuristic=None):
    """Solve a graph task with an installed optional backend.

    Shortest-path calls require ``source``; omitting ``target`` returns a
    predecessor tree in ``edges`` and leaves ``path`` empty.  MST calls return
    ``edges``/``total_cost`` and TSP calls return a closed ``tour``,
    cycle ``edges`` and ``total_cost``.  No animation process is invented.
    """
    backend_name, task_name, algorithm_name = _normalise_request(
        task, algorithm, backend)
    module = _load_backend(backend_name)
    view = _graph_view(graph)

    if task_name == 'shortest_path':
        source, target = _endpoints(view, source, target)
        if backend_name == 'networkx':
            native = _nx_graph(module, view)
            return _nx_shortest_path(module, graph, native, view, algorithm_name,
                                     source, target, heuristic)
        native = _rx_graph(module, view)
        return _rx_shortest_path(module, graph, native, view, algorithm_name,
                                 source, target, heuristic)
    if task_name == 'minimum_spanning_tree':
        if backend_name == 'networkx':
            return _nx_mst(module, _nx_graph(module, view), view, algorithm_name)
        return _rx_mst(module, _rx_graph(module, view), view, algorithm_name)
    return _nx_tsp(module, _nx_graph(module, view), view, algorithm_name)


def _self_test():
    checks = 0

    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    def rejects(call, message):
        nonlocal checks
        try:
            call()
        except ValueError:
            checks += 1
        else:
            raise AssertionError(message)

    @dataclass(frozen=True)
    class SampleEdge:
        u: str
        v: str
        weight: float = 1.0

    @dataclass(frozen=True)
    class SampleGraph:
        nodes: tuple
        edges: tuple
        directed: bool = False
        weighted: bool = True
        positions: tuple = ()

    installed = tuple(name for name in ('networkx', 'rustworkx')
                      if backend_available(name))
    if not installed:
        print('GRAPHTRACE_BACKENDS_SELFTEST_OK 0')
        return

    shortest = SampleGraph(
        ('T', 'S', 'B', 'A', 'X'),
        (SampleEdge('S', 'A', 2), SampleEdge('A', 'T', 3),
         SampleEdge('S', 'B', 1), SampleEdge('B', 'T', 5)),
        directed=True,
        positions=(('T', 5, 0), ('S', 0, 0), ('B', 1, 0),
                   ('A', 2, 0), ('X', 10, 0)),
    )
    negative = SampleGraph(
        ('S', 'A', 'T'),
        (SampleEdge('S', 'A', 4), SampleEdge('A', 'T', -2),
         SampleEdge('S', 'T', 10)),
        directed=True,
    )
    unweighted = SampleGraph(
        ('S', 'A', 'T'),
        (SampleEdge('S', 'A', 7), SampleEdge('A', 'T', 9),
         SampleEdge('S', 'T', 1)),
        directed=True, weighted=False,
    )
    mst_graph = SampleGraph(
        ('C', 'A', 'B'),
        (SampleEdge('A', 'B', 2), SampleEdge('B', 'C', 3),
         SampleEdge('A', 'C', 1)),
    )
    disconnected = SampleGraph(
        ('A', 'B', 'C', 'D'), mst_graph.edges)
    directed_mst = SampleGraph(mst_graph.nodes, mst_graph.edges, directed=True)
    square_positions = (('D', 0, 1), ('A', 0, 0), ('C', 1, 1), ('B', 1, 0))
    square_edges = []
    for i, u in enumerate(('D', 'A', 'C', 'B')):
        for v in ('D', 'A', 'C', 'B')[i + 1:]:
            square_edges.append(SampleEdge(
                u, v, math.dist(dict((n, (x, y)) for n, x, y in
                                     square_positions)[u],
                                dict((n, (x, y)) for n, x, y in
                                     square_positions)[v])))
    square = SampleGraph(('D', 'A', 'C', 'B'), tuple(square_edges),
                         positions=square_positions)

    for backend in installed:
        result = solve_backend(shortest, 'shortest_path', 'dijkstra', backend,
                               source='S', target='T')
        check(result.path == ('S', 'A', 'T'), f'{backend} Dijkstra 路径错误')
        check(result.cost == 5.0, f'{backend} Dijkstra 成本错误')
        check(result.edges == (shortest.edges[0], shortest.edges[1]),
              f'{backend} 应返回原始 Edge 对象')
        check(all(isinstance(value, str) for value in result.details.values()),
              f'{backend} details 值应为字符串')

        tree = solve_backend(shortest, 'shortest_path', 'dijkstra', backend,
                             source='S')
        check(tree.path == () and tree.cost == math.inf,
              f'{backend} 全树 path 应为空')
        check(len(tree.edges) == 3, f'{backend} 前驱树边数错误')

        for algorithm in ('dijkstra', 'bellman_ford', 'bfs'):
            native_tree = solve_backend(shortest, 'shortest_path', algorithm,
                                        backend, source='S')
            check(native_tree.path == () and len(native_tree.edges) == 3,
                  f'{backend} {algorithm} 全树结果错误')
        for algorithm in ('dijkstra', 'astar', 'bellman_ford', 'bfs'):
            same = solve_backend(shortest, 'shortest_path', algorithm, backend,
                                 source='S', target='S')
            check(same.path == ('S',) and same.cost == 0.0 and same.edges == (),
                  f'{backend} {algorithm} 起点即终点结果错误')

        astar = solve_backend(shortest, 'shortest_path', 'astar', backend,
                              source='S', target='T')
        check(astar.path == ('S', 'A', 'T') and astar.cost == 5.0,
              f'{backend} A* 结果错误')
        if backend == 'rustworkx':
            rejects(lambda: solve_backend(shortest, 'shortest_path', 'astar',
                                          backend, source='S'),
                    'rustworkx 全树 A* 应明确拒绝')
        else:
            astar_tree = solve_backend(shortest, 'shortest_path', 'astar',
                                       backend, source='S')
            check(len(astar_tree.edges) == 3, 'NetworkX 全树 A* 应可用')

        bellman = solve_backend(negative, 'shortest_path', 'bellman_ford',
                                backend, source='S', target='T')
        check(bellman.path == ('S', 'A', 'T') and bellman.cost == 2.0,
              f'{backend} Bellman-Ford 负边结果错误')

        bfs = solve_backend(unweighted, 'shortest_path', 'bfs', backend,
                            source='S', target='T')
        check(bfs.path == ('S', 'T') and bfs.cost == 1.0,
              f'{backend} BFS 应按跳数且忽略边权')
        for algorithm in ('dijkstra', 'astar', 'bellman_ford', 'bfs'):
            rejects(lambda algorithm=algorithm: solve_backend(
                shortest, 'shortest_path', algorithm, backend,
                source='S', target='X'), f'{backend} {algorithm} 不可达应拒绝')

        algorithms = ('kruskal', 'prim', 'boruvka') if backend == 'networkx' \
            else ('kruskal',)
        for algorithm in algorithms:
            mst = solve_backend(mst_graph, 'mst', algorithm, backend)
            check(len(mst.edges) == 2 and mst.total_cost == 3.0,
                  f'{backend} {algorithm} MST 结果错误')
            check(all(edge in mst_graph.edges for edge in mst.edges),
                  f'{backend} MST 应返回原始 Edge 对象')
        rejects(lambda: solve_backend(directed_mst, 'mst', 'kruskal', backend),
                f'{backend} 有向 MST 应拒绝')
        rejects(lambda: solve_backend(disconnected, 'mst', 'kruskal', backend),
                f'{backend} 非连通 MST 应拒绝')
        if backend == 'rustworkx':
            rejects(lambda: solve_backend(mst_graph, 'mst', 'prim', backend),
                    'rustworkx Prim 应拒绝')

        if backend == 'networkx':
            for algorithm in ('christofides', 'greedy_tsp'):
                tsp = solve_backend(square, 'tsp', algorithm, backend)
                check(len(tsp.tour) == 5 and tsp.tour[0] == tsp.tour[-1],
                      f'NetworkX {algorithm} 回路未闭合')
                check(tsp.tour[0] == 'D' and set(tsp.tour[:-1]) == set(square.nodes),
                      f'NetworkX {algorithm} 回路节点错误')
                check(tsp.total_cost == 4.0, f'NetworkX {algorithm} 成本错误')
            rejects(lambda: solve_backend(directed_mst, 'tsp', 'christofides',
                                          backend), '有向 TSP 应拒绝')
            rejects(lambda: solve_backend(shortest, 'tsp', 'christofides',
                                          backend), '非完全图 TSP 应拒绝')
            tiny = SampleGraph(('A', 'B'), (SampleEdge('A', 'B', 2.0),))
            for algorithm in ('christofides', 'greedy_tsp'):
                tiny_tsp = solve_backend(tiny, 'tsp', algorithm, backend)
                check(tiny_tsp.tour == ('A', 'B', 'A') and
                      tiny_tsp.total_cost == 4.0 and len(tiny_tsp.edges) == 2 and
                      all(edge in tiny.edges for edge in tiny_tsp.edges),
                      f'NetworkX {algorithm} 两节点 TSP 结果错误')
            rejects(lambda: solve_backend(SampleGraph(('A',), ()),
                                          'tsp', 'christofides', backend),
                    '少于 2 个节点的 TSP 应拒绝')
        else:
            rejects(lambda: solve_backend(square, 'tsp', 'christofides', backend),
                    '不得声称 rustworkx 支持 TSP')

    check(backend_available('not-a-backend') is False,
          '未知后端应安全返回 False')
    rejects(lambda: solve_backend(shortest, 'missing', 'dijkstra', installed[0]),
            '未知任务应拒绝')
    rejects(lambda: solve_backend(shortest, 'shortest_path', 'dijkstra',
                                  'not-a-backend', source='S'),
            '未知后端应拒绝')
    try:
        result.cost = 0.0
    except FrozenInstanceError:
        checks += 1
    else:
        raise AssertionError('BackendResult 应为冻结数据类')

    print(f'GRAPHTRACE_BACKENDS_SELFTEST_OK {checks}')


if __name__ == '__main__':
    _self_test()


__all__ = ('BackendResult', 'backend_available', 'solve_backend')
