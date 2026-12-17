"""CavityGUI — 谐振腔工作台（tkinter/ttk + matplotlib，配套 cavity.py）。

由 laserView.py 的「谐振腔」页签拆分而来，并扩展为独立程序：
- 三种绘图模式：高斯模包络、g1-g2 稳定性图、参数扫描
- 元件序列任意增删改排序（空间 / 透镜 / 反射镜 / 自定义矩阵）
- 经典与含透镜预设腔型；波长可调；保存 / 载入参数
左侧 matplotlib 绘图窗格（含导航工具栏），右侧控制面板。
"""
import json
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import cavity as cv

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, apply_theme, PlotPane, InfoBox, axis_label)

INF = cv.INF
COLOR_MARK = '#7B1FA2'
COLOR_ENV = '#BBDEFB'
COLOR_EDGE = '#2E7D32'
COLOR_STABLE = '#C8E6C9'
COLOR_POINT = '#d62728'

NAMES = {'gap': '空间', 'lens': '透镜', 'mirror': '反射镜', 'matrix': '矩阵'}
UNITS = {'gap': 'mm', 'lens': 'f/mm', 'mirror': 'R/mm', 'matrix': ''}
PLOT_NAMES = {'gap': 'Gap length', 'lens': 'Focal length',
              'mirror': 'Radius of curvature', 'matrix': 'Matrix element'}
PLOT_QUANTITIES = {'束腰 w0': 'Beam waist w₀', '稳定性 m': 'Stability m',
                   '瑞利长度 zR': 'Rayleigh length z_R',
                   '镜1光斑 w1': 'Mirror 1 spot radius w₁'}
PLOT_UNITS = {'束腰 w0': 'µm', '稳定性 m': '', '瑞利长度 zR': 'mm',
              '镜1光斑 w1': 'µm'}
SCAN_UNITS = {'gap': 'mm', 'lens': 'mm', 'mirror': 'mm'}


def ask_element(parent, title, kind='gap', val=100.0):
    """元件编辑对话框：返回 (kind, val) 或 None。矩阵 val 为 2×2。"""
    top = tk.Toplevel(parent)
    apply_theme(top)
    top.title(title)
    top.transient(parent.winfo_toplevel())
    top.resizable(False, False)
    body = ttk.Frame(top, padding=12)
    body.pack()
    types = [('空间', 'gap'), ('透镜', 'lens'),
             ('反射镜', 'mirror'), ('矩阵', 'matrix')]
    name_of = {k: n for n, k in types}
    item_of = {n: k for n, k in types}
    labels = {'gap': '空间长度 / mm', 'lens': '焦距 f / mm',
              'mirror': '曲率半径 R / mm（平面填 1e16）'}
    ttk.Label(body, text='元件类型').grid(row=0, column=0, sticky='e',
                                         padx=(0, 8), pady=3)
    cb = ttk.Combobox(body, values=[n for n, _ in types], state='readonly',
                      width=14)
    cb.grid(row=0, column=1, pady=3)
    cb.set(name_of.get(kind, '空间'))
    vlabel = ttk.Label(body, text=labels.get(kind, '空间长度 / mm'))
    vent = ttk.Entry(body, width=16)
    if kind != 'matrix':
        vlabel.grid(row=1, column=0, sticky='e', padx=(0, 8), pady=3)
        vent.grid(row=1, column=1, pady=3)
        vent.insert(0, f'{val:g}' if isinstance(val, (int, float)) else str(val))
    mframe = ttk.LabelFrame(body, text='矩阵 [[A,B],[C,D]]', padding=6)
    ment = {}
    mv = val if kind == 'matrix' else ((1, 0), (0, 1))
    for r in range(2):
        for c in range(2):
            e = ttk.Entry(mframe, width=8)
            e.grid(row=r, column=c, padx=3, pady=3)
            e.insert(0, f'{mv[r][c]:g}')
            ment['ABCD'[r * 2 + c]] = e
    if kind == 'matrix':
        mframe.grid(row=1, column=0, columnspan=2, pady=3)

    def refresh(_e=None):
        k = item_of[cb.get()]
        if k == 'matrix':
            vlabel.grid_remove()
            vent.grid_remove()
            mframe.grid(row=1, column=0, columnspan=2, pady=3)
        else:
            mframe.grid_remove()
            vlabel.config(text=labels[k])
            vlabel.grid(row=1, column=0, sticky='e', padx=(0, 8), pady=3)
            vent.grid(row=1, column=1, pady=3)

    cb.bind('<<ComboboxSelected>>', refresh)
    result = {}

    def ok(_e=None):
        k = item_of[cb.get()]
        try:
            if k == 'matrix':
                v = ((float(ment['A'].get()), float(ment['B'].get())),
                     (float(ment['C'].get()), float(ment['D'].get())))
            else:
                v = float(vent.get())
        except ValueError:
            messagebox.showwarning(title, '请输入数字', parent=top)
            return
        result['e'] = (k, v)
        top.destroy()

    bb = ttk.Frame(body)
    bb.grid(row=2, column=0, columnspan=2, pady=(10, 0))
    ttk.Button(bb, text='确定', width=8, command=ok).pack(side=tk.LEFT, padx=6)
    ttk.Button(bb, text='取消', width=8,
               command=top.destroy).pack(side=tk.LEFT, padx=6)
    (vent if kind != 'matrix' else ment['A']).focus_set()
    vent.bind('<Return>', ok)
    top.grab_set()
    top.wait_window()
    return result.get('e')


