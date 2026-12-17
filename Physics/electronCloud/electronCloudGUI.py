# -*- coding: utf-8 -*-
"""electronCloudGUI — 氢样电子云的概率采样与动态绘图界面。"""

import math
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent /
                       'utils' / 'kits'))

import electronCloudCore as ec
import electronCloudDict as cfg
from uiKit import (COLOR_ACCENT, COLOR_MUTED, HelpButton, InfoBox, PlotPane,
                   StepThread, Transport, apply_theme, async_call)

from matplotlib.colors import PowerNorm
from matplotlib.gridspec import GridSpec


class ElectronCloudApp:
    def __init__(self, root):
        self.root = root
        self.text = cfg.TEXT
        self.model = None
        self.slice_axis = None
        self.slice_density = None
        self.index = 0
        self.playing = False
        self._build_gen = 0
        self._building = False
        self._syncing_progress = False
        apply_theme(root)
        root.title(self.text['title'])
        root.geometry('1320x900')
        root.minsize(1120, 760)
        self._build_ui()
        self._drv = StepThread(
            root, self._step_compute, self._step_apply,
            lambda: 1000.0 / self.tr.speed.get() if self.tr.speed.get() > 0 else 0.0,
            on_busy=self.tr.set_busy)
        self._load_preset('2pz')
        root.bind('<space>', lambda _event: self._toggle_play())
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    def _build_ui(self):
        host = ttk.Frame(self.root, padding=(8, 8, 4, 8))
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        pane = PlotPane(host, figsize=(9.0, 7.6))
        pane.pack(fill=tk.BOTH, expand=True)
        self.fig, self.canvas = pane.fig, pane.canvas

        panel = ttk.Frame(self.root, width=392, padding=(4, 8, 10, 8))
        panel.pack(side=tk.RIGHT, fill=tk.Y)
        panel.pack_propagate(False)

        text = self.text
        orbital = ttk.LabelFrame(panel, text=text['orbital'], padding=8)
        orbital.pack(fill=tk.X, pady=(0, 5))
        self.var_preset = tk.StringVar(value=text['defaults']['preset'])
        self.cmb_preset = ttk.Combobox(
            orbital, textvariable=self.var_preset, state='readonly', width=20,
            values=[item[3] for item in cfg.ORBITAL_PRESETS])
        self.cmb_preset.pack(fill=tk.X)
        self.cmb_preset.bind('<<ComboboxSelected>>',
                             lambda _event: self._load_preset(self.var_preset.get()))
        quantum = ttk.Frame(orbital)
        quantum.pack(fill=tk.X, pady=(6, 0))
        self.var_n = tk.IntVar(value=2)
        self.var_l = tk.IntVar(value=1)
        self.var_m = tk.IntVar(value=0)
        self.var_z = tk.IntVar(value=1)
        for column, (label, low, high) in enumerate(cfg.QUANTUM_RANGES):
            variable = (self.var_n, self.var_l, self.var_m, self.var_z)[column]
            ttk.Label(quantum, text=label + ':').grid(row=0, column=column * 2,
                                                      sticky='w')
            widget = ttk.Spinbox(quantum, from_=low, to=high, width=5,
                                 textvariable=variable, command=self._quantum_changed)
            widget.grid(row=0, column=column * 2 + 1, padx=(3, 7))
            widget.bind('<Return>', self._quantum_changed)
        HelpButton(orbital, text['model_help'],
                   title=text['model']).pack(anchor='e', pady=(5, 0))

        sampling = ttk.LabelFrame(panel, text=text['sampling'], padding=8)
        sampling.pack(fill=tk.X, pady=(0, 5))
        self.var_count = tk.IntVar(value=text['sample_rows'][0][2])
        self.var_increment = tk.IntVar(value=text['sample_rows'][1][2])
        self.var_seed = tk.IntVar(value=text['sample_rows'][2][2])
        variables = (self.var_count, self.var_increment, self.var_seed)
        for row, (label, _key, _default, low, high) in enumerate(text['sample_rows']):
            self._spin_row(sampling, row, label, variables[row], low, high,
                           self._request_build)
        buttons = ttk.Frame(sampling)
        buttons.grid(row=3, column=0, columnspan=2, sticky='ew', pady=(6, 0))
        ttk.Button(buttons, text=text['resample'], command=self._request_build).pack(side=tk.LEFT)
        ttk.Button(buttons, text=text['last_frame'], command=self._show_last).pack(
            side=tk.LEFT, padx=(6, 0))
        HelpButton(buttons, text['sampling_help'],
                   title=text['sampling_help_title']).pack(side=tk.RIGHT)

        display = ttk.LabelFrame(panel, text=text['display'], padding=8)
        display.pack(fill=tk.X, pady=(0, 5))
        plots = ttk.Frame(display)
        plots.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(plots, text=text['images']).pack(side=tk.LEFT)
        defaults = text['defaults']
        self.var_show_cloud = tk.BooleanVar(value=defaults['show_cloud'])
        self.var_show_section = tk.BooleanVar(value=defaults['show_section'])
        self.var_show_radial = tk.BooleanVar(value=defaults['show_radial'])
        variables = {'cloud': self.var_show_cloud, 'section': self.var_show_section,
                     'radial': self.var_show_radial}
        for label, key in text['display_options']:
            ttk.Checkbutton(plots, text=label, variable=variables[key],
                            command=self._repaint).pack(side=tk.LEFT, padx=(5, 0))
        row = ttk.Frame(display)
        row.pack(fill=tk.X)
        ttk.Label(row, text=text['section']).pack(side=tk.LEFT)
        self.var_plane = tk.StringVar(value=defaults['plane'])
        self.cmb_plane = ttk.Combobox(row, textvariable=self.var_plane,
                                      values=text['planes'], state='readonly', width=7)
        self.cmb_plane.current(text['planes'].index(defaults['plane']))
        self.cmb_plane.pack(side=tk.LEFT, padx=(5, 10))
        self.cmb_plane.bind('<<ComboboxSelected>>', lambda _event: self._request_build())
        self.var_phase = tk.BooleanVar(value=defaults['phase'])
        self.chk_phase = ttk.Checkbutton(row, text=text['phase'], variable=self.var_phase,
                                         command=self._repaint)
        self.chk_phase.pack(side=tk.LEFT)
        self.var_extent = tk.StringVar(value='')
        self.auto_extent = True
        extent_row = ttk.Frame(display)
        extent_row.pack(fill=tk.X, pady=(5, 0))
        ttk.Label(extent_row, text=text['extent']).pack(side=tk.LEFT)
        self.entry_extent = ttk.Entry(extent_row, textvariable=self.var_extent, width=10)
        self.entry_extent.pack(side=tk.LEFT, padx=(5, 0))
        self.entry_extent.bind('<Return>', self._request_build)
        ttk.Label(extent_row, text=text['auto'], foreground=COLOR_MUTED).pack(side=tk.LEFT)
        HelpButton(display, text['display_help'],
                   title=text['display_help_title']).pack(anchor='e', pady=(4, 0))

        self.tr = Transport(panel, on_back=self._step_back,
                            on_play=self._toggle_play,
                            on_play_reverse=self._toggle_play_reverse,
                            on_fwd=self._step_forward,
                            on_reset=self._reset, prog_to=1,
                            speed_to=60, speed_default=30)
        self.tr.pack(fill=tk.X, pady=(0, 5))
        self.tr.prog.configure(command=self._on_slide)
        self.tr.enable(False)
        self.info = InfoBox(panel, text['info_title'], wrap=358)
        self.info.pack(fill=tk.X)

    @staticmethod
    def _spin_row(parent, row, label, variable, low, high, command):
        ttk.Label(parent, text=label, width=12).grid(row=row, column=0, sticky='w',
                                                     pady=2)
        widget = ttk.Spinbox(parent, from_=low, to=high, textvariable=variable, width=12,
                             command=command)
        widget.grid(row=row, column=1, sticky='w', padx=(5, 0), pady=2)
        widget.bind('<Return>', lambda _event: command())

    def _load_preset(self, label):
        item = cfg.ORBITAL_BY_LABEL.get(label)
        if item is None:
            return
        n, l, m = item
        self.pause()
        self.var_preset.set(label)
        self.var_n.set(n)
        self.var_l.set(l)
        self.var_m.set(m)
        self._request_build()

    def _quantum_changed(self, _event=None):
        self.pause()
        try:
            n = max(1, min(12, self.var_n.get()))
            l = max(0, min(n - 1, self.var_l.get()))
            m = max(-l, min(l, self.var_m.get()))
        except tk.TclError:
            return
        self.var_n.set(n)
        self.var_l.set(l)
        self.var_m.set(m)
        label = ec.orbital_label(n, l, m)
        self.var_preset.set(label if label in cfg.ORBITAL_BY_LABEL
                            else self.text['custom'])
        self._request_build()

    def _read_parameters(self):
        try:
            count = self.var_count.get()
            increment = self.var_increment.get()
            seed = self.var_seed.get()
            extent_text = self.var_extent.get().strip()
            extent = float(extent_text) if extent_text else None
        except (tk.TclError, ValueError) as exc:
            raise ValueError(self.text['errors']['sample_number']) from exc
        if increment > count:
            raise ValueError(self.text['errors']['increment_range'])
        if extent is not None and (not np.isfinite(extent) or extent <= 0):
            raise ValueError(self.text['errors']['extent_range'])
        return ec.orbital(self.var_n.get(), self.var_l.get(), self.var_m.get(),
                          self.var_z.get()), count, seed, increment, extent

    @staticmethod
    def _nice_extent(value):
        """向上保留两位有效数字，使高轨道坐标范围清晰且不过度扩张。"""
        magnitude = 10.0 ** math.floor(math.log10(value))
        return math.ceil(value / magnitude * 10.0) / 10.0 * magnitude

    def _resolve_extent(self, model, requested):
        if requested is not None:
            return requested, False
        envelope = max(model.extent, float(np.max(np.abs(model.sample.points))))
        return self._nice_extent(envelope), True

    def _request_build(self, _event=None):
        try:
            quantum, count, seed, increment, extent = self._read_parameters()
            plane = self.var_plane.get()
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror(self.text['errors']['parameter_title'], str(exc), parent=self.root)
            return
        self.pause()
        self._building = True
        self._build_gen += 1
        generation = self._build_gen
        self.model = None
        self.index = 0
        self.tr.set_range(0, 0)
        self._set_progress(0)
        self.tr.enable(False)
        # 复位必须可用于中断后台构建；其余动画控件保持禁用。
        self.tr.btn_reset.state(['!disabled'])
        self.tr.set_busy(True)
        self.info.set(self.text['busy'])

        def work():
            try:
                model = ec.build_cloud(*quantum[:3], Z=quantum[3], count=count,
                                       seed=seed, increment=increment)
                resolved_extent, automatic = self._resolve_extent(model, extent)
                axis, density = ec.density_slice(*quantum, plane=plane,
                                                 extent=resolved_extent, size=161)
                return (model, axis, density, resolved_extent, plane, automatic), None
            except Exception as exc:
                return None, str(exc)

        async_call(self.root, work,
                   lambda result: self._build_done(generation, result))

    def _build_done(self, generation, result):
        if generation != self._build_gen:
            return
        self._building = False
        data, error = result
        self.tr.set_busy(False)
        if error is not None:
            self.tr.enable(True)
            self.info.set(self.text['errors']['compute'] + '：' + error)
            messagebox.showerror(self.text['errors']['compute'], error, parent=self.root)
            return
        (self.model, self.slice_axis, self.slice_density, self.extent,
         self.plane, self.auto_extent) = data
        self.index = 0
        self.tr.set_range(0, len(self.model.frames) - 1)
        self._set_progress(0)
        self.tr.enable(True)
        self._paint(ec.animation_frame(self.model, 0))

    def _step_compute(self):
        if self.model is None:
            return None
        next_index = self.index + self._direction
        if next_index < 0 or next_index >= len(self.model.frames):
            return None
        return ec.animation_frame(self.model, next_index)

    def _step_apply(self, current):
        if current is None:
            self.pause()
            return
        self.index = current.index
        self._set_progress(self.index)
        self._paint(current)
        if current.done or current.index <= 0:
            self.pause()

    def _toggle_play(self):
        if self._building or self.model is None:
            return
        if self.playing:
            self.pause()
            return
        self.start()

    def _toggle_play_reverse(self):
        if self._building or self.model is None:
            return
        if self.playing:
            self.pause()
            return
        self.start(reverse=True)

    def start(self, reverse=False):
        if self._building or self.model is None or self.playing:
            return
        self._direction = -1 if reverse else 1
        if reverse and self.index <= 0:
            self.index = len(self.model.frames) - 1
            self._set_progress(self.index)
            self._paint(ec.animation_frame(self.model, self.index))
        elif not reverse and self.index >= len(self.model.frames) - 1:
            self._reset()
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        if hasattr(self, '_drv'):
            self._drv.stop()
        if hasattr(self, 'tr'):
            self.tr.set_playing(False)

    def _step_forward(self):
        if self.model is None:
            return
        self.pause()
        self.index = min(len(self.model.frames) - 1, self.index + 1)
        self._set_progress(self.index)
        self._paint(ec.animation_frame(self.model, self.index))

    def _step_back(self):
        if self.model is None:
            return
        self.pause()
        self.index = max(0, self.index - 1)
        self._set_progress(self.index)
        self._paint(ec.animation_frame(self.model, self.index))

    def _reset(self):
        self.pause()
        if self._building:
            # 不强行终止线程：使在途结果失效，并立即恢复可交互状态。
            self._build_gen += 1
            self._building = False
            self.model = None
            self.slice_axis = None
            self.slice_density = None
            self.index = 0
            self.tr.set_busy(False)
            self.tr.set_range(0, 0)
            self._set_progress(0)
            self.tr.enable(True)
            self.fig.clear()
            self.fig.text(.5, .5, self.text['interrupted'], ha='center', va='center',
                          fontsize=12, color=COLOR_MUTED)
            self.canvas.draw_idle()
            self.info.set(self.text['interrupted_info'])
            return
        if self.model is None:
            return
        self.index = 0
        self._set_progress(0)
        self._paint(ec.animation_frame(self.model, 0))

    def _show_last(self):
        if self.model is None:
            return
        self.pause()
        self.index = len(self.model.frames) - 1
        self._set_progress(self.index)
        self._paint(ec.animation_frame(self.model, self.index))

    def _set_progress(self, value):
        self._syncing_progress = True
        try:
            self.tr.set_progress(value)
        finally:
            self._syncing_progress = False

    def _on_slide(self, value):
        if self._syncing_progress or self.model is None:
            return
        self.pause()
        self.index = max(0, min(len(self.model.frames) - 1, int(float(value))))
        self._set_progress(self.index)
        self._paint(ec.animation_frame(self.model, self.index))

    def _repaint(self):
        if self.model is not None:
            self._paint(ec.animation_frame(self.model, self.index))

    def _selected_plots(self):
        return tuple(name for name, variable in (
            ('cloud', self.var_show_cloud),
            ('section', self.var_show_section),
            ('radial', self.var_show_radial)) if variable.get())

    def _create_axes(self, selected):
        if not selected:
            self.fig.text(.5, .5, 'Select at least one plot.', ha='center',
                          va='center', fontsize=12, color=COLOR_MUTED)
            return {}
        if len(selected) == 1:
            grid = GridSpec(1, 1, figure=self.fig)
            slots = {selected[0]: grid[0, 0]}
        elif len(selected) == 2:
            ratios = (1.25, 1.0) if selected[0] == 'cloud' else (1.0, 1.0)
            grid = GridSpec(1, 2, figure=self.fig, width_ratios=ratios,
                            wspace=.24)
            slots = dict(zip(selected, (grid[0, 0], grid[0, 1])))
        else:
            grid = GridSpec(2, 2, figure=self.fig, width_ratios=(1.4, 1.0),
                            wspace=.24, hspace=.42)
            slots = {'cloud': grid[:, 0], 'section': grid[0, 1],
                     'radial': grid[1, 1]}
        return {
            name: self.fig.add_subplot(
                slot, projection='3d' if name == 'cloud' else None)
            for name, slot in slots.items()
        }

    @staticmethod
    def _ascii_orbital_label(label):
        return label.translate(str.maketrans({
            '⁰': '^0', '¹': '^1', '²': '^2', '³': '^3',
            '⁻': '-', '−': '-', '₀': '_0', '₁': '_1', '₂': '_2',
        }))

    def _draw_cloud(self, cloud, current):
        sample = self.model.sample
        points = sample.points[:current.count]
        inside = np.all(np.abs(points) <= self.extent, axis=1)
        points = points[inside]
        phases = sample.phase[:current.count][inside]
        if len(points):
            if self.var_phase.get():
                for sign, color, label in ((1, '#1976d2', 'psi > 0'),
                                           (-1, '#e67e22', 'psi < 0')):
                    selected = points[phases == sign]
                    if len(selected):
                        cloud.scatter(*selected.T, s=2.4, c=color, alpha=.32,
                                      linewidths=0, rasterized=True, label=label)
            else:
                cloud.scatter(*points.T, s=2.4, c='#1976d2', alpha=.32,
                              linewidths=0, rasterized=True)
        cloud.set_xlim(-self.extent, self.extent)
        cloud.set_ylim(-self.extent, self.extent)
        cloud.set_zlim(-self.extent, self.extent)
        cloud.set_box_aspect((1, 1, 1))
        cloud.set_xlabel('x / a0', fontsize=9)
        cloud.set_ylabel('y / a0', fontsize=9)
        cloud.set_zlabel('z / a0', fontsize=9)
        cloud.view_init(elev=22, azim=-58)
        cloud.tick_params(labelsize=7)
        label = self._ascii_orbital_label(self.model.label)
        cloud.set_title(f'{label} | {len(points)} visible points', fontsize=11,
                        weight='bold')
        if self.var_phase.get() and len(points):
            cloud.legend(loc='upper right', fontsize=8, frameon=False)
        return len(points)

    def _draw_section(self, section):
        image = section.imshow(
            self.slice_density, origin='lower',
            extent=(-self.extent, self.extent, -self.extent, self.extent),
            cmap='Blues', aspect='equal',
            norm=PowerNorm(gamma=.45, vmin=0,
                           vmax=max(float(self.slice_density.max()), 1e-30)))
        section.set_title(f'{self.plane.upper()} density section |psi|^2',
                          fontsize=10, weight='bold')
        section.set_xlabel(f'{self.plane[0]} / a0', fontsize=9)
        section.set_ylabel(f'{self.plane[1]} / a0', fontsize=9)
        section.tick_params(labelsize=8)
        colorbar = self.fig.colorbar(image, ax=section, fraction=.046, pad=.03)
        colorbar.ax.tick_params(labelsize=7)
        colorbar.set_label('|psi|^2 / a0^-3', fontsize=8)

    def _draw_radial(self, radial, current):
        sample = self.model.sample
        radial_extent = (max(self.extent, float(self.model.radius_grid[-1]))
                         if self.auto_extent else self.extent)
        radii = sample.radii[:current.count]
        radii = radii[radii <= radial_extent]
        if len(radii):
            counts, edges = np.histogram(radii, bins=45,
                                         range=(0, radial_extent), density=True)
            centers = .5 * (edges[:-1] + edges[1:])
            radial.plot(centers, counts, color='#7f8c8d', linewidth=1.2,
                        label='Sample histogram')
        radial.plot(self.model.radius_grid, self.model.radial_pdf,
                    color='#1f77b4', linewidth=2, label='Analytic P(r)')
        radial.axvline(self.model.exact_mean_radius, color='#2ca02c',
                       linestyle=':', linewidth=1.5, label='Exact <r>')
        if current.count:
            radial.axvline(current.mean_radius, color='#e67e22',
                           linestyle='--', linewidth=1.5, label='Frame <r>')
        radial.set_xlim(0, radial_extent)
        radial.set_xlabel('r / a0', fontsize=9)
        radial.set_ylabel('P(r)', fontsize=9)
        radial.set_title('Radial probability distribution', fontsize=10,
                         weight='bold')
        radial.grid(True, alpha=.25)
        radial.tick_params(labelsize=8)
        radial.legend(fontsize=7, frameon=False, loc='upper right')

    def _paint(self, current):
        if self.model is None or current is None:
            return
        selected = self._selected_plots()
        self.fig.clear()
        axes = self._create_axes(selected)
        visible = 0
        if 'cloud' in axes:
            visible = self._draw_cloud(axes['cloud'], current)
        if 'section' in axes:
            self._draw_section(axes['section'])
        if 'radial' in axes:
            self._draw_radial(axes['radial'], current)
        mode_key = 'auto' if self.auto_extent else 'manual'
        mode = self.text['extent_modes'][mode_key]
        self.fig.suptitle(self.text['plot_title'].format(
            label=self.model.label, extent=self.extent, mode=mode),
                          fontsize=12, weight='bold')
        self.canvas.draw_idle()
        self._update_info(current, visible)

    def _update_info(self, current, visible):
        n, l, m, z = self.model.quantum
        mode_key = 'auto' if self.auto_extent else 'manual'
        exact = self.model.exact_mean_radius
        deviation = current.mean_radius - exact if current.count else 0.0
        self.info.set(self.text['status'].format(
            label=self.model.label, n=n, l=l, m=m, z=z,
            energy=ec.energy_ev(n, z), frame=current.index,
            last_frame=current.total - 1, count=current.count,
            total=len(self.model.sample.radii), visible=visible,
            extent=self.extent, mode=self.text['extent_modes'][mode_key],
            radius=self.model.radius_grid[-1], mean=current.mean_radius,
            exact=exact, deviation=deviation, rms=current.rms_radius,
            mz=current.mean_z, mz2=current.mean_z2))

    def _on_close(self):
        self.pause()
        self._build_gen += 1
        self.root.destroy()


def main():
    root = tk.Tk()
    app = ElectronCloudApp(root)
    root.mainloop()
    return app


if __name__ == '__main__':
    main()
