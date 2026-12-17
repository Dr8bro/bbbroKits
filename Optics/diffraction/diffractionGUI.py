"""diffractionView — 单帧衍射工作台（tkinter/ttk + matplotlib，配套 diffraction.py）。

设计风格参照 fourierGUI：左侧 matplotlib 双图（二维强度 + 中心剖面），
右侧 300px 控制面板。无动画，参数防抖即时重算。
孔径：单缝/双缝/光栅/矩孔/圆孔/不透明圆(泊松亮斑)/不透明条/波带片/三角孔；
照明：平面波/点源球面波/高斯光束；观察：自由传播(四算法+基尔霍夫)/透镜焦面。
"""
import json
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import diffraction as df

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, PanelMixin, apply_theme, pick_cmap,
                   PlotPane, InfoBox, axis_label)
CMAPS = ['波长色', '灰度', '伪彩']
METHODS = ['双FFT', '单FFT', '卷积', '角谱', '基尔霍夫']
MCODE = {'双FFT': 'd', '单FFT': 's', '卷积': 't', '角谱': 'a', '基尔霍夫': 'k'}
HOLES = ['单缝', '双缝', '光栅', '矩孔', '圆孔', '泊松亮斑', '不透明条',
         '波带片', '三角孔']
ILLUM = ['平面波', '点源球面波', '高斯光束']
OBS = ['自由传播', '透镜焦面']
PLOT_METHODS = {'双FFT': 'Double FFT', '单FFT': 'Single FFT',
                '卷积': 'Convolution', '角谱': 'Angular spectrum',
                '基尔霍夫': 'Kirchhoff'}
PLOT_HOLES = {'单缝': 'Single slit', '双缝': 'Double slit', '光栅': 'Grating',
              '矩孔': 'Rectangular aperture', '圆孔': 'Circular aperture',
              '泊松亮斑': 'Poisson spot', '不透明条': 'Opaque strip',
              '波带片': 'Zone plate', '三角孔': 'Triangular aperture'}


