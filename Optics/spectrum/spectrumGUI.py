"""spectrumAni — 波长/颜色与辐射谱演示工作台（tkinter/ttk + matplotlib，配套 spectrum.py）。

设计风格参照 fourierGUI：左侧绘图窗格（含导航工具栏），右侧 300px 控制面板；
动画采用 ⏮ ▶ ⏭ ↺ 图标按钮、进度滑条与速度 Spinbox（0=无间隔），每个演示有一个可动画参数。
演示：光谱色带与 CIE 配色函数、普朗克黑体辐射（可选氢原子线系）、
CIE 色度图与双光源加色混合。动画控制下方实时显示当前颜色的 RGB 组分。
"""
import json
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import spectrum as sp

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, PanelMixin, apply_theme, PlotPane, InfoBox,
                   Transport, axis_label)

DEG = math.pi / 180


# ---------------- 演示定义 ----------------
DEMOS = {
    '光谱色带': dict(
        specs=[('wave', '波长 nm', 380, 780, 550, 1)],
        anim='wave'),
    '黑体辐射': dict(
        specs=[('T', '温度 K', 1000, 12000, 5800, 50),
               ('nMax', '上能级 n', 3, 20, 9, 1)],
        anim='T'),
    '色度与加色混合': dict(
        specs=[('T', '黑体温度 K', 1000, 12000, 6500, 50),
               ('lam1', 'λ1 nm', 380, 780, 650, 1),
               ('lam2', 'λ2 nm', 380, 780, 530, 1),
               ('ratio', '混合比 r', 0, 1, 0.5, 0.01)],
        anim='ratio'),
}

BANDS = [(450, '紫'), (485, '蓝'), (500, '青'), (565, '绿'),
         (590, '黄'), (625, '橙'), (781, '红')]


def band_name(lam):
    for hi, name in BANDS:
        if lam < hi:
            return name
    return '红'


def rgb255(rgb):
    return tuple(int(round(255 * max(0.0, min(1.0, v)))) for v in rgb)


class RGBBar(ttk.Frame):
    """三段色块显示当前颜色归一化后的 R/G/B 组分。"""

    COLORS = ('#d62728', '#2ca02c', '#1f77b4')

    def __init__(self, master):
        super().__init__(master)
        ttk.Label(self, text='RGB 组分（归一化）').pack(anchor='w')
        self.canvas = tk.Canvas(self, height=30, highlightthickness=0,
                                background='#20252b')
        self.canvas.pack(fill=tk.X, expand=True)
        self.canvas.bind('<Configure>', lambda _e: self._draw())
        self.rgb = (0.0, 0.0, 0.0)

    def set_rgb(self, rgb):
        self.rgb = tuple(max(0.0, min(1.0, float(v))) for v in rgb)
        self._draw()

    def _draw(self):
        self.canvas.delete('all')
        width = max(1, self.canvas.winfo_width())
        values = np.asarray(self.rgb, dtype=float)
        total = float(values.sum())
        shares = values / total if total > 1e-12 else np.zeros(3)
        x = 0.0
        for i, (share, color) in enumerate(zip(shares, self.COLORS)):
            w = width * share
            if i == 2:
                w = width - x
            if w > 0:
                self.canvas.create_rectangle(x, 0, x + w, 30, fill=color,
                                             outline=color)
                if w > 30:
                    self.canvas.create_text(
                        x + w / 2, 15, fill='white',
                        text=f'{"RGB"[i]} {share * 100:.0f}%')
            x += w


