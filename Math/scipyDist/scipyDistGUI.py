# -*- coding: utf-8 -*-
"""scipyDistAni — scipy 概率分布演示视图（tkinter + matplotlib，配套 scipyDist.py）。

三级选择（主类 连续/离散 → 类别 形态族 → 分布函数），当前分布的 PDF 曲线叠加
随机采样直方图（可开关）。对每个分布参数提供四种角色（模式 + 文本框录入）：
  静态  —— 单值，全图固定；
  多线  —— 逗号分隔多值，笛卡尔积成同一子图内的多条曲线（图例区分）；
  子图  —— 逗号分隔多值，笛卡尔积成网格单元格；
  动图  —— "a,b,n"：从 a 到 b，n 默认是步长的绝对值；b<a 时反向，
          若 n>abs(b-a)，则 n 表示步数。
子图单元格数 = 各子图参数值数之积；据此给出视觉协调的网格布局候选（布局下拉）。
非对比参数（采样数 / 种子 / x 区间 / 网格点数 / hist 区间 / bins / 直方图样式）
放在可折叠面板。重计算放工作线程（StepThread / async_call），UI 线程只绘图。

运行：python scipyDistGUI.py
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import scipyDist as sd
from uiKit import (Transport, PlotPane, InfoBox, StepThread, async_call,
                   CascadingComboBox, HelpButton, apply_theme, FONT_UI)

ROLES = ('静态', '多线', '子图', '动图')
ROLE_KEY = {'静态': 'static', '多线': 'line', '子图': 'sub', '动图': 'anim'}


def _animation_values(a, b, n):
    """按 a,b,n 生成扫描序列；b<a 自动反向，n>跨度时按步数等分。"""
    if not np.isfinite((a, b, n)).all() or n <= 0:
        raise ValueError('动图参数需为 a,b,n，且 n>0')
    distance = abs(b - a)
    if distance == 0:
        return np.array([a], dtype=float)
    if n > distance:
        count = int(round(n))
        if count < 2:
            raise ValueError('动图步数至少为 2')
        return np.linspace(a, b, count)
    step = abs(n) if b > a else -abs(n)
    count = int(np.floor(distance / abs(n) + 1e-12)) + 1
    values = a + step * np.arange(count, dtype=float)
    if not len(values) or not np.isclose(values[-1], b):
        values = np.append(values, b)
    return values


def _parse_list(text):
    """逗号/空格分隔的一串浮点值；空或非法抛 ValueError。"""
    parts = [p for p in text.replace('，', ',').split(',') if p.strip()]
    if not parts:
        raise ValueError('至少需要一个数值')
    return [float(p) for p in parts]


class App:
    def __init__(self, root):
        self.root = root
        root.title('scipy 概率分布演示 — PDF / 采样直方图 / 参数多线·子图·动图')
        root.geometry('1280x820')
        root.minsize(1000, 640)
        apply_theme(root)

        self.catalog = sd.catalog()
        self.main_class = self.catalog[0][0]
        self.family = None
        self.dist_name = None
        self.doc = None
        self.plan = None
        self.axes = []            # 2D list [rows][cols] of matplotlib axes
        self.grid_shape = (0, 0)
        self.anim_cur = 0.0
        self.anim_values = np.empty(0, dtype=float)
        self.playing = False
        self._seek_gen = 0
        self._anim_idx = 0
        self._snap = None
        self._rows = {}           # param name -> {'mode':..,'ent':..}
        self.ex = {}              # 非对比参数输入控件

        self._build_ui()
        self._drv = StepThread(root, self._step_compute, self._step_apply,
                               lambda: (1000.0 / self.tr.speed.get()
                                        if self.tr.speed.get() > 0 else 0.0),
                               on_busy=self.tr.set_busy)
        self._on_catalog_changed()
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    # ------------------------------------------------------------------
    def _build_ui(self):
        right_outer = ttk.Frame(self.root, width=344, padding=(8, 8, 10, 8))
        right_outer.pack(side=tk.RIGHT, fill=tk.Y)
        right_outer.pack_propagate(False)
        right_outer.option_add('*TCombobox*Listbox*Font',
                               ('Times New Roman', 10))
        panel = self.panel = ttk.Frame(right_outer)
        panel.pack(fill=tk.BOTH, expand=True)
        style = ttk.Style(panel)
        try:
            style.theme_use('vista')
        except tk.TclError:
            pass
        style.configure('.', font=('Times New Roman', 10))

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(8.0, 7.0))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas

        # ---- 三级选择 ----
        box = ttk.LabelFrame(panel, text=' 分布类别 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.selector = CascadingComboBox(
            box, self.catalog, on_change=self._on_catalog_changed,
            labels=('主类', '类别', '分布函数'), widths=(22, 22, 22))
        self.selector.pack(fill=tk.X)
        ttk.Button(box, text='生成绘图代码',
                   command=self.show_plot_code).pack(anchor='e', pady=(4, 0))
        box.columnconfigure(1, weight=1)

        # ---- 分布参数（角色 + 值） ----
        box = ttk.LabelFrame(panel, text=' 分布参数 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(head, text='参数角色').pack(side=tk.LEFT)
        HelpButton(
            head,
            '每个参数选择一种方案：静态填单值；多线或子图用逗号分隔多个值；'
            '动图填 a,b,n。n 是步长绝对值，b<a 时反向；'
            '若 n>abs(b-a)，则 n 为步数。至多一个参数设为动图。',
            title='分布参数帮助').pack(side=tk.RIGHT)
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)
        ttk.Button(box, text='应用参数', command=self._apply_params).pack(
            fill=tk.X, pady=(6, 0))

        # ---- 绘图设置 ----
        self._build_plot_options(panel)

        # ---- 子图布局 ----
        box = ttk.LabelFrame(panel, text=' 子图布局 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(box, text='布局:').grid(row=0, column=0, sticky='w')
        self.cmb_layout = ttk.Combobox(box, state='readonly', width=14)
        self.cmb_layout.grid(row=0, column=1, sticky='we', padx=(6, 0))
        self.cmb_layout.bind('<<ComboboxSelected>>', lambda e: self.redraw())
        self.lbl_cells = ttk.Label(box, text='单元格 1', foreground='#666666')
        self.lbl_cells.grid(row=0, column=2, sticky='w', padx=(8, 0))
        box.columnconfigure(1, weight=1)

        # ---- 可折叠：非对比参数 ----
        self.exp_open = tk.BooleanVar(value=False)
        box = ttk.LabelFrame(panel, text=' 非对比参数（采样 / 区间 / 直方图） ',
                             padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        ttk.Checkbutton(box, text='展开高级选项', variable=self.exp_open,
                        command=self._toggle_extra).pack(anchor='w')
        self.extra = ttk.Frame(box)
        self._build_extra(box)

        # ---- 动画控制 ----
        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset_anim,
                            prog_to=100, speed_to=30, speed_default=8,
                            speed_label='速度(帧/秒):',
                            show_from=False, show_to=False)
        self.tr.pack(fill=tk.X, pady=(0, 6))
        self.tr.prog.configure(command=self._on_anim_slide)
        self.lbl_anim = ttk.Label(self.tr, text='动图参数：无',
                                  font=('Times New Roman', 10, 'bold'))
        self.lbl_anim.pack(fill=tk.X, pady=(6, 0))

        # ---- 说明 ----
        self.info = InfoBox(panel, ' 当前分布 ')
        self.info.pack(fill=tk.X)

    def _build_plot_options(self, panel):
        box = ttk.LabelFrame(panel, text=' 绘图设置 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.var_hist = tk.BooleanVar(value=True)
        self.var_x_auto = tk.BooleanVar(value=True)
        self.var_hist_auto = tk.BooleanVar(value=True)
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        self.chk_hist = ttk.Checkbutton(
            row, text='显示采样直方图', variable=self.var_hist,
            command=self._hist_changed)
        self.chk_hist.pack(side=tk.LEFT)
        ttk.Label(row, text='bins:').pack(side=tk.LEFT, padx=(8, 2))
        self.ex['bins'] = ttk.Spinbox(row, from_=2, to=500, width=7)
        self.ex['bins'].set('50')
        self.ex['bins'].pack(side=tk.LEFT)
        self.ex['bins'].bind('<Return>', lambda ev: self.redraw())
        self.ex['bins'].bind('<FocusOut>', lambda ev: self.redraw())
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(3, 0))
        self.chk_x_auto = ttk.Checkbutton(
            row, text='公共 x 区间自动', variable=self.var_x_auto,
            command=self._range_changed)
        self.chk_x_auto.pack(side=tk.LEFT)
        ttk.Label(row, text='min', foreground='#666666').pack(
            side=tk.LEFT, padx=(6, 2))
        self.ex['xlo'] = ttk.Entry(row, width=8)
        self.ex['xlo'].pack(side=tk.LEFT)
        ttk.Label(row, text='max', foreground='#666666').pack(
            side=tk.LEFT, padx=(4, 2))
        self.ex['xhi'] = ttk.Entry(row, width=8)
        self.ex['xhi'].pack(side=tk.LEFT)
        for key in ('xlo', 'xhi'):
            self.ex[key].bind('<Return>', lambda ev: self.redraw())
            self.ex[key].bind('<FocusOut>', lambda ev: self.redraw())

    def _build_extra(self, box):
        f = self.extra
        for key, lab, default in (('N', '采样数 N', '20000'),
                                  ('grid', 'x 网格点数', '600'),
                                  ('seed', '随机种子', '0')):
            r = ttk.Frame(f)
            r.pack(fill=tk.X, pady=1)
            ttk.Label(r, text=lab + ':', width=12, anchor='e').pack(
                side=tk.LEFT)
            e = ttk.Entry(r, width=12)
            e.insert(0, default)
            e.pack(side=tk.LEFT, padx=(4, 0))
            e.bind('<Return>', lambda ev: self.redraw())
            e.bind('<FocusOut>', lambda ev: self.redraw())
            self.ex[key] = e
        ttk.Separator(f, orient=tk.HORIZONTAL).pack(
            fill=tk.X, pady=(4, 2))
        r = ttk.Frame(f)
        r.pack(fill=tk.X, pady=1)
        self.chk_hist_auto = ttk.Checkbutton(
            r, text='hist 区间自动（跟随 x）', variable=self.var_hist_auto,
            command=self._range_changed)
        self.chk_hist_auto.pack(side=tk.LEFT)
        ttk.Label(r, text='min', foreground='#666666').pack(
            side=tk.LEFT, padx=(6, 2))
        self.ex['hlo'] = ttk.Entry(r, width=8)
        self.ex['hlo'].pack(side=tk.LEFT)
        ttk.Label(r, text='max', foreground='#666666').pack(
            side=tk.LEFT, padx=(4, 2))
        self.ex['hhi'] = ttk.Entry(r, width=8)
        self.ex['hhi'].pack(side=tk.LEFT)
        for key in ('hlo', 'hhi'):
            self.ex[key].bind('<Return>', lambda ev: self.redraw())
            self.ex[key].bind('<FocusOut>', lambda ev: self.redraw())
        self.hist_widgets = [self.chk_hist, self.chk_hist_auto,
                             self.ex['bins'], self.ex['hlo'], self.ex['hhi']]

    def _hist_changed(self):
        self._sync_plot_states()
        self.redraw()

    def _range_changed(self):
        self._sync_plot_states()
        self.redraw()

    def _sync_plot_states(self):
        discrete = self.doc is not None and self.doc.discrete
        show_hist = self.var_hist.get() and not discrete
        for key in ('xlo', 'xhi'):
            self.ex[key].state(['disabled'] if self.var_x_auto.get()
                               else ['!disabled'])
        for key in ('hlo', 'hhi'):
            self.ex[key].state(['disabled'] if self.var_hist_auto.get()
                               or not show_hist else ['!disabled'])
        self.ex['bins'].state(['disabled'] if not show_hist else ['!disabled'])
        self.chk_hist_auto.state(['disabled'] if not show_hist else ['!disabled'])

    def _toggle_extra(self):
        if self.exp_open.get():
            self.extra.pack(fill=tk.X, pady=(4, 0))
        else:
            self.extra.pack_forget()

    # ------------------------------------------------------------------
    # 三级选择联动
    # ------------------------------------------------------------------
    def _on_catalog_changed(self, _path=None):
        self.main_class, self.family, self.dist_name = self.selector.path
        self._on_dist_changed()

    def _on_dist_changed(self, _e=None):
        self.dist_name = self.selector.value or self.dist_name
        if not self.dist_name:
            return
        self.doc = sd.describe(self.dist_name)
        hist_state = ['disabled'] if self.doc.discrete else ['!disabled']
        for widget in self.hist_widgets:
            widget.state(hist_state)
        self._sync_plot_states()
        self._build_param_panel()
        self._apply_params(silent=True)

    def _build_param_panel(self):
        for w in self.param_frame.winfo_children():
            w.destroy()
        self._rows = {}
        if self.doc is None or not self.doc.ok or self.doc.defaults is None:
            self.plan = None
            self.info.set(f'{self.dist_name}：自动默认参数求解失败，请另选分布。')
            ttk.Label(self.param_frame,
                      text='该分布自动默认参数求解失败，请另选分布。',
                      foreground='#b00020', wraplength=300).pack(anchor='w')
            return
        defaults = self.doc.defaults      # shapes + (loc, scale)
        for row, p in enumerate(self.doc.params):
            r = ttk.Frame(self.param_frame)
            r.pack(fill=tk.X, pady=1)
            ttk.Label(r, text=p, width=8, anchor='w').pack(side=tk.LEFT)
            cmb = ttk.Combobox(r, state='readonly', width=6, values=list(ROLES))
            cmb.set('静态')
            cmb.pack(side=tk.LEFT, padx=(2, 4))
            e = ttk.Entry(r, width=16)
            e.insert(0, f'{defaults[row]:g}')
            e.pack(side=tk.LEFT, fill=tk.X, expand=True)
            e.bind('<Return>', lambda ev: self._apply_params())
            e.bind('<FocusOut>', lambda ev: self._apply_params())
            cmb.bind('<<ComboboxSelected>>',
                     lambda ev, pn=p, c=cmb, en=e: self._on_mode(pn, c, en))
            self._rows[p] = {'mode': cmb, 'ent': e}

    def _on_mode(self, pname, cmb, ent):
        chosen = cmb.get()
        role = ROLE_KEY[chosen]
        if role == 'anim':
            other = [p for p, r in self._rows.items()
                     if p != pname and ROLE_KEY.get(r['mode'].get()) == 'anim']
            if other:
                messagebox.showinfo(
                    '至多一个动图参数',
                    f'参数 {other[0]} 已是动图。请先把它改回其它角色。')
                cmb.set('静态')
                return
        cur = ent.get()
        try:
            v = float(cur.split(',')[0])
        except ValueError:
            v = 1.0
        if role == 'anim':
            ent.delete(0, tk.END)
            ent.insert(0, f'{v:g},{v + 1:g},1')
        elif role in ('line', 'sub'):
            ent.delete(0, tk.END)
            ent.insert(0, f'{v:g},{v + 1:g},{v + 2:g}')
        self._apply_params()

    # ------------------------------------------------------------------
    # 组合方案
    # ------------------------------------------------------------------
    def _collect(self):
        if self.doc is None or self.doc.defaults is None:
            return None
        roles, values = {}, {}
        self.anim_values = np.empty(0, dtype=float)
        for p, r in self._rows.items():
            role = ROLE_KEY.get(r['mode'].get(), 'static')
            roles[p] = role
            vals = _parse_list(r['ent'].get())
            if role == 'anim':
                if len(vals) < 2:
                    raise ValueError(f'动图参数 {p} 需填写 a,b,n')
                if len(vals) > 3:
                    raise ValueError(f'动图参数 {p} 只能填写 a,b,n')
                a, b = vals[:2]
                n = vals[2] if len(vals) == 3 else 1.0
                self.anim_values = _animation_values(a, b, n)
                values[p] = (a, b)
            elif role in ('line', 'sub'):
                values[p] = vals
            else:
                values[p] = vals[0]
        return sd.compose_plan(self.doc.params, roles, values)

    def _apply_params(self, silent=False):
        try:
            plan = self._collect()
        except ValueError as exc:
            if not silent:
                messagebox.showerror('参数错误', str(exc))
            return
        if plan is None:
            return
        self.plan = plan
        self._sync_anim_controls()
        self._sync_layout_options()
        self.redraw()

    def _sub_count(self):
        return len(self.plan.cells) if self.plan else 1

    def _sync_layout_options(self):
        n = self._sub_count()
        labels = [f'{r}×{c}' for r, c in sd.layout_options(n)]
        cur = self.cmb_layout.get()
        self.cmb_layout['values'] = labels
        if labels:
            self.cmb_layout.set(cur if cur in labels else labels[0])
        nc = len(self.plan.curves) if self.plan else 1
        self.lbl_cells.config(text=f'单元格 {n} · 曲线 {nc}')

    def _sync_anim_controls(self):
        if self.plan and self.plan.has_anim:
            _p, lo, hi = self.plan.anim
            if not min(lo, hi) <= self.anim_cur <= max(lo, hi):
                self.anim_cur = self.anim_values[0]
            self.tr.set_range(lo, hi)
            self.tr.set_progress(self.anim_cur)
            self.tr.enable(True)
            self.lbl_anim.config(
                text=f'动图参数：{self.plan.anim[0]}：{lo:g} → {hi:g}'
                     f'（{len(self.anim_values)} 个位置）')
        else:
            self.tr.enable(False)
            self.anim_cur = 0.0
            self.lbl_anim.config(text='动图参数：无（静态图）')

    # ------------------------------------------------------------------
    # 帧数据（纯计算，工作线程）
    # ------------------------------------------------------------------
    def _ri(self, key, default, lo, hi):
        try:
            return max(lo, min(hi, int(float(self.ex[key].get()))))
        except (ValueError, KeyError, tk.TclError):
            return default

    def _rf(self, key, default):
        try:
            return float(self.ex[key].get())
        except (ValueError, KeyError, tk.TclError):
            return default

    def _snap_inputs(self):
        """UI 线程读取全部非对比输入 → 纯 dict，供工作线程 _frame 使用。"""
        return dict(
            name=self.dist_name, discrete=self.doc.discrete, plan=self.plan,
            show_hist=self.var_hist.get(),
            x_auto=self.var_x_auto.get(),
            hist_auto=self.var_hist_auto.get(),
            grid=self._ri('grid', 600, 50, 5000),
            N=self._ri('N', 20000, 10, 2_000_000),
            bins=self._ri('bins', 50, 2, 500),
            seed=self._ri('seed', 0, -10**9, 10**9),
            xlo=self._rf('xlo', -5.0), xhi=self._rf('xhi', 5.0),
            hlo=self._rf('hlo', 0.0), hhi=self._rf('hhi', 0.0))

    def _frame(self, inp, anim_val):
        """纯计算：只用 inp(dict)/anim_val，绝不触碰 Tk。工作线程调用。"""
        plan, name = inp['plan'], inp['name']
        dist = sd.dist_obj(name)
        show_hist = inp['show_hist'] and not inp['discrete']
        n_grid, N = inp['grid'], inp['N']
        bins, seed = inp['bins'], inp['seed']
        combos = []
        for cell in plan.cells:
            for curve in plan.curves:
                combos.append(sd.merged_args(plan, cell, curve, anim_val, name))
        # 公共 x 区间（跨子图可比）
        if inp['x_auto']:
            rngs = [sd.quantile_range(dist, a) for a in combos]
            xlo = min(r[0] for r in rngs)
            xhi = max(r[1] for r in rngs)
        else:
            xlo, xhi = inp['xlo'], inp['xhi']
            if not xlo < xhi:
                xlo, xhi = -5.0, 5.0
        x = sd.value_grid(dist, combos[0], xlo, xhi, n_grid)
        hlo, hhi = xlo, xhi
        if not inp['hist_auto'] and inp['hlo'] < inp['hhi']:
            hlo, hhi = inp['hlo'], inp['hhi']
        sub_keys = [p for p, _ in plan.sub]
        line_keys = [p for p, _ in plan.line]
        data = []
        ymax = 0.0
        for curve_index, args in enumerate(combos):
            y = sd.pdf_curve(dist, args, x)
            if y.size:
                ymax = max(ymax, float(np.max(y)))
            left = w = h = None
            if show_hist:
                left, w, h = sd.hist_of(
                    dist, args, N, bins, (hlo, hhi), seed + curve_index)
                if h.size:
                    ymax = max(ymax, float(np.max(h)))
            data.append((x, y, left, w, h))
        return dict(
            data=data, ymax=ymax, xlo=xlo, xhi=xhi, hlo=hlo, hhi=hhi,
            name=name, discrete=inp['discrete'],
            ncell=len(plan.cells), ncurve=len(plan.curves),
            cell_titles=[sd.label_of(c, sub_keys) for c in plan.cells],
            curve_labels=[sd.label_of(c, line_keys) for c in plan.curves],
            show_hist=show_hist)

    # ------------------------------------------------------------------
    # 绘制（UI 线程）
    # ------------------------------------------------------------------
    def _chosen_layout(self, ncell):
        lab = self.cmb_layout.get()
        try:
            r, c = lab.split('×')
            if int(r) * int(c) >= ncell:
                return int(r), int(c)
        except (ValueError, AttributeError):
            pass
        opts = sd.layout_options(ncell)
        return opts[0] if opts else (1, 1)

    def _ensure_axes(self, rows, cols):
        if self.grid_shape == (rows, cols) and self.axes:
            return
        self.fig.clear()
        self.axes = [[self.fig.add_subplot(rows, cols, r * cols + c + 1)
                      for c in range(cols)] for r in range(rows)]
        self.grid_shape = (rows, cols)

    def _paint(self, anim_val, fr):
        if 'error' in fr:
            self.pause()
            messagebox.showerror('绘图计算失败', fr['error'])
            return
        self._sync_range_fields(fr)
        rows, cols = self._chosen_layout(fr['ncell'])
        self._ensure_axes(rows, cols)
        for r in range(rows):
            for c in range(cols):
                self.axes[r][c].clear()
                self.axes[r][c].set_visible(False)
        ncurve = max(fr['ncurve'], 1)
        ymax = max(fr['ymax'], 1e-9)
        idx = 0
        for ci in range(fr['ncell']):
            r, c = divmod(ci, cols)
            if r >= rows or c >= cols:
                continue
            ax = self.axes[r][c]
            ax.set_visible(True)
            for cj in range(ncurve):
                if idx >= len(fr['data']):
                    break
                x, y, left, w, h = fr['data'][idx]
                idx += 1
                color = sd.curve_color(cj)
                lab = (fr['curve_labels'][cj]
                       if cj < len(fr['curve_labels']) else '')
                curve_label = (lab + (' PMF' if fr['discrete'] else ' PDF')).strip() \
                    if lab else ('PMF' if fr['discrete'] else 'PDF')
                if fr['show_hist'] and left is not None:
                    hist_label = (lab + ' Histogram').strip() \
                        if lab else 'Histogram'
                    ax.bar(left, h, width=w, align='edge', color=color,
                           alpha=0.28, label=hist_label, zorder=1)
                if fr['discrete']:
                    ax.vlines(x, 0, y, color=color, lw=1.6,
                              label=curve_label, zorder=3)
                    ax.plot(x, y, 'o', color=color, ms=3, zorder=4)
                else:
                    ax.plot(x, y, color=color, lw=1.6,
                            label=curve_label, zorder=3)
            title = (fr['cell_titles'][ci]
                     if ci < len(fr['cell_titles']) else '')
            ax.set_title(title if title else fr['name'], fontsize=10)
            ax.set_ylim(0, ymax * 1.08)
            ax.set_xlim(fr['xlo'], fr['xhi'])
            if ncurve > 1 or fr['show_hist']:
                ax.legend(fontsize=8, loc='upper right')
            if r == rows - 1:
                ax.set_xlabel('x', fontsize=9)
            if c == 0:
                ax.set_ylabel('Probability mass' if fr['discrete']
                              else 'Probability density', fontsize=9)
        anim_txt = (f'Animation {self.plan.anim[0]} = {anim_val:g}'
                    if self.plan and self.plan.has_anim else 'Static')
        self.fig.suptitle(f'{fr["name"]}   {anim_txt}', fontsize=12)
        self.canvas.draw_idle()
        self._update_info()

    def _sync_range_fields(self, fr):
        for key, value in (('xlo', fr['xlo']), ('xhi', fr['xhi']),
                           ('hlo', fr['hlo']), ('hhi', fr['hhi'])):
            if not self.ex[key].get().strip():
                self.ex[key].insert(0, f'{value:g}')

    def _update_info(self):
        d = self.doc
        if d is None:
            return
        sp = d.support
        if sp is None:
            sp_txt = '（求解失败）'
        else:
            sp_txt = f'[{self._bound(sp[0])}, {self._bound(sp[1])}]'
        kinds = []
        if self.plan and self.plan.sub:
            kinds.append('子图:' + ','.join(p for p, _ in self.plan.sub))
        if self.plan and self.plan.line:
            kinds.append('多线:' + ','.join(p for p, _ in self.plan.line))
        if self.plan and self.plan.has_anim:
            kinds.append('动图:' + self.plan.anim[0])
        self.info.set(
            f'{d.name}（{d.main} · {d.family}）\n'
            f'形状参数：{", ".join(d.shapes) if d.shapes else "无"}\n'
            f'默认：{", ".join(f"{p}={v:g}" for p, v in zip(d.params, d.defaults))}\n'
            f'支撑：{sp_txt}\n'
            f'方案：{", ".join(kinds) if kinds else "全静态"}\n'
            f'网格 {self.grid_shape[0]}×{self.grid_shape[1]} · '
            f'每格曲线 {len(self.plan.curves) if self.plan else 1}')

    @staticmethod
    def _bound(v):
        if np.isposinf(v):
            return '+∞'
        if np.isneginf(v):
            return '-∞'
        return f'{float(v):g}'

    # ------------------------------------------------------------------
    # 生成可独立运行的绘图代码
    # ------------------------------------------------------------------
    def plot_code(self):
        inp = self._snap_inputs()
        plan = self.plan
        if plan is None:
            raise ValueError('当前没有可生成的分布方案')
        name = inp['name']
        dist = sd.dist_obj(name)
        combos = [dict(zip(sd.all_params(name),
                           sd.merged_args(plan, cell, curve, self.anim_cur, name)))
                  for cell in plan.cells for curve in plan.curves]
        if inp['x_auto']:
            ranges = [sd.quantile_range(dist, args) for args in combos]
            xlo, xhi = min(r[0] for r in ranges), max(r[1] for r in ranges)
        else:
            xlo, xhi = inp['xlo'], inp['xhi']
            if not xlo < xhi:
                xlo, xhi = -5.0, 5.0
        hlo, hhi = xlo, xhi
        if not inp['hist_auto'] and inp['hlo'] < inp['hhi']:
            hlo, hhi = inp['hlo'], inp['hhi']
        sub_keys = [p for p, _ in plan.sub]
        line_keys = [p for p, _ in plan.line]
        entries = []
        idx = 0
        for cell in plan.cells:
            for curve in plan.curves:
                entries.append((
                    combos[idx],
                    sd.label_of(cell, sub_keys) or name,
                    sd.label_of(curve, line_keys)))
                idx += 1
        rows, cols = self._chosen_layout(len(plan.cells))
        return '\n'.join([
            'import numpy as np',
            'import matplotlib.pyplot as plt',
            'from scipy import stats',
            '',
            f'dist = stats.{name}',
            f'discrete = {inp["discrete"]!r}',
            f'entries = {entries!r}',
            f'shape_names = {dist.shapes.split(",") if dist.shapes else []!r}',
            f'xlo, xhi = {float(xlo)!r}, {float(xhi)!r}',
            f'n_points = {inp["grid"]}',
            f'show_hist = {bool(inp["show_hist"] and not inp["discrete"])!r}',
            f'n_samples, bins = {inp["N"]}, {inp["bins"]}',
            f'hist_range = ({float(hlo)!r}, {float(hhi)!r})',
            f'seed = {inp["seed"]}',
            f'layout = {(rows, cols)!r}',
            f'n_curves = {len(plan.curves)}',
            f'curve_colors = {[sd.curve_color(i) for i in range(max(32, len(plan.curves)))]!r}',
            '',
            'def curve_args(values):',
            '    args = [values[p] for p in shape_names]',
            '    kwargs = {"loc": values["loc"]}',
            '    if not discrete:',
            '        kwargs["scale"] = values["scale"]',
            '    return args, kwargs',
            '',
            'if discrete:',
            '    lo, hi = int(np.ceil(xlo)), int(np.floor(xhi))',
            '    if hi - lo + 1 <= 5000:',
            '        x = np.arange(lo, hi + 1, dtype=float)',
            '    else:',
            '        qlo, qhi = dist.ppf([0.001, 0.999], *curve_args(entries[0][0])[0],',
            '                            **curve_args(entries[0][0])[1])',
            '        x = np.unique(np.rint(dist.ppf(np.linspace(0.001, 0.999, n_points),',
            '                                           *curve_args(entries[0][0])[0],',
            '                                           **curve_args(entries[0][0])[1])))',
            '        x = x[np.isfinite(x) & (x >= max(xlo, qlo)) & (x <= min(xhi, qhi))]',
            'else:',
            '    x = np.linspace(xlo, xhi, n_points)',
            '',
            'fig, axes = plt.subplots(*layout, figsize=(4.2 * layout[1],',
            '                                          3.6 * layout[0]),',
            '                        squeeze=False)',
            'axes = axes.ravel()',
            'index = 0',
            'for cell_index, ax in enumerate(axes):',
            '    if cell_index >= len(entries):',
            '        break',
            '    cell_title = entries[cell_index][1]',
            '    for _ in range(n_curves):',
            '        if index >= len(entries):',
            '            break',
            '        values, _, curve_label = entries[index]',
            '        index += 1',
            '        color = curve_colors[(index - 1) % n_curves]',
            '        args, kwargs = curve_args(values)',
            '        y = (dist.pmf if discrete else dist.pdf)(x, *args, **kwargs)',
            '        label = (curve_label + (" PMF" if discrete else " PDF")).strip()',
            '        if not label:',
            '            label = "PMF" if discrete else "PDF"',
            '        if discrete:',
            '            ax.vlines(x, 0, y, color=color, lw=1.6, label=label)',
            '            ax.plot(x, y, "o", color=color, ms=3)',
            '        else:',
            '            ax.plot(x, y, color=color, lw=1.6, label=label)',
            '        if show_hist:',
            '            curve_rng = np.random.default_rng(seed + index - 1)',
            '            samples = np.asarray(dist.rvs(*args, size=n_samples,',
            '                                           random_state=curve_rng, **kwargs))',
            '            samples = samples[np.isfinite(samples)]',
            '            counts, edges = np.histogram(samples, bins=bins, range=hist_range)',
            '            heights = counts / (n_samples * np.diff(edges))',
            '            hist_label = (curve_label + " Histogram").strip() or "Histogram"',
            '            ax.bar(edges[:-1], heights, width=np.diff(edges), align="edge",',
            '                   color=color, alpha=0.28, label=hist_label)',
            '    ax.set_title(cell_title)',
            '    ax.set_xlim(xlo, xhi)',
            '    ax.set_xlabel("x")',
            '    ax.set_ylabel("Probability mass" if discrete else "Probability density")',
            '    if ax.get_legend_handles_labels()[0]:',
            '        ax.legend(fontsize=8)',
            '',
            'fig.tight_layout()',
            'plt.show()',
            '',
        ]) + '\n'

    def show_plot_code(self):
        try:
            code = self.plot_code()
        except Exception as exc:
            messagebox.showerror('生成代码失败', str(exc))
            return
        if getattr(self, '_code_top', None) is not None \
                and self._code_top.winfo_exists():
            self._code_top.lift()
            self._code_text.delete('1.0', tk.END)
            self._code_text.insert('1.0', code)
            return
        top = self._code_top = tk.Toplevel(self.root)
        top.title(f'绘图代码 — {self.dist_name}')
        top.geometry('820x620')
        top.minsize(600, 420)
        top.transient(self.root)
        txt = self._code_text = ScrolledText(top, font=('Consolas', 9),
                                             wrap=tk.NONE)
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=(8, 4))
        txt.insert('1.0', code)
        bar = ttk.Frame(top, padding=(8, 4, 8, 8))
        bar.pack(fill=tk.X)

        def copy_code():
            self.root.clipboard_clear()
            self.root.clipboard_append(txt.get('1.0', tk.END))

        def save_code():
            dest = filedialog.asksaveasfilename(
                title='保存绘图代码', defaultextension='.py',
                initialfile=f'{self.dist_name}_plot.py',
                filetypes=[('Python 脚本', '*.py')])
            if dest:
                pathlib.Path(dest).write_text(txt.get('1.0', tk.END),
                                              encoding='utf-8')

        ttk.Button(bar, text='复制', command=copy_code).pack(side=tk.LEFT)
        ttk.Button(bar, text='保存…', command=save_code).pack(
            side=tk.LEFT, padx=(6, 0))
        ttk.Button(bar, text='关闭', command=top.destroy).pack(side=tk.RIGHT)

    # ------------------------------------------------------------------
    # 重绘 / 动画
    # ------------------------------------------------------------------
    def redraw(self):
        if self.plan is None:
            return
        self.pause()
        self._seek_gen += 1
        gen = self._seek_gen
        anim_val = self.anim_cur if self.plan.has_anim else 0.0
        inp = self._snap_inputs()
        self.tr.set_busy(True)
        async_call(self.root, lambda: self._compute(inp, anim_val),
                   lambda r: self._seek_done(gen, anim_val, r))

    def _compute(self, inp, anim_val):
        try:
            return self._frame(inp, anim_val)
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def _seek_done(self, gen, anim_val, fr):
        if gen != self._seek_gen:
            return
        if not self.playing:
            self.tr.set_busy(False)
        if fr is not None:
            self._paint(anim_val, fr)

    def start(self, reverse=False):
        if not (self.plan and self.plan.has_anim) or self.playing:
            return
        if not len(self.anim_values):
            return
        self._snap = self._snap_inputs()
        self._direction = -1 if reverse else 1
        lo, hi = float(np.min(self.anim_values)), float(np.max(self.anim_values))
        if reverse and self.anim_cur <= lo:
            self._anim_idx = int(np.argmax(self.anim_values))
        elif not reverse and self.anim_cur >= hi:
            self._anim_idx = int(np.argmin(self.anim_values))
        else:
            self._anim_idx = int(np.argmin(np.abs(self.anim_values - self.anim_cur)))
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        if not len(self.anim_values):
            return None
        val = float(self.anim_values[self._anim_idx])
        self._anim_idx = (self._anim_idx + self._direction) % len(self.anim_values)
        return val, self._compute(self._snap, val)

    def _step_apply(self, r):
        if r is None:
            self.pause()
            return
        val, fr = r
        self.anim_cur = val
        self.tr.set_progress(val)
        self._paint(val, fr)

    def _nudge(self, delta):
        if not len(self.anim_values):
            return
        self.pause()
        index = int(np.argmin(np.abs(self.anim_values - self.anim_cur)))
        index = max(0, min(len(self.anim_values) - 1, index + int(delta)))
        self.anim_cur = float(self.anim_values[index])
        self.tr.set_progress(self.anim_cur)
        self.redraw()

    def step_forward(self):
        if self.plan and self.plan.has_anim:
            self._nudge(1)

    def step_backward(self):
        if self.plan and self.plan.has_anim:
            self._nudge(-1)

    def reset_anim(self):
        if self.plan and self.plan.has_anim:
            self.pause()
            self.anim_cur = float(self.anim_values[0])
            self.tr.set_progress(self.anim_cur)
            self.redraw()

    def _on_anim_slide(self, value):
        if not (self.plan and self.plan.has_anim):
            return
        v = float(value)
        if abs(v - self.anim_cur) < 1e-9:
            return
        self.pause()
        self.anim_cur = v
        self.redraw()

    def _toggle_play(self, _e=None):
        if self.playing:
            self.pause()
        else:
            self.start()

    def _toggle_play_reverse(self, _e=None):
        if self.playing:
            self.pause()
        else:
            self.start(reverse=True)

    def _on_close(self):
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
