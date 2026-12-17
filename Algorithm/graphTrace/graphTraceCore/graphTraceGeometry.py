# -*- coding: utf-8 -*-
"""Pure-Python coordinate parsing and graph construction."""

import math
import operator
import random
import re

def _finite_number(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'{label} 不是合法数字：{value!r}') from exc
    if not math.isfinite(number):
        raise ValueError(f'{label} 必须是有限数值')
    return number


def points_from_text(text):
    """Parse name,x,y lines; two-field lines receive names P1, P2, ... ."""
    if not isinstance(text, str):
        raise ValueError('text 必须是字符串')
    points = []
    names = set()
    anonymous = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        fields = re.split(r'[\s,]+', line.replace('，', ','))
        try:
            if len(fields) == 2:
                anonymous += 1
                name = f'P{anonymous}'
                x_text, y_text = fields
            elif len(fields) == 3:
                name, x_text, y_text = fields
            else:
                raise ValueError('每行应为 name,x,y 或 x,y')
            name = name.strip()
            if not name:
                raise ValueError('节点名称不能为空')
            if name in names:
                raise ValueError(f'节点名称重复：{name}')
            x = _finite_number(x_text, 'x 坐标')
            y = _finite_number(y_text, 'y 坐标')
        except ValueError as exc:
            raise ValueError(f'第 {lineno} 行：{exc}') from exc
        names.add(name)
        points.append((name, x, y))
    return tuple(points)


def _normalize_points(points):
    try:
        items = tuple(points)
    except TypeError as exc:
        raise ValueError('points 必须是可迭代对象') from exc
    if len(items) < 2:
        raise ValueError('至少需要两个点')
    result = []
    names = set()
    for index, item in enumerate(items, 1):
        try:
            name, x, y = item
        except (TypeError, ValueError) as exc:
            raise ValueError(f'第 {index} 个点应为 (name, x, y)') from exc
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f'第 {index} 个点的名称不能为空')
        name = name.strip()
        if name in names:
            raise ValueError(f'节点名称重复：{name}')
        x = _finite_number(x, f'第 {index} 个点的 x 坐标')
        y = _finite_number(y, f'第 {index} 个点的 y 坐标')
        names.add(name)
        result.append((name, x, y))
    return tuple(result)


def _random_rng(seed=None, rng=None):
    if seed is not None and rng is not None:
        raise ValueError('seed 与 rng 不能同时指定')
    if rng is None:
        return random.Random(seed)
    if not isinstance(rng, random.Random):
        raise ValueError('rng 必须是 random.Random 实例')
    return rng


def _random_node_count(node_count, rng):
    if node_count is None:
        return rng.randint(7, 10)
    try:
        count = operator.index(node_count)
    except TypeError as exc:
        raise ValueError('node_count 必须是整数') from exc
    if isinstance(count, bool) or not 2 <= count <= 100:
        raise ValueError('node_count 必须在 2 到 100 之间')
    return count


def _node_name(index):
    return chr(ord('A') + index) if index < 26 else f'N{index + 1}'


def random_points(node_count=None, *, seed=None, rng=None):
    """Generate deterministic uniform or clustered points without using global RNG state.

    A seed reproduces the output; a caller-owned Random instance advances normally
    without touching global random state.  The default count is chosen from 7..10 so
    a no-argument UI button can call this directly.
    """
    rng = _random_rng(seed, rng)
    count = _random_node_count(node_count, rng)
    clustered = rng.random() < .7
    centers = tuple((rng.uniform(1.0, 9.0), rng.uniform(1.0, 9.0))
                    for _ in range(rng.randint(2, 3))) if clustered else ()
    positions = []
    used = set()
    for index in range(count):
        while True:
            if not clustered or rng.random() < .2:
                x, y = rng.uniform(0.0, 10.0), rng.uniform(0.0, 10.0)
            else:
                cx, cy = rng.choice(centers)
                x, y = cx + rng.gauss(0.0, .8), cy + rng.gauss(0.0, .8)
            position = (round(x, 6), round(y, 6))
            if position not in used:
                used.add(position)
                positions.append((_node_name(index), *position))
                break
    return tuple(positions)