class SpectrumTab(PanelMixin, ttk.Frame):
    """左绘图 + 右面板；类型切换重建参数，动画驱动指定参数往返扫描。"""

    def __init__(self, master):
        super().__init__(master, padding=6)
        self._after = None
        self._pending = {}
        self.panel = ttk.Frame(self, width=300, padding=(8, 8, 10, 8))
        self.panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.panel.pack_propagate(False)
        self.pane = PlotPane(self)
        self.pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ax = self.pane.fig.add_subplot(111)
        self.info = InfoBox(self.panel)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)

        box = ttk.LabelFrame(self.panel, text=' 波长与颜色演示 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.kind = self.combo(box, '类型', list(DEMOS), '光谱色带',
                               self._kind)
        self.pbox = ttk.Frame(box)
        self.pbox.pack(fill=tk.X, pady=(4, 0))
        self.tr = Transport(self.panel, self.step_back, self.toggle,
                            self.step_fwd, self.reset,
                            on_play_reverse=self._toggle_play_reverse)
        self.tr.pack(fill=tk.X, pady=(0, 4))
        self.tr.prog.configure(command=self._scrub)
        self.rgbbar = RGBBar(self.panel)
        self.rgbbar.pack(fill=tk.X, pady=(0, 8))

        self.linebox = ttk.LabelFrame(box, text=' 氢原子线系叠加 ', padding=6)
        self.series_vars = {}
        for index, (key, meta) in enumerate(sp.SERIES.items()):
            var = tk.BooleanVar(value=key == 'balmer')
            self.series_vars[key] = var
            ttk.Checkbutton(self.linebox, text=meta['label'], variable=var,
                            command=self.schedule).grid(
                                row=index // 2, column=index % 2,
                                sticky='w', padx=(0, 8), pady=1)
        self.show_intensity = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.linebox, text='右侧显示相对强度',
                        variable=self.show_intensity,
                        command=self.schedule).grid(row=3, column=0,
                                                    columnspan=2, sticky='w')

        self.rangebox = ttk.LabelFrame(box, text=' 横坐标（波长）范围 ', padding=6)
        self.auto_range = tk.BooleanVar(value=True)
        ttk.Checkbutton(self.rangebox, text='自动', variable=self.auto_range,
                        command=self._range_changed).pack(anchor='w')
        row = ttk.Frame(self.rangebox)
        row.pack(fill=tk.X, pady=(3, 0))
        self.range_entries = {}
        for column, (key, label, default) in enumerate(
                (('xlo', '最小 nm', '100'), ('xhi', '最大 nm', '3000'))):
            ttk.Label(row, text=label).grid(row=0, column=column * 2,
                                            sticky='e', padx=(0, 3))
            entry = ttk.Entry(row, width=9)
            entry.insert(0, default)
            entry.grid(row=0, column=column * 2 + 1, sticky='w')
            entry.bind('<Return>', self._range_changed)
            entry.bind('<FocusOut>', self._range_changed)
            self.range_entries[key] = entry
        self.playing = False
        self._tick_id = None
        self._dir = 1
        self._apos = 0.0
        self._syncing = False
        self._locus = None
        self._planck_locus = None
        self.intensity_ax = None
        self._rebuild()
        self.update()

    def _range_changed(self, _e=None):
        self._sync_plot_states()
        self.schedule()

    def _sync_plot_states(self):
        kind = self.kind.get()
        if kind == '黑体辐射':
            self.linebox.pack(fill=tk.X, pady=(4, 0))
        else:
            self.linebox.pack_forget()
        if kind in ('光谱色带', '黑体辐射'):
            self.rangebox.pack(fill=tk.X, pady=(4, 0))
        else:
            self.rangebox.pack_forget()
        state = 'disabled' if self.auto_range.get() else '!disabled'
        for entry in self.range_entries.values():
            entry.state([state])

    def _wavelength_range(self, default):
        if self.auto_range.get():
            return default
        try:
            lo, hi = (float(self.range_entries[k].get())
                      for k in ('xlo', 'xhi'))
        except ValueError as e:
            raise ValueError('波长范围必须是数字') from e
        if not (0 < lo < hi):
            raise ValueError('波长范围需满足 0 < 最小值 < 最大值')
        return lo, hi

    # ---- 类型与动画 ----
    def _kind(self, _e=None):
        self._pause()
        self._rebuild()
        self.schedule()

    def _rebuild(self):
        self.rows(self.pbox, DEMOS[self.kind.get()]['specs'])
        self._sync_plot_states()
        self._dir = 1
        self._apos = min(1000, max(0, self._pos()))
        self._sync_progress()

    def _anim_spec(self):
        key = DEMOS[self.kind.get()]['anim']
        for k, _lb, frm, to, _df, res in DEMOS[self.kind.get()]['specs']:
            if k == key:
                return key, frm, to, res
        raise KeyError(key)

    def _pos(self):
        key, frm, to, _res = self._anim_spec()
        v = self.pr[key].value()
        return 1000 * (v - frm) / (to - frm)

    def _sync_progress(self):
        self._syncing = True
        try:
            self.tr.set_progress(self._apos)
        finally:
            self._syncing = False

    def _apply_pos(self, pos):
        pos = min(1000, max(0, pos))
        self._apos = pos
        key, frm, to, res = self._anim_spec()
        v = frm + pos / 1000 * (to - frm)
        v = round(v / res) * res
        self.pr[key].set(v)
        try:
            self.update()
        except Exception as e:
            self.info.set(f'计算错误：{e}')

    def toggle(self):
        if self.playing:
            self._pause()
        else:
            self.start()

    def _toggle_play_reverse(self):
        if self.playing:
            self._pause()
        else:
            self.start(reverse=True)

    def start(self, reverse=False):
        if self.playing:
            return
        self._dir = -1 if reverse else 1
        if reverse and self._apos <= 0:
            self._apply_pos(1000)
        elif not reverse and self._apos >= 1000:
            self._apply_pos(0)
        self._sync_progress()
        self.playing = True
        self.tr.set_playing(True)
        self._tick_id = self.after(0, self._tick)

    def _pause(self):
        self.playing = False
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None
        self.tr.set_playing(False)

    def _tick(self):
        self._tick_id = None
        if not self.playing:
            return
        pos = self._apos + self._dir * 8
        if pos >= 1000:
            pos, self._dir = 1000, -1
        elif pos <= 0:
            pos, self._dir = 0, 1
        self._apply_pos(pos)
        self._syncing = True
        self.tr.set_progress(pos)
        self._syncing = False
        sp = self.tr.speed.get()
        interval = 0 if sp <= 0 else max(1, int(1000 / sp))
        self._tick_id = self.after(interval, self._tick)

    def step_fwd(self):
        self._pause()
        self._apply_pos(self._apos + 10)
        self._sync_progress()

    def step_back(self):
        self._pause()
        self._apply_pos(self._apos - 10)
        self._sync_progress()

    def reset(self):
        self._pause()
        key, frm, to, _res = self._anim_spec()
        for k, _lb, _f, _t, df, _r in DEMOS[self.kind.get()]['specs']:
            if k == key:
                self.pr[key].set(df)
        self._dir = 1
        self._apos = min(1000, max(0, self._pos()))
        self.update()
        self._sync_progress()

    def _scrub(self, v):
        if self._syncing:
            return
        self._pause()
        self._apply_pos(float(v))

    # ---- 共用绘图元素 ----
    def _spectrum_strip(self, y0, y1, xlo=380, xhi=780):
        lam = np.linspace(xlo, xhi, 401)
        strip = np.array([sp.wavelength_rgb(v) for v in lam]) / 255.0
        self.ax.imshow(strip[None, :, :], extent=(xlo, xhi, y0, y1),
                       origin='lower', aspect='auto')

    def _chromaticity_base(self, alpha=1.0):
        if self._locus is None:
            xs, ys = sp.spectral_locus()
            self._locus = np.column_stack([xs, ys])
        L = self._locus
        self.ax.plot(L[:, 0], L[:, 1], color='#444444', lw=1.4, alpha=alpha)
        self.ax.plot([L[-1, 0], L[0, 0]], [L[-1, 1], L[0, 1]],
                     color='#8844aa', lw=1.2, alpha=alpha)
        g = sp.srgb_gamut_xy()
        tri = np.array([g['R'], g['G'], g['B'], g['R']])
        self.ax.plot(tri[:, 0], tri[:, 1], '--', color='#2ca02c', lw=1.2,
                     alpha=alpha, label='sRGB gamut')
        for key in ('R', 'G', 'B'):
            self.ax.plot(*g[key], 's', color=np.eye(3)['RGB'.index(key)],
                         ms=5, alpha=alpha)
        self.ax.plot(*g['W'], 'x', color='black', ms=7, alpha=alpha)
        self.ax.text(g['W'][0] + 0.01, g['W'][1], 'D65', fontsize=8,
                     alpha=alpha)

    # ---- 绘图 ----
    def update(self):
        p = self.vals()
        k = self.kind.get()
        if self.intensity_ax is not None:
            self.intensity_ax.remove()
            self.intensity_ax = None
        self.ax.clear()
        info = ''
        display_rgb = (0.0, 0.0, 0.0)
        if k == '光谱色带':
            info, display_rgb = self._band(p)
        elif k == '黑体辐射':
            info, display_rgb = self._planck(p)
        else:
            info, display_rgb = self._chroma(p)
        self.rgbbar.set_rgb(display_rgb)
        self.info.set(info)
        self._sync_progress()
        self.pane.canvas.draw_idle()

    def _band(self, p):
        xlo, xhi = self._wavelength_range((380, 780))
        lam = np.linspace(xlo, xhi, 801)
        xb, yb, zb = sp.cie_cmfs(lam)
        self.ax.plot(lam, xb, color='#d62728', lw=1.5, label='x̄(λ)')
        self.ax.plot(lam, yb, color='#2ca02c', lw=1.5, label='ȳ(λ)')
        self.ax.plot(lam, zb, color='#1f77b4', lw=1.5, label='z̄(λ)')
        self._spectrum_strip(-0.35, -0.05, xlo, xhi)
        w = p['wave']
        self.ax.plot([w, w], [-0.35, 1.1], color='black', lw=1.2)
        self.ax.set_xlim(xlo, xhi)
        self.ax.set_ylim(-0.38, 1.12)
        self.ax.set_xlabel(axis_label('λ', 'nm'))
        self.ax.set_ylabel('CIE 1931 color-matching functions')
        self.ax.legend(loc='upper right', fontsize=9)
        self.ax.set_title('Visible spectrum and color-matching functions '
                          f'(λ = {w:g} nm)', fontsize=11)
        rgb = sp.monochromatic_rgb(w)
        x, y = sp.wavelength_xy(w)
        return (f'λ = {w:g} nm（{band_name(w)}光）\n'
                f'近似 sRGB = {rgb255(rgb)}；色度 (x, y) = ({x:.3f}, {y:.3f})\n'
                f'下方色带为波长近似着色；ȳ 即视见函数 V(λ)，'
                f'峰值 555 nm'), rgb

    def _planck(self, p):
        T = p['T']
        xlo, xhi = self._wavelength_range((100, 3000))
        lam = np.linspace(xlo * 1e-9, xhi * 1e-9, 600)
        B = sp.planck(lam, T)
        B_ref = sp.planck(lam, 5800)
        self.ax.plot(lam * 1e9, B, color=COLOR_CURVE, lw=1.8,
                     label=f'T = {T:g} K')
        self.ax.plot(lam * 1e9, B_ref, '--', color='#7f7f7f', lw=1.2,
                     label='Sun, 5800 K reference')
        vis_lo, vis_hi = max(xlo, 380), min(xhi, 780)
        if vis_lo < vis_hi:
            self.ax.axvspan(vis_lo, vis_hi, color='#2ca02c', alpha=0.12)
        positive = np.concatenate((B[B > 0], B_ref[B_ref > 0]))
        ymin = max(float(positive.min()) * 0.5, 1e-12)
        ymax = float(positive.max()) * 2.0
        lp = sp.wien_peak(T) * 1e9
        if xlo <= lp <= xhi:
            bp = float(sp.planck(lp * 1e-9, T))
            self.ax.plot([lp, lp], [ymin, bp], ':', color='#d62728', lw=1.4)
            self.ax.plot(lp, bp, 'o', color='#d62728', ms=7)
        self.ax.set_yscale('log')
        self.ax.set_xlim(xlo, xhi)
        self.ax.set_ylim(ymin, ymax)
        self.ax.set_xlabel(axis_label('λ', 'nm'))
        self.ax.set_ylabel(axis_label('Spectral radiance B_λ',
                                      'W·m⁻³·sr⁻¹'))

        n_max = int(p['nMax'])
        selected, line_count = [], 0
        for key, meta in sp.SERIES.items():
            if not self.series_vars[key].get():
                continue
            lines = [(n, wavelength, strength)
                     for n, wavelength, strength in
                     sp.hydrogen_lines(meta['lower'], n_max)
                     if xlo <= wavelength <= xhi]
            if lines:
                selected.append((key, meta, lines))
                line_count += len(lines)
        handles, labels = self.ax.get_legend_handles_labels()
        if selected:
            strongest = max(strength for _, _, lines in selected
                            for _, _, strength in lines)
            target = self.ax
            if self.show_intensity.get():
                self.intensity_ax = self.ax.twinx()
                self.intensity_ax.set_ylim(0, 1.15)
                self.intensity_ax.set_ylabel('Relative intensity (schematic)')
                target = self.intensity_ax
            for key, meta, lines in selected:
                for index, (n, wavelength, strength) in enumerate(lines):
                    color = sp.wavelength_rgb(wavelength)
                    if sum(color) == 0:
                        color = meta['color']
                    else:
                        color = tuple(v / 255 for v in color)
                    label = meta['label'] if index == 0 else None
                    if self.show_intensity.get():
                        target.vlines(wavelength, 0, strength / strongest,
                                      color=color, lw=1.8, label=label,
                                      alpha=0.9)
                    else:
                        target.axvline(wavelength, color=color, lw=1.2,
                                       alpha=0.65, label=label)
                limit = sp.series_limit(meta['lower'])
                if xlo <= limit <= xhi:
                    target.axvline(limit, color=meta['color'], ls='--',
                                   lw=1.0, alpha=0.7)
            h2, l2 = target.get_legend_handles_labels()
            handles, labels = handles + h2, labels + l2
        if handles:
            self.ax.legend(handles, labels, loc='upper right', fontsize=8)
        self.ax.set_title('Planck blackbody spectrum with optional hydrogen '
                          'series (green band: visible light)', fontsize=11)
        lv = np.linspace(380e-9, 780e-9, 401)
        vis = sp.trapezoid(np.pi * sp.planck(lv, T), lv)
        tot = sp.SIGMA_SB * T ** 4
        names = '、'.join(meta['label'] for _, meta, _ in selected) or '无'
        rgb = sp.xy_to_rgb(*sp.blackbody_xy(T))
        return (f'维恩位移 λ_max = b/T = {lp:.1f} nm\n'
                f'总辐出度 M = σT⁴ = {tot:.3e} W/m²；'
                f'可见光功率占比 = {vis / tot * 100:.1f}%\n'
                f'叠加线系：{names}；当前范围 {line_count} 条；'
                f'强度按 (下能级/n)³ 示意'), rgb

    def _chroma(self, p):
        self._chromaticity_base(alpha=0.65)
        if self._planck_locus is None:
            self._planck_locus = sp.planckian_locus(n=120)
        _Tl, xl, yl = self._planck_locus
        self.ax.plot(xl, yl, color='#7f7f7f', lw=1.4,
                     label='Planckian locus (blackbody)')
        T = p['T']
        x, y = sp.blackbody_xy(T)
        rgb = sp.xy_to_rgb(x, y)
        self.ax.plot(x, y, 'o', ms=10, color=rgb, mec='black', mew=1.1,
                     label=f'Blackbody {T:g} K')
        l1, l2, r = p['lam1'], p['lam2'], p['ratio']
        x1, y1 = sp.wavelength_xy(l1)
        x2, y2 = sp.wavelength_xy(l2)
        xm, ym = (1 - r) * x1 + r * x2, (1 - r) * y1 + r * y2
        rgbm = sp.xy_to_rgb(xm, ym)
        self.ax.plot([x1, x2], [y1, y2], color=COLOR_CURVE, lw=1.6,
                     label='Additive mixing chord')
        self.ax.plot(x1, y1, 'o', ms=8,
                     color=np.asarray(sp.monochromatic_rgb(l1)),
                     mec='black', mew=0.8)
        self.ax.plot(x2, y2, 'o', ms=8,
                     color=np.asarray(sp.monochromatic_rgb(l2)),
                     mec='black', mew=0.8)
        self.ax.plot(xm, ym, 'o', ms=12, color=rgbm, mec='black', mew=1.2,
                     label=f'Mix r = {r:.2f}')
        rr = np.linspace(0, 1, 101)
        grad = np.array([sp.xy_to_rgb(
            (1 - t) * x1 + t * x2, (1 - t) * y1 + t * y2) for t in rr])
        self.ax.imshow(grad[None, :, :], extent=(0, 1, -0.28, -0.08),
                       origin='lower', aspect='auto')
        self.ax.plot([r, r], [-0.28, -0.08], color='black', lw=1.5)
        self.ax.set_xlim(0, 0.8)
        self.ax.set_ylim(-0.3, 0.9)
        self.ax.set_xlabel('x (chromaticity); lower strip: mixing ratio r')
        self.ax.set_ylabel('y')
        self.ax.set_title('CIE chromaticity, Planckian locus and additive '
                          'color mixing', fontsize=11)
        self.ax.legend(loc='upper right', fontsize=8)
        return (f'T = {T:g} K：色度 ({x:.4f}, {y:.4f})，'
                f'sRGB = {rgb255(rgb)}\n'
                f'λ1 = {l1:g} nm + λ2 = {l2:g} nm，混合比 r = {r:.2f}\n'
                f'混合色度 ({xm:.3f}, {ym:.3f})，sRGB = {rgb255(rgbm)}；'
                f'黑体为普朗克轨迹上的特殊曲线'), rgbm

    def state(self):
        return {'kind': self.kind.get(), 'params': self.vals(),
                'series': [key for key, var in self.series_vars.items()
                           if var.get()],
                'show_intensity': bool(self.show_intensity.get()),
                'auto_range': bool(self.auto_range.get()),
                'xlo': self.range_entries['xlo'].get(),
                'xhi': self.range_entries['xhi'].get()}

    def load_state(self, d):
        self._pause()
        kind = d.get('kind', '光谱色带')
        if kind in ('色度图', '加色混合'):
            kind = '色度与加色混合'
        elif kind == '巴尔末系':
            kind = '黑体辐射'
        self.kind.set(kind)
        selected = set(d.get('series', ['balmer']))
        for key, var in self.series_vars.items():
            var.set(key in selected)
        self.show_intensity.set(bool(d.get('show_intensity', True)))
        self.auto_range.set(bool(d.get('auto_range', True)))
        for key in ('xlo', 'xhi'):
            self.range_entries[key].delete(0, tk.END)
            self.range_entries[key].insert(0, str(d.get(key, '100' if key == 'xlo'
                                                        else '3000')))
        self._pending = dict(d.get('params', {}))
        self._rebuild()
        self.update()


class App:
    def __init__(self, root):
        self.root = root
        root.title('Spectrum — 波长与颜色工作台')
        root.geometry('1280x800')
        root.minsize(1000, 640)
        apply_theme(root)
        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label='保存参数', command=self.save)
        fmenu.add_command(label='载入参数', command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label='退出', command=self._on_close)
        menu.add_cascade(label='文件', menu=fmenu)
        root.config(menu=menu)
        self.tab = SpectrumTab(root)
        self.tab.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        root.bind('<space>', self._space)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _on_close(self):
        self.tab._pause()
        self.root.update_idletasks()
        self.root.destroy()

    def _space(self, event):
        if isinstance(event.widget, (ttk.Entry, tk.Entry, ttk.Spinbox,
                                     ttk.Combobox)):
            return
        self.tab.toggle()

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.spectrum',
            filetypes=[('Spectrum 参数', '*.spectrum'),
                       ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.tab.state(), f, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('Spectrum 参数', '*.spectrum'),
                       ('所有文件', '*.*')])
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as f:
                self.tab.load_state(json.load(f))
        except (OSError, ValueError, KeyError) as e:
            messagebox.showerror('载入失败', str(e), parent=self.root)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()