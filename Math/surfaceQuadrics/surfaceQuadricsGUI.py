# -*- coding: utf-8 -*-
"""surfaceQuadricsGUI — 二次曲面截面/母线生成演示（Tk + Matplotlib）。

运行：python surfaceQuadricsGUI.py
数学核心：surfaceQuadricsCore.py（仅 NumPy，不依赖 GUI）
预设与文案：surfaceQuadricsDict.py（不依赖 GUI）
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import surfaceQuadricsCore as sq
import surfaceQuadricsDict as cfg
from uiKit import (PlotPane, Transport, InfoBox, StepThread, async_call,
                   HelpButton, ParamRow, apply_theme)

from matplotlib.lines import Line2D
from matplotlib.patches import Patch


FULL_COLOR = '#c9d8e8'
MESH_COLOR = '#2878b5'
SECTION_COLOR = '#ef8a17'
GENERATOR_COLOR = '#238b45'
POINT_COLOR = '#d62728'
ANIMATION_STEPS = 240


class SurfaceQuadricsApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1360x860')
        root.minsize(1160, 720)
        apply_theme(root)
        self.preset = cfg.PRESET_BY_KEY['sphere']
        self.spec = None
        self.params = cfg.default_params(self.preset)
        self.k = cfg.TEXT['k_default']
        self.progress = 0.0
        self.playing = False
        self.frame = None
        self._run_progress = 0.0
        self._seek_gen = 0
        self._k_after = None
        self._last_bounds = (-2.0, 2.0, -2.0, 2.0, -2.0, 2.0)
        self._manual_bounds = self._last_bounds
        self._build_ui()
        # 3D Axes 只在初始化时创建一次；后续每帧仅 clear/重建 artist。
        self.ax = self.fig.add_subplot(111, projection='3d')
        self.ax.view_init(elev=25, azim=-58)
        self.ax.set_box_aspect((1.0, 1.0, 1.0))
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0/self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            on_busy=self.tr.set_busy)
        root.update_idletasks()
        self._load_preset('sphere')
        root.bind('<space>', self._toggle_play)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _build_ui(self):
        right = ttk.Frame(self.root, width=372, padding=(8, 8, 9, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        panel = ttk.Frame(right)
        panel.pack(fill=tk.BOTH, expand=True)

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(9.4, 7.5))
        pane.pack(fill=tk.BOTH, expand=True)
        # 单 Axes 的 3D 图无需约束布局，避免初始化塌缩警告及逐帧布局开销。
        pane.fig.set_layout_engine('none')
        self.fig, self.canvas = pane.fig, pane.canvas

        text = cfg.TEXT
        defaults = text['display_defaults']
        box = ttk.LabelFrame(panel, text=text['selection'], padding=8)
        box.pack(fill=tk.X, pady=(0, 5))
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        self.cmb_family = ttk.Combobox(row, state='readonly', width=12,
                                      values=list(cfg.FAMILIES))
        self.cmb_family.pack(side=tk.LEFT)
        self.cmb_family.bind('<<ComboboxSelected>>', self._on_family_changed)
        self.cmb_surface = ttk.Combobox(row, state='readonly', width=23)
        self.cmb_surface.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))
        self.cmb_surface.bind('<<ComboboxSelected>>',
                              lambda e: self._load_preset(
                                  cfg.PRESET_BY_KEY[self.cmb_surface.get()].key))
        HelpButton(box, text['help'], title=text['help_title']).pack(anchor='e', pady=(3, 0))

        box = ttk.LabelFrame(panel, text=text['parameters'], padding=8)
        box.pack(fill=tk.X, pady=(0, 5))
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text=text['samples']).pack(side=tk.LEFT)
        self.var_samples = tk.StringVar(value=text['samples_default'])
        ttk.Spinbox(row, from_=2, to=301, width=5,
                    textvariable=self.var_samples).pack(side=tk.LEFT, padx=(3, 0))
        ttk.Button(row, text=text['apply'], command=lambda: self._apply(True)).pack(
            side=tk.RIGHT)

        self.family_box = ttk.LabelFrame(panel, text=text['family'], padding=8)
        self.k_row = ParamRow(self.family_box, text['k_label'], sq.K_MIN, sq.K_MAX,
                              text['k_default'], text['k_step'], self._on_k_slide)
        preset_row = ttk.Frame(self.family_box)
        preset_row.pack(fill=tk.X, pady=(3, 0))
        for label, value in text['k_presets']:
            ttk.Button(preset_row, text=label, width=8,
                       command=lambda v=value: self._set_k(v)).pack(
                           side=tk.LEFT, expand=True, padx=(0, 3))
        ttk.Label(self.family_box, text=text['forbidden'],
                  foreground='#666666').pack(anchor='w', pady=(3, 0))

        box = self.display_box = ttk.LabelFrame(panel, text=text['display'], padding=8)
        box.pack(fill=tk.X, pady=(0, 5))
        self.var_full = tk.BooleanVar(value=defaults['full'])
        self.var_construct = tk.BooleanVar(value=defaults['construct'])
        self.var_solid = tk.BooleanVar(value=defaults['solid'])
        self.var_auto = tk.BooleanVar(value=defaults['auto'])
        checks = ttk.Frame(box)
        checks.pack(fill=tk.X)
        variables = {'full': self.var_full, 'construct': self.var_construct,
                     'solid': self.var_solid}
        for col, (label, key) in enumerate(text['display_options']):
            ttk.Checkbutton(checks, text=label, variable=variables[key],
                            command=self._display_changed).grid(
                                row=0, column=col, sticky='w')
        ttk.Checkbutton(box, text=text['auto'], variable=self.var_auto,
                        command=self._auto_changed).pack(anchor='w', pady=(3, 0))
        grid = ttk.Frame(box)
        grid.pack(fill=tk.X, pady=(2, 0))
        self.bounds_vars = {}
        for i, key in enumerate(('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax')):
            r, c = divmod(i, 2)
            ttk.Label(grid, text=key + ':').grid(row=r, column=c*3, sticky='e')
            var = tk.StringVar()
            entry = ttk.Entry(grid, textvariable=var, width=7)
            entry.grid(row=r, column=c*3+1, sticky='ew', padx=(2, 4))
            entry.bind('<Return>', lambda e: self._manual_changed())
            self.bounds_vars[key] = var
            grid.columnconfigure(c*3+1, weight=1)
        ttk.Button(box, text=text['restore_auto'], command=self._restore_auto).pack(
            fill=tk.X, pady=(3, 0))

        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward,
                            on_reset=self.reset, prog_to=text['progress_steps'],
                            speed_to=text['speed_max'],
                            speed_default=text['speed_default'])
        self.tr.pack(fill=tk.X, pady=(0, 5))
        self.tr.prog.configure(command=self._on_slide)
        self.info = InfoBox(panel, text['info_title'], wrap=330)
        self.info.pack(fill=tk.X)

    def _load_preset(self, key):
        self.pause()
        if self._k_after is not None:
            self.root.after_cancel(self._k_after)
            self._k_after = None
        self._seek_gen += 1
        self.preset = cfg.PRESET_BY_KEY[key]
        self.params = cfg.default_params(self.preset)
        self.k = cfg.TEXT['k_default']
        self.cmb_family.set(self.preset.family)
        names = [p.key for p in cfg.PRESETS if p.family == self.preset.family]
        self.cmb_surface['values'] = names
        self.cmb_surface.set(key)
        for child in self.param_frame.winfo_children():
            child.destroy()
        self.param_vars = {}
        for row, spec in enumerate(self.preset.params):
            ttk.Label(self.param_frame, text=spec.label + ':').grid(
                row=row, column=0, sticky='w', pady=1)
            var = tk.StringVar(value=f'{spec.default:g}')
            entry = ttk.Entry(self.param_frame, textvariable=var, width=13)
            entry.grid(row=row, column=1, sticky='e', padx=(5, 0), pady=1)
            entry.bind('<Return>', lambda e: self._apply(True))
            self.param_vars[spec.key] = var
            self.param_frame.columnconfigure(1, weight=1)
        if self.preset.engine == 'family':
            self.family_box.pack(fill=tk.X, pady=(0, 5), before=self.display_box)
            self.k_row.set(self.k)
        else:
            self.family_box.pack_forget()
        self.var_auto.set(True)
        self.progress = 0.0
        self.tr.set_progress(0)
        self._apply(True, initial=True)

    def _on_family_changed(self, _event=None):
        key = next(p.key for p in cfg.PRESETS if p.family == self.cmb_family.get())
        self._load_preset(key)

    @staticmethod
    def _read_float(var, label):
        try:
            value = float(var.get())
        except ValueError as exc:
            raise ValueError(f'{label} 不是合法数字') from exc
        if not np.isfinite(value):
            raise ValueError(f'{label} 必须是有限数值')
        return value

    def _collect(self):
        params = {key: self._read_float(var, key)
                  for key, var in self.param_vars.items()}
        raw = self.var_samples.get()
        try:
            samples = int(raw)
        except ValueError as exc:
            raise ValueError(cfg.TEXT['errors']['samples']) from exc
        if not 2 <= samples <= 301:
            raise ValueError(cfg.TEXT['errors']['samples'])
        k = self.k_row.value() if self.preset.engine == 'family' else None
        sq.validate_params(self.preset, params, k)
        return params, samples, k

    def _apply(self, reset=True, initial=False):
        try:
            params, samples, k = self._collect()
        except ValueError as exc:
            if not initial:
                messagebox.showerror(cfg.TEXT['errors']['title'], str(exc), parent=self.root)
            return
        self.pause()
        self._seek_gen += 1
        self.params, self.samples, self.k = params, samples, k
        self.spec = dict(preset=self.preset, params=dict(params),
                         samples=samples, k=k)
        if reset:
            self.progress = 0.0
            self.tr.set_progress(0)
        self._request_frame()

    def _set_k(self, value):
        self.k_row.set(float(value))
        self._apply(reset=False)

    def _on_k_slide(self):
        self.pause()
        if self._k_after is not None:
            self.root.after_cancel(self._k_after)
        # 拖动时短暂防抖；每次计算仍是独立后台任务，不阻塞 UI。
        self._k_after = self.root.after(70, lambda: self._apply(reset=False))

    @staticmethod
    def _compute(spec, progress):
        try:
            return sq.make_frame(spec['preset'], dict(spec['params']), progress,
                                 samples=spec['samples'], k=spec['k'])
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def _request_frame(self):
        if self.spec is None:
            return
        self._seek_gen += 1
        gen, spec, progress = self._seek_gen, self.spec, self.progress
        self.tr.set_busy(True)
        async_call(self.root, lambda: self._compute(spec, progress),
                   lambda result: self._seek_done(gen, result))

    def _seek_done(self, gen, result):
        if gen != self._seek_gen:
            return
        self.tr.set_busy(False)
        if isinstance(result, dict) and 'error' in result:
            self.info.set(cfg.TEXT['compute_failed'].format(error=result['error']))
            return
        self.frame = result
        self._paint(result)

    def _display_changed(self):
        self.pause()
        if self.frame is not None:
            self._paint(self.frame)

    def _auto_changed(self):
        if self.var_auto.get():
            self._restore_auto()
            return
        self._fill_bounds(self._last_bounds)
        self._manual_changed()

    def _fill_bounds(self, bounds):
        for key, value in zip(('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax'), bounds):
            self.bounds_vars[key].set(f'{value:.6g}')

    def _read_bounds(self):
        values = tuple(self._read_float(self.bounds_vars[key], key)
                       for key in ('xmin', 'xmax', 'ymin', 'ymax', 'zmin', 'zmax'))
        if any(values[i] >= values[i+1] for i in (0, 2, 4)):
            raise ValueError(cfg.TEXT['errors']['bounds_order'])
        return values

    def _manual_changed(self):
        self.pause()
        try:
            self._read_bounds()
        except ValueError as exc:
            self.info.set(cfg.TEXT['bounds_failed'].format(error=exc))
            return
        self._manual_bounds = self._read_bounds()
        if self.frame is not None:
            self._paint(self.frame)

    def _restore_auto(self):
        self.var_auto.set(True)
        if self.frame is not None:
            self._paint(self.frame)

    def _draw_mesh(self, mesh, full=False):
        if full:
            if self.var_solid.get():
                self.ax.plot_surface(mesh.x, mesh.y, mesh.z, color=FULL_COLOR,
                                     alpha=0.13, linewidth=0, shade=False,
                                     antialiased=False, zorder=1)
            else:
                self.ax.plot_surface(mesh.x, mesh.y, mesh.z, color=FULL_COLOR,
                                     alpha=0.38, linewidth=0.35,
                                     rstride=3, cstride=3, shade=False, zorder=1)
            return
        if self.var_solid.get():
            self.ax.plot_surface(mesh.x, mesh.y, mesh.z, color=MESH_COLOR,
                                 alpha=0.60, linewidth=0, shade=True,
                                 antialiased=False, zorder=2)
        else:
            self.ax.plot_surface(mesh.x, mesh.y, mesh.z, color=MESH_COLOR,
                                 alpha=0.82, linewidth=0.55,
                                 rstride=1, cstride=2, shade=False, zorder=2)

    def _paint(self, frame):
        ax = self.ax
        ax.clear()
        ax.set_facecolor('#f7f9fc')
        ax.grid(True, alpha=0.24)
        if self.var_full.get():
            for mesh in frame.full_meshes:
                self._draw_mesh(mesh, full=True)
        for mesh in frame.meshes:
            self._draw_mesh(mesh)
        if self.var_construct.get():
            for layer in frame.layers:
                ax.plot(layer.x, layer.y, layer.z, color=layer.color,
                        ls=layer.linestyle, lw=layer.linewidth, zorder=4)
        ax.scatter(*frame.point, color=POINT_COLOR, s=38, depthshade=False, zorder=6)
        ax.text(*frame.point, '  P', color=POINT_COLOR, fontsize=9, zorder=7)
        ax.set_xlabel('x', fontsize=9)
        ax.set_ylabel('y', fontsize=9)
        ax.set_zlabel('z', fontsize=9)
        ax.set_title(frame.name + '\n' + frame.equation, fontsize=11, pad=8)
        bounds = frame.bounds if self.var_auto.get() else self._manual_bounds
        self._last_bounds = frame.bounds
        ax.set_xlim(bounds[0], bounds[1])
        ax.set_ylim(bounds[2], bounds[3])
        ax.set_zlim(bounds[4], bounds[5])
        ax.set_box_aspect((1.0, 1.0, 1.0))
        if self.var_auto.get():
            self._fill_bounds(frame.bounds)
        labels = cfg.TEXT['legend']
        handles = [Patch(facecolor=MESH_COLOR, alpha=0.6, label=labels[0]),
                   Patch(facecolor=FULL_COLOR, alpha=0.35, label=labels[1]),
                   Line2D([0], [0], color=SECTION_COLOR, lw=1.8, label=labels[2]),
                   Line2D([0], [0], color=GENERATOR_COLOR, lw=1.6, ls='--',
                          label=labels[3]),
                   Line2D([0], [0], marker='o', color='none', markerfacecolor=POINT_COLOR,
                          markersize=6, label=labels[4])]
        ax.legend(handles=handles, loc='upper left', ncol=2, fontsize=7,
                  frameon=True, framealpha=0.88)
        self.info.set(cfg.TEXT['status'].format(
            progress=frame.progress, name=frame.name,
            readout=frame.readout, domain=frame.parameter_domain))
        self.canvas.draw_idle()

    def start(self, reverse=False):
        if self.playing or self.spec is None:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.progress <= 0.0:
            self.progress = 1.0
            self.tr.set_progress(cfg.TEXT['progress_steps'])
        elif not reverse and self.progress >= 1.0:
            self.progress = 0.0
            self.tr.set_progress(0)
        self._seek_gen += 1
        self._run_progress = self.progress
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        if ((self._direction > 0 and self._run_progress >= 1.0) or
                (self._direction < 0 and self._run_progress <= 0.0)):
            return None
        self._run_progress = min(1.0, max(
            0.0, self._run_progress + self._direction / ANIMATION_STEPS))
        return self._compute(self.spec, self._run_progress)

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        if isinstance(result, dict) and 'error' in result:
            self.pause()
            self.info.set(cfg.TEXT['compute_failed'].format(error=result['error']))
            return
        self.progress = result.progress
        self.tr.set_progress(1000*self.progress)
        self.frame = result
        self._paint(result)
        if self.progress >= 1.0 or self.progress <= 0.0:
            self.pause()

    def _advance(self, delta):
        self.pause()
        value = min(1.0, max(0.0, self.progress + delta))
        if value != self.progress:
            self.progress = value
            self.tr.set_progress(1000*value)
            self._request_frame()

    def step_forward(self):
        self._advance(1.0/ANIMATION_STEPS)

    def step_backward(self):
        self._advance(-1.0/ANIMATION_STEPS)

    def reset(self):
        self.pause()
        self.progress = 0.0
        self.tr.set_progress(0)
        self._request_frame()

    def _on_slide(self, value):
        q = float(value)/1000.0
        if abs(q-self.progress) > 1e-12:
            self.pause()
            self.progress = q
            self._request_frame()

    def _toggle_play(self, _event=None):
        self.pause() if self.playing else self.start()

    def _toggle_play_reverse(self, _event=None):
        self.pause() if self.playing else self.start(reverse=True)

    def _on_close(self):
        self.pause()
        if self._k_after is not None:
            try:
                self.root.after_cancel(self._k_after)
            except tk.TclError:
                pass
        self.root.destroy()


def main():
    root = tk.Tk()
    SurfaceQuadricsApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
