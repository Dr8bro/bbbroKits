"""
foxLiAni — Fox-Li 腔模迭代工作台（tkinter/ttk + matplotlib，配套 foxLi.py）。
"""
import json
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import foxLi as fl

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, PanelMixin, apply_theme, PlotPane, InfoBox,
                   ParamRow, Transport, axis_label)


class FRow:
    """焦距/腰斑行：范围随镜面类型切换（球面 10-500 mm，高斯 0.05-2 mm）。"""

    def __init__(self, parent, label, default, cmd):
        self.frame = ttk.Frame(parent)
        ttk.Label(self.frame, text=label, width=9, anchor='e').pack(
            side=tk.LEFT)
        self.cmd = cmd
        self.lo, self.hi = 10.0, 500.0
        self.var = tk.DoubleVar(value=default)
        self.scale = ttk.Scale(self.frame, from_=self.lo, to=self.hi,
                               variable=self.var, orient=tk.HORIZONTAL,
                               command=self._slide)
        self.scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4))
        self.ent = ttk.Entry(self.frame, width=8)
        self.ent.insert(0, f'{default:g}')
        self.ent.pack(side=tk.LEFT)
        self.ent.bind('<Return>', self._commit)
        self.ent.bind('<FocusOut>', self._commit)
        self.frame.pack(fill=tk.X, pady=1)

    def _slide(self, _v):
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{self.var.get():g}')
        self.cmd()

    def _commit(self, _e=None):
        try:
            v = float(self.ent.get())
        except ValueError:
            self.ent.delete(0, tk.END)
            self.ent.insert(0, f'{self.var.get():g}')
            return
        v = min(self.hi, max(self.lo, v))
        changed = abs(v - self.var.get()) > 1e-9
        self.var.set(v)
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')
        if changed:
            self.cmd()

    def set_range(self, lo, hi, default):
        self.lo, self.hi = lo, hi
        self.scale.configure(from_=lo, to=hi)
        if not lo <= self.var.get() <= hi:
            self.set(default)

    def get(self):
        return self.var.get()

    def set(self, v):
        self.var.set(v)
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')


