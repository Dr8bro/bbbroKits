# -*- coding: utf-8 -*-
"""sortTraceGUI — 六种排序算法的柱状图逐步演示界面。"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import sortTraceCore as st
import sortTraceDict as cfg
from uiKit import (PlotPane, Transport, StepThread, HelpButton, InfoBox,
                   async_call, apply_theme)

from matplotlib.patches import Patch

COLOR_IDLE = '#94a3b8'
COLOR_ACTIVE = '#f59e0b'
COLOR_WRITE = '#ef4444'
COLOR_SORTED = '#22c55e'
COLOR_EDGE = '#475569'


def _algorithm_labels():
    return tuple(f'{item.key} — {item.label}' for item in cfg.ALGORITHMS)


def _format_number(value):
    value = float(value)
    if value.is_integer():
        return str(int(value))
    return f'{value:.4g}'


def _format_indices(indices):
    """把连续定位区压缩为 [a, b]，避免 80 个下标挤爆状态面板。"""
    if not indices:
        return '—'
    groups = []
    start = previous = indices[0]
    for index in indices[1:]:
        if index == previous + 1:
            previous = index
            continue
        groups.append((start, previous))
        start = previous = index
    groups.append((start, previous))
    parts = [str(a) if a == b else f'{a}–{b}' for a, b in groups[:10]]
    if len(groups) > 10:
        parts.append('…')
    return ', '.join(parts)


class SortTraceApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1180x780')
        root.minsize(980, 650)
        self.run = None
        self.position = 0
        self.playing = False
        self._pending = False
        self._generation = 0
        self._bars = None
        self._labels = []
        self._algorithm = st.available_algorithms()[0]
        apply_theme(root)
        self._build_ui()
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0 / self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            on_busy=self.tr.set_busy)
        root.bind('<space>', self._toggle_play)
        root.bind('<Left>', lambda _e: self.step_backward())
        root.bind('<Right>', lambda _e: self.step_forward())
        root.bind('<Home>', lambda _e: self.reset())
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        self._generate('random')
        root.update_idletasks()

    def _build_ui(self):
        right = ttk.Frame(self.root, width=326, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        panel = ttk.Frame(right)
        panel.pack(fill=tk.BOTH, expand=True)

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(8.2, 6.15))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = None
        self.fig.patch.set_facecolor('#f8fafc')

        text = cfg.TEXT
        box = ttk.LabelFrame(panel, text=text['settings'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(head, text=cfg.TEXT['algorithm_array']).pack(side=tk.LEFT)
        HelpButton(
            head,
            cfg.TEXT['window'],
            title=cfg.TEXT['help_title']).pack(side=tk.RIGHT)
        form = ttk.Frame(box)
        form.pack(fill=tk.X)
        ttk.Label(form, text=text['algorithm']).grid(row=0, column=0, sticky='w', pady=3)
        self.cmb_algorithm = ttk.Combobox(
            form, state='readonly', values=_algorithm_labels(), width=25)
        self.cmb_algorithm.current(0)
        self.cmb_algorithm.grid(row=0, column=1, sticky='ew', padx=(6, 0), pady=3)
        self.cmb_algorithm.bind('<<ComboboxSelected>>', self._on_algorithm_changed)
        ttk.Label(form, text=text['size']).grid(row=1, column=0, sticky='w', pady=3)
        self.var_size = tk.IntVar(value=text['default_size'])
        self.spin_size = ttk.Spinbox(
            form, from_=st.MIN_SIZE, to=st.MAX_SIZE, width=8,
            textvariable=self.var_size, command=lambda: self._generate('random'))
        self.spin_size.grid(row=1, column=1, sticky='w', padx=(6, 0), pady=3)
        self.spin_size.bind('<Return>', lambda _e: self._generate('random'))
        form.columnconfigure(1, weight=1)

        array_box = ttk.LabelFrame(panel, text=text['array'], padding=8)
        array_box.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(array_box, text=text['array_hint']).pack(anchor='w')
        self.var_values = tk.StringVar()
        self.entry_values = ttk.Entry(array_box, textvariable=self.var_values, width=30)
        self.entry_values.pack(fill=tk.X, pady=(4, 5))
        self.entry_values.bind('<Return>', self._apply)
        row = ttk.Frame(array_box)
        row.pack(fill=tk.X)
        ttk.Button(row, text=text['random'], command=lambda: self._generate('random')).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ttk.Button(row, text=text['reverse'], command=lambda: self._generate('reverse')).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        ttk.Button(row, text=text['apply'], command=self._apply).pack(
            side=tk.LEFT, fill=tk.X, expand=True)

        # 轨迹总步数只由 build_run() 决定；端点仅定义可回放的子区间。
        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset,
                            speed_to=120, speed_default=45,
                            speed_label=cfg.TEXT['speed_label'],
                            on_range=self._on_range)
        self.tr.pack(fill=tk.X, pady=(0, 6))
        self.tr.prog.configure(command=self._on_slide)
        self.tr.enable(False)
        self.info = InfoBox(panel, text['info_title'], wrap=294)
        self.info.pack(fill=tk.X)
        self.info.set(text['building'])

    def _selected_key(self):
        index = self.cmb_algorithm.current()
        return st.available_algorithms()[max(0, index)]

    def _parse_values(self):
        text = self.var_values.get().strip()
        if not text:
            raise ValueError(cfg.TEXT['errors']['values_empty'])
        tokens = text.replace('，', ',').split(',')
        if any(not token.strip() for token in tokens):
            raise ValueError(cfg.TEXT['errors']['values_gap'])
        try:
            values = [float(token.strip()) for token in tokens]
        except ValueError as exc:
            raise ValueError(cfg.TEXT['errors']['values_invalid']) from exc
        # 复用核心验证，确保 UI 与 API 的长度、有限值规则完全一致。
        return st._validate_values(values)

    def _collect(self):
        values = self._parse_values()
        return values, self._selected_key()

    def _generate(self, kind):
        try:
            size = int(self.var_size.get())
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'],
                                 cfg.TEXT['errors']['size_integer'], parent=self.root)
            return
        if not st.MIN_SIZE <= size <= st.MAX_SIZE:
            messagebox.showerror(
                cfg.TEXT['errors']['title'],
                cfg.TEXT['errors']['size_range'].format(low=st.MIN_SIZE, high=st.MAX_SIZE),
                parent=self.root)
            return
        if kind == 'reverse':
            values = np.arange(size, 0, -1, dtype=float)
        else:
            rng = np.random.default_rng()
            values = rng.integers(-30, 31, size=size).astype(float)
        self.var_values.set(', '.join(_format_number(v) for v in values))
        self._start_build(values, self._selected_key())

    def _apply(self, _event=None):
        try:
            values, key = self._collect()
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'], str(exc), parent=self.root)
            return
        self.var_size.set(len(values))
        self._start_build(values, key)

    def _on_algorithm_changed(self, _event=None):
        self._apply()

    @staticmethod
    def _compute(values, key):
        try:
            return ('ok', st.build_run(values, key))
        except Exception as exc:
            return ('error', str(exc))

    def _start_build(self, values, key):
        self.pause()
        self._generation += 1
        token = self._generation
        self._pending = True
        self._algorithm = key
        self.tr.enable(False)
        self.tr.set_busy(True)
        self.info.set(cfg.TEXT['building'])
        async_call(self.root, lambda: self._compute(values, key),
                   lambda result: self._build_done(token, result))

    def _build_done(self, token, result):
        if token != self._generation:
            return
        self._pending = False
        self.tr.set_busy(False)
        if result[0] == 'error':
            self.tr.enable(self.run is not None)
            self.info.set(cfg.TEXT['failed'])
            messagebox.showerror(cfg.TEXT['errors']['build'], result[1], parent=self.root)
            return
        self.run = result[1]
        self.position = 0
        self.tr.set_range(0, self.run.total_steps)
        self.tr.set_progress(0)
        self.tr.enable(True)
        self._paint(st.frame(self.run, 0))

    def _ensure_plot(self, snapshot):
        n = len(snapshot.values)
        if self.ax is not None and self._bars is not None and len(self._bars) == n:
            return
        # 仅在数组长度变化时重建坐标轴；逐帧播放始终复用柱体和文字 artists。
        self.fig.clear()
        self.ax = self.fig.add_subplot(111)
        ax = self.ax
        ax.set_facecolor('#ffffff')
        self.fig.patch.set_facecolor('#f8fafc')
        x = np.arange(n)
        self._bars = ax.bar(x, snapshot.values, width=.72,
                            color=COLOR_IDLE, edgecolor=COLOR_EDGE,
                            linewidth=.55, zorder=3)
        self._labels = []
        if n <= 24:
            values = snapshot.values
            low = min(0.0, float(np.min(values)))
            high = max(0.0, float(np.max(values)))
            span = max(high - low, 1.0)
            pad = span * .035
            for i, value in enumerate(values):
                y = value + pad if value >= 0 else value - pad
                va = 'bottom' if value >= 0 else 'top'
                self._labels.append(ax.text(
                    i, y, _format_number(value), ha='center', va=va,
                    fontsize=7.5, color='#334155', zorder=5))
        ax.set_xlim(-.75, n - .25)
        low = min(0.0, float(np.min(snapshot.values)))
        high = max(0.0, float(np.max(snapshot.values)))
        span = max(high - low, 1.0)
        margin = max(span * .18, 1.0)
        ax.set_ylim(low - margin, high + margin)
        ax.set_xticks(x)
        ax.set_xlabel('Array index', fontsize=9)
        ax.set_ylabel('Element value', fontsize=9)
        ax.grid(True, axis='y', color='#e2e8f0', linewidth=.7, alpha=.9)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=8)
        for spine in ('top', 'right'):
            ax.spines[spine].set_visible(False)
        for spine in ('left', 'bottom'):
            ax.spines[spine].set_color('#cbd5e1')
        ax.legend(handles=[
            Patch(facecolor=COLOR_IDLE, label=cfg.TEXT['legend'][0]),
            Patch(facecolor=COLOR_ACTIVE, label=cfg.TEXT['legend'][1]),
            Patch(facecolor=COLOR_WRITE, label=cfg.TEXT['legend'][2]),
            Patch(facecolor=COLOR_SORTED, label=cfg.TEXT['legend'][3]),
        ], loc='upper right', ncol=2, fontsize=7.5, frameon=True,
            facecolor='white', edgecolor='#e2e8f0', framealpha=.95)

    def _paint(self, snapshot):
        self._ensure_plot(snapshot)
        active = set(snapshot.active_indices)
        sorted_indices = set(snapshot.sorted_indices)
        values = snapshot.values
        low = min(0.0, float(np.min(values)))
        high = max(0.0, float(np.max(values)))
        span = max(high - low, 1.0)
        pad = span * .035
        for i, bar in enumerate(self._bars):
            if i in active:
                color = COLOR_ACTIVE if snapshot.operation_kind == 'compare' else COLOR_WRITE
            elif i in sorted_indices:
                color = COLOR_SORTED
            else:
                color = COLOR_IDLE
            bar.set_height(float(values[i]))
            bar.set_facecolor(color)
            if i < len(self._labels):
                value = float(values[i])
                y = value + pad if value >= 0 else value - pad
                self._labels[i].set_position((i, y))
                self._labels[i].set_text(_format_number(value))
                self._labels[i].set_va('bottom' if value >= 0 else 'top')
        info = cfg.ALGORITHM_BY_KEY[snapshot.algorithm]
        self.ax.set_title(
            f'{info.key.capitalize()} sort   Step {snapshot.index} / '
            f'{snapshot.total_steps}',
            fontsize=11, color='#0f172a', pad=10)
        active_text = ', '.join(str(i) for i in snapshot.active_indices) or '—'
        sorted_text = _format_indices(snapshot.sorted_indices)
        labels = cfg.TEXT['status_labels']
        self.info.set(
            f'{labels[0]}：{info.label}\n'
            f'{labels[1]}：{snapshot.index} / {snapshot.total_steps}\n'
            f'{labels[2]}：{snapshot.comparisons}    {labels[3]}：{snapshot.writes}\n'
            f'{labels[4]}：{active_text}\n'
            f'{labels[5]}：{sorted_text}\n'
            f'{labels[6]}：{snapshot.operation}')
        self.canvas.draw_idle()

    def _show_index(self, index):
        if self.run is None or self._pending:
            return
        low = int(float(self.tr.prog.cget('from')))
        high = int(float(self.tr.prog.cget('to')))
        index = min(high, max(low, int(index)))
        self.position = index
        self.tr.set_progress(index)
        self._paint(st.frame(self.run, index))

    def _on_range(self, lo, hi):
        if self.run is None or self._pending:
            self.tr.set_range(0, self.run.total_steps if self.run else 0)
            return
        self.pause()
        low = max(0, min(self.run.total_steps - 1, int(round(lo))))
        high = max(low + 1, min(self.run.total_steps, int(round(hi))))
        self.tr.set_range(low, high)
        self._show_index(min(max(self.position, low), high))

    def start(self, reverse=False):
        if self.playing or self.run is None or self._pending:
            return
        low = int(float(self.tr.prog.cget('from')))
        high = int(float(self.tr.prog.cget('to')))
        self._direction = -1 if reverse else 1
        if reverse and self.position <= low:
            self._show_index(high)
        elif not reverse and self.position >= high:
            self._show_index(low)
        self._play_index = self.position
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        if self.run is None:
            return None
        # StepThread 的 UI 泵只保留队列中的最新结果。终态后若再返回 None，
        # 它可能在同一泵中覆盖终态帧，导致播放停在倒数第二帧。
        # 因而重复返回终态帧，由 _step_apply 看到 total_steps 时负责停止。
        low = int(float(self.tr.prog.cget('from')))
        high = int(float(self.tr.prog.cget('to')))
        if self._direction > 0 and self._play_index >= high:
            return ('ok', st.frame(self.run, high))
        if self._direction < 0 and self._play_index <= low:
            return ('ok', st.frame(self.run, low))
        self._play_index += self._direction
        try:
            return ('ok', st.frame(self.run, self._play_index))
        except Exception as exc:
            return ('error', str(exc))

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        if result[0] == 'error':
            self.pause()
            messagebox.showerror(cfg.TEXT['errors']['play'], result[1], parent=self.root)
            return
        self.position = result[1].index
        self.tr.set_progress(self.position)
        self._paint(result[1])
        low = int(float(self.tr.prog.cget('from')))
        high = int(float(self.tr.prog.cget('to')))
        if self.position >= high or self.position <= low:
            self.pause()

    def _advance(self, delta):
        self.pause()
        if self.run is not None:
            self._show_index(self.position + delta)

    def step_forward(self):
        self._advance(1)

    def step_backward(self):
        self._advance(-1)

    def reset(self):
        self.pause()
        self._show_index(0)

    def _on_slide(self, value):
        index = int(round(float(value)))
        if self.run is not None and index != self.position:
            self.pause()
            self._show_index(index)

    def _toggle_play(self, _event=None):
        self.pause() if self.playing else self.start()

    def _toggle_play_reverse(self, _event=None):
        self.pause() if self.playing else self.start(reverse=True)

    def _on_close(self):
        self._generation += 1
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    SortTraceApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
