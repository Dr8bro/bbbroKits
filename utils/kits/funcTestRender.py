# -*- coding: utf-8 -*-
"""FuncTest 共享视图的绘图、输出角色、动画与代码生成混入模块。"""
import pathlib
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter.scrolledtext import ScrolledText

import numpy as np
from matplotlib.colors import LogNorm, SymLogNorm

import funcKit as fk

CURVE_COLORS = ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e',
                '#17becf', '#8c564b', '#e377c2']
OUT_LINE, OUT_SUB, OUT_ANIM = '多线', '子图', '动图'
ANIM_STEPS = 60


def _tok(s):
    low = s.strip().lower()
    if low in ('none', 'null'):
        return None
    if low == 'true':
        return True
    if low == 'false':
        return False
    if low in ('inf', '+inf'):
        return float('inf')
    if low == '-inf':
        return float('-inf')
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        return s.strip()


def parse_tokens(text):
    parts = [p for p in text.replace('，', ',').split(',') if p.strip()]
    if not parts:
        raise ValueError('至少需要一个值')
    return [_tok(p) for p in parts]


def is_num(v):
    return isinstance(v, (int, float, np.integer, np.floating)) \
        and not isinstance(v, bool)


def fmt_default(v):
    if isinstance(v, (list, tuple)):
        return ','.join(str(x) for x in v)
    if v is None:
        return 'None'
    if isinstance(v, bool):
        return 'True' if v else 'False'
    if isinstance(v, float):
        return f'{v:g}'
    return str(v)


