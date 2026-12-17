# -*- coding: utf-8 -*-
"""dynSysGUI — 动力系统工具箱图形界面。

左绘图、右滚动控制栏：系统族/系统、模型参数、初始条件、绘图方式与计算设置。
连续系统 RK4 积分，离散映射迭代；计算在后台线程，全部 Tk/Matplotlib 更新
只在 UI 线程。摆动动画由预计算关节帧驱动，Transport 控制播放/单步/速度。
"""
import pathlib
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent
                       / 'utils' / 'kits'))
import dynSysCore as core
import dynSysDict as cfg
from uiKit import (HelpButton, InfoBox, PlotPane, ScrollableFrame, Transport,
                   apply_theme, async_call)

ROD_COLOR = '#8c6d46'
BOB_COLOR = '#d62728'
PIVOT_COLOR = '#666666'
PLACEHOLDER_COLOR = '#9aa3ad'


class DynSysApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1360x860')
        root.minsize(1120, 700)
        self.system = core.SYSTEMS[0]
        self.family = self.system.family
        self._mode_key = self.system.default_mode
        self._settings_cache = {}
        self._gen = 0
        self._busy = False
        self._anim_data = None
        self._anim_frame = 0
        self._anim_after = None
        self.playing = False
        self._last_data = None
        self._last_name = ''
        apply_theme(root)
        self._build_ui()
        root.update_idletasks()
        self._load_system(self.system.name)
        root.bind('<space>', self._on_space)
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        root.after(120, self._generate)

    # ------------------------------------------------------------ 布局
    def _build_ui(self):
        right = ttk.Frame(self.root, width=418, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        scroll = ScrollableFrame(right)
        scroll.pack(fill=tk.BOTH, expand=True)
        panel = scroll.frame

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(8.6, 7.2))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.canvas = pane.canvas
        self.ax = None

        text = cfg.TEXT
        box = ttk.LabelFrame(panel, text=text['selection'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(head, text=text['selection_hint']).pack(side=tk.LEFT)
        HelpButton(head, text['window'], title=text['help_title']).pack(
            side=tk.RIGHT)
        form = ttk.Frame(box)
        form.pack(fill=tk.X)
        for row, label in enumerate(text['select_labels']):
            ttk.Label(form, text=label + ':').grid(row=row, column=0,
                                                   sticky='w', pady=2)
        self.cmb_family = ttk.Combobox(form, state='readonly', width=23,
                                       values=list(cfg.FAMILIES))
        self.cmb_family.grid(row=0, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_family.bind('<<ComboboxSelected>>', self._on_family_changed)
        self.cmb_system = ttk.Combobox(form, state='readonly', width=23)
        self.cmb_system.grid(row=1, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_system.bind(
            '<<ComboboxSelected>>',
            lambda _event: self._load_system(self.cmb_system.get()))
        form.columnconfigure(1, weight=1)

        box = ttk.LabelFrame(panel, text=text['parameters'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)

        box = ttk.LabelFrame(panel, text=text['initial'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.ic_frame = ttk.Frame(box)
        self.ic_frame.pack(fill=tk.X)

        box = ttk.LabelFrame(panel, text=text['mode'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        mode_form = ttk.Frame(box)
        mode_form.pack(fill=tk.X)
        ttk.Label(mode_form, text=text['mode_label'] + ':').grid(
            row=0, column=0, sticky='w', pady=2)
        self.cmb_mode = ttk.Combobox(mode_form, state='readonly', width=18)
        self.cmb_mode.grid(row=0, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_mode.bind('<<ComboboxSelected>>', self._on_mode_changed)
        ttk.Label(mode_form, text=text['projection'] + ':').grid(
            row=1, column=0, sticky='w', pady=2)
        self.cmb_proj = ttk.Combobox(mode_form, state='disabled', width=18)
        self.cmb_proj.grid(row=1, column=1, sticky='we', padx=(6, 0), pady=2)
        mode_form.columnconfigure(1, weight=1)

        box = ttk.LabelFrame(panel, text=text['settings'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.settings_frame = ttk.Frame(box)
        self.settings_frame.pack(fill=tk.X)
        self.settings_frame.columnconfigure(1, weight=1)
        self.settings_frame.columnconfigure(3, weight=1)

        buttons = ttk.Frame(panel)
        buttons.pack(fill=tk.X, pady=(0, 6))
        self.btn_apply = ttk.Button(buttons, text=text['apply'],
                                    command=self._generate)
        self.btn_apply.pack(fill=tk.X)
        row = ttk.Frame(buttons)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(row, text=text['save'], command=self._save).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        ttk.Button(row, text=text['restore'],
                   command=self._restore_defaults).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(3, 0))

        self.tr = Transport(
            panel, on_back=lambda: self._anim_step(-1),
            on_play=self._toggle_play, on_fwd=lambda: self._anim_step(1),
            on_reset=self._anim_reset, prog_to=100,
            speed_to=text['speed_max'], speed_default=text['speed_default'],
            speed_label=text['speed_label'], show_from=False, show_to=False)
        self.tr.prog.configure(command=self._on_anim_slide)
        self.tr.enable(False)

        self.info = InfoBox(panel, text['info_title'], wrap=300)
        self.info.pack(fill=tk.X)

    # ------------------------------------------------------------ 系统装载
    def _load_system(self, name):
        self._anim_stop()
        self._gen += 1
        self._busy = False
        self.btn_apply.state(['!disabled'])
        self.system = cfg.SYSTEM_BY_NAME[name]
        self.family = self.system.family
        self.cmb_family.set(self.family)
        names = [s.name for s in cfg.family_systems(self.family)]
        self.cmb_system['values'] = names
        self.cmb_system.set(name)
        self._build_params()
        self._build_ic()
        self.cmb_mode['values'] = list(cfg.mode_labels(self.system))
        self._mode_key = self.system.default_mode
        self.cmb_mode.set(cfg.MODES[self._mode_key])
        labels = [label for label, _mapping in self.system.projections]
        self.cmb_proj['values'] = labels
        if labels:
            self.cmb_proj.current(0)
        self._settings_cache = {mode: cfg.default_settings(self.system, mode)
                                for mode in self.system.modes}
        self._build_settings()
        self._sync_mode_widgets()
        self._last_data = None
        self._placeholder()
        self.info.set(cfg.TEXT['empty'])

    def _build_params(self):
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self.param_vars = {}
        for row, spec in enumerate(self.system.params):
            ttk.Label(self.param_frame, text=spec.label + ':').grid(
                row=row, column=0, sticky='w', pady=2)
            var = tk.StringVar(value=f'{spec.default:g}')
            spin = ttk.Spinbox(self.param_frame, from_=spec.minimum,
                               to=spec.maximum, increment=spec.step,
                               width=10, textvariable=var)
            spin.grid(row=row, column=1, sticky='e', padx=(6, 0), pady=2)
            spin.bind('<Return>', lambda e: self._generate())
            self.param_vars[spec.key] = var
            self.param_frame.columnconfigure(1, weight=1)

    def _build_ic(self):
        for widget in self.ic_frame.winfo_children():
            widget.destroy()
        self.ic_vars = []
        for index, (label, value) in enumerate(
                zip(self.system.state_labels, self.system.ic)):
            row, col = divmod(index, 2)
            ttk.Label(self.ic_frame, text=f'{label}(0):').grid(
                row=row, column=col * 2, sticky='e', pady=2)
            var = tk.StringVar(value=f'{value:g}')
            entry = ttk.Entry(self.ic_frame, textvariable=var, width=8)
            entry.grid(row=row, column=col * 2 + 1, sticky='w',
                       padx=(4, 10), pady=2)
            entry.bind('<Return>', lambda e: self._generate())
            self.ic_vars.append((label, var))
            self.ic_frame.columnconfigure(col * 2 + 1, weight=1)

    def _build_settings(self):
        for widget in self.settings_frame.winfo_children():
            widget.destroy()
        self.setting_vars = {}
        fields = cfg.settings_fields(self.system, self._mode_key)
        cache = self._settings_cache.get(self._mode_key, {})
        for index, (key, label) in enumerate(fields):
            row, col = divmod(index, 2)
            base = col * 2
            ttk.Label(self.settings_frame, text=label + ':').grid(
                row=row, column=base, sticky='e', pady=2)
            var = tk.StringVar(value=cache.get(key, ''))
            entry = ttk.Entry(self.settings_frame, textvariable=var, width=7)
            entry.grid(row=row, column=base + 1, sticky='w',
                       padx=(4, 8), pady=2)
            entry.bind('<Return>', lambda e: self._generate())
            self.setting_vars[key] = var

    def _capture_settings(self):
        self._settings_cache[self._mode_key] = {
            key: var.get() for key, var in self.setting_vars.items()}

    def _sync_mode_widgets(self):
        if self._mode_key == 'animation':
            if not self.tr.winfo_manager():
                self.tr.pack(fill=tk.X, pady=(0, 6), before=self.info)
        elif self.tr.winfo_manager():
            self.tr.pack_forget()
        if self._mode_key == 'phase' and len(self.system.projections) > 1:
            self.cmb_proj.state(['!disabled', 'readonly'])
        else:
            self.cmb_proj.state(['disabled'])

    def _on_family_changed(self, _event=None):
        family = self.cmb_family.get()
        names = [s.name for s in cfg.family_systems(family)]
        self.cmb_system['values'] = names
        self.cmb_system.current(0)
        self._load_system(names[0])

    def _on_mode_changed(self, _event=None):
        self._anim_stop()
        self._capture_settings()
        self._mode_key = cfg.mode_key(self.system, self.cmb_mode.get())
        self._build_settings()
        self._sync_mode_widgets()
        self._last_data = None
        self._placeholder()
        self.info.set(cfg.TEXT['empty'])

    def _restore_defaults(self):
        self._anim_stop()
        for spec in self.system.params:
            self.param_vars[spec.key].set(f'{spec.default:g}')
        for (label, var), value in zip(self.ic_vars, self.system.ic):
            var.set(f'{value:g}')
        self._mode_key = self.system.default_mode
        self.cmb_mode.set(cfg.MODES[self._mode_key])
        self._settings_cache = {mode: cfg.default_settings(self.system, mode)
                                for mode in self.system.modes}
        self._build_settings()
        self._sync_mode_widgets()
        if self.system.projections:
            self.cmb_proj.current(0)
        self._last_data = None
        self._placeholder()
        self.info.set(cfg.TEXT['empty'])

    # ------------------------------------------------------------ 输入
    def _read_number(self, var, label, integer=False):
        try:
            value = float(var.get())
        except ValueError as exc:
            raise ValueError(
                cfg.TEXT['errors']['number'].format(label=label)) from exc
        if not np.isfinite(value):
            raise ValueError(cfg.TEXT['errors']['finite'].format(label=label))
        if integer:
            if value != int(value):
                raise ValueError(
                    cfg.TEXT['errors']['integer'].format(label=label))
            return int(value)
        return value

    def _collect(self):
        params = {}
        for spec in self.system.params:
            params[spec.key] = self._read_number(
                self.param_vars[spec.key], spec.label)
        ic = tuple(self._read_number(var, label)
                   for label, var in self.ic_vars)
        settings = {}
        fields = dict(cfg.settings_fields(self.system, self._mode_key))
        integer_keys = {'n', 'transient', 'sweep_count', 'keep', 'max_frames'}
        for key, var in self.setting_vars.items():
            settings[key] = self._read_number(
                var, fields.get(key, key), integer=key in integer_keys)
        if self._mode_key == 'phase':
            settings['projection'] = max(0, self.cmb_proj.current())
        return dict(params=params, ic=ic, mode=self._mode_key,
                    settings=settings)

    # ------------------------------------------------------------ 计算
    def _generate(self):
        if self._busy:
            return
        try:
            spec = self._collect()
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'], str(exc),
                                 parent=self.root)
            return
        self._anim_stop()
        self._capture_settings()
        self._busy = True
        self._gen += 1
        token = self._gen
        self.btn_apply.state(['disabled'])
        self.info.set(cfg.TEXT['busy'])
        system = self.system
        self._last_name = f'{system.name} · {cfg.MODES[spec["mode"]]}'

        def work():
            return core.compute(system, spec['params'], spec['ic'],
                                spec['mode'], spec['settings'])

        def done(data):
            if token != self._gen:
                return
            self._busy = False
            self.btn_apply.state(['!disabled'])
            try:
                self._render(data)
            except Exception as exc:  # noqa: BLE001 - 渲染失败必须恢复界面
                self.info.set(cfg.TEXT['empty'])
                messagebox.showerror(
                    cfg.TEXT['errors']['compute_title'],
                    cfg.TEXT['errors']['display'].format(error=exc),
                    parent=self.root)
                return
            self._last_data = data
            lines = '\n'.join(data['readout'])
            self.info.set(cfg.TEXT['status'].format(
                name=self._last_name.split(' · ')[0],
                mode=cfg.MODES[data['mode']], lines=lines))

        def failed(exc):
            if token != self._gen:
                return
            self._busy = False
            self.btn_apply.state(['!disabled'])
            self.info.set(cfg.TEXT['empty'])
            messagebox.showerror(cfg.TEXT['errors']['compute_title'],
                                 str(exc), parent=self.root)

        async_call(self.root, work, done, failed)

    # ------------------------------------------------------------ 绘图
    def _placeholder(self):
        self.fig.clear()
        ax = self.fig.add_subplot()
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.text(0.5, 0.5, '选择系统与绘图方式\n点击「生成」查看结果',
                ha='center', va='center', transform=ax.transAxes,
                fontsize=12, color=PLACEHOLDER_COLOR)
        self.ax = ax
        self.canvas.draw_idle()

    def _render(self, data):
        self._anim_stop()
        if data['kind'] == 'animation':
            self._start_animation(data)
            return
        self.fig.clear()
        axes = data['axes']
        if axes == 3:
            ax = self.fig.add_subplot(projection='3d')
        else:
            ax = self.fig.add_subplot()
        self.ax = ax
        if data.get('yscale') == 'log':
            ax.set_yscale('log')
        for item in data['series']:
            style = item['style']
            if style == 'dots':
                ax.plot(item['x'], item['y'], '.', ms=3, alpha=0.75,
                        label=item['label'])
            elif style == 'dots3d':
                ax.scatter(item['x'], item['y'], item['z'], c=item['c'],
                           cmap='viridis', s=4, label=item['label'])
            elif style == 'ref':
                ax.plot(item['x'], item['y'], '--', color='#9aa3ad',
                        lw=1.1, label=item['label'])
            else:
                ax.plot(item['x'], item['y'], lw=1.4, label=item['label'])
        ax.set_title(data['title'], fontsize=11)
        if data['xlabel']:
            ax.set_xlabel(data['xlabel'])
        if data['ylabel']:
            ax.set_ylabel(data['ylabel'])
        if axes == 3 and data['zlabel']:
            ax.set_zlabel(data['zlabel'])
        if data.get('legend') and any(item['label']
                                      for item in data['series']):
            ax.legend(fontsize=8, loc='best')
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 动画
    def _start_animation(self, data):
        self.fig.clear()
        ax = self.fig.add_subplot()
        ax.set_aspect('equal', adjustable='box')
        reach = float(data['reach'])
        margin = reach * 1.08
        ax.set_xlim(-margin, margin)
        ax.set_ylim(-margin, margin)
        ax.set_xlabel('x / m')
        ax.set_ylabel('y / m')
        ax.set_title(data['title'], fontsize=11)
        ax.grid(True)
        pivot = np.asarray(data['joints'])[0, 0]
        ax.plot([pivot[0]], [pivot[1]], 'o', color=PIVOT_COLOR, ms=5,
                zorder=1)
        self._rod_lines = [ax.plot([], [], '-', color=ROD_COLOR, lw=3,
                                   solid_capstyle='round', zorder=2)[0]
                           for _rod in data['rods']]
        self._bob_points, = ax.plot([], [], 'o', color=BOB_COLOR, ms=10,
                                    zorder=4)
        self._trail_line, = ax.plot([], [], '-', color=BOB_COLOR, lw=1.2,
                                    alpha=0.45, zorder=3)
        self._time_text = ax.text(0.02, 0.96, '', transform=ax.transAxes,
                                  va='top', fontsize=9)
        self._anim_data = data
        self._anim_frame = 0
        frames = data['joints'].shape[0]
        self.tr.set_range(0, max(1, frames - 1))
        self.tr.set_progress(0)
        self.tr.enable(True)
        self._paint_anim(0)
        self.playing = True
        self.tr.set_playing(True)
        self._anim_tick()

    def _paint_anim(self, frame):
        data = self._anim_data
        frames = data['joints']
        joints = frames[frame]
        for rod, (first, second) in zip(self._rod_lines, data['rods']):
            rod.set_data([joints[first, 0], joints[second, 0]],
                         [joints[first, 1], joints[second, 1]])
        bobs = joints[1:, :]
        self._bob_points.set_data(bobs[:, 0], bobs[:, 1])
        trail_index = data['trail_joint']
        self._trail_line.set_data(frames[:frame + 1, trail_index, 0],
                                  frames[:frame + 1, trail_index, 1])
        self._time_text.set_text(f't = {data["t"][frame]:.2f} s')
        self.canvas.draw_idle()

    def _anim_tick(self):
        self._anim_after = None
        if not self.playing or self._anim_data is None:
            return
        frames = self._anim_data['joints'].shape[0]
        speed = max(1, int(self.tr.speed.get()))
        self._anim_set_frame((self._anim_frame + 1) % frames)
        try:
            self._anim_after = self.root.after(
                max(10, round(1000 / speed)), self._anim_tick)
        except tk.TclError:
            self._anim_after = None

    def _anim_set_frame(self, frame):
        if self._anim_data is None:
            return
        frames = self._anim_data['joints'].shape[0]
        self._anim_frame = int(frame) % frames
        self._paint_anim(self._anim_frame)
        self.tr.set_progress(self._anim_frame)

    def _anim_pause(self):
        self.playing = False
        self.tr.set_playing(False)
        if self._anim_after is not None:
            try:
                self.root.after_cancel(self._anim_after)
            except tk.TclError:
                pass
            self._anim_after = None

    def _anim_stop(self):
        self._anim_pause()
        self._anim_data = None
        if getattr(self, 'tr', None) is not None:
            self.tr.enable(False)

    def _toggle_play(self, _event=None):
        if self._anim_data is None:
            return
        if self.playing:
            self._anim_pause()
        else:
            self.playing = True
            self.tr.set_playing(True)
            self._anim_tick()

    def _anim_step(self, delta):
        if self._anim_data is None:
            return
        self._anim_pause()
        self._anim_set_frame(self._anim_frame + delta)

    def _anim_reset(self):
        if self._anim_data is None:
            return
        self._anim_pause()
        self._anim_set_frame(0)

    def _on_anim_slide(self, value):
        if self._anim_data is None:
            return
        frame = int(round(float(value)))
        if frame == self._anim_frame:
            return
        self._anim_pause()
        self._anim_set_frame(frame)

    def _on_space(self, _event=None):
        widget = self.root.focus_get()
        if isinstance(widget, (tk.Entry, ttk.Entry, ttk.Spinbox,
                               ttk.Combobox)):
            return None
        self._toggle_play()
        return 'break'

    # ------------------------------------------------------------ 保存/关闭
    def _save(self):
        if self._last_data is None:
            messagebox.showinfo(cfg.TEXT['saved_title'], '请先生成图像',
                                parent=self.root)
            return
        filename = f'{self.system.key}_{self._last_data["mode"]}.png'
        path = filedialog.asksaveasfilename(
            parent=self.root, title=cfg.TEXT['saved_title'],
            defaultextension='.png', initialfile=filename,
            filetypes=[('PNG 图像', '*.png'), ('PDF 文档', '*.pdf'),
                       ('SVG 矢量图', '*.svg')])
        if not path:
            return
        try:
            self.fig.savefig(path, dpi=150, bbox_inches='tight')
        except (OSError, ValueError, tk.TclError) as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'],
                                 cfg.TEXT['errors']['save'].format(error=exc),
                                 parent=self.root)
            return
        self.info.set(cfg.TEXT['saved'].format(path=path))

    def _on_close(self):
        self._gen += 1
        self._anim_stop()
        self.root.destroy()


def main():
    root = tk.Tk()
    DynSysApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
