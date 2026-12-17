# -*- coding: utf-8 -*-
"""graphTrace 的三级算法注册表：来源 -> 任务 -> 算法。"""

import importlib


TASK_LABELS = {
    'shortest_path': '最短路径',
    'traveling_salesman': '旅行商 TSP',
    'minimum_spanning_tree': '最小生成树 MST',
}
SOURCE_LABELS = {
    'custom': '自定义',
    'networkx': 'NetworkX',
    'rustworkx': 'rustworkx',
}

_CATALOG = {
    'custom': {
        'shortest_path': {
            'dijkstra': ('Dijkstra', '非负边权图的单源最短路径算法。'),
            'astar': ('A*', '使用启发函数引导搜索的非负边权最短路径算法。'),
            'bellman_ford': ('Bellman-Ford', '通过逐轮松弛求最短路径，并检测负权环。'),
            'bfs': ('BFS', '按最少边数搜索无权图的单源最短路径。'),
        },
        'traveling_salesman': {
            'nearest_neighbor_2opt': (
                'Nearest Neighbor + 2-opt',
                '最近邻构造初始回路，再用 2-opt 局部搜索改进。'),
            'held_karp': ('Held-Karp', '子集动态规划求精确 TSP 解，复杂度为指数级。'),
            'ant_colony': ('Ant Colony / ACO', '按信息素与距离启发式概率构造回路，逐代蒸发并强化优质回路。'),
        },
        'minimum_spanning_tree': {
            'kruskal': ('Kruskal', '按边权升序选边，并用并查集避免形成环。'),
            'prim': ('Prim', '从初始节点出发，逐次加入连接树与外部的最小边。'),
        },
    },
    'networkx': {
        'shortest_path': {
            'dijkstra': ('Dijkstra', '调用 NetworkX 的非负边权最短路径实现。'),
            'astar': ('A*', '调用 NetworkX 的启发式最短路径实现。'),
            'bellman_ford': ('Bellman-Ford', '调用 NetworkX 的 Bellman-Ford 实现。'),
            'bfs': ('BFS', '调用 NetworkX 的广度优先最短路径实现。'),
        },
        'traveling_salesman': {
            'christofides': ('Christofides', '面向度量对称图的 Christofides TSP 近似算法。'),
            'greedy_tsp': ('Greedy TSP', '调用 NetworkX 的贪心 TSP 构造算法。'),
        },
        'minimum_spanning_tree': {
            'kruskal': ('Kruskal', '调用 NetworkX 的 Kruskal 最小生成树实现。'),
            'prim': ('Prim', '调用 NetworkX 的 Prim 最小生成树实现。'),
            'boruvka': ('Boruvka', '调用 NetworkX 的 Boruvka 最小生成树实现。'),
        },
    },
    'rustworkx': {
        'shortest_path': {
            'dijkstra': ('Dijkstra', '调用 rustworkx 的 Dijkstra 最短路径实现。'),
            'astar': ('A*', '调用 rustworkx 的 A* 最短路径实现。'),
            'bellman_ford': ('Bellman-Ford', '调用 rustworkx 的 Bellman-Ford 实现。'),
            'bfs': ('BFS', '调用 rustworkx 的广度优先搜索实现。'),
        },
        'minimum_spanning_tree': {
            'kruskal': ('Kruskal', '调用 rustworkx 的 Kruskal 最小生成树实现。'),
        },
    },
}

__all__ = (
    'TASK_LABELS', 'SOURCE_LABELS', 'backend_available', 'available_sources',
    'tasks_for', 'algorithms_for', 'algorithm_label', 'algorithm_description',
)


def _known(value, labels, kind):
    if not isinstance(value, str) or value not in labels:
        raise ValueError(f'未知{kind}：{value!r}')
    return value


def backend_available(name):
    """安全检测来源是否可用；custom 始终可用。"""
    _known(name, SOURCE_LABELS, '来源')
    if name == 'custom':
        return True
    try:
        importlib.import_module(name)
    except Exception:
        return False
    return True


def available_sources():
    """按注册顺序返回当前可用的来源。"""
    return tuple(name for name in SOURCE_LABELS if backend_available(name))


def tasks_for(source):
    """返回可用来源支持的任务；不可用或不支持时返回空元组。"""
    _known(source, SOURCE_LABELS, '来源')
    if not backend_available(source):
        return ()
    return tuple(task for task in TASK_LABELS if task in _CATALOG[source])


