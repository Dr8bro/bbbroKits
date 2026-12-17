"""gravSimAni — 多体引力系统仿真的 Tkinter/Matplotlib 交互界面。"""

import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent
                       / 'utils' / 'kits'))
import gravSim as gs
from uiKit import (COLOR_ACCENT, COLOR_BG, COLOR_MUTED, COLOR_TEXT,
                   HelpButton, InfoBox, PlotPane, Transport, apply_theme)

from matplotlib.colors import is_color_like
from matplotlib.lines import Line2D


HELP_TEXT = """单位：位置 AU，质量 M☉，时间 yr，速度 AU/yr。
G = 4π² AU³ M☉⁻¹ yr⁻²，积分器为 Velocity Verlet。

运行：点击 ▶ 或空格开始/暂停；⏭ 推进一个时间步，⏮ 后退一个时间步；
↺ 回到本次载入或编辑后的初始状态；“清轨迹”只清除显示历史。
快捷键：空格 运行/暂停，右方向键 单步，左方向键 后退，R 重置。

参考系只改变显示，不改变动力学。选择星体参考系时，轨迹也按该星体
每一时刻的位置平移；质心参考系使用所有星体的质量加权历史。

编辑星体时可选择“显示参考”并设置缩放：显示位置 = 参考星体位置 +
(真实位置 - 参考星体位置) × 缩放。轨迹使用同一变换，动力学完全不变。
日地月预设的月球以地球为参考放大 40 倍；全太阳系预设放大内行星轨道。

自动范围会综合缩放后的当前位置和轨迹；关闭后可手动设置 X/Y/Z 范围。
软化长度采用 Plummer 势，避免重合星体产生奇异加速度。
能量、动量和角动量均在惯性系中计算。"""


class BodyDialog(tk.Toplevel):
    def __init__(self, master, body=None, names=()):
        super().__init__(master)
        apply_theme(self)
        self.title('编辑星体' if body is not None else '添加星体')
        self.transient(master.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.names = set(names)
        body = body.copy() if body is not None else gs.Body('星体', 1e-3)
        self.var_name = tk.StringVar(value=body.name)
        self.var_mass = tk.StringVar(value=f'{body.mass:.10g}')
        self.var_color = tk.StringVar(value=body.color)
        self.var_trail = tk.IntVar(value=body.trail_length)
        self.var_marker = tk.IntVar(value=round(body.marker_size))
        self.ref_names = [name for name in names if name != body.name]
        self.var_ref = tk.StringVar(
            value=body.ref_name if body.ref_name in self.ref_names else '无')
        self.var_scale = tk.StringVar(value=f'{body.draw_scale:.10g}')
        self.pos_vars = [tk.StringVar(value=f'{value:.10g}')
                         for value in body.position]
        self.vel_vars = [tk.StringVar(value=f'{value:.10g}')
                         for value in body.velocity]

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(frame)
        form.pack(fill=tk.X)
        form.columnconfigure(1, weight=1)
        self._entry_row(form, 0, '名称:', self.var_name)
        self._entry_row(form, 1, '质量 (M☉):', self.var_mass)
        self._entry_row(form, 2, '颜色:', self.var_color)
        self.var_color.set(body.color)
        self._spin_row(form, 3, '轨迹点数:', self.var_trail, 0, 5000)
        self._spin_row(form, 4, '显示大小:', self.var_marker, 4, 80)

        display = ttk.LabelFrame(frame, text=' 显示缩放（不改变动力学） ', padding=8)
        display.pack(fill=tk.X, pady=(10, 0))
        display_row = ttk.Frame(display)
        display_row.pack(fill=tk.X)
        ttk.Label(display_row, text='显示参考:').grid(row=0, column=0, sticky='w')
        self.cmb_ref = ttk.Combobox(
            display_row, textvariable=self.var_ref,
            values=['无'] + self.ref_names, state='readonly', width=18)
        self.cmb_ref.grid(row=0, column=1, sticky='ew', padx=(6, 8))
        ttk.Label(display_row, text='缩放:').grid(row=0, column=2, sticky='w')
        ttk.Entry(display_row, textvariable=self.var_scale, width=10).grid(
            row=0, column=3, sticky='w')
        display_row.columnconfigure(1, weight=1)
        ttk.Label(display_row,
                  text='位置与轨迹同步缩放；选择“无”或缩放为 1 时使用真实坐标。',
                  wraplength=390, foreground=COLOR_MUTED).grid(
            row=1, column=0, columnspan=4, sticky='w', pady=(6, 0))

        coords = ttk.LabelFrame(frame, text=' 初始/当前状态 ', padding=8)
        coords.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(coords, text='轴').grid(row=0, column=0)
        ttk.Label(coords, text='位置 (AU)').grid(row=0, column=1, padx=4)
        ttk.Label(coords, text='速度 (AU/yr)').grid(row=0, column=2, padx=4)
        for row, axis in enumerate('XYZ', 1):
            ttk.Label(coords, text=axis, width=3).grid(row=row, column=0)
            ttk.Entry(coords, textvariable=self.pos_vars[row - 1], width=15).grid(
                row=row, column=1, padx=4, pady=3)
            ttk.Entry(coords, textvariable=self.vel_vars[row - 1], width=15).grid(
                row=row, column=2, padx=4, pady=3)
        ttk.Label(coords, text='修改物理参数会清除轨迹；仅调整显示设置不会。',
                  foreground=COLOR_MUTED).grid(row=4, column=0, columnspan=3,
                                               sticky='w', pady=(6, 0))

        buttons = ttk.Frame(frame)
        buttons.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(buttons, text='确定', command=self._accept).pack(side=tk.RIGHT)
        ttk.Button(buttons, text='取消', command=self.destroy).pack(
            side=tk.RIGHT, padx=(0, 8))
        self.bind('<Return>', lambda _event: self._accept())
        self.bind('<Escape>', lambda _event: self.destroy())
        self.grab_set()

    @staticmethod
    def _entry_row(parent, row, label, variable):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=3)
        ttk.Entry(parent, textvariable=variable, width=22).grid(
            row=row, column=1, sticky='ew', padx=(8, 0), pady=3)

    @staticmethod
    def _spin_row(parent, row, label, variable, low, high):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=3)
        ttk.Spinbox(parent, from_=low, to=high, textvariable=variable,
                    width=10).grid(row=row, column=1, sticky='w',
                                   padx=(8, 0), pady=3)

    def _accept(self):
        name = self.var_name.get().strip()
        if name in self.names:
            messagebox.showerror('名称重复', '请使用唯一的星体名称。', parent=self)
            return
        try:
            reference = self.var_ref.get()
            if reference == '无':
                reference = ''
            elif reference not in self.ref_names:
                raise ValueError('请选择有效的显示参考星体')
            body = gs.Body(
                name=name,
                mass=float(self.var_mass.get()),
                position=[float(var.get()) for var in self.pos_vars],
                velocity=[float(var.get()) for var in self.vel_vars],
                color=self.var_color.get().strip() or '#1f77b4',
                trail_length=int(self.var_trail.get()),
                marker_size=int(self.var_marker.get()),
                ref_name=reference,
                draw_scale=float(self.var_scale.get()),
            )
        except (ValueError, TypeError) as exc:
            messagebox.showerror('参数错误', str(exc), parent=self)
            return
        if not is_color_like(body.color):
            messagebox.showerror('参数错误', '颜色必须是 Matplotlib 支持的颜色值。',
                                 parent=self)
            return
        self.result = body
        self.destroy()


