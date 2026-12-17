# -*- coding: utf-8 -*-
"""optTraceView — 优化目标与算法迭代的常驻 artist 动态演示。"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import optTrace as ot
from uiKit import (HelpButton, InfoBox, PlotPane, StepThread, Transport,
                   async_call, apply_theme, COLOR_BG)

from matplotlib.colors import Normalize

UI_MAX_ITER = 600
UI_MAX_POPULATION = 96
MODE_LABELS = {'surface': '3D 曲面（仅 2D）', 'contour': '2D 等高线',
               'projection': '坐标投影（高维默认）'}
COLOR_POP = '#1976d2'
COLOR_BEST = '#d62728'
COLOR_TRAJ = '#ff7f0e'
COLOR_OPT = '#2ca02c'


class OptTraceApp:
    def __init__(self, root):
        self.root = root
        root.title('optTrace — 优化算法动态演示')
        root.geometry('1360x920')
        root.minsize(1180, 760)
        root.configure(bg=COLOR_BG)
        self.run = None
        self.index = 0
        self.playing = False
        self._generation = 0
        self._run_token = 0
        self._plot_kind = None
        self._pop_artist = None
        self._best_artist = None
        self._trajectory_artist = None
        self._config_widgets = []
        self._building = False
        apply_theme(root)
        self._build_ui()
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0 / self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            pump_ms=12, on_busy=self.tr.set_busy)
        self._refresh_algorithm_status()
        self._on_objective_changed()
        root.bind('<space>', self._toggle_play)
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        root.update_idletasks()
        self._start_run()

    def _build_ui(self):
        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 4), pady=8)
        pane = PlotPane(host, figsize=(9.0, 7.25))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = None

        panel = ttk.Frame(self.root, width=402, padding=(4, 8, 10, 8))
        panel.pack(side=tk.RIGHT, fill=tk.Y)
        panel.pack_propagate(False)

        box = ttk.LabelFrame(panel, text=' 运行配置 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        form = ttk.Frame(box)
        form.pack(fill=tk.X)
        self.var_category = tk.StringVar(value='群体智能')
        self.var_algorithm = tk.StringVar(value='pso')
        self.var_objective = tk.StringVar(value='sphere')
        self.var_dim = tk.IntVar(value=2)
        self.var_lo = tk.StringVar(value='-5')
        self.var_hi = tk.StringVar(value='5')
        self.var_seed = tk.IntVar(value=7)
        self.var_iter = tk.IntVar(value=140)
        self.var_population = tk.IntVar(value=24)
        self.cmb_category = ttk.Combobox(
            form, textvariable=self.var_category,
            values=[c.name for c in ot.CATEGORIES],
            state='readonly', width=20)
        self.cmb_algorithm = ttk.Combobox(
            form, textvariable=self.var_algorithm, values=[],
            state='readonly', width=20)
        self.cmb_objective = ttk.Combobox(
            form, textvariable=self.var_objective, values=list(ot.OBJECTIVES),
            state='readonly', width=20)
        self._combo_row(form, 0, '分类:', self.cmb_category, self._on_category_changed)
        self._combo_row(form, 1, '算法:', self.cmb_algorithm, self._on_algorithm_changed)
        self._combo_row(form, 2, '目标:', self.cmb_objective, self._on_objective_changed)
        self.spin_dim = self._spin_row(form, 3, '维数:', self.var_dim, 2, ot.MAX_DIM,
                                       self._on_dimension_changed)
        self.entry_lo = self._entry_row(form, 4, '统一下界:', self.var_lo)
        self.entry_hi = self._entry_row(form, 5, '统一上界:', self.var_hi)
        self.spin_seed = self._spin_row(form, 6, '随机种子:', self.var_seed,
                                        0, 2 ** 32 - 1)
        self.spin_iter = self._spin_row(form, 7, '最大迭代:', self.var_iter,
                                        1, 100000, self._iter_capped)
        self.spin_population = self._spin_row(form, 8, '种群规模:', self.var_population,
                                              4, 10000)
        form.columnconfigure(1, weight=1)
        self._config_widgets.extend([
            self.cmb_category, self.cmb_algorithm, self.cmb_objective, self.spin_dim,
            self.entry_lo, self.entry_hi, self.spin_seed,
            self.spin_iter, self.spin_population])
        self.btn_run = ttk.Button(box, text='运行 / 重新生成帧', command=self._start_run)
        self.btn_run.pack(fill=tk.X, pady=(6, 0))

        display = ttk.LabelFrame(panel, text=' 显示与投影 ', padding=8)
        display.pack(fill=tk.X, pady=(0, 6))
        head = ttk.Frame(display)
        head.pack(fill=tk.X)
        ttk.Label(head, text='静态背景只在配置或重新运行时重建').pack(side=tk.LEFT)
        HelpButton(head, '二维目标显示静态 3D 曲面或等高线；高维目标默认使用'
                    '两坐标切片投影，并在状态区显示完整坐标。切换投影轴只重建一次背景，'
                    '播放与 seek 不再重建图形。', title='渲染策略').pack(side=tk.RIGHT)
        row = ttk.Frame(display)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text='模式:').pack(side=tk.LEFT)
        self.var_mode = tk.StringVar(value='surface')
        self.cmb_mode = ttk.Combobox(row, textvariable=self.var_mode,
                                     values=list(MODE_LABELS), state='readonly', width=18)
        self.cmb_mode.pack(side=tk.LEFT, padx=(5, 0), fill=tk.X, expand=True)
        self.cmb_mode.bind('<<ComboboxSelected>>', self._on_mode_changed)
        self._config_widgets.append(self.cmb_mode)
        pair = ttk.Frame(display)
        pair.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(pair, text='投影 X:').pack(side=tk.LEFT)
        self.var_xaxis = tk.StringVar(value='0')
        self.cmb_xaxis = ttk.Combobox(pair, textvariable=self.var_xaxis,
                                      values=['x1'], state='readonly', width=6)
        self.cmb_xaxis.pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(pair, text='Y:').pack(side=tk.LEFT)
        self.var_yaxis = tk.StringVar(value='1')
        self.cmb_yaxis = ttk.Combobox(pair, textvariable=self.var_yaxis,
                                      values=['x2'], state='readonly', width=6)
        self.cmb_yaxis.pack(side=tk.LEFT, padx=(4, 0))
        self.cmb_xaxis.bind('<<ComboboxSelected>>', self._on_pair_changed)
        self.cmb_yaxis.bind('<<ComboboxSelected>>', self._on_pair_changed)
        self._config_widgets.extend([self.cmb_xaxis, self.cmb_yaxis])
        self.var_scatter3d = tk.BooleanVar(value=False)
        self.chk_scatter3d = ttk.Checkbutton(
            display, text='实验性 3D 散点兜底（仅显式开启）',
            variable=self.var_scatter3d, command=self._on_scatter_changed)
        self.chk_scatter3d.pack(anchor='w', pady=(4, 0))
        self._config_widgets.append(self.chk_scatter3d)

        self.tr = Transport(
            panel, on_back=self.step_backward, on_play=self._toggle_play,
            on_play_reverse=self._toggle_play_reverse,
            on_fwd=self.step_forward, on_reset=self.reset,
            prog_to=1, speed_to=60, speed_default=30, speed_label='速度(帧/秒):')
        self.tr.pack(fill=tk.X, pady=(0, 6))
        self.tr.prog.configure(command=self._on_seek)
        self.tr.enable(False)
        self.info = InfoBox(panel, ' 当前迭代状态 ', wrap=374)
        self.info.pack(fill=tk.X, pady=(0, 6))
        self.info.set('正在生成初始演示…')
        self.env = InfoBox(panel, ' 环境与提示 ', wrap=374)
        self.env.pack(fill=tk.X)

    def _combo_row(self, parent, row, label, widget, command):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        widget.grid(row=row, column=1, sticky='ew', padx=(6, 0), pady=2)
        widget.bind('<<ComboboxSelected>>', lambda _e: command())

    def _spin_row(self, parent, row, label, variable, low, high, command=None):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        widget = ttk.Spinbox(parent, from_=low, to=high, textvariable=variable,
                             width=12, command=command)
        widget.grid(row=row, column=1, sticky='ew', padx=(6, 0), pady=2)
        widget.bind('<Return>', lambda _e: command() if command else None)
        return widget

    @staticmethod
    def _entry_row(parent, row, label, variable):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        widget = ttk.Entry(parent, textvariable=variable, width=14)
        widget.grid(row=row, column=1, sticky='ew', padx=(6, 0), pady=2)
        return widget

    def _category_key(self):
        value = self.var_category.get()
        if value in ot.CATEGORY_BY_KEY:
            return value
        return next(c.key for c in ot.CATEGORIES if c.name == value)

    def _refresh_algorithm_status(self):
        available = {a.key for a in ot.available_algorithms()}
        self._algorithm_labels = {
            a.key: a.name + ('' if a.key in available else '（不可用）')
            for a in ot.ALGORITHMS}
        category = self._category_key()
        algorithms = ot.algorithms_in_category(category)
        self.cmb_algorithm['values'] = [
            f'{self._algorithm_labels[a.key]} | {a.key}' for a in algorithms]
        if self.var_algorithm.get() not in {a.key for a in algorithms}:
            self.var_algorithm.set(next((a.key for a in algorithms if a.key in available),
                                        algorithms[0].key))
        selected = self.var_algorithm.get()
        self.cmb_algorithm.set(f'{self._algorithm_labels[selected]} | {selected}')
        scipy_text = ('SciPy 已检测到：7 种约束非线性优化器可用。'
                      if ot.scipy_available() else
                      'SciPy 未检测到：10 种 NumPy 算法仍可完整运行。')
        cap_text = (f'UI 上限：{UI_MAX_ITER} 迭代 / {UI_MAX_POPULATION} 种群；'
                    '核心上限：5000 / 256。')
        category_info = ot.CATEGORY_BY_KEY[category]
        algorithm_info = ot.ALGORITHM_BY_KEY[selected]
        self.env.set(
            f'{category_info.name}：{category_info.description}\n'
            f'{algorithm_info.name}：{algorithm_info.description}\n'
            + scipy_text + '\n' + cap_text
            + '\n蓝=种群，红=最好点，橙=历史最好轨迹，绿=已知最优。')

    def _on_category_changed(self):
        if self._building:
            return
        category = self._category_key()
        self._refresh_algorithm_status()

    def _on_algorithm_changed(self):
        if self._building:
            return
        selected = self.cmb_algorithm.get().rsplit(' | ', 1)[-1]
        self.var_algorithm.set(selected)
        if selected not in {a.key for a in ot.available_algorithms()}:
            messagebox.showinfo('算法不可用', f'{selected} 需要可选依赖 SciPy。', parent=self.root)
            category = self._category_key()
            available = ot.available_algorithms(category)
            algorithms = ot.algorithms_in_category(category)
            self.var_algorithm.set((available or algorithms)[0].key)
        self._refresh_algorithm_status()

    def _on_objective_changed(self):
        if self._building:
            return
        key = self.var_objective.get()
        spec = ot.OBJECTIVES[key]
        self.var_dim.set(spec.dim)
        self.var_lo.set(f'{spec.bounds[0]:g}')
        self.var_hi.set(f'{spec.bounds[1]:g}')
        self._refresh_pair_values()
        if spec.dim > 2:
            self.var_mode.set('projection')
        elif self.var_mode.get() not in MODE_LABELS:
            self.var_mode.set('surface')

    def _on_dimension_changed(self):
        if self._building:
            return
        self._refresh_pair_values()
        if self.var_dim.get() > 2:
            self.var_mode.set('projection')

    @staticmethod
    def _axis_index(value):
        text = str(value).strip()
        return int(text[1:] if text.startswith('x') else text) - (1 if text.startswith('x') else 0)

    def _refresh_pair_values(self):
        dim = max(2, int(self.var_dim.get()))
        values = [f'x{i + 1}' for i in range(dim)]
        self.cmb_xaxis['values'] = values
        self.cmb_yaxis['values'] = values
        x = self._axis_index(self.var_xaxis.get()) % dim
        y = self._axis_index(self.var_yaxis.get()) % dim
        if x == y:
            y = (x + 1) % dim
        self.var_xaxis.set(x)
        self.var_yaxis.set(y)
        self.cmb_xaxis.set(f'x{x + 1}')
        self.cmb_yaxis.set(f'x{y + 1}')

    def _iter_capped(self):
        value = int(self.var_iter.get())
        if value > UI_MAX_ITER:
            self.var_iter.set(UI_MAX_ITER)
            self.info.set(f'最大迭代数已限制为 {UI_MAX_ITER}，以保持界面响应。\n'
                          '核心 API 单独最多支持 5000 次。')

    def _collect_config(self):
        algorithm = self.var_algorithm.get().rsplit(' | ', 1)[-1]
        objective = self.var_objective.get()
        dim = int(self.var_dim.get())
        lo = float(self.var_lo.get())
        hi = float(self.var_hi.get())
        seed = int(self.var_seed.get())
        max_iter = min(int(self.var_iter.get()), UI_MAX_ITER)
        population = min(int(self.var_population.get()), UI_MAX_POPULATION)
        self.var_iter.set(max_iter)
        self.var_population.set(population)
        spec = ot.objective_spec(objective, dim=dim, bounds=(lo, hi))
        if spec.dim > 2:
            self.var_mode.set('projection')
        if self.var_scatter3d.get() and spec.dim < 3:
            self.var_scatter3d.set(False)
        elif self.var_scatter3d.get():
            self.var_mode.set('projection')
        x = self._axis_index(self.var_xaxis.get()) % spec.dim
        y = self._axis_index(self.var_yaxis.get()) % spec.dim
        if x == y:
            y = (x + 1) % spec.dim
        return dict(spec=spec, algorithm=algorithm, seed=seed, max_iter=max_iter,
                    population=population, mode=self.var_mode.get(), xaxis=x,
                    yaxis=y, scatter3d=self.var_scatter3d.get())

    @staticmethod
    def _compute_run(config):
        return ot.build_run(config['spec'], config['algorithm'], seed=config['seed'],
                            max_iter=config['max_iter'], population=config['population'])

    def _set_config_enabled(self, enabled):
        for widget in self._config_widgets:
            try:
                if isinstance(widget, ttk.Combobox):
                    widget.configure(state='readonly' if enabled else 'disabled')
                elif isinstance(widget, (ttk.Entry, ttk.Spinbox)):
                    widget.configure(state='normal' if enabled else 'disabled')
                else:
                    widget.state(['!disabled'] if enabled else ['disabled'])
            except tk.TclError:
                pass
        self.btn_run.state(['!disabled'] if enabled else ['disabled'])

    def _start_run(self):
        self.pause()
        try:
            config = self._collect_config()
        except (ValueError, TypeError) as exc:
            messagebox.showerror('配置错误', str(exc), parent=self.root)
            return
        self._generation += 1
        token = self._generation
        self._set_config_enabled(False)
        self.tr.enable(False)
        self.tr.set_busy(True)
        self.info.set(f'工作线程正在预计算 {config["algorithm"]} 的帧…')
        async_call(self.root, lambda: self._safe_compute(config),
                   lambda result: self._run_done(token, config, result))

    @staticmethod
    def _safe_compute(config):
        try:
            return OptTraceApp._compute_run(config)
        except Exception as exc:
            return {'error': f'{type(exc).__name__}: {exc}'}

    def _run_done(self, token, config, result):
        if token != self._generation:
            return
        self.tr.set_busy(False)
        self._set_config_enabled(True)
        if isinstance(result, dict) and 'error' in result:
            self.info.set('运行失败：' + result['error'])
            self.tr.enable(self.run is not None)
            messagebox.showerror('运行失败', result['error'], parent=self.root)
            return
        self.run = result
        self._run_token += 1
        self.index = 0
        self._config = config
        self._refresh_pair_values()
        self.tr.set_range(0, max(0, len(result.frames) - 1))
        self.tr.set_progress(0)
        self.tr.enable(True)
        self._rebuild_plot()
        self._show_frame(0)

    def _slice_fixed(self, spec, xaxis, yaxis):
        lo, hi = spec.bounds
        fixed = np.asarray(spec.optimum, dtype=float).copy()
        for axis in range(spec.dim):
            if axis not in (xaxis, yaxis) and not lo <= fixed[axis] <= hi:
                fixed[axis] = (lo + hi) / 2.0
        return fixed

    def _background_arrays(self):
        spec = self.run.objective
        config = self._config
        xaxis, yaxis = config['xaxis'], config['yaxis']
        lo, hi = spec.bounds
        xs = np.linspace(lo, hi, 90)
        ys = np.linspace(lo, hi, 90)
        xx, yy = np.meshgrid(xs, ys)
        if spec.dim == 2:
            points = np.stack((xx, yy), axis=-1)
        else:
            fixed = self._slice_fixed(spec, xaxis, yaxis)
            points = np.broadcast_to(fixed, xx.shape + (spec.dim,)).copy()
            points[..., xaxis] = xx
            points[..., yaxis] = yy
        values = ot.evaluate(spec, points)
        finite = np.isfinite(values)
        if not np.any(finite):
            raise ValueError('目标函数在投影网格上没有有限值')
        low = float(np.min(values[finite]))
        high = float(np.percentile(values[finite], 99.0))
        if not high > low:
            high = low + 1.0
        norm = Normalize(vmin=low, vmax=high)
        return xx, yy, values, norm

    def _rebuild_plot(self):
        self.fig.clear()
        self.ax = None
        self._pop_artist = self._best_artist = self._trajectory_artist = None
        if self.run is None:
            self.ax = self.fig.add_subplot(111)
            self.ax.text(.5, .5, 'Run the optimization algorithm first', ha='center', va='center',
                         transform=self.ax.transAxes, color='#666666')
            self.ax.set_axis_off()
            self.canvas.draw_idle()
            return
        spec = self.run.objective
        config = self._config
        mode = config['mode']
        scatter3d = config['scatter3d'] and spec.dim >= 3
        surface = mode == 'surface' and spec.dim == 2
        if surface:
            self.ax = self.fig.add_subplot(111, projection='3d')
            self._plot_kind = 'surface'
            xx, yy, values, norm = self._background_arrays()
            self.ax.plot_surface(xx, yy, values, cmap='viridis', norm=norm,
                                 rstride=1, cstride=1, antialiased=False,
                                 shade=True, alpha=.92)
            self.ax.view_init(elev=28, azim=-58)
            self.ax.set_xlabel('x1')
            self.ax.set_ylabel('x2')
            self.ax.set_zlabel('Objective value f')
            self.ax.set_box_aspect((1, 1, .65))
            self._pop_artist = self.ax.scatter([], [], [], s=24, c=COLOR_POP,
                                               depthshade=False, label='Population')
            self._best_artist = self.ax.scatter([], [], [], s=70, c=COLOR_BEST,
                                                marker='*', depthshade=False, label='Best point')
            self._trajectory_artist, = self.ax.plot([], [], [], color=COLOR_TRAJ,
                                                    lw=1.8, label='Best-so-far trajectory')
            opt = spec.optimum
            self.ax.scatter([opt[0]], [opt[1]], [float(ot.evaluate(spec, opt))],
                            marker='x', s=70, c=COLOR_OPT, linewidths=2,
                            label='Known optimum')
        elif scatter3d:
            self.ax = self.fig.add_subplot(111, projection='3d')
            self._plot_kind = 'scatter3d'
            for axis, label in enumerate(('X projection', 'Y projection', 'Z projection')):
                getattr(self.ax, f'set_{"xyz"[axis]}label')(label)
            lo, hi = spec.bounds
            self.ax.set_xlim(lo, hi)
            self.ax.set_ylim(lo, hi)
            self.ax.set_zlim(lo, hi)
            self.ax.view_init(elev=24, azim=-55)
            self.ax.grid(True, alpha=.25)
            self._pop_artist = self.ax.scatter([], [], [], s=24, c=COLOR_POP,
                                               depthshade=False, label='Population')
            self._best_artist = self.ax.scatter([], [], [], s=70, c=COLOR_BEST,
                                                marker='*', depthshade=False, label='Best point')
            self._trajectory_artist, = self.ax.plot([], [], [], color=COLOR_TRAJ,
                                                    lw=1.8, label='Best-so-far trajectory')
            opt = spec.optimum
            self.ax.scatter([opt[0]], [opt[1]], [opt[2]], marker='x', s=70,
                            c=COLOR_OPT, linewidths=2, label='Known optimum')
        else:
            self.ax = self.fig.add_subplot(111)
            self._plot_kind = 'planar'
            xx, yy, values, norm = self._background_arrays()
            display = np.nan_to_num(np.clip(values, norm.vmin, norm.vmax),
                                    nan=norm.vmin, posinf=norm.vmax,
                                    neginf=norm.vmin)
            image = self.ax.contourf(xx, yy, display, levels=36,
                                     cmap='viridis', norm=norm)
            self.fig.colorbar(image, ax=self.ax, shrink=.86,
                              label='Objective value (upper-clipped display)')
            self.ax.contour(xx, yy, display, levels=9, colors='#263238',
                            linewidths=.35, alpha=.35)
            lo, hi = spec.bounds
            self.ax.set_xlim(lo, hi)
            self.ax.set_ylim(lo, hi)
            self.ax.grid(True, alpha=.22)
            self._pop_artist = self.ax.scatter([], [], s=24, c=COLOR_POP,
                                               edgecolors='white', linewidths=.35,
                                               label='Population', zorder=4)
            self._best_artist = self.ax.scatter([], [], s=95, c=COLOR_BEST,
                                                marker='*', edgecolors='white',
                                                linewidths=.5, label='Best point', zorder=6)
            self._trajectory_artist, = self.ax.plot([], [], color=COLOR_TRAJ,
                                                    lw=1.8, label='Best-so-far trajectory', zorder=5)
            opt = spec.optimum
            self.ax.scatter([opt[config['xaxis']]], [opt[config['yaxis']]],
                            marker='x', s=75, c=COLOR_OPT, linewidths=2,
                            label='Known optimum', zorder=7)
        info = ot.ALGORITHM_BY_KEY[self.run.algorithm]
        category = ot.CATEGORY_BY_KEY[info.category]
        title = (f'{spec.name}  |  {category.name} / {info.name}'
                 f'  |  seed={self.run.seed}')
        if self._plot_kind == 'planar':
            xaxis, yaxis = config['xaxis'], config['yaxis']
            self.ax.set_xlabel(f'x{xaxis + 1}')
            self.ax.set_ylabel(f'x{yaxis + 1}')
            if spec.dim > 2:
                fixed = self._slice_fixed(spec, xaxis, yaxis)
                omitted = [f'x{i + 1}={fixed[i]:.3g}' for i in range(spec.dim)
                           if i not in (xaxis, yaxis)]
                title += '\nProjection slice: ' + ', '.join(omitted)
        elif self._plot_kind == 'scatter3d':
            title += ('\nExperimental 3D scatter; large pseudocolor objective clouds '
                      'are not plotted')
        self.ax.set_title(title, fontsize=11)
        self.ax.legend(fontsize=8, loc='best')
        self.canvas.draw_idle()

    def _show_frame(self, index):
        if self.run is None:
            return
        self.index = max(0, min(int(index), len(self.run.frames) - 1))
        item = ot.frame(self.run, self.index)
        config = self._config
        positions = item.positions
        if self._plot_kind == 'surface':
            self._pop_artist._offsets3d = (positions[:, 0], positions[:, 1], item.values)
            self._best_artist._offsets3d = ([item.best_position[0]],
                                            [item.best_position[1]], [item.best_value])
            trajectory_values = ot.evaluate(self.run.objective, item.trajectory)
            self._trajectory_artist.set_data_3d(item.trajectory[:, 0],
                                                item.trajectory[:, 1], trajectory_values)
        elif self._plot_kind == 'scatter3d':
            self._pop_artist._offsets3d = tuple(positions[:, i] for i in range(3))
            self._best_artist._offsets3d = tuple([item.best_position[i]] for i in range(3))
            self._trajectory_artist.set_data_3d(item.trajectory[:, 0],
                                                item.trajectory[:, 1], item.trajectory[:, 2])
        else:
            xaxis, yaxis = config['xaxis'], config['yaxis']
            self._pop_artist.set_offsets(positions[:, [xaxis, yaxis]])
            self._best_artist.set_offsets(item.best_position[[xaxis, yaxis]][None, :])
            self._trajectory_artist.set_data(item.trajectory[:, xaxis],
                                             item.trajectory[:, yaxis])
        self.tr.set_progress(self.index)
        coordinates = ', '.join(f'{v:.6g}' for v in item.best_position)
        projection_note = ''
        if config['mode'] == 'projection':
            projection_note = (f'\n投影轴：x{config["xaxis"] + 1} / x{config["yaxis"] + 1}'
                               f'；完整维度 {self.run.objective.dim}')
        self.info.set(
            f'迭代 {item.iteration} / {item.total_iterations}    '
            f'评估次数 {item.evaluations}\n'
            f'当前最好 f = {item.best_value:.9g}\n'
            f'完整最好坐标 [{coordinates}]{projection_note}\n'
            f'{item.operation}')
        self.canvas.draw_idle()

    def _on_mode_changed(self):
        if self._building or self.run is None:
            return
        mode = self.var_mode.get()
        if mode == 'surface' and self.run.objective.dim != 2:
            messagebox.showinfo('高维目标', '三维/高维目标默认采用二维坐标投影，'
                                '避免反复重建大型三维伪彩色散点。', parent=self.root)
            mode = 'projection'
            self.var_mode.set(mode)
        self.pause()
        if mode != 'projection':
            self.var_scatter3d.set(False)
        self._config = dict(self._config, mode=mode,
                            scatter3d=self.var_scatter3d.get())
        self._rebuild_plot()
        self._show_frame(self.index)

    def _on_pair_changed(self):
        if self._building or self.run is None:
            return
        dim = self.run.objective.dim
        x = self._axis_index(self.var_xaxis.get()) % dim
        y = self._axis_index(self.var_yaxis.get()) % dim
        if x == y:
            y = (x + 1) % dim
            self.var_yaxis.set(y)
            self.cmb_yaxis.set(f'x{y + 1}')
        self.pause()
        self.var_scatter3d.set(False)
        self._config = dict(self._config, xaxis=x, yaxis=y, mode='projection',
                            scatter3d=False)
        self.var_mode.set('projection')
        self._rebuild_plot()
        self._show_frame(self.index)

    def _on_scatter_changed(self):
        if self._building or self.run is None:
            return
        if self.var_scatter3d.get() and self.run.objective.dim < 3:
            self.var_scatter3d.set(False)
            return
        self.pause()
        self._config = dict(self._config, scatter3d=self.var_scatter3d.get())
        if self.var_scatter3d.get():
            self._config = dict(self._config, mode='projection')
            self.var_mode.set('projection')
        self._rebuild_plot()
        self._show_frame(self.index)

    def start(self, reverse=False):
        if self.run is None or self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.index <= 0:
            self.index = len(self.run.frames) - 1
            self._show_frame(self.index)
        elif not reverse and self.index >= len(self.run.frames) - 1:
            self.index = 0
            self._show_frame(0)
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        next_index = self.index + self._direction
        if next_index < 0 or next_index >= len(self.run.frames):
            return None
        return self._run_token, next_index

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        token, index = result
        if token != self._run_token:
            return
        self._show_frame(index)
        if self.index >= len(self.run.frames) - 1 or self.index <= 0:
            self.pause()

    def _advance(self, delta):
        if self.run is None:
            return
        self.pause()
        self._show_frame(self.index + delta)

    def step_forward(self):
        self._advance(1)

    def step_backward(self):
        self._advance(-1)

    def reset(self):
        if self.run is None:
            return
        self.pause()
        self._show_frame(0)

    def _on_seek(self, value):
        if self.run is None:
            return
        index = int(round(float(value)))
        if index != self.index:
            self.pause()
            self._show_frame(index)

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
    OptTraceApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