class FoxTab(PanelMixin, ttk.Frame):
    FLAGS = ['平面', '球面', '柱面x', '柱面y', '高斯反射率']
    FLAG_MAP = {'平面': 'plane', '球面': 'c', '柱面x': 'x', '柱面y': 'y',
                '高斯反射率': 'g'}
    SHOWS = ['幅度', '相位', '实部']
    PLOT_SHOWS = {'幅度': 'Amplitude', '相位': 'Phase', '实部': 'Real part'}
    PLOT_SHAPES = {'矩形': 'Rectangular', '圆形': 'Circular'}
    SPECS = [
        ('a', '镜半宽 mm', 0.05, 1, 0.3, 0.01),
        ('L', '腔长 cm', 2, 50, 10, 1),
        ('wave', '波长 nm', 400, 1600, 1064, 1),
        ('nGrid', '网格数', 40, 200, 100, 10),
        ('iters', '迭代数', 20, 600, 200, 10)]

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

        box = ttk.LabelFrame(self.panel, text=' Fox-Li 腔参数 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=2)
        self.dim = tk.StringVar(value='1d')
        for txt, val in (('条形腔 1D', '1d'), ('矩形腔 2D', '2d')):
            ttk.Radiobutton(row, text=txt, value=val, variable=self.dim,
                            command=self._dim).pack(side=tk.LEFT, padx=4)
        self.pbox = ttk.Frame(box)
        self.pbox.pack(fill=tk.X, pady=(4, 0))
        self.rows(self.pbox, self.SPECS, cmd=self._changed)
        self.order = self.combo(box, '模阶数', ['0', '1', '2', '3'], '0',
                                self._changed)
        mbox = ttk.LabelFrame(self.panel, text=' 反射镜 ', padding=8)
        mbox.pack(fill=tk.X, pady=(0, 8))
        self.m1 = self.combo(mbox, '镜1', self.FLAGS, self.FLAGS[0],
                             lambda _e: self._mirror(1))
        self.f1 = FRow(mbox, 'f1 mm', 100, self._changed)
        self.m2 = self.combo(mbox, '镜2', self.FLAGS, self.FLAGS[0],
                             lambda _e: self._mirror(2))
        self.f2 = FRow(mbox, 'f2 mm', 100, self._changed)
        self.tilt1 = ParamRow(mbox, '倾1 mrad', -1, 1, 0, 0.01,
                              self._changed)
        self.tilt2 = ParamRow(mbox, '倾2 mrad', -1, 1, 0, 0.01,
                              self._changed)
        self.shape = self.combo(mbox, '镜形状', ['矩形', '圆形'], '矩形',
                                self._changed)
        self.shape.configure(state='disabled')
        sbox = ttk.Frame(self.panel)
        sbox.pack(fill=tk.X, pady=(0, 8))
        self.show = self.combo(sbox, '显示', self.SHOWS, self.SHOWS[0],
                               lambda _e: self._mode_changed())
        self.anim = tk.BooleanVar(value=True)
        ttk.Checkbutton(sbox, text='迭代时显示中间帧',
                        variable=self.anim).pack(fill=tk.X, pady=(2, 0))
        self.tr = Transport(self.panel, self.step_back, self.toggle,
                            self.step_fwd, self.reset, prog_to=200,
                            on_play_reverse=self._toggle_play_reverse,
                            speed_to=100, speed_default=30,
                            speed_label='速度(迭代/秒):')
        self.tr.pack(fill=tk.X, pady=(0, 8))
        self.tr.prog.configure(command=self._scrub)
        self.sims = {'1d': None, '2d': None}
        self.cp = {'1d': [], '2d': []}
        self.times = {'1d': 0.0, '2d': 0.0}
        self._modes = {'1d': None, '2d': None}
        self._modes_key = {'1d': None, '2d': None}
        self._prep_busy = False
        self._prep_pending = False
        self.playing = False
        self._tick_id = None
        self._stop = None
        self._autoplay = True
        self._axes_key = None
        self.line = None
        self.im = None
        self.schedule()

    # ---- 参数与低阶模预处理 ----
    def _params(self):
        p = self.vals()
        dim = self.dim.get()
        n = int(p['nGrid']) if dim == '1d' else min(int(p['nGrid']), 100)
        return dict(a=p['a'] * 1e-3, L=p['L'] * 1e-2,
                    dWave=p['wave'] * 1e-9, nGrid=n,
                    dim=1 if dim == '1d' else 2,
                    shape='circle' if self.shape.get() == '圆形' else 'rect',
                    flag1=self.FLAG_MAP[self.m1.get()],
                    f1=self.f1.get() * 1e-3,
                    flag2=self.FLAG_MAP[self.m2.get()],
                    f2=self.f2.get() * 1e-3,
                    tilt1=self.tilt1.value() * 1e-3,
                    tilt2=self.tilt2.value() * 1e-3)

    def _modes_request(self):
        """模阶数 >0 时线程化逐阶求低阶模（deflate），不阻塞 UI。"""
        dim = self.dim.get()
        order = int(self.order.get())
        par = self._params()
        key = (order, tuple(par[k] for k in sorted(par)))
        if order == 0:
            self._modes[dim], self._modes_key[dim] = [], key
            return
        if self._modes_key[dim] == key and self._modes[dim] is not None:
            return
        if self._prep_busy:
            self._prep_pending = True
            return
        # 预处理期间旧模列表已失效：置空使 _ensure 返回 None，避免误播放
        self._prep_busy = True
        self._modes[dim] = None
        self._modes_key[dim] = None
        self.sims[dim] = None
        self.cp[dim] = []
        self.times[dim] = 0.0
        self._pause()
        result = {}

        def work():
            try:
                modes = []
                for _ in range(order):
                    sim = fl.FoxLi(deflate=modes, **par)
                    sim.run(200 if par['dim'] == 1 else 80)
                    modes.append(sim.u.copy())
                result['modes'] = modes
            except Exception as e:
                result['err'] = str(e)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        self._prep_poll(dim, key, th, result)

    def _prep_poll(self, dim, key, th, result):
        if th.is_alive():
            self.after(20, lambda: self._prep_poll(dim, key, th, result))
            return
        self._prep_busy = False
        if 'modes' in result:
            self._modes[dim], self._modes_key[dim] = result['modes'], key
        else:
            self._modes[dim], self._modes_key[dim] = [], key
            print(f'[foxLi] 低阶模预处理失败：{result.get("err")}')
        self.sims[dim] = None
        self.cp[dim] = []
        self.times[dim] = 0.0
        if self._prep_pending:
            self._prep_pending = False
            self._modes_request()
        self.schedule()

    def _ensure(self):
        dim = self.dim.get()
        if self.sims[dim] is None:
            if self._modes[dim] is None:
                return None
            sim = fl.FoxLi(deflate=self._modes[dim], **self._params())
            self.sims[dim] = sim
            self.cp[dim] = [(0, sim.u.copy(), [], None, None)]
            self.times[dim] = 0.0
        return self.sims[dim]

    def _mirror(self, idx):
        cb = self.m1 if idx == 1 else self.m2
        fr = self.f1 if idx == 1 else self.f2
        if self.FLAG_MAP[cb.get()] == 'g':
            fr.set_range(0.05, 2, 0.3)
        else:
            fr.set_range(10, 500, 100)
        self._changed()

    # ---- 迭代与检查点 ----
    def _cp_interval(self):
        return 1 if self.dim.get() == '1d' else 10

    def _step(self):
        dim = self.dim.get()
        sim = self.sims[dim]
        t0 = time.perf_counter()
        sim.step()
        self.times[dim] += time.perf_counter() - t0
        if sim.it % self._cp_interval() == 0:
            self.cp[dim].append((sim.it, sim.u.copy(), list(sim.hist),
                               sim.gamma, sim.loss))

    def _restore(self, n):
        """检查点回放：恢复到 ≤n 的最近快照再补步，实现单步后退。"""
        dim = self.dim.get()
        sim = self.sims[dim]
        base = max((c for c in self.cp[dim] if c[0] <= n),
                   key=lambda c: c[0])
        sim.u = base[1].copy()
        sim.hist = list(base[2])
        sim.it = base[0]
        sim.gamma, sim.loss = base[3], base[4]
        self.cp[dim] = [c for c in self.cp[dim] if c[0] <= base[0]]
        while sim.it < n:
            self._step()

    def _changed(self, *_a):
        self._pause()
        dim = self.dim.get()
        self.sims[dim] = None
        self.cp[dim] = []
        self.times[dim] = 0.0
        self._autoplay = True
        self.schedule()

    def _pause(self):
        self.playing = False
        if self._tick_id is not None:
            self.after_cancel(self._tick_id)
            self._tick_id = None
        self.tr.set_playing(False)

    def _maybe_autoplay(self):
        if self._autoplay and self.winfo_viewable():
            self._autoplay = False
            sim = self.sims[self.dim.get()]
            # 已完成的运行不自动重播（▶ 手动仍可重播）
            if sim is not None and sim.it >= int(self.vals()['iters']):
                return
            self.toggle()

    def toggle(self):
        if self.playing:
            self._pause()
            self._progress()
            return
        self.start()

    def _toggle_play_reverse(self):
        if self.playing:
            self._pause()
            self._progress()
            return
        self.start(reverse=True)

    def start(self, reverse=False):
        if self.playing:
            return
        sim = self._ensure()
        if sim is None:
            return
        target = int(self.vals()['iters'])
        if reverse:
            if sim.it <= 0:
                while sim.it < target:
                    self._step()
                self.render()
                self.tr.set_progress(sim.it)
        elif sim.it >= target:
            self.sims[self.dim.get()] = None
            sim = self._ensure()
        self._stop = None
        self._direction = -1 if reverse else 1
        self._start()

    def _start(self):
        self.playing = True
        self.tr.set_playing(True)
        self._tick_id = self.after(0, self._tick)

    def _tick(self):
        self._tick_id = None
        if not self.playing:
            return
        dim = self.dim.get()
        sim = self.sims[dim]
        target = int(self.vals()['iters'])
        if self._direction < 0:
            if sim.it <= 0:
                self.playing = False
                self.tr.set_playing(False)
                self.render()
                self._progress()
                return
            self._restore(sim.it - 1)
        else:
            self._step()
        if self.anim.get():
            self.render()
        self.tr.set_progress(sim.it)
        self._progress()
        stop = target if self._stop is None else self._stop
        done = sim.it <= 0 if self._direction < 0 else sim.it >= stop
        if done:
            self.playing = False
            self.tr.set_playing(False)
            self._stop = None
            self.render()
            self._progress(final=self._direction > 0 and sim.it >= target)
        else:
            sp = self.tr.speed.get()
            interval = 0 if sp <= 0 else max(1, int(1000 / sp))
            self._tick_id = self.after(interval, self._tick)

    def step_fwd(self):
        self._pause()
        sim = self._ensure()
        if sim is None:
            return
        target = int(self.vals()['iters'])
        if sim.it >= target:
            return
        self._step()
        self.render()
        self.tr.set_progress(sim.it)
        self._progress(final=sim.it >= target)

    def step_back(self):
        self._pause()
        sim = self._ensure()
        if sim is None or sim.it == 0:
            return
        self._restore(sim.it - 1)
        self.render()
        self.tr.set_progress(sim.it)
        self._progress()

    def reset(self):
        self._pause()
        dim = self.dim.get()
        self.sims[dim] = None
        self._ensure()
        self.render()
        self.tr.set_progress(0)
        self._progress()

    def _scrub(self, v):
        n = int(round(float(v)))
        sim = self.sims[self.dim.get()]
        if sim is None or n == sim.it:
            return
        self._pause()
        n = min(max(n, 0), int(self.vals()['iters']))
        if n < sim.it:
            self._restore(n)
            self.render()
            self.tr.set_progress(sim.it)
            self._progress()
        else:
            self._stop = n
            self._direction = 1
            self._start()

    def _dim(self):
        self._pause()
        self._axes_key = None
        self.shape.configure(state='disabled' if self.dim.get() == '1d'
                             else 'readonly')
        self.schedule()

    def _mode_changed(self):
        self._axes_key = None
        self._build_axes()
        self.render()

    def update(self):
        self.tr.prog.configure(to=int(self.vals()['iters']))
        self.shape.configure(state='disabled' if self.dim.get() == '1d'
                             else 'readonly')
        self._modes_request()
        sim = self._ensure()
        if sim is None:
            self.info.set(f'模阶数 {self.order.get()}：'
                          f'后台线程逐阶求解低阶模（deflate 投影）……')
            return
        self.render()
        self._progress()
        self._maybe_autoplay()

    # ---- 绘图 ----
    def _build_axes(self):
        p = self.vals()
        key = (self.dim.get(), self.show.get(), round(p['a'], 6))
        if self._axes_key == key:
            return
        self._axes_key = key
        self.drop_colorbar()
        self.ax.clear()
        mode = self.show.get()
        mode_name = self.PLOT_SHOWS[mode]
        if self.dim.get() == '1d':
            self.im = None
            self.line, = self.ax.plot([], [], color=COLOR_CURVE, lw=1.8)
            self.ax.set_xlim(-p['a'], p['a'])
            if mode == '幅度':
                self.ax.set_ylim(0, 1.08)
            elif mode == '相位':
                self.ax.set_ylim(-np.pi, np.pi)
            else:
                self.ax.set_ylim(-1.08, 1.08)
            self.ax.set_xlabel(axis_label('x', 'mm'))
            self.ax.set_ylabel(mode_name)
        else:
            self.line = None
            cmap = {'幅度': 'jet', '相位': 'hsv', '实部': 'coolwarm'}[mode]
            lo, hi = {'幅度': (0, 1), '相位': (-np.pi, np.pi),
                      '实部': (-1, 1)}[mode]
            self.im = self.ax.imshow(np.zeros((2, 2)),
                                     extent=(-p['a'], p['a'],
                                             -p['a'], p['a']),
                                     origin='lower', cmap=cmap,
                                     vmin=lo, vmax=hi, aspect='equal')
            self.add_colorbar(self.im, mode_name)
            self.ax.set_xlabel(axis_label('x', 'mm'))
            self.ax.set_ylabel(axis_label('y', 'mm'))

    def _progress(self, final=False):
        dim = self.dim.get()
        sim = self.sims[dim]
        if sim is None:
            return
        p = self.vals()
        target = int(p['iters'])
        nf = (p['a'] * 1e-3) ** 2 / (p['wave'] * 1e-9 * p['L'] * 1e-2)
        g = f'{sim.gamma:.6f}' if sim.gamma is not None else '—'
        loss = f'{sim.loss * 100:.3f}%' if sim.loss is not None else '—'
        per = self.times[dim] / sim.it * 1e3 if sim.it else 0.0
        state = '完成' if sim.it >= target else \
            '播放中' if self.playing else '就绪'
        line1 = (f'迭代 {sim.it}/{target}（{state}）；|γ| = {g}；'
                 f'往返损耗 = {loss}；单趟 {per:.2f} ms')
        if final:
            line1 += f'；总耗时 {self.times[dim]:.2f} s'
        std = f'{np.std(sim.hist[-20:]):.2e}' if len(sim.hist) >= 2 else '—'
        n = sim.u.shape[0]
        cap = '（2D 网格上限 100）' if sim.dim == 2 and \
            int(p['nGrid']) > 100 else ''
        line2 = (f'末20次 |γ| 标准差 {std}；菲涅尔数 N_F = {nf:.2f}；'
                 f'网格 {n}{"²" if sim.dim == 2 else ""}{cap}')
        wx, wy, cx, cy = sim.spot_size()
        line3 = f'光斑 w_x = {wx * 1e6:.1f} µm'
        if wy is not None:
            line3 += f'，w_y = {wy * 1e6:.1f} µm'
        line3 += f'；质心 ({cx * 1e6:.1f}'
        if cy is not None:
            line3 += f', {cy * 1e6:.1f}'
        line3 += ') µm'
        if int(self.order.get()) > 0:
            line3 += f'；阶数 {self.order.get()}（deflate 去低阶）'
        self.info.set(line1 + '\n' + line2 + '\n' + line3)

    def render(self):
        sim = self.sims[self.dim.get()]
        if sim is None:
            return
        self._build_axes()
        mode = self.show.get()
        u = sim.u
        arr = {'幅度': np.abs(u), '相位': np.angle(u), '实部': u.real}[mode]
        if self.line is not None:
            self.line.set_data(sim.x * 1e3, arr)
            self.ax.set_title(f'Strip-cavity self-reproducing mode '
                              f'(iteration {sim.it})', fontsize=11)
        else:
            self.im.set_data(arr)
            tag = self.PLOT_SHAPES[self.shape.get()]
            self.ax.set_title(f'{tag} cavity self-reproducing mode · '
                              f'{self.PLOT_SHOWS[mode]} (iteration {sim.it})',
                              fontsize=11)
        self.pane.canvas.draw_idle()

    def state(self):
        return {'dim': self.dim.get(), 'show': self.show.get(),
                'm1': self.m1.get(), 'm2': self.m2.get(),
                'f1': self.f1.get(), 'f2': self.f2.get(),
                'tilt1': self.tilt1.value(), 'tilt2': self.tilt2.value(),
                'shape': self.shape.get(), 'order': self.order.get(),
                'anim': bool(self.anim.get()), 'params': self.vals()}

    def load_state(self, d):
        self._pause()
        self.dim.set(d.get('dim', '1d'))
        self.show.set(d.get('show', self.SHOWS[0]))
        self.m1.set(d.get('m1', self.FLAGS[0]))
        self.m2.set(d.get('m2', self.FLAGS[0]))
        for cb, fr in ((self.m1, self.f1), (self.m2, self.f2)):
            if self.FLAG_MAP[cb.get()] == 'g':
                fr.set_range(0.05, 2, 0.3)
            else:
                fr.set_range(10, 500, 100)
        self.f1.set(d.get('f1', 100))
        self.f2.set(d.get('f2', 100))
        self.tilt1.set(d.get('tilt1', 0))
        self.tilt2.set(d.get('tilt2', 0))
        self.shape.set(d.get('shape', '矩形'))
        self.order.set(d.get('order', '0'))
        self.anim.set(d.get('anim', True))
        self._pending = dict(d.get('params', {}))
        self.rows(self.pbox, self.SPECS, cmd=self._changed)
        self.sims = {'1d': None, '2d': None}
        self.cp = {'1d': [], '2d': []}
        self.times = {'1d': 0.0, '2d': 0.0}
        self._modes = {'1d': None, '2d': None}
        self._modes_key = {'1d': None, '2d': None}
        self._axes_key = None
        self._autoplay = True
        self.update()


class App:
    def __init__(self, root):
        self.root = root
        root.title('FoxLi — 腔模迭代工作台')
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
        self.tab = FoxTab(root)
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
            defaultextension='.foxli',
            filetypes=[('FoxLi 参数', '*.foxli'), ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.tab.state(), f, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('FoxLi 参数', '*.foxli'), ('所有文件', '*.*')])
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