def _distance(points, i, j):
    _, x1, y1 = points[i]
    _, x2, y2 = points[j]
    value = math.hypot(x1 - x2, y1 - y2)
    if not math.isfinite(value):
        raise ValueError('点间距离必须是有限数值')
    return value


def _model():
    if __package__ and '.' in __package__:
        from .. import graphTrace
    else:
        import pathlib
        import sys

        parent = str(pathlib.Path(__file__).resolve().parent.parent)
        if parent not in sys.path:
            sys.path.insert(0, parent)
        import graphTrace
    return graphTrace.Edge, graphTrace.Graph


def random_graph(node_count=None, *, directed=False, weighted=True, seed=None, rng=None):
    """Generate random coordinates, a connected skeleton, and random extra edges.

    Ignoring edge directions, the shuffled skeleton connects every node.  A seed
    reproduces the complete Graph; a caller-owned Random instance advances normally
    without touching global random state.
    """
    Edge, Graph = _model()
    rng = _random_rng(seed, rng)
    count = _random_node_count(node_count, rng)
    positions = random_points(count, rng=rng)
    names = tuple(point[0] for point in positions)
    directed, weighted = bool(directed), bool(weighted)
    edges, seen = [], set()

    def add_edge(i, j):
        u, v = names[i], names[j]
        key = (i, j) if directed else (min(i, j), max(i, j))
        if key not in seen:
            seen.add(key)
            edges.append(Edge(u, v, rng.randint(1, 9) if weighted else 1.0))

    order = list(range(count))
    rng.shuffle(order)
    for i, j in zip(order, order[1:]):
        if directed or rng.random() < .5:
            add_edge(i, j)
        else:
            add_edge(j, i)

    candidates = [(i, j) for i in range(count) for j in range(count)
                  if i != j and (directed or i < j)]
    rng.shuffle(candidates)
    available = len(candidates) - (count - 1)
    extra_count = rng.randint(min(count, available), min(2 * count, available))
    for i, j in candidates:
        if extra_count <= 0:
            break
        key = (i, j) if directed else (min(i, j), max(i, j))
        if key not in seen:
            add_edge(i, j)
            extra_count -= 1
    return Graph(names, tuple(edges), directed, weighted, positions)


def graph_from_points(points, directed=False, mode='complete', k=3, radius=None):
    """Build a complete, k-nearest-neighbor, or radius graph."""
    Edge, Graph = _model()
    points = _normalize_points(points)
    if mode not in ('complete', 'knn', 'radius'):
        raise ValueError('mode 必须是 complete、knn 或 radius')
    directed = bool(directed)
    if mode == 'knn':
        try:
            k = operator.index(k)
        except TypeError as exc:
            raise ValueError('k 必须是整数') from exc
        if isinstance(k, bool) or not 1 <= k <= len(points) - 1:
            raise ValueError('k 必须在 1 到 n-1 之间')
    if mode == 'radius':
        radius = _finite_number(radius, 'radius')
        if radius <= 0:
            raise ValueError('radius 必须大于 0')

    names = tuple(point[0] for point in points)
    edges = []
    seen = set()

    def add_edge(i, j, weight):
        key = (i, j) if directed else (min(i, j), max(i, j))
        if key not in seen:
            seen.add(key)
            edges.append(Edge(names[i], names[j], weight))

    if mode == 'complete':
        for i in range(len(points)):
            for j in range(len(points)):
                if i != j and (directed or i < j):
                    add_edge(i, j, _distance(points, i, j))
    elif mode == 'knn':
        for i in range(len(points)):
            nearest = sorted((_distance(points, i, j), j)
                             for j in range(len(points)) if i != j)
            for weight, j in nearest[:k]:
                add_edge(i, j, weight)
    else:
        for i in range(len(points)):
            for j in range(len(points)):
                if i != j and (directed or i < j):
                    weight = _distance(points, i, j)
                    if weight <= radius:
                        add_edge(i, j, weight)

    return Graph(names, tuple(edges), directed, True, points)


