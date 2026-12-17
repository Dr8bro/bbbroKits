"""RayPath — 2D 几何光学工作台（tkinter/ttk 版）。

单页光路工作台：光源（单光线/扇形/平行光）+ 自定义光学表面序列
（平面/球面/反射镜/透镜，可增删改排序），光线树追迹按 Fresnel
光强分配反射/折射分支。选中表面后出现参数滑条面板；手动编辑
（输入框回车或编辑对话框）后滑条范围重定为设定值 ±50。
谐振腔分析见 cavityGUI.py。
"""
import json
import math
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import raypath as rp

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import FONT_UI, COLOR_BG, apply_theme, HelpButton
COLOR_CANVAS = '#FFFFFF'
COLOR_AXIS = '#9E9E9E'
COLOR_EDGE = '#2E7D32'
COLOR_MIRROR = '#37474F'
COLOR_INC = '#C62828'
COLOR_REFL = '#EF6C00'
COLOR_REFR = '#1565C0'
COLOR_NORM = '#757575'
COLOR_MARK = '#7B1FA2'

DEG = math.pi / 180


def clip_seg(p0, p1, x0, x1, y0, y1):
    """Liang-Barsky 裁剪；完全在窗外返回 None。"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p0[0] - x0), (dx, x1 - p0[0]),
                 (-dy, p0[1] - y0), (dy, y1 - p0[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 > t1:
        return None
    return ((p0[0] + t0 * dx, p0[1] + t0 * dy),
            (p0[0] + t1 * dx, p0[1] + t1 * dy))


class WorldCanvas(tk.Canvas):
    """世界坐标（y 向上）画布。"""

    def __init__(self, master, **kw):
        super().__init__(master, bg=COLOR_CANVAS, highlightthickness=0, **kw)
        self.set_world(-50, 1050, 300)

    def set_world(self, x0, x1, yhalf):
        self.wx0, self.wx1, self.wy = x0, x1, yhalf

    def refresh_size(self):
        self.update_idletasks()
        self.pw = max(self.winfo_width(), 100)
        self.ph = max(self.winfo_height(), 80)

    def sx(self, x):
        return (x - self.wx0) * self.pw / (self.wx1 - self.wx0)

    def sy(self, y):
        return self.ph / 2 - y * (self.ph / 2 - 8) / self.wy

    def wline(self, p, q, **kw):
        seg = clip_seg(p, q, self.wx0, self.wx1, -self.wy, self.wy)
        if seg:
            self.create_line(self.sx(seg[0][0]), self.sy(seg[0][1]),
                             self.sx(seg[1][0]), self.sy(seg[1][1]), **kw)

    def warc(self, arc, **kw):
        center, r, lo, hi = rp.arc_span(arc)
        pts = [(center[0] + r * math.cos(lo + (hi - lo) * i / 48),
                center[1] + r * math.sin(lo + (hi - lo) * i / 48))
               for i in range(49)]
        self.wpolyline(pts, **kw)

    def wpolyline(self, pts, **kw):
        flat = []
        for p in pts:
            flat += [self.sx(p[0]), self.sy(p[1])]
        if len(flat) >= 4:
            self.create_line(*flat, **kw)

    def wdot(self, p, r=3, **kw):
        kw.setdefault('fill', COLOR_MARK)
        kw.setdefault('outline', '')
        self.create_oval(self.sx(p[0]) - r, self.sy(p[1]) - r,
                         self.sx(p[0]) + r, self.sy(p[1]) + r, **kw)

    def waxis(self):
        self.wline((self.wx0, 0), (self.wx1, 0), fill=COLOR_AXIS, width=1)


def add_slider(parent, text, frm, to, default, res, cmd):
    """ttk.Scale + 数值标签，返回 tk.DoubleVar。"""
    row = ttk.Frame(parent)
    ttk.Label(row, text=text, width=7, anchor='e').pack(side=tk.LEFT)
    var = tk.DoubleVar(value=default)
    sc = ttk.Scale(row, from_=frm, to=to, variable=var,
                   orient=tk.HORIZONTAL, command=lambda _v: cmd())
    sc.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4))
    val = ttk.Label(row, width=6, anchor='e', text=f'{default:g}')
    val.pack(side=tk.LEFT)

    def show(*_a):
        val.config(text=f'{round(var.get() / res) * res:g}')

    var.trace_add('write', show)
    row.pack(fill=tk.X, pady=1)
    return var


def set_text(widget, text):
    widget.config(state=tk.NORMAL)
    widget.delete('1.0', tk.END)
    widget.insert(tk.END, text)
    widget.config(state=tk.DISABLED)


# ---------------- 自定义表面 ----------------

def surface_edge(s):
    """表面参数 dict → raypath 边。"""
    if s['kind'] in ('plane', 'mirror'):
        th = s['theta'] * DEG
        d = (math.cos(th), math.sin(th))
        h = s['H'] / 2
        x, y = s['x'], s.get('y', 0.0)
        # 自上而下取点，使原始法线 (sinθ,-cosθ) 指向表面右侧
        return {'kind': 'seg',
                'p': ((x + h * d[0], y + h * d[1]),
                      (x - h * d[0], y - h * d[1])),
                'mirror': s['kind'] == 'mirror',
                'n_side': s.get('n', 1.5),
                'n_left': s.get('n_left', 1.0)}
    R, D, x = s['R'], s['D'], s['x']
    h = D / 2
    if abs(R) <= h + 1:
        raise ValueError('曲率半径必须大于口径的一半')
    # bulge=+1 弧顶向左凸，-1 向右凸；缺省凸向圆心侧
    bulge = s.get('bulge', 1 if R > 0 else -1)
    sag = bulge * (abs(R) - math.sqrt(R * R - h * h))
    return {'kind': 'arc',
            'p': ((x, h), (x, -h), (x - sag, 0)),
            'mirror': False, 'n_side': s.get('n', 1.0),
            'n_left': s.get('n_left', 1.0)}


def lens_surfaces(x, f, D, n, t):
    """透镜 → 前后两个球面（前表面右侧为玻璃，后表面右侧为空气）。"""
    if abs(f) < 10:
        raise ValueError('焦距绝对值需 ≥ 10')
    R = 2 * (n - 1) * f
    if abs(R) <= D / 2 + 1:
        raise ValueError('该焦距/口径组合曲率过大，请增大 |f| 或减小 D')
    # 双凸(f>0)：前面左凸(R>0)，后面右凸(R<0, bulge=-1)
    bulge2 = -1 if R > 0 else 1
    return [{'kind': 'arc', 'x': x, 'R': R, 'D': D, 'n': n, 'n_left': 1.0},
            {'kind': 'arc', 'x': x + t, 'R': -R, 'D': D, 'n': 1.0,
             'n_left': n, 'bulge': bulge2}]


def surface_text(s):
    if s['kind'] == 'mirror':
        return f"x={s['x']:g} θ={s['theta']:g}° H={s['H']:g} 全反"
    if s['kind'] == 'plane':
        return (f"x={s['x']:g} θ={s['theta']:g}° H={s['H']:g} "
                f"n={s['n']:g}")
    return f"x={s['x']:g} R={s['R']:g} D={s['D']:g} n={s['n']:g}"


SURF_NAMES = {'plane': '平面', 'mirror': '反射镜', 'arc': '球面'}

# 选中表面后的滑条参数：(键, 标签, 缺省值, 默认范围起, 默认范围止, 分辨率)
SURF_PARAMS = {
    'plane': [('x', 'x', 450, 0, 1000, 1),
              ('theta', 'θ°', 90, 0, 180, 1),
              ('H', 'H', 240, 10, 400, 1),
              ('n', 'n右', 1.5, 1.0, 2.5, 0.05)],
    'mirror': [('x', 'x', 450, 0, 1000, 1),
               ('theta', 'θ°', 90, 0, 180, 1),
               ('H', 'H', 240, 10, 400, 1)],
    'arc': [('x', 'x', 500, 0, 1000, 1),
            ('R', 'R', 300, -600, 600, 1),
            ('D', 'D', 160, 20, 400, 1),
            ('n_left', 'n左', 1.0, 1.0, 2.5, 0.05),
            ('n', 'n右', 1.0, 1.0, 2.5, 0.05)],
}


class ParamRow:
    """表面参数行：标签 + 滑条 + 手动输入框。

    手动输入新值后滑条范围重定为 设定值±50，便于微调。
    """

    def __init__(self, master, label, value, frm, to, res, on_change):
        self.on_change = on_change
        self.res = res
        self.last = value
        self.alive = True
        self.frame = ttk.Frame(master)
        ttk.Label(self.frame, text=label, width=5,
                  anchor='e').pack(side=tk.LEFT)
        self.var = tk.DoubleVar(value=value)
        self.scale = ttk.Scale(self.frame, from_=frm, to=to, variable=self.var,
                               orient=tk.HORIZONTAL, command=self._slide)
        self.scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        self.ent = ttk.Entry(self.frame, width=7)
        self.ent.insert(0, f'{value:g}')
        self.ent.pack(side=tk.LEFT)
        self.ent.bind('<Return>', self._commit)
        self.ent.bind('<FocusOut>', self._commit)

    def _slide(self, _v):
        v = float(f'{round(self.var.get() / self.res) * self.res:g}')
        self.last = v
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')
        self.on_change(v)

    def _commit(self, _e=None):
        if not self.alive or not self.ent.winfo_exists():
            return
        try:
            v = float(self.ent.get())
        except ValueError:
            return
        if v == self.last:
            return
        self.last = v
        self.var.set(v)
        self.scale.configure(from_=v - 50, to=v + 50)
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')
        self.on_change(v)


class SurfaceDialog:
    """表面参数对话框（平面/反射镜/球面）。"""

    def __init__(self, parent, kind, values=None):
        v = values or {}
        top = tk.Toplevel(parent)
        apply_theme(top)
        top.title(('编辑' if values else '新增') + SURF_NAMES[kind])
        top.transient(parent.winfo_toplevel())
        top.resizable(False, False)
        body = ttk.Frame(top, padding=12)
        body.pack()
        if kind in ('plane', 'mirror'):
            fields = [('x', '位置 x', v.get('x', 450)),
                      ('theta', '表面倾角°', v.get('theta', 90)),
                      ('H', '口径 H', v.get('H', 240))]
            if kind == 'plane':
                fields.append(('n', '法线侧折射率', v.get('n', 1.5)))
        else:
            fields = [('x', '顶点 x', v.get('x', 500)),
                      ('R', '曲率半径 R', v.get('R', 300)),
                      ('D', '口径 D', v.get('D', 160)),
                      ('n_left', '左侧折射率', v.get('n_left', 1.0)),
                      ('n', '右侧折射率', v.get('n', 1.0))]
        self.entries = {}
        for i, (key, label, default) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=i, column=0, sticky='e',
                                             padx=(0, 8), pady=3)
            ent = ttk.Entry(body, width=12)
            ent.insert(0, f'{default:g}')
            ent.grid(row=i, column=1, pady=3)
            self.entries[key] = ent
        if kind == 'arc':
            row = ttk.Frame(body)
            row.grid(row=len(fields), column=0, columnspan=2,
                     sticky='e', pady=(4, 0))
            ttk.Label(row, text='球面参数约定').pack(side=tk.LEFT)
            HelpButton(
                row, '球面 R>0 凸向入射光；n 为表面右侧介质。\n'
                     '透镜后表面 n=1 表示回到空气。',
                title='球面参数帮助').pack(side=tk.RIGHT)
        self.result = None
        bb = ttk.Frame(body)
        bb.grid(row=len(fields) + 1, column=0, columnspan=2, pady=(10, 0))
        ttk.Button(bb, text='确定', width=8,
                   command=self._ok).pack(side=tk.LEFT, padx=6)
        ttk.Button(bb, text='取消', width=8,
                   command=top.destroy).pack(side=tk.LEFT, padx=6)
        self.top = top
        self.kind = kind
        first = self.entries[fields[0][0]]
        first.focus_set()
        first.bind('<Return>', lambda _e: self._ok())
        top.grab_set()
        top.wait_window()

    def _ok(self):
        vals = {}
        for key, ent in self.entries.items():
            try:
                vals[key] = float(ent.get())
            except ValueError:
                messagebox.showwarning('参数', '请输入数字', parent=self.top)
                return
        if self.kind == 'arc' and abs(vals['R']) <= vals['D'] / 2 + 1:
            messagebox.showwarning('参数', '|R| 必须大于 D/2',
                                   parent=self.top)
            return
        if self.kind in ('plane', 'mirror') and vals['H'] <= 0:
            messagebox.showwarning('参数', '口径必须为正', parent=self.top)
            return
        vals['kind'] = self.kind
        self.result = vals
        self.top.destroy()


class LensDialog:
    def __init__(self, parent):
        top = tk.Toplevel(parent)
        apply_theme(top)
        top.title('插入透镜（两个球面）')
        top.transient(parent.winfo_toplevel())
        top.resizable(False, False)
        body = ttk.Frame(top, padding=12)
        body.pack()
        fields = [('x', '位置 x', 500), ('f', '焦距 f', 150),
                  ('D', '口径 D', 160), ('n', '折射率 n', 1.5),
                  ('t', '中心厚 t', 10)]
        self.entries = {}
        for i, (key, label, default) in enumerate(fields):
            ttk.Label(body, text=label).grid(row=i, column=0, sticky='e',
                                             padx=(0, 8), pady=3)
            ent = ttk.Entry(body, width=12)
            ent.insert(0, f'{default:g}')
            ent.grid(row=i, column=1, pady=3)
            self.entries[key] = ent
        self.result = None
        bb = ttk.Frame(body)
        bb.grid(row=len(fields), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(bb, text='确定', width=8,
                   command=self._ok).pack(side=tk.LEFT, padx=6)
        ttk.Button(bb, text='取消', width=8,
                   command=top.destroy).pack(side=tk.LEFT, padx=6)
        self.top = top
        self.entries['x'].focus_set()
        self.entries['x'].bind('<Return>', lambda _e: self._ok())
        top.grab_set()
        top.wait_window()

    def _ok(self):
        vals = {}
        for key, ent in self.entries.items():
            try:
                vals[key] = float(ent.get())
            except ValueError:
                messagebox.showwarning('参数', '请输入数字', parent=self.top)
                return
        try:
            self.result = lens_surfaces(vals['x'], vals['f'], vals['D'],
                                        vals['n'], vals['t'])
        except ValueError as exc:
            messagebox.showwarning('参数', str(exc), parent=self.top)
            return
        self.top.destroy()


class OpticsTab(ttk.Frame):
    def __init__(self, master):
        super().__init__(master, padding=6)
        self.surfaces = []

        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))

        src = ttk.LabelFrame(left, text=' 光源 ', padding=6)
        src.pack(fill=tk.X)
        self.mode = tk.StringVar(value='parallel')
        mrow = ttk.Frame(src)
        mrow.pack(fill=tk.X)
        for txt, val in (('单光线', 'single'), ('扇形', 'fan'),
                         ('平行光', 'parallel')):
            ttk.Radiobutton(mrow, text=txt, value=val, variable=self.mode,
                            command=self.update).pack(side=tk.LEFT, padx=2)
        self.sl = {}
        self.sl['sx'] = add_slider(src, 'x', 0, 300, 60, 1, self.update)
        self.sl['sy'] = add_slider(src, 'y', -200, 200, 0, 1, self.update)
        self.sl['th'] = add_slider(src, '角度°', -45, 45, 0, 1, self.update)
        self.sl['cnt'] = add_slider(src, '光线数', 1, 15, 7, 1, self.update)
        self.sl['nenv'] = add_slider(src, 'n环境', 1.0, 2.0, 1.0, 0.05,
                                     self.update)

        surf = ttk.LabelFrame(left, text=' 光学表面 ', padding=6)
        surf.pack(fill=tk.X, pady=(8, 0))
        trow = ttk.Frame(surf)
        trow.pack(fill=tk.X)
        self.tree = ttk.Treeview(trow, columns=('type', 'param'),
                                 show='headings', height=6,
                                 selectmode='browse')
        self.tree.heading('type', text='类型')
        self.tree.heading('param', text='参数')
        self.tree.column('type', width=60, anchor='center')
        self.tree.column('param', width=190, anchor='w')
        sb = ttk.Scrollbar(trow, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.X, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind('<<TreeviewSelect>>', self._on_select)
        self.tree.bind('<Double-1>', lambda _e: self.edit_surf())
        btns = ttk.Frame(surf)
        btns.pack(fill=tk.X, pady=(6, 0))
        actions = (('加平面', lambda: self.add_surf('plane')),
                   ('加球面', lambda: self.add_surf('arc')),
                   ('加反射镜', lambda: self.add_surf('mirror')),
                   ('加透镜', self.add_lens),
                   ('编辑', self.edit_surf), ('删除', self.del_surf),
                   ('上移', lambda: self.move_surf(-1)),
                   ('下移', lambda: self.move_surf(1)))
        for i, (txt, cmd) in enumerate(actions):
            ttk.Button(btns, text=txt, width=8,
                       command=cmd).grid(row=i // 2, column=i % 2,
                                         padx=2, pady=2, sticky='ew')
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)
        pre = ttk.Frame(surf)
        pre.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(pre, text='单界面示例', command=self.preset_interface
                   ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(pre, text='清空', command=self.clear_surfs
                   ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))
        row = ttk.Frame(surf)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text='表面与光路说明').pack(side=tk.LEFT)
        HelpButton(
            row,
            '球面 R>0 凸向入射光；n 为表面右侧介质，透镜后表面 n=1 表示空气。\n'
            '光线颜色：红=入射/0 次作用，橙=1 次作用，蓝=≥2 次作用；'
            '线宽随光强衰减。',
            title='光路说明').pack(side=tk.RIGHT)

        self.param_box = ttk.LabelFrame(left, text=' 选中表面参数 ',
                                        padding=6)
        self.param_inner = ttk.Frame(self.param_box)
        self.param_inner.pack(fill=tk.X)
        self._param_rows = []
        self._param_i = None
        self._centered_for = None

        right = ttk.Frame(self)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.canvas = WorldCanvas(right)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind('<Configure>', lambda _e: self.update())
        self.info = tk.Text(right, height=5, font=(FONT_UI, 10),
                            state=tk.DISABLED, bg=COLOR_CANVAS, relief='flat')
        self.info.pack(fill=tk.X, pady=(6, 0))
        self.preset_lens()

    # ---------- 表面管理 ----------
    def refresh_list(self, select=None):
        self._centered_for = None
        self.tree.delete(*self.tree.get_children())
        for i, s in enumerate(self.surfaces):
            self.tree.insert('', tk.END, iid=str(i),
                             values=(SURF_NAMES[s['kind']],
                                     surface_text(s)))
        if select is not None and 0 <= select < len(self.surfaces):
            self.tree.selection_set(str(select))

    def _selected(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    # ---------- 选中表面参数滑条 ----------
    def _on_select(self, _e=None):
        i = self._selected()
        if i is None or i >= len(self.surfaces):
            self._param_i = None
            self.param_box.pack_forget()
            return
        self._param_i = i
        self._build_params(centered=self._centered_for == i)
        self.param_box.pack(fill=tk.X, pady=(8, 0))

    def _build_params(self, centered=False):
        for row in self._param_rows:
            row.alive = False
            row.frame.destroy()
        self._param_rows = []
        s = self.surfaces[self._param_i]
        for key, label, default, frm, to, res in SURF_PARAMS[s['kind']]:
            v = s.get(key, default)
            if centered:
                frm, to = v - 50, v + 50
            row = ParamRow(self.param_inner, label, v, frm, to, res,
                           lambda val, k=key: self._param_change(k, val))
            row.frame.pack(fill=tk.X, pady=1)
            self._param_rows.append(row)

    def _param_change(self, key, v):
        i = self._param_i
        if i is None or i >= len(self.surfaces):
            return
        s = self.surfaces[i]
        s[key] = v
        self.tree.item(str(i), values=(SURF_NAMES[s['kind']],
                                       surface_text(s)))
        self.update()

    def add_surf(self, kind):
        dlg = SurfaceDialog(self, kind)
        if dlg.result is None:
            return
        self.surfaces.append(dlg.result)
        self.refresh_list(len(self.surfaces) - 1)
        self.update()

    def add_lens(self):
        dlg = LensDialog(self)
        if dlg.result is None:
            return
        self.surfaces.extend(dlg.result)
        self.refresh_list(len(self.surfaces) - 2)
        self.update()

    def edit_surf(self):
        i = self._selected()
        if i is None:
            return
        s = self.surfaces[i]
        dlg = SurfaceDialog(self, s['kind'], s)
        if dlg.result is None:
            return
        self.surfaces[i] = dlg.result
        self.refresh_list(i)
        self._centered_for = i
        self.update()

    def del_surf(self):
        i = self._selected()
        if i is None:
            return
        del self.surfaces[i]
        self.refresh_list(min(i, len(self.surfaces) - 1))
        self.update()

    def move_surf(self, step):
        i = self._selected()
        if i is None:
            return
        j = i + step
        if j < 0 or j >= len(self.surfaces):
            return
        self.surfaces[i], self.surfaces[j] = self.surfaces[j], self.surfaces[i]
        self.refresh_list(j)
        self.update()

    def clear_surfs(self):
        self.surfaces = []
        self.refresh_list()
        self.update()

    def preset_interface(self):
        self.surfaces = [{'kind': 'plane', 'x': 450, 'theta': 90,
                          'H': 240, 'n': 1.5}]
        self.mode.set('single')
        self.sl['sx'].set(150)
        self.sl['sy'].set(0)
        self.sl['th'].set(20)
        self.refresh_list()
        self.update()

    def preset_lens(self):
        self.surfaces = lens_surfaces(500, 150, 160, 1.5, 10)
        self.mode.set('parallel')
        self.sl['sx'].set(60)
        self.sl['sy'].set(0)
        self.sl['th'].set(0)
        self.sl['cnt'].set(7)
        self.refresh_list()
        self.update()

    # ---------- 追迹与绘制 ----------
    def sources(self):
        p = (self.sl['sx'].get(), self.sl['sy'].get())
        th = self.sl['th'].get() * DEG
        n = int(round(self.sl['cnt'].get()))
        mode = self.mode.get()
        if mode == 'single':
            return rp.single_source(p, th)
        if mode == 'fan':
            return rp.fan_source(p, th - 12 * DEG, th + 12 * DEG, n)
        return rp.parallel_source(p, th, 90, n)

    def update(self):
        c = self.canvas
        c.delete('all')
        c.refresh_size()
        c.waxis()
        edges = []
        for s in self.surfaces:
            try:
                edges.append(surface_edge(s))
            except ValueError:
                pass
        for edge in edges:
            color = COLOR_MIRROR if edge.get('mirror') else COLOR_EDGE
            width = 4 if edge.get('mirror') else 3
            if edge['kind'] == 'seg':
                c.wline(edge['p'][0], edge['p'][1], fill=color, width=width)
            else:
                c.warc(edge['p'], fill=color, width=width)
        nenv = self.sl['nenv'].get()
        info_extra = ''
        if edges:
            el = rp.Element(edges)
            nseg = nhit = 0
            colors = {0: COLOR_INC, 1: COLOR_REFL}
            first_hit = None
            for p, d in self.sources():
                segs, hits = el.trace(p, d, n_env=nenv)
                nseg += len(segs)
                nhit += len(hits)
                for s in segs:
                    c.wline(s['p0'], s['p1'],
                            fill=colors.get(s['depth'], COLOR_REFR),
                            width=2 if s['I'] > 0.15 else 1)
                for h in hits:
                    c.wdot(h, 3)
                if first_hit is None and hits:
                    first_hit = (p, d, hits[0])
            for p, _ in self.sources():
                c.wdot(p, 5, fill=COLOR_INC)
            # 单表面时给出界面分析（θ1/θ2/Fresnel R/全反射）
            refr_edges = [e for e in edges if not e.get('mirror')]
            if len(refr_edges) == 1 and first_hit is not None:
                p, d, q = first_hit
                res = rp.interface_hit(refr_edges[0], p, d, nenv,
                                       refr_edges[0].get('n_side', 1.5))
                if res is not None:
                    n = res['normal']
                    c.wline((q[0] - 60 * n[0], q[1] - 60 * n[1]),
                            (q[0] + 60 * n[0], q[1] + 60 * n[1]),
                            fill=COLOR_NORM, width=1, dash=(4, 4))
                    t1 = math.degrees(math.acos(max(-rp.dot(d, n), -1)))
                    if res['tir']:
                        info_extra = f'\n单界面：θ1 = {t1:.2f}°，发生全反射'
                    else:
                        t2 = math.degrees(math.acos(
                            max(-rp.dot(res['refr'], n), -1)))
                        info_extra = (f'\n单界面：θ1 = {t1:.2f}°，'
                                      f'θ2 = {t2:.2f}°，'
                                      f'Fresnel R = {res["R"] * 100:.2f}%')
        else:
            nseg = nhit = 0
            for p, d in self.sources():
                c.wline(p, (p[0] + rp.BIG * d[0], p[1] + rp.BIG * d[1]),
                        fill=COLOR_INC, width=2)
                c.wdot(p, 5, fill=COLOR_INC)
        set_text(self.info,
                 f'表面 {len(self.surfaces)} 个，光线段 {nseg}，交点 {nhit}'
                 f'{info_extra}')


class App:
    def __init__(self, root):
        self.root = root
        root.title('RayPath — 2D 几何光学工作台')
        root.geometry('1180x780')
        root.minsize(960, 620)
        apply_theme(root)

        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label='保存参数', command=self.save)
        fmenu.add_command(label='载入参数', command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label='退出', command=root.destroy)
        menu.add_cascade(label='文件', menu=fmenu)
        root.config(menu=menu)

        self.tab = OpticsTab(root)
        self.tab.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

    def state(self):
        return {
            'source': {k: v.get() for k, v in self.tab.sl.items()},
            'mode': self.tab.mode.get(),
            'surfaces': self.tab.surfaces,
        }

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.rpath',
            filetypes=[('RayPath 参数', '*.rpath'), ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(self.state(), fh, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('RayPath 参数', '*.rpath'), ('所有文件', '*.*')])
        if not path:
            return
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        for key, val in data.get('source', {}).items():
            if key in self.tab.sl:
                self.tab.sl[key].set(val)
        self.tab.mode.set(data.get('mode', 'parallel'))
        self.tab.surfaces = data.get('surfaces', [])
        self.tab.refresh_list()
        self.tab.update()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()