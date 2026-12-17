"""interfereAni — 简化干涉演示工作台（tkinter/ttk + matplotlib，配套 interfere.py）。

设计风格参照 fourierGUI：左侧绘图窗格（含导航工具栏），右侧 300px 控制面板；
动画采用 ⏮ ▶ ⏭ ↺ 图标按钮、进度滑条与速度 Spinbox（0=无间隔），每个演示有一个可动画参数。
演示：杨氏双缝/双孔、菲涅尔双镜、洛埃镜、N 缝光栅、牛顿环、劈尖、
迈克尔逊相干扫描、法布里-珀罗标准具、拍频、驻波。
"""
import json
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import interfere as itf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, PanelMixin, CascadingComboBox, apply_theme,
                   pick_cmap, PlotPane, InfoBox, Transport, axis_label)

DEG = math.pi / 180
CMAPS = ['波长色', '灰度', '伪彩']
PLOT_OBSERVE = {'反射': 'Reflected', '透射': 'Transmitted'}


# ---------------- 演示定义 ----------------
# specs: (key, 标签, 下限, 上限, 默认, 分辨率)；anim: 可动画参数 key
COMMON = [('dScreen', '屏距 m', 0.2, 3, 1, 0.05),
          ('wave', '波长 nm', 380, 780, 632.8, 1)]
GRIDP = [('nGrid', '网格数', 50, 400, 200, 10),
         ('dGrid', '步长 µm', 1, 50, 10, 1)]

DEMOS = {
    '杨氏双缝': dict(
        specs=[('dSlit', '缝距 mm', 0.05, 2, 0.5, 0.01),
               ('ratio', 'I2/I1', 0, 1, 1, 0.01)] + COMMON + GRIDP,
        anim='wave', view='curve'),
    '杨氏双孔': dict(
        specs=[('dSlit', '孔距 mm', 0.05, 2, 0.5, 0.01),
               ('ratio', 'I2/I1', 0, 1, 1, 0.01)] + COMMON +
              [('nGrid', '网格数', 20, 150, 80, 10),
               ('dGrid', '步长 µm', 5, 50, 20, 1)],
        anim='wave', view='image'),
    '菲涅尔双镜': dict(
        specs=[('alpha', '锐角 mrad', 0.1, 10, 1, 0.1),
               ('dSA', '源距 mm', 0.5, 5, 1, 0.1)] + COMMON + GRIDP,
        anim='alpha', view='curve'),
    '洛埃镜': dict(
        specs=[('dHigh', '源高 mm', 0.02, 0.5, 0.1, 0.01),
               ('dMirror', '镜近端 m', 0.2, 2, 1, 0.05),
               ('dMS', '镜屏距 m', 0.2, 2, 1, 0.05),
               ('dScreen', '源屏距 m', 1, 5, 3, 0.1),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('nGrid', '网格数', 50, 300, 150, 10),
               ('dGrid', '步长 µm', 1, 20, 5, 1)],
        anim='wave', view='image'),
    'N缝光栅': dict(
        specs=[('N', '缝数', 2, 12, 5, 1),
               ('dSlit', '缝距 mm', 0.05, 2, 0.5, 0.01),
               ('b', '缝宽 µm', 0, 500, 100, 5),
               ('dScreen', '屏距 m', 0.2, 3, 1, 0.05),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('nGrid', '网格数', 100, 800, 400, 10),
               ('dGrid', '步长 µm', 1, 20, 5, 1)],
        anim='N', view='curve'),
    '牛顿环': dict(
        specs=[('R', '曲率半径 m', 0.2, 3, 1, 0.05),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('n', '折射率', 1, 2, 1, 0.01),
               ('nGrid', '网格数', 50, 200, 120, 10),
               ('dGrid', '步长 µm', 5, 50, 20, 1)],
        anim='R', view='image', extra='observe'),
    '劈尖': dict(
        specs=[('alpha', '楔角 mrad', 0.01, 1, 0.1, 0.01),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('n', '折射率', 1, 2, 1, 0.01),
               ('nGrid', '网格数', 100, 800, 500, 10),
               ('dGrid', '步长 µm', 1, 20, 5, 1)],
        anim='alpha', view='curve'),
    '迈克尔逊': dict(
        specs=[('wave', '波长 nm', 380, 780, 632.8, 1),
               ('dLambda', '谱宽 nm', 0.01, 10, 0.5, 0.01),
               ('nGrid', '扫描点数', 200, 2000, 800, 100)],
        anim='dLambda', view='curve'),
    'FP标准具': dict(
        specs=[('R', '反射率', 0.05, 0.99, 0.9, 0.01),
               ('d', '腔厚 mm', 0.1, 5, 1, 0.1),
               ('n', '折射率', 1, 2, 1.5, 0.01),
               ('thetaMax', '角范围 mrad', 1, 100, 50, 1),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('nGrid', '网格数', 200, 2000, 1000, 100)],
        anim='R', view='curve'),
    '拍频': dict(
        specs=[('f1', '频率1 Hz', 100, 1000, 440, 1),
               ('f2', '频率2 Hz', 100, 1000, 444, 1),
               ('duration', '时长 s', 0.1, 2, 1, 0.1)],
        anim='f2', view='curve'),
    '驻波': dict(
        specs=[('wave', '波长 µm', 0.5, 2, 1.06, 0.01),
               ('f', '频率 Hz', 0.2, 2, 0.5, 0.05),
               ('t', '时刻 s', 0, 4, 0, 0.01)],
        anim='t', view='curve'),
}


