# -*- coding: utf-8 -*-
"""级数逼近演示工具 (tkinter + matplotlib + numpy)

左侧绘图窗格, 右侧控制面板。
支持周期信号(傅里叶级数)与初等函数(泰勒级数), 以及通用的
勒让德最小二乘 / 切比雪夫多项式逼近方案。
提供 开始 / 暂停 / 单帧步进 / 单帧后退 / 重置 等动画控制。

纯数学核心(级数部分和/投影系数/函数目录)见 fourier.py;
动画控制与绘图窗格复用共享组件 ../uiKit.py (Transport / PlotPane)。
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import Transport, PlotPane, StepThread, apply_theme, FONT_UI

from fourier import (GRID, CATEGORIES, legendre_coefs, legendre_eval,
                     chebyshev_coefs, chebyshev_eval)

SCHEMES = {
    "fourier": {"label": "傅里叶级数", "plot_label": "Fourier series", "cap": 300},
    "taylor": {"label": "泰勒级数 (麦克劳林)", "plot_label": "Taylor series (Maclaurin)", "cap": 120},
    "legendre": {"label": "勒让德最小二乘", "plot_label": "Legendre least squares", "cap": 150},
    "chebyshev": {"label": "切比雪夫多项式", "plot_label": "Chebyshev polynomial", "cap": 150},
}
PLOT_NAMES = {
    "方波": "Square wave",
    "三角波": "Triangle wave",
    "锯齿波": "Sawtooth wave",
    "脉冲波(可调占空比)": "Pulse wave (adjustable duty cycle)",
    "全波整流 |sin|": "Full-wave rectified |sin(x)|",
    "sin(x)": "sin(x)",
    "cos(x)": "cos(x)",
    "exp(x)": "exp(x)",
    "ln(1+x)": "ln(1+x)",
    "arctan(x)": "arctan(x)",
    "1/(1−x)": "1/(1−x)",
    "(1+x)^m (二项级数)": "(1+x)^m (binomial series)",
}


# ----------------------------------------------------------------------
# 主应用
# ----------------------------------------------------------------------
class SeriesDemoApp:
    def __init__(self, root):
        self.root = root
        root.title("级数逼近演示工具 — 傅里叶 / 泰勒 / 多项式逼近")
        root.geometry("1280x800")
        apply_theme(root)

        self.category = CATEGORIES[0][0]
        self.func = CATEGORIES[0][1][0]
        self.scheme = self.func["schemes"][0]
        self.params = {}
        self.x_range = None
        self.n_terms = 0
        self.n_min = 0
        self.n_max = 20
        self.playing = False
        self._coef_cache = None
        self._coef_key = None

        self._build_ui()
        self._drv = StepThread(root, self._step_compute, self._step_apply,
                               lambda: 1000 / self.tr.speed.get()
                               if self.tr.speed.get() > 0 else 0,
                               on_busy=self.tr.set_busy)
        self._on_func_changed(reset_scheme=False)
        root.bind("<space>", self._toggle_play)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------------------- UI 构建 ----------------------------
    def _build_ui(self):
        # ---- 右侧控制面板 ----
        right_outer = ttk.Frame(self.root, width=260, padding=(8, 8, 10, 8))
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

        # ---- 左侧绘图区 (uiKit.PlotPane: Figure + 画布 + 导航工具栏) ----
        left = ttk.Frame(self.root)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(left, figsize=(7.2, 6.4))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.gs = self.fig.add_gridspec(2, 1, height_ratios=[3, 1])
        self.ax = self.fig.add_subplot(self.gs[0])
        self.ax_err = self.fig.add_subplot(self.gs[1], sharex=self.ax)
        (self.line_target,) = self.ax.plot(
            [], [], color="#888888", lw=1.6, ls="--", label="Target function f(x)")
        (self.line_approx,) = self.ax.plot(
            [], [], color="#1f77b4", lw=1.8, label="Partial sum S_N(x)")
        (self.line_err,) = self.ax_err.plot(
            [], [], color="#d62728", lw=1.2)
        self.ax_err.axhline(0, color="#888888", lw=0.8)
        self.ax.axhline(0, color="#cccccc", lw=0.8)
        self.ax.legend(loc="upper right", fontsize=9)

        # 数据源
        box = ttk.LabelFrame(panel, text=" 数据源 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(box, text="函数类别:").grid(row=0, column=0, sticky="w")
        self.cmb_cat = ttk.Combobox(
            box, state="readonly", width=26,
            values=[c[0] for c in CATEGORIES])
        self.cmb_cat.grid(row=0, column=1, sticky="we", padx=(6, 0))
        self.cmb_cat.bind("<<ComboboxSelected>>", self._on_cat_changed)
        ttk.Label(box, text="演示函数:").grid(row=1, column=0, sticky="w",
                                             pady=(6, 0))
        self.cmb_func = ttk.Combobox(box, state="readonly", width=26)
        self.cmb_func.grid(row=1, column=1, sticky="we", padx=(6, 0),
                           pady=(6, 0))
        self.cmb_func.bind("<<ComboboxSelected>>",
                           lambda e: self._on_func_changed(reset_scheme=False))
        box.columnconfigure(1, weight=1)

        # 逼近方案
        box = ttk.LabelFrame(panel, text=" 逼近方案 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.cmb_scheme = ttk.Combobox(box, state="readonly", width=30)
        self.cmb_scheme.pack(fill=tk.X)
        self.cmb_scheme.bind("<<ComboboxSelected>>", self._on_scheme_changed)
        self.lbl_desc = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                  foreground="#444444")
        self.lbl_desc.pack(anchor="w", pady=(6, 0))
        self.lbl_formula = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                     foreground="#1f5fbf",
                                     font=("Times New Roman", 9))
        self.lbl_formula.pack(anchor="w", pady=(3, 0))

        # 参数
        box = ttk.LabelFrame(panel, text=" 函数参数 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)
        ttk.Button(box, text="应用参数", command=self._apply_params).pack(
            fill=tk.X, pady=(8, 0))

        # 动画控制使用共享两行 Transport；左右端点定义项数回放窗口。
        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset,
                            prog_to=20, speed_to=20, speed_default=4,
                            speed_label="速度(项/秒):",
                            on_range=self._on_nmax_range)
        self.tr.pack(fill=tk.X, pady=(0, 8))
        self.tr.prog.configure(command=self._on_n_slide)

        # 误差指标
        box = ttk.LabelFrame(panel, text=" 逼近误差 ", padding=8)
        box.pack(fill=tk.X)
        self.lbl_err = ttk.Label(box, wraplength=300, justify=tk.LEFT,
                                 font=("Times New Roman", 10),
                                 foreground="#333333")
        self.lbl_err.pack(anchor="w")

    # ------------------------- 选择/参数联动 -------------------------
    def _on_cat_changed(self, _event=None):
        self.category = self.cmb_cat.get()
        self._on_func_changed()

    def _current_functions(self):
        for name, funcs in CATEGORIES:
            if name == self.category:
                return funcs
        return CATEGORIES[0][1]

    def _on_func_changed(self, _event=None, reset_scheme=True):
        funcs = self._current_functions()
        names = [f["name"] for f in funcs]
        self.cmb_func["values"] = names
        sel = self.cmb_func.get()
        if reset_scheme or sel not in names:
            self.func = funcs[0]
            self.cmb_func.current(0)
        else:
            self.func = next(f for f in funcs if f["name"] == sel)
        self.cmb_cat.set(self.category)
        self.params = {}
        self.x_range = None
        # 方案列表
        labels = [SCHEMES[s]["label"] for s in self.func["schemes"]]
        self.cmb_scheme["values"] = labels
        if self.scheme not in self.func["schemes"]:
            self.scheme = self.func["schemes"][0]
        self.cmb_scheme.set(SCHEMES[self.scheme]["label"])
        self._build_param_panel()
        self._reset_state()

    def _on_scheme_changed(self, _event=None):
        label = self.cmb_scheme.get()
        for key, meta in SCHEMES.items():
            if meta["label"] == label and key in self.func["schemes"]:
                self.scheme = key
                break
        cap = SCHEMES[self.scheme]["cap"]
        if self.n_max > cap:
            self.n_max = cap
        self._build_param_panel()
        self._reset_state()

    def _on_nmax_range(self, lo, hi):
        self.pause()
        cap = SCHEMES[self.scheme]["cap"]
        low = min(max(int(round(lo)), 0), cap - 1)
        high = min(max(int(round(hi)), low + 1), cap)
        self.n_min, self.n_max = low, high
        self.tr.set_range(low, high)
        if not low <= self.n_terms <= high:
            self.n_terms = min(max(self.n_terms, low), high)
            self.tr.set_progress(self.n_terms)
        self._redraw()

    def _build_param_panel(self):
        for w in self.param_frame.winfo_children():
            w.destroy()
        self.param_vars = {}
        row = 0
        for spec in self.func["params"]:
            schemes = spec.get("schemes")
            if schemes is not None and self.scheme not in schemes:
                continue
            ttk.Label(self.param_frame,
                      text=spec["label"] + ":").grid(row=row, column=0,
                                                     sticky="w", pady=2)
            var = tk.StringVar(
                value=repr(round(self.params.get(spec["key"],
                                                 spec["default"]), 6)))
            ttk.Entry(self.param_frame, textvariable=var,
                      width=14).grid(row=row, column=1, sticky="e", pady=2)
            self.param_vars[spec["key"]] = var
            row += 1
        base = {**{s["key"]: s["default"] for s in self.func["params"]},
                **self.params}
        x0, x1 = self.x_range or self.func["xrange"](base)
        ttk.Label(self.param_frame, text="显示范围 x:").grid(
            row=row, column=0, sticky="w", pady=(8, 2))
        xr = ttk.Frame(self.param_frame)
        xr.grid(row=row, column=1, sticky="e", pady=(8, 2))
        self.param_vars["x0"] = tk.StringVar(value=repr(round(x0, 4)))
        self.param_vars["x1"] = tk.StringVar(value=repr(round(x1, 4)))
        ttk.Entry(xr, textvariable=self.param_vars["x0"],
                  width=8).pack(side=tk.LEFT)
        ttk.Label(xr, text=" ~ ").pack(side=tk.LEFT)
        ttk.Entry(xr, textvariable=self.param_vars["x1"],
                  width=8).pack(side=tk.LEFT)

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

    def _apply_params(self):
        try:
            p = self._read_params()
        except ValueError as exc:
            messagebox.showerror("参数错误", str(exc))
            return
        if p.get("T", 1) <= 0:
            messagebox.showerror("参数错误", "周期 T 必须为正数。")
            return
        if not (0 < p.get("duty", 0.5) < 1):
            messagebox.showerror("参数错误", "占空比 d 必须在 (0, 1) 内。")
            return
        if "a" in p and "b" in p and p["a"] >= p["b"]:
            messagebox.showerror("参数错误", "区间左端 a 必须小于右端 b。")
            return
        try:
            x0 = float(self.param_vars["x0"].get())
            x1 = float(self.param_vars["x1"].get())
        except ValueError:
            messagebox.showerror("参数错误", "显示范围不是合法数字。")
            return
        if x0 >= x1:
            messagebox.showerror("参数错误", "显示范围左端必须小于右端。")
            return
        self.pause()
        self.x_range = (x0, x1)
        self.params = p
        self._coef_cache = None
        self._refresh_target()
        self._redraw()

    # --------------------------- 状态与缓存 ---------------------------
    def _nmax(self):
        return min(self.n_max, SCHEMES[self.scheme]["cap"])

    def _reset_state(self):
        self.pause()
        try:
            self.params = self._read_params()
        except ValueError:
            self.params = {s["key"]: s["default"] for s in self.func["params"]}
        self.n_terms = 0
        self.n_min = 0
        self._coef_cache = None
        nmax = self._nmax()
        self.tr.set_range(lo=0, hi=nmax)
        self.tr.prog.set(0)
        self.lbl_desc.config(text=self.func["desc"])
        self.lbl_formula.config(text=self.func["formulas"].get(
            self.scheme, ""))
        self._refresh_target()
        self._redraw()

    def _refresh_target(self):
        x0, x1 = self.x_range or self.func["xrange"](self.params)
        self.xg = np.linspace(x0, x1, GRID)
        with np.errstate(all="ignore"):
            self.yt = self.func["eval"](self.xg, self.params)
        finite = self.yt[np.isfinite(self.yt)]
        if finite.size:
            lo, hi = finite.min(), finite.max()
        else:
            lo, hi = -1.0, 1.0
        pad = max((hi - lo) * 0.2, 0.1)
        self.ax.set_ylim(lo - pad, hi + pad)
        self.ax.set_xlim(x0, x1)
        self.ax_err.set_ylim(-(hi - lo + pad), hi - lo + pad)
        self.line_target.set_data(self.xg, self.yt)

    def _get_coefs(self):
        a, b = self.func["interval"](self.params)
        key = (self.func["name"], self.scheme,
               tuple(sorted(self.params.items())), self._nmax())
        if self._coef_key == key and self._coef_cache is not None:
            return self._coef_cache, a, b
        f = lambda t: self.func["eval"](t, self.params)
        if self.scheme == "legendre":
            c = legendre_coefs(f, a, b, self._nmax())
        else:
            c = chebyshev_coefs(f, a, b, self._nmax())
        self._coef_cache = c
        self._coef_key = key
        return c, a, b

    def _approx_n(self, n):
        with np.errstate(all="ignore"):
            if self.scheme == "fourier":
                return self.func["fourier"](self.xg, n, self.params)
            if self.scheme == "taylor":
                return self.func["taylor"](self.xg, n, self.params)
            c, a, b = self._get_coefs()
            if self.scheme == "legendre":
                return legendre_eval(c, n, self.xg, a, b)
            return chebyshev_eval(c, n, self.xg, a, b)

    # ---------------------------- 绘制 ----------------------------
    def _redraw(self):
        n = self.n_terms
        self._paint(n, self._approx_n(n))

    def _paint(self, n, ya):
        self.line_approx.set_data(self.xg, ya)
        mask = np.isfinite(self.yt) & np.isfinite(ya)
        if mask.any() and n > 0:
            err = ya - self.yt
            rms = float(np.sqrt(np.mean(err[mask] ** 2)))
            mx = float(np.max(np.abs(err[mask])))
            self.lbl_err.config(
                text=f"N = {n}\nRMSE = {rms:.6g}\n最大绝对误差 = {mx:.6g}")
            self.line_err.set_data(self.xg[mask], err[mask])
        else:
            self.lbl_err.config(text=f"N = {n}\n(尚未叠加任何项)")
            self.line_err.set_data([], [])
        plot_name = PLOT_NAMES.get(self.func['name'], self.func['name'])
        self.ax.set_title(
            f"{plot_name}  —  {SCHEMES[self.scheme]['plot_label']}   "
            f"N = {n} / {self._nmax()}", fontsize=11)
        self.ax_err.set_title("Error S_N(x) − f(x)", fontsize=9)
        self.canvas.draw_idle()

    # ---------------------------- 动画 ----------------------------
    # 播放时部分和计算在工作线程 (StepThread)，UI 线程只取结果绘图。
    def start(self, reverse=False):
        if self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.n_terms <= self.n_min:
            self.n_terms = self._nmax()
        elif not reverse and self.n_terms >= self._nmax():
            self.n_terms = self.n_min
        self._wn = self.n_terms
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
        return self._wn, self._approx_n(self._wn)

    def _step_apply(self, r):
        if r is None:
            self.pause()
            return
        n, ya = r
        self.n_terms = n
        self.tr.set_progress(n)
        self._paint(n, ya)
        if n >= self._nmax() or n <= self.n_min:
            self.pause()

    def _advance(self, delta):
        n = min(max(self.n_terms + delta, self.n_min), self._nmax())
        if n != self.n_terms:
            self.n_terms = n
            self.tr.prog.set(n)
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
        self.tr.prog.set(self.n_terms)
        self._redraw()

    def _on_n_slide(self, value):
        n = int(round(float(value)))
        if n != self.n_terms:
            self.pause()
            self.n_terms = n
            self._redraw()

    def _toggle_play(self, _event=None):
        if self.playing:
            self.pause()
        else:
            self.start()

    def _toggle_play_reverse(self, _event=None):
        if self.playing:
            self.pause()
        else:
            self.start(reverse=True)

    def _on_close(self):
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    SeriesDemoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