class RenderMixin:
    def _output_anim_indices(self, inp=None):
        inp = inp or self._snap_inputs()
        return [i for i in inp['output_indices']
                if inp['output_roles'].get(i) == OUT_ANIM]

    def _output_group_count(self, inp=None):
        inp = inp or self._snap_inputs()
        roles = [inp['output_roles'].get(i, OUT_LINE)
                 for i in inp['output_indices']]
        multi = int(OUT_LINE in roles)
        anim_count = roles.count(OUT_ANIM)
        sub = roles.count(OUT_SUB)
        anim_groups = anim_count if self.plan and self.plan.has_anim \
            else int(anim_count > 0)
        return max(1, multi + sub + anim_groups)

    def _total_cells(self):
        shown, _ = self._input_role_info()
        return len(shown) + self._sub_count() * self._output_group_count()

    def _sync_anim_controls(self):
        param_anim = self.plan and self.plan.has_anim
        out_anim = [] if param_anim else self._output_anim_indices()
        if param_anim:
            _p, lo, hi = self.plan.anim
            if not (lo <= self.anim_cur <= hi):
                self.anim_cur = lo
            self.tr.set_range(lo, hi)
            self.tr.set_progress(self.anim_cur)
            self.tr.enable(True)
            self.lbl_anim.config(
                text=f'动图参数：{self.plan.anim[0]} ∈ [{lo:g}, {hi:g}]')
        elif out_anim:
            self.anim_output_idx %= len(out_anim)
            self.tr.set_range(0, max(0, len(out_anim) - 1))
            self.tr.set_progress(self.anim_output_idx)
            self.tr.enable(len(out_anim) > 1)
            self.lbl_anim.config(
                text=f'动图输出：{len(out_anim)} 项循环（当前第 '
                     f'{self.anim_output_idx + 1} 项）')
        else:
            self.tr.enable(False)
            self.anim_cur = 0.0
            self.anim_output_idx = 0
            self.lbl_anim.config(text='动图参数：无（静态图）')

    def _chosen_layout(self, ncell):
        lab = self.cmb_layout.get()
        try:
            r, c = lab.split('×')
            if int(r) * int(c) >= ncell:
                return int(r), int(c)
        except (ValueError, AttributeError):
            pass
        opts = fk.layout_options(ncell)
        return opts[0] if opts else (1, 1)

    def _norm(self, data, use_log):
        if not use_log:
            return None
        try:
            arr = np.asarray(data, float)
            fin = arr[np.isfinite(arr)]
            if fin.size == 0:
                return None
            if fin.min() > 0:
                return LogNorm(vmin=max(fin.min(), 1e-12), vmax=fin.max())
            m = float(np.abs(fin).max()) or 1.0
            return SymLogNorm(linthresh=m * 1e-3, vmin=-m, vmax=m)
        except (ValueError, TypeError):
            return None

    def _annotate_matrix(self, ax, data, im):
        try:
            arr = np.asarray(data, float)
        except (ValueError, TypeError):
            return
        if arr.ndim != 2 or arr.size > 144:
            return
        rows, cols = arr.shape
        pos = ax.get_position()
        fw = max(1.0, self.fig.bbox.width)
        fh = max(1.0, self.fig.bbox.height)
        if min(pos.width * fw / cols, pos.height * fh / rows) < 18:
            return
        for i in range(rows):
            for j in range(cols):
                value = arr[i, j]
                if not np.isfinite(value):
                    continue
                rgba = im.cmap(im.norm(value))
                lum = 0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2]
                color = '#111111' if lum > 0.55 else '#ffffff'
                ax.text(j, i, f'{value:.3g}', ha='center', va='center',
                        fontsize=7, color=color)

    def _draw_panel(self, ax, panel, color, label='', xarr=None, xpair=None):
        kind = panel['kind']
        data = panel['data']
        if kind == 'line':
            arr = np.asarray(data, float)
            if xpair is not None:
                x, y = (np.asarray(v, float) for v in xpair)
                if arr.ndim == 2 and arr.shape == (y.size, x.size):
                    artist = ax.plot_surface(
                        x, y, arr, cmap=self.inp_cmap, linewidth=0,
                        antialiased=False, shade=True)
                    ax.set_xlabel(self._x_label(0), fontsize=8)
                    ax.set_ylabel(self._x_label(1), fontsize=8)
                    ax.set_zlabel(label or 'f(x,y)', fontsize=8)
                    return artist
                if arr.ndim == 1 and arr.size == x.size == y.size:
                    artist, = ax.plot(x, y, arr, color=color, lw=1.6,
                                      label=label or None)
                    ax.set_xlabel(self._x_label(0), fontsize=8)
                    ax.set_ylabel(self._x_label(1), fontsize=8)
                    ax.set_zlabel('f(x,y)', fontsize=8)
                    return artist
            x = xarr if xarr is not None and xarr.size == arr.size \
                else np.arange(arr.size)
            artist, = ax.plot(x, arr, color=color, lw=1.6,
                              label=label or None, zorder=3)
            if arr.size:
                ax.set_xlim(float(x[0]), float(x[-1]))
            return artist
        if kind == 'image':
            arr = np.asarray(data)
            color_image = arr.ndim == 3 and arr.shape[-1] in (3, 4)
            if xpair is not None and arr.ndim == 2 and not color_image:
                x, y = (np.asarray(v, float) for v in xpair)
                if arr.shape == (y.size, x.size):
                    artist = ax.plot_surface(
                        x, y, arr, cmap=self.inp_cmap,
                        norm=self._norm(arr, self.inp_log), linewidth=0,
                        antialiased=False, shade=True)
                    ax.set_xlabel(self._x_label(0), fontsize=8)
                    ax.set_ylabel(self._x_label(1), fontsize=8)
                    ax.set_zlabel(label or 'f(x,y)', fontsize=8)
                    return artist
            artist = ax.imshow(
                arr, cmap=None if color_image else self.inp_cmap,
                norm=None if color_image else self._norm(arr, self.inp_log),
                aspect='equal' if getattr(self, 'inp_equal', True) else 'auto',
                interpolation='nearest')
            ax.set_xlabel('Column index')
            ax.set_ylabel('Row index')
            if not color_image and getattr(self, 'inp_annotate', True):
                self._annotate_matrix(ax, arr, artist)
            return artist
        ax.axis('off')
        text = f'{panel["data"]:g}' if kind == 'scalar' else str(data)[:220]
        artist = ax.text(0.5, 0.5, text, ha='center', va='center',
                         fontsize=18 if kind == 'scalar' else 9,
                         color=color if kind == 'scalar' else '#b00020',
                         wrap=True, transform=ax.transAxes)
        return artist

    def _x_label(self, index):
        keys = getattr(self, '_active_xkeys', ())
        return keys[index] if index < len(keys) else ('X', 'Y')[index]

    def _frame(self, inp, anim_val):
        spec, fn, plan = self.spec, self.fn, self.plan
        cells = plan.cells if plan.cells else [{}]
        curves = plan.curves if plan.curves else [{}]
        arrays = fk.gen_inputs(spec, inp['opts'], inp['seed'])
        xkeys = inp['xkeys']
        call_arrays = arrays
        if len(xkeys) == 2:
            first, second = (np.asarray(arrays[k], float) for k in xkeys)
            xx, yy = np.meshgrid(first, second)
            call_arrays = dict(arrays)
            call_arrays[xkeys[0]], call_arrays[xkeys[1]] = xx, yy
        grid, error = [], None
        for cell in cells:
            row = []
            for curve in curves:
                fr = fk.compute_frame(
                    spec, fn, inp['opts'], plan, cell, curve, anim_val,
                    out_mode=inp['mode'], seed=inp['seed'], show_inputs=False,
                    arrays=call_arrays)
                keep = set(inp['output_indices'])
                row.append([(i, p) for i, p in enumerate(fr['outputs'])
                            if i in keep])
                if error is None:
                    error = fr['error']
            grid.append(row)
        shown = []
        for key in inp['shown_keys']:
            if key in arrays:
                shown += fk.classify_output(arrays[key], key)
        xarr = np.asarray(arrays[xkeys[0]], float) if len(xkeys) == 1 else None
        xpair = tuple(np.asarray(arrays[k], float) for k in xkeys) \
            if len(xkeys) == 2 else None
        sub_keys = [p for p, _ in plan.sub]
        line_keys = [p for p, _ in plan.line]
        return dict(
            grid=grid, shown=shown, xarr=xarr, xpair=xpair, xkeys=xkeys,
            error=error, ncell=len(cells), ncurve=len(curves),
            cell_titles=[fk.label_of(c, sub_keys) for c in cells],
            curve_labels=[fk.label_of(c, line_keys) for c in curves])

    def _record_groups(self, records, inp):
        multi, subs, anim = [], [], []
        for index, panel in records:
            role = inp['output_roles'].get(index, OUT_LINE)
            if role == OUT_LINE:
                multi.append((index, panel))
            elif role == OUT_ANIM:
                anim.append((index, panel))
            else:
                subs.append((index, panel))
        groups = []
        if multi:
            groups.append(('multi', multi))
        if anim:
            if self.plan and self.plan.has_anim:
                groups.extend(('sub', [record]) for record in anim)
            else:
                index = self.anim_output_idx % len(anim)
                groups.append(('anim', [anim[index]]))
        groups.extend(('sub', [record]) for record in subs)
        return groups or [('sub', [])]

    def _paint(self, anim_val, fr, inp):
        self.inp_cmap = inp['cmap']
        self.inp_log = inp['log']
        self.inp_annotate = inp.get('annotate', True)
        self.inp_equal = inp.get('equal', True)
        self._active_xkeys = fr['xkeys']
        xarr, xpair = fr['xarr'], fr['xpair']
        n_in, n_out = len(fr['shown']), fr['ncell']
        groups = self._record_groups(fr['grid'][0][0], inp) if n_out else []
        self.current_panels = [p for _, p in fr['grid'][0][0]] if n_out else []
        self._sync_display_controls()
        total = n_in + n_out * max(1, len(groups))
        rows, cols = self._chosen_layout(total)
        self.fig.clear()
        gs = self.fig.add_gridspec(rows, cols, hspace=0.55, wspace=0.28,
                                   left=0.07, right=0.96, top=0.9,
                                   bottom=0.08)
        seq = [('in', panel, 0, 0) for panel in fr['shown']]
        for ci in range(n_out):
            for gi, group in enumerate(groups or [('sub', [])]):
                seq.append(('out', ci, gi, group))
        images = []
        for slot, (kind, item, gi, group) in enumerate(seq):
            r, c = divmod(slot, cols)
            if r >= rows:
                break
            is_out = kind == 'out'
            projection = '3d' if is_out and len(fr['xkeys']) == 2 else None
            ax = self.fig.add_subplot(gs[r, c], projection=projection)
            if not is_out:
                self._draw_panel(ax, item, '#555555')
                ax.set_title(f'Input {item["label"]}', fontsize=8)
                continue
            panels_row = fr['grid'][item]
            records = []
            for cj, row in enumerate(panels_row):
                color = CURVE_COLORS[cj % len(CURVE_COLORS)]
                curve_lab = fr['curve_labels'][cj] \
                    if cj < len(fr['curve_labels']) else ''
                for rec in row:
                    records.append((cj, color, curve_lab, rec))
            legend_ready = False
            line_count = 0
            if group[0] == 'multi':
                for cj, color, curve_lab, (index, panel) in records:
                    if inp['output_roles'].get(index) != OUT_LINE:
                        continue
                    if panel['kind'] == 'line':
                        line_count += 1
                        legend_ready = True
                    out_lab = self._output_label(index)
                    label = ' | '.join(v for v in (out_lab, curve_lab) if v)
                    artist = self._draw_panel(
                        ax, panel, color, label=label, xarr=xarr, xpair=xpair)
                    if (panel['kind'] == 'image' and artist is not None
                            and np.asarray(panel['data']).ndim == 2
                            and inp.get('colorbar', True)):
                        images.append((ax, artist))
            else:
                wanted = group[1][0][0] if group[1] else None
                for cj, color, curve_lab, (index, panel) in records:
                    if index != wanted:
                        continue
                    out_lab = self._output_label(index)
                    label = ' | '.join(v for v in (out_lab, curve_lab) if v)
                    artist = self._draw_panel(
                        ax, panel, color, label=label, xarr=xarr, xpair=xpair)
                    if (panel['kind'] == 'image' and artist is not None
                            and np.asarray(panel['data']).ndim == 2
                            and inp.get('colorbar', True)):
                        images.append((ax, artist))
            cell_title = fr['cell_titles'][item] \
                if item < len(fr['cell_titles']) else ''
            title = cell_title or self.func_key
            if group[0] != 'multi' and group[1]:
                title = ' | '.join(v for v in
                                   (self._output_label(group[1][0][0]), title)
                                   if v)
            ax.set_title(title, fontsize=9)
            if len(fr['xkeys']) == 1 and self.out_kind == 'line':
                ax.set_xlabel(fr['xkeys'][0], fontsize=8)
            if group[0] == 'multi' and legend_ready and line_count > 1:
                ax.legend(fontsize=7, loc='best')
        if len(images) == 1:
            self.fig.colorbar(images[0][1], ax=images[0][0], shrink=0.85,
                              pad=0.02)
        idx_note = '  [Warning] ' + str(fr['error'])[:40] if fr['error'] else ''
        anim_txt = (f'   Animation {self.plan.anim[0]} = {anim_val:g}'
                    if self.plan and self.plan.has_anim else '')
        if not anim_txt and self._output_anim_indices(inp):
            anim_txt = f'   Animated output {self.anim_output_idx + 1}'
        xtxt = (f'   X coordinate {fr["xkeys"][0]}'
                if len(fr['xkeys']) == 1
                else ('   3D ' + ' x '.join(fr['xkeys'])
                      if len(fr['xkeys']) == 2 else ''))
        self.fig.suptitle(f'{self.spec.dotted} Test'
                          f'{xtxt}{anim_txt}{idx_note}', fontsize=12)
        self.canvas.draw_idle()
        self._update_info()

    def _update_info(self):
        sp = self.spec
        roles = {k: r['role_cmb'].get() for k, r in self._rows.items()}
        arg_txt = '  '.join(
            f'{a.key}→{roles.get(a.key, "?")}' for a in sp.args) or '无'
        kinds = []
        if self.plan and self.plan.sub:
            kinds.append('子图:' + ','.join(p for p, _ in self.plan.sub))
        if self.plan and self.plan.line:
            kinds.append('多线:' + ','.join(p for p, _ in self.plan.line))
        if self.plan and self.plan.has_anim:
            kinds.append('动图:' + self.plan.anim[0])
        out_roles = [f'{self._output_label(i)}→'
                     f'{self.output_role_vars[i].get()}'
                     for i, var in enumerate(self.output_vars) if var.get()]
        if out_roles:
            kinds.append('输出:' + ','.join(out_roles))
        self.info.set(
            f'{sp.name}   [{sp.category} · {sp.sub}]   ({sp.kind})\n'
            f'调用：{self.provider.__name__}.{sp.dotted}\n'
            f'角色：{arg_txt}\n'
            f'输出范式：{self.out_kind}   方案：'
            f'{", ".join(kinds) if kinds else "全静态"}\n'
            f'布局 {self.cmb_layout.get()}')

    def start(self, reverse=False):
        param_anim = self.plan and self.plan.has_anim
        out_anim = [] if param_anim else self._output_anim_indices()
        if not (param_anim or out_anim) or self.playing:
            return
        self._snap = self._snap_inputs()
        self._direction = -1 if reverse else 1
        self._anim_idx = ANIM_STEPS - 1 if reverse else 0
        self.playing = True
        self.tr.set_playing(True)
        self._drv.start()

    def pause(self):
        self.playing = False
        self.tr.set_playing(False)
        self._drv.stop()

    def _step_compute(self):
        if self.plan and self.plan.has_anim:
            _p, lo, hi = self.plan.anim
            t = self._anim_idx / (ANIM_STEPS - 1)
            val = lo + t * (hi - lo)
            self._anim_idx = (self._anim_idx + self._direction) % ANIM_STEPS
            return val, self._frame(self._snap, val)
        indices = self._output_anim_indices(self._snap)
        self.anim_output_idx = (self.anim_output_idx + self._direction) % max(1, len(indices))
        return float(self.anim_output_idx), self._frame(self._snap, 0.0)

    def _step_apply(self, result):
        if result is None:
            self.pause()
            return
        val, fr = result
        if self.plan and self.plan.has_anim:
            self.anim_cur = val
        else:
            self.anim_output_idx = int(round(val))
        self.tr.set_progress(val)
        self._paint(val, fr, self._snap)

    def _nudge(self, delta):
        if self.plan and self.plan.has_anim:
            _p, lo, hi = self.plan.anim
            self.pause()
            self.anim_cur = max(lo, min(hi, self.anim_cur + delta * (hi - lo)))
            self.tr.set_progress(self.anim_cur)
        else:
            indices = self._output_anim_indices()
            if not indices:
                return
            self.pause()
            self.anim_output_idx = (self.anim_output_idx + int(delta > 0)
                                    - int(delta < 0)) % len(indices)
            self.tr.set_progress(self.anim_output_idx)
        self.redraw()

    def step_forward(self):
        self._nudge(1.0 / 40)

    def step_backward(self):
        self._nudge(-1.0 / 40)

    def reset_anim(self):
        if self.plan and self.plan.has_anim:
            self.pause()
            self.anim_cur = self.plan.anim[1]
            self.tr.set_progress(self.anim_cur)
        elif self._output_anim_indices():
            self.pause()
            self.anim_output_idx = 0
            self.tr.set_progress(0)
        else:
            return
        self.redraw()

    def _on_anim_slide(self, value):
        v = float(value)
        if self.plan and self.plan.has_anim:
            if abs(v - self.anim_cur) < 1e-9:
                return
            self.pause()
            self.anim_cur = v
        else:
            indices = self._output_anim_indices()
            if not indices:
                return
            self.pause()
            self.anim_output_idx = int(round(v)) % len(indices)
        self.redraw()

    def _on_anim_range(self, lo, hi):
        if not (self.plan and self.plan.has_anim):
            return
        row = self._rows.get(self.plan.anim[0])
        if row is not None and row.get('ent') is not None:
            row['ent'].delete(0, tk.END)
            row['ent'].insert(0, f'{lo:g},{hi:g}')
        self.anim_cur = lo
        self._apply_params(silent=True)

    def _toggle_play(self, _event=None):
        self.pause() if self.playing else self.start()

    def _toggle_play_reverse(self):
        self.pause() if self.playing else self.start(reverse=True)

    def _input_expr(self, key, opts, inp):
        gen = opts.get('gen', inp.gen)
        n = int(opts.get('n', inp.n))
        lo, hi = opts.get('range', inp.range)
        shape = tuple(opts.get('shape', inp.shape))
        if gen == 'image':
            if opts.get('path'):
                return f'np.array(Image.open({opts["path"]!r}).copy())'
            source = opts.get('image', inp.default)
            tool, rel = source.split('/', 1)
            return (f'np.array(Image.open(resource_path({tool!r}, {rel!r})).copy())')
        if inp.kind == fk.IN1:
            if gen == 'arange':
                step = max((hi - lo) / n, 1e-9)
                return f'np.arange({lo!r}, {hi!r}, {step!r})'
            if gen == 'random':
                return f'rng.uniform({lo!r}, {hi!r}, {n})'
            if gen == 'randint':
                return f'rng.integers({int(lo)}, {int(hi)}, {n})'
            if gen == 'randn':
                return f'rng.standard_normal({n})'
            if gen == 'ones':
                return f'np.ones({n})'
            if gen == 'ramp':
                return f'np.linspace(0.0, 1.0, {n}) * {hi - lo!r} + {lo!r}'
            return f'np.linspace({lo!r}, {hi!r}, {n})'
        if gen == 'grid':
            return (f'np.meshgrid(np.linspace({lo!r}, {hi!r}, {shape[1]}),'
                    f' np.linspace({lo!r}, {hi!r}, {shape[0]}))[0]')
        if gen == 'random':
            return f'rng.uniform({lo!r}, {hi!r}, {shape!r})'
        if gen == 'randint':
            return f'rng.integers({int(lo)}, {int(hi)}, {shape!r})'
        if gen == 'randn':
            return f'rng.standard_normal({shape!r})'
        if gen == 'eye':
            return f'np.eye({max(shape)})'
        if gen == 'ones':
            return f'np.ones({shape!r})'
        if gen == 'ramp':
            return (f'np.linspace(0.0, 1.0, {shape[0]})[:, None] + '
                    f'np.linspace(0.0, 1.0, {shape[1]})[None, :]')
        return (f'np.meshgrid(np.linspace({lo!r}, {hi!r}, {shape[1]}),'
                f' np.linspace({lo!r}, {hi!r}, {shape[0]}))[0]')