DEMO_GROUPS = {
    '一维干涉': ['杨氏双缝', '菲涅尔双镜', 'N缝光栅', '劈尖', '迈克尔逊',
                 'FP标准具', '拍频', '驻波'],
    '二维干涉': ['杨氏双孔', '洛埃镜', '牛顿环'],
}
DEMO_TREE = {group: {name: None for name in names}
             for group, names in DEMO_GROUPS.items()}


class InterfereTab(PanelMixin, ttk.Frame):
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
        self.cb = None
        self.info = InfoBox(self.panel)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)

        box = ttk.LabelFrame(self.panel, text=' 干涉演示 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.selector = CascadingComboBox(
            box, DEMO_TREE, value='杨氏双缝', on_change=lambda _p: self._kind(),
            labels=('维度', '类型'), widths=(9, 18))
        self.selector.pack(fill=tk.X, pady=2)
        self.kind = self.selector.combos[-1]
        self.observe = self.combo(box, '观察', ['反射', '透射'], '反射')
        self.pbox = ttk.Frame(box)
        self.pbox.pack(fill=tk.X, pady=(4, 0))
        self.cmap = self.combo(box, '配色', CMAPS, CMAPS[0])
        self.tr = Transport(self.panel, self.step_back, self.toggle,
                            self.step_fwd, self.reset,
                            on_play_reverse=self._toggle_play_reverse)
        self.tr.pack(fill=tk.X, pady=(0, 8))
        self.tr.prog.configure(command=self._scrub)
        self.playing = False
        self._tick_id = None
        self._dir = 1
        self._apos = 0.0
        self._syncing = False
        self._rebuild()
        self.update()

    # ---- 类型与动画 ----
    def _kind(self, _e=None):
        self._pause()
        self._rebuild()
        self.schedule()

    def _rebuild(self):
        d = DEMOS[self.kind.get()]
        self.rows(self.pbox, d['specs'])
        self.observe.configure(
            state='readonly' if d.get('extra') == 'observe' else 'disabled')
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

    # ---- 绘图 ----
    def _curve(self, x, I, title, xlabel=None, scale=1e3,
               ylabel='Relative intensity'):
        self.ax.plot(x * scale, I, color=COLOR_CURVE, lw=1.8)
        self.ax.set_xlim(x[0] * scale, x[-1] * scale)
        self.ax.set_ylim(min(0, min(I)) * 1.08, max(I) * 1.08)
        self.ax.set_xlabel(xlabel or axis_label('x', 'mm'))
        self.ax.set_ylabel(ylabel)
        self.ax.set_title(title, fontsize=11)

    def _image(self, X, Y, I, title, wave_nm):
        ext = (X[0, 0] * 1e3, X[0, -1] * 1e3, Y[0, 0] * 1e3, Y[-1, 0] * 1e3)
        im = self.ax.imshow(I, extent=ext, origin='lower',
                            cmap=pick_cmap(self.cmap.get(),
                                      itf.wavelength_rgb(wave_nm)),
                            vmin=0, vmax=I.max() or 1, aspect='equal')
        self.add_colorbar(im)
        self.ax.set_xlabel(axis_label('x', 'mm'))
        self.ax.set_ylabel(axis_label('y', 'mm'))
        self.ax.set_title(title, fontsize=11)

    def update(self):
        p = self.vals()
        k = self.kind.get()
        lam = p.get('wave', 632.8) * 1e-9
        self.drop_colorbar()
        self.ax.clear()
        info = ''
        if k in ('杨氏双缝', '杨氏双孔'):
            flag = 'line' if k == '杨氏双缝' else 'pane'
            x, Y, I = itf.young(p['dSlit'] * 1e-3, p['dScreen'],
                                I1=1, I2=p['ratio'], dWave=lam,
                                nGrid=int(p['nGrid']), dGrid=p['dGrid'] * 1e-6,
                                flag=flag)
            spc = itf.fringe_spacing(p['dSlit'] * 1e-3, p['dScreen'], lam)
            V = itf.visibility(1, p['ratio'])
            info = (f'条纹间距 Δx = λz/d = {spc * 1e3:.4f} mm\n'
                    f'可见度 V = 2√(I1I2)/(I1+I2) = {V:.3f}')
            if flag == 'line':
                self._curve(x, I, 'Young double-slit fringes')
            else:
                self._image(x, Y, I, 'Young double-hole interference pattern',
                            p['wave'])
        elif k == '菲涅尔双镜':
            x, _, I = itf.fresnel_mirrors(p['alpha'] * 1e-3, p['dSA'] * 1e-3,
                                          p['dScreen'], dWave=lam,
                                          nGrid=int(p['nGrid']),
                                          dGrid=p['dGrid'] * 1e-6)
            d = 2 * p['dSA'] * 1e-3 * math.sin(p['alpha'] * 1e-3)
            spc = itf.fringe_spacing(d, p['dScreen'], lam)
            self._curve(x, I, 'Fresnel double-mirror fringes')
            info = (f'等效双光源间距 d = 2a·sinα = {d * 1e3:.4f} mm\n'
                    f'条纹间距 Δx = {spc * 1e3:.4f} mm')
        elif k == '洛埃镜':
            X, Y, I = itf.lloyd(p['dHigh'] * 1e-3, p['dScreen'],
                                p['dMirror'], p['dMS'], dWave=lam,
                                nGrid=int(p['nGrid']),
                                dGrid=p['dGrid'] * 1e-6)
            y0, y1 = itf.lloyd_region(p['dHigh'] * 1e-3, p['dMirror'],
                                      p['dMS'], p['dScreen'])
            self._image(X, Y, I, 'Lloyd mirror interference pattern', p['wave'])
            info = (f'干涉区 y ∈ [{y0 * 1e3:.3f}, {y1 * 1e3:.3f}] mm\n'
                    f'反射含 π 半波损失，接触屏边处为暗纹')
        elif k == 'N缝光栅':
            x, I = itf.n_slit(p['dSlit'] * 1e-3, int(p['N']), p['dScreen'],
                              dWave=lam, b=p['b'] * 1e-6,
                              nGrid=int(p['nGrid']), dGrid=p['dGrid'] * 1e-6)
            self._curve(x, I, f'{int(p["N"])}-slit interference '
                              '(single-slit envelope)')
            info = (f'主极大 I = N²I0 = {int(p["N"]) ** 2}；'
                    f'相邻主极大间 {int(p["N"]) - 1} 个零点\n'
                    f'主极大位置 sinθ = mλ/d；缝宽 b = {p["b"]:g} µm')
        elif k == '牛顿环':
            refl = self.observe.get() == '反射'
            X, Y, I = itf.newton_rings(p['R'], lam, p['n'],
                                       int(p['nGrid']), p['dGrid'] * 1e-6,
                                       reflected=refl)
            r2 = itf.newton_radius(2, p['R'], lam, p['n'])
            observe_name = PLOT_OBSERVE[self.observe.get()]
            self._image(X, Y, I, f'Newton rings ({observe_name})', p['wave'])
            info = (f'第 m 级暗环 r_m = √(mλR/n)；r₂ = {r2 * 1e3:.3f} mm\n'
                    f'{"反射含半波损失，中心暗斑" if refl else "透射中心亮斑"}')
        elif k == '劈尖':
            x, I = itf.wedge_fringes(p['alpha'] * 1e-3, lam, p['n'],
                                     int(p['nGrid']), p['dGrid'] * 1e-6)
            sw = itf.wedge_spacing(p['alpha'] * 1e-3, lam, p['n'])
            self._curve(x, I, 'Wedge fringes (equal-thickness interference)')
            info = (f'条纹间距 Δx = λ/(2nα) = {sw * 1e3:.4f} mm\n'
                    f'棱边 x=0 处反射观察为暗纹（半波损失）')
        elif k == '迈克尔逊':
            Lc = itf.coherence_length(lam, p['dLambda'] * 1e-9)
            span = 1.5 * Lc
            d = np.linspace(0, span, int(p['nGrid']))
            env = np.exp(-np.pi ** 2 * d ** 2 / (np.log(2) * Lc ** 2))
            self.ax.fill_between(d * 1e3, 2 * (1 - env), 2 * (1 + env),
                                 color=COLOR_CURVE, alpha=0.25,
                                 label='Fringe envelope')
            df = np.linspace(0, min(span, 20 * lam), 2000)
            envf = np.exp(-np.pi ** 2 * df ** 2 / (np.log(2) * Lc ** 2))
            If = 2 * (1 + envf * np.cos(4 * np.pi * df / lam))
            self.ax.plot(df * 1e3, If, color=COLOR_CURVE, lw=1.2)
            self.ax.set_xlim(0, span * 1e3)
            self.ax.set_ylim(0, 4.2)
            self.ax.set_xlabel(axis_label('Moving-mirror displacement d', 'mm'))
            self.ax.set_ylabel('Relative intensity')
            self.ax.set_title('Michelson scan: fringes under the '
                              'coherence envelope', fontsize=11)
            info = (f'相干长度 Lc = λ²/Δλ = {Lc * 1e3:.3f} mm\n'
                    f'光程差 2d；曲线前段为前 20 个波长内的分辨条纹')
        elif k == 'FP标准具':
            th, T = itf.fp_etalon(p['R'], p['d'] * 1e-3, lam, p['n'],
                                  p['thetaMax'] * 1e-3, int(p['nGrid']))
            self.ax.plot(th * 1e3, T, color=COLOR_CURVE, lw=1.8)
            self.ax.set_xlim(0, p['thetaMax'])
            self.ax.set_ylim(0, 1.08)
            self.ax.set_xlabel(axis_label('Incident angle θ', 'mrad'))
            self.ax.set_ylabel('Transmittance T')
            self.ax.set_title('Fabry–Pérot etalon '
                              '(equal-inclination interference)', fontsize=11)
            F = 4 * p['R'] / (1 - p['R']) ** 2
            info = (f'精细度 ℱ = π√R/(1−R) = {itf.fp_finesse(p["R"]):.1f}\n'
                    f'Airy 系数 F = {F:.1f}；峰值 T=1，谷值 T=1/(1+F) = '
                    f'{1 / (1 + F):.4f}')
        elif k == '拍频':
            t, y, env = itf.superpose_time(p['f1'], p['f2'], p['duration'],
                                           nSamples=4000)
            self.ax.plot(t, y, color=COLOR_CURVE, lw=1.0)
            self.ax.plot(t, env, '--', color='#d62728', lw=1.4)
            self.ax.plot(t, -env, '--', color='#d62728', lw=1.4)
            self.ax.set_xlim(0, p['duration'])
            self.ax.set_ylim(-2.2, 2.2)
            self.ax.set_xlabel(axis_label('Time', 's'))
            self.ax.set_ylabel('Amplitude')
            self.ax.set_title('Beats: superposition of two waves with '
                              'close frequencies', fontsize=11)
            df = abs(p['f1'] - p['f2'])
            info = (f'拍频 |f1−f2| = {df:g} Hz；'
                    f'拍周期 {1 / df if df else float("inf"):.3f} s\n'
                    f'红色虚线为合成振幅包络')
        else:  # 驻波
            lamw = p['wave'] * 1e-6
            x = np.linspace(-2 * lamw, 2 * lamw, 800)
            y = itf.standing_wave(x, p['t'], lamw, p['f'])
            self.ax.plot(x * 1e6, y, color=COLOR_CURVE, lw=1.8)
            nodes = np.arange(-2, 3) * lamw / 2
            self.ax.plot(nodes * 1e6, np.zeros_like(nodes), 'o',
                         color='#d62728', ms=5)
            self.ax.set_xlim(-2 * lamw * 1e6, 2 * lamw * 1e6)
            self.ax.set_ylim(-2.2, 2.2)
            self.ax.set_xlabel(axis_label('Position', 'µm'))
            self.ax.set_ylabel('Amplitude')
            self.ax.set_title(f'Standing wave at t = {p["t"]:.2f} s '
                              '(red dots: nodes)', fontsize=11)
            info = (f'波节间距 λ/2 = {lamw / 2 * 1e6:.3f} µm；'
                    f'波节位置固定，振幅随时间按 cos(2πft) 振荡\n'
                    f'周期 T = 1/f = {1 / p["f"]:.2f} s')
        self.info.set(info)
        self._sync_progress()
        self.pane.canvas.draw_idle()

    def state(self):
        return {'kind': self.kind.get(), 'cmap': self.cmap.get(),
                'observe': self.observe.get(), 'params': self.vals()}

    def load_state(self, d):
        self._pause()
        self.selector.set_path(d.get('kind', '杨氏双缝'))
        self.cmap.set(d.get('cmap', CMAPS[0]))
        self.observe.set(d.get('observe', '反射'))
        self._pending = dict(d.get('params', {}))
        self._rebuild()
        self.update()


class App:
    def __init__(self, root):
        self.root = root
        root.title('Interfere — 干涉演示工作台')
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
        self.tab = InterfereTab(root)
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
            defaultextension='.interfere',
            filetypes=[('Interfere 参数', '*.interfere'),
                       ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.tab.state(), f, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('Interfere 参数', '*.interfere'),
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