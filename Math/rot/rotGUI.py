# -*- coding: utf-8 -*-
"""rotAni — 三维旋转演示工作台 (tkinter + matplotlib + numpy + PIL)

纯数学核心见 rot.py (import rot as rt)。左侧 3D 绘图窗格 (uiKit.PlotPane +
导航工具栏)，右侧可滚动控制面板，工具箱风格。

转换：欧拉A / 欧拉B / 轴角 / 四元数 / 4x4 齐次矩阵 五表示任选其一为「基准」，
「基准与转换」区域仅保留同一行的基准下拉与「同步」按钮：点「同步」把基准值
更新到其余四种；两组欧拉各带 12 轴序 + 内旋/外旋选择（默认 A=ZYX 内旋、
B=ZXZ 内旋，不同生成方案）。反演/拆解核心方法保留，但不占用该区域控件。

物体与动画（保留原功能）：立方体/球体 + PIL 贴图；步进「平移+旋转」动画
(⏮ 上一步逆运动 / ▶ 播放 / ⏭ 下一步 / ↺ 重置)，更新频率=步/秒；实时源点/终点/
夹角状态；axis/网格/转轴/参考系 显示开关与坐标范围。

性能：场景图元一次构建、逐帧只更新顶点/坐标 (Poly3DCollection.set_verts /
set_data_3d)，不再每帧 fig.clear+voxels/plot_surface；播放与拖动重放的纯计算
经 uiKit.StepThread / async_call 放工作线程，UI 线程只绘图，避免卡顿。
"""
import math
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, filedialog

import copy
import numpy as np
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import rot as rt
from uiKit import (Transport, PlotPane, InfoBox, StepThread, async_call,
                   apply_theme)
from resourceKit import resource_path

from matplotlib import colors as mcolors
from matplotlib.transforms import IdentityTransform
from mpl_toolkits.mplot3d import art3d, proj3d

PROG_TO = 200          # 步数上限（进度滑条）
SPHERE_U = 96          # 有贴图球体的经向网格
SPHERE_V = 49          # 有贴图球体的纬向网格
CUBE_TEXTURE_SIZE = 1024
EKEYS = {'eulerA': ['A0', 'A1', 'A2'], 'eulerB': ['B0', 'B1', 'B2'],
         'aa': ['aa0', 'aa1', 'aa2', 'aa3'],
         'quat': ['q0', 'q1', 'q2', 'q3']}
DEFAULTS = {'A0': 30, 'A1': 20, 'A2': 10, 'B0': 0, 'B1': 0, 'B2': 0,
            'aa0': 0, 'aa1': 0, 'aa2': 1, 'aa3': 0,
            'q0': 1, 'q1': 0, 'q2': 0, 'q3': 0,
            'x0': 0, 'y0': 0, 'z0': 0, 'x1': 1, 'y1': 1, 'z1': 1,
            'cd': 0.5, 'off': 0.25, 'ad': 1,
            'dx': 0, 'dy': 0, 'dz': 0, 'axL': -2, 'axR': 2}
CONV = {'eulerA': '欧拉A：12 轴序 × 内/外旋（位置角）',
        'eulerB': '欧拉B：12 轴序 × 内/外旋（位置角）',
        'aa': 'Rodrigues：单位轴 + 角度(度)',
        'quat': '[w,x,y,z]，自动归一化',
        'mat4': '末列位移；旋转块 SVD 正交化'}