class CodeMixin:
    def test_code(self):
        inp = self._snap_inputs()
        plan = self._collect()
        provider_file = getattr(self.provider, '__file__', None)
        here = (pathlib.Path(provider_file).resolve().parent if provider_file
                else pathlib.Path(__file__).resolve().parent.parent / 'FuncTest')
        project_root = next((p for p in (here, *here.parents)
                             if (p / 'utils' / 'kits').is_dir()), here.parents[2])
        cell = plan.cells[0] if plan.cells else {}
        curve = plan.curves[0] if plan.curves else {}
        merged = fk.merged_vals(plan, cell, curve, self.anim_cur)
        lines = [
            'import sys',
            f"sys.path.insert(0, {str(project_root / 'utils' / 'kits')!r})",
            f"sys.path.insert(0, {str(here)!r})",
            'import numpy as np',
            'from PIL import Image',
            'from resourceKit import resource_path',
            f'import {self.provider.__name__} as provider',
            'import funcKit as fk',
            '',
            f"spec = provider.spec({self.func_key!r})",
            f"fn = provider.resolve_fn({self.func_key!r})",
            f'rng = np.random.default_rng({inp["seed"]})',
        ]
        pos, kw = [], {}
        for arg in self.spec.args:
            if arg.role == 'in':
                expr = self._input_expr(arg.key, inp['opts'].get(arg.key, {}),
                                        self.spec.inputs[arg.key])
                if len(self.spec.inputs) > 1:
                    lines.append(f'{arg.key} = {expr}')
                    expr = arg.key
            else:
                expr = repr(merged.get(arg.key,
                                       self.spec.params[arg.key].default))
            if arg.kind == 'pos':
                pos.append(expr)
            else:
                kw[arg.arg] = expr
        if len(inp['xkeys']) == 2:
            first, second = inp['xkeys']
            lines.append(f'{first}, {second} = np.meshgrid({first}, {second})')
        args = list(pos) + [f'{k}={v}' for k, v in kw.items()]
        lines.append(f'result = fn({", ".join(args)})')
        lines.append('panels = fk.classify_output(result)')
        for i in inp['output_indices']:
            lines.append(f'print({self._output_label(i)!r}, panels[{i}]["data"])')
        return '\n'.join(lines) + '\n'

    def show_test_code(self):
        code = self.test_code()
        if getattr(self, '_code_top', None) is not None \
                and self._code_top.winfo_exists():
            self._code_top.lift()
            self._code_text.delete('1.0', tk.END)
            self._code_text.insert('1.0', code)
            return
        top = self._code_top = tk.Toplevel(self.root)
        top.title(f'测试代码 — {self.provider.__name__}.{self.func_key}')
        top.geometry('780x560')
        top.minsize(560, 360)
        top.transient(self.root)
        txt = self._code_text = ScrolledText(top, font=('Consolas', 9),
                                             wrap=tk.NONE)
        txt.pack(fill=tk.BOTH, expand=True, padx=8, pady=(8, 4))
        txt.insert('1.0', code)
        bar = ttk.Frame(top, padding=(8, 4, 8, 8))
        bar.pack(fill=tk.X)

        def copy_code():
            self.root.clipboard_clear()
            self.root.clipboard_append(txt.get('1.0', tk.END))

        def save_code():
            dest = filedialog.asksaveasfilename(
                title='保存测试代码', defaultextension='.py',
                initialfile=f'{self.provider.__name__}_{self.func_key}_test.py',
                filetypes=[('Python 脚本', '*.py')])
            if dest:
                pathlib.Path(dest).write_text(txt.get('1.0', tk.END),
                                              encoding='utf-8')

        ttk.Button(bar, text='复制', command=copy_code).pack(side=tk.LEFT)
        ttk.Button(bar, text='保存…', command=save_code).pack(
            side=tk.LEFT, padx=(6, 0))
        ttk.Button(bar, text='关闭', command=top.destroy).pack(side=tk.RIGHT)
