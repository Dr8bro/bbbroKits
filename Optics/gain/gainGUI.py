"""GainGUI — 增益与纵模工作台（tkinter/ttk + matplotlib，配套 gain.py）。

由 laserView.py 的「增益与纵模」页签拆分而来，作为独立程序：
- 增益线型曲线（均匀 Lorentz / 非均匀 Gauss / 矩形近似）
- 增益带宽内纵模分布（间隔 c/2L）
- 空间烧孔饱和（驻波使各模增益下降）
左侧 matplotlib 绘图窗格（含导航工具栏），右侧控制面板；保存 / 载入参数。
"""
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys

import gainCore as gn
import gainDict as cfg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import (COLOR_CURVE, apply_theme, PlotPane, InfoBox, axis_label)
COLOR_MODE = '#d62728'
COLOR_SAT = '#ff7f0e'


class App:
    WID = cfg.WID

    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1180x720')
        root.minsize(940, 600)
        apply_theme(root)
        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label=cfg.TEXT['save'], command=self.save)
        fmenu.add_command(label=cfg.TEXT['load'], command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label=cfg.TEXT['exit'], command=root.destroy)
        menu.add_cascade(label=cfg.TEXT['file'], menu=fmenu)
        root.config(menu=menu)

        main = ttk.Frame(root)
        main.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.panel = ttk.Frame(main, width=300, padding=(8, 8, 10, 8))
        self.panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.panel.pack_propagate(False)
        self.pane = PlotPane(main)
        self.pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ax = self.pane.fig.add_subplot(111)
        self.info = InfoBox(self.panel)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)
        self._build_panel()
        self.update()

    def _build_panel(self):
        text = cfg.TEXT
        box = ttk.LabelFrame(self.panel, text=text['medium'], padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.entries = {}
        rows = [(key, label, str(cfg.DEFAULTS[key]))
                for key, label in text['rows']]
        for i, (key, label, default) in enumerate(rows):
            ttk.Label(box, text=label).grid(row=i, column=0, sticky='e',
                                            padx=(0, 6), pady=3)
            ent = ttk.Entry(box, width=10)
            ent.insert(0, default)
            ent.grid(row=i, column=1, pady=3)
            ent.bind('<Return>', lambda _e: self.update())
            self.entries[key] = ent
        ttk.Label(box, text=text['line_shape']).grid(row=3, column=0, sticky='e',
                                                     padx=(0, 6), pady=3)
        self.wid = ttk.Combobox(box, values=list(cfg.WID), width=18,
                                state='readonly')
        self.wid.current(0)
        self.wid.grid(row=3, column=1, pady=3)
        self.wid.bind('<<ComboboxSelected>>', lambda _e: self.update())
        self.hole = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text=text['hole'], variable=self.hole,
                        command=self.update).grid(row=4, column=0,
                                                  columnspan=2, sticky='w',
                                                  pady=(6, 0))
        ttk.Button(box, text=text['update'], command=self.update).grid(
            row=5, column=0, columnspan=2, pady=(8, 0), sticky='ew')

    def _num(self, key, default):
        try:
            return float(self.entries[key].get())
        except ValueError:
            return default

    def update(self):
        fre0 = self._num('fre0', cfg.DEFAULTS['fre0'])
        df = max(self._num('deltFre', cfg.DEFAULTS['deltFre']), 1e-6)
        dCav = max(self._num('dCavity', cfg.DEFAULTS['dCavity']), 1e-6)
        kind = cfg.WID[self.wid.get()]
        fres, gains = gn.long_modes(fre0, df, dCav, kind)
        sat = None
        if self.hole.get() and fres:
            _, _, sat = gn.hole_burning(fres, gains, dCav)
        ax = self.ax
        ax.clear()
        gmax = max(gains) if gains else 1.0
        fg = np.linspace(fre0 - df, fre0 + df, 401)
        gv = np.array([gn.widening(fre0, f, df, kind) for f in fg])
        text = cfg.TEXT
        ax.plot(fg, gv, color=COLOR_CURVE, lw=1.8, label=text['gain_profile'])
        if fres:
            ax.vlines(fres, 0, gains, color=COLOR_MODE, lw=1,
                      label=text['modes'])
        if sat is not None:
            ax.vlines(fres, 0, sat, color=COLOR_SAT, lw=2,
                      label=text['saturated'])
        ax.set_xlim(fre0 - df * 1.05, fre0 + df * 1.05)
        ax.set_ylim(0, gmax * 1.15)
        ax.set_xlabel(axis_label('Frequency', 'THz'))
        ax.set_ylabel('Gain g')
        ax.legend(loc='upper right', fontsize=9)
        ax.set_title(text['plot_title'], fontsize=11)
        spacing = 0.5 * gn.C / dCav * 1e-12
        lines = [text['mode_count'].format(count=len(fres), spacing=spacing * 1000),
                 text['peak_gain'].format(gain=gmax)]
        if sat is not None:
            lines.append(text['sat_peak'].format(gain=max(sat),
                                                 ratio=max(sat) / gmax * 100))
        self.info.set('\n'.join(lines))
        self.pane.canvas.draw_idle()

    def state(self):
        return {
            'gain': {k: e.get() for k, e in self.entries.items()},
            'gain_wid': self.wid.get(),
            'gain_hole': self.hole.get(),
        }

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.gain',
            filetypes=[(cfg.TEXT['save_type'], '*.gain'), ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(self.state(), fh, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[(cfg.TEXT['save_type'], '*.gain'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            messagebox.showerror(cfg.TEXT['load_error'], str(e), parent=self.root)
            return
        for key, val in data.get('gain', {}).items():
            if key in self.entries:
                self.entries[key].delete(0, tk.END)
                self.entries[key].insert(0, val)
        if data.get('gain_wid') in cfg.WID:
            self.wid.set(data['gain_wid'])
        self.hole.set(bool(data.get('gain_hole', False)))
        self.update()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()