def distance_matrix(graph):
    """Return direct-edge distances in graph.nodes order, using inf for gaps."""
    if not all(hasattr(graph, name) for name in ('nodes', 'edges', 'directed')):
        raise ValueError('graph 必须提供 nodes、edges 和 directed')
    nodes = tuple(graph.nodes)
    if any(not node.strip() for node in nodes):
        raise ValueError('节点名称不能为空')
    if len(set(nodes)) != len(nodes):
        raise ValueError('节点名称不能重复')
    index = {node: i for i, node in enumerate(nodes)}
    matrix = [[math.inf] * len(nodes) for _ in nodes]
    for i in range(len(nodes)):
        matrix[i][i] = 0.0
    seen = set()
    for edge in graph.edges:
        if edge.u not in index or edge.v not in index:
            raise ValueError(f'边 {edge.u}→{edge.v} 含有未知节点')
        i, j = index[edge.u], index[edge.v]
        key = (i, j) if graph.directed else (min(i, j), max(i, j))
        if key in seen:
            raise ValueError(f'重复边：{edge.u}—{edge.v}')
        seen.add(key)
        weight = _finite_number(edge.weight, '边权')
        matrix[i][j] = weight
        if not graph.directed:
            matrix[j][i] = weight
    return tuple(tuple(row) for row in matrix)


