"""RateEqGUI — 激光速率方程工作台（tkinter/ttk + matplotlib 版，配套 rateEq.py）。

- 预设选择：Nd:YAG / Nd:YVO4 四能级、红宝石三能级、Yb:YAG 准三能级、
  钛宝石、CO2、Er:YAG 自终止等 7 个内置系统，另支持空白自定义
- 能级 / 跃迁表格编辑：任意数目的能级（能量、布居、简并度、命名）
  与 S / A / sigma / P 四类跃迁，可增删改
- 左侧能级图（含跃迁箭头）+ 右侧布居与光子数时域轨迹（log10）
- 分块仿真不阻塞 UI，仿真过程中实时更新完整时域轨迹
"""
import json
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import pathlib
import sys
from matplotlib.lines import Line2D

import rateEq as rq

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
from uiKit import apply_theme, PlotPane, InfoBox, HelpButton, axis_label
BLANK = '（空白 / 自定义）'

LEVEL_COLORS = ['#1f77b4', '#ff7f0e', '#2ca02c', '#9467bd', '#8c564b',
                '#e377c2', '#7f7f7f', '#bcbd22', '#17becf', '#d62728']
PHOTON_COLORS = ['#d62728', '#111111', '#8c564b']
FLAG_STYLE = {'P': ('#2E7D32', '-', 1.6, '泵浦'),
              'S': ('#9E9E9E', '--', 1.3, '无辐射弛豫'),
              'A': ('#1f77b4', '-', 1.3, '自发辐射'),
              'sigma': ('#d62728', '-', 2.2, '受激跃迁')}
FLAG_ITEMS = ['S 无辐射弛豫', 'A 自发辐射', 'sigma 受激跃迁', 'P 泵浦']
FLAG_OF_ITEM = {it: it.split()[0] for it in FLAG_ITEMS}
ITEM_OF_FLAG = {v: k for k, v in FLAG_OF_ITEM.items()}
FLAG_LEGENDS = {'P': 'Pumping', 'S': 'Non-radiative relaxation',
                'A': 'Spontaneous emission', 'sigma': 'Stimulated transition'}


def ask_fields(parent, title, fields):
    """模态参数对话框。

    fields = [(key, 标签, 默认值, 类型)]，类型为 'num' / 'int' / 'text'
    或 ('combo', 选项列表)。返回 dict（num→float，int→int）或 None。
    """
    top = tk.Toplevel(parent)
    apply_theme(top)
    top.title(title)
    top.transient(parent.winfo_toplevel())
    top.resizable(False, False)
    body = ttk.Frame(top, padding=12)
    body.pack()
    widgets = {}
    for i, f in enumerate(fields):
        key, label, default = f[0], f[1], f[2]
        kind = f[3] if len(f) > 3 else 'num'
        ttk.Label(body, text=label).grid(row=i, column=0, sticky='e',
                                         padx=(0, 8), pady=3)
        if isinstance(kind, tuple) and kind[0] == 'combo':
            w = ttk.Combobox(body, values=kind[1], state='readonly',
                             width=20)
            w.set(default)
        else:
            w = ttk.Entry(body, width=18)
            w.insert(0, f'{default:g}' if kind in ('num', 'int')
                     and isinstance(default, (int, float)) else str(default))
        w.grid(row=i, column=1, pady=3)
        widgets[key] = (w, kind)
    result = {}

    def ok(_e=None):
        vals = {}
        for key, (w, kind) in widgets.items():
            if isinstance(kind, tuple):
                vals[key] = w.get()
                continue
            raw = w.get()
            if kind == 'text':
                vals[key] = raw
                continue
            try:
                vals[key] = int(float(raw)) if kind == 'int' else float(raw)
            except ValueError:
                messagebox.showwarning(title, f'「{raw}」不是有效数值',
                                       parent=top)
                return
        result.update(vals)
        top.destroy()

    first = widgets[fields[0][0]][0]
    first.focus_set()
    first.bind('<Return>', ok)
    bb = ttk.Frame(body)
    bb.grid(row=len(fields), column=0, columnspan=2, pady=(10, 0))
    ttk.Button(bb, text='确定', width=8, command=ok).pack(side=tk.LEFT,
                                                         padx=6)
    ttk.Button(bb, text='取消', width=8,
               command=top.destroy).pack(side=tk.LEFT, padx=6)
    top.grab_set()
    top.wait_window()
    return result or None