class DiffTab(PanelMixin, ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=6)
        self._after = None
        self._pending = {}
        self.panel = ttk.Frame(self, width=300, padding=(8, 8, 10, 8))
        self.panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.panel.pack_propagate(False)
        self.pane = PlotPane(self, figsize=(8.6, 6.4))
        self.pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ax = self.pane.fig.add_subplot(1, 2, 1)
        self.axc = self.pane.fig.add_subplot(1, 2, 2)
        self.cb = None
        self.info = InfoBox(self.panel)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)

        box = ttk.LabelFrame(self.panel, text=' 衍射配置 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.hole = self.combo(box, '孔径', HOLES, HOLES[0], self._rebuild_cb)
        self.illum = self.combo(box, '照明', ILLUM, ILLUM[0],
                                self._rebuild_cb)
        self.obs = self.combo(box, '观察', OBS, OBS[0], self._rebuild_cb)
        self.method = self.combo(box, '算法', METHODS, METHODS[0])
        self.zonekind = self.combo(box, '波带片', ['振幅型', '相位型'],
                                   '振幅型')
        self.pbox = ttk.Frame(box)
        self.pbox.pack(fill=tk.X, pady=(4, 0))
        self.cmap = self.combo(box, '配色', CMAPS, CMAPS[1])
        ttk.Button(box, text='算法耗时对比', command=self.bench).pack(
            fill=tk.X, pady=(4, 0))
        self.im = self.ax.imshow(np.zeros((2, 2)), extent=(-1, 1, -1, 1),
                                 origin='lower', cmap='gray', aspect='equal')
        self.add_colorbar(self.im)
        self.ax.set_xlabel(axis_label('x', 'mm'))
        self.ax.set_ylabel(axis_label('y', 'mm'))
        self._bench_queue = []
        self._bench_busy = False
        self._rebuild()
        self.update()

    # ---- 参数规格 ----
    def _specs(self):
        hole, illum, obs = self.hole.get(), self.illum.get(), self.obs.get()
        zlabel = '焦距 m' if obs == '透镜焦面' else '传播距 m'
        zdef = 0.02 if hole in ('泊松亮斑', '不透明条') else 0.5
        ndef = 200 if hole == '光栅' else 100
        wdef = 3 if hole == '光栅' else 6
        specs = [('wave', '波长 nm', 380, 780, 632.8, 1),
                 ('z', zlabel, 0.005, 2, zdef, 0.005),
                 ('nGrid', '网格数', 40, 200, ndef, 10),
                 ('dPane', '窗口 mm', 1, 40, wdef, 0.5)]
        if hole in ('单缝', '双缝', '矩孔', '圆孔', '泊松亮斑', '不透明条',
                    '三角孔'):
            specs.append(('w', '特征宽 mm', 0.05, 2, 0.3, 0.01))
        if hole in ('双缝', '矩孔', '光栅'):
            specs.append(('h', '孔高 mm', 0.05, 4, 1, 0.05))
        if hole == '双缝':
            specs.append(('sep', '缝距 mm', 0.1, 3, 0.6, 0.05))
        if hole == '光栅':
            specs += [('N', '缝数', 2, 20, 8, 1),
                      ('sep', '周期 mm', 0.05, 1, 0.2, 0.01),
                      ('duty', '占空比', 0.1, 0.9, 0.5, 0.05)]
        if illum == '点源球面波':
            specs.append(('dSource', '源孔距 m', 0.05, 1, 0.5, 0.01))
        if illum == '高斯光束':
            specs.append(('w0', '腰斑 mm', 0.05, 3, 0.8, 0.05))
        return specs

    def _rebuild_cb(self, _e=None):
        if self.hole.get() == '光栅' and self.obs.get() == '自由传播':
            self.obs.set('透镜焦面')
        self._rebuild()
        self.schedule()

    def _rebuild(self):
        self.rows(self.pbox, self._specs())
        self.zonekind.configure(
            state='readonly' if self.hole.get() == '波带片' else 'disabled')
        self.method.configure(
            state='disabled' if self.obs.get() == '透镜焦面' else 'readonly')

    # ---- 计算 ----
    def _mask(self, x, y, p, hole):
        w = p.get('w', 0.3) * 1e-3
        h = p.get('h', 1) * 1e-3
        win = p['dPane'] * 1e-3
        if hole == '单缝':
            return df.rect_mask(x, y, w, win)
        if hole == '双缝':
            s = p['sep'] * 1e-3
            return df.rect_mask(x - s / 2, y, w, h) + \
                df.rect_mask(x + s / 2, y, w, h)
        if hole == '光栅':
            per = p['sep'] * 1e-3
            g = df.grating_mask(x, y, per, p['duty'],
                                dx=float(x[0, 1] - x[0, 0]))
            return g * df.rect_mask(x, y, int(p['N']) * per, h)
        if hole == '矩孔':
            return df.rect_mask(x, y, w, h)
        if hole == '圆孔':
            return df.circle_mask(x, y, w / 2)
        if hole == '泊松亮斑':
            return 1 - df.circle_mask(x, y, w / 2)
        if hole == '不透明条':
            return 1 - df.rect_mask(x, y, w, win)
        if hole == '波带片':
            kind = 'phase' if self.zonekind.get() == '相位型' else 'amp'
            return df.zone_plate_mask(x, y, p['wave'] * 1e-9, p['z'], kind)
        tri = [(-w / 2, -w / 2), (w / 2, -w / 2), (0, w / 2)]
        return df.polygon_mask(x, y, tri)

    def _compute(self, method, p, hole, illum, obs):
        """返回 (U, dxo, note)；纯 numpy，可在线程中调用。"""
        lam = p['wave'] * 1e-9
        z = p['z']
        n = int(p['nGrid'])
        win = p['dPane'] * 1e-3
        note = ''
        if method == 'k' and obs == '自由传播':
            if illum != '点源球面波':
                note = '基尔霍夫积分仅支持点源照明，已按点源计算\n'
            nh = 24
            span = max(p.get('w', 0.3), p.get('sep', 0) *
                       p.get('N', 1)) * 1.6
            dxh = span * 1e-3 / (2 * nh)
            xh, yh = df.grid(nh, dxh)
            mh = self._mask(xh, yh, p, hole)
            ns = min(n, 60)
            xs, ys = df.grid(ns, win / (2 * ns))
            U = df.kirchhoff(xh, yh, mh, xs, ys,
                             p.get('dSource', 0.5), z, lam)
            return U, win / (2 * ns), note + \
                f'基尔霍夫直接积分：屏网格截为 {2 * ns + 1}² 以控制耗时\n'
        dx = win / (2 * n)
        x, y = df.grid(n, dx)
        u0 = self._mask(x, y, p, hole).astype(complex)
        if illum == '点源球面波':
            s = np.sqrt(x ** 2 + y ** 2 + p.get('dSource', 0.5) ** 2)
            u0 = u0 * np.exp(1j * 2 * np.pi / lam * s) / (1j * lam * s)
        elif illum == '高斯光束':
            u0 = u0 * df.gaussian_field(x, y, p.get('w0', 0.8) * 1e-3)
        if obs == '透镜焦面':
            U, dxo = df.fraunhofer_lens(u0, dx, z, lam)
            note += (f'透镜后焦面 = 入射场傅里叶变换；'
                     f'输出步长 λf/(N·dx) = {dxo * 1e6:.2f} µm\n')
        else:
            U, dxo = df.fresnel_propagate(u0, dx, z, lam, method)
            if method == 's':
                note += (f'单FFT 输出窗口由采样关系决定 '
                         f'= {dxo * (2 * n + 1) * 1e3:.2f} mm\n')
        return U, dxo, note

    def _sampling(self, p):
        """采样临界距离 z_c = N dx²/λ：d/a 需 z≤z_c，s 需 z≥z_c，t 需 z≥4z_c。"""
        n = int(p['nGrid'])
        dx = p['dPane'] * 1e-3 / (2 * n)
        zc = (2 * n + 1) * dx ** 2 / (p['wave'] * 1e-9)
        return zc, {'d': p['z'] <= zc, 'a': p['z'] <= zc,
                    's': p['z'] >= zc, 't': p['z'] >= 4 * zc, 'k': True}

    def update(self):
        p = self.vals()
        hole, illum, obs = self.hole.get(), self.illum.get(), self.obs.get()
        method = MCODE[self.method.get()]
        note = ''
        zc = None
        if obs == '自由传播':
            zc, valid = self._sampling(p)
            if not valid[method]:
                method = 's' if p['z'] >= zc else 'd'
                self.method.set({v: k for k, v in MCODE.items()}[method])
                note = (f'原算法不满足采样条件，已自动切换为'
                        f'{self.method.get()}\n')
        t0 = time.perf_counter()
        U, dxo, note2 = self._compute(method, p, hole, illum, obs)
        note += note2
        ms = (time.perf_counter() - t0) * 1e3
        I = np.abs(U) ** 2
        ext = dxo * U.shape[0] / 2 * 1e3
        self.im.set_data(I)
        self.im.set_extent((-ext, ext, -ext, ext))
        self.im.set_cmap(pick_cmap(self.cmap.get(),
                                   df.wavelength_rgb(p['wave'])))
        self.im.set_clim(0, I.max() or 1.0)
        self.cb.update_normal(self.im)
        tag = (PLOT_METHODS[self.method.get()] if obs == '自由传播'
               else 'Lens Fourier transform')
        self.ax.set_title(f'Aperture diffraction intensity: '
                          f'{PLOT_HOLES[hole]} · {tag}', fontsize=11)
        c = I.shape[0] // 2
        xc = (np.arange(I.shape[1]) - c) * dxo * 1e3
        self.axc.clear()
        self.axc.plot(xc, I[c], color=COLOR_CURVE, lw=1.5)
        self.axc.set_xlim(-ext, ext)
        self.axc.set_ylim(0, I[c].max() * 1.08 or 1)
        self.axc.set_xlabel(axis_label('x', 'mm'))
        self.axc.set_ylabel('Relative intensity')
        self.axc.set_title('Central profile', fontsize=11)
        lam = p['wave'] * 1e-9
        nf = df.fresnel_number(p.get('w', 0.3) * 1e-3 / 2, p['z'], lam)
        extra = ''
        if hole == '圆孔':
            extra = f'艾里斑半径 1.22λz/D = {df.airy_radius(p["z"], p["w"] * 1e-3, lam) * 1e3:.3f} mm\n'
        elif hole == '泊松亮斑':
            extra = f'中心亮斑 I(0) = {I[c, c]:.3g}（几何阴影中心应为亮）\n'
        elif hole == '光栅':
            extra = (f'主极大 sinθ=mλ/d，屏上 x≈mλz/d，'
                     f'一级位置 {lam * p["z"] / (p["sep"] * 1e-3) * 1e3:.3f} mm\n')
        elif hole == '波带片':
            extra = f'波带片焦距 f = z = {p["z"]:g} m，环带 r_n=√(nλf)\n'
        samp = '' if zc is None else (
            f'采样临界距 z_c = N·dx²/λ = {zc * 1e3:.2f} mm：'
            f'双FFT/角谱需 z≤z_c，单FFT需 z≥z_c，卷积需 z≥4z_c\n')
        self.info.set(
            note + extra + samp +
            f'输出窗口 ±{ext:.2f} mm，网格 {U.shape[0]}²，'
            f'步长 {dxo * 1e6:.2f} µm；菲涅尔数 N_F = {nf:.2f}\n'
            f'照明 {illum}；本次计算 {ms:.1f} ms')
        self.pane.canvas.draw_idle()

    # ---- 算法基准（线程化，不阻塞 UI） ----
    def bench(self):
        if self._bench_busy:
            return
        if self.obs.get() == '透镜焦面':
            self.info.set('透镜焦面固定使用单FFT傅里叶变换，无算法对比。')
            return
        self._bench_busy = True
        self._bench_queue = list(METHODS)
        self._bench_lines = []
        self._bench_p = self.vals()
        self._bench_cfg = (self.hole.get(), self.illum.get(), self.obs.get())
        self.after(0, self._bench_tick)

    def _bench_tick(self):
        name = self._bench_queue.pop(0)
        if self._bench_cfg[2] == '自由传播':
            _, valid = self._sampling(self._bench_p)
            if not valid[MCODE[name]]:
                self._bench_lines.append((name, None, '欠采样跳过'))
                self._bench_next()
                return
        self.info.set(f'算法耗时对比：{name} 计算中……'
                      f'（已完成 {len(self._bench_lines)}/{len(METHODS)}）')
        result = {}
        p = self._bench_p
        hole, illum, obs = self._bench_cfg

        def work():
            t0 = time.perf_counter()
            try:
                self._compute(MCODE[name], p, hole, illum, obs)
                result['ms'] = (time.perf_counter() - t0) * 1e3
            except Exception as e:
                result['err'] = str(e)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        self._bench_poll(name, th, result)

    def _bench_next(self):
        if self._bench_queue:
            self.after(10, self._bench_tick)
        else:
            self._bench_finish()

    def _bench_poll(self, name, th, result):
        if th.is_alive():
            self.after(20, lambda: self._bench_poll(name, th, result))
            return
        if 'ms' in result:
            self._bench_lines.append((name, result['ms'], ''))
        else:
            self._bench_lines.append((name, None, '失败'))
            print(f'[bench] {name} 失败：{result.get("err")}')
        self._bench_next()

    def _bench_finish(self):
        self._bench_busy = False
        okl = [b for _, b, _ in self._bench_lines if b is not None]
        fastest = min(okl) if okl else 1.0
        p = self._bench_p
        lines = [f'算法耗时对比（网格 {int(p["nGrid"])}²，窗口 '
                 f'{p["dPane"]:g} mm，孔径 {self._bench_cfg[0]}，单次计算）:']
        for a, b, tag in self._bench_lines:
            lines.append(f'{a}: {tag}' if b is None else
                         f'{a}: {b:.1f} ms（×{b / fastest:.1f}）')
        text = '\n'.join(lines)
        self.info.set(text)
        print(text)

    def state(self):
        return {'method': self.method.get(), 'hole': self.hole.get(),
                'illum': self.illum.get(), 'obs': self.obs.get(),
                'zonekind': self.zonekind.get(), 'cmap': self.cmap.get(),
                'params': self.vals()}

    def load_state(self, d):
        self.method.set(d.get('method', METHODS[0]))
        self.hole.set(d.get('hole', HOLES[0]))
        self.illum.set(d.get('illum', ILLUM[0]))
        self.obs.set(d.get('obs', OBS[0]))
        self.zonekind.set(d.get('zonekind', '振幅型'))
        self.cmap.set(d.get('cmap', CMAPS[1]))
        self._pending = dict(d.get('params', {}))
        self._rebuild()
        self.update()


class App:
    def __init__(self, root):
        self.root = root
        root.title('Diffraction — 单帧衍射工作台')
        root.geometry('1360x800')
        root.minsize(1080, 640)
        apply_theme(root)
        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label='保存参数', command=self.save)
        fmenu.add_command(label='载入参数', command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label='退出', command=self._on_close)
        menu.add_cascade(label='文件', menu=fmenu)
        root.config(menu=menu)
        self.tab = DiffTab(root)
        self.tab.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _on_close(self):
        self.root.update_idletasks()
        self.root.destroy()

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.diffraction',
            filetypes=[('Diffraction 参数', '*.diffraction'),
                       ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.tab.state(), f, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('Diffraction 参数', '*.diffraction'),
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