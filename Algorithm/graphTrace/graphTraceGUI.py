# -*- coding: utf-8 -*-
"""graphTraceView — 图问题工作台界面（TkAgg）。"""
import math
import pathlib
import random
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import replace

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))

import graphTrace as pt
import graphTraceGeometry as geometry
from uiKit import (Transport, PlotPane, InfoBox, StepThread, async_call,
                   HelpButton, apply_theme)

from matplotlib.patches import FancyArrowPatch

COLOR_SOURCE = '#2ca02c'
COLOR_TARGET = '#9467bd'
COLOR_CURRENT = '#ff7f0e'
COLOR_FRONTIER = '#17becf'
COLOR_VISITED = '#9ecae1'
COLOR_UNVISITED = '#e5e7eb'
COLOR_EDGE = '#adb5bd'
COLOR_TREE = '#1f77b4'
COLOR_PATH = '#d62728'
TASK_ORDER = tuple(pt.catalog.TASK_LABELS)
PLOT_STYLE_EN = {'拓扑图': 'Topology', '散点图': 'Scatter'}
PLOT_TASK_EN = {'shortest_path': 'Shortest Path',
                'traveling_salesman': 'Traveling Salesman',
                'minimum_spanning_tree': 'Minimum Spanning Tree'}


def _fmt(value):
    if math.isinf(value):
        return '∞'
    return f'{value:.6g}'


def _preset_text(name):
    if name == '网格 3×3':
        nodes = [('A', 0, 0), ('B', 1, 0), ('C', 2, 0),
                 ('D', 0, 1), ('E', 1, 1), ('F', 2, 1),
                 ('G', 0, 2), ('H', 1, 2), ('I', 2, 2)]
        edges = [('A', 'B', 2), ('B', 'C', 3), ('D', 'E', 1), ('E', 'F', 4),
                 ('G', 'H', 2), ('H', 'I', 1), ('A', 'D', 3), ('B', 'E', 2),
                 ('C', 'F', 1), ('D', 'G', 2), ('E', 'H', 3), ('F', 'I', 2),
                 ('A', 'E', 5), ('E', 'I', 4), ('C', 'E', 3)]
        directed = False
    elif name == '小型网络':
        nodes = [('S', 0, 0), ('A', 1, 1), ('B', 1, -1),
                 ('C', 2, 1), ('D', 2, -1), ('E', 3, 0), ('T', 4, 0)]
        edges = [('S', 'A', 4), ('S', 'B', 2), ('A', 'C', 3), ('B', 'C', 3),
                 ('B', 'D', 5), ('C', 'D', 2), ('C', 'E', 6),
                 ('D', 'E', 2), ('A', 'E', 8), ('E', 'T', 2)]
        directed = True
    elif name == '负边示例':
        nodes = [('S', 0, 1), ('A', 1, 2), ('B', 1, 0),
                 ('C', 2, 2), ('D', 2, 0), ('T', 3, 1)]
        edges = [('S', 'A', 5), ('S', 'B', 3), ('A', 'C', 2),
                 ('B', 'A', -4), ('B', 'D', 4), ('C', 'D', -1),
                 ('C', 'T', 5), ('D', 'T', 2)]
        directed = True
    else:
        nodes = [('A', 0, 0), ('B', 2, 0), ('C', 3, 1.5),
                 ('D', 1.5, 3), ('E', -0.5, 2)]
        edges = []
        directed = False
    if name == '坐标点示例':
        return '\n'.join(f'{n},{x},{y}' for n, x, y in nodes), directed, True
    lines = [f'N {n},{x},{y}' for n, x, y in nodes]
    lines += [f'E {u},{v},{w}' for u, v, w in edges]
    return '\n'.join(lines), directed, False