class RandomDialog(tk.Toplevel):
    def __init__(self, master, on_generate):
        super().__init__(master)
        apply_theme(self)
        self.title('随机多体生成')
        self.transient(master.winfo_toplevel())
        self.resizable(False, False)
        self.on_generate = on_generate
        self.var_count = tk.IntVar(value=8)
        self.var_mmin = tk.StringVar(value='0.1')
        self.var_mmax = tk.StringVar(value='2.0')
        self.var_radius = tk.StringVar(value='3.0')
        self.var_speed = tk.StringVar(value='2.0')
        self.var_seed = tk.IntVar(value=7)
        self.var_central = tk.BooleanVar(value=True)

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)
        form = ttk.Frame(frame)
        form.pack(fill=tk.X)
        rows = (
            ('星体数量:', self.var_count, 2, 128),
            ('质量最小值:', self.var_mmin, None, None),
            ('质量最大值:', self.var_mmax, None, None),
            ('位置范围 (+/-AU):', self.var_radius, None, None),
            ('速度范围 (+/-AU/yr):', self.var_speed, None, None),
            ('随机种子:', self.var_seed, 0, 2**32 - 1),
        )
        for row, (label, variable, low, high) in enumerate(rows):
            ttk.Label(form, text=label, width=22).grid(row=row, column=0,
                                                      sticky='w', pady=3)
            if low is None:
                widget = ttk.Entry(form, textvariable=variable, width=14)
            else:
                widget = ttk.Spinbox(form, from_=low, to=high,
                                     textvariable=variable, width=12)
            widget.grid(row=row, column=1, padx=(8, 0), pady=3)
        ttk.Checkbutton(frame, text='添加中心大质量天体',
                        variable=self.var_central).pack(anchor='w', pady=(8, 0))
        ttk.Label(frame, text='有中心天体时自动给圆轨道速度加扰动；'
                    '无中心天体时使用指定速度范围。',
                  wraplength=340, foreground=COLOR_MUTED).pack(anchor='w', pady=(6, 0))
        buttons = ttk.Frame(frame)
        buttons.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(buttons, text='生成', command=self._generate).pack(side=tk.RIGHT)
        ttk.Button(buttons, text='取消', command=self.destroy).pack(
            side=tk.RIGHT, padx=(0, 8))
        self.bind('<Return>', lambda _event: self._generate())
        self.bind('<Escape>', lambda _event: self.destroy())
        self.grab_set()

    def _generate(self):
        try:
            simulation = gs.random_system(
                count=int(self.var_count.get()),
                mass_range=(float(self.var_mmin.get()), float(self.var_mmax.get())),
                radius=float(self.var_radius.get()),
                speed=float(self.var_speed.get()),
                seed=int(self.var_seed.get()),
                central=bool(self.var_central.get()),
            )
        except (ValueError, TypeError) as exc:
            messagebox.showerror('参数错误', str(exc), parent=self)
            return
        self.on_generate(simulation)
        self.destroy()