# 几何体：含 PIL 贴图与 matplotlib 绘制（非纯 numpy），保留在视图。
class Body:
    def __init__(self, v0, v1, ad, cd, offset=0, shape='cube',
                 texture_path=None):
        self.x = np.array([ad, 0, 0]) + v0
        self.y = np.array([0, ad, 0]) + v0
        self.z = np.array([0, 0, ad]) + v0
        self.v = np.array(v1)
        self.p0 = np.array(v0, float)
        self.orientation = np.eye(3)   # 物体局部坐标 → 世界坐标，贴图共用同一姿态
        self.shape = shape
        self.texture_path = texture_path
        self.texture_image = None
        self.texture_pixels = None
        self.sphere_radius = None
        if shape == 'cube':
            self.addCube(cd, offset)
        elif shape == 'sphere':
            self.addSphere(cd)
        if texture_path:
            self.load_texture(texture_path)
        self.traces = [self.v]

    def load_texture(self, path):
        try:
            img = Image.open(path).convert('RGBA')
            img.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            self.texture_image = img
            self.texture_pixels = np.asarray(img, dtype=np.float32) / 255.0
            self.texture_path = path
        except Exception as e:
            print(f'加载贴图失败: {e}')
            self.texture_image = None

    def addCube(self, cd, offset=0):
        x, y, z = np.indices((2, 2, 2)) * cd - offset
        p = self.p0
        self.cube = [x + p[0], y + p[1], z + p[2]]
        self.sphere = None

    def addSphere(self, radius, n_u=SPHERE_U, n_v=SPHERE_V):
        self.sphere_radius = float(radius)
        u = np.linspace(0, 2 * np.pi, n_u)
        v = np.linspace(0, np.pi, n_v)
        self.sphere_u, self.sphere_v = u, v
        x = radius * np.outer(np.cos(u), np.sin(v)) + self.p0[0]
        y = radius * np.outer(np.sin(u), np.sin(v)) + self.p0[1]
        z = radius * np.outer(np.ones(np.size(u)), np.cos(v)) + self.p0[2]
        self.sphere = [x, y, z]
        self.cube = None

    def _rigid_move(self, points, r, rotMat):
        """所有顶点共用“旧中心旋转 + 平移”的同一次刚体变换。"""
        arr = np.asarray(points, float)
        shape = arr.shape
        flat = arr.reshape(3, -1)
        moved = (rotMat @ (flat - self.p0[:, None]) +
                 self.p0[:, None] + r[:, None])
        return moved.reshape(shape)

    def moveWith(self, r, rotMat):
        r = np.asarray(r, float).reshape(3)
        rotMat = np.asarray(rotMat, float).reshape(3, 3)
        # 先基于旧 p0 计算全部几何，再一次性提交；避免纹理顶点、坐标架和
        # 平移中心看到不同帧，也保证工作线程重绑定属性而不就地改旧快照。
        axes = [self._rigid_move(v, r, rotMat)
                for v in (self.x, self.y, self.z, self.v)]
        if self.shape == 'cube':
            geometry = list(self._rigid_move(np.stack(self.cube), r, rotMat))
        elif self.shape == 'sphere':
            geometry = list(self._rigid_move(np.stack(self.sphere), r, rotMat))
        else:
            geometry = None
        self.x, self.y, self.z, self.v = axes
        if self.shape == 'cube':
            self.cube = geometry
        elif self.shape == 'sphere':
            self.sphere = geometry
        self.orientation = rotMat @ self.orientation
        self.p0 = self.p0 + r
        self.traces.append(self.v.copy())

    def snapshot(self):
        body = copy.copy(self)
        body.traces = list(self.traces)
        return body

    def moveVeces(self, r, rotMat):
        r = np.asarray(r, float).reshape(3)
        rotMat = np.asarray(rotMat, float).reshape(3, 3)
        self.x, self.y, self.z, self.v = [
            self._rigid_move(v, r, rotMat)
            for v in (self.x, self.y, self.z, self.v)]

    def moveCube(self, r, rotMat):
        r = np.asarray(r, float).reshape(3)
        rotMat = np.asarray(rotMat, float).reshape(3, 3)
        self.cube = list(self._rigid_move(np.stack(self.cube), r, rotMat))

    def moveSphere(self, r, rotMat):
        r = np.asarray(r, float).reshape(3)
        rotMat = np.asarray(rotMat, float).reshape(3, 3)
        self.sphere = list(self._rigid_move(np.stack(self.sphere), r, rotMat))

    # 场景图元顶点（供 RotApp 增量更新；绘制本身在 RotApp._build_scene）。
    def cube_verts(self):
        x, y, z = self.cube
        v = np.stack([x.ravel(), y.ravel(), z.ravel()], axis=-1)
        faces = [[0, 2, 6, 4], [1, 3, 7, 5], [0, 1, 5, 4],
                 [2, 3, 7, 6], [0, 1, 3, 2], [4, 5, 7, 6]]
        return v[faces]                      # (6, 4, 3)


def quad_verts(x, y, z):
    """网格 → 四边形顶点列 (Q, 4, 3)，绕序与 mpl plot_surface 一致。"""
    def q(a):
        return np.stack([a[:-1, :-1], a[:-1, 1:],
                         a[1:, 1:], a[1:, :-1]], axis=-1)
    return np.stack([q(x), q(y), q(z)], axis=-1).reshape(-1, 4, 3)