class App:
    def __init__(self, root):
        self.root = root
        root.title('RateEqGUI — 激光速率方程工作台')
        root.geometry('1380x860')
        root.minsize(1120, 700)
        apply_theme(root)
        menu = tk.Menu(root)
        fmenu = tk.Menu(menu, tearoff=0)
        fmenu.add_command(label='保存参数', command=self.save)
        fmenu.add_command(label='载入参数', command=self.load)
        fmenu.add_separator()
        fmenu.add_command(label='退出', command=root.destroy)
        menu.add_cascade(label='文件', menu=fmenu)
        root.config(menu=menu)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

        body = ttk.Frame(root, padding=6)
        body.pack(fill=tk.BOTH, expand=True)
        self.panel = ttk.Frame(body, width=340, padding=(8, 8, 10, 8))
        self.panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.panel.pack_propagate(False)
        self.pane = PlotPane(body, figsize=(8.6, 6.4))
        self.pane.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        gs = self.pane.fig.add_gridspec(1, 2, width_ratios=[1, 2.3])
        self.ax_lv = self.pane.fig.add_subplot(gs[0, 0])
        self.ax = self.pane.fig.add_subplot(gs[0, 1])

        self.info = InfoBox(self.panel, wrap=312)
        self.info.pack(side=tk.BOTTOM, fill=tk.X)

        self._build_preset_box()
        self._build_level_box()
        self._build_ein_box()
        self._build_sim_box()

        self.sys = None
        self.simulating = False
        self._sim_id = None
        self.lines = None
        self.steps = 30000
        self.dt = 1e-8
        self.done = 0

        self.preset.current(0)
        self.apply_preset()

    # ---------------- 面板构建 ----------------

    def _build_preset_box(self):
        box = ttk.LabelFrame(self.panel, text=' 预设增益介质 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        names = [m['name'] for m in rq.PRESETS] + [BLANK]
        self.preset = ttk.Combobox(box, values=names, state='readonly',
                                   width=26)
        self.preset.pack(fill=tk.X)
        self.preset.bind('<<ComboboxSelected>>', self.apply_preset)
        self.desc = ttk.Label(box, justify=tk.LEFT, wraplength=308,
                              foreground='#444444')
        self.desc.pack(anchor='w', pady=(6, 0))

    def _build_level_box(self):
        box = ttk.LabelFrame(self.panel, text=' 能级 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.ltree = ttk.Treeview(box, columns=('idx', 'name', 'E', 'num',
                                                'deg'),
                                  show='headings', height=5,
                                  selectmode='browse')
        for col, head, w in (('idx', '序号', 34), ('name', '名称', 96),
                             ('E', 'E/cm⁻¹', 58), ('num', '布居', 74),
                             ('deg', '简并', 34)):
            self.ltree.heading(col, text=head)
            self.ltree.column(col, width=w, anchor='center')
        self.ltree.pack(fill=tk.X)
        self.ltree.bind('<Double-1>', lambda _e: self.edit_level())
        brow = ttk.Frame(box)
        brow.pack(fill=tk.X, pady=(6, 0))
        for text, cmd in (('添加', self.add_level), ('编辑', self.edit_level),
                          ('删除', self.del_level)):
            ttk.Button(brow, text=text, width=6,
                       command=cmd).pack(side=tk.LEFT, padx=(0, 6))

    def _build_ein_box(self):
        box = ttk.LabelFrame(self.panel, text=' 跃迁 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(head, text='跃迁类型与方向').pack(side=tk.LEFT)
        HelpButton(
            head,
            '先添加能级，再添加能级之间的跃迁。\n'
            'S=无辐射，A=自发，σ=受激，P=泵浦。\n'
            '受激跃迁方向 上→下 为发射，下→上 为吸收。\n'
            '运行仿真后直接显示完整的布居与光子数时域轨迹。',
            title='跃迁帮助').pack(side=tk.RIGHT)
        self.etree = ttk.Treeview(box, columns=('pair', 'flag', 'val'),
                                  show='headings', height=6,
                                  selectmode='browse')
        for col, head, w in (('pair', '跃迁', 64), ('flag', '类型', 96),
                             ('val', '参数', 136)):
            self.etree.heading(col, text=head)
            self.etree.column(col, width=w, anchor='center')
        self.etree.pack(fill=tk.X)
        self.etree.bind('<Double-1>', lambda _e: self.edit_ein())
        brow = ttk.Frame(box)
        brow.pack(fill=tk.X, pady=(6, 0))
        for text, cmd in (('添加', self.add_ein), ('编辑', self.edit_ein),
                          ('删除', self.del_ein)):
            ttk.Button(brow, text=text, width=6,
                       command=cmd).pack(side=tk.LEFT, padx=(0, 6))

    def _build_sim_box(self):
        box = ttk.LabelFrame(self.panel, text=' 仿真参数 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 8))
        self.entries = {}
        rows = [('pump', '泵浦速率 / s⁻¹', '2e15'),
                ('loss', '腔损耗率 / s⁻¹', '1e6'),
                ('beta', '自发辐射耦合 β', '1e-5'),
                ('steps', '步数', '30000'),
                ('dt', '步长 / s', '1e-8')]
        for i, (key, label, default) in enumerate(rows):
            ttk.Label(box, text=label).grid(row=i, column=0, sticky='e',
                                            padx=(0, 6), pady=3)
            ent = ttk.Entry(box, width=11)
            ent.insert(0, default)
            ent.grid(row=i, column=1, pady=3)
            ent.bind('<Return>', lambda _e: self.run_sim())
            self.entries[key] = ent
        ttk.Button(box, text='运行仿真', command=self.run_sim).grid(
            row=len(rows), column=0, columnspan=2, pady=(8, 0), sticky='ew')

    def _num(self, key, default):
        try:
            return float(self.entries[key].get())
        except ValueError:
            return default

    def _set_entry(self, key, val):
        ent = self.entries[key]
        ent.delete(0, tk.END)
        ent.insert(0, f'{val:g}')

    # ---------------- 预设 / 系统装载 ----------------

    def _current_meta(self):
        name = self.preset.get()
        return next((m for m in rq.PRESETS if m['name'] == name), None)

    def apply_preset(self, _e=None):
        meta = self._current_meta()
        if meta is None:
            self.sys = rq.LevelSys(volume=1e-3, beta=1e-5)
            self.sys.snapshot()
            self.desc.config(text='空白系统')
            self._stop_sim()
            self.lines = None
            self.ax.clear()
            self.ax.set_title('Time traces (run simulation to display)',
                              fontsize=10)
            self.refresh_trees()
            self.draw_levels()
            self.pane.canvas.draw_idle()
            self.info.set('能级 0 个，跃迁 0 个')
            return
        self.desc.config(text=meta['desc'])
        self.sys = meta['build'](meta['pump'], meta['loss'])
        self._set_entry('pump', meta['pump'])
        self._set_entry('loss', meta['loss'])
        self._set_entry('beta', self.sys.beta)
        self._set_entry('steps', meta['steps'])
        self._set_entry('dt', meta['dt'])
        self.refresh_trees()
        self.draw_levels()
        self.invalidate()
        self.run_sim()

    def load_system(self, volume, beta, levels, transitions, sim):
        """由数据表重建系统（供载入参数使用）。"""
        sys = rq.LevelSys(volume=volume, beta=beta)
        for name, energy, num, deg in levels:
            sys.addLevel(energy, num, deg, name)
        for fr, to, flag, val in transitions:
            try:
                sys.setTransition(int(fr), int(to), flag, float(val))
            except ValueError:
                continue
        sys.setLoss(float(sim.get('loss', 1e6)))
        sys.ensureChannels()
        sys.snapshot()
        self.sys = sys
        for key in ('pump', 'loss', 'beta', 'steps', 'dt'):
            if key in sim:
                self._set_entry(key, float(sim[key]))
        self.refresh_trees()
        self.draw_levels()
        self.invalidate()
        self.run_sim()

    # ---------------- 表格刷新 ----------------

    def refresh_trees(self):
        self.ltree.delete(*self.ltree.get_children())
        for lv in self.sys.levels:
            self.ltree.insert('', tk.END, iid=str(lv['index']),
                              values=(lv['index'], lv['name'] or '—',
                                      f'{lv["energy"]:g}',
                                      f'{lv["num"]:.3e}', lv['deg']))
        self.etree.delete(*self.etree.get_children())
        for i, e in enumerate(self.sys.eins):
            self.etree.insert('', tk.END, iid=str(i),
                              values=(f'{e["from"]}→{e["to"]}',
                                      FLAG_STYLE[e['flag']][3],
                                      self._ein_val_text(e)))

    @staticmethod
    def _ein_val_text(e):
        val = e['value']
        if callable(val):
            return '时变函数 P(t)'
        if e['flag'] == 'sigma':
            return f'σ = {val:.2e} cm²'
        if e['flag'] == 'P':
            return f'P = {val:.3g} s⁻¹'
        return f'{val:.3g} s⁻¹'

    def _lv_label(self, i):
        lv = self.sys.levels[i]
        return f'{i}｜{lv["name"] or "未命名"}｜{lv["energy"]:g} cm⁻¹'

    # ---------------- 能级编辑 ----------------

    def add_level(self):
        vals = ask_fields(self.root, '添加能级', [
            ('name', '名称', '', 'text'),
            ('energy', '能量 / cm⁻¹', 0.0),
            ('num', '初始布居', 0.0),
            ('deg', '简并度', 1, 'int')])
        if vals is None:
            return
        self.sys.addLevel(vals['energy'], vals['num'], vals['deg'],
                          vals['name'])
        self._after_edit()

    def edit_level(self):
        sel = self.ltree.selection()
        if not sel:
            return
        i = int(sel[0])
        lv = self.sys.levels[i]
        vals = ask_fields(self.root, f'编辑能级 {i}', [
            ('name', '名称', lv['name'], 'text'),
            ('energy', '能量 / cm⁻¹', lv['energy']),
            ('num', '初始布居', lv['num']),
            ('deg', '简并度', lv['deg'], 'int')])
        if vals is None:
            return
        lv.update({'name': vals['name'], 'energy': vals['energy'],
                   'num': max(0.0, vals['num']),
                   'deg': max(1, vals['deg'])})
        self._after_edit()

    def del_level(self):
        sel = self.ltree.selection()
        if not sel:
            return
        i = int(sel[0])
        if len(self.sys.levels) <= 1:
            messagebox.showinfo('能级', '至少保留一个能级', parent=self.root)
            return
        self.sys.removeLevel(i)
        self._after_edit()

    # ---------------- 跃迁编辑 ----------------

    def _ein_dialog(self, title, fr=0, to=1, flag='S', value=1e6):
        if len(self.sys.levels) < 2:
            messagebox.showinfo('跃迁', '请先添加至少两个能级',
                                parent=self.root)
            return None
        labels = [self._lv_label(i) for i in range(len(self.sys.levels))]
        item = ITEM_OF_FLAG.get(flag, FLAG_ITEMS[0])
        vals = ask_fields(self.root, title, [
            ('fr', '从能级', labels[min(fr, len(labels) - 1)],
             ('combo', labels)),
            ('to', '到能级', labels[min(to, len(labels) - 1)],
             ('combo', labels)),
            ('flag', '类型', item, ('combo', FLAG_ITEMS)),
            ('value', '数值（速率 s⁻¹ / 截面 cm²）', value)])
        if vals is None:
            return None
        fr = labels.index(vals['fr'])
        to = labels.index(vals['to'])
        return fr, to, FLAG_OF_ITEM[vals['flag']], vals['value']

    def add_ein(self):
        r = self._ein_dialog('添加跃迁')
        if r is None:
            return
        fr, to, flag, value = r
        try:
            self.sys.setTransition(fr, to, flag, value)
        except ValueError as exc:
            messagebox.showwarning('跃迁', str(exc), parent=self.root)
            return
        self._after_edit()

    def edit_ein(self):
        sel = self.etree.selection()
        if not sel:
            return
        e = self.sys.eins[int(sel[0])]
        value = 1e6 if callable(e['value']) else e['value']
        r = self._ein_dialog(f'编辑跃迁 {e["from"]}→{e["to"]}',
                             e['from'], e['to'], e['flag'], value)
        if r is None:
            return
        fr, to, flag, val = r
        self.sys.removeTransition(e['from'], e['to'], e['flag'])
        try:
            self.sys.setTransition(fr, to, flag, val)
        except ValueError as exc:
            messagebox.showwarning('跃迁', str(exc), parent=self.root)
        self._after_edit()

    def del_ein(self):
        sel = self.etree.selection()
        if not sel:
            return
        e = self.sys.eins[int(sel[0])]
        self.sys.removeTransition(e['from'], e['to'], e['flag'])
        self._after_edit()

    def _after_edit(self):
        self.sys.ensureChannels()
        self.sys.snapshot()
        self.refresh_trees()
        self.draw_levels()
        self.invalidate()

    # ---------------- 能级图 ----------------

    def draw_levels(self):
        ax = self.ax_lv
        ax.clear()
        lvs = self.sys.levels
        if not lvs:
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_title('Energy-level diagram (empty system)', fontsize=10)
            self.pane.canvas.draw_idle()
            return
        Es = [lv['energy'] for lv in lvs]
        span = (max(Es) - min(Es)) or max(abs(max(Es)), 1.0)
        ax.set_xlim(-0.75, len(lvs) - 0.25)
        ax.set_ylim(min(Es) - 0.18 * span, max(Es) + 0.25 * span)
        for i, lv in enumerate(lvs):
            E = lv['energy']
            ax.plot([i - 0.32, i + 0.32], [E, E], color='#37474F', lw=2.6,
                    solid_capstyle='butt')
            ax.text(i, E + 0.035 * span, f'{i} {lv["name"]}', ha='center',
                    va='bottom', fontsize=8)
            ax.text(i, E - 0.035 * span, f'{E:g}', ha='center', va='top',
                    fontsize=7.5, color='#555555')
        cnt, seen = {}, {}
        for e in self.sys.eins:
            pair = (min(e['from'], e['to']), max(e['from'], e['to']))
            cnt[pair] = cnt.get(pair, 0) + 1
        for e in self.sys.eins:
            pair = (min(e['from'], e['to']), max(e['from'], e['to']))
            k = seen.get(pair, 0)
            seen[pair] = k + 1
            off = 0.16 * (k - (cnt[pair] - 1) / 2)
            color, ls, lw, _ = FLAG_STYLE[e['flag']]
            ax.annotate('', xy=(e['to'] + off,
                                lvs[e['to']]['energy']),
                        xytext=(e['from'] + off, lvs[e['from']]['energy']),
                        arrowprops=dict(arrowstyle='-|>', color=color, lw=lw,
                                        linestyle=ls, shrinkA=4, shrinkB=4))
        handles = [Line2D([0], [0], color=c, ls=ls, lw=lw,
                          label=FLAG_LEGENDS[flag])
                   for flag, (c, ls, lw, _) in FLAG_STYLE.items()]
        ax.legend(handles=handles, loc='upper right', fontsize=7.5,
                  framealpha=0.8)
        ax.set_xticks([])
        ax.set_ylabel(axis_label('Energy', 'cm⁻¹'), fontsize=9)
        ax.set_title('Energy levels and transitions', fontsize=10)
        self.pane.canvas.draw_idle()

    # ---------------- 分块仿真 ----------------

    def run_sim(self):
        if self.sys is None:
            return
        if not self.sys.levels:
            self.info.set('系统没有能级，无法仿真')
            return
        self._stop_sim()
        sys = self.sys
        sys.beta = min(max(self._num('beta', 1e-5), 1e-12), 1.0)
        pumps = [e for e in sys.eins if e['flag'] == 'P']
        if pumps:
            e0 = pumps[0]
            sys.setTransition(e0['from'], e0['to'], 'P',
                              max(0.0, self._num('pump', 1e15)))
        sys.setLoss(max(0.0, self._num('loss', 1e6)))
        sys.ensureChannels()
        sys.reset()
        self.steps = min(max(int(self._num('steps', 30000)), 100), 400000)
        self.dt = self._num('dt', 1e-8)
        self.done = 0
        self.simulating = True
        self.lines = None
        self.ax.clear()
        self.info.set(f'仿真中 0/{self.steps} 步……')
        self.pane.canvas.draw_idle()
        self._sim_id = self.after(0, self._sim_tick)

    def _stop_sim(self):
        self.simulating = False
        if self._sim_id is not None:
            self.after_cancel(self._sim_id)
            self._sim_id = None

    def _sim_tick(self):
        self._sim_id = None
        if not self.simulating:
            return
        t0 = time.perf_counter()
        while self.done < self.steps and time.perf_counter() - t0 < 0.02:
            self.sys.oneStep(self.dt)
            self.done += 1
        self._live_plot()
        if self.done < self.steps:
            self.info.set(f'仿真中 {self.done}/{self.steps} 步……')
            self._sim_id = self.after(20, self._sim_tick)
        else:
            self.simulating = False
            self._finish_sim()

    # ---------------- 轨迹绘制 ----------------

    def _arrays(self, rec, stride):
        rs = rec[::stride]
        ts = np.array([r['t'] * 1e6 for r in rs])
        nlev = len(self.sys.levels)
        ys = [np.log10(np.maximum([r['n'][i] for r in rs], 1))
              for i in range(nlev)]
        keys = sorted(self.sys.photons.keys())
        phs = [np.log10(np.maximum([r['ph'].get(k, 0.0) for r in rs], 1))
               for k in keys]
        return ts, ys, keys, phs

    def _make_lines(self, keys):
        self.ax.clear()
        self.lines = []
        for i, lv in enumerate(self.sys.levels):
            name = lv['name'] if len(lv['name']) <= 12 else lv['name'][:12] + '…'
            ln, = self.ax.plot([], [], color=LEVEL_COLORS[i % 10], lw=1.4,
                               label=f'N{i} {name}')
            self.lines.append(ln)
        for j, k in enumerate(keys):
            wave = self.sys.channels[k]['waves'][0]
            ln, = self.ax.plot([], [], color=PHOTON_COLORS[j % 3], lw=1.8,
                               linestyle='-.',
                               label=f'Photon {k[0]}→{k[1]} ({wave:g} nm)')
            self.lines.append(ln)
        self.ax.set_xlabel(axis_label('Time', 'µs'))
        self.ax.set_ylabel('log₁₀ N')
        self.ax.legend(loc='upper left', fontsize=7.5, ncol=1)

    def _live_plot(self):
        ts, ys, keys, phs = self._arrays(
            self.sys.records, max(len(self.sys.records) // 900, 1))
        if self.lines is None:
            self._make_lines(keys)
        for ln, y in zip(self.lines, ys + phs):
            ln.set_data(ts, y)
        if len(ts):
            self.ax.set_xlim(0, ts[-1] or 1)
            top = max((y.max() for y in ys + phs), default=1.0)
            self.ax.set_ylim(0, max(top, 1.0) * 1.12)
        self.ax.set_title(f'Rate-equation simulation '
                          f'({self.done}/{self.steps} steps)', fontsize=11)
        self.pane.canvas.draw_idle()

    def _finish_sim(self):
        rec = self.sys.records
        ts, ys, keys, phs = self._arrays(rec, max(len(rec) // 1400, 1))
        self._make_lines(keys)
        for ln, y in zip(self.lines, ys + phs):
            ln.set_data(ts, y)
        self.ax.set_xlim(0, ts[-1] or 1)
        top = max((y.max() for y in ys + phs), default=1.0)
        self.ax.set_ylim(0, max(top, 1.0) * 1.12)
        lines = [f'仿真完成 {self.steps} 步，t = {rec[-1]["t"] * 1e6:.1f} µs']
        for k in keys:
            ph = [r['ph'].get(k, 0.0) for r in rec]
            peak = max(ph)
            ip = ph.index(peak)
            wave = self.sys.channels[k]['waves'][0]
            lines.append(f'通道 {k[0]}→{k[1]}（{wave:g} nm）：峰值光子 '
                         f'{peak:.3e} @ {rec[ip]["t"] * 1e6:.1f} µs')
            nth = self.sys.threshold(*k)
            if nth is not None:
                lines.append(f'  阈值反转 N_th = δV/(σc) ≈ {nth:.3e}')
        n0 = sum(self.sys._init['nums']) + \
            sum(sum(v) for v in self.sys._init['photons'].values())
        dev = abs(self.sys.total() - n0) / max(n0, 1.0)
        lines.append(f'守恒偏差 {dev:.1e}；腔输出 {self.sys.leaked:.3e}')
        self.info.set('\n'.join(lines))
        self.ax.set_title('Rate-equation time traces', fontsize=11)
        self.pane.canvas.draw_idle()

    def invalidate(self):
        self._stop_sim()
        self.lines = None
        self.ax.clear()
        self.ax.set_title('Time traces (run simulation to display)',
                          fontsize=10)
        self.info.set('系统已变更，点击「运行仿真」重新计算')
        self.pane.canvas.draw_idle()

    # 转发到 root 的定时器
    def after(self, ms, fn):
        return self.root.after(ms, fn)

    def after_cancel(self, token):
        self.root.after_cancel(token)

    # ---------------- 保存 / 载入 ----------------

    def state(self):
        return {
            'preset': self.preset.get(),
            'volume': self.sys.volume,
            'beta': self.sys.beta,
            'levels': [[lv['name'], lv['energy'], lv['num'], lv['deg']]
                       for lv in self.sys.levels],
            'transitions': [[e['from'], e['to'], e['flag'],
                             e['value'] if not callable(e['value']) else 0.0]
                            for e in self.sys.eins],
            'sim': {k: ent.get() for k, ent in self.entries.items()},
        }

    def save(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.rateeq',
            filetypes=[('RateEqGUI 参数', '*.rateeq'), ('所有文件', '*.*')])
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(self.state(), fh, ensure_ascii=False, indent=1)

    def load(self):
        path = filedialog.askopenfilename(
            filetypes=[('RateEqGUI 参数', '*.rateeq'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
            self.load_system(float(data.get('volume', 1e-3)),
                             float(data.get('beta', 1e-5)),
                             data.get('levels', []),
                             data.get('transitions', []),
                             data.get('sim', {}))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror('载入失败', str(exc), parent=self.root)
            return
        self.preset.set(BLANK)
        self.desc.config(text='已载入自定义系统。')

    # ---------------- 窗口事件 ----------------

    def _on_close(self):
        self._stop_sim()
        self.root.update_idletasks()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