def algorithms_for(source, task):
    """返回可用来源在任务下支持的算法；不支持时返回空元组。"""
    _known(source, SOURCE_LABELS, '来源')
    _known(task, TASK_LABELS, '任务')
    if not backend_available(source):
        return ()
    return tuple(_CATALOG[source].get(task, ()))


def _algorithm_entry(source, task, algorithm):
    _known(source, SOURCE_LABELS, '来源')
    _known(task, TASK_LABELS, '任务')
    entry = _CATALOG[source].get(task, {}).get(algorithm) \
        if isinstance(algorithm, str) else None
    if entry is None:
        raise ValueError(
            f'未知算法：source={source!r}, task={task!r}, algorithm={algorithm!r}')
    if not backend_available(source):
        raise ValueError(f'来源不可用：{source!r}')
    return entry


def algorithm_label(source, task, algorithm):
    """返回算法的显示名称。"""
    return _algorithm_entry(source, task, algorithm)[0]


def algorithm_description(source, task, algorithm):
    """返回算法的功能描述。"""
    return _algorithm_entry(source, task, algorithm)[1]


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

    check(TASK_LABELS == {
        'shortest_path': '最短路径',
        'traveling_salesman': '旅行商 TSP',
        'minimum_spanning_tree': '最小生成树 MST',
    }, '任务标签错误')
    check(SOURCE_LABELS == {
        'custom': '自定义', 'networkx': 'NetworkX', 'rustworkx': 'rustworkx',
    }, '来源标签错误')
    check(backend_available('custom') is True, 'custom 应始终可用')

    expected = {
        'custom': ('shortest_path', 'traveling_salesman', 'minimum_spanning_tree'),
        'networkx': ('shortest_path', 'traveling_salesman', 'minimum_spanning_tree'),
        'rustworkx': ('shortest_path', 'minimum_spanning_tree'),
    }
    expected_algorithms = {
        'custom': {
            'shortest_path': ('dijkstra', 'astar', 'bellman_ford', 'bfs'),
            'traveling_salesman': ('nearest_neighbor_2opt', 'held_karp', 'ant_colony'),
            'minimum_spanning_tree': ('kruskal', 'prim'),
        },
        'networkx': {
            'shortest_path': ('dijkstra', 'astar', 'bellman_ford', 'bfs'),
            'traveling_salesman': ('christofides', 'greedy_tsp'),
            'minimum_spanning_tree': ('kruskal', 'prim', 'boruvka'),
        },
        'rustworkx': {
            'shortest_path': ('dijkstra', 'astar', 'bellman_ford', 'bfs'),
            'minimum_spanning_tree': ('kruskal',),
        },
    }
    sources = available_sources()
    check(isinstance(sources, tuple), 'available_sources 应返回元组')
    check(sources == tuple(name for name in SOURCE_LABELS
                           if backend_available(name)), '可用来源过滤错误')
    check(sources and sources[0] == 'custom', 'custom 应排在可用来源首位')

    for source in SOURCE_LABELS:
        available = backend_available(source)
        check(isinstance(available, bool), 'backend_available 应返回 bool')
        check(tasks_for(source) == (expected[source] if available else ()),
              f'{source} 任务过滤错误')
        check(algorithms_for('rustworkx', 'traveling_salesman') == (),
              'rustworkx 不应提供 TSP')
        for task in TASK_LABELS:
            wanted = expected_algorithms[source].get(task, ()) if available else ()
            check(algorithms_for(source, task) == wanted,
                  f'{source}/{task} 算法过滤错误')
        for task, algorithms in expected_algorithms[source].items():
            for algorithm in algorithms:
                label, description = _CATALOG[source][task][algorithm]
                if available:
                    check(algorithm_label(source, task, algorithm) == label,
                          '算法标签错误')
                    check(algorithm_description(source, task, algorithm) == description,
                          '算法描述错误')
                else:
                    rejects(lambda: algorithm_label(source, task, algorithm),
                            '不可用来源的详情应拒绝')

    rejects(lambda: backend_available('missing'), '未知来源未被拒绝')
    rejects(lambda: tasks_for('missing'), '未知来源未被拒绝')
    rejects(lambda: algorithms_for('custom', 'missing'), '未知任务未被拒绝')
    rejects(lambda: algorithm_label('custom', 'shortest_path', 'missing'),
            '未知算法未被拒绝')
    rejects(lambda: algorithm_description('rustworkx', 'traveling_salesman', 'kruskal'),
            '不支持的算法路径未被拒绝')
    print(f'GRAPHTRACE_CATALOG_SELFTEST_OK {checks}')


if __name__ == '__main__':
    _self_test()
