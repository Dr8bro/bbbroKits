# -*- coding: utf-8 -*-
"""分形曲线演示工具 (tkinter + matplotlib + numpy)

纯数学生成器与分类目录见 fractal.py (import fractal as fr), 本文件为
FractalDemoApp 界面。左侧绘图窗格, 右侧控制面板。

按生成机制分为五大类:
  1. 函数级数类  —— 逐项叠加的「病态」函数图像 (Takagi / Weierstrass / Riemann)
  2. 几何迭代类  —— 线段替换 / L-system 海龟绘图 (Koch / Minkowski / Lévy / 龙形)
  3. 空间填充类  —— 递归遍历网格的极限曲线 (Hilbert / Peano / Moore / Gosper)
  4. 递归分支类  —— 树的代际生长 (二叉树 / 毕达哥拉斯树 / 随机树 / 三维树)
  5. 迭代函数系统 —— 仿射映射反复作用的吸引子 (Sierpinski / Barnsley 蕨 / Vicsek)

动画以「迭代深度 N」逐帧递增, 提供 开始 / 暂停 / 单帧步进 / 后退 / 重置
(共享组件 uiKit.Transport)。每个生成器统一接口 gen(n, p) -> (xs, ys):
  kind='line'    折线, 不相交段之间用 np.nan 断开
  kind='scatter' 点云 (IFS 吸引子)
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import fractal as fr
from uiKit import (Transport, PlotPane, StepThread, async_call, HelpButton,
                   apply_theme, FONT_UI)

LINE_COLOR = "#1f77b4"
POINT_COLOR = "#2ca02c"
DISPLAY_CAP = 120_000   # 单帧显示顶点/点数上限: 超出 stride 抽稀 (屏幕分辨率内无损)
PLOT_NAMES = {
    "牛奶冻曲线 (Takagi)": "Blancmange/Takagi",
    "Takagi–Landsberg 曲线": "Takagi-Landsberg curve",
    "Weierstrass 函数": "Weierstrass function",
    "Riemann 病态函数": "Riemann pathological function",
    "Koch 曲线": "Koch curve",
    "Koch 雪花": "Koch snowflake",
    "Koch 反雪花": "Koch antisnowflake",
    "Minkowski 香肠": "Minkowski sausage",
    "二次 Koch 岛": "Quadratic Koch island",
    "Lévy C 曲线": "Lévy C curve",
    "Heighway 龙形曲线": "Heighway dragon",
    "Hilbert 曲线": "Hilbert curve",
    "Peano 曲线": "Peano curve",
    "Moore 曲线": "Moore curve",
    "Gosper 曲线 (流雪花)": "Gosper/flowsnake curve",
    "二叉分形树": "Binary fractal tree",
    "毕达哥拉斯树": "Pythagoras fractal tree",
    "随机分形树": "Random fractal tree",
    "三维分形树 (投影)": "3D fractal tree (projection)",
    "Sierpinski 三角形": "Sierpinski triangle",
    "Sierpinski 地毯": "Sierpinski carpet",
    "Barnsley 蕨": "Barnsley fern",
    "Vicsek 十字分形": "Vicsek cross",
}


# ======================================================================
# 主应用
# ======================================================================
class FractalDemoApp:
    def __init__(self, root):
        self.root = root
        root.title("分形曲线演示工具 — 级数 / 几何迭代 / 空间填充 / 分支 / IFS")
        root.geometry("1280x800")
        apply_theme(root)

        self.category = fr.CATEGORIES[0][0]
        self.func = fr.CATEGORIES[0][1][0]
        self.params = {}
        self.n_terms = 0
        self.n_min = 0
        self.n_max = 20
        self.playing = False
        self.axis_modes = {'x': tk.StringVar(value='preset'),
                           'y': tk.StringVar(value='preset')}
        self.axis_every = {'x': tk.StringVar(value='1'),
                           'y': tk.StringVar(value='1')}
        self.axis_fraction = {
            axis: {side: tk.StringVar(value=value)
                   for side, value in (('lo', '0'), ('hi', '1'))}
            for axis in ('x', 'y')}
        self.axis_settings = {'x': fr.AxisScale(), 'y': fr.AxisScale()}
        self._manual_ready = {'x': False, 'y': False}
        self.axis_bounds = (-1.0, 1.0, -1.0, 1.0)
        self._axis_origin = None
        self._frame_cache = None      # (数据键, xs, ys, finite, 有限点数)，坐标调整不重生成
        self._seek_gen = 0
        self._painted_seek_gen = 0

        self._build_ui()
        self._drv = StepThread(root, self._step_compute, self._step_apply,
                               lambda: 1000 / self.tr.speed.get()
                               if self.tr.speed.get() > 0 else 0,
                               on_busy=self.tr.set_busy)
        self._on_func_changed()
        root.bind("<space>", self._toggle_play)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------------- UI 构建 ----------------------------
    def _build_ui(self):
        right_outer = ttk.Frame(self.root, width=280, padding=(8, 8, 10, 8))
        right_outer.pack(side=tk.RIGHT, fill=tk.Y)
        right_outer.pack_propagate(False)
        right_outer.option_add("*TCombobox*Listbox*Font",
                               ("Times New Roman", 10))
        panel = self.panel = ttk.Frame(right_outer)
        panel.pack(fill=tk.BOTH, expand=True)
        style = ttk.Style(panel)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure(".", font=("Times New Roman", 10))

        left = ttk.Frame(self.root)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(left, figsize=(7.4, 6.6))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = self.fig.add_subplot(111)
        (self.line,) = self.ax.plot([], [], color=LINE_COLOR, lw=1.0)
        self.scat = self.ax.scatter([], [], s=2, color=POINT_COLOR,
                                    marker=".", linewidths=0)

        box = ttk.LabelFrame(panel, text=" 数据源 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(box, text="分形类别:").grid(row=0, column=0, sticky="w")
        self.cmb_cat = ttk.Combobox(
            box, state="readonly", width=26,
            values=[c[0] for c in fr.CATEGORIES])
        self.cmb_cat.grid(row=0, column=1, sticky="we", padx=(6, 0))
        self.cmb_cat.bind("<<ComboboxSelected>>", self._on_cat_changed)
        ttk.Label(box, text="分形曲线:").grid(row=1, column=0, sticky="w",
                                             pady=(6, 0))
        self.cmb_func = ttk.Combobox(box, state="readonly", width=26)
        self.cmb_func.grid(row=1, column=1, sticky="we", padx=(6, 0),
                           pady=(6, 0))
        self.cmb_func.bind("<<ComboboxSelected>>",
                           lambda e: self._on_func_changed())
        box.columnconfigure(1, weight=1)

        box = ttk.LabelFrame(panel, text=" 说明 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.lbl_desc = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                  foreground="#444444")
        self.lbl_desc.pack(anchor="w")
        self.lbl_formula = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                     foreground="#1f5fbf",
                                     font=("Times New Roman", 9))
        self.lbl_formula.pack(anchor="w", pady=(4, 0))

        box = ttk.LabelFrame(panel, text=" 参数 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)
        ttk.Button(box, text="应用参数", command=self._apply_params).pack(
            fill=tk.X, pady=(8, 0))

        box = ttk.LabelFrame(panel, text=" 坐标缩放 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.axis_spins = {}
        self.axis_entries = {}
        self.axis_fraction_entries = {}
        self.manual_vars = {
            (axis, side): tk.StringVar()
            for axis in ('x', 'y') for side in ('lo', 'hi')}
        for axis in ('x', 'y'):
            row = ttk.Frame(box)
            row.pack(fill=tk.X, pady=(2, 0))
            ttk.Label(row, text=axis.upper() + ":", width=3).pack(side=tk.LEFT)
            for mode, label in (('preset', '预设'), ('auto', '自动'),
                                ('manual', '手动')):
                ttk.Radiobutton(row, text=label, value=mode,
                                variable=self.axis_modes[axis],
                                command=self._on_scale_changed).pack(
                                    side=tk.LEFT, padx=(0, 4))
            auto_row = ttk.Frame(box)
            auto_row.pack(fill=tk.X, pady=(1, 0))
            ttk.Label(auto_row, text="比例:", width=5).pack(side=tk.LEFT)
            for side in ('lo', 'hi'):
                entry = ttk.Entry(
                    auto_row, textvariable=self.axis_fraction[axis][side], width=5)
                entry.pack(side=tk.LEFT, padx=(0, 2))
                entry.bind("<Return>", self._on_scale_changed)
                entry.bind("<FocusOut>", self._on_scale_changed)
                self.axis_fraction_entries[(axis, side)] = entry
            ttk.Label(auto_row, text="周期:").pack(side=tk.LEFT, padx=(2, 0))
            spin = ttk.Spinbox(auto_row, from_=0, to=100000, increment=1,
                               width=6, textvariable=self.axis_every[axis],
                               command=self._on_scale_changed)
            spin.pack(side=tk.LEFT)
            spin.bind("<Return>", self._on_scale_changed)
            spin.bind("<FocusOut>", self._on_scale_changed)
            self.axis_spins[axis] = spin
            manual_row = ttk.Frame(box)
            manual_row.pack(fill=tk.X, pady=(1, 0))
            ttk.Label(manual_row, text="范围:", width=5).pack(side=tk.LEFT)
            for side in ('lo', 'hi'):
                var = self.manual_vars[(axis, side)]
                entry = ttk.Entry(manual_row, textvariable=var, width=8)
                entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
                entry.bind("<Return>", self._on_scale_changed)
                entry.bind("<FocusOut>", self._on_scale_changed)
                self.manual_vars[(axis, side)] = var
                self.axis_entries[(axis, side)] = entry
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text="自动比例 lo,hi,周期").pack(side=tk.LEFT)
        HelpButton(
            row,
            "预设：使用当前分形的局部缩放方案。自动：每到周期步，把旧坐标范围变成"
            "lo~hi 比例；如 x=0.1,0.9,5 表示每 5 步保留中间 80%。0,1,n 不缩放，"
            "周期 0 固定坐标轴。手动：直接指定最小/最大值。",
            title="坐标缩放帮助").pack(side=tk.RIGHT)
        self._sync_scale_widgets()

        # 动画控制使用共享两行 Transport；左右端点分别编辑深度窗口。
        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset,
                            prog_to=20, speed_to=20, speed_default=4,
                            speed_label="速度(级/秒):",
                            show_to=True, on_range=self._on_nmax_range)
        self.tr.pack(fill=tk.X, pady=(0, 8))
        self.tr.prog.configure(command=self._on_n_slide)

        box = ttk.LabelFrame(panel, text=" 当前状态 ", padding=8)
        box.pack(fill=tk.X)
        self.lbl_info = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                  font=("Times New Roman", 10),
                                  foreground="#333333")
        self.lbl_info.pack(anchor="w")

    # ------------------------- 选择/参数联动 -------------------------
    def _on_cat_changed(self, _event=None):
        self.category = self.cmb_cat.get()
        self._on_func_changed()

    def _current_functions(self):
        for name, funcs in fr.CATEGORIES:
            if name == self.category:
                return funcs
        return fr.CATEGORIES[0][1]

    def _on_func_changed(self, _event=None):
        funcs = self._current_functions()
        names = [f["name"] for f in funcs]
        self.cmb_func["values"] = names
        sel = self.cmb_func.get()
        if sel in names:
            self.func = next(f for f in funcs if f["name"] == sel)
        else:
            self.func = funcs[0]
            self.cmb_func.current(0)
        self.cmb_cat.set(self.category)
        self.params = {s["key"]: s["default"] for s in self.func["params"]}
        self._axis_origin = None
        self.n_max = self.func["cap"]
        self._build_param_panel()
        self._reset_state(initial=True)

    def _build_param_panel(self):
        for w in self.param_frame.winfo_children():
            w.destroy()
        self.param_vars = {}
        if not self.func["params"]:
            ttk.Label(self.param_frame, text="(该分形无可调参数)",
                      foreground="#888888").grid(row=0, column=0,
                                                 columnspan=2, sticky="w")
            return
        for row, spec in enumerate(self.func["params"]):
            ttk.Label(self.param_frame,
                      text=spec["label"] + ":").grid(row=row, column=0,
                                                     sticky="w", pady=2)
            var = tk.StringVar(value=repr(round(
                self.params.get(spec["key"], spec["default"]), 6)))
            ttk.Entry(self.param_frame, textvariable=var,
                      width=14).grid(row=row, column=1, sticky="e", pady=2)
            self.param_vars[spec["key"]] = var

    def _read_params(self):
        p = {}
        for spec in self.func["params"]:
            var = self.param_vars.get(spec["key"])
            if var is None:
                p[spec["key"]] = self.params.get(spec["key"], spec["default"])
                continue
            try:
                p[spec["key"]] = float(var.get())
            except ValueError:
                raise ValueError(f"参数 {spec['label']} 不是合法数字: "
                                 f"{var.get()!r}")
        return p

    def _validate(self, p):
        if "w" in p and not (-1 < p["w"] < 1):
            return "权重 w 必须满足 |w| < 1。"
        if "a" in p and not (0 < p["a"] < 1):
            return "振幅比 a 必须满足 0 < a < 1。"
        if "b" in p and p["b"] <= 1:
            return "频率比 b 必须大于 1。"
        if "ratio" in p and not (0 < p["ratio"] < 1):
            return "长度比 k 必须满足 0 < k < 1。"
        for key in ("rL", "rTh"):
            if key in p and p[key] < 0:
                return "随机度不能为负。"
        return None

    def _sync_scale_widgets(self):
        for axis in ('x', 'y'):
            mode = self.axis_modes[axis].get()
            automatic = mode == 'auto'
            manual = mode == 'manual'
            self.axis_spins[axis].configure(
                state='normal' if automatic else 'disabled')
            for side in ('lo', 'hi'):
                self.axis_fraction_entries[(axis, side)].configure(
                    state='normal' if automatic else 'disabled')
                self.axis_entries[(axis, side)].configure(
                    state='normal' if manual else 'disabled')

    def _read_scale_settings(self):
        settings = {}
        for axis in ('x', 'y'):
            mode = self.axis_modes[axis].get()
            if mode == 'preset':
                settings[axis] = fr.AxisScale(mode='fit')
                continue
            if mode == 'manual':
                try:
                    limits = tuple(float(self.manual_vars[(axis, side)].get())
                                   for side in ('lo', 'hi'))
                except ValueError as exc:
                    raise ValueError(f'{axis.upper()} 轴手动坐标不是合法数字') from exc
                settings[axis] = fr.AxisScale(mode='manual', limits=limits)
                continue
            try:
                every = int(self.axis_every[axis].get())
                lower = float(self.axis_fraction[axis]['lo'].get())
                upper = float(self.axis_fraction[axis]['hi'].get())
            except ValueError as exc:
                raise ValueError(f'{axis.upper()} 轴比例与周期必须是有效数字') from exc
            pair = self.axis_bounds[:2] if axis == 'x' else self.axis_bounds[2:]
            settings[axis] = fr.AxisScale(
                every=every, lower=lower, upper=upper,
                limits=pair if every == 0 else None)
        return settings

    def _settings_for_frame(self, n, func=None, params=None, modes=None,
                            settings=None):
        f = self.func if func is None else func
        gp = self.params if params is None else params
        modes = {axis: self.axis_modes[axis].get()
                 for axis in ('x', 'y')} if modes is None else modes
        settings = dict(self.axis_settings if settings is None else settings)
        domain = None
        if modes['x'] == 'preset':
            domain = fr.zoom_domain(f.get('zoom'), n, gp)
            if domain is not None:
                settings['x'] = fr.AxisScale(mode='manual', limits=domain)
        return settings, domain

    def _on_scale_changed(self, _event=None):
        self.pause()
        for axis in ('x', 'y'):
            if self.axis_modes[axis].get() == 'manual':
                if not self._manual_ready[axis]:
                    pair = self.axis_bounds[:2] if axis == 'x' else self.axis_bounds[2:]
                    for side, value in zip(('lo', 'hi'), pair):
                        self.manual_vars[(axis, side)].set(f'{value:.12g}')
                    self._manual_ready[axis] = True
            else:
                self._manual_ready[axis] = False
        try:
            self.axis_settings = self._read_scale_settings()
        except ValueError as exc:
            messagebox.showerror('坐标设置错误', str(exc), parent=self.root)
            self._sync_scale_widgets()
            return
        self._sync_scale_widgets()
        if (self._axis_origin is None and
                any(self.axis_modes[axis].get() == 'auto' for axis in ('x', 'y'))):
            self._axis_origin = self.axis_bounds
        # 坐标策略变化复用数据缓存；预设自变量域变化时键不同，会重新采样。
        self._redraw()

    def _apply_params(self):
        try:
            p = self._read_params()
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        err = self._validate(p)
        if err:
            messagebox.showerror("参数错误", err)
            return
        self.pause()
        self.params = p
        self._redraw(force=True)

    # --------------------------- 状态 ---------------------------
    def _nmax(self):
        return self.n_max

    def _reset_state(self, initial=False):
        self.pause()
        try:
            self.params = self._read_params()
        except ValueError:
            self.params = {s["key"]: s["default"]
                           for s in self.func["params"]}
        self.n_terms = min(self.func["init"], self._nmax()) if initial else 0
        self.n_min = 0
        nmax = self._nmax()
        self.tr.set_range(lo=self.n_min, hi=nmax)
        self.tr.set_progress(self.n_terms)
        self.lbl_desc.config(text=self.func["desc"])
        self.lbl_formula.config(text=self.func["formula"])
        self._redraw(force=True)

    # ---------------------------- 绘制 ----------------------------
    # 两段式: _frame_data 纯计算 (可在 StepThread 工作线程跑), _paint 只更新
    # 控件与绘图 (UI 线程)。
    @staticmethod
    def _data_key(func, n, params, domain=None):
        return id(func), int(n), tuple(sorted(params.items())), domain

    @staticmethod
    def _cache_entry(key, data, previous=None):
        if previous is not None and previous[0] == key:
            return previous
        return key, data[0], data[1], data[2], int(np.count_nonzero(data[2]))

    @staticmethod
    def _scale_summary(axis, scale, limits, mode=None):
        name = axis.upper()
        if mode == 'preset':
            return f'{name} 预设 [{limits[0]:.6g}, {limits[1]:.6g}]'
        if scale.mode == 'manual':
            return f'{name} 手动 [{limits[0]:.6g}, {limits[1]:.6g}]'
        if scale.every == 0:
            return f'{name} 固定 [{limits[0]:.6g}, {limits[1]:.6g}]'
        cadence = '每步' if scale.every == 1 else f'每 {scale.every} 步'
        return (f'{name} {cadence}比例 {scale.lower:g}~{scale.upper:g} '
                f'[{limits[0]:.6g}, {limits[1]:.6g}]')

    def _frame_data(self, n, zoom, func=None, params=None, *, cached=None,
                    xscale=None, yscale=None, previous_bounds=None, force=False,
                    domain=None, modes=None):
        f = self.func if func is None else func
        gp = dict(self.params if params is None else params)
        modes = {axis: self.axis_modes[axis].get()
                 for axis in ('x', 'y')} if modes is None else modes
        if xscale is None or yscale is None:
            effective, domain = self._settings_for_frame(n, f, gp, modes)
            xscale = effective['x'] if xscale is None else xscale
            yscale = effective['y'] if yscale is None else yscale
        if domain is not None:
            gp['_win'] = domain
        key = self._data_key(f, n, gp, domain)
        if cached is not None and cached[0] == key:
            _, xs, ys, finite = cached[:4]
        else:
            xs, ys = f['gen'](n, gp)
            xs = np.asarray(xs, float)
            ys = np.asarray(ys, float)
            finite = np.isfinite(xs) & np.isfinite(ys)
        preset = fr.preset_bounds(xs, ys, n, f.get('zoom'), f['kind'], gp)
        if preset is not None:
            if modes['x'] == 'preset':
                xscale = fr.AxisScale(mode='manual', limits=preset[:2])
            if modes['y'] == 'preset':
                yscale = fr.AxisScale(mode='manual', limits=preset[2:])
        previous = self.axis_bounds if previous_bounds is None else previous_bounds
        bounds = fr.frame_bounds(xs, ys, n, xscale, yscale, previous, force)
        zoom_txt = '; '.join((
            self._scale_summary('x', xscale, bounds[:2], modes['x']),
            self._scale_summary('y', yscale, bounds[2:], modes['y'])))
        return xs, ys, finite, bounds, zoom_txt

    def _redraw(self, force=False):
        # 生成可能极重 (深度 15+ 百万顶点): 一律异步, UI 线程只取结果绘图。
        self._seek_gen += 1
        gen = self._seek_gen
        n = self.n_terms
        func, params = self.func, dict(self.params)
        settings = dict(self.axis_settings)
        modes = {axis: self.axis_modes[axis].get() for axis in ('x', 'y')}
        settings, domain = self._settings_for_frame(n, func, params, modes)
        key_params = dict(params)
        if domain is not None:
            key_params['_win'] = domain
        previous = (self._axis_origin if force and self._axis_origin is not None
                    else self.axis_bounds)
        key = self._data_key(func, n, key_params, domain)
        cached = self._frame_cache if (self._frame_cache is not None and
                                        self._frame_cache[0] == key) else None
        self.tr.set_busy(True)
        async_call(self.root,
                   lambda: self._frame_data(
                       n, True, func, params, cached=cached,
                       xscale=settings['x'], yscale=settings['y'],
                       previous_bounds=previous, force=force,
                       domain=domain, modes=modes),
                   lambda r: self._seek_done(gen, n, r, key))

    def _seek_done(self, gen, n, r, key):
        if gen != self._seek_gen:
            return                      # 过期结果 (期间又触发重绘)
        if not self.playing:
            self.tr.set_busy(False)
        self._painted_seek_gen = gen
        self._frame_cache = self._cache_entry(key, r, self._frame_cache)
        self._paint(n, r)

    def _paint(self, n, data):
        xs, ys, finite, (x0, x1, y0, y1), zoom_txt = data
        cached = self._frame_cache
        shown = (cached[4] if cached is not None and cached[1] is xs
                 else int(np.count_nonzero(finite)))
        note = ""
        if self.func["kind"] == "scatter":
            self.line.set_data([], [])
            xf, yf = xs[finite], ys[finite]
            if len(xf) > DISPLAY_CAP:
                s = -(-len(xf) // DISPLAY_CAP)
                xf, yf = xf[::s], yf[::s]
                note = f"\n显示抽稀: {shown}→{len(xf)}"
            self.scat.set_offsets(np.column_stack([xf, yf]))
        else:
            self.scat.set_offsets(np.empty((0, 2)))
            xd, yd = xs, ys
            if len(xs) > DISPLAY_CAP:
                if len(xs) % 3 == 0 and np.isnan(xs[2::3]).all():
                    # 带 nan 断点的树类: 按整段抽稀, 避免跨断点连线
                    s = -(-(len(xs) // 3) // DISPLAY_CAP)
                    xd = xs.reshape(-1, 3)[::s].ravel()
                    yd = ys.reshape(-1, 3)[::s].ravel()
                else:
                    s = -(-len(xs) // DISPLAY_CAP)
                    xd, yd = xs[::s], ys[::s]
                note = f"\n显示抽稀: {len(xs)}→{len(xd)}"
            self.line.set_data(xd, yd)
        # 先暂时解除等比例，避免 set_xlim/set_ylim 在旧 aspect 下互相改动边界。
        self.ax.set_aspect('auto')
        self.ax.set_xlim(x0, x1)
        self.ax.set_ylim(y0, y1)
        self.axis_bounds = (x0, x1, y0, y1)
        self.ax.set_aspect('equal' if self.func['equal'] else 'auto',
                           adjustable='box')
        kind_txt = "点云" if self.func["kind"] == "scatter" else "折线"
        plot_name = PLOT_NAMES.get(self.func['name'], self.func['name'])
        self.ax.set_title(f"{plot_name}   Depth N = {n} / "
                          f"{self._nmax()}", fontsize=11)
        self.lbl_info.config(
            text=f"类别: {self.category}\n类型: {kind_txt}\n"
                 f"采样点/顶点数: {shown}{note}\n"
                 f"深度 N = {n} / 上限 {self._nmax()}"
                 + (f"\n{zoom_txt}" if zoom_txt else ""))
        self.canvas.draw_idle()

    # ---------------------------- 动画 ----------------------------
    # 播放时生成器计算在工作线程 (StepThread)，UI 线程只取结果绘图。
    def start(self, reverse=False):
        if self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.n_terms <= self.n_min:
            self.n_terms = self._nmax()
        elif not reverse and self.n_terms >= self._nmax():
            self.n_terms = self.n_min
        self._wn = self.n_terms
        self._run_func = self.func
        self._run_params = dict(self.params)
        self._run_settings = dict(self.axis_settings)
        self._run_modes = {axis: self.axis_modes[axis].get()
                           for axis in ('x', 'y')}
        self._run_bounds = self.axis_bounds
        self._run_cache = self._frame_cache
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        if ((self._direction > 0 and self._wn >= self._nmax()) or
                (self._direction < 0 and self._wn <= self.n_min)):
            return None
        self._wn += self._direction
        settings, domain = self._settings_for_frame(
            self._wn, self._run_func, self._run_params, self._run_modes,
            self._run_settings)
        key_params = dict(self._run_params)
        if domain is not None:
            key_params['_win'] = domain
        key = self._data_key(self._run_func, self._wn, key_params, domain)
        cached = self._run_cache if (self._run_cache is not None and
                                     self._run_cache[0] == key) else None
        data = self._frame_data(
            self._wn, True, self._run_func, self._run_params, cached=cached,
            xscale=settings['x'], yscale=settings['y'],
            previous_bounds=self._run_bounds, domain=domain,
            modes=self._run_modes)
        self._run_bounds = data[3]
        self._run_cache = self._cache_entry(key, data, self._run_cache)
        return self._wn, data, self._run_cache

    def _step_apply(self, r):
        if r is None:
            self.pause()
            return
        n, data, cache = r
        self.n_terms = n
        self._frame_cache = cache
        self.tr.set_progress(n)
        self._paint(n, data)
        if ((self._direction > 0 and n >= self._nmax()) or
                (self._direction < 0 and n <= self.n_min)):
            self.pause()

    def _advance(self, delta):
        n = min(max(self.n_terms + delta, self.n_min), self._nmax())
        if n != self.n_terms:
            self.n_terms = n
            self.tr.set_progress(n)
            self._redraw()

    def step_forward(self):
        self.pause()
        self._advance(1)

    def step_backward(self):
        self.pause()
        self._advance(-1)

    def reset(self):
        self.pause()
        self.n_terms = self.n_min
        self.tr.set_progress(self.n_terms)
        self._redraw(force=True)

    def _on_n_slide(self, value):
        n = int(round(float(value)))
        if n != self.n_terms:
            self.pause()
            self.n_terms = n
            self._redraw()

    def _on_nmax_range(self, lo, hi):
        low = max(int(round(lo)), 0)
        high = max(int(round(hi)), low + 1)
        self.n_min, self.n_max = low, high
        self.tr.set_range(lo=low, hi=high)
        if not low <= self.n_terms <= high:
            self.n_terms = min(max(self.n_terms, low), high)
            self.tr.set_progress(self.n_terms)
        self._redraw()

    def _on_zoom(self):
        # 兼容旧调用；坐标策略统一由 _on_scale_changed 更新。
        self._on_scale_changed()

    def _toggle_play(self, _event=None):
        if self.playing:
            self.pause()
        else:
            self.start()

    def _toggle_play_reverse(self):
        if self.playing:
            self.pause()
        else:
            self.start(reverse=True)

    def _on_close(self):
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    FractalDemoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()