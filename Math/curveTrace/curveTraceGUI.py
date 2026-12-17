# -*- coding: utf-8 -*-
"""curveTraceGUI — 参数曲线逐点生成与几何构造演示界面。"""
import math
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
import curveTraceCore as ct
import curveTraceDict as cfg
from uiKit import (Transport, PlotPane, InfoBox, StepThread, async_call,
                   HelpButton, apply_theme)

LINE_COLOR = '#1f77b4'
FULL_COLOR = '#c7d2e3'
POINT_COLOR = '#d62728'
ANIMATION_STEPS = cfg.TEXT['animation_steps']


class CurveTraceApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1280x800')
        root.minsize(1080, 680)
        self.preset = cfg.PRESETS[0]
        self.family = self.preset.family
        self.progress = 0.0
        self.playing = False
        self.spec = None
        self._seek_gen = 0
        self._run_progress = 0.0
        self._projection = None
        self._last_bounds = (-1.0, 1.0, -1.0, 1.0)
        apply_theme(root)
        self._build_ui()
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0 / self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            on_busy=self.tr.set_busy)
        root.update_idletasks()
        self._load_preset(self.preset.name)
        root.bind('<space>', self._toggle_play)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _build_ui(self):
        right = ttk.Frame(self.root, width=344, padding=(8, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        panel = self.panel = ttk.Frame(right)
        panel.pack(fill=tk.BOTH, expand=True)

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(8.2, 7.0))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig = pane.fig
        self.fig.set_layout_engine('none')
        self.canvas = pane.canvas
        self.ax = None

        text = cfg.TEXT
        defaults = text['display_defaults']
        box = ttk.LabelFrame(panel, text=text['selection'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(head, text=text['selection_hint']).pack(side=tk.LEFT)
        HelpButton(head, text['window'],
                   title=text['help_title']).pack(side=tk.RIGHT)
        form = ttk.Frame(box)
        form.pack(fill=tk.X)
        for row, label in enumerate(text['select_labels']):
            ttk.Label(form, text=label + ':').grid(row=row, column=0, sticky='w', pady=2)
        self.cmb_family = ttk.Combobox(form, state='readonly', width=23,
                                       values=list(cfg.FAMILIES))
        self.cmb_family.grid(row=0, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_family.bind('<<ComboboxSelected>>', self._on_family_changed)
        self.cmb_preset = ttk.Combobox(form, state='readonly', width=23)
        self.cmb_preset.grid(row=1, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_preset.bind('<<ComboboxSelected>>',
                             lambda e: self._load_preset(self.cmb_preset.get()))
        form.columnconfigure(1, weight=1)

        box = ttk.LabelFrame(panel, text=text['parameters'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.param_frame = ttk.Frame(box)
        self.param_frame.pack(fill=tk.X)
        ttk.Button(box, text=text['apply'], command=self._apply).pack(
            fill=tk.X, pady=(5, 0))

        box = ttk.LabelFrame(panel, text=text['generation'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.domain_vars = {}
        domain_form = ttk.Frame(box)
        domain_form.pack(fill=tk.X)
        for row, (key, label) in enumerate(text['domain_rows']):
            ttk.Label(domain_form, text=label + ':').grid(row=row, column=0, sticky='w', pady=2)
            var = tk.StringVar()
            entry = ttk.Entry(domain_form, textvariable=var, width=16)
            entry.grid(row=row, column=1, sticky='e', padx=(6, 0), pady=2)
            entry.bind('<Return>', lambda e: self._apply())
            self.domain_vars[key] = var
        domain_form.columnconfigure(1, weight=1)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(row, text=text['domain_label']).pack(side=tk.LEFT)
        HelpButton(row, text['settings'],
                   title=text['settings_title']).pack(side=tk.RIGHT)

        box = ttk.LabelFrame(panel, text=text['display'], padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self.var_full = tk.BooleanVar(value=defaults['full'])
        self.var_construct = tk.BooleanVar(value=defaults['construct'])
        self.var_envelope = tk.BooleanVar(value=defaults['envelope'])
        self.var_auto = tk.BooleanVar(value=defaults['auto'])
        ttk.Checkbutton(box, text=text['full'], variable=self.var_full,
                        command=self._display_changed).pack(anchor='w')
        ttk.Checkbutton(box, text=text['construct'], variable=self.var_construct,
                        command=self._display_changed).pack(anchor='w')
        self.chk_envelope = ttk.Checkbutton(
            box, text=text['envelope'], variable=self.var_envelope,
            command=self._display_changed)
        self.chk_envelope.pack(anchor='w')
        ttk.Checkbutton(box, text=text['auto'], variable=self.var_auto,
                        command=self._auto_changed).pack(anchor='w')
        self.bounds_vars = {}
        grid = ttk.Frame(box)
        grid.pack(fill=tk.X, pady=(4, 0))
        for i, key in enumerate(('xlo', 'xhi', 'ylo', 'yhi')):
            r, c = divmod(i, 2)
            ttk.Label(grid, text=key + ':').grid(row=r, column=c * 2, sticky='e')
            var = tk.StringVar()
            entry = ttk.Entry(grid, textvariable=var, width=9)
            entry.grid(row=r, column=c * 2 + 1, sticky='ew', padx=(3, 5))
            entry.bind('<Return>', lambda e: self._request_frame())
            self.bounds_vars[key] = var
            grid.columnconfigure(c * 2 + 1, weight=1)
        ttk.Button(box, text=text['restore_auto'], command=self._restore_auto).pack(
            fill=tk.X, pady=(4, 0))

        self.tr = Transport(panel, on_back=self.step_backward,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self.step_forward, on_reset=self.reset,
                            prog_to=cfg.TEXT['progress_steps'],
                            speed_to=cfg.TEXT['speed_max'],
                            speed_default=cfg.TEXT['speed_default'],
                            speed_label=cfg.TEXT['speed_label'])
        self.tr.pack(fill=tk.X, pady=(0, 6))
        self.tr.prog.configure(command=self._on_slide)
        self.info = InfoBox(panel, cfg.TEXT['info_title'], wrap=300)
        self.info.pack(fill=tk.X)

    def _on_family_changed(self, _event=None):
        self.family = self.cmb_family.get()
        names = [p.name for p in cfg.PRESETS if p.family == self.family]
        self.cmb_preset['values'] = names
        self.cmb_preset.current(0)
        self._load_preset(names[0])

    def _load_preset(self, name):
        self.pause()
        self.preset = cfg.PRESET_BY_NAME[name]
        self.family = self.preset.family
        self.cmb_family.set(self.family)
        names = [p.name for p in cfg.PRESETS if p.family == self.family]
        self.cmb_preset['values'] = names
        self.cmb_preset.set(name)
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self.param_vars = {}
        for row, spec in enumerate(self.preset.params):
            ttk.Label(self.param_frame, text=spec.label + ':').grid(
                row=row, column=0, sticky='w', pady=2)
            var = tk.StringVar(value=f'{spec.default:g}')
            entry = ttk.Entry(self.param_frame, textvariable=var, width=15)
            entry.grid(row=row, column=1, sticky='e', padx=(6, 0), pady=2)
            entry.bind('<Return>', lambda e: self._apply())
            self.param_vars[spec.key] = var
            self.param_frame.columnconfigure(1, weight=1)
        self.domain_vars['t0'].set(f'{self.preset.t0:g}')
        self.domain_vars['t1'].set(f'{self.preset.t1:g}')
        self.domain_vars['samples'].set(str(self.preset.samples))
        self.var_auto.set(True)
        self.var_envelope.set(False)
        is_envelope = self.preset.family == cfg.TEXT['envelope_family']
        self.chk_envelope.state(['!disabled' if is_envelope else 'disabled'])
        self.progress = 0.0
        self.tr.set_progress(0)
        self._apply()

    def _read_float(self, var, label):
        try:
            value = float(var.get())
        except ValueError as exc:
            raise ValueError(cfg.TEXT['errors']['number'].format(label=label)) from exc
        if not np.isfinite(value):
            raise ValueError(cfg.TEXT['errors']['finite'].format(label=label))
        return value

    def _collect(self):
        params = {}
        for spec in self.preset.params:
            params[spec.key] = self._read_float(
                self.param_vars[spec.key], spec.label)
        t0 = self._read_float(self.domain_vars['t0'], cfg.TEXT['domain_rows'][0][1])
        t1 = self._read_float(self.domain_vars['t1'], cfg.TEXT['domain_rows'][1][1])
        if not t0 < t1:
            raise ValueError(cfg.TEXT['errors']['domain'])
        try:
            raw_samples = float(self.domain_vars['samples'].get())
        except ValueError as exc:
            raise ValueError(cfg.TEXT['errors']['samples_integer']) from exc
        if not np.isfinite(raw_samples) or raw_samples != int(raw_samples):
            raise ValueError(cfg.TEXT['errors']['samples_integer'])
        samples = int(raw_samples)
        if not 2 <= samples <= 20000:
            raise ValueError(cfg.TEXT['errors']['samples_range'])
        return dict(preset=self.preset, params=params, t0=t0, t1=t1,
                    samples=samples, show_full=self.var_full.get(),
                    show_construct=self.var_construct.get(),
                    show_envelope=self.var_envelope.get())

    def _apply(self):
        try:
            spec = self._collect()
            ct.make_frame(spec['preset'], spec['params'], 0, spec['samples'],
                          t0=spec['t0'], t1=spec['t1'])
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'], str(exc), parent=self.root)
            return
        self.pause()
        self.spec = spec
        self.progress = 0.0
        self.tr.set_progress(0)
        self._request_frame()

    @staticmethod
    def _compute(spec, progress):
        try:
            return ct.make_frame(spec['preset'], spec['params'], progress,
                                 spec['samples'], spec['show_full'],
                                 spec['t0'], spec['t1'],
                                 show_envelope=spec['show_envelope'])
        except Exception as exc:
            return {'error': str(exc)}

    def _request_frame(self):
        if self.spec is None:
            return
        if not self.var_auto.get():
            try:
                bounds = tuple(self._read_float(self.bounds_vars[k], k)
                               for k in ('xlo', 'xhi', 'ylo', 'yhi'))
            except ValueError as exc:
                messagebox.showerror(cfg.TEXT['errors']['bounds_title'], str(exc), parent=self.root)
                return
            if not bounds[0] < bounds[1] or not bounds[2] < bounds[3]:
                messagebox.showerror(cfg.TEXT['errors']['bounds_title'],
                                     cfg.TEXT['errors']['bounds_order'],
                                     parent=self.root)
                return
            self._manual_bounds = bounds
        self._seek_gen += 1
        gen = self._seek_gen
        spec, progress = self.spec, self.progress
        self.tr.set_busy(True)
        async_call(self.root, lambda: self._compute(spec, progress),
                   lambda r: self._seek_done(gen, r))

    def _seek_done(self, gen, frame):
        if gen != self._seek_gen:
            return
        self.tr.set_busy(False)
        if isinstance(frame, dict) and 'error' in frame:
            messagebox.showerror(cfg.TEXT['errors']['compute_title'], frame['error'], parent=self.root)
            return
        self._paint(frame)

    def _ensure_axes(self, projection):
        if self._projection == projection and self.ax is not None:
            return
        self.fig.clear()
        self.ax = self.fig.add_subplot(111, projection='polar' if projection == 'polar' else None)
        self._projection = projection

    @staticmethod
    def _polar_layer(layer):
        x, y = np.asarray(layer.x, float), np.asarray(layer.y, float)
        return np.arctan2(y, x), np.hypot(x, y)

    @staticmethod
    def _polar_curve(x, y):
        theta = np.deg2rad(np.asarray(x, float)).copy()
        radial = np.asarray(y, float).copy()
        negative = radial < 0
        theta[negative] = (theta[negative] + np.pi) % (2 * np.pi)
        radial[negative] = -radial[negative]
        return theta, radial

    @staticmethod
    def _theta_degrees(value):
        # Matplotlib 3.10 的全圆 Wedge 在角度略大于 360° 时会退化成线。
        degrees = math.degrees(value)
        turns = round(degrees / 360.0)
        if math.isclose(degrees, turns * 360.0, abs_tol=1e-3):
            return float(turns * 360)
        return degrees

    def _paint(self, frame):
        self._ensure_axes(frame.projection)
        ax = self.ax
        ax.clear()
        ax.grid(True, alpha=.28)
        if frame.projection == 'polar':
            plot_x, plot_y = self._polar_curve(frame.x, frame.y)
            full_x, full_y = self._polar_curve(frame.full_x, frame.full_y)
            point_x, point_y = self._polar_curve([frame.point_x], [frame.point_y])
        else:
            plot_x, plot_y = frame.x, frame.y
            full_x, full_y = frame.full_x, frame.full_y
            point_x, point_y = [frame.point_x], [frame.point_y]
        if frame.full_x.size:
            ax.plot(full_x, full_y, color=FULL_COLOR, lw=1.0,
                    label='Full reference curve', zorder=1)
        ax.plot(plot_x, plot_y, color=LINE_COLOR, lw=2.0,
                label='Generated trajectory', zorder=3)
        for layer in frame.envelope_layers:
            ax.plot(layer.x, layer.y, color=layer.color,
                    lw=layer.linewidth, zorder=layer.zorder)
        if self.spec['show_construct']:
            for layer in frame.layers:
                x, y = (self._polar_layer(layer) if frame.projection == 'polar'
                        else (layer.x, layer.y))
                if layer.marker:
                    ax.plot(x, y, linestyle='None', marker=layer.marker,
                            color=layer.color, ms=5, zorder=4)
                else:
                    ax.plot(x, y, color=layer.color, ls=layer.linestyle,
                            lw=layer.linewidth, zorder=2)
        if frame.projection == 'polar':
            ax.plot(point_x, point_y, 'o', color=POINT_COLOR,
                    ms=6, zorder=6)
            ax.set_thetamin(self._theta_degrees(self.spec['t0']))
            ax.set_thetamax(self._theta_degrees(self.spec['t1']))
            ax.set_xlabel('θ (°)', fontsize=9)
            ax.set_ylabel('r', fontsize=9)
        else:
            ax.plot(point_x, point_y, 'o', color=POINT_COLOR,
                    ms=6, zorder=6)
            ax.set_xlabel('x', fontsize=9)
            ax.set_ylabel('y', fontsize=9)
            ax.set_aspect('equal' if self.preset.equal else 'auto', adjustable='box')
        bounds = frame.bounds if self.var_auto.get() else self._manual_bounds
        self._last_bounds = bounds
        if frame.projection == 'polar':
            ax.set_ylim(bounds[2], bounds[3])
        else:
            ax.set_xlim(bounds[0], bounds[1])
            ax.set_ylim(bounds[2], bounds[3])
        if self.var_auto.get():
            for key, value in zip(('xlo', 'xhi', 'ylo', 'yhi'), bounds):
                self.bounds_vars[key].set(f'{value:.6g}')
        if frame.full_x.size:
            ax.legend(fontsize=8, loc='best')
        ax.set_title(f'{frame.name}   {frame.formula}\n'
                     f'{frame.count} / {frame.total} points', fontsize=11)
        self.info.set(cfg.TEXT['status'].format(
            t=frame.t, progress=frame.progress, count=frame.count,
            total=frame.total, text=frame.text))
        self.canvas.draw_idle()

    def _display_changed(self):
        self.pause()
        try:
            self.spec = self._collect()
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['errors']['title'], str(exc), parent=self.root)
            return
        self._request_frame()

    def _auto_changed(self):
        if self.var_auto.get():
            self._request_frame()
            return
        for key, value in zip(('xlo', 'xhi', 'ylo', 'yhi'), self._last_bounds):
            self.bounds_vars[key].set(f'{value:.6g}')
        self._manual_bounds = self._last_bounds
        self._request_frame()

    def _restore_auto(self):
        self.var_auto.set(True)
        self._request_frame()

    def start(self, reverse=False):
        if self.playing or self.spec is None:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.progress <= 0.0:
            self.progress = 1.0
        elif not reverse and self.progress >= 1.0:
            self.progress = 0.0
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
        self._run_progress = min(
            1.0, max(0.0, self._run_progress + self._direction / ANIMATION_STEPS))
        return self._compute(self.spec, self._run_progress)

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        if isinstance(result, dict) and 'error' in result:
            self.pause()
            messagebox.showerror(cfg.TEXT['errors']['compute_title'], result['error'], parent=self.root)
            return
        self.progress = result.progress
        self.tr.set_progress(1000 * self.progress)
        self._paint(result)
        if ((self._direction > 0 and self.progress >= 1.0) or
                (self._direction < 0 and self.progress <= 0.0)):
            self.pause()

    def _advance(self, delta):
        self.pause()
        value = min(1.0, max(0.0, self.progress + delta))
        if value != self.progress:
            self.progress = value
            self.tr.set_progress(1000 * self.progress)
            self._request_frame()

    def step_forward(self):
        self._advance(1.0 / ANIMATION_STEPS)

    def step_backward(self):
        self._advance(-1.0 / ANIMATION_STEPS)

    def reset(self):
        self.pause()
        self.progress = 0.0
        self.tr.set_progress(0)
        self._request_frame()

    def _on_slide(self, value):
        q = float(value) / 1000.0
        if abs(q - self.progress) > 1e-12:
            self.pause()
            self.progress = q
            self._request_frame()

    def _toggle_play(self, _event=None):
        self.pause() if self.playing else self.start()

    def _toggle_play_reverse(self):
        self.pause() if self.playing else self.start(reverse=True)

    def _on_close(self):
        self.pause()
        self.root.destroy()


def main():
    root = tk.Tk()
    CurveTraceApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