class GravSimApp:
    def __init__(self, root):
        self.root = root
        self.sim = None
        self.system_name = ''
        self.running = False
        self.job = None
        self.dt = 5e-4
        self.steps_per_frame = 12
        self.fps = 30
        self.mode_3d = False
        self.ref_kind = 'inertia'
        self.ref_index = None
        self.ref_options = []
        self.lines = []
        self.points = []
        self.labels = []
        self.auto_bounds = None
        self._progress_window = None
        self._syncing_transport = False
        self.last_bounds = gs._view(2.0)
        self.base_energy = 0.0
        self.base_com = np.zeros(3)
        self.base_momentum = np.zeros(3)

        apply_theme(root)
        root.title('gravSim — 多体引力系统仿真')
        root.geometry('1460x960')
        root.minsize(1180, 860)
        self._build_ui()
        root.bind('<space>', self._on_space)
        root.bind('<Left>', self._on_left)
        root.bind('<Right>', self._on_right)
        root.bind('r', self._on_reset_key)
        root.bind('R', self._on_reset_key)
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        self._load_preset('太阳系(2D)')

    def _build_ui(self):
        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 4), pady=8)
        pane = PlotPane(host, figsize=(9.2, 7.4))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = None

        panel = ttk.Frame(self.root, width=412, padding=(4, 8, 10, 8))
        panel.pack(side=tk.RIGHT, fill=tk.Y)
        panel.pack_propagate(False)

        preset = ttk.LabelFrame(panel, text=' 预设系统 ', padding=8)
        preset.pack(fill=tk.X, pady=(0, 6))
        form = ttk.Frame(preset)
        form.pack(fill=tk.X)
        form.columnconfigure(1, weight=1)
        self.var_category = tk.StringVar(value='太阳系')
        self.var_preset = tk.StringVar(value='太阳系(2D)')
        self.cmb_category = ttk.Combobox(
            form, textvariable=self.var_category,
            values=list(gs.SYSTEM_CATEGORIES), state='readonly', width=18)
        self.cmb_preset = ttk.Combobox(
            form, textvariable=self.var_preset, values=[], state='readonly', width=18)
        self._combo_row(form, 0, '分类:', self.cmb_category, self._on_category)
        self._combo_row(form, 1, '系统:', self.cmb_preset,
                        lambda: self._load_preset(self.var_preset.get()))
        self.cmb_preset['values'] = gs.SYSTEM_CATEGORIES[self.var_category.get()]
        buttons = ttk.Frame(preset)
        buttons.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(buttons, text='重新载入', command=self._reload_selected).pack(
            side=tk.LEFT)
        ttk.Button(buttons, text='随机生成…', command=self._open_random).pack(
            side=tk.LEFT, padx=(6, 0))
        HelpButton(buttons, '预设会替换当前系统并停止仿真。随机生成支持固定种子复现。',
                   title='预设系统').pack(side=tk.RIGHT)
        self.preset_info = ttk.Label(preset, text='', wraplength=374,
                                     foreground=COLOR_MUTED)
        self.preset_info.pack(anchor='w', pady=(6, 0))

        self.tr = Transport(panel, on_back=self._step_back,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self._single_step, on_reset=self._reset,
                            prog_to=1, speed_to=60, speed_default=30,
                            on_range=self._on_seek_range)
        self.tr.pack(fill=tk.X, pady=(0, 6))
        self.tr.prog.configure(command=self._on_seek)
        params = ttk.Frame(self.tr)
        params.pack(fill=tk.X, pady=(6, 0))
        params.columnconfigure(1, weight=1)
        params.columnconfigure(3, weight=1)
        self.var_dt = tk.StringVar(value='0.0005')
        self.var_spf = tk.IntVar(value=12)
        self.var_softening = tk.StringVar(value='0')
        ttk.Label(params, text='步长:').grid(row=0, column=0, sticky='w')
        ttk.Entry(params, textvariable=self.var_dt, width=10).grid(
            row=0, column=1, sticky='ew', padx=(4, 8))
        ttk.Label(params, text='步/帧:').grid(row=0, column=2, sticky='w')
        ttk.Spinbox(params, from_=1, to=200, textvariable=self.var_spf,
                    width=6).grid(row=0, column=3, sticky='ew')
        ttk.Label(params, text='软化长度:').grid(row=1, column=0, sticky='w',
                                                 pady=(5, 0))
        self.soft_entry = ttk.Entry(params, textvariable=self.var_softening, width=10)
        self.soft_entry.grid(row=1, column=1, sticky='ew', padx=(4, 8), pady=(5, 0))
        ttk.Label(params, text='AU（0 = 无软化）', foreground=COLOR_MUTED).grid(
            row=1, column=2, sticky='w', pady=(5, 0))
        ttk.Button(params, text='清轨迹', command=self._clear_trails).grid(
            row=1, column=3, sticky='e', pady=(5, 0))
        self.soft_entry.bind('<Return>', lambda _event: self._apply_softening())
        self.soft_entry.bind('<FocusOut>', lambda _event: self._apply_softening())

        view = ttk.LabelFrame(panel, text=' 显示与参考系 ', padding=8)
        view.pack(fill=tk.X, pady=(0, 6))
        mode_row = ttk.Frame(view)
        mode_row.pack(fill=tk.X)
        ttk.Label(mode_row, text='视图:').pack(side=tk.LEFT)
        self.var_mode = tk.StringVar(value='2D')
        ttk.Radiobutton(mode_row, text='2D', variable=self.var_mode, value='2D',
                        command=self._on_mode).pack(side=tk.LEFT, padx=(6, 0))
        ttk.Radiobutton(mode_row, text='3D', variable=self.var_mode, value='3D',
                        command=self._on_mode).pack(side=tk.LEFT, padx=(4, 0))
        self.var_trails = tk.BooleanVar(value=True)
        self.var_labels = tk.BooleanVar(value=True)
        ttk.Checkbutton(mode_row, text='轨迹', variable=self.var_trails,
                        command=self._draw).pack(side=tk.LEFT, padx=(14, 0))
        ttk.Checkbutton(mode_row, text='名称', variable=self.var_labels,
                        command=self._draw).pack(side=tk.LEFT, padx=(4, 0))
        ref_row = ttk.Frame(view)
        ref_row.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(ref_row, text='参考系:').pack(side=tk.LEFT)
        self.var_reference = tk.StringVar(value='惯性原点')
        self.cmb_reference = ttk.Combobox(
            ref_row, textvariable=self.var_reference, values=['惯性原点', '质心'],
            state='readonly', width=20)
        self.cmb_reference.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                padx=(6, 0))
        self.cmb_reference.bind('<<ComboboxSelected>>', lambda _event: self._on_reference())

        self.var_auto = tk.BooleanVar(value=False)
        auto_row = ttk.Frame(view)
        auto_row.pack(fill=tk.X, pady=(5, 0))
        ttk.Checkbutton(auto_row, text='自动范围', variable=self.var_auto,
                        command=self._on_auto_range).pack(side=tk.LEFT)
        ttk.Button(auto_row, text='恢复预设范围', command=self._restore_view).pack(
            side=tk.RIGHT)
        self.range_vars = {}
        self.range_entries = []
        range_grid = ttk.Frame(view)
        range_grid.pack(fill=tk.X, pady=(3, 0))
        for row, (axis, low, high) in enumerate((
                ('X', 'xmin', 'xmax'), ('Y', 'ymin', 'ymax'), ('Z', 'zmin', 'zmax'))):
            ttk.Label(range_grid, text=f'{axis}:', width=3).grid(row=row, column=0)
            low_var = tk.StringVar(value='-2')
            high_var = tk.StringVar(value='2')
            low_entry = ttk.Entry(range_grid, textvariable=low_var, width=9)
            high_entry = ttk.Entry(range_grid, textvariable=high_var, width=9)
            low_entry.grid(row=row, column=1, padx=(3, 3))
            ttk.Label(range_grid, text='~').grid(row=row, column=2)
            high_entry.grid(row=row, column=3, padx=(3, 0))
            self.range_vars[low] = low_var
            self.range_vars[high] = high_var
            self.range_entries.extend((low_entry, high_entry))
            low_entry.bind('<Return>', lambda _event: self._commit_range())
            high_entry.bind('<Return>', lambda _event: self._commit_range())
        self._update_range_state()

        self.diag = InfoBox(panel, ' 守恒量与状态 ', wrap=376)
        self.diag.pack(fill=tk.X, pady=(0, 6))

        bodies = ttk.LabelFrame(panel, text=' 星体列表 ', padding=8)
        bodies.pack(fill=tk.BOTH, expand=True)
        columns = ('name', 'mass', 'radius', 'speed')
        self.tree = ttk.Treeview(bodies, columns=columns, show='headings', height=5)
        for column, title, width, anchor in (
                ('name', '名称', 112, 'w'), ('mass', '质量', 82, 'e'),
                ('radius', '距离', 82, 'e'), ('speed', '速率', 82, 'e')):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, anchor=anchor,
                             stretch=(column == 'name'))
        scrollbar = ttk.Scrollbar(bodies, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        bodies.rowconfigure(0, weight=1)
        bodies.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        self.tree.bind('<Double-1>', lambda _event: self._edit_body())
        body_buttons = ttk.Frame(bodies)
        body_buttons.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(6, 0))
        ttk.Button(body_buttons, text='添加', command=self._add_body).pack(side=tk.LEFT)
        ttk.Button(body_buttons, text='编辑', command=self._edit_body).pack(
            side=tk.LEFT, padx=(5, 0))
        ttk.Button(body_buttons, text='删除', command=self._remove_body).pack(
            side=tk.LEFT, padx=(5, 0))
        ttk.Label(body_buttons, text='双击行可编辑', foreground=COLOR_MUTED).pack(
            side=tk.RIGHT)

    @staticmethod
    def _combo_row(parent, row, label, widget, command):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        widget.grid(row=row, column=1, sticky='ew', padx=(6, 0), pady=2)
        widget.bind('<<ComboboxSelected>>', lambda _event: command())

    def _on_category(self):
        category = self.var_category.get()
        names = gs.SYSTEM_CATEGORIES.get(category, [])
        self.cmb_preset['values'] = names
        if names:
            self.var_preset.set(names[0])
            self._load_preset(names[0])

    def _reload_selected(self):
        self._load_preset(self.var_preset.get())

    def _load_preset(self, name):
        if name not in gs.SYSTEM_PRESETS:
            return
        self._pause()
        self.sim = gs.load_preset(name)
        self.system_name = name
        settings = gs.SYSTEM_SETTINGS[name]
        self.dt = settings['dt']
        self.var_dt.set(f'{self.dt:.6g}')
        self.var_softening.set('0')
        self._apply_view(settings['view'])
        self.ref_kind = 'inertia'
        self.ref_index = None
        self.auto_bounds = None
        self._progress_window = None
        self.mode_3d = name.endswith('(3D)')
        self.var_mode.set('3D' if self.mode_3d else '2D')
        self._reset_baseline()
        self._refresh_bodies()
        self._rebuild_plot()
        self.preset_info.config(text=gs.SYSTEM_DESCRIPTIONS.get(name, ''))
        self._draw()

    def _open_random(self):
        RandomDialog(self.root, self._install_random)

    def _install_random(self, simulation):
        self._pause()
        self.sim = simulation
        self.system_name = '随机系统'
        self.dt = 5e-4
        self.var_dt.set(f'{self.dt:g}')
        self.var_softening.set('0')
        self._apply_view(gs._view(4.0, True))
        self.ref_kind = 'inertia'
        self.ref_index = None
        self.auto_bounds = None
        self._progress_window = None
        self._reset_baseline()
        self._refresh_bodies()
        self._rebuild_plot()
        self.preset_info.config(text='随机系统；相同随机种子与参数可复现同一初始状态。')
        self._draw()

    def _install_edited_system(self):
        self._progress_window = None
        self._reset_baseline()
        self._refresh_bodies()
        self._rebuild_plot()
        self._draw()

    def _reset_baseline(self):
        self.base_energy = self.sim.energy()
        self.base_com = self.sim.center_of_mass()[0].copy()
        self.base_momentum = self.sim.momentum().copy()

    def _read_control(self):
        try:
            dt = float(self.var_dt.get())
            steps = int(self.var_spf.get())
            fps = int(self.tr.speed.get())
        except (ValueError, TypeError) as exc:
            raise ValueError('步长、步/帧和帧/秒必须为有效数值') from exc
        if not np.isfinite(dt) or dt <= 0:
            raise ValueError('步长必须为正数')
        if not 1 <= steps <= 200:
            raise ValueError('步/帧必须在 1~200 之间')
        if not 0 <= fps <= 60:
            raise ValueError('帧/秒必须在 0~60 之间')
        self.dt = dt
        self.steps_per_frame = steps
        self.fps = fps
        return dt, steps, fps

    def _toggle_play(self):
        if self.running:
            self._pause()
            return
        self.start()

    def _toggle_play_reverse(self):
        if self.running:
            self._pause()
            return
        self.start(reverse=True)

    def start(self, reverse=False):
        try:
            self._read_control()
        except ValueError as exc:
            messagebox.showerror('控制参数错误', str(exc), parent=self.root)
            return
        self._direction = -1 if reverse else 1
        if reverse:
            low, high = self.sim.history_bounds()
            if self.sim.steps <= low and high > low:
                self.sim.seek_step(high)
                self.auto_bounds = None
                self._draw()
        self.running = True
        self.tr.set_playing(True)
        self._schedule()

    def _pause(self):
        self.running = False
        self.tr.set_playing(False)
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def _schedule(self):
        if not self.running:
            return
        try:
            self._read_control()
            if self._direction < 0:
                if not self.sim.step_back():
                    self._pause()
                    return
            else:
                self.sim.advance(self.dt, self.steps_per_frame)
        except (ValueError, FloatingPointError) as exc:
            self._pause()
            messagebox.showerror('仿真中止', str(exc), parent=self.root)
            return
        self._draw()
        delay = max(1, round(1000 / self.fps)) if self.fps else 1
        self.job = self.root.after(delay, self._schedule)

    def _step_back(self):
        self._pause()
        if not self.sim.step_back():
            return
        self.auto_bounds = None
        self._draw()

    def _single_step(self):
        self._pause()
        try:
            dt, _, _ = self._read_control()
            self.sim.step(dt)
        except (ValueError, FloatingPointError) as exc:
            messagebox.showerror('单步失败', str(exc), parent=self.root)
            return
        self._draw()

    def _reset(self):
        self._pause()
        self.sim.reset()
        self.auto_bounds = None
        self._progress_window = None
        self._reset_baseline()
        self._refresh_bodies()
        self._rebuild_plot()
        self._draw()

    def _on_seek_range(self, lo, hi):
        if self._syncing_transport:
            return
        low, high = self.sim.history_bounds()
        lo = max(low, min(high, int(round(lo))))
        hi = max(low, min(high, int(round(hi))))
        self._progress_window = (min(lo, hi), max(lo, hi))
        self._sync_transport()

    def _on_seek(self, value):
        if self._syncing_transport:
            return
        self._pause()
        target = int(round(float(value)))
        if target == self.sim.steps:
            return
        self.sim.seek_step(target)
        self._draw()

    def _sync_transport(self):
        if self._syncing_transport:
            return
        self._syncing_transport = True
        try:
            low, high = self.sim.history_bounds()
            window = self._progress_window
            if window is None or window == (low, low) \
                    or not low <= window[0] <= window[1] <= high:
                window = (low, high)
                self._progress_window = window
            lo, hi = window
            self.tr.set_range(lo, max(hi, lo + 1))
            self.tr.set_progress(self.sim.steps)
        finally:
            self._syncing_transport = False

    def _clear_trails(self):
        self.sim.clear_trails()
        self.auto_bounds = None
        self._progress_window = None
        self._draw()

    def _apply_softening(self):
        try:
            value = float(self.var_softening.get())
        except (ValueError, TypeError):
            self.var_softening.set(f'{self.sim.softening:g}')
            return
        if not np.isfinite(value) or value < 0:
            messagebox.showerror('参数错误', '软化长度必须为有限非负数。',
                                 parent=self.root)
            self.var_softening.set(f'{self.sim.softening:g}')
            return
        if value == self.sim.softening:
            return
        self._pause()
        self.sim.softening = value
        self.sim.refresh()
        self.auto_bounds = None
        self._reset_baseline()
        self._draw()

    def _on_mode(self):
        self.mode_3d = self.var_mode.get() == '3D'
        self.auto_bounds = None
        self._rebuild_plot()
        self._draw()

    def _refresh_reference(self):
        current = (self.ref_kind, self.ref_index)
        self.ref_options = [('惯性原点', 'inertia', None), ('质心', 'com', None)]
        self.ref_options.extend((f'{index + 1}. {body.name}', 'body', index)
                                for index, body in enumerate(self.sim.bodies))
        self.cmb_reference['values'] = [item[0] for item in self.ref_options]
        selected = next((item for item in self.ref_options
                         if item[1:] == current), self.ref_options[0])
        self.ref_kind, self.ref_index = selected[1], selected[2]
        self.var_reference.set(selected[0])

    def _on_reference(self):
        label = self.var_reference.get()
        selected = next((item for item in self.ref_options if item[0] == label),
                        self.ref_options[0])
        self.ref_kind, self.ref_index = selected[1], selected[2]
        self.auto_bounds = None
        self._draw()

    def _apply_view(self, view):
        self.last_bounds = {key: float(view[key]) for key in
                            ('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax')}
        for key, value in self.last_bounds.items():
            self.range_vars[key].set(f'{value:.6g}')
        self.var_auto.set(bool(view.get('auto', False)))
        self._update_range_state()

    def _update_range_state(self):
        state = 'disabled' if self.var_auto.get() else 'normal'
        for entry in self.range_entries:
            entry.config(state=state)

    def _on_auto_range(self):
        self._update_range_state()
        self.auto_bounds = None
        self._draw()

    def _commit_range(self):
        if self.var_auto.get():
            return
        try:
            bounds = {key: float(self.range_vars[key].get()) for key in self.last_bounds}
        except (ValueError, TypeError):
            bounds = {}
        valid = (len(bounds) == 6 and all(np.isfinite(value) for value in bounds.values())
                 and bounds['xmin'] < bounds['xmax']
                 and bounds['ymin'] < bounds['ymax']
                 and bounds['zmin'] < bounds['zmax'])
        if not valid:
            messagebox.showwarning('范围无效', '请输入有限数值，并保证每个轴的最小值小于最大值。',
                                   parent=self.root)
            bounds = self.last_bounds
            for key, value in bounds.items():
                self.range_vars[key].set(f'{value:.6g}')
            return
        self.last_bounds = bounds
        self._draw()

    def _restore_view(self):
        settings = gs.SYSTEM_SETTINGS.get(self.system_name)
        self._apply_view(settings['view'] if settings else gs._view(4.0, True))
        self.auto_bounds = None
        self._draw()

    def _rebuild_plot(self):
        self.fig.clear()
        self.lines = []
        self.points = []
        self.labels = []
        self.ax = None
        if self.sim is None:
            self.canvas.draw_idle()
            return
        projection = '3d' if self.mode_3d else None
        self.ax = self.fig.add_subplot(111, projection=projection)
        for body in self.sim.bodies:
            if self.mode_3d:
                line, = self.ax.plot([], [], [], color=body.color, lw=1.0,
                                     alpha=0.55)
                point = self.ax.scatter([], [], [], s=body.marker_size,
                                        color=body.color, edgecolors='white',
                                        linewidths=0.45, depthshade=False)
                label = self.ax.text(0, 0, 0, '', fontsize=8, color=body.color)
            else:
                line, = self.ax.plot([], [], color=body.color, lw=1.0, alpha=0.55)
                point = self.ax.scatter([], [], s=body.marker_size,
                                        color=body.color, edgecolors='white',
                                        linewidths=0.45)
                label = self.ax.text(0, 0, '', fontsize=8, color=body.color)
            self.lines.append(line)
            self.points.append(point)
            self.labels.append(label)
        if self.mode_3d:
            self.origin = self.ax.scatter([0], [0], [0], marker='x', s=34,
                                          color='#7f7f7f', linewidths=1.0)
            self.ax.set_xlabel('X (AU)')
            self.ax.set_ylabel('Y (AU)')
            self.ax.set_zlabel('Z (AU)')
            self.ax.view_init(elev=24, azim=-58)
        else:
            self.origin = self.ax.scatter([0], [0], marker='x', s=34,
                                          color='#7f7f7f', linewidths=1.0)
            self.ax.set_xlabel('X (AU)')
            self.ax.set_ylabel('Y (AU)')
            self.ax.set_aspect('equal', adjustable='box')
        self.ax.grid(True, alpha=0.24)
        if self.sim.bodies:
            handles = [Line2D([0], [0], color=body.color, lw=1.6,
                              label=body.name) for body in self.sim.bodies]
            self.ax.legend(handles=handles, fontsize=7, loc='upper right',
                           ncol=2 if len(handles) > 6 else 1, framealpha=0.86)
        self.canvas.draw_idle()

    def _reference_position(self):
        if self.ref_kind == 'com':
            return self.sim.center_of_mass()[0]
        if self.ref_kind == 'body' and self.ref_index is not None \
                and self.ref_index < len(self.sim.bodies):
            return self.sim.positions[self.ref_index]
        return np.zeros(3)

    def _transformed_history(self, index):
        trail = self.sim.display_history(index)
        if self.ref_kind == 'com':
            reference = self.sim.center_of_mass_history(len(trail))
            count = min(len(trail), len(reference))
            return trail[-count:] - reference[-count:]
        if self.ref_kind == 'body' and self.ref_index is not None \
                and self.ref_index < len(self.sim.bodies):
            reference = self.sim.body_history(self.ref_index, len(trail))
            count = min(len(trail), len(reference))
            return trail[-count:] - reference[-count:]
        return trail

    def _update_auto_bounds(self, displayed):
        if not self.sim.bodies:
            self.auto_bounds = gs._view(1.0)
            return
        arrays = [displayed]
        arrays.extend(self._transformed_history(index)
                      for index in range(len(self.sim.bodies)))
        points = np.vstack(arrays)
        points = points[np.all(np.isfinite(points), axis=1)]
        if not len(points):
            return
        dimensions = 3 if self.mode_3d else 2
        bounds = {}
        for axis, (low_key, high_key) in enumerate((
                ('xmin', 'xmax'), ('ymin', 'ymax'), ('zmin', 'zmax'))):
            if axis >= dimensions:
                span = max(float(np.ptp(points[:, 2])), 0.1) if len(points) else 0.1
                center = float(np.mean(points[:, 2])) if len(points) else 0.0
            else:
                low, high = float(points[:, axis].min()), float(points[:, axis].max())
                center = (low + high) / 2
                span = max(high - low, abs(center) * 0.08, 1e-3)
            half = span * 0.58
            if self.auto_bounds is not None:
                old_low = self.auto_bounds[low_key]
                old_high = self.auto_bounds[high_key]
                low, high = min(center - half, old_low), max(center + half, old_high)
            else:
                low, high = center - half, center + half
            bounds[low_key], bounds[high_key] = low, high
        self.auto_bounds = bounds

    def _apply_limits(self):
        bounds = self.auto_bounds if self.var_auto.get() else self.last_bounds
        if bounds is None:
            bounds = self.last_bounds
        self.ax.set_xlim(bounds['xmin'], bounds['xmax'])
        self.ax.set_ylim(bounds['ymin'], bounds['ymax'])
        if self.mode_3d:
            self.ax.set_zlim(bounds['zmin'], bounds['zmax'])
            spans = [bounds['xmax'] - bounds['xmin'],
                     bounds['ymax'] - bounds['ymin'],
                     bounds['zmax'] - bounds['zmin']]
            self.ax.set_box_aspect(spans)

    def _draw(self):
        if self.sim is None or self.ax is None:
            return
        self._sync_transport()
        self.tr.btn_back.state(['disabled'] if not self.sim.can_step_back()
                               else ['!disabled'])
        reference = self._reference_position()
        displayed = self.sim.display_positions() - reference
        if self.var_auto.get():
            self._update_auto_bounds(displayed)
        self._apply_limits()
        for index, body in enumerate(self.sim.bodies):
            trail = self._transformed_history(index)
            line = self.lines[index]
            if self.mode_3d:
                line.set_data_3d(trail[:, 0], trail[:, 1], trail[:, 2])
                self.points[index]._offsets3d = tuple(
                    displayed[index:index + 1, axis] for axis in range(3))
                self.labels[index].set_position_3d(displayed[index])
            else:
                line.set_data(trail[:, 0], trail[:, 1])
                self.points[index].set_offsets(displayed[index:index + 1, :2])
                self.labels[index].set_position(displayed[index, :2])
            line.set_visible(bool(self.var_trails.get()) and len(trail) > 1)
            label = self.labels[index]
            label.set_text(body.name)
            label.set_visible(bool(self.var_labels.get()))
        energy_error = abs(self.sim.energy() - self.base_energy) \
            / max(abs(self.base_energy), 1e-30)
        self.ax.set_title(
            f'{self.system_name}   |   t = {self.sim.time:.6g} yr   |   '
            f'Velocity Verlet   |   |ΔE/E₀| = {energy_error:.2e}', fontsize=10)
        self._update_info(energy_error)
        self._update_tree_values()
        self.canvas.draw_idle()

    def _update_info(self, energy_error):
        energy = self.sim.energy()
        momentum = np.linalg.norm(self.sim.momentum())
        angular = np.linalg.norm(self.sim.angular_momentum())
        com = self.sim.center_of_mass()[0]
        drift = np.linalg.norm(com - self.base_com)
        separation = self.sim.minimum_separation()
        separation_text = '—' if not np.isfinite(separation) else f'{separation:.6g} AU'
        self.diag.set(
            f't = {self.sim.time:.7g} yr    步数 = {self.sim.steps}\n'
            f'N = {len(self.sim.bodies)}    E = {energy:.9g}\n'
            f'|ΔE/E₀| = {energy_error:.3e}    |P| = {momentum:.3e}\n'
            f'|ΔRcm| = {drift:.3e} AU    |L| = {angular:.6g}\n'
            f'最小星体间距 = {separation_text}'
        )
        color = '#b3261e' if energy_error > 1e-3 else COLOR_TEXT
        self.diag.lbl.config(foreground=color)

    def _refresh_bodies(self):
        selection = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for index, body in enumerate(self.sim.bodies):
            self.tree.insert('', 'end', iid=str(index), values=(
                body.name, f'{body.mass:.4g}',
                f'{np.linalg.norm(body.position):.4g}',
                f'{np.linalg.norm(body.velocity):.4g}',
            ))
        if selection and selection[0] in self.tree.get_children():
            self.tree.selection_set(selection[0])
        self._refresh_reference()

    def _update_tree_values(self):
        for index, body in enumerate(self.sim.bodies):
            iid = str(index)
            if self.tree.exists(iid):
                self.tree.item(iid, values=(
                    body.name, f'{body.mass:.4g}',
                    f'{np.linalg.norm(body.position):.4g}',
                    f'{np.linalg.norm(body.velocity):.4g}',
                ))

    def _selected_index(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo('未选择星体', '请先在列表中选择一个星体。',
                                parent=self.root)
            return None
        return int(selection[0])

    def _add_body(self):
        self._pause()
        names = [body.name for body in self.sim.bodies]
        number = len(names) + 1
        while f'星体{number}' in names:
            number += 1
        total_mass = float(self.sim.masses.sum())
        body = gs.Body(f'星体{number}', 1e-3, [1, 0, 0],
                       [0, np.sqrt(gs.G * max(total_mass, 1e-6)), 0],
                       gs.PALETTE[len(names) % len(gs.PALETTE)], 1000, 18)
        dialog = BodyDialog(self.root, names=names)
        dialog.var_name.set(body.name)
        dialog.var_mass.set(f'{body.mass:g}')
        for var, value in zip(dialog.pos_vars, body.position):
            var.set(f'{value:g}')
        for var, value in zip(dialog.vel_vars, body.velocity):
            var.set(f'{value:g}')
        dialog.var_color.set(body.color)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        self.sim.add_body(dialog.result)
        self.auto_bounds = None
        self._install_edited_system()

    def _edit_body(self):
        index = self._selected_index()
        if index is None:
            return
        self._pause()
        body = self.sim.bodies[index]
        names = [item.name for i, item in enumerate(self.sim.bodies) if i != index]
        dialog = BodyDialog(self.root, body, names)
        self.root.wait_window(dialog)
        if dialog.result is None:
            return
        updated = dialog.result
        physical_changed = (updated.mass != body.mass
                            or not np.array_equal(updated.position, body.position)
                            or not np.array_equal(updated.velocity, body.velocity)
                            or updated.trail_length != body.trail_length)
        self.auto_bounds = None
        if physical_changed:
            self.sim.update_body(index, updated)
            self._install_edited_system()
        else:
            self.sim.update_display(index, updated)
            self._refresh_bodies()
            self._rebuild_plot()
            self._draw()

    def _remove_body(self):
        index = self._selected_index()
        if index is None:
            return
        body = self.sim.bodies[index]
        if not messagebox.askyesno('删除星体', f'确定删除“{body.name}”吗？',
                                   parent=self.root):
            return
        self._pause()
        self.sim.remove_body(index)
        self.ref_kind = 'inertia'
        self.ref_index = None
        self.auto_bounds = None
        self._install_edited_system()

    def _on_space(self, event):
        if event.widget is self.root or not self._is_text_input(event.widget):
            self._toggle_play()
            return 'break'

    def _on_left(self, event):
        if not self._is_text_input(event.widget):
            self._step_back()
            return 'break'

    def _on_right(self, event):
        if not self._is_text_input(event.widget):
            self._single_step()
            return 'break'

    def _on_reset_key(self, event):
        if not self._is_text_input(event.widget):
            self._reset()
            return 'break'

    @staticmethod
    def _is_text_input(widget):
        return isinstance(widget, (ttk.Entry, ttk.Spinbox, ttk.Combobox, tk.Text))

    def _on_close(self):
        self._pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    GravSimApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
