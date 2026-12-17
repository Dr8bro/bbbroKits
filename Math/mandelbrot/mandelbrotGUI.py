# -*- coding: utf-8 -*-
"""Mandelbrot / Julia 集交互探索工具 (tkinter + matplotlib + numpy)

纯数学核心见 mandelbrot.py (import mandelbrot as mb)。主窗口为 Mandelbrot
探索器, 单击任意点弹出该 c 的 Julia 集窗口（可多个）。

交互（matplotlib 工具栏原有 平移/框选缩放/回退/保存 等功能全部保留）：
  - 右键拖动框选矩形：以选中区域作为新视窗
  - 单击 Mandelbrot：弹出该点的 Julia 集窗口
  - Shift+单击 Mandelbrot：追加轨迹点，可清空，支持任意点数
  - 滚轮：以光标为中心缩放；+/− 缩放、方向键平移、R 复位、空格 播放/暂停
  - 顶部“视窗历史”：后退/前进或直接选择，恢复高精度生成参数并重新渲染
  - 主窗口动画：连续缩放 / 迭代生长
  - Julia 窗口动画：定点/预设轨迹/自定义多点轨迹，按可设步长扫描；
    Mandelbrot 上的五角星实时标记当前 c

float64 层自动使用可用的 CUDA，否则回退 NumPy；深缩放仍由 double-double /
任意精度定点保证。所有帮助说明经统一帮助按钮弹出。
渲染一律经 uiKit.async_call / StepThread 在工作线程计算, UI 只绘图。
"""
import copy
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal, InvalidOperation, localcontext

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import mandelbrot as mb
from uiKit import (PlotPane, InfoBox, Transport, StepThread, async_call,
                   HelpButton, apply_theme, FONT_UI)

from matplotlib import colormaps
from matplotlib.colors import PowerNorm
from matplotlib.patches import Rectangle

CMAPS = ["jet", "hot", "inferno", "twilight_shifted", "viridis", "gray"]
TIER_TXT = {"float64": "float64", "double-double": "double-double (~1e-31)",
            "fixed": "任意精度定点"}
BACKEND_TXT = {"numpy": "NumPy", "cuda": "CUDA"}
ZOOM_FACTOR = 1.15       # 连续缩放动画每帧放大倍数
SCROLL_FACTOR = 1.25     # 滚轮每格缩放倍数
GROWTH_FRAMES = 240      # 预设轨迹默认一圈帧数
TRAJECTORY_STEP = 1.0 / GROWTH_FRAMES  # Julia 每帧推进的归一化轨迹进度
MAIN_DEFAULT = (list(mb.DEFAULT_CENTER), mb.DEFAULT_SPAN)
JULIA_DEFAULT = (["0", "0"], 4.0)


def _dec(s):
    return Decimal(str(s))


def _zoom_about(center, anchor, f):
    """以 anchor 为中心把视窗缩放 f 倍（Decimal 高精度）。"""
    with localcontext() as ctx:
        ctx.prec = 60
        a0, a1 = _dec(anchor[0]), _dec(anchor[1])
        c0, c1 = _dec(center[0]), _dec(center[1])
        ff = _dec(float(f))
        return [str(a0 + (c0 - a0) * ff), str(a1 + (c1 - a1) * ff)]


# ======================================================================
# 可恢复的视窗历史：保存生成参数，而不是只保存最终图像
# ======================================================================
class HistoryNavigator(ttk.Frame):
    """Mandelbrot / Julia 共用的 Tk 视窗导航组件。

    每一项都是独立的生成快照（高精度 center/span、有效网格、迭代数、Julia c、
    着色参数等）。后退/前进或直接选择某项时，由 Explorer 恢复参数并重新渲染。
    连续动画仅保留该动画段最后一帧，避免数百帧挤掉交互历史。
    """

    def __init__(self, master, on_select, max_entries=240):
        super().__init__(master, padding=(4, 2))
        self.on_select = on_select
        self.max_entries = max_entries
        self._entries = []
        self._index = -1
        self._loading = False

        ttk.Label(self, text="视窗历史").pack(side=tk.LEFT)
        self.btn_back = ttk.Button(self, text="← 后退", width=7,
                                   command=self.back)
        self.btn_back.pack(side=tk.LEFT, padx=(4, 2))
        self.btn_forward = ttk.Button(self, text="前进 →", width=7,
                                      command=self.forward)
        self.btn_forward.pack(side=tk.LEFT, padx=(0, 4))
        self.var_choice = tk.StringVar()
        self.cmb = ttk.Combobox(self, state="readonly", width=52,
                                textvariable=self.var_choice)
        self.cmb.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.cmb.bind("<<ComboboxSelected>>", self._selected)
        self.lbl_pos = ttk.Label(self, text="0 / 0", foreground="#666666")
        self.lbl_pos.pack(side=tk.LEFT, padx=(4, 0))
        self._refresh()

    @staticmethod
    def _key(snap):
        return tuple((k, tuple(v) if isinstance(v, (tuple, list)) else v)
                     for k, v in sorted(snap.items())
                     if not k.startswith("_"))

    @staticmethod
    def _text(entry):
        snap, label = entry["snapshot"], entry["label"]
        cx, cy = snap["center"]
        center = f"({cx[:12]},{cy[:12]})"
        return (f"{label} · {center} · span={snap['span']:.5g} · "
                f"{snap['nx']}×{snap.get('ny', snap['nx'])} · "
                f"iter={snap['iters']}")

    def _refresh(self):
        texts = [self._text(e) for e in self._entries]
        self.cmb.configure(values=texts)
        if self._entries:
            self.cmb.current(self._index)
        else:
            self.var_choice.set("")
        self.lbl_pos.config(text=f"{self._index + 1} / {len(self._entries)}")
        can_back = self._index > 0
        can_forward = 0 <= self._index < len(self._entries) - 1
        self.btn_back.state(["!disabled" if can_back else "disabled"])
        self.btn_forward.state(["!disabled" if can_forward else "disabled"])

    def record(self, snap, label="生成", group=None, extra=None):
        snap = copy.deepcopy(snap)
        extra = copy.deepcopy(extra or {})
        if self._entries and self._index >= 0:
            current = self._entries[self._index]
            same_group = group is not None and current.get("group") == group
            if same_group or self._key(current["snapshot"]) == self._key(snap):
                current.update(snapshot=snap, label=label, group=group,
                               extra=extra)
                self._refresh()
                return
        if 0 <= self._index < len(self._entries) - 1:
            del self._entries[self._index + 1:]
        self._entries.append({"snapshot": snap, "label": label,
                              "group": group, "extra": extra})
        if len(self._entries) > self.max_entries:
            del self._entries[:-self.max_entries]
        self._index = len(self._entries) - 1
        self._refresh()

    def _choose(self, index):
        if self._loading or index == self._index or not 0 <= index < len(self._entries):
            return
        self._loading = True
        try:
            self._index = index
            self._refresh()
            entry = self._entries[index]
            self.on_select(copy.deepcopy(entry["snapshot"]),
                           copy.deepcopy(entry["extra"]))
        finally:
            self._loading = False

    def back(self):
        self._choose(self._index - 1)

    def forward(self):
        self._choose(self._index + 1)

    def _selected(self, _event=None):
        index = self.cmb.current()
        if index >= 0:
            self._choose(index)