class App:
    MODES = ['高斯模包络', 'g 参数稳定性图', '参数扫描']
    QUANTITIES = ['束腰 w0', '稳定性 m', '瑞利长度 zR', '镜1光斑 w1']
    PRESETS = [
        ('对称双凹稳定腔', [('mirror', 1000.0), ('gap', 300.0),
                            ('mirror', 1000.0)]),
        ('平凹稳定腔', [('mirror', INF), ('gap', 300.0), ('mirror', 500.0)]),
        ('半共焦腔', [('mirror', INF), ('gap', 300.0), ('mirror', 600.0)]),
        ('共焦腔（临界）', [('mirror', 300.0), ('gap', 300.0),
                            ('mirror', 300.0)]),
        ('共心腔（临界）', [('mirror', 150.0), ('gap', 300.0),
                            ('mirror', 150.0)]),
        ('平行平面腔（临界）', [('mirror', INF), ('gap', 300.0),
                                ('mirror', INF)]),
        ('含透镜稳定腔', [('mirror', 500.0), ('gap', 100.0), ('lens', 200.0),
                          ('gap', 100.0), ('mirror', 500.0)]),
        ('平凹含透镜腔', [('mirror', INF), ('gap', 120.0), ('lens', 150.0),
                          ('gap', 120.0), ('mirror', 400.0)]),
    ]

    def __init__(self, root):
        self.root = root
        root.title('CavityGUI — 谐振腔工作台')
        root.geometry('1280x800')
        root.minsize(1040, 660)
        apply_theme(root)
        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label='保存参数', command=self.save)
        fmenu.add_command(label='载入参数', command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label='退出', command=root.destroy)
        menu.add_cascade(label='文件', menu=fmenu)
        root.config(menu=menu)

        self.cav = cv.Cavity()
        self.lam = 1064e-6        # mm
        main = ttk.Frame(root)
        main.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.panel = ttk.Frame(main, width=330, padding=(8, 8, 10, 8))
        self.panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.panel.pack_propagate(False)
        self.pane = PlotPane(main)
        self.pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ax = self.pane.fig.add_subplot(111)
        self.info = InfoBox(self.panel, wrap=292)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)
        self._build_panel()
        self.refresh_list()
        self.update()

    # ---------- 面板 ----------
    def _build_panel(self):
        pbox = ttk.LabelFrame(self.panel, text=' 预设腔型 ', padding=8)
        pbox.pack(fill=tk.X, pady=(0, 8))
        self.preset = ttk.Combobox(pbox, values=[p[0] for p in self.PRESETS],
                                   state='readonly', width=20)
        self.preset.current(0)
        self.preset.pack(fill=tk.X)
        self.preset.bind('<<ComboboxSelected>>', self.apply_preset)

        mbox = ttk.LabelFrame(self.panel, text=' 绘图模式 ', padding=8)
        mbox.pack(fill=tk.X, pady=(0, 8))
        self.mode = ttk.Combobox(mbox, values=self.MODES, state='readonly',
                                 width=20)
        self.mode.current(0)
        self.mode.pack(fill=tk.X)
        self.mode.bind('<<ComboboxSelected>>', self._mode_changed)

        box = ttk.LabelFrame(self.panel, text=' 谐振腔元件 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.tree = ttk.Treeview(box, columns=('no', 'type', 'param'),
                                 show='headings', height=6,
                                 selectmode='browse')
        for col, txt, w in (('no', '#', 28), ('type', '类型', 60),
                            ('param', '参数', 150)):
            self.tree.heading(col, text=txt)
            self.tree.column(col, width=w, anchor='center')
        self.tree.pack(fill=tk.X)
        self.tree.bind('<Double-1>', lambda _e: self.edit_elem())
        bb = ttk.Frame(box)
        bb.pack(fill=tk.X, pady=(6, 0))
        for i, (txt, cmd) in enumerate([
                ('添加', self.add_elem), ('插入', self.insert_elem),
                ('编辑', self.edit_elem), ('删除', self.delete_elem),
                ('上移', lambda: self.move_elem(-1)),
                ('下移', lambda: self.move_elem(1))]):
            ttk.Button(bb, text=txt, width=6, command=cmd).grid(
                row=i // 3, column=i % 3, padx=2, pady=2, sticky='ew')
        for c in range(3):
            bb.columnconfigure(c, weight=1)

        wbox = ttk.LabelFrame(self.panel, text=' 波长 ', padding=8)
        wbox.pack(fill=tk.X, pady=(0, 8))
        row = ttk.Frame(wbox)
        row.pack(fill=tk.X)
        ttk.Label(row, text='λ / nm').pack(side=tk.LEFT)
        self.wave = ttk.Entry(row, width=10)
        self.wave.insert(0, '1064')
        self.wave.pack(side=tk.LEFT, padx=6)
        self.wave.bind('<Return>', lambda _e: self.update())
        ttk.Button(row, text='应用', width=6,
                   command=self.update).pack(side=tk.LEFT)

        self.sbox = ttk.LabelFrame(self.panel, text=' 参数扫描 ', padding=8)
        rows = [('扫描元件', 'target'), ('起点', 'from'), ('终点', 'to'),
                ('物理量', 'qty'), ('点数', 'n')]
        self.scan = {}
        for i, (label, key) in enumerate(rows):
            ttk.Label(self.sbox, text=label).grid(row=i, column=0, sticky='e',
                                                  padx=(0, 6), pady=3)
            if key == 'target':
                w = ttk.Combobox(self.sbox, state='readonly', width=18)
                w.bind('<<ComboboxSelected>>', self._scan_target_changed)
            elif key == 'qty':
                w = ttk.Combobox(self.sbox, values=self.QUANTITIES,
                                 state='readonly', width=18)
                w.current(0)
                w.bind('<<ComboboxSelected>>', lambda _e: self.update())
            else:
                w = ttk.Entry(self.sbox, width=12)
                w.insert(0, '120' if key == 'n' else '0')
                w.bind('<Return>', lambda _e: self.update())
            w.grid(row=i, column=1, pady=3, sticky='w')
            self.scan[key] = w
        ttk.Button(self.sbox, text='扫描', command=self.update).grid(
            row=len(rows), column=0, columnspan=2, pady=(6, 0), sticky='ew')

    def _mode_changed(self, _e=None):
        if self.mode.get() == '参数扫描':
            self.sbox.pack(fill=tk.X, pady=(0, 8), before=self.info)
        else:
            self.sbox.pack_forget()
        self.update()

    def apply_preset(self, _e=None):
        for name, elems in self.PRESETS:
            if name == self.preset.get():
                self.cav.elements = [cv.Cavity._norm(e) for e in elems]
                break
        self.refresh_list()
        self.update()

    # ---------- 元件表 ----------
    def refresh_list(self, select=None):
        self.tree.delete(*self.tree.get_children())
        for i, (kind, val) in enumerate(self.cav.elements):
            if kind == 'matrix':
                txt = (f'[{val[0][0]:g},{val[0][1]:g};'
                       f'{val[1][0]:g},{val[1][1]:g}]')
            elif val == INF or abs(val) > 1e15:
                txt = '∞（平面）'
            else:
                txt = f'{val:g} {UNITS[kind]}'
            self.tree.insert('', tk.END, iid=str(i),
                             values=(i, NAMES[kind], txt))
        if select is not None and 0 <= select < len(self.cav.elements):
            self.tree.selection_set(str(select))
        self._refresh_scan_targets()

    def _refresh_scan_targets(self):
        vals = []
        for i, (kind, val) in enumerate(self.cav.elements):
            if kind == 'matrix':
                txt = '矩阵'
            elif val == INF or abs(val) > 1e15:
                txt = '∞'
            else:
                txt = f'{val:g}'
            vals.append(f'{i}: {NAMES[kind]} {txt}')
        cur = self.scan['target'].get()
        self.scan['target']['values'] = vals
        if cur in vals:
            self.scan['target'].set(cur)
        elif vals:
            self.scan['target'].current(0)
            self._scan_target_changed()

    def _selected(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def _scan_index(self):
        txt = self.scan['target'].get()
        try:
            i = int(txt.split(':')[0])
        except (ValueError, IndexError):
            return 0
        return i if 0 <= i < len(self.cav.elements) else 0

    def _scan_target_changed(self, _e=None):
        i = self._scan_index()
        kind, val = self.cav.elements[i]
        if kind == 'matrix' or val == INF or abs(val) > 1e15:
            lo, hi = 200.0, 2000.0
        else:
            lo, hi = val * 0.5, val * 1.5
        for key, v in (('from', lo), ('to', hi)):
            self.scan[key].delete(0, tk.END)
            self.scan[key].insert(0, f'{v:g}')

    def add_elem(self):
        res = ask_element(self, '添加元件', 'gap', 100.0)
        if res is None:
            return
        elems = list(self.cav.elements)
        pos = len(elems) - 1 if elems and elems[-1][0] == 'mirror' else len(elems)
        elems.insert(pos, res)
        self.cav.elements = elems
        self.refresh_list(pos)
        self.update()

    def insert_elem(self):
        i = self._selected()
        if i is None:
            i = len(self.cav.elements) - 1
        res = ask_element(self, '插入元件', 'gap', 100.0)
        if res is None:
            return
        elems = list(self.cav.elements)
        elems.insert(i + 1, res)
        self.cav.elements = elems
        self.refresh_list(i + 1)
        self.update()

    def edit_elem(self):
        i = self._selected()
        if i is None:
            return
        kind, val = self.cav.elements[i]
        res = ask_element(self, '编辑' + NAMES[kind], kind, val)
        if res is None:
            return
        elems = list(self.cav.elements)
        elems[i] = res
        self.cav.elements = elems
        self.refresh_list(i)
        self.update()

    def delete_elem(self):
        i = self._selected()
        if i is None:
            return
        if len(self.cav.elements) <= 2:
            messagebox.showinfo('谐振腔', '至少保留两面腔镜', parent=self)
            return
        elems = list(self.cav.elements)
        del elems[i]
        self.cav.elements = elems
        self.refresh_list(min(i, len(elems) - 1))
        self.update()

    def move_elem(self, delta):
        i = self._selected()
        if i is None:
            return
        j = i + delta
        if not 0 <= j < len(self.cav.elements):
            return
        elems = list(self.cav.elements)
        elems[i], elems[j] = elems[j], elems[i]
        self.cav.elements = elems
        self.refresh_list(j)
        self.update()

    # ---------- 绘图 ----------
    def update(self):
        self.pane.fig.clear()
        self.ax = self.pane.fig.add_subplot(111)
        try:
            lam_nm = float(self.wave.get())
        except ValueError:
            lam_nm = 1064.0
        self.lam = lam_nm * 1e-6      # mm
        mode = self.mode.get()
        if mode == 'g 参数稳定性图':
            self.draw_stability()
        elif mode == '参数扫描':
            self.draw_scan()
        else:
            self.draw_beam()
        self.pane.canvas.draw_idle()

    def draw_beam(self):
        ax = self.ax
        lam, L = self.lam, self.cav.length or 1.0
        ax.set_xlim(-0.06 * L, 1.06 * L)
        ax.set_ylim(-1.05, 1.05)
        ax.set_xlabel(axis_label('Position', 'mm'))
        ax.set_ylabel('Spot radius w (normalized)')
        ax.axhline(0, color='#cccccc', lw=0.8)
        xs, x = [], 0.0
        for kind, val in self.cav.elements:
            xs.append(x)
            if kind == 'gap':
                x += val
        try:
            prof = self.cav.beam_profile(lam)
        except ValueError:
            prof = None
        if prof:
            px = np.array([p for p, _ in prof])
            w = np.array([w for _, w in prof])
            scale = 0.85 / (w.max() or 1.0)
            ax.fill_between(px, -w * scale, w * scale, color=COLOR_ENV, lw=0)
            ax.plot(px, w * scale, color=COLOR_CURVE, lw=1)
            ax.plot(px, -w * scale, color=COLOR_CURVE, lw=1)
        for (kind, val), ex in zip(self.cav.elements, xs):
            if kind == 'mirror':
                ax.vlines(ex, -0.55, 0.55, color=COLOR_EDGE, lw=4)
            elif kind == 'lens':
                ax.vlines(ex, -0.5, 0.5, color=COLOR_EDGE, lw=2)
                ax.plot([ex - 0.012 * L, ex + 0.012 * L], [-0.5, 0],
                        color=COLOR_EDGE, lw=1)
                ax.plot([ex + 0.012 * L, ex - 0.012 * L], [-0.5, 0],
                        color=COLOR_EDGE, lw=1)
            elif kind == 'matrix':
                ax.vlines(ex, -0.4, 0.4, color=COLOR_MARK, lw=2,
                          linestyles='dashed')
        try:
            g = self.cav.gaussian(lam)
        except ValueError:
            g = None
        if g is not None and 0 <= g['waist_at'] <= L:
            ax.vlines(g['waist_at'], -0.9, 0.9, color=COLOR_MARK, lw=1,
                      linestyles='dashed')
        ax.set_title('Resonator structure and Gaussian-mode envelope',
                     fontsize=11)
        self.draw_info_beam(g, lam, L)

    def draw_info_beam(self, g, lam, L):
        lines = [f'腔长 L = {L:g} mm，波长 λ = {lam * 1e6:g} nm']
        try:
            T = self.cav.round_trip()
            lines.append(f'往返矩阵 [[{T[0][0]:.4f}, {T[0][1]:.4f}], '
                         f'[{T[1][0]:.6f}, {T[1][1]:.4f}]]')
            lines.append(f'稳定性 m = (A+D)/2 = {self.cav.stability():.4f} → '
                         f'{"稳定" if self.cav.is_stable() else "不稳定"}')
        except ValueError as exc:
            lines.append(str(exc))
        if g is not None:
            spots = self.cav.mirror_spots(lam)
            lines.append(f'瑞利长度 zR = {g["zR"]:.2f} mm，束腰 w0 = '
                         f'{g["w0"] * 1000:.1f} µm（距镜1 {g["waist_at"]:.1f} mm）')
            if spots:
                lines.append(f'镜1 / 镜2 光斑半径 = '
                             f'{spots[0] * 1000:.1f} / {spots[1] * 1000:.1f} µm')
            th = self.cav.divergence(lam)
            if th is not None:
                lines.append(f'远场发散半角 θ = {th * 1e3:.3f} mrad')
            gp = self.cav.g_parameters()
            if gp is not None:
                lines.append(f'g 参数 g1 = {gp[0]:.3f}，g2 = {gp[1]:.3f}，'
                             f'g1·g2 = {gp[0] * gp[1]:.3f}')
            try:
                eq = self.cav.equivalent()

                def fmt_r(r):
                    return '∞（平面）' if r == INF or abs(r) > 1e15 \
                        else f'{r:.1f}'
                lines.append(f'等效空腔：L = {eq["L"]:.1f} mm，R1 = '
                             f'{fmt_r(eq["R1"])}，R2 = {fmt_r(eq["R2"])}')
            except ValueError as exc:
                lines.append(f'等效空腔：{exc}')
            ce = self.cav.confocal_equiv(lam)
            if ce:
                lines.append(f'等效共焦腔：长 2zR = {ce["L_conf"]:.1f} mm，'
                             f'镜坐标 z1/z2 = {ce["z1"]:.1f}/{ce["z2"]:.1f} mm')
        else:
            lines.append('无自洽高斯模（不稳定或临界退化腔）')
        self.info.set('\n'.join(lines))

    def draw_stability(self):
        ax = self.ax
        g = np.linspace(-2, 2, 401)
        G1, G2 = np.meshgrid(g, g)
        Z = G1 * G2
        ax.contourf(G1, G2, Z, levels=[0, 1], colors=[COLOR_STABLE], alpha=0.7)
        ax.contour(G1, G2, Z, levels=[0, 1], colors=[COLOR_EDGE], linewidths=1)
        ax.axhline(0, color='#999999', lw=0.6)
        ax.axvline(0, color='#999999', lw=0.6)
        for name, elems in self.PRESETS:
            try:
                p = cv.Cavity(elems).g_parameters()
            except ValueError:
                p = None
            if p is not None:
                ax.plot(p[0], p[1], '.', color='#90A4AE', ms=6)
        try:
            gp = self.cav.g_parameters()
        except ValueError:
            gp = None
        if gp is not None:
            ax.plot(gp[0], gp[1], '*', color=COLOR_POINT, ms=17,
                    label='Current cavity', zorder=5)
            ax.legend(loc='upper left', fontsize=9)
        ax.set_xlim(-2, 2)
        ax.set_ylim(-2, 2)
        ax.set_aspect('equal')
        ax.set_xlabel('g1 = 1 − L/R1')
        ax.set_ylabel('g2 = 1 − L/R2')
        ax.set_title('g-parameter stability diagram '
                     '(green region: 0 ≤ g1·g2 ≤ 1)', fontsize=11)
        lines = ['灰点为预设腔型，红星为当前腔。']
        if gp is not None:
            prod = gp[0] * gp[1]
            stable = 0 <= prod <= 1
            lines.append(f'当前 g1 = {gp[0]:.4f}，g2 = {gp[1]:.4f}')
            lines.append(f'g1·g2 = {prod:.4f} → '
                         f'{"稳定" if stable else "不稳定"}')
            lines.append('稳定判据：0 ≤ g1·g2 ≤ 1（m = 2·g1·g2 − 1）')
        else:
            lines.append('当前腔退化（如共焦 T≈−I），等效 g 参数不唯一。')
        self.info.set('\n'.join(lines))

    def _scan_value(self, c, quantity):
        lam = self.lam
        try:
            if quantity == '稳定性 m':
                return c.stability()
            g = c.gaussian(lam)
            if quantity == '束腰 w0':
                return g['w0'] * 1000 if g else float('nan')
            if quantity == '瑞利长度 zR':
                return g['zR'] if g else float('nan')
            if quantity == '镜1光斑 w1':
                sp = c.mirror_spots(lam)
                return sp[0] * 1000 if sp else float('nan')
        except ValueError:
            return float('nan')
        return float('nan')

    def draw_scan(self):
        ax = self.ax
        idx = self._scan_index()
        kind, val0 = self.cav.elements[idx]
        if kind == 'matrix':
            ax.text(0.5, 0.5,
                    'Matrix elements do not support parameter scanning\n'
                    'Select a gap, lens, or mirror',
                    ha='center', va='center', transform=ax.transAxes)
            self.info.set('矩阵元件无单一标量参数，无法扫描。')
            return
        try:
            lo = float(self.scan['from'].get())
            hi = float(self.scan['to'].get())
            n = max(2, int(float(self.scan['n'].get())))
        except ValueError:
            lo, hi, n = val0 * 0.5, val0 * 1.5, 120
        quantity = self.scan['qty'].get()
        xs = np.linspace(lo, hi, n)
        ys = []
        for v in xs:
            elems = list(self.cav.elements)
            elems[idx] = (kind, float(v))
            ys.append(self._scan_value(cv.Cavity(elems), quantity))
        ys = np.array(ys, dtype=float)
        ax.plot(xs, ys, color=COLOR_CURVE, lw=1.6)
        if np.isfinite(val0) and abs(val0) < 1e15:
            ax.axvline(val0, color=COLOR_MARK, ls='--', lw=1,
                       label='Current value')
            ax.legend(loc='best', fontsize=9)
        unit = PLOT_UNITS[quantity]
        quantity_name = PLOT_QUANTITIES[quantity]
        ax.set_xlabel(axis_label(PLOT_NAMES[kind], SCAN_UNITS[kind]))
        ax.set_ylabel(axis_label(quantity_name, unit))
        ax.set_title(f'Parameter scan: {quantity_name} vs. {PLOT_NAMES[kind]}',
                     fontsize=11)
        cur = self._scan_value(self.cav, quantity)
        lines = [f'扫描元件 #{idx}（{NAMES[kind]}），范围 {lo:g} → {hi:g}，'
                 f'{n} 点', f'当前参数 {val0:g}，{quantity} = {cur:.4g} {unit}']
        if quantity == '稳定性 m':
            lines.append('｜m｜≤ 1 为稳定；曲线穿越 ±1 处为稳定边界。')
        else:
            lines.append('空白处表示该参数下腔不稳定（无自洽高斯模）。')
        self.info.set('\n'.join(lines))

    # ---------- 保存 / 载入 ----------
    def state(self):
        return {
            'cavity': [list(e) if e[0] != 'matrix' else
                       ['matrix', [list(r) for r in e[1]]]
                       for e in self.cav.elements],
            'lambda': self.wave.get(),
            'mode': self.mode.get(),
            'scan': {k: w.get() for k, w in self.scan.items()},
        }

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.cavity',
            filetypes=[('CavityGUI 参数', '*.cavity'), ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(self.state(), fh, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('CavityGUI 参数', '*.cavity'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            messagebox.showerror('载入失败', str(e), parent=self.root)
            return
        elems = [tuple(e) if e[0] != 'matrix' else
                 ('matrix', tuple(tuple(r) for r in e[1]))
                 for e in data.get('cavity', [])]
        if elems and len(elems) >= 2 and elems[0][0] == 'mirror' \
                and elems[-1][0] == 'mirror':
            self.cav.elements = [cv.Cavity._norm(e) for e in elems]
        self.wave.delete(0, tk.END)
        self.wave.insert(0, data.get('lambda', '1064'))
        if data.get('mode') in self.MODES:
            self.mode.set(data['mode'])
        for key, val in data.get('scan', {}).items():
            if key in self.scan:
                w = self.scan[key]
                if isinstance(w, ttk.Combobox):
                    if val in list(w['values']):
                        w.set(val)
                else:
                    w.delete(0, tk.END)
                    w.insert(0, val)
        self.refresh_list()
        self._mode_changed()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()