class GraphTraceApp:
    def __init__(self, root):
        self.root = root
        root.title('graphTrace — 图问题工作台')
        root.geometry('1320x940')
        root.minsize(1140, 780)
        self.run = None
        self.graph = None
        self.index = 0
        self.playing = False
        self.show_axes = tk.BooleanVar(value=False)
        self.var_plot_style = tk.StringVar(value='拓扑图')
        self._build_gen = 0
        self._building = False
        self._syncing_progress = False
        apply_theme(root)
        self._build_ui()
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0 / self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            on_busy=self.tr.set_busy)
        self._refresh_sources()
        self._load_preset('小型网络')
        root.bind('<space>', lambda _e: self._toggle_play())
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _build_ui(self):
        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(8.6, 7.4))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig, self.canvas = pane.fig, pane.canvas

        right = ttk.Frame(self.root, width=430, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        panel = ttk.Frame(right)
        panel.pack(fill=tk.BOTH, expand=True)

        box = ttk.LabelFrame(panel, text=' 实现来源 / 任务 / 算法 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 5))
        form = ttk.Frame(box)
        form.pack(fill=tk.X)
        self.cmb_source_impl = ttk.Combobox(form, state='readonly', width=22)
        self.cmb_source_impl.grid(row=0, column=1, sticky='ew', padx=(5, 0))
        self.cmb_source_impl.bind('<<ComboboxSelected>>', self._on_source_impl)
        self.cmb_task = ttk.Combobox(form, state='readonly', width=22)
        self.cmb_task.grid(row=1, column=1, sticky='ew', padx=(5, 0), pady=(4, 0))
        self.cmb_task.bind('<<ComboboxSelected>>', self._on_task)
        self.cmb_algorithm = ttk.Combobox(form, state='readonly', width=22)
        self.cmb_algorithm.grid(row=2, column=1, sticky='ew', padx=(5, 0), pady=(4, 0))
        self.cmb_algorithm.bind('<<ComboboxSelected>>', self._on_algorithm)
        for row, text in enumerate(('实现来源:', '任务:', '算法:')):
            ttk.Label(form, text=text).grid(row=row, column=0, sticky='w')
        form.columnconfigure(1, weight=1)
        HelpButton(box, '算法按“实现来源 → 任务 → 算法”三级联动。可选库未安装时不会出现；'
                    '库算法只回放真实结果，不伪造成逐步搜索。'
                    '图不满足任务/算法要求时（如 TSP 需完全图、MST 需无向连通、'
                    'BFS 需无权、Dijkstra/A* 需非负权）会自动调整图或改用合适算法，'
                    '并在下方 InfoBox 的“自动调整”一行说明。',
                   title='三级算法选择').pack(side=tk.RIGHT)

        endpoints = ttk.Frame(box)
        endpoints.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(endpoints, text='起点:').pack(side=tk.LEFT)
        self.cmb_source = ttk.Combobox(endpoints, state='readonly', width=11)
        self.cmb_source.pack(side=tk.LEFT, padx=(5, 8))
        self.cmb_source.bind('<<ComboboxSelected>>', self._request_build)
        ttk.Label(endpoints, text='终点:').pack(side=tk.LEFT)
        self.cmb_target = ttk.Combobox(endpoints, state='readonly', width=11)
        self.cmb_target.pack(side=tk.LEFT, padx=(5, 0))
        self.cmb_target.bind('<<ComboboxSelected>>', self._request_build)
        modes = ttk.Frame(box)
        modes.pack(fill=tk.X, pady=(5, 0))
        self.var_directed = tk.BooleanVar(value=True)
        self.var_weighted = tk.BooleanVar(value=True)
        self.chk_directed = ttk.Checkbutton(modes, text='有向图', variable=self.var_directed,
                                            command=self._on_modes)
        self.chk_directed.pack(side=tk.LEFT)
        self.chk_weighted = ttk.Checkbutton(modes, text='加权模式', variable=self.var_weighted,
                                            command=self._on_modes)
        self.chk_weighted.pack(side=tk.LEFT, padx=(10, 0))
        self.chk_axes = ttk.Checkbutton(modes, text='坐标系', variable=self.show_axes,
                                        command=self._axes_changed)
        self.chk_axes.pack(side=tk.LEFT, padx=(10, 0))
        heur = ttk.Frame(box)
        heur.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(heur, text='启发:').pack(side=tk.LEFT)
        self.cmb_heuristic = ttk.Combobox(
            heur, state='readonly', width=10,
            values=('欧氏（默认）', '零启发', '手动'))
        self.cmb_heuristic.current(0)
        self.cmb_heuristic.pack(side=tk.LEFT, padx=(5, 0))
        self.cmb_heuristic.bind('<<ComboboxSelected>>', lambda _e: self._request_build())
        self.manual_heuristic = tk.StringVar()
        self.manual_entry = ttk.Entry(heur, textvariable=self.manual_heuristic, width=15)
        self.manual_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))

        self.aco_box = ttk.LabelFrame(box, text=' 蚁群参数 ', padding=6)
        aco_grid = ttk.Frame(self.aco_box)
        aco_grid.pack(fill=tk.X)
        self.aco_vars = {}
        aco_fields = (
            ('蚂蚁数:', 'ants', 24, 1, 200), ('代数:', 'generations', 40, 1, 500),
            ('α 信息素:', 'alpha', 1.0, 0.0, 10.0),
            ('β 距离:', 'beta', 3.0, 0.0, 20.0),
            ('蒸发率:', 'evaporation', 0.1, 0.001, 0.999),
            ('沉积强度:', 'deposit', 1.0, 0.001, 1000.0),
            ('随机种子:', 'seed', 7, 0, 2**32 - 1),
        )
        for index, (label, key, value, low, high) in enumerate(aco_fields):
            row, col = divmod(index, 2)
            variable = (tk.IntVar(value=value) if isinstance(value, int)
                        else tk.DoubleVar(value=value))
            self.aco_vars[key] = variable
            ttk.Label(aco_grid, text=label).grid(row=row, column=col * 2,
                                                sticky='w', pady=2)
            widget = ttk.Spinbox(aco_grid, from_=low, to=high, increment=.1,
                                 textvariable=variable, width=10,
                                 command=self._request_build)
            widget.grid(row=row, column=col * 2 + 1, sticky='ew',
                        padx=(4, 8), pady=2)
            widget.bind('<Return>', self._request_build)
        aco_grid.columnconfigure(1, weight=1)
        aco_grid.columnconfigure(3, weight=1)
        HelpButton(self.aco_box, '每只蚂蚁从起点出发，按 τ^α·η^β 的概率选择未访问节点；'
                    'η=1/距离。每代先蒸发信息素，再强化本代最优与历史最优回路。'
                    '相同参数和随机种子得到完全相同的快照。',
                   title='蚁群算法').pack(anchor='e', pady=(3, 0))

        box = ttk.LabelFrame(panel, text=' 数据输入 / 随机生成 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 5))
        inputs = ttk.Frame(box)
        inputs.pack(fill=tk.X)
        ttk.Button(inputs, text='随机生成', command=self._random_graph).pack(side=tk.RIGHT)
        ttk.Label(inputs, text='输入数据:').pack(side=tk.LEFT)
        self.var_input_coordinate = tk.BooleanVar(value=False)
        ttk.Radiobutton(inputs, text='手写图数据 N/E',
                        variable=self.var_input_coordinate, value=False,
                        command=self._input_mode_changed).pack(side=tk.LEFT, padx=(5, 0))
        ttk.Radiobutton(inputs, text='手写坐标点',
                        variable=self.var_input_coordinate, value=True,
                        command=self._input_mode_changed).pack(side=tk.LEFT, padx=(8, 0))

        style_preset = ttk.Frame(box)
        style_preset.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(style_preset, text='绘图风格:').pack(side=tk.LEFT)
        self.cmb_plot_style = ttk.Combobox(
            style_preset, state='readonly', width=8,
            textvariable=self.var_plot_style, values=('拓扑图', '散点图'))
        self.cmb_plot_style.current(0)
        self.cmb_plot_style.pack(side=tk.LEFT, padx=(5, 8))
        self.cmb_plot_style.bind('<<ComboboxSelected>>', self._plot_style_changed)
        ttk.Label(style_preset, text='示例:').pack(side=tk.LEFT)
        self.cmb_preset = ttk.Combobox(
            style_preset, state='readonly', width=11,
            values=('网格 3×3', '小型网络', '负边示例', '坐标点示例'))
        self.cmb_preset.current(1)
        self.cmb_preset.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))
        self.cmb_preset.bind('<<ComboboxSelected>>',
                             lambda _e: self._load_preset(self.cmb_preset.get()))

        construct = ttk.Frame(box)
        construct.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(construct, text='坐标构图:').pack(side=tk.LEFT)
        self.cmb_construction = ttk.Combobox(
            construct, state='readonly', width=10,
            values=('完全图', 'K 近邻', '半径图'))
        self.cmb_construction.current(0)
        self.cmb_construction.pack(side=tk.LEFT, padx=(5, 0))
        self.cmb_construction.bind('<<ComboboxSelected>>', self._construction_changed)
        self.var_k = tk.IntVar(value=3)
        self.spin_k = ttk.Spinbox(construct, from_=1, to=19, width=4,
                                  textvariable=self.var_k, command=self._request_build)
        self.spin_k.pack(side=tk.LEFT, padx=(5, 0))
        self.var_radius = tk.StringVar(value='2.0')
        self.entry_radius = ttk.Entry(construct, textvariable=self.var_radius, width=6)
        self.entry_radius.pack(side=tk.LEFT, padx=(5, 0))
        self.entry_radius.bind('<Return>', self._request_build)
        self.entry_radius.bind('<FocusOut>', self._request_build)
        self.construct_box = construct
        self.editor_label = ttk.Label(box, text='手写图数据：每行 N 名称,x,y 或 E 起点,终点,权重')
        self.editor_label.pack(anchor='w', pady=(5, 0))
        self.editor = tk.Text(box, height=8, width=40, wrap='none',
                              font=('Consolas', 9), relief='solid', borderwidth=1,
                              bg='white', fg='#202124', undo=True)
        self.editor.pack(fill=tk.X, pady=(3, 0))
        buttons = ttk.Frame(box)
        buttons.pack(fill=tk.X, pady=(5, 0))
        ttk.Button(buttons, text='应用并计算', command=self._request_build).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        HelpButton(buttons, '输入数据：手写图数据使用 N 名称,x,y 与 E 起点,终点,权重；'
                    '手写坐标点使用名称,x,y或x,y，并按完全图/K 近邻/半径图构造算法图。'
                    '图不满足任务/算法要求时（如 TSP 需完全图、MST 需无向连通、'
                    'BFS 需无权、Dijkstra/A* 需非负权），会自动调整图或改用合适算法，'
                    '并在“自动调整”一行说明。'
                    '绘图风格只改变显示：拓扑图显示普通边、算法边与标注；'
                    '散点图不显示普通边、边权和距离/key，但显示算法实际连接的边。'
                    '坐标系可独立开关，散点风格默认开启。两种输入最多20个节点；#后为注释。',
                   title='输入数据与绘图风格').pack(side=tk.RIGHT, padx=(6, 0))

        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset,
                            prog_to=1, speed_to=60, speed_default=30)
        self.tr.pack(fill=tk.X, pady=(0, 5))
        self.tr.prog.configure(command=self._on_slide)
        self.tr.enable(False)
        self.info = InfoBox(panel, ' 当前算法状态 ', wrap=400)
        self.info.pack(fill=tk.X)
        HelpButton(panel, '绿色=起点，紫色=终点，橙色=当前节点，青色=前沿，浅蓝=已访问。'
                    '蓝粗边为前驱/生成树，橙色虚线为当前边，红色粗边为路径或回路；'
                    '两种风格均显示算法边，仅拓扑图额外显示普通边、边权和距离/key。',
                   title='动画语义').pack(anchor='e', pady=(5, 0))
        self._input_mode_changed()

    @property
    def backend(self):
        return next((key for key, label in pt.catalog.SOURCE_LABELS.items()
                     if label == self.cmb_source_impl.get()), 'custom')

    @property
    def task(self):
        return next((key for key, label in pt.catalog.TASK_LABELS.items()
                     if label == self.cmb_task.get()), 'shortest_path')

    @property
    def algorithm(self):
        return next((key for key in pt.catalog.algorithms_for(self.backend, self.task)
                     if pt.catalog.algorithm_label(self.backend, self.task, key) ==
                     self.cmb_algorithm.get()), None)

    def _refresh_sources(self):
        available = pt.catalog.available_sources()
        self.cmb_source_impl['values'] = tuple(
            pt.catalog.SOURCE_LABELS[name] for name in available)
        backend = self.backend if self.backend in available else available[0]
        self.cmb_source_impl.set(pt.catalog.SOURCE_LABELS[backend])
        self._refresh_tasks()

    def _refresh_tasks(self):
        tasks = pt.catalog.tasks_for(self.backend)
        self.cmb_task['values'] = tuple(pt.catalog.TASK_LABELS[name] for name in tasks)
        if self.task not in tasks:
            self.cmb_task.current(0)
        self._refresh_algorithms()

    def _refresh_algorithms(self):
        algorithms = pt.catalog.algorithms_for(self.backend, self.task)
        self.cmb_algorithm['values'] = tuple(
            pt.catalog.algorithm_label(self.backend, self.task, name)
            for name in algorithms)
        if self.algorithm not in algorithms:
            self.cmb_algorithm.current(0)
        self._sync_task_controls()

    def _on_source_impl(self, _event=None):
        self._refresh_tasks()
        self._sync_task_controls()
        self._request_build()

    def _on_task(self, _event=None):
        self._refresh_algorithms()
        self._sync_task_controls()
        self._request_build()

    def _on_algorithm(self, _event=None):
        self._sync_task_controls()
        self._request_build()

    def _sync_task_controls(self):
        task = self.task
        algorithm = self.algorithm
        shortest = task == 'shortest_path'
        if shortest:
            self.cmb_target.pack(side=tk.LEFT, padx=(5, 0))
        else:
            self.cmb_target.pack_forget()
        astar = shortest and algorithm == 'astar'
        state = '!disabled' if astar else 'disabled'
        self.cmb_heuristic.state([state])
        self.manual_entry.state([state])
        aco = task == 'traveling_salesman' and algorithm == 'ant_colony'
        if aco:
            self.aco_box.pack(fill=tk.X, pady=(5, 0))
            for child in self.aco_box.winfo_children():
                child.state(['!disabled'])
        else:
            self.aco_box.pack_forget()

    def _on_modes(self):
        self._request_build()

    def _axes_changed(self):
        if self.run is not None:
            self._paint(pt.frame(self.run, self.index))
        elif self.graph is not None:
            self._draw_graph_only(self.graph)

    @property
    def scatter_view(self):
        return self.var_plot_style.get() == '散点图'

    def _plot_style_changed(self, _event=None):
        # Style only repaints the existing graph; coordinate construction is untouched.
        if self.scatter_view:
            self.show_axes.set(True)
        self._axes_changed()

    def _input_mode_changed(self):
        coordinate = self.var_input_coordinate.get()
        if coordinate:
            self.construct_box.pack(fill=tk.X, pady=(5, 0), before=self.editor_label)
            self.editor_label.config(text='手写坐标点：每行 名称,x,y 或 x,y')
        else:
            self.construct_box.pack_forget()
            self.editor_label.config(text='手写图数据：每行 N 名称,x,y 或 E 起点,终点,权重')
        self._construction_changed()
        self._axes_changed()

    def _construction_changed(self, _event=None):
        mode = self.cmb_construction.get()
        if mode == 'K 近邻':
            self.spin_k.pack(side=tk.LEFT, padx=(5, 0))
            self.entry_radius.pack_forget()
        elif mode == '半径图':
            self.spin_k.pack_forget()
            self.entry_radius.pack(side=tk.LEFT, padx=(5, 0))
        else:
            self.spin_k.pack_forget()
            self.entry_radius.pack_forget()

    def _parse_editor(self):
        if self.var_input_coordinate.get():
            points = geometry.points_from_text(self.editor.get('1.0', tk.END))
            if len(points) > 20:
                raise ValueError('演示视图最多支持 20 个坐标点')
            mode = {'完全图': 'complete', 'K 近邻': 'knn',
                    '半径图': 'radius'}[self.cmb_construction.get()]
            graph = geometry.graph_from_points(
                points, directed=self.var_directed.get(), mode=mode,
                k=self.var_k.get(), radius=float(self.var_radius.get()))
        else:
            graph = pt.graph_from_text(self.editor.get('1.0', tk.END),
                                       directed=self.var_directed.get(), weighted=True)
            if len(graph.nodes) > 20:
                raise ValueError('演示视图最多支持 20 个节点')
            if not self.var_weighted.get():
                graph = replace(graph, weighted=False,
                                edges=tuple(replace(e, weight=1.0) for e in graph.edges))
        return graph

    def _refresh_endpoints(self):
        old_source = self.cmb_source.get()
        old_target = self.cmb_target.get()
        self.cmb_source['values'] = list(self.graph.nodes)
        self.cmb_target['values'] = ('', *self.graph.nodes)
        self.cmb_source.set(old_source if old_source in self.graph.nodes
                            else self.graph.nodes[0])
        if old_target not in ('', None) and old_target not in self.graph.nodes:
            old_target = ''
        self.cmb_target.set(old_target or '')

    def _heuristic_argument(self):
        mode = self.cmb_heuristic.get()
        if mode == '零启发':
            return 'zero'
        if mode == '手动':
            return pt.heuristic_from_text(self.manual_heuristic.get(), self.graph.nodes)
        return None

    def _aco_argument(self):
        return {key: variable.get() for key, variable in self.aco_vars.items()}

    def _request_build(self, _event=None):
        try:
            graph = self._parse_editor()
            self.graph = graph
            self._refresh_endpoints()
            source = self.cmb_source.get() or graph.nodes[0]
            target = (self.cmb_target.get() or None) \
                if self.task == 'shortest_path' else None
            heuristic = self._heuristic_argument() if self.algorithm == 'astar' else None
            aco = self._aco_argument() if self.algorithm == 'ant_colony' else None
            backend, task, algorithm = self.backend, self.task, self.algorithm
            if not algorithm:
                raise ValueError('当前实现来源没有可用算法')
        except (ValueError, TypeError) as exc:
            messagebox.showerror('图数据错误', str(exc), parent=self.root)
            return
        self.pause()
        self._building = True
        self._build_gen += 1
        generation = self._build_gen
        self.run = None
        self.index = 0
        self.tr.enable(False)
        self.tr.set_busy(True)
        self.info.set('正在后台构建算法快照…')
        self._draw_graph_only(graph)

        def work():
            try:
                return pt.build_task_run(graph, task, algorithm, source, target,
                                         backend=backend, heuristic=heuristic,
                                         aco=aco), None
            except Exception as exc:
                return None, str(exc)

        async_call(self.root, work,
                   lambda result: self._build_done(generation, result))

    def _build_done(self, generation, result):
        if generation != self._build_gen:
            return
        self._building = False
        run, error = result
        self.tr.set_busy(False)
        if error is not None:
            self.tr.enable(False)
            self.info.set('计算失败：' + error)
            messagebox.showerror('算法校验失败', error, parent=self.root)
            return
        self.run = run
        self.index = 0
        self.tr.set_range(0, max(0, len(run.frames) - 1))
        self._set_progress(0)
        self.tr.enable(True)
        self._paint(pt.frame(run, 0))

    def _load_preset(self, name):
        self.pause()
        text, directed, coordinate = _preset_text(name)
        self.cmb_preset.set(name)
        self.var_input_coordinate.set(coordinate)
        self.editor.delete('1.0', tk.END)
        self.editor.insert('1.0', text)
        self.var_directed.set(directed)
        self.var_weighted.set(True)
        if self.backend != 'custom':
            self.cmb_source_impl.set(pt.catalog.SOURCE_LABELS['custom'])
            self._refresh_tasks()
        self.cmb_task.set(pt.catalog.TASK_LABELS['shortest_path'])
        self._refresh_algorithms()
        algorithm = 'bellman_ford' if name == '负边示例' else 'dijkstra'
        self.cmb_algorithm.set(pt.catalog.algorithm_label('custom', 'shortest_path',
                                                          algorithm))
        self.cmb_heuristic.current(0)
        if name == '网格 3×3':
            self.cmb_source.set('A')
            self.cmb_target.set('I')
        elif name == '坐标点示例':
            self.cmb_source.set('A')
            self.cmb_target.set('E')
        else:
            self.cmb_source.set('S')
            self.cmb_target.set('T')
        self._input_mode_changed()
        self._sync_task_controls()
        self._request_build()

    def _random_graph(self):
        self.pause()
        rng = random.Random()
        if self.var_input_coordinate.get():
            positions = geometry.random_points(rng=rng)
            lines = [f'{node},{x},{y}' for node, x, y in positions]
        else:
            graph = geometry.random_graph(
                directed=self.var_directed.get(), weighted=self.var_weighted.get(),
                rng=rng)
            lines = [f'N {node},{x},{y}' for node, x, y in graph.positions]
            lines += [f'E {edge.u},{edge.v},{edge.weight}' for edge in graph.edges]
        self.editor.delete('1.0', tk.END)
        self.editor.insert('1.0', '\n'.join(lines))
        self.cmb_preset.set('')
        self._request_build()

    def _set_progress(self, value):
        self._syncing_progress = True
        try:
            self.tr.set_progress(value)
        finally:
            self._syncing_progress = False

    def _step_compute(self):
        if self.run is None:
            return None
        next_index = self.index + self._direction
        if next_index < 0 or next_index >= len(self.run.frames):
            return None
        return pt.frame(self.run, next_index)

    def _step_apply(self, current):
        if current is None:
            self.pause()
            return
        self.index = current.index
        self._set_progress(self.index)
        self._paint(current)
        if current.done or current.index <= 0:
            self.pause()

    def _toggle_play(self):
        if self._building or self.run is None:
            return
        if self.playing:
            self.pause()
            return
        self.start()

    def _toggle_play_reverse(self):
        if self._building or self.run is None:
            return
        if self.playing:
            self.pause()
            return
        self.start(reverse=True)

    def start(self, reverse=False):
        if self._building or self.run is None or self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.index <= 0:
            self.index = len(self.run.frames) - 1
            self._set_progress(self.index)
            self._paint(pt.frame(self.run, self.index))
        elif not reverse and self.index >= len(self.run.frames) - 1:
            self.index = 0
            self._set_progress(0)
            self._paint(pt.frame(self.run, 0))
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self._drv.stop()
        self.tr.set_playing(False)

    def step_forward(self):
        if self.run is None:
            return
        self.pause()
        self.index = min(len(self.run.frames) - 1, self.index + 1)
        self._set_progress(self.index)
        self._paint(pt.frame(self.run, self.index))

    def step_backward(self):
        if self.run is None:
            return
        self.pause()
        self.index = max(0, self.index - 1)
        self._set_progress(self.index)
        self._paint(pt.frame(self.run, self.index))

    def reset(self):
        if self.run is None:
            return
        self.pause()
        self.index = 0
        self._set_progress(0)
        self._paint(pt.frame(self.run, 0))

    def _on_slide(self, value):
        if self._syncing_progress or self.run is None:
            return
        self.pause()
        self.index = min(len(self.run.frames) - 1, max(0, int(float(value))))
        self._set_progress(self.index)
        self._paint(pt.frame(self.run, self.index))

    def _draw_graph_only(self, graph):
        graph = pt.layout_graph(graph)
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        positions = {n: (x, y) for n, x, y in graph.positions}
        if not self.scatter_view:
            for edge in graph.edges:
                self._edge_artist(ax, edge, graph, positions, COLOR_EDGE, 1.2, 1)
        for node, x, y in graph.positions:
            ax.scatter([x], [y], s=620, color=COLOR_UNVISITED,
                       edgecolors='#6b7280', linewidths=1.2, zorder=3)
            ax.text(x, y, node, ha='center', va='center', fontsize=11,
                    weight='bold', zorder=4)
        self._format_axes(ax, graph, PLOT_STYLE_EN[self.var_plot_style.get()],
                          self.show_axes.get())
        self.canvas.draw_idle()

    @staticmethod
    def _format_axes(ax, graph, title, show_axes=False):
        xs = [p[1] for p in graph.positions]
        ys = [p[2] for p in graph.positions]
        if xs:
            width = max(1.0, max(xs) - min(xs))
            height = max(1.0, max(ys) - min(ys))
            ax.set_xlim(min(xs) - .28 * width - .25, max(xs) + .28 * width + .25)
            ax.set_ylim(min(ys) - .30 * height - .3, max(ys) + .30 * height + .3)
        ax.set_aspect('equal', adjustable='box')
        if show_axes:
            ax.set_axis_on()
            ax.set_xlabel('x', fontsize=10)
            ax.set_ylabel('y', fontsize=10)
            ax.grid(True, color='#d1d5db', linewidth=.6, alpha=.8)
            ax.tick_params(labelsize=8, colors='#4b5563')
            for spine in ax.spines.values():
                spine.set_color('#9ca3af')
        else:
            ax.set_axis_off()
        if title:
            ax.set_title(title, fontsize=12, weight='bold', pad=8)

    def _edge_artist(self, ax, edge, graph, positions, color, linewidth,
                     zorder, dashed=False, alpha=1.0):
        x1, y1 = positions[edge.u]
        x2, y2 = positions[edge.v]
        reverse = any(e.u == edge.v and e.v == edge.u for e in graph.edges)
        rad = (.13 if (edge.u, edge.v) < (edge.v, edge.u) else -.13) if reverse else 0.0
        style = '--' if dashed else '-'
        if graph.directed:
            patch = FancyArrowPatch(
                (x1, y1), (x2, y2), arrowstyle='-|>', mutation_scale=15,
                connectionstyle=f'arc3,rad={rad}', color=color,
                linewidth=linewidth, linestyle=style, alpha=alpha,
                shrinkA=13, shrinkB=13, zorder=zorder)
            ax.add_patch(patch)
            return patch
        line, = ax.plot([x1, x2], [y1, y2], color=color, linewidth=linewidth,
                        linestyle=style,
                        alpha=alpha, zorder=zorder)
        return line

    @staticmethod
    def _edge_lookup(edges, directed):
        lookup = {}
        for edge in edges:
            lookup[(edge.u, edge.v)] = edge
            if not directed:
                lookup[(edge.v, edge.u)] = edge
        return lookup

    def _paint_topology_edges(self, ax, current, graph, positions):
        reverse_lookup = self._edge_lookup(current.edges, graph.directed)
        for edge in current.edges:
            self._edge_artist(ax, edge, graph, positions, COLOR_EDGE, 1.2, 1)
        if graph.weighted and len(current.nodes) <= 12:
            for edge in current.edges:
                x1, y1 = positions[edge.u]
                x2, y2 = positions[edge.v]
                dx, dy = x2 - x1, y2 - y1
                length = max(math.hypot(dx, dy), 1e-9)
                ox, oy = -.10 * dy / length, .10 * dx / length
                ax.text((x1 + x2) / 2 + ox, (y1 + y2) / 2 + oy,
                        _fmt(edge.weight), ha='center', va='center', fontsize=8,
                        color='#4b5563', zorder=5,
                        bbox=dict(boxstyle='round,pad=.10', fc='white',
                                  ec='none', alpha=.88))
        tree_edges = current.tree if current.task != 'shortest_path' else tuple(
            reverse_lookup[(u, v)] for u, v, _ in current.predecessor_tree)
        # Keep the topology style's original layering, including path-only routes.
        self._paint_algorithm_edges(ax, current, graph, positions,
                                    tree_edges=tree_edges, route=current.path,
                                    deduplicate=False)

    def _paint_algorithm_edges(self, ax, current, graph, positions,
                               tree_edges=None, route=None, deduplicate=True):
        """Draw only connections produced by the algorithm, never the base graph.

        Scatter mode deduplicates overlapping highlights by topology edge, with
        the later/higher-priority state (path or negative cycle) winning.  The
        topology style passes ``deduplicate=False`` to retain its old layering.
        """
        lookup = self._edge_lookup(current.edges, graph.directed)
        if tree_edges is None:
            tree_edges = current.tree or tuple(
                lookup.get((u, v)) for u, v, _ in current.predecessor_tree)
        if route is None:
            route = current.tour or current.path
        specs = {} if deduplicate else []

        def add(edge, color, linewidth, zorder, dashed=False, alpha=1.0):
            if edge is None:
                return
            if deduplicate:
                edge = lookup.get((edge.u, edge.v), edge)
                if edge.u == edge.v or positions[edge.u] == positions[edge.v]:
                    return                       # no zero-length/self-loop artist
                key = ((edge.u, edge.v) if graph.directed else
                       tuple(sorted((edge.u, edge.v))))
                specs[key] = (edge, color, linewidth, zorder, dashed, alpha)
            else:
                specs.append((edge, color, linewidth, zorder, dashed, alpha))

        for edge in tree_edges:
            if edge is not None:
                add(edge, COLOR_TREE, 2.5, 3, alpha=.85)
        if current.current_edge is not None:
            add(current.current_edge, COLOR_CURRENT, 3.0, 4, dashed=True)
        for u, v in zip(route, route[1:]):
            edge = lookup.get((u, v))
            if edge is not None:
                add(edge, COLOR_PATH, 4.0, 6)
        for edge in current.negative_cycle:
            add(edge, '#8b0000', 3.2, 5, dashed=True)

        for edge, color, linewidth, zorder, dashed, alpha in (
                specs.values() if deduplicate else specs):
            self._edge_artist(ax, edge, graph, positions, color, linewidth,
                              zorder, dashed=dashed, alpha=alpha)

    def _paint(self, current):
        if current is None:
            return
        graph = self.run.graph
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.set_facecolor('white')
        positions = {n: (x, y) for n, x, y in current.positions}
        if self.scatter_view:
            self._paint_algorithm_edges(ax, current, graph, positions)
        else:
            self._paint_topology_edges(ax, current, graph, positions)
        settled = set(current.settled)
        frontier = set(current.frontier)
        visited = set(current.visited)
        for node in current.nodes:
            x, y = positions[node]
            if node == current.current_node:
                color = COLOR_CURRENT
            elif node == current.source:
                color = COLOR_SOURCE
            elif current.target is not None and node == current.target:
                color = COLOR_TARGET
            elif node in frontier:
                color = COLOR_FRONTIER
            elif node in settled or node in visited:
                color = COLOR_VISITED
            else:
                color = COLOR_UNVISITED
            ax.scatter([x], [y], s=720, color=color, edgecolors='#374151',
                       linewidths=1.3, zorder=7)
            prefix = node
            if node == current.source:
                prefix += ' S'
            if current.target is not None and node == current.target:
                prefix += ' T'
            ax.text(x, y + .02, prefix, ha='center', va='center', fontsize=10,
                    weight='bold', color='#111827', zorder=8)
            value = current.distances.get(node, math.inf)
            if not self.scatter_view and current.task == 'shortest_path' and math.isfinite(value):
                ax.text(x, y - .19, 'd=' + _fmt(value), ha='center', va='top',
                        fontsize=9, color='#111827', zorder=8,
                        bbox=dict(boxstyle='round,pad=.12', fc='white',
                                  ec='none', alpha=.9))
            elif not self.scatter_view and current.task == 'minimum_spanning_tree' and math.isfinite(value):
                ax.text(x, y - .19, 'key=' + _fmt(value), ha='center', va='top',
                        fontsize=8, color='#111827', zorder=8,
                        bbox=dict(boxstyle='round,pad=.12', fc='white',
                                  ec='none', alpha=.9))
        self._format_axes(ax, graph,
                          f'{PLOT_STYLE_EN[self.var_plot_style.get()]} | '
                          f'{PLOT_TASK_EN[current.task]} | '
                          f'{current.backend}/{current.algorithm} | '
                          f'{current.index + 1}/{current.total}', self.show_axes.get())
        self.canvas.draw_idle()
        self._update_info(current)

    def _update_info(self, current):
        status = '完成' if current.done else '进行中'
        lines = [f'{status}  帧 {current.index}/{max(0, current.total - 1)}',
                 f'来源：{current.backend}    任务：{pt.catalog.TASK_LABELS[current.task]}',
                 f'模式：{"结果回放" if current.playback == "result_replay" else "算法过程"}']
        adjustments = self.run.details.get('adjustments') if self.run is not None else None
        if adjustments:
            lines.append(f'自动调整：{adjustments}')
        lines.append(f'操作：{current.event}')
        if current.task == 'shortest_path':
            distances = '  '.join(f'{n}={_fmt(current.distances.get(n, math.inf))}'
                                  for n in current.nodes)
            edge = current.current_edge
            edge_text = '—' if edge is None else \
                f'{edge.u}→{edge.v} (w={_fmt(edge.weight)})'
            path_text = '—' if not current.path else ' → '.join(current.path)
            relax_count, expanded, scans, passes = current.counters
            lines += [f'距离：{distances}',
                      f'前沿：{", ".join(current.frontier) or "—"}    当前边：{edge_text}',
                      f'路径：{path_text}    成本：{_fmt(current.path_cost)}',
                      f'松弛：{relax_count}    扩展：{expanded}    扫描：{scans}    轮次：{passes}']
        elif current.task == 'traveling_salesman':
            route = current.tour or current.path
            lines += [f'回路：{" → ".join(route) or "—"}',
                      f'当前成本：{_fmt(current.total_cost if math.isfinite(current.total_cost) else current.path_cost)}',
                      f'已访问：{len(set(route)) - (1 if route and route[0] == route[-1] else 0)}/{len(current.nodes)}']
            if current.algorithm == 'ant_colony':
                details = current.details
                lines += [f'代数 / 蚂蚁：{details.get("generation", 0)} / '
                          f'{details.get("ant", 0)}',
                          f'本代最优：{_fmt(details.get("iteration_best", math.inf))}    '
                          f'转移次数：{details.get("transitions", 0)}',
                          f'信息素范围：{_fmt(details.get("tau_range", (0, 0))[0])} ~ '
                          f'{_fmt(details.get("tau_range", (0, 0))[1])}']
        else:
            lines += [f'树边：{len(current.tree)}/{len(current.nodes) - 1}',
                      f'总成本：{_fmt(current.total_cost)}']
        if current.error:
            lines.append('错误：' + current.error)
        self.info.set('\n'.join(lines))

    def _on_close(self):
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = GraphTraceApp(root)
    root.mainloop()
    return app


if __name__ == '__main__':
    main()