# ======================================================================
# 探索器基类：画布 + 视图状态 + 异步渲染 + 右键框选/滚轮/键盘
# ======================================================================
class _Explorer:
    def __init__(self, parent, mode, center, span, cmap="jet", smooth=True,
                 nx=700, busy_cb=None):
        self.mode = mode
        self.center = [str(center[0]), str(center[1])]
        self.span = float(span)
        self.c = ("-0.8", "0.156")
        self.cmap_name = cmap
        self.smooth = smooth
        self.nx = nx
        self.auto_iter = True
        self.iters_manual = 100
        self.busy_cb = busy_cb
        self.status_lbl = None
        self.toggle_anim = lambda: None
        self.pause_anim = lambda: None
        self.reset_view_default = MAIN_DEFAULT if mode == "mandelbrot" \
            else JULIA_DEFAULT
        self.on_plain_click = None     # fn(parts) 单击回调（Mandelbrot 弹窗）
        self.on_shift_click = None     # fn(parts) Shift+单击回调（取轨迹点）
        self.on_view_changed = lambda: None
        self.on_generation_changed = lambda: None
        self.history_extra = lambda: {}
        self.restore_history_extra = lambda state: None
        self._gen = 0
        self._last = None
        self._growth_cache = None
        self._press = None
        self._select = None
        self._select_rect = None
        self._restoring_history = False

        self.history = HistoryNavigator(parent, self._restore_history)
        self.history.pack(side=tk.TOP, fill=tk.X)
        pane = PlotPane(parent, figsize=(7.4, 6.6))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = self.fig.add_subplot(111)
        self.norm = PowerNorm(gamma=0.45, vmin=0, vmax=100)
        self.im = self.ax.imshow(
            np.ma.masked_invalid(np.full((2, 2), np.inf)),
            origin="lower", extent=(0, 1, 0, 1),
            cmap=self._make_cmap(), norm=self.norm, interpolation="nearest")
        self.ax.set_aspect("equal")
        self.cbar = self.fig.colorbar(self.im, ax=self.ax, shrink=0.85,
                                      pad=0.02, label="Escape iteration count")
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)

    # ---------------- 渲染 ----------------
    def _make_cmap(self):
        cm = colormaps[self.cmap_name].copy()
        cm.set_bad("black")
        return cm

    def eff_iters(self, span=None):
        if self.auto_iter:
            return mb.auto_iters(self.span if span is None else span)
        return max(1, int(self.iters_manual))

    def snapshot(self):
        nx = max(16, int(self.nx))
        requested_nx = nx
        if mb.tier_for(self.span, nx, self.center) == "fixed":
            nx = min(nx, mb.FIXED_NX_CAP)
        return {"mode": self.mode, "center": tuple(self.center),
                "span": float(self.span), "span_text": repr(float(self.span)),
                "nx": nx, "ny": nx, "nx_requested": requested_nx,
                "iters": self.eff_iters(), "auto_iter": bool(self.auto_iter),
                "iters_manual": max(1, int(self.iters_manual)),
                "c": tuple(self.c), "smooth": bool(self.smooth),
                "cmap": self.cmap_name}

    @staticmethod
    def render_snap(snap):
        return mb.render(snap["mode"], snap["center"], snap["span"],
                         snap["nx"], max_iter=snap["iters"], c=snap["c"],
                         smooth=snap["smooth"], ny=snap.get("ny"))

    def set_busy(self, on):
        if self.busy_cb is not None:
            self.busy_cb(on)

    def redraw(self, history_label="生成", history_group=None, restore=False):
        self._restoring_history = restore
        self._gen += 1
        gen = self._gen
        snap = self.snapshot()
        self._growth_cache = None
        self.set_busy(True)
        async_call(self.canvas.get_tk_widget(),
                   lambda: self.render_snap(snap),
                   lambda r: self._done(gen, r, snap, history_label,
                                        history_group))

    def _done(self, gen, r, snap, note, group=None):
        if gen != self._gen:
            return
        self.set_busy(False)
        out, meta = r
        # 入历史的是渲染器实际采用的参数（尤其定点层网格与迭代元信息）。
        snap["iters"] = int(meta["iters"])
        snap["nx"] = int(meta["nx"])
        snap["ny"] = int(meta["ny"])
        self._last = (out, meta, snap)
        self.paint(out, meta, snap)
        if self._restoring_history:
            self._restoring_history = False
        else:
            self.history.record(snap, note or "生成", group=group,
                                extra=self.history_extra())

    def _record_history(self, snap, label, group=None):
        self.history.record(snap, label, group=group,
                            extra=self.history_extra())

    def _restore_history(self, snap, extra):
        self.pause_anim()
        self.mode = snap["mode"]
        self.center = [str(snap["center"][0]), str(snap["center"][1])]
        self.span = float(snap["span"])
        self.nx = int(snap.get("nx_requested", snap["nx"]))
        self.auto_iter = bool(snap.get("auto_iter", True))
        self.iters_manual = int(snap.get("iters_manual", snap["iters"]))
        self.c = [str(snap["c"][0]), str(snap["c"][1])]
        self.smooth = bool(snap.get("smooth", True))
        self.cmap_name = snap.get("cmap", self.cmap_name)
        self.im.set_cmap(self._make_cmap())
        self.cbar.update_normal(self.im)
        self.on_view_changed()
        self.on_generation_changed()
        self.restore_history_extra(extra)
        self.redraw(history_label="历史恢复", restore=True)

    def paint(self, out, meta, snap, note=""):
        self.im.set_data(np.ma.masked_invalid(out))
        self.im.set_extent(meta["extent"])
        self.norm.vmax = max(8, meta["iters"])
        self.im.changed()
        x0, x1, y0, y1 = meta["extent"]
        self.ax.set_xlim(x0, x1)
        self.ax.set_ylim(y0, y1)
        ref = mb.DEFAULT_SPAN if snap["mode"] == "mandelbrot" else 4.0
        mag = ref / snap["span"]
        if snap["mode"] == "mandelbrot":
            title = f"Mandelbrot set   Magnification {mag:.4g}×"
        else:
            cc = complex(float(snap["c"][0]), float(snap["c"][1]))
            title = f"Julia set   c = {cc.real:.6g}{cc.imag:+.6g}i"
        if note:
            title += f"   [{note}]"
        self.ax.set_title(title, fontsize=11)
        if self.status_lbl is not None:
            cx, cy = snap["center"]
            interior = float(np.isinf(out).mean()) * 100
            backend = BACKEND_TXT[meta["backend"]]
            if meta.get("device"):
                backend += f" ({meta['device']})"
            self.status_lbl.set(
                f"中心: ({cx[:18]}, {cy[:18]})\n"
                f"宽度: {snap['span']:.6g}   放大: {mag:.4g}×\n"
                f"迭代: {meta['iters']}   网格: {meta['nx']}×{meta['ny']}\n"
                f"精度: {TIER_TXT[meta['tier']]}   后端: {backend}\n"
                f"耗时: {meta['seconds']:.2f} s   集内点: {interior:.1f}%")
        self.canvas.draw_idle()

    def set_view(self, center, span, redraw=True, history_label="框选缩放"):
        self.center = [str(center[0]), str(center[1])]
        self.span = float(span)
        self.on_view_changed()
        if redraw:
            self.redraw(history_label=history_label)

    def reset_view(self):
        c, s = self.reset_view_default
        self.pause_anim()
        self.set_view(c, s, history_label="复位视图")

    # ---------------- 像素 ↔ 复平面（深缩放保精度） ----------------
    def pixel_parts(self, x, y):
        """像素坐标 → 复平面坐标字符串对（以像素比例算偏移, 不经 float 中心）。"""
        bb = self.ax.bbox
        fx = (x - bb.x0) / bb.width - 0.5
        fy = (y - bb.y0) / bb.height - 0.5
        with localcontext() as ctx:
            ctx.prec = 60
            return (str(_dec(self.center[0]) + _dec(fx) * _dec(self.span)),
                    str(_dec(self.center[1]) + _dec(fy) * _dec(self.span)))

    # ---------------- 鼠标 ----------------
    def _remove_select_rect(self):
        if self._select_rect is not None:
            self._select_rect.remove()
            self._select_rect = None
        self._select = None
        self.canvas.draw_idle()

    def _clamp_select_point(self, x, y):
        bb = self.ax.bbox
        return (min(max(x, bb.x0), bb.x1),
                min(max(y, bb.y0), bb.y1))

    def _on_press(self, evt):
        if evt.inaxes is not self.ax:
            return
        if evt.button == 3:
            self.pause_anim()
            self._remove_select_rect()
            x, y = self._clamp_select_point(evt.x, evt.y)
            bb = self.ax.bbox
            self._select = {"x0": x, "y0": y, "x1": x, "y1": y}
            self._select_rect = Rectangle(
                ((x - bb.x0) / bb.width, (y - bb.y0) / bb.height), 0, 0,
                transform=self.ax.transAxes, fill=False, edgecolor="#ffdf00",
                linewidth=1.2, linestyle="--")
            self.ax.add_patch(self._select_rect)
            self.canvas.draw_idle()
        elif evt.button == 1:
            self._press = {"x": evt.x, "y": evt.y,
                           "shift": "shift" in (evt.key or "")}

    def _on_motion(self, evt):
        if self._select is None or evt.x is None:
            return
        x, y = self._clamp_select_point(evt.x, evt.y)
        self._select["x1"], self._select["y1"] = x, y
        bb = self.ax.bbox
        self._select_rect.set_xy(
            ((min(self._select["x0"], x) - bb.x0) / bb.width,
             (min(self._select["y0"], y) - bb.y0) / bb.height))
        self._select_rect.set_width(abs(x - self._select["x0"]) / bb.width)
        self._select_rect.set_height(abs(y - self._select["y0"]) / bb.height)
        self.canvas.draw_idle()

    def _on_release(self, evt):
        if self._select is not None:
            if evt.button != 3:
                return
            sel = dict(self._select)
            self._remove_select_rect()
            if max(abs(sel["x1"] - sel["x0"]),
                   abs(sel["y1"] - sel["y0"])) < 4:
                return
            x0, x1 = sorted((sel["x0"], sel["x1"]))
            y0, y1 = sorted((sel["y0"], sel["y1"]))
            a = self.pixel_parts(x0, y0)
            b = self.pixel_parts(x1, y1)
            with localcontext() as ctx:
                ctx.prec = 60
                dx, dy = _dec(b[0]) - _dec(a[0]), _dec(b[1]) - _dec(a[1])
                center = [str((_dec(a[0]) + _dec(b[0])) / 2),
                          str((_dec(a[1]) + _dec(b[1])) / 2)]
                span = float(max(dx, dy))
            if span > 0 and span < self.span:
                self.set_view(center, span)
            return
        p = self._press
        self._press = None
        if p is None or evt.button != 1:
            return
        if (abs(evt.x - p["x"]) > 4 or abs(evt.y - p["y"]) > 4
                or self.ax.get_navigate_mode()):
            return
        parts = self.pixel_parts(p["x"], p["y"])
        if p["shift"] and self.on_shift_click is not None:
            self.on_shift_click(parts)
        elif not p["shift"] and self.on_plain_click is not None:
            self.on_plain_click(parts)

    def _on_scroll(self, evt):
        if evt.inaxes is not self.ax or self.ax.get_navigate_mode():
            return
        self.pause_anim()
        f = SCROLL_FACTOR ** (-evt.step)
        anchor = self.pixel_parts(evt.x, evt.y)
        self.center = _zoom_about(self.center, anchor, f)
        self.span *= f
        self.on_view_changed()
        self.redraw(history_label="滚轮缩放")

    # ---------------- 键盘 ----------------
    def handle_key(self, k):
        if k in ("plus", "equal", "KP_Add"):
            self.pause_anim()
            self.span *= 0.5
            self.on_view_changed()
            self.redraw(history_label="按钮缩放")
        elif k in ("minus", "KP_Subtract"):
            self.pause_anim()
            self.span *= 2.0
            self.on_view_changed()
            self.redraw(history_label="按钮缩放")
        elif k in ("Left", "Right", "Up", "Down"):
            self.pause_anim()
            d = 0.1 * self.span
            dx, dy = {"Left": (-d, 0), "Right": (d, 0),
                      "Up": (0, d), "Down": (0, -d)}[k]
            self.set_view(mb.shift_center(self.center, dx, dy), self.span,
                          history_label="键盘平移")
        elif k in ("r", "R"):
            self.reset_view()
        elif k == "space":
            self.toggle_anim()
        else:
            return False
        return True