def _self_test():
    checks = 0

    def check(condition, message):
        nonlocal checks
        if not condition:
            raise AssertionError(message)
        checks += 1

    def rejects(call, message):
        try:
            call()
        except ValueError:
            check(True, message)
        else:
            check(False, message)

    parsed = points_from_text('# comment\nA，0，0\nB 1 0\n0,2\nP2,3,4\n')
    check(parsed == (('A', 0.0, 0.0), ('B', 1.0, 0.0),
                     ('P1', 0.0, 2.0), ('P2', 3.0, 4.0)), '坐标解析错误')
    check(points_from_text('1,2\n3,4') == (('P1', 1.0, 2.0),
                                          ('P2', 3.0, 4.0)), '自动命名错误')
    rejects(lambda: points_from_text('A,0,0\nA,1,1'), '重复名称未拒绝')
    rejects(lambda: points_from_text(',1,2'), '空名称未拒绝')
    rejects(lambda: points_from_text('A,nan,0'), '非有限坐标未拒绝')
    rejects(lambda: points_from_text('A,0,inf'), '非有限坐标未拒绝')

    points = (('A', 0, 0), ('B', 1, 0), ('C', 0, 2), ('D', 5, 0))
    complete = graph_from_points(points)
    directed_complete = graph_from_points(points, directed=True)
    check(len(complete.edges) == 6 and len(directed_complete.edges) == 12,
          '完全图边数错误')
    check(all(e.u != e.v for e in directed_complete.edges), '出现自环')
    check(len({(e.u, e.v) for e in directed_complete.edges}) == 12,
          '出现重复边')
    check(all(e.weight == math.hypot(
        dict((n, (x, y)) for n, x, y in points)[e.u][0] -
        dict((n, (x, y)) for n, x, y in points)[e.v][0],
        dict((n, (x, y)) for n, x, y in points)[e.u][1] -
        dict((n, (x, y)) for n, x, y in points)[e.v][1])
        for e in complete.edges), '欧氏边权错误')

    knn = graph_from_points(points, mode='knn', k=1)
    directed_knn = graph_from_points(points, directed=True, mode='knn', k=1)
    check(len(knn.edges) == 3 and len(directed_knn.edges) == 4, 'knn 边数错误')
    check(any((e.u, e.v) == ('C', 'A') and
              not any((r.u, r.v) == ('A', 'C') for r in directed_knn.edges)
              for e in directed_knn.edges), '有向 knn 单向边错误')
    radius_graph = graph_from_points(points, mode='radius', radius=2)
    check({frozenset((e.u, e.v)) for e in radius_graph.edges} ==
          {frozenset(('A', 'B')), frozenset(('A', 'C'))}, 'radius 边错误')

    matrix = distance_matrix(complete)
    check(matrix[0] == (0.0, 1.0, 2.0, 5.0), '距离矩阵行错误')
    check(matrix[2][1] == math.sqrt(5) and matrix[1][2] == matrix[2][1],
          '无向距离矩阵错误')
    sparse = distance_matrix(graph_from_points(points, mode='radius', radius=1))
    check(math.isinf(sparse[0][2]) and sparse[0][3] == math.inf,
          '缺失直接边应为 inf')
    rejects(lambda: graph_from_points(points[:1]), '点数不足未拒绝')
    rejects(lambda: graph_from_points(points, mode='bad'), '非法模式未拒绝')
    rejects(lambda: graph_from_points(points, mode='knn', k=0), '非法 k 未拒绝')
    rejects(lambda: graph_from_points(points, mode='knn', k=4), '非法 k 未拒绝')
    rejects(lambda: graph_from_points(points, mode='radius', radius=0),
            '非法 radius 未拒绝')
    rejects(lambda: graph_from_points((('A', 0, 0), ('A', 1, 1))),
            '重复点名称未拒绝')

    random_state = random.getstate()
    generated_points = random_points(seed=2026)
    check(generated_points == random_points(seed=2026), '随机点种子不确定')
    check(random.getstate() == random_state, '随机点污染全局随机状态')
    check(7 <= len(generated_points) <= 10, '随机点默认数量错误')
    check(len({(x, y) for _, x, y in generated_points}) == len(generated_points),
          '随机点坐标重复')
    center_x = sum(x for _, x, _ in generated_points) / len(generated_points)
    center_y = sum(y for _, _, y in generated_points) / len(generated_points)
    radii = [math.hypot(x - center_x, y - center_y) for _, x, y in generated_points]
    check(max(radii) - min(radii) > .01, '随机点仍呈固定圆周')
    check(random_points(seed=2027) != generated_points, '不同种子随机点未变化')
    check(random_points(2, seed=3) == random_points(2, seed=3), '指定点数不确定')
    check(random_points(27, seed=3)[-1][0] == 'N27', '26 个以上节点命名错误')

    for directed in (False, True):
        generated = random_graph(seed=11, directed=directed)
        repeated = random_graph(seed=11, directed=directed)
        check(generated == repeated, '随机图种子不确定')
        check(generated.positions == random_points(seed=11), '随机图坐标生成不一致')
        check(len(generated.nodes) == len(generated.positions), '随机图缺少坐标')
        check(len(generated.edges) >= len(generated.nodes) - 1, '随机图连通骨架不足')
        check(len({(e.u, e.v) if directed else frozenset((e.u, e.v))
                   for e in generated.edges}) == len(generated.edges), '随机图出现重复边')
        check(all(e.u != e.v and e.weight > 0 for e in generated.edges),
              '随机图出现自环或非法边权')
        adjacency = {node: set() for node in generated.nodes}
        for edge in generated.edges:
            adjacency[edge.u].add(edge.v)
            adjacency[edge.v].add(edge.u)
        reached, pending = set(), [generated.nodes[0]]
        while pending:
            node = pending.pop()
            if node not in reached:
                reached.add(node)
                pending.extend(adjacency[node] - reached)
        check(reached == set(generated.nodes), '随机图底层不连通')
    unweighted = random_graph(8, weighted=False, seed=5)
    check(not unweighted.weighted and all(e.weight == 1.0 for e in unweighted.edges),
          '随机无权图边权错误')
    rejects(lambda: random_points(seed=1, rng=random.Random(1)), '种子与 rng 同时指定未拒绝')
    rejects(lambda: random_points(1, seed=1), '随机点数量下限未拒绝')
    rejects(lambda: random_graph(101, seed=1), '随机图数量上限未拒绝')
    rejects(lambda: random_graph(True, seed=1), '随机图布尔数量未拒绝')
    print(f'GRAPHTRACE_GEOMETRY_SELFTEST_OK {checks}')


if __name__ == '__main__':
    _self_test()
