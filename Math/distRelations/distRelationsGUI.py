# -*- coding: utf-8 -*-
"""分布家族关系与参数对比视图（tkinter + matplotlib）。

上方关系图展示中心分布的无向邻域，箭头仍保留原图方向；下方对比图对两个
SciPy 可计算分布叠加 PDF/PMF，并在右轴叠加 CDF。图中节点可点击切换中心。
运行：python distRelationsGUI.py；核心自测：python distRelations.py
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import distRelations as dr
from uiKit import (PlotPane, InfoBox, HelpButton, Transport, StepThread,
                   async_call, apply_theme)

from matplotlib.lines import Line2D
from matplotlib.patches import Patch

COLOR_A = '#1f77b4'
COLOR_B = '#d62728'


def _display(key):
    return f'{dr.NODES[key]["label"]} [{key}]'


class App:
    def __init__(self, root):
        self.root = root
        apply_theme(root)
        root.title('分布关联与对比 — Distribution Relationships')
        root.geometry('1380x900')
        root.minsize(1120, 700)
        self.focus = 'normal'
        self.key_a = 'normal'
        self.key_b = 'cauchy'
        self.args = {'a': {}, 'b': {}}
        self.rows = {'a': {}, 'b': {}}
        self.edge_filter = {kind: tk.BooleanVar(value=True)
                            for kind in dr.EDGE_TYPES}
        self.show_cdf = tk.BooleanVar(value=True)
        self.selected_edge = None
        self._graph = None
        self._seek_gen = 0
        self.demo = None
        self.demo_progress = 0.0
        self.demo_playing = False
        self.demo_range = None
        self._demo_snap = None
        self._demo_worker_progress = 0.0
        self._demo_sync = False
        self._build_ui()
        self._drv = StepThread(
            root, self._step_demo, self._apply_demo,
            lambda: (1000.0 / self.tr.speed.get()
                     if self.tr.speed.get() > 0 else 0.0),
            on_busy=self.tr.set_busy)
        root.update_idletasks()
        self._ensure_axes()
        self._reload_focus()
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _build_ui(self):
        right = ttk.Frame(self.root, width=404, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(10.0, 8.0))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig, self.canvas = pane.fig, pane.canvas

        top = ttk.LabelFrame(right, text=' 中心分布 ', padding=8)
        top.pack(fill=tk.X, pady=(0, 6))
        self.cmb_focus = ttk.Combobox(top, state='readonly', width=32,
                                      values=[_display(k) for k in dr.node_ids()])
        self.cmb_focus.set(_display(self.focus))
        self.cmb_focus.pack(fill=tk.X)
        self.cmb_focus.bind('<<ComboboxSelected>>', self._on_focus)
        row = ttk.Frame(top)
        row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(row, text='邻域跳数:').pack(side=tk.LEFT)
        self.cmb_depth = ttk.Combobox(row, state='readonly', width=5,
                                      values=['0', '1', '2'])
        self.cmb_depth.set('1')
        self.cmb_depth.pack(side=tk.LEFT, padx=(4, 10))
        self.cmb_depth.bind('<<ComboboxSelected>>', lambda e: self.draw_graph())
        ttk.Label(row, text='布局:').pack(side=tk.LEFT)
        self.cmb_layout = ttk.Combobox(row, state='readonly', width=8,
                                       values=['radial', 'layered'])
        self.cmb_layout.set('radial')
        self.cmb_layout.pack(side=tk.LEFT, padx=(4, 0))
        self.cmb_layout.bind('<<ComboboxSelected>>', lambda e: self.draw_graph())

        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill=tk.BOTH, expand=True)
        rel = ttk.Frame(self.tabs, padding=6)
        cmp = self.cmp = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(rel, text='关系')
        self.tabs.add(cmp, text='对比')

        filters = ttk.LabelFrame(rel, text=' 关系类型 ', padding=6)
        filters.pack(fill=tk.X)
        for i, kind in enumerate(dr.EDGE_TYPES):
            ttk.Checkbutton(filters, text=dr.EDGE_LABELS_ZH[kind],
                            variable=self.edge_filter[kind],
                            command=self.draw_graph).grid(
                                row=i // 2, column=i % 2, sticky='w', padx=4)
        ttk.Label(rel, text='选择关系查看条件并设置对比 B；已配置的极限可自动演示。',
                  foreground='#666666').pack(anchor='w', pady=(5, 3))
        cols = ('type', 'relation', 'condition')
        tree_host = ttk.Frame(rel)
        tree_host.pack(fill=tk.BOTH, expand=True, pady=(2, 5))
        self.tree = ttk.Treeview(tree_host, columns=cols, show='headings', height=11)
        for col, text, width in (('type', '类型', 70), ('relation', '关系', 180),
                                 ('condition', '条件', 190)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor='w')
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(tree_host, orient=tk.VERTICAL, command=self.tree.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind('<<TreeviewSelect>>', self._on_edge)
        self.info = InfoBox(rel, ' 关系说明 ')
        self.info.pack(fill=tk.X, pady=(4, 0))

        selectors = ttk.Frame(cmp)
        self.cmb_compare = {}
        selectors.pack(fill=tk.X)
        for col, key, title in ((0, 'a', 'A'), (1, 'b', 'B')):
            ttk.Label(selectors, text=title + ':').grid(
                row=0, column=col, sticky='w', pady=(0, 3))
            cmb = ttk.Combobox(selectors, state='readonly', width=25,
                               values=[_display(k) for k in dr.supported_nodes()])
            cmb.set(_display(self.key_a if key == 'a' else self.key_b))
            self.cmb_compare[key] = cmb
            cmb.grid(row=1, column=col, sticky='we', padx=(0, 5))
            cmb.bind('<<ComboboxSelected>>',
                     lambda e, side=key, box=cmb: self._on_compare_key(side, box.get()))
        selectors.columnconfigure(0, weight=1)
        selectors.columnconfigure(1, weight=1)
        self.param_box = ttk.Frame(cmp)
        self.param_box.pack(fill=tk.X, pady=(6, 0))
        options = ttk.Frame(cmp)
        options.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(options, text='网格点数:').pack(side=tk.LEFT)
        self.ent_n = ttk.Entry(options, width=8)
        self.ent_n.insert(0, '500')
        self.ent_n.pack(side=tk.LEFT, padx=(4, 8))
        ttk.Checkbutton(options, text='显示 CDF', variable=self.show_cdf,
                        command=self.redraw_compare).pack(side=tk.LEFT)
        ttk.Button(options, text='应用参数', command=self.apply_compare).pack(
            side=tk.RIGHT)
        demo_box = ttk.LabelFrame(cmp, text=' 极限演示 ', padding=6)
        demo_box.pack(fill=tk.X, pady=(6, 0))
        self.demo_info = ttk.Label(
            demo_box, text='选择一条已配置的极限关系后即可播放。',
            foreground='#555555', wraplength=350, justify=tk.LEFT)
        self.demo_info.pack(anchor='w')
        self.demo_value = ttk.Label(demo_box, text='', foreground='#1f77b4')
        self.demo_value.pack(anchor='w', pady=(3, 0))
        self.tr = Transport(
            demo_box, on_back=lambda: self._step_demo_ui(-1),
            on_play=self._toggle_demo, on_play_reverse=self._toggle_demo_reverse,
            on_fwd=lambda: self._step_demo_ui(1),
            on_reset=self._reset_demo, prog_to=100, speed_to=30,
            speed_default=8, speed_label='速度(帧/秒):')
        self.tr.pack(fill=tk.X, pady=(4, 0))
        self.tr.prog.configure(command=self._on_demo_progress)
        self.tr.enable(False)
        HelpButton(cmp, 'A、B 仅列出 SciPy 可直接计算的节点；参数使用当前 SciPy '
                   '名称。PDF/PMF 在左轴，CDF 在右轴。选择极限关系后，演示会'
                   '自动代入关系条件并固定公共坐标范围。',
                   title='分布对比帮助').pack(anchor='e', pady=(4, 0))

    def _ensure_axes(self):
        self.fig.clear()
        gs = self.fig.add_gridspec(2, 1, height_ratios=[3.0, 2.0],
                                   hspace=0.28)
        self.ax_graph = self.fig.add_subplot(gs[0])
        self.ax_cmp = self.fig.add_subplot(gs[1])
        self.ax_cdf = self.ax_cmp.twinx()
        self.canvas.mpl_connect('pick_event', self._on_pick)

    def _key_from_display(self, text):
        return text.rsplit(' [', 1)[1][:-1]

    def _on_focus(self, _e=None):
        self.focus = self._key_from_display(self.cmb_focus.get())
        self._reload_focus()

    def _reload_focus(self):
        self._clear_demo()
        self.selected_edge = None
        nodes, _, _ = dr.neighborhood(self.focus, 1)
        if dr.NODES[self.focus]['scipy']:
            self._set_compare_key('a', self.focus)
        choices = [k for k in nodes if k != self.focus
                   and dr.NODES[k]['scipy']]
        if choices:
            self._set_compare_key('b', choices[0])
        self.draw_graph()

    def _on_edge(self, _e=None):
        selected = self.tree.selection()
        if not selected or self._graph is None:
            return
        idx = int(selected[0])
        if idx >= len(self._graph[1]):
            return
        self.selected_edge = self._graph[1][idx]
        self._clear_demo()
        edge = self.selected_edge
        if dr.NODES[edge['dst']]['scipy']:
            self._set_compare_key('b', edge['dst'])
        demo = dr.limit_demo(edge['src'], edge['dst'])
        if demo is not None:
            self._configure_demo(demo)
        self.draw_graph()

    def draw_graph(self):
        types = [kind for kind, var in self.edge_filter.items() if var.get()]
        depth = int(self.cmb_depth.get())
        nodes, edges, distance = dr.neighborhood(self.focus, depth, types)
        pos = dr.graph_layout(nodes, edges, self.focus, distance,
                              self.cmb_layout.get())
        self._graph = (nodes, edges, distance)
        self.tree.delete(*self.tree.get_children())
        for i, edge in enumerate(edges):
            self.tree.insert('', tk.END, iid=str(i), values=(
                dr.EDGE_LABELS_ZH[edge['kind']], edge['label'], edge['condition']))
        ax = self.ax_graph
        ax.clear()
        ax.set_axis_off()
        if pos:
            xs, ys = zip(*pos.values())
            pad = 0.55
            ax.set_xlim(min(xs) - pad, max(xs) + pad)
            ax.set_ylim(min(ys) - pad, max(ys) + pad)
            ax.set_aspect('equal', adjustable='box')
        for edge in edges:
            x1, y1 = pos[edge['src']]
            x2, y2 = pos[edge['dst']]
            selected = self.selected_edge is edge
            style = 'dotted' if edge['kind'] == dr.BAYES else \
                'dashed' if edge['kind'] == dr.LIMIT else '-'
            arrow = '<->' if edge['kind'] == dr.TRANSFORM else '->'
            ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                        arrowprops=dict(arrowstyle=arrow, color='#777777',
                                        lw=1.7 if selected else 0.9,
                                        linestyle=style, shrinkA=20, shrinkB=20,
                                        connectionstyle='arc3,rad=0.08'),
                        zorder=1)
        for key in nodes:
            x, y = pos[key]
            node = dr.NODES[key]
            supported = bool(node['scipy'])
            face = dr.GROUPS[node['group']] if supported else '#ffffff'
            text_color = '#ffffff' if supported else '#333333'
            if key == self.focus:
                face, text_color = '#f2c94c', '#111111'
            artist = ax.text(
                x, y, node['label'], ha='center', va='center', fontsize=8,
                color=text_color, zorder=3, picker=True,
                bbox=dict(boxstyle='round,pad=0.28', facecolor=face,
                          edgecolor='#333333' if key == self.focus else face,
                          linewidth=2.0 if key == self.focus else 0.8,
                          alpha=0.94, linestyle='-' if supported else '--'))
            artist.set_gid(key)
        title = f'Distribution relationships around {dr.NODES[self.focus]["label"]}'
        ax.set_title(title, fontsize=12)
        handles = [Patch(facecolor=color, edgecolor='none',
                         label=dr.GROUP_LABELS_EN[name])
                   for name, color in dr.GROUPS.items()]
        handles.append(Line2D([0], [0], marker='s', color='none',
                              markerfacecolor='white', markeredgecolor='#555555',
                              markersize=7, linestyle='--', label='Not in SciPy'))
        ax.legend(handles=handles, loc='lower left', ncol=3, fontsize=7,
                  frameon=False, handlelength=1.2, columnspacing=0.9)
        self._update_info()
        self.canvas.draw_idle()

    def _on_pick(self, event):
        key = getattr(event.artist, 'get_gid', lambda: None)()
        if key in dr.NODES:
            self.focus = key
            self.cmb_focus.set(_display(key))
            self._reload_focus()

    def _update_info(self):
        node = dr.NODES[self.focus]
        support = node['scipy'] or '当前 SciPy 未直接提供'
        text = (f'{node["label"]} · {node["group"]}\n'
                f'SciPy：{support}\n')
        if node['note']:
            text += node['note'] + '\n'
        if self._graph:
            text += f'邻域节点 {len(self._graph[0])} · 关系 {len(self._graph[1])}'
        if self.selected_edge:
            edge = self.selected_edge
            text += (f'\n\n{dr.EDGE_LABELS_ZH[edge["kind"]]}：{edge["label"]}\n'
                     f'条件：{edge["condition"]}')
        self.info.set(text)

    def _set_compare_key(self, side, key):
        self._clear_demo()
        if side == 'a':
            self.key_a = key
        else:
            self.key_b = key
        self.cmb_compare[side].set(_display(key))
        self.args[side] = dr.default_args(key) or {}
        self._build_params()
        self.redraw_compare()

    def _on_compare_key(self, side, text):
        self._set_compare_key(side, self._key_from_display(text))

    def _build_params(self):
        for child in self.param_box.winfo_children():
            child.destroy()
        self.rows = {'a': {}, 'b': {}}
        for side, key in (('a', self.key_a), ('b', self.key_b)):
            box = ttk.LabelFrame(self.param_box,
                                 text=f' {side.upper()} · {dr.NODES[key]["label"]} ',
                                 padding=5)
            box.pack(fill=tk.X, pady=(0, 4))
            values = self.args[side]
            if not values:
                ttk.Label(box, text='无可计算参数', foreground='#b00020').pack(
                    anchor='w')
                continue
            for i, name in enumerate(values):
                row = ttk.Frame(box)
                row.pack(fill=tk.X, pady=1)
                ttk.Label(row, text=name, width=9, anchor='e').pack(side=tk.LEFT)
                ent = ttk.Entry(row, width=15)
                ent.insert(0, f'{values[name]:g}')
                ent.pack(side=tk.LEFT, padx=(4, 0))
                ent.bind('<Return>', lambda e: self.apply_compare())
                self.rows[side][name] = ent

    def _collect_args(self, side):
        values = {}
        for name, ent in self.rows[side].items():
            try:
                value = float(ent.get())
            except ValueError:
                raise ValueError(f'{side.upper()} 参数 {name} 不是数值')
            if not np.isfinite(value):
                raise ValueError(f'{side.upper()} 参数 {name} 必须有限')
            values[name] = value
        return values

    def apply_compare(self):
        try:
            args_a, args_b = self._collect_args('a'), self._collect_args('b')
            n = int(self.ent_n.get())
            if not 20 <= n <= 5000:
                raise ValueError('网格点数应在 20–5000 之间')
        except ValueError as exc:
            messagebox.showerror('参数错误', str(exc))
            return
        self._clear_demo()
        self.args = {'a': args_a, 'b': args_b}
        self.redraw_compare()

    def redraw_compare(self):
        self._stop_demo()
        if self.demo is not None:
            self._seek_demo()
            return
        self._seek_gen += 1
        gen = self._seek_gen
        request = dict(key_a=self.key_a, args_a=dict(self.args['a']),
                       key_b=self.key_b, args_b=dict(self.args['b']),
                       n=int(self.ent_n.get() or 500), show_cdf=self.show_cdf.get())
        async_call(self.root, lambda: self._compute(request),
                   lambda frame: self._paint_compare(gen, frame))

    def _stop_demo(self):
        if getattr(self, '_drv', None) is not None:
            self._drv.stop()
        self.demo_playing = False
        if getattr(self, 'tr', None) is not None:
            self.tr.set_playing(False)

    def _clear_demo(self):
        self._stop_demo()
        self._seek_gen += 1
        self.demo = None
        self.demo_range = None
        self._demo_snap = None
        self.demo_progress = 0.0
        self._set_demo_progress(0.0)
        self.tr.enable(False)
        self.demo_info.config(text='选择一条已配置的极限关系后即可播放。',
                              foreground='#555555')
        self.demo_value.config(text='')

    def _configure_demo(self, demo):
        self._clear_demo()
        self.demo = dict(demo)
        self.key_a, self.key_b = demo['src'], demo['dst']
        self.cmb_compare['a'].set(_display(self.key_a))
        self.cmb_compare['b'].set(_display(self.key_b))
        args_a, args_b, _ = dr.demo_args(self.key_a, self.key_b, 0.0)
        self.args = {'a': args_a, 'b': args_b}
        self.demo_range = dr.demo_range(self.key_a, self.key_b)
        self._build_params()
        src = dr.NODES[self.key_a]['label']
        dst = dr.NODES[self.key_b]['label']
        self.demo_info.config(
            text=f'{src} → {dst} · {demo["condition"]}\n'
                 f'{demo["start"]} → {demo["end"]}；{demo["note"]}',
            foreground='#333333')
        self.tr.enable(True)
        self.tabs.select(self.cmp)
        self._seek_demo()

    def _set_demo_progress(self, progress):
        self._demo_sync = True
        try:
            self.tr.set_progress(float(progress) * 100.0)
        finally:
            self._demo_sync = False

    def _demo_snapshot(self):
        try:
            n = int(self.ent_n.get())
        except ValueError:
            n = 500
        if not 20 <= n <= 5000:
            n = 500
        return dict(src=self.demo['src'], dst=self.demo['dst'], n=n,
                    show_cdf=self.show_cdf.get(), x_range=self.demo_range)

    def _seek_demo(self):
        if self.demo is None:
            return
        self._stop_demo()
        self._demo_snap = self._demo_snapshot()
        snapshot = self._demo_snap
        progress = self.demo_progress
        self._seek_gen += 1
        gen = self._seek_gen
        self.tr.set_busy(True)
        async_call(self.root,
                   lambda: self._compute_demo(snapshot, progress),
                   lambda frame: self._paint_demo(gen, frame))

    @staticmethod
    def _compute_demo(snapshot, progress):
        try:
            return dr.demo_frame(snapshot['src'], snapshot['dst'], progress,
                                 n=snapshot['n'],
                                 show_cdf=snapshot['show_cdf'],
                                 x_range=snapshot['x_range'])
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def _paint_demo(self, gen, frame):
        if gen != self._seek_gen:
            return
        self.tr.set_busy(False)
        self._apply_demo_frame(frame)
        self._paint_compare(gen, frame)

    def _apply_demo_frame(self, frame):
        if 'error' in frame:
            self.demo_value.config(text=frame['error'], foreground='#b00020')
            return
        self.demo_progress = float(frame['progress'])
        self._set_demo_progress(self.demo_progress)
        self.args = {'a': dict(frame['args_a']), 'b': dict(frame['args_b'])}
        for name, value in frame['args_a'].items():
            ent = self.rows['a'].get(name)
            if ent is not None:
                ent.delete(0, tk.END)
                ent.insert(0, f'{value:g}')
        self.demo_value.config(
            text=f'{self.demo["parameter"]} = {frame["demo_text"]}',
            foreground='#1f77b4')

    def _on_demo_progress(self, value):
        if self._demo_sync or self.demo is None:
            return
        self._stop_demo()
        self.demo_progress = float(value) / 100.0
        self._seek_demo()

    def _step_demo_ui(self, direction):
        if self.demo is None:
            return
        self._stop_demo()
        self.demo_progress = min(1.0, max(0.0,
                                         self.demo_progress + direction / 120.0))
        self._seek_demo()

    def _reset_demo(self):
        if self.demo is None:
            return
        self.demo_progress = 0.0
        self._seek_demo()

    def _toggle_demo(self):
        if self.demo is None:
            return
        if self.demo_playing:
            self._stop_demo()
            return
        self.start()

    def _toggle_demo_reverse(self):
        if self.demo is None:
            return
        if self.demo_playing:
            self._stop_demo()
            return
        self.start(reverse=True)

    def start(self, reverse=False):
        if self.demo is None or self.demo_playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.demo_progress <= 0.0:
            self.demo_progress = 1.0
        elif not reverse and self.demo_progress >= 1.0:
            self.demo_progress = 0.0
        self._demo_snap = self._demo_snapshot()
        self._demo_worker_progress = self.demo_progress
        self._demo_worker_done = False
        self._seek_gen += 1
        self.demo_playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def _step_demo(self):
        if self._demo_snap is None or self._demo_worker_done:
            return None
        progress = self._demo_worker_progress
        frame = self._compute_demo(self._demo_snap, progress)
        done = (progress <= 1e-12 if self._direction < 0
                else progress >= 1.0 - 1e-12)
        self._demo_worker_progress = min(1.0, max(
            0.0, progress + self._direction / 120.0))
        self._demo_worker_done = done
        return dict(frame=frame, progress=progress, done=done)

    def _apply_demo(self, result):
        if result is None:
            self._stop_demo()
            return
        self._apply_demo_frame(result['frame'])
        self._paint_compare(self._seek_gen, result['frame'])
        if result['done'] or 'error' in result['frame']:
            if result['done']:
                endpoint = 0.0 if self._direction < 0 else 1.0
                self.demo_progress = endpoint
                self._set_demo_progress(endpoint)
            self._stop_demo()

    @staticmethod
    def _compute(request):
        try:
            return dr.comparison_data(**request)
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def _paint_compare(self, gen, frame):
        if gen != self._seek_gen:
            return
        ax, cax = self.ax_cmp, self.ax_cdf
        ax.clear()
        cax.clear()
        if 'error' in frame:
            ax.text(0.5, 0.5, frame['error'], transform=ax.transAxes,
                    ha='center', va='center', color='#b00020', fontsize=9,
                    wrap=True)
            ax.set_axis_off()
            self.canvas.draw_idle()
            return
        ax.set_axis_on()
        cax.set_axis_on()
        for key, x, y, color, discrete in (
                (self.key_a, frame['xa'], frame['ya'], COLOR_A, frame['discrete_a']),
                (self.key_b, frame['xb'], frame['yb'], COLOR_B, frame['discrete_b'])):
            label = dr.NODES[key]['label']
            curve_label = label + (' PMF' if discrete else ' PDF')
            if discrete:
                ax.vlines(x, 0, y, color=color, lw=1.6, label=curve_label)
                ax.plot(x, y, 'o', color=color, ms=2.5)
            else:
                ax.plot(x, y, color=color, lw=1.8, label=curve_label)
        handles, labels = ax.get_legend_handles_labels()
        if frame['show_cdf']:
            cax.plot(frame['xa'], frame['cdf_a'], color=COLOR_A, ls='--', lw=1.1,
                     alpha=0.85, label='A CDF')
            cax.plot(frame['xb'], frame['cdf_b'], color=COLOR_B, ls='--', lw=1.1,
                     alpha=0.85, label='B CDF')
            cax.set_ylim(0, 1)
            cax.set_ylabel('CDF', fontsize=9)
            h2, l2 = cax.get_legend_handles_labels()
            handles, labels = handles + h2, labels + l2
        ax.set_xlim(frame['xlo'], frame['xhi'])
        ax.set_ylim(0, max(frame['ymax'], 1e-12) * 1.12)
        ax.set_xlabel('x', fontsize=9)
        ax.set_ylabel('Probability', fontsize=9)
        ax.set_title(f'{dr.NODES[self.key_a]["label"]} vs '
                     f'{dr.NODES[self.key_b]["label"]}', fontsize=11)
        ax.legend(handles, labels, fontsize=8, loc='upper right')
        ax.grid(True, alpha=0.2)
        self.canvas.draw_idle()

    def _on_close(self):
        self._stop_demo()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