def _key_guard(widget):
    return isinstance(widget, (ttk.Entry, tk.Entry, ttk.Spinbox,
                               ttk.Combobox, tk.Text, ttk.Scale))


# ======================================================================
# Julia 窗口（单击弹出 / 轨迹动画）
# ======================================================================
class JuliaWindow(tk.Toplevel):
    PATHS = ["定点 c"] + list(mb.JULIA_PATHS) + ["自定义轨迹"]

    def __init__(self, master, c, cmap="jet", smooth=True, nx=600,
                 trajectory=None, path=None, on_close=None, on_track=None):
        super().__init__(master)
        self.title("Julia 集探索器")
        self.geometry("980x700")
        self.on_close = on_close
        self.on_track = on_track
        self.trajectory = [mb.c_parts(p) for p in (trajectory or [])]
        self.path = path or "定点 c"
        self.t = 0.0
        self.playing = False
        self._sync_guard = False
        self._step_delta = TRAJECTORY_STEP

        right = ttk.Frame(self, width=270, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ex = _Explorer(left, "julia", *JULIA_DEFAULT, cmap=cmap,
                            smooth=smooth, nx=nx, busy_cb=self._busy)
        self.ex.c = mb.c_parts(c)
        self.ex.status_lbl = None

        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure(".", font=("Times New Roman", 10))

        box = ttk.LabelFrame(right, text=" Julia 参数 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.lbl_cr = ttk.Label(box, width=31, anchor="w",
                                foreground="#1f5fbf")
        self.lbl_ci = ttk.Label(box, width=31, anchor="w",
                                foreground="#1f5fbf")
        ttk.Label(box, text="实部:").grid(row=0, column=0, sticky="w")
        ttk.Label(box, text="虚部:").grid(row=1, column=0, sticky="w")
        self.lbl_cr.grid(row=0, column=1, sticky="ew")
        self.lbl_ci.grid(row=1, column=1, sticky="ew")
        box.rowconfigure(0, minsize=18)
        box.rowconfigure(1, minsize=18)
        box.columnconfigure(1, weight=1)
        self._show_c()

        box = ttk.LabelFrame(right, text=" 渲染 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.var_auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text="迭代自动 (随深度)",
                        variable=self.var_auto,
                        command=self._opt).pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text="迭代上限:").pack(side=tk.LEFT)
        self.var_iter = tk.IntVar(value=100)
        sp = ttk.Spinbox(row, from_=1, to=100000, width=7,
                         textvariable=self.var_iter, command=self._iter_spin)
        sp.pack(side=tk.LEFT, padx=(4, 0))
        sp.bind("<Return>", lambda e: self._iter_spin())
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text="色图:").pack(side=tk.LEFT)
        cmb = ttk.Combobox(row, state="readonly", width=13, values=CMAPS)
        cmb.set(cmap)
        cmb.pack(side=tk.LEFT, padx=(4, 0))
        cmb.bind("<<ComboboxSelected>>",
                 lambda e: self._cmap(cmb.get()))

        box = ttk.LabelFrame(right, text=" 轨迹动画 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        head = ttk.Frame(box)
        head.pack(fill=tk.X)
        ttk.Label(head, text="轨迹类型").pack(side=tk.LEFT)
        HelpButton(
            head,
            "定点 c 不播放；预设轨迹沿单位圆、直线或实轴扫描。\n"
            "自定义轨迹按 Mandelbrot 上 Shift+单击的顺序连接所有点，"
            "并按弧长比例插值；少于两个点时不能播放。\n"
            "步长 t 是每帧推进的归一化进度，例如 0.01 表示约 100 帧一圈；"
            "速度 0 表示计算之间不等待。",
            title="轨迹动画帮助").pack(side=tk.RIGHT)
        self.cmb_path = ttk.Combobox(box, state="readonly", width=22,
                                     values=self.PATHS)
        self.cmb_path.set(self.path)
        self.cmb_path.pack(fill=tk.X, pady=(4, 0))
        self.cmb_path.bind("<<ComboboxSelected>>", self._path_changed)
        self.t_min, self.t_max = 0.0, 1.0
        self.tr = Transport(
            box, on_back=lambda: self._nudge(-1), on_play=self.toggle,
            on_play_reverse=self._toggle_play_reverse,
            on_fwd=lambda: self._nudge(1), on_reset=self.reset,
            prog_to=1000, speed_to=60, speed_default=12,
            speed_label='速度(帧/秒):', on_range=self._on_t_range)
        self.tr.pack(fill=tk.X, pady=(6, 2))
        self.tr.prog.configure(command=self._scrub)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text="步长 t:").pack(side=tk.LEFT)
        self.var_step = tk.DoubleVar(value=TRAJECTORY_STEP)
        sp = ttk.Spinbox(row, from_=0.0001, to=1.0, increment=0.001,
                         width=7, textvariable=self.var_step,
                         command=self._step_changed)
        sp.pack(side=tk.LEFT, padx=(4, 0))
        sp.bind("<Return>", lambda e: self._step_changed())
        sp.bind("<FocusOut>", lambda e: self._step_changed())
        self.lbl_t = ttk.Label(box, text="t = 0.000", foreground="#666666")
        self.lbl_t.pack(anchor="w", pady=(4, 0))

        box = ttk.LabelFrame(right, text=" 操作 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        ttk.Label(row, text="鼠标与快捷键").pack(side=tk.LEFT)
        HelpButton(
            row,
            "滚轮：以光标为中心缩放。\n"
            "右键拖动：框选矩形并放大到该区域。\n"
            "+/−：中心缩放；方向键：平移；R：复位视图；空格：播放/暂停。\n"
            "顶部视窗历史可后退/前进，恢复中心、宽度、迭代、网格等着色前的生成参数。\n"
            "matplotlib 工具栏的平移、框选缩放、回退、前进和保存保持可用。",
            title="Julia 操作帮助").pack(side=tk.RIGHT)
        self.info = InfoBox(right, " 当前状态 ", wrap=240)
        self.info.pack(fill=tk.X)
        self.ex.status_lbl = self.info

        self._drv = StepThread(self, self._step, self._apply,
                               lambda: 1000 / self.tr.speed.get()
                               if self.tr.speed.get() > 0 else 0,
                               on_busy=self._busy)
        self.ex.pause_anim = self.pause
        self.ex.toggle_anim = self.toggle
        self.ex.on_generation_changed = self._sync_generation_controls
        self.ex.history_extra = self._history_state
        self.ex.restore_history_extra = self._restore_history_state
        self.bind("<Key>", self._key)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._path_changed()

    # ---------------- 控件 ----------------
    def _busy(self, on):
        self.tr.set_busy(on)

    def _show_c(self):
        cr, ci = self.ex.c
        self.lbl_cr.config(text=cr)
        self.lbl_ci.config(text=ci)

    def _sync_generation_controls(self):
        self.var_auto.set(self.ex.auto_iter)
        self.var_iter.set(self.ex.iters_manual)
        self._show_c()

    def _history_state(self):
        return {"t": self.t, "path": self.path}

    def _restore_history_state(self, state):
        self.t = float(state.get("t", self.t))
        path = state.get("path", self.path)
        if path in self.PATHS:
            self.path = path
            self.cmb_path.set(path)
        self._sync_guard = True
        self.tr.prog.set(self.t * 1000)
        self._sync_guard = False
        self.lbl_t.config(text=f"t = {self.t:.3f}")
        self._notify_track()

    def _notify_track(self):
        if self.on_track is not None:
            self.on_track(tuple(self.ex.c))

    def _step_changed(self):
        try:
            step = float(self.var_step.get())
        except (ValueError, tk.TclError):
            step = 0.0
        if not 0 < step <= 1:
            step = TRAJECTORY_STEP
        self.var_step.set(step)
        self._step_delta = step

    def _opt(self):
        self.pause()
        self.ex.auto_iter = bool(self.var_auto.get())
        self.ex.redraw()

    def _iter_spin(self):
        self.var_auto.set(False)
        try:
            self.ex.iters_manual = max(1, int(self.var_iter.get()))
        except (ValueError, tk.TclError):
            return
        self._opt()

    def _cmap(self, name):
        self.ex.cmap_name = name
        self.ex.im.set_cmap(self.ex._make_cmap())
        self.ex.cbar.update_normal(self.ex.im)
        self.ex.canvas.draw_idle()
        self.ex._record_history(self.ex.snapshot(), "色图")

    def _key(self, evt):
        if _key_guard(evt.widget):
            return
        self.ex.handle_key(evt.keysym)

    # ---------------- 轨迹 ----------------
    def _path_fn(self):
        name = self.path
        if name == "定点 c":
            return None
        if name == "自定义轨迹":
            if not self.trajectory:
                return None
            return lambda t: mb.polyline_point(self.trajectory, t)
        return lambda t: mb.c_parts(mb.JULIA_PATHS[name](t))

    def _path_changed(self, _event=None):
        self.pause()
        self.path = self.cmb_path.get()
        fn = self._path_fn()
        can_animate = fn is not None and not (
            self.path == "自定义轨迹" and len(self.trajectory) < 2)
        self.tr.enable(can_animate)
        self.t = self.t_min
        if fn is not None:
            self._render_t()
        else:
            self._sync_guard = True
            self.tr.prog.set(self.t_min * 1000)
            self._sync_guard = False
            self.lbl_t.config(text=f"t = {self.t:.3f}")
            self.ex.redraw()

    def set_trajectory(self, points):
        self.pause()
        self.trajectory = [mb.c_parts(p) for p in points]
        if self.path == "自定义轨迹":
            self._path_changed()

    def _scrub(self, v):
        if self._sync_guard:
            return
        t = min(max(float(v) / 1000.0, self.t_min), self.t_max)
        if abs(t - self.t) < 1e-9:
            return
        self.pause()
        self.t = t
        self._render_t()

    def _on_t_range(self, lo, hi):
        low = min(max(int(round(lo)), 0), 999)
        high = min(max(int(round(hi)), low + 1), 1000)
        self.t_min, self.t_max = low / 1000.0, high / 1000.0
        self._sync_guard = True
        self.tr.set_range(low, high)
        self._sync_guard = False
        t = min(max(self.t, self.t_min), self.t_max)
        if abs(t - self.t) > 1e-9:
            self.t = t
            self._render_t()

    def _nudge(self, direction):
        if self._path_fn() is None:
            return
        self.pause()
        t = min(max(self.t + direction * self._step_delta,
                    self.t_min), self.t_max)
        if abs(t - self.t) > 1e-9:
            self.t = t
            self._render_t()

    def _render_t(self):
        fn = self._path_fn()
        if fn is None:
            return
        self.ex.c = fn(self.t)
        self._show_c()
        self._sync_guard = True
        self.tr.set_progress(self.t * 1000)
        self._sync_guard = False
        self.lbl_t.config(text=f"t = {self.t:.3f}")
        self._notify_track()
        self.ex.redraw()

    # ---------------- 播放 ----------------
    def toggle(self):
        if self.playing:
            self.pause()
        else:
            self.start()

    def _toggle_play_reverse(self):
        if self.playing:
            self.pause()
        else:
            self.start(reverse=True)

    def start(self, reverse=False):
        fn = self._path_fn()
        if (self.playing or fn is None or
                (self.path == "自定义轨迹" and len(self.trajectory) < 2)):
            return
        self._step_changed()
        self._direction = -1 if reverse else 1
        if reverse and self.t <= self.t_min:
            self.t = self.t_max
            self.tr.set_progress(self.t * 1000)
        elif not reverse and self.t >= self.t_max:
            self.t = self.t_min
            self.tr.set_progress(self.t * 1000)
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def reset(self):
        self.pause()
        self.t = self.t_min
        if self._path_fn() is None:
            self.tr.set_progress(0)
            self.ex.reset_view()
        else:
            self._render_t()

    def _step(self):
        width = self.t_max - self.t_min
        self.t = self.t_min + (
            (self.t - self.t_min + self._direction * self._step_delta) % width)
        fn = self._path_fn()
        snap = self.ex.snapshot()
        snap["c"] = fn(self.t)
        out, meta = self.ex.render_snap(snap)
        return self.t, out, meta, snap

    def _apply(self, r):
        t, out, meta, snap = r
        self.ex.c = snap["c"]
        snap["iters"] = int(meta["iters"])
        snap["ny"] = int(meta["ny"])
        self._show_c()
        self._sync_guard = True
        self.tr.set_progress(t * 1000)
        self._sync_guard = False
        self.lbl_t.config(text=f"t = {t:.3f}")
        self.ex._last = (out, meta, snap)
        self.ex.paint(out, meta, snap, f"Trajectory t={t:.3f}")
        self.ex._record_history(snap, f"轨迹 t={t:.3f}", group="轨迹动画")
        self._notify_track()

    def _close(self):
        self.pause()
        if self.on_close is not None:
            self.on_close(self)
        self.destroy()


# ======================================================================
# 主应用：Mandelbrot 探索器
# ======================================================================
class MandelbrotApp:
    def __init__(self, root):
        self.root = root
        root.title("Mandelbrot / Julia 集 — 右键框选缩放 · 单击弹出 Julia")
        root.geometry("1280x800")
        apply_theme(root)
        self.julia_wins = []
        self.traj = []
        self.tracked_window = None
        self.anim = "连续缩放"
        self.playing = False
        self.frame = 0
        self.n_min, self.n_max = 0, 240
        self._seek_gen = 0
        self._sync_guard = False
        self._play_snap = None
        self._anim_view = None

        self._build_ui()
        self.ex.on_plain_click = self._popup_julia
        self.ex.on_shift_click = self._pick_traj
        self.ex.pause_anim = self.pause
        self.ex.toggle_anim = self._toggle_play
        self._drv = StepThread(root, self._step_compute, self._step_apply,
                               lambda: 1000 / self.tr.speed.get()
                               if self.tr.speed.get() > 0 else 0,
                               on_busy=self._busy)
        root.bind("<Key>", self._key)
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.ex.redraw(history_label="初始视窗")

    def _build_ui(self):
        right = ttk.Frame(self.root, width=310)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        cv = tk.Canvas(right, highlightthickness=0)
        self._panel_cv = cv
        vsb = ttk.Scrollbar(right, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        panel = ttk.Frame(cv, padding=(8, 8, 10, 8))
        win = cv.create_window((0, 0), window=panel, anchor="nw")
        panel.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfig(win, width=e.width))
        cv.bind_all("<MouseWheel>", self._panel_wheel)
        panel.option_add("*TCombobox*Listbox*Font", ("Times New Roman", 10))
        style = ttk.Style(panel)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure(".", font=("Times New Roman", 10))

        left = ttk.Frame(self.root)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ex = _Explorer(left, "mandelbrot", *MAIN_DEFAULT,
                            busy_cb=self._busy)
        self.ex.on_view_changed = self._sync_view_entries
        self.ex.on_generation_changed = self._sync_generation_controls
        self.traj_line, = self.ex.ax.plot([], [], "o--", color="#ffffff",
                                          ms=4, lw=1.2)
        self.traj_marker, = self.ex.ax.plot(
            [], [], marker="*", ms=16, color="#ffdf00",
            markeredgecolor="#202020", linestyle="None")

        # ---- 视图 ----
        box = ttk.LabelFrame(panel, text=" 视图 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.var_cx, self.var_cy, self.var_span = (tk.StringVar()
                                                   for _ in range(3))
        for row, (label, var) in enumerate((("中心 x:", self.var_cx),
                                            ("中心 y:", self.var_cy),
                                            ("宽度 span:", self.var_span))):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w",
                                            pady=2)
            ent = ttk.Entry(box, textvariable=var, width=16)
            ent.grid(row=row, column=1, sticky="we", padx=(6, 0), pady=2)
            ent.bind("<Return>", lambda e: self._apply_view())
            ent.bind("<FocusOut>", lambda e: self._apply_view())
        ttk.Button(box, text="复位视图 (R)", command=self._reset_view).grid(
            row=3, column=0, columnspan=2, sticky="we", pady=(6, 0))
        box.columnconfigure(1, weight=1)
        self._sync_view_entries()

        # ---- 渲染 ----
        box = ttk.LabelFrame(panel, text=" 渲染 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.var_auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text="迭代自动 (随缩放深度增长)",
                        variable=self.var_auto,
                        command=self._opt).grid(row=0, column=0,
                                                columnspan=2, sticky="w")
        ttk.Label(box, text="迭代上限:").grid(row=1, column=0, sticky="w",
                                             pady=(4, 0))
        self.var_iter = tk.IntVar(value=100)
        sp = ttk.Spinbox(box, from_=1, to=100000, width=8,
                         textvariable=self.var_iter, command=self._iter_spin)
        sp.grid(row=1, column=1, sticky="w", padx=(6, 0), pady=(4, 0))
        sp.bind("<Return>", lambda e: self._iter_spin())
        ttk.Label(box, text="分辨率 nx:").grid(row=2, column=0, sticky="w",
                                              pady=(4, 0))
        self.var_nx = tk.IntVar(value=700)
        sp = ttk.Spinbox(box, from_=100, to=1600, increment=50, width=8,
                         textvariable=self.var_nx, command=self._opt)
        sp.grid(row=2, column=1, sticky="w", padx=(6, 0), pady=(4, 0))
        sp.bind("<Return>", lambda e: self._opt())
        self.var_smooth = tk.BooleanVar(value=True)
        ttk.Checkbutton(box, text="平滑着色", variable=self.var_smooth,
                        command=self._opt).grid(row=3, column=0,
                                                columnspan=2, sticky="w",
                                                pady=(4, 0))
        ttk.Label(box, text="色图:").grid(row=4, column=0, sticky="w",
                                         pady=(4, 0))
        cmb = ttk.Combobox(box, state="readonly", width=14, values=CMAPS)
        cmb.current(0)
        cmb.grid(row=4, column=1, sticky="w", padx=(6, 0), pady=(4, 0))
        cmb.bind("<<ComboboxSelected>>", lambda e: self._cmap(cmb.get()))
        row = ttk.Frame(box)
        row.grid(row=5, column=0, columnspan=2, sticky="we", pady=(4, 0))
        ttk.Label(row, text="渲染说明").pack(side=tk.LEFT)
        HelpButton(
            row,
            "集内点显示为黑色。迭代自动开启时，上限随缩放深度增长。\n"
            "float64 层优先使用可用的 PyTorch CUDA，否则自动使用 NumPy；"
            "double-double 与任意精度定点层始终使用 NumPy。\n"
            "任意精度层会自动降低网格上限以控制大整数计算量。",
            title="渲染帮助").pack(side=tk.RIGHT)

        # ---- 动画 ----
        box = ttk.LabelFrame(panel, text=" 动画 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.cmb_anim = ttk.Combobox(box, state="readonly", width=22,
                                     values=("连续缩放", "迭代生长"))
        self.cmb_anim.current(0)
        self.cmb_anim.pack(fill=tk.X)
        self.cmb_anim.bind("<<ComboboxSelected>>", self._anim_changed)
        self.tr = Transport(
            box, on_back=lambda: self._step_frame(-1), on_play=self._toggle_play,
            on_play_reverse=self._toggle_play_reverse,
            on_fwd=lambda: self._step_frame(1), on_reset=self.reset,
            prog_to=240, speed_to=60, speed_default=4,
            speed_label='速度(帧/秒):', on_range=self._on_frame_range)
        self.tr.pack(fill=tk.X, pady=(6, 0))
        self.tr.prog.configure(command=self._on_frame_slide)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row, text="动画说明").pack(side=tk.LEFT)
        HelpButton(
            row,
            "连续缩放以当前视图中心逐帧放大，迭代上限随深度自动增长。\n"
            "迭代生长先计算完整逃逸图，再逐步提高可见迭代次数。\n"
            "速度 0 表示计算之间不等待；空格可播放或暂停。",
            title="动画帮助").pack(side=tk.RIGHT)

        # ---- Julia 轨迹 ----
        box = ttk.LabelFrame(panel, text=" Julia 轨迹 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        head = ttk.Frame(box)
        head.pack(fill=tk.X)
        ttk.Label(head, text="轨迹点").pack(side=tk.LEFT)
        HelpButton(
            head,
            "Shift+单击 Mandelbrot 图像可依次追加任意多个轨迹点。\n"
            "打开轨迹 Julia 动画后，c 按这些点的顺序沿折线运动。\n"
            "清空会同时移除图中的折线，并禁用已打开的自定义轨迹播放。",
            title="轨迹点帮助").pack(side=tk.RIGHT)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        self.lbl_traj_count = ttk.Label(row, text="轨迹点: 0")
        self.lbl_traj_count.pack(side=tk.LEFT)
        ttk.Button(row, text="清空轨迹", command=self._clear_traj).pack(
            side=tk.RIGHT)
        lf = ttk.Frame(box)
        lf.pack(fill=tk.X, pady=(4, 0))
        sb = ttk.Scrollbar(lf, orient="vertical")
        self.traj_list = tk.Listbox(lf, height=5, yscrollcommand=sb.set,
                                    font=("Times New Roman", 9))
        self.traj_list.pack(side=tk.LEFT, fill=tk.X, expand=True)
        sb.config(command=self.traj_list.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        ttk.Button(box, text="打开轨迹 Julia 动画",
                   command=self._open_traj_win).pack(fill=tk.X, pady=(6, 0))

        # ---- 操作 ----
        box = ttk.LabelFrame(panel, text=" 操作 ", padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        ttk.Label(row, text="鼠标与快捷键").pack(side=tk.LEFT)
        HelpButton(
            row,
            "单击：弹出该点 c 的 Julia 集窗口。\n"
            "Shift+单击：向 Julia 轨迹追加点，不限点数。\n"
            "滚轮：以光标为中心缩放；右键拖动：框选并放大到矩形区域。\n"
            "+/−：中心缩放；方向键：平移；R：复位视图；空格：播放/暂停。\n"
            "顶部视窗历史可后退/前进，恢复高精度中心/宽度、迭代、网格与 Julia c。\n"
            "matplotlib 工具栏的平移、框选缩放、回退、前进、子图和保存保持可用。",
            title="Mandelbrot 操作帮助").pack(side=tk.RIGHT)

        self.info = InfoBox(panel, " 当前状态 ", wrap=270)
        self.info.pack(fill=tk.X)
        self.ex.status_lbl = self.info

    def _panel_wheel(self, evt):
        w = evt.widget
        while w is not None:
            if w is self._panel_cv:
                self._panel_cv.yview_scroll(int(-evt.delta / 120), "units")
                return "break"
            w = getattr(w, "master", None)
        return None

    def _busy(self, on):
        self.tr.set_busy(on)

    # ---------------- 视图 / 渲染控件 ----------------
    def _sync_view_entries(self):
        self.var_cx.set(self.ex.center[0])
        self.var_cy.set(self.ex.center[1])
        self.var_span.set(f"{self.ex.span:.12g}")

    def _sync_generation_controls(self):
        self.var_auto.set(self.ex.auto_iter)
        self.var_iter.set(self.ex.iters_manual)
        self.var_nx.set(self.ex.nx)
        self.var_smooth.set(self.ex.smooth)
        self._sync_view_entries()

    def _apply_view(self):
        try:
            cx = str(Decimal(self.var_cx.get()))
            cy = str(Decimal(self.var_cy.get()))
            span = float(self.var_span.get())
        except (InvalidOperation, ValueError):
            messagebox.showerror("参数错误", "中心须为合法数字，宽度须为正数。")
            self._sync_view_entries()
            return
        if span <= 0:
            messagebox.showerror("参数错误", "宽度 span 须为正数。")
            self._sync_view_entries()
            return
        if [cx, cy] == self.ex.center and span == self.ex.span:
            return
        self.pause()
        self.ex.set_view([cx, cy], span, history_label="输入视窗")
        self._sync_view_entries()

    def _reset_view(self):
        self.ex.reset_view()
        self._sync_view_entries()

    def _opt(self):
        self.pause()
        self.ex.auto_iter = bool(self.var_auto.get())
        self.ex.smooth = bool(self.var_smooth.get())
        try:
            self.ex.nx = max(16, int(self.var_nx.get()))
        except (ValueError, tk.TclError):
            pass
        self.ex.redraw(history_label="渲染参数")
        self._sync_view_entries()

    def _iter_spin(self):
        self.var_auto.set(False)
        try:
            self.ex.iters_manual = max(1, int(self.var_iter.get()))
        except (ValueError, tk.TclError):
            return
        self._opt()

    def _cmap(self, name):
        self.ex.cmap_name = name
        self.ex.im.set_cmap(self.ex._make_cmap())
        self.ex.cbar.update_normal(self.ex.im)
        self.ex.canvas.draw_idle()
        self.ex._record_history(self.ex.snapshot(), "色图")

    def _key(self, evt):
        if _key_guard(evt.widget):
            return
        if self.ex.handle_key(evt.keysym):
            self._sync_view_entries()

    # ---------------- Julia 弹窗 / 轨迹 ----------------
    def _close_julia(self, win):
        if win in self.julia_wins:
            self.julia_wins.remove(win)
        if self.tracked_window is win:
            self.tracked_window = None
            self._clear_marker()

    def _popup_julia(self, parts):
        w = JuliaWindow(self.root, parts, cmap=self.ex.cmap_name,
                        smooth=self.ex.smooth,
                        on_close=self._close_julia)
        self.julia_wins.append(w)

    def _refresh_traj_list(self):
        self.traj_list.delete(0, tk.END)
        for i, (cr, ci) in enumerate(self.traj):
            self.traj_list.insert(tk.END, f"{i}: {cr[:22]}  {ci[:22]}i")
        self.lbl_traj_count.config(text=f"轨迹点: {len(self.traj)}")

    def _sync_open_trajectories(self):
        for w in self.julia_wins:
            if w.path == "自定义轨迹":
                w.set_trajectory(self.traj)

    def _pick_traj(self, parts):
        self.traj.append(tuple(parts))
        self._refresh_traj_list()
        self._sync_open_trajectories()
        self._draw_traj()

    def _clear_traj(self):
        self.traj = []
        self._refresh_traj_list()
        self._sync_open_trajectories()
        self._draw_traj()
        self.tracked_window = None
        self._clear_marker()

    def _draw_traj(self):
        if self.traj:
            xs = [float(p[0]) for p in self.traj]
            ys = [float(p[1]) for p in self.traj]
            self.traj_line.set_data(xs, ys)
            self.traj_line.set_linestyle("--" if len(xs) > 1 else "None")
            self.traj_line.set_marker("o")
        else:
            self.traj_line.set_data([], [])
        self.ex.canvas.draw_idle()

    def _track_marker(self, parts):
        self.traj_marker.set_data([float(parts[0])], [float(parts[1])])
        self.ex.canvas.draw_idle()

    def _clear_marker(self):
        self.traj_marker.set_data([], [])
        self.ex.canvas.draw_idle()

    def _open_traj_win(self):
        if not self.traj:
            messagebox.showinfo("轨迹", "请先 Shift+单击图像添加轨迹点。")
            return
        w = JuliaWindow(self.root, self.traj[0], cmap=self.ex.cmap_name,
                        smooth=self.ex.smooth, trajectory=self.traj,
                        path="自定义轨迹", on_close=self._close_julia,
                        on_track=self._track_marker)
        self.julia_wins.append(w)
        self.tracked_window = w

    # ---------------- 主窗口动画 ----------------
    def _anim_changed(self, _event=None):
        self.pause()
        self._seek_gen += 1
        self.tr.set_busy(False)
        self.anim = self.cmb_anim.get()
        self.ex._growth_cache = None
        self._prepare_animation(force=True)
        self.ex.redraw(history_label="动画设置")

    def _prepare_animation(self, force=False):
        view = (tuple(self.ex.center), self.ex.span)
        if force or self._play_snap is None or self._anim_view != view:
            self.frame = 0
            self._zoom0 = (tuple(self.ex.center), self.ex.span)
            self._play_snap = self.ex.snapshot()
            self._anim_view = view
            self.tr.set_progress(self.frame)

    def _compute_frame(self, k):
        if self.anim == "迭代生长":
            snap = self._play_snap
            key = tuple(sorted((name, str(value)) for name, value in snap.items()))
            cache = self.ex._growth_cache
            if cache is None or cache[0] != key:
                out, meta = self.ex.render_snap(snap)
                self.ex._growth_cache = (key, out, meta)
            _, out, meta = self.ex._growth_cache
            clipped = np.where(out <= k, out, np.inf)
            return k, clipped, meta, snap, f"Iteration growth {k}/{meta['iters']}"
        snap = dict(self._play_snap)
        snap["center"], snap["span"] = self._zoom0
        snap["span"] *= ZOOM_FACTOR ** (-k)
        snap["span_text"] = repr(float(snap["span"]))
        if snap["span"] < 1e-290:
            return None
        if self.ex.auto_iter:
            snap["iters"] = None
        out, meta = self.ex.render_snap(snap)
        return k, out, meta, snap, f"Zoom step {k}"

    def _apply_frame(self, result):
        if result is None:
            self.tr.set_busy(False)
            return
        k, out, meta, snap, note = result
        self.frame = k
        self.ex.center = list(snap["center"])
        self.ex.span = snap["span"]
        snap["iters"] = int(meta["iters"])
        snap["ny"] = int(meta["ny"])
        self._anim_view = (tuple(self.ex.center), self.ex.span)
        self.tr.set_progress(k)
        self._sync_view_entries()
        self.ex._last = (out, meta, snap)
        self.ex.paint(out, meta, snap, note)
        self.ex._record_history(snap, note, group="主动画")

    def _toggle_play(self):
        if self.playing:
            self.pause()
        else:
            self.start()

    def _toggle_play_reverse(self):
        if self.playing:
            self.pause()
        else:
            self.start(reverse=True)

    def start(self, reverse=False):
        if self.playing:
            return
        self._prepare_animation()
        if self.anim == "迭代生长":
            self._growth_n = self._play_snap["iters"]
        limit = min(self.n_max, self._growth_n) if self.anim == "迭代生长" \
            else self.n_max
        self._direction = -1 if reverse else 1
        if reverse and self.frame <= self.n_min:
            self.frame = limit
            self.tr.set_progress(self.frame)
        elif not reverse and self.frame >= limit:
            self.frame = self.n_min
            self.tr.set_progress(self.frame)
        self._wn = self.frame
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def reset(self):
        self.pause()
        self._seek_gen += 1
        self.tr.set_busy(False)
        self.ex._growth_cache = None
        self._prepare_animation(force=True)
        self.ex.redraw(history_label="重播动画")

    def _step_compute(self):
        limit = min(self.n_max, self._growth_n) if self.anim == "迭代生长" \
            else self.n_max
        self._numerical_end = False
        if self._direction > 0:
            if self._wn >= limit:
                return self._compute_frame(limit)
            next_frame = self._wn + 1
        else:
            if self._wn <= self.n_min:
                return self._compute_frame(self.n_min)
            next_frame = self._wn - 1
        result = self._compute_frame(next_frame)
        if result is None:
            self._numerical_end = True
            self._wn = next_frame - self._direction
            return self._compute_frame(self._wn) if self._wn >= 0 else None
        self._wn = next_frame
        return result

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        self._apply_frame(result)
        limit = min(self.n_max, self._growth_n) if self.anim == "迭代生长" \
            else self.n_max
        if self.frame >= limit or self.frame <= self.n_min or self._numerical_end:
            self.pause()

    def _seek_frame(self, target):
        self._prepare_animation()
        limit = min(self.n_max, self._growth_n) if self.anim == "迭代生长" \
            else self.n_max
        target = min(max(int(round(target)), self.n_min), limit)
        if target == self.frame:
            return
        self.pause()
        self._seek_gen += 1
        gen = self._seek_gen
        self.tr.set_busy(True)
        async_call(self.root, lambda: self._compute_frame(target),
                   lambda result: self._seek_done(gen, result))

    def _seek_done(self, gen, result):
        if gen != self._seek_gen:
            return
        self._apply_frame(result)
        self.tr.set_busy(False)

    def _step_frame(self, delta):
        self._seek_frame(self.frame + delta)

    def _on_frame_slide(self, value):
        if self._sync_guard:
            return
        target = int(round(float(value)))
        if target != self.frame:
            self._seek_frame(target)

    def _on_frame_range(self, lo, hi):
        low = max(int(round(lo)), 0)
        high = max(int(round(hi)), low + 1)
        self.n_min, self.n_max = low, high
        self._sync_guard = True
        self.tr.set_range(low, high)
        self._sync_guard = False
        if not low <= self.frame <= high:
            self._seek_frame(min(max(self.frame, low), high))

    # ---------------- 关闭 ----------------
    def _on_close(self):
        self.pause()
        for w in list(self.julia_wins):
            w._close()
        self.root.destroy()


def main():
    root = tk.Tk()
    MandelbrotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()