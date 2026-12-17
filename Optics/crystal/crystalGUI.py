"""crystalAni — 晶体光学与偏振演示工作台（tkinter/ttk + matplotlib，配套 crystal.py）。

设计风格参照 fourierGUI：左侧绘图窗格（含导航工具栏），右侧 300px 控制面板；
动画采用 ⏮ ▶ ⏭ ↺ 图标按钮、进度滑条与速度 Spinbox（0=无间隔），每个演示有一个可动画参数。
演示：折射率椭球与光轴(3D)、单轴 ne(θ) 与离散角、波片与偏振椭圆、
锥光干涉（厚度动画，几何因子缓存）、双折射分束示意、马吕斯定律。
"""
import json
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import crystal as cr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, PanelMixin, apply_theme, pick_cmap,
                   PlotPane, InfoBox, Transport, axis_label)

DEG = math.pi / 180
CMAPS = ['波长色', '灰度', '伪彩']


# ---------------- 演示定义 ----------------
# specs: (key, 标签, 下限, 上限, 默认, 分辨率)；anim: 可动画参数 key
ABC = [('nx', 'n_x', 1.3, 2.0, 1.5, 0.01),
       ('ny', 'n_y', 1.3, 2.0, 1.5, 0.01),
       ('nz', 'n_z', 1.3, 2.0, 1.65, 0.01)]
NO_NE = [('no', 'n_o', 1.3, 2.0, 1.658, 0.001),
         ('ne', 'n_e', 1.3, 2.0, 1.486, 0.001)]

DEMOS = {
    '折射率椭球': dict(
        specs=ABC + [('azim', '视角 °', 0, 360, 30, 1)],
        anim='azim', view='3d'),
    '单轴与离散角': dict(
        specs=NO_NE + [('theta', 'θ °', 0, 90, 45, 0.5)],
        anim='theta', view='curve'),
    '波片偏振椭圆': dict(
        specs=[('gamma', 'Γ / π', 0, 2, 0.5, 0.01),
               ('thetaP', '波片角 °', 0, 180, 0, 1),
               ('thetaIn', '入射偏振 °', 0, 180, 45, 1)],
        anim='thetaP', view='curve'),
    '锥光干涉': dict(
        specs=ABC +
              [('d', '厚度 µm', 1, 200, 30, 1),
               ('wave', '波长 nm', 380, 780, 632.8, 1),
               ('sinMax', '孔径 sinθ', 0.2, 0.9, 0.6, 0.05),
               ('polar', '起偏角 °', 0, 90, 0, 5),
               ('nGrid', '网格数', 20, 60, 30, 10)],
        anim='d', view='image'),
    '双折射分束': dict(
        specs=NO_NE + [('thetaI', '入射角 °', 0, 80, 30, 0.5)],
        anim='thetaI', view='curve'),
    '马吕斯定律': dict(
        specs=[('theta', '检偏角 °', 0, 180, 0, 1)],
        anim='theta', view='curve'),
}