class RotApp:
    def __init__(self, root):
        self.root = root
        root.title('rot — 三维旋转演示：双欧拉(12轴序)/轴角/四元数/4x4 + 物体动画')
        root.geometry('1280x800')
        apply_theme(root)
        self.src = 'eulerA'
        self.R = np.eye(3)
        self.t = np.zeros(3)
        self.k = 0
        self.n_min = 0
        self.n_max = PROG_TO
        self.playing = False
        self._range_guard = False
        self._seek_gen = 0
        self.sv, self._def = {}, dict(DEFAULTS)
        for i in range(4):
            for j in range(4):
                self._def[f'm{i}{j}'] = 1.0 if i == j else 0.0
        self._build_ui()
        self._sphere_sprite = None
        self._sphere_sprite_signature = None
        self._cube_face_images = []
        self._cube_texture_signature = None
        self._cube_texture_source = None
        self.pane.canvas.mpl_connect('draw_event', self._on_draw)
        self._drv = StepThread(root, self._step_compute, self._step_apply,
                               lambda: 1000 / self.tr.speed.get()
                               if self.tr.speed.get() > 0 else 0,
                               on_busy=self.tr.set_busy)
        self.body = self._make_body()
        self.convert()
        root.bind('<space>', self._toggle_play)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    # ---------------- UI ----------------
    def _build_ui(self):
        right = ttk.Frame(self.root, width=380)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        cv = tk.Canvas(right, highlightthickness=0)
        vsb = ttk.Scrollbar(right, orient='vertical', command=cv.yview)
        cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        inner = ttk.Frame(cv, padding=(8, 8, 10, 8))
        win = cv.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>',
                   lambda e: cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>', lambda e: cv.itemconfig(win, width=e.width))
        cv.bind_all('<MouseWheel>',
                    lambda e: cv.yview_scroll(int(-e.delta / 120), 'units'))

        left = ttk.Frame(self.root)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.pane = PlotPane(left, figsize=(7.6, 6.8))
        self.pane.pack(fill=tk.BOTH, expand=True)
        # 3D 单轴无需约束布局求解器，省去每帧布局开销
        self.pane.fig.set_layout_engine('none')

        box = ttk.LabelFrame(inner, text=' 基准与转换 ', padding=6)
        box.pack(fill=tk.X)
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        ttk.Label(row, text='基准:').pack(side=tk.LEFT)
        self.cmb_src = ttk.Combobox(row, state='readonly', width=12,
                                    values=[rt.LABELS[k] for k in rt.KINDS])
        self.cmb_src.set(rt.LABELS[self.src])
        self.cmb_src.pack(side=tk.LEFT, padx=(4, 6), fill=tk.X, expand=True)
        self.cmb_src.bind('<<ComboboxSelected>>', self._on_src)
        ttk.Button(row, text='同步', command=self.convert).pack(side=tk.LEFT)

        self.cmb_order, self.cmb_io, self.lbl_seq = {}, {}, {}
        for g, title, dflt in (('A', ' 欧拉A（默认 ZYX 内旋） ', 'zyx'),
                               ('B', ' 欧拉B（默认 ZXZ 内旋） ', 'zxz')):
            grp = ttk.LabelFrame(inner, text=title, padding=6)
            grp.pack(fill=tk.X, pady=(6, 0))
            row = ttk.Frame(grp)
            row.pack(fill=tk.X)
            ttk.Label(row, text='轴序').pack(side=tk.LEFT)
            cb = ttk.Combobox(row, state='readonly', width=6,
                              values=rt.EULER_KEYS)
            cb.set(dflt)
            cb.pack(side=tk.LEFT, padx=(2, 4))
            cb.bind('<<ComboboxSelected>>', lambda e, gg=g: self._on_order(gg))
            self.cmb_order[g] = cb
            io = ttk.Combobox(row, state='readonly', width=5,
                              values=['内旋', '外旋'])
            io.set('内旋')
            io.pack(side=tk.LEFT)
            io.bind('<<ComboboxSelected>>', lambda e, gg=g: self._on_order(gg))
            self.cmb_io[g] = io
            self.lbl_seq[g] = ttk.Label(row, text='→'.join(dflt),
                                        foreground='#555555')
            self.lbl_seq[g].pack(side=tk.LEFT, padx=(6, 0))
            row = ttk.Frame(grp)
            row.pack(fill=tk.X, pady=(2, 0))
            for i in range(3):
                key = f'{g}{i}'
                self._entry(row, key, f'角{i+1}')

        for kind, title, n in (('aa', ' 轴角 (x,y,z,θ / 度) ', 4),
                               ('quat', ' 四元数 (w,x,y,z) ', 4)):
            grp = ttk.LabelFrame(inner, text=title, padding=6)
            grp.pack(fill=tk.X, pady=(6, 0))
            row = ttk.Frame(grp)
            row.pack(fill=tk.X)
            for i in range(n):
                self._entry(row, EKEYS[kind][i], None)

        grp = ttk.LabelFrame(inner, text=' 4x4 齐次矩阵 (末列位移) ',
                             padding=6)
        grp.pack(fill=tk.X, pady=(6, 0))
        for i in range(4):
            row = ttk.Frame(grp)
            row.pack(fill=tk.X, pady=1)
            for j in range(4):
                key = f'm{i}{j}'
                var = tk.StringVar(value=f'{self._def[key]:g}')
                self.sv[key] = var
                e = ttk.Entry(row, textvariable=var, width=8)
                e.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
                if i == 3:
                    e.configure(state='disabled')
                else:
                    e.bind('<Return>', lambda ev: self._on_edit('mat4'))
                    e.bind('<FocusOut>', lambda ev: self._on_edit('mat4'))

        grp = ttk.LabelFrame(inner, text=' 物体参数 ', padding=6)
        grp.pack(fill=tk.X, pady=(6, 0))
        row = ttk.Frame(grp)
        row.pack(fill=tk.X)
        ttk.Label(row, text='贴图').pack(side=tk.LEFT)
        earth = resource_path('imgs', 'earth.png')
        default_tex = str(earth) if earth.is_file() else ''
        self.sv['texture'] = tk.StringVar(value=default_tex)
        ttk.Entry(row, textvariable=self.sv['texture'], width=16).pack(
            side=tk.LEFT, padx=(2, 2), fill=tk.X, expand=True)
        ttk.Button(row, text='浏览', width=4,
                   command=self.browse).pack(side=tk.LEFT)
        row = ttk.Frame(grp)
        row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(row, text='形状').pack(side=tk.LEFT)
        self.cmb_shape = ttk.Combobox(row, state='readonly', width=7,
                                      values=['cube', 'sphere'])
        self.cmb_shape.set('sphere' if default_tex else 'cube')
        self.cmb_shape.pack(side=tk.LEFT, padx=(2, 4))
        ttk.Button(row, text='生成', width=6,
                   command=self.reset).pack(side=tk.RIGHT)
        self._row(grp, '初始源点', ['x0', 'y0', 'z0'])
        self._row(grp, '初始终点', ['x1', 'y1', 'z1'])
        row = ttk.Frame(grp)
        row.pack(fill=tk.X)
        self._entry(row, 'cd', '边长')
        self._entry(row, 'off', '偏移')
        self._entry(row, 'ad', '轴长')

        grp = ttk.LabelFrame(inner, text=' 运动（步进平移） ', padding=6)
        grp.pack(fill=tk.X, pady=(6, 0))
        self._row(grp, '平移', ['dx', 'dy', 'dz'])

        grp = ttk.LabelFrame(inner, text=' 物体状态 ', padding=6)
        grp.pack(fill=tk.X, pady=(6, 0))
        for label, keys in (('实时源点', ['pt00', 'pt01', 'pt02']),
                            ('实时终点', ['pt10', 'pt11', 'pt12']),
                            ('实时夹角', ['at0', 'at1', 'at2'])):
            row = ttk.Frame(grp)
            row.pack(fill=tk.X)
            ttk.Label(row, text=label, width=8, anchor='e').pack(
                side=tk.LEFT)
            for key in keys:
                var = tk.StringVar(value='0')
                self.sv[key] = var
                ttk.Entry(row, textvariable=var, width=8,
                          state='readonly').pack(side=tk.LEFT, padx=(0, 3))

        grp = ttk.LabelFrame(inner, text=' 显示 ', padding=6)
        grp.pack(fill=tk.X, pady=(6, 0))
        row = ttk.Frame(grp)
        row.pack(fill=tk.X)
        self.chk_axis = tk.BooleanVar(value=True)
        self.chk_grid = tk.BooleanVar(value=True)
        self.chk_rot = tk.BooleanVar(value=True)
        self.chk_ref = tk.BooleanVar(value=True)
        for text, var in (('axis', self.chk_axis), ('网格', self.chk_grid),
                          ('转轴', self.chk_rot), ('参考系', self.chk_ref)):
            ttk.Checkbutton(row, text=text, variable=var,
                            command=self._update_scene).pack(side=tk.LEFT,
                                                             padx=(0, 6))
        self._row(grp, '坐标范围', ['axL', 'axR'])

        self.tr = Transport(inner, on_back=self.prev, on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.next, on_reset=self.reset,
                            prog_to=PROG_TO, speed_to=60, speed_default=10,
                            speed_label='更新频率(步/秒):',
                            on_range=self._on_steps_range)
        self.tr.pack(fill=tk.X, pady=(6, 0))
        self.tr.prog.configure(command=self._on_prog)
        self.info = InfoBox(inner, wrap=330)
        self.info.pack(fill=tk.X, pady=(6, 0))

    def _entry(self, row, key, label):
        if label:
            ttk.Label(row, text=label, width=4, anchor='e').pack(
                side=tk.LEFT)
        var = tk.StringVar(value=f'{self._def[key]:g}')
        self.sv[key] = var
        e = ttk.Entry(row, textvariable=var, width=8)
        e.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        kind = ('eulerA' if key.startswith('A') else
                'eulerB' if key.startswith('B') else
                'aa' if key.startswith('aa') else
                'quat' if key.startswith('q') else None)
        if kind:
            e.bind('<Return>', lambda ev, kk=kind: self._on_edit(kk))
            e.bind('<FocusOut>', lambda ev, kk=kind: self._on_edit(kk))
        else:
            e.bind('<Return>', lambda ev: self._redraw())
            e.bind('<FocusOut>', lambda ev: self._redraw())

    def _row(self, parent, label, keys):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X)
        ttk.Label(row, text=label, width=8, anchor='e').pack(side=tk.LEFT)
        for key in keys:
            self._entry(row, key, None)
        return row

    # ---------------- 值读写 ----------------
    def _getn(self, key):
        try:
            v = float(self.sv[key].get())
        except (ValueError, KeyError):
            v = self._def[key]
            self.sv[key].set(f'{v:g}')
        self._def[key] = v
        return v

    def _read(self, kind):
        if kind == 'mat4':
            return np.array([self._getn(f'm{i}{j}')
                             for i in range(4) for j in range(4)])
        return np.array([self._getn(k) for k in EKEYS[kind]])

    def _write(self, kind, vals):
        vals = np.asarray(vals, float)
        if kind == 'mat4':
            for i in range(4):
                for j in range(4):
                    self.sv[f'm{i}{j}'].set(f'{vals[i*4+j]:.6g}')
                    self._def[f'm{i}{j}'] = vals[i*4+j]
        else:
            for k, v in zip(EKEYS[kind], vals):
                self.sv[k].set(f'{v:.6g}')
                self._def[k] = v

    def _read_t(self):
        return np.array([self._getn(f'm{i}3') for i in range(3)])

    def _spec(self, g):
        return (self.cmb_order[g].get(), self.cmb_io[g].get() == '外旋')

    def _on_edit(self, kind):
        if kind == self.src:
            self.convert()

    def _on_src(self, _e=None):
        self.src = rt.KINDS[self.cmb_src.current()]
        self.convert()

    def _on_order(self, g):
        self.lbl_seq[g].config(text='→'.join(self.cmb_order[g].get()))
        if self.src == ('eulerA' if g == 'A' else 'eulerB'):
            self.convert()

    # ---------------- 转换 / 反演 / 拆解 ----------------
    def _compute(self):
        vals = self._read(self.src)
        ea, eb = self._spec('A'), self._spec('B')
        R, t = rt.to_rt(self.src, vals, ea, eb)
        if self.src != 'mat4':
            t = self._read_t()
        return R, t

    def convert(self):
        self._pause()
        self.R, self.t = self._compute()
        ea, eb = self._spec('A'), self._spec('B')
        outs = rt.from_rt(self.R, self.t, ea, eb)
        for k in rt.KINDS:
            if k != self.src:
                self._write(k, outs[k])
        self._redraw()

    def invert(self):
        R, t = self._compute()
        Ri, ti = rt.invert(R, t)
        ea, eb = self._spec('A'), self._spec('B')
        self._write(self.src, rt.from_rt(Ri, ti, ea, eb)[self.src])
        self.convert()

    def split_euler(self):
        if self.src not in ('eulerA', 'eulerB'):
            return
        angles = self._read(self.src)
        for i in range(3):
            if abs(angles[i]) > 1e-6:
                new = np.zeros(3)
                new[i] = angles[i]
                self._write(self.src, new)
                self.convert()
                return

    # ---------------- 物体 / 动画 ----------------
    def browse(self):
        path = filedialog.askopenfilename(
            title='选择贴图文件',
            filetypes=[('图片文件', '*.jpg *.jpeg *.png *.bmp *.gif'),
                       ('所有文件', '*.*')])
        if path:
            self.sv['texture'].set(path)

    def _make_body(self):
        v0 = np.array([self._getn(k) for k in ('x0', 'y0', 'z0')])
        v1 = np.array([self._getn(k) for k in ('x1', 'y1', 'z1')])
        ad, cd, off = (self._getn(k) for k in ('ad', 'cd', 'off'))
        tex = self.sv['texture'].get() or None
        return Body(v0, v1, ad, cd, off, shape=self.cmb_shape.get(),
                    texture_path=tex)

    def reset(self):
        self._pause()
        self._seek_gen += 1
        self.tr.set_busy(False)
        self.body = self._make_body()
        self.k = self.n_min
        self.tr.set_progress(self.n_min)
        self._redraw()

    def _dx(self):
        return np.array([self._getn(k) for k in ('dx', 'dy', 'dz')])

    def move_step(self, pre=False):
        self.R, self.t = self._compute()
        dx = self._dx()
        R = self.R
        if pre:
            R = np.linalg.inv(R)
            dx = -dx
        self.body.moveWith(dx, R)
        self.k += -1 if pre else 1
        self.tr.set_progress(self.k)
        self._update_scene()

    def next(self):
        self._pause()
        if self.k < self.n_max:
            self.move_step(False)

    def prev(self):
        self._pause()
        if self.k > self.n_min:
            self.move_step(True)

    def _toggle_play(self, _e=None):
        if self.playing:
            self._pause()
        else:
            self.start()

    def _toggle_play_reverse(self, _e=None):
        if self.playing:
            self._pause()
        else:
            self.start(reverse=True)

    def start(self, reverse=False):
        if self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.k <= self.n_min:
            self._seek_gen += 1
            self.body = self._make_body()
            self.k = self.n_min
            for _ in range(self.n_max - self.n_min):
                self.body.moveWith(self._dx(), self._compute()[0])
            self.k = self.n_max
            self.tr.set_progress(self.k)
            self._redraw()
        elif not reverse and self.k >= self.n_max:
            self._seek_gen += 1
            self.body = self._make_body()
            self.k = self.n_min
            self.tr.set_progress(self.n_min)
            self._redraw()
        self.R, self.t = self._compute()
        self._wR = np.linalg.inv(self.R) if reverse else self.R.copy()
        self._wdx = -self._dx() if reverse else self._dx()
        self._wk = self.k
        self._wbody = self.body.snapshot()
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    # 工作线程只修改独立快照，UI 线程提交后才成为下一帧计算基准。
    def _step_compute(self):
        if ((self._direction > 0 and self._wk >= self.n_max) or
                (self._direction < 0 and self._wk <= self.n_min)):
            return None
        body = self._wbody.snapshot()
        body.moveWith(self._wdx, self._wR)
        k = self._wk + self._direction
        return body, k

    def _step_apply(self, r):
        if r is None:
            self._pause()
            return
        body, k = r
        self.body, self.k = body, k
        self._wbody = body
        self._wk = k
        self.tr.set_progress(k)
        self._update_scene()
        if k >= self.n_max or k <= self.n_min:
            self._pause()

    def _pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _seek(self, target):
        self._pause()
        target = min(max(int(round(target)), self.n_min), self.n_max)
        if target == self.k:
            return
        self.R, self.t = self._compute()
        R, dx = self.R.copy(), self._dx()
        body = self._make_body()
        self._seek_gen += 1
        gen = self._seek_gen

        def work():
            for _ in range(target):
                body.moveWith(dx, R)
            return body

        def done(b):
            if gen != self._seek_gen:
                return
            if not self.playing:
                self.tr.set_busy(False)
            self.body = b
            self.k = target
            self.tr.set_progress(target)
            self._update_scene()

        self.tr.set_busy(True)
        async_call(self.root, work, done)

    def _on_prog(self, v):
        if self._range_guard:
            return
        target = int(round(float(v)))
        if target == self.k:      # set_progress 也会触发 command，须防回环
            return
        self._seek(target)

    def _on_steps_range(self, lo, hi):
        low = max(int(round(lo)), 0)
        high = max(int(round(hi)), low + 1)
        self.n_min, self.n_max = low, high
        self._range_guard = True
        self.tr.set_range(lo=low, hi=high)
        self._range_guard = False
        if not low <= self.k <= high:
            self._seek(min(max(self.k, low), high))

    # ---------------- 绘图（增量场景） ----------------
    def _redraw(self):
        self._build_scene()

    def _build_scene(self):
        fig = self.pane.fig
        fig.clear()
        self._sphere_sprite = None
        self._sphere_sprite_signature = None
        self._cube_face_images = []
        self._cube_texture_signature = None
        self._cube_texture_source = None
        ax = fig.add_subplot(projection='3d')
        self.ax = ax
        a = {}
        a['ref'] = [ax.plot([0, e[0]], [0, e[1]], [0, e[2]], '--',
                            color='#999999', lw=1)[0] for e in np.eye(3)]
        a['axis_lines'], a['axis_dots'], a['axis_txt'] = [], [], []
        for c, name in (('r', 'X'), ('g', 'Y'), ('b', 'Z')):
            a['axis_lines'].append(ax.plot([], [], [], c=c, lw=2)[0])
            a['axis_dots'].append(ax.scatter([], [], [], color=c,
                                             marker='o', s=30))
            a['axis_txt'].append(ax.text(0, 0, 0, name, color=c, fontsize=10,
                                         fontweight='bold'))
        a['vec_line'] = ax.plot([], [], [], c='purple', lw=2,
                                linestyle='--')[0]
        a['vec_dot'] = ax.scatter([], [], [], color='purple', marker='*',
                                  s=100, zorder=5)
        a['rot_line'] = ax.plot([], [], [], 'k--')[0]
        b = self.body
        self._shape_fc0 = None
        if b.shape == 'cube':
            if b.texture_image is not None:
                width, height = b.texture_image.size
                side = min(width, height)
                left, top = (width - side) // 2, (height - side) // 2
                texture = b.texture_image.crop((left, top, left + side, top + side))
                texture.thumbnail((CUBE_TEXTURE_SIZE, CUBE_TEXTURE_SIZE),
                                  Image.Resampling.LANCZOS)
                self._cube_texture_source = texture
                self._cube_face_images = [
                    ax.imshow(np.zeros((1, 1, 4)), origin='upper',
                              transform=IdentityTransform(),
                              interpolation='bilinear', zorder=3 + face)
                    for face in range(6)]
                a['shape'] = None
            else:
                a['shape'] = art3d.Poly3DCollection(
                    b.cube_verts(), facecolors=[0.0, 0.667, 0.667, 0.7],
                    edgecolors='#333333', linewidths=0.5, shade=False)
        else:
            if b.texture_image is not None:
                verts = self._sphere_verts()
                a['shape'] = art3d.Poly3DCollection(
                    verts, facecolors=self._sphere_facecolors(),
                    edgecolors='none', shade=False)
            else:
                verts = self._sphere_verts()
                cols = np.tile(mcolors.to_rgba('#00AAAA', alpha=0.8),
                               (len(verts), 1))
                self._shape_fc0 = cols
                a['shape'] = art3d.Poly3DCollection(
                    verts, facecolors=cols, edgecolors=cols, shade=False)
        if a['shape'] is not None and a['shape'] is not self._sphere_sprite:
            ax.add_collection(a['shape'])
        self._art = a
        self._update_scene()

    def _sphere_verts(self):
        return quad_verts(*self.body.sphere)

    def _sphere_facecolors(self):
        b = self.body
        tex = b.texture_pixels
        height, width = tex.shape[:2]
        u = (b.sphere_u[:-1] + b.sphere_u[1:]) * 0.5
        v = (b.sphere_v[:-1] + b.sphere_v[1:]) * 0.5
        tx = (u / (2 * np.pi) * width).astype(int) % width
        ty = (v / np.pi * height).astype(int).clip(0, height - 1)
        rgba = (tex[np.ix_(ty, tx)].transpose(1, 0, 2) *
                np.array([0.88, 0.88, 0.88, 1.0]))
        return rgba.reshape(-1, 4)

    def _on_draw(self, _event):
        changed = False
        if self.body.shape == 'cube':
            changed = self._update_cube_textures()
        if changed:
            self.pane.canvas.draw_idle()

    @staticmethod
    def _perspective_coeffs(dst, src):
        """PIL PERSPECTIVE 系数：输出像素 (x,y) → 源图纹理 (u,v)。"""
        rows, values = [], []
        for (x, y), (u, v) in zip(dst, src):
            rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
            values.append(u)
            rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
            values.append(v)
        return np.linalg.solve(np.asarray(rows, float),
                               np.asarray(values, float))

    def _warp_cube_face(self, points):
        """把正方形纹理精确透视映射到当前视图中的四边形。

        3D 透视投影后的四边形一般不再是平行四边形，旧仿射变换只能对齐
        三个角。这里在显示像素空间求单应矩阵并 warp，四个角始终贴合顶点；
        IdentityTransform 避免再把投影坐标误送进 transData。
        """
        display = self.ax.transData.transform(points)
        if not np.isfinite(display).all():
            return None
        x0 = int(np.floor(display[:, 0].min())) - 1
        y0 = int(np.floor(display[:, 1].min())) - 1
        x1 = int(np.ceil(display[:, 0].max())) + 1
        y1 = int(np.ceil(display[:, 1].max())) + 1
        width, height = x1 - x0, y1 - y0
        canvas_w, canvas_h = self.pane.canvas.get_width_height()
        if (width < 2 or height < 2 or width > 4 * canvas_w or
                height > 4 * canvas_h):
            return None
        area = abs(np.dot(display[:, 0], np.roll(display[:, 1], -1)) -
                   np.dot(display[:, 1], np.roll(display[:, 0], -1))) / 2
        if area < 0.25:
            return None
        # 面顶点绕序 0→1→2→3；PIL 源图左上角对应显示四边形的左上角。
        dst = display[[3, 2, 1, 0]] - np.array([x0, y0])
        sw, sh = self._cube_texture_source.size
        src = [(0, 0), (sw, 0), (sw, sh), (0, sh)]
        try:
            coeffs = self._perspective_coeffs(dst, src)
        except np.linalg.LinAlgError:
            return None
        warped = self._cube_texture_source.transform(
            (width, height), Image.Transform.PERSPECTIVE, coeffs,
            resample=Image.Resampling.BICUBIC, fillcolor=(0, 0, 0, 0))
        return (np.asarray(warped, dtype=np.float32) / 255.0,
                (x0, x1, y0, y1))

    def _update_cube_textures(self):
        if not self._cube_face_images or self.body.texture_image is None:
            return False
        faces = self.body.cube_verts()
        projection = self.ax.get_proj()
        signature = (self.body.texture_path,
                     tuple(faces.ravel()),
                     tuple(projection.ravel()),
                     tuple(self.ax.transData.get_matrix().ravel()))
        if signature == self._cube_texture_signature:
            return False
        projected = []
        for face in faces:
            x, y, depth = proj3d.proj_transform(*face.T, projection)
            projected.append((np.column_stack((x, y)), float(np.mean(depth))))
        order = sorted(range(6), key=lambda i: projected[i][1])
        for rank, face_index in enumerate(order):
            warped = self._warp_cube_face(projected[face_index][0])
            image = self._cube_face_images[face_index]
            if warped is None:
                image.set_visible(False)
                continue
            pixels, extent = warped
            image.set_visible(True)
            image.set_data(pixels)
            image.set_extent(extent)       # (left, right, bottom, top)
            image.set_transform(IdentityTransform())
            image.set_zorder(3 + rank)
        self._cube_texture_signature = signature
        return True

    def _set_shape_verts(self, verts):
        # 就地写 Poly3DCollection._vec（(4, N) 行向量），避免 set_verts 每帧
        # 重建上千个 Path；球体按新法线重算光照着色。
        col = self._art['shape']
        col._vec[0] = verts[..., 0].ravel()
        col._vec[1] = verts[..., 1].ravel()
        col._vec[2] = verts[..., 2].ravel()
        if self._shape_fc0 is not None:
            normals = art3d._generate_normals(verts)
            fc = art3d._shade_colors(self._shape_fc0, normals)
            col.set_facecolor(fc)
            col.set_edgecolor(fc)
        col.stale = True

    def _update_scene(self):
        ax, a, b = self.ax, self._art, self.body
        # 先固定视图坐标系，再计算贴图投影；否则首帧会按 imshow 的临时
        # autoscale 范围贴合，设置正式范围后看起来像突然位移。
        axL, axR = self._getn('axL'), self._getn('axR')
        ax.set_xlim(axL, axR)
        ax.set_ylim(axL, axR)
        ax.set_zlim(axL, axR)
        ax.grid(self.chk_grid.get())
        show_axis = self.chk_axis.get()
        for ln, dot, txt, vec in zip(a['axis_lines'], a['axis_dots'],
                                     a['axis_txt'], (b.x, b.y, b.z)):
            ln.set_data_3d(*zip(b.p0, vec))
            ln.set_visible(show_axis)
            dot._offsets3d = tuple(np.array([v]) for v in vec)
            dot.set_visible(show_axis)
            txt.set_position((vec[0], vec[1]))
            txt.set_3d_properties(vec[2])
            txt.set_visible(show_axis)
        a['vec_line'].set_data_3d(*zip(b.p0, b.v))
        a['vec_dot']._offsets3d = tuple(np.array([v]) for v in b.v)
        if b.shape == 'cube':
            if b.texture_image is not None:
                self._update_cube_textures()
            else:
                self._set_shape_verts(b.cube_verts())
        elif b.shape == 'sphere':
            self._set_shape_verts(self._sphere_verts())
        for ln in a['ref']:
            ln.set_visible(self.chk_ref.get())
        aa = rt.mat_to_aa(self.R)
        show_rot = self.chk_rot.get() and aa[3] > 1e-6
        if show_rot:
            axis = aa[:3] * 1.6
            a['rot_line'].set_data_3d(*zip(b.p0 - axis, b.p0 + axis))
        a['rot_line'].set_visible(show_rot)
        self.sv['pt00'].set(f'{b.p0[0]:.3f}')
        self.sv['pt01'].set(f'{b.p0[1]:.3f}')
        self.sv['pt02'].set(f'{b.p0[2]:.3f}')
        self.sv['pt10'].set(f'{b.v[0]:.3f}')
        self.sv['pt11'].set(f'{b.v[1]:.3f}')
        self.sv['pt12'].set(f'{b.v[2]:.3f}')
        for i, vec in enumerate((b.x, b.y, b.z)):
            d = vec - b.p0
            c = np.dot(d / rt.norm(d), np.eye(3)[i])
            self.sv[f'at{i}'].set(
                f'{np.degrees(np.arccos(np.clip(c, -1, 1))):.1f}')
        self.info.set(
            f'基准: {rt.LABELS[self.src]}   步数 k = {self.k}\n'
            f'目标旋转 θ = {aa[3]:.2f}°  轴 = ({aa[0]:.3f}, {aa[1]:.3f}, '
            f'{aa[2]:.3f})\n'
            f'目标位移 t = ({self.t[0]:.3f}, {self.t[1]:.3f}, {self.t[2]:.3f})')
        self.pane.canvas.draw_idle()

    def _on_close(self):
        self._drv.stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    RotApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()