class CrystalTab(PanelMixin, ttk.Frame):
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
        self.ax2 = None
        self._is3d = False
        self.cb = None
        self._cono_key = None
        self._cono_factors = None
        self.info = InfoBox(self.panel)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)

        box = ttk.LabelFrame(self.panel, text=' 晶体光学演示 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.kind = self.combo(box, '类型', list(DEMOS), '折射率椭球',
                               self._kind)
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

    def _ensure_axes(self, want3d):
        if self._is3d != want3d:
            self.drop_colorbar()
            if self.ax2 is not None:
                self.ax2 = None
            self.pane.fig.clear()
            self.ax = self.pane.fig.add_subplot(
                111, projection='3d' if want3d else None)
            self._is3d = want3d

    # ---- 类型与动画 ----
    def _kind(self, _e=None):
        self._pause()
        self._rebuild()
        self.schedule()

    def _rebuild(self):
        self.rows(self.pbox, DEMOS[self.kind.get()]['specs'])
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
    def update(self):
        p = self.vals()
        k = self.kind.get()
        self._ensure_axes(DEMOS[k]['view'] == '3d')
        self.drop_colorbar()
        if self.ax2 is not None:
            self.ax2.remove()
            self.ax2 = None
            # remove() 不会解除类级 _twinned_axes 注册，残留会阻止 box 调整
            if self.ax in self.ax._twinned_axes:
                self.ax._twinned_axes.remove(self.ax)
        self.ax.clear()
        self.ax.set_aspect('auto')
        self.ax.set_adjustable('datalim')
        info = ''
        if k == '折射率椭球':
            info = self._ellipsoid(p)
        elif k == '单轴与离散角':
            info = self._uniaxial(p)
        elif k == '波片偏振椭圆':
            info = self._waveplate(p)
        elif k == '锥光干涉':
            info = self._conoscopic(p)
        elif k == '双折射分束':
            info = self._split(p)
        else:
            info = self._malus(p)
        self.info.set(info)
        self._sync_progress()
        self.pane.canvas.draw_idle()

    def _ellipsoid(self, p):
        abc = (p['nx'], p['ny'], p['nz'])
        th = np.linspace(0, np.pi, 25)
        ph = np.linspace(0, 2 * np.pi, 49)
        T, P = np.meshgrid(th, ph)
        X = abc[0] * np.sin(T) * np.cos(P)
        Y = abc[1] * np.sin(T) * np.sin(P)
        Z = abc[2] * np.cos(T)
        self.ax.plot_surface(X, Y, Z, color='#4a90d9', alpha=0.35,
                             linewidth=0, antialiased=True)
        R = 1.15 * max(abc)
        axes = cr.optic_axes(abc)
        if axes:
            for v in axes:
                v = np.asarray(v, dtype=float)
                v = v / np.linalg.norm(v) * R
                self.ax.quiver(0, 0, 0, *v, color='#d62728',
                               arrow_length_ratio=0.08, lw=1.6)
                self.ax.plot([-v[0], 0], [-v[1], 0], [-v[2], 0],
                             color='#d62728', lw=1.0, ls='--')
        self.ax.set_xlim(-R, R)
        self.ax.set_ylim(-R, R)
        self.ax.set_zlim(-R, R)
        self.ax.set_box_aspect((1, 1, 1))
        self.ax.set_xlabel('x')
        self.ax.set_ylabel('y')
        self.ax.set_zlabel('z')
        self.ax.view_init(elev=20, azim=p['azim'])
        self.ax.set_title('Refractive-index ellipsoid '
                          '(semi-axes = principal refractive indices; '
                          'red arrows: optic axes)', fontsize=11)
        vals = sorted(abc)
        lo, mid, hi = vals
        if lo == hi:
            kind = '各向同性（无光轴）'
        elif lo == mid or mid == hi:
            rep = mid
            uni = lo if mid == hi else hi
            sign = '正单轴 (n_e > n_o)' if uni > rep else '负单轴 (n_e < n_o)'
            kind = f'单轴晶体 · {sign}'
        else:
            v1, v2 = (np.asarray(v) for v in axes)
            v1, v2 = v1 / np.linalg.norm(v1), v2 / np.linalg.norm(v2)
            ang = np.degrees(np.arccos(np.clip(abs(v1 @ v2), 0, 1)))
            kind = f'双轴晶体 · 光轴夹角 2V = {ang:.1f}°'
        return (f'{kind}\n主折射率 ({abc[0]:g}, {abc[1]:g}, {abc[2]:g})，'
                f'最大双折射 Δn = {hi - lo:.3f}\n'
                f'圆截面法线即光轴：沿光轴传播无双折射')

    def _uniaxial(self, p):
        no, ne = p['no'], p['ne']
        th = np.linspace(0, np.pi / 2, 361)
        nth = cr.uniaxial_ne(no, ne, th)
        rho = np.degrees(cr.walkoff(no, ne, th))
        self.ax.plot(np.degrees(th), nth, color=COLOR_CURVE, lw=1.8,
                     label='n_e(θ)')
        self.ax.axhline(no, color='#2ca02c', ls='--', lw=1.4,
                        label='n_o (constant)')
        self.ax2 = self.ax.twinx()
        self.ax2.plot(np.degrees(th), rho, color='#d62728', lw=1.6,
                      label='Walk-off angle ρ(θ)')
        self.ax2.set_ylabel(axis_label('Walk-off angle ρ', '°'),
                            color='#d62728')
        self.ax2.tick_params(axis='y', labelcolor='#d62728')
        t = p['theta'] * DEG
        nv = float(cr.uniaxial_ne(no, ne, t))
        rv = float(np.degrees(cr.walkoff(no, ne, t)))
        self.ax.plot(p['theta'], nv, 'o', color=COLOR_CURVE, ms=7)
        self.ax2.plot(p['theta'], rv, 'o', color='#d62728', ms=7)
        self.ax.set_xlim(0, 90)
        self.ax.set_xlabel(axis_label('Angle between wave normal and '
                                      'optic axis θ', '°'))
        self.ax.set_ylabel('Refractive index')
        h1, l1 = self.ax.get_legend_handles_labels()
        h2, l2 = self.ax2.get_legend_handles_labels()
        self.ax.legend(h1 + h2, l1 + l2, loc='best', fontsize=9)
        self.ax.set_title('Uniaxial crystal: extraordinary refractive index '
                          'and walk-off angle', fontsize=11)
        sign = '正单轴' if ne > no else '负单轴'
        return (f'{sign}晶体（n_o = {no:g}, n_e = {ne:g}）\n'
                f'θ = {p["theta"]:g}°：n_e(θ) = {nv:.4f}，'
                f'离散角 ρ = {rv:.3f}°\n'
                f'ρ 为 e 光能流（坡印廷矢量）偏离波法线的角度，'
                f'θ = 0°/90° 时为零')

    def _waveplate(self, p):
        G = p['gamma'] * np.pi
        tp, ti = p['thetaP'] * DEG, p['thetaIn'] * DEG
        E = np.array([np.cos(ti), np.sin(ti)])
        Eo = cr.jones_waveplate(G, tp) @ E
        ex, ey = cr.ellipse_curve(*Eo)
        self.ax.plot(ex, ey, color=COLOR_CURVE, lw=1.8,
                     label='Output polarization ellipse')
        self.ax.plot([0, 1.1 * np.cos(ti)], [0, 1.1 * np.sin(ti)],
                     '--', color='#7f7f7f', lw=1.4,
                     label='Incident linearly polarized light')
        self.ax.plot([0, 1.1 * np.cos(tp)], [0, 1.1 * np.sin(tp)],
                     ':', color='#d62728', lw=1.6,
                     label='Fast axis of wave plate')
        m = 1.2 * max(abs(Eo[0]), abs(Eo[1]), 0.2)
        self.ax.set_xlim(-m, m)
        self.ax.set_ylim(-m, m)
        self.ax.set_aspect('equal', adjustable='box')
        self.ax.axhline(0, color='#cccccc', lw=0.8)
        self.ax.axvline(0, color='#cccccc', lw=0.8)
        self.ax.set_xlabel('E_x')
        self.ax.set_ylabel('E_y')
        self.ax.legend(loc='upper right', fontsize=8)
        self.ax.set_title(f'Wave plate: Γ = {p["gamma"]:g}π; '
                          f'fast axis {p["thetaP"]:g}°', fontsize=11)
        psi, chi, _, _ = cr.ellipse_params(*Eo)
        S = cr.stokes(*Eo)
        s3 = S[3] / S[0] if S[0] else 0.0
        cd = np.degrees(chi)
        if abs(cd) < 0.5:
            kind, hand = '线偏振', ''
        elif abs(abs(cd) - 45) < 0.5:
            kind = '圆偏振'
            hand = '左旋' if chi > 0 else '右旋'
        else:
            kind = '椭圆偏振'
            hand = '左旋' if chi > 0 else '右旋'
        pd = np.degrees(psi) % 180
        return (f'出射态：{kind}{hand}\n'
                f'方位角 ψ = {pd:.1f}°，'
                f'椭圆率角 χ = {cd:.1f}°\n'
                f'Stokes 归一 (S1,S2,S3)/S0 = '
                f'({S[1] / S[0]:.2f}, {S[2] / S[0]:.2f}, {s3:.2f})\n'
                f'Γ = π/2 为四分之一波片，Γ = π 为半波片'
                f'（偏振方向旋转 2×波片角）')

    def _conoscopic(self, p):
        abc = (p['nx'], p['ny'], p['nz'])
        key = (abc, int(p['nGrid']), p['sinMax'], p['polar'])
        if key != self._cono_key:
            self._cono_factors = cr.conoscopic_factors(
                abc, int(p['nGrid']), p['sinMax'], p['polar'] * DEG)
            self._cono_key = key
        KX, KY, A, DN = self._cono_factors
        lam = p['wave'] * 1e-9
        I = A * np.sin(np.pi * p['d'] * 1e-6 * DN / lam) ** 2
        sm = p['sinMax']
        im = self.ax.imshow(I, extent=(-sm, sm, -sm, sm), origin='lower',
                            cmap=pick_cmap(self.cmap.get(),
                                      cr.wavelength_rgb(p['wave'])),
                            vmin=0, vmax=1, aspect='equal')
        self.add_colorbar(im)
        self.ax.set_xlabel('sinθ_x')
        self.ax.set_ylabel('sinθ_y')
        self.ax.set_title('Conoscopic interference '
                          '(crossed polarizers, converging light)', fontsize=11)
        axes = cr.optic_axes(abc)
        kind = '各向同性' if axes is None else (
            '单轴：黑十字 + 同心圆环' if len(axes) == 1
            else '双轴：双曲线消光影 + 干涉环')
        return (f'{kind}\n厚度 d = {p["d"]:g} µm，'
                f'Δn(方向) 决定环密度；中心沿光轴方向为暗点\n'
                f'几何因子已缓存，厚度动画仅重算 sin²(πdΔn/λ)')

    def _split(self, p):
        no, ne = p['no'], p['ne']
        ti = p['thetaI'] * DEG
        to, tew, ter = cr.birefringent_split(no, ne, ti)
        self.ax.axhline(0, color='black', lw=1.5)
        self.ax.fill_between([-1.3, 1.3], [-1.3, -1.3], [0, 0],
                             color='#4a90d9', alpha=0.12)
        self.ax.plot([0, 0], [-1.2, 1.2], ':', color='#7f7f7f', lw=1.2)
        L = 1.05

        def ray(ang, color, ls, label, down=True):
            s = 1 if down else -1
            self.ax.annotate('', xy=(s * L * np.sin(ang),
                                     -s * L * np.cos(ang)),
                             xytext=(0, 0),
                             arrowprops=dict(arrowstyle='->', color=color,
                                             lw=1.8, linestyle=ls))
            self.ax.plot([], [], color=color, ls=ls, lw=1.8, label=label)

        ray(ti, 'black', '-', 'Incident light', down=False)
        ray(to, COLOR_CURVE, '-', "o-ray (Snell's law)")
        ray(tew, '#2ca02c', '--', 'e-wave normal')
        ray(ter, '#d62728', '-', 'e-ray (energy flow)')
        self.ax.set_xlim(-1.3, 1.3)
        self.ax.set_ylim(-1.3, 1.3)
        self.ax.set_aspect('equal', adjustable='box')
        self.ax.legend(loc='upper right', fontsize=8)
        self.ax.set_xlabel('Interface direction')
        self.ax.set_ylabel('Normal direction')
        self.ax.set_title('Birefringent separation '
                          '(optic axis normal to surface; incidence plane '
                          'contains optic axis)', fontsize=11)
        rho = np.degrees(ter - tew)
        return (f'θ_i = {p["thetaI"]:g}°：θ_o = {np.degrees(to):.3f}°，'
                f'θ_e(波法线) = {np.degrees(tew):.3f}°\n'
                f'e 光线角 θ_S = {np.degrees(ter):.3f}°，'
                f'离散角 ρ = {rho:.3f}°\n'
                f'o 光折射率恒为 n_o；e 光按 n_e(θ) 满足折射定律，'
                f'能流再偏离波法线 ρ')

    def _malus(self, p):
        th = np.linspace(0, 180, 721)
        I = np.cos(th * DEG) ** 2
        self.ax.plot(th, I, color=COLOR_CURVE, lw=1.8)
        t = p['theta']
        Iv = float(np.cos(t * DEG) ** 2)
        self.ax.plot([t, t], [0, Iv], ':', color='#d62728', lw=1.4)
        self.ax.plot(t, Iv, 'o', color='#d62728', ms=7)
        self.ax.set_xlim(0, 180)
        self.ax.set_ylim(0, 1.08)
        self.ax.set_xlabel(axis_label('Angle θ between polarizer and analyzer '
                                      'transmission axes', '°'))
        self.ax.set_ylabel(axis_label('Relative intensity', 'normalized'))
        self.ax.set_title("Malus's law: I = I₀ cos²θ", fontsize=11)
        return (f'θ = {t:g}°：I/I₀ = cos²θ = {Iv:.4f}\n'
                f'θ = 90° 正交消光（I = 0）；周期 180°\n'
                f'自然光通过起偏器后光强减半，再经检偏器按 cos²θ 衰减')

    def state(self):
        return {'kind': self.kind.get(), 'cmap': self.cmap.get(),
                'params': self.vals()}

    def load_state(self, d):
        self._pause()
        self.kind.set(d.get('kind', '折射率椭球'))
        self.cmap.set(d.get('cmap', CMAPS[0]))
        self._pending = dict(d.get('params', {}))
        self._rebuild()
        self.update()


class App:
    def __init__(self, root):
        self.root = root
        root.title('Crystal — 晶体光学工作台')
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
        self.tab = CrystalTab(root)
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
            defaultextension='.crystal',
            filetypes=[('Crystal 参数', '*.crystal'),
                       ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.tab.state(), f, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('Crystal 参数', '*.crystal'),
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