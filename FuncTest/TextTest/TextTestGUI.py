# -*- coding: utf-8 -*-
"""TextTestView — 独立的函数用例执行与结构化文本结果工作台。"""
import ast
import pathlib
import pprint
import sys
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'TextTestCore'))
import funcKit as fk
import themeKit
from uiKit import HelpButton, async_call, apply_theme
import TextTest

GENS_1D = ('linspace', 'arange', 'random', 'randn', 'randint', 'ones', 'ramp')
GENS_2D = ('random', 'randn', 'randint', 'grid', 'eye', 'ones', 'ramp')
FIXED, COMBO = '固定值', '组合用例'
MAX_CASES = 4096


def _token(text):
    text = text.strip()
    low = text.lower()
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
    if text[:1] in ('[', '(', '{'):
        try:
            return ast.literal_eval(text)
        except (ValueError, SyntaxError):
            pass
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def parse_values(text):
    text = text.strip()
    if text[:1] in ('[', '(', '{'):
        return [_token(text)]
    parts = [p.strip() for p in text.replace('，', ',').split(',') if p.strip()]
    if not parts:
        raise ValueError('至少需要一个值')
    return [_token(p) for p in parts]


def default_text(value):
    if isinstance(value, (list, tuple, dict)):
        return repr(value)
    if isinstance(value, (float, np.floating)):
        return f'{float(value):g}'
    return str(value)


def format_value(value, preview=16):
    if isinstance(value, np.ndarray):
        dtype = str(value.dtype)
        lines = [f'ndarray shape={value.shape} dtype={dtype} size={value.size}']
        if value.size == 0:
            lines.append('empty')
            return '\n'.join(lines)
        flat = value.ravel()
        try:
            sample = np.array2string(flat[:preview], precision=8, separator=', ')
        except (TypeError, ValueError):
            sample = pprint.pformat(flat[:preview].tolist(), width=100)
        lines.append('preview: ' + sample + (' ...' if flat.size > preview else ''))
        if np.issubdtype(value.dtype, np.number):
            finite = value[np.isfinite(value)]
            lines.append(f'finite: {finite.size}/{value.size}')
            if finite.size:
                if np.iscomplexobj(finite):
                    mag = np.abs(finite)
                    lines.append(f'|z| min={mag.min():.10g} max={mag.max():.10g} '
                                 f'mean={mag.mean():.10g}')
                else:
                    lines.append(f'min={finite.min():.10g} max={finite.max():.10g} '
                                 f'mean={finite.mean():.10g} std={finite.std():.10g}')
        return '\n'.join(lines)
    if isinstance(value, dict):
        return '{\n' + '\n'.join(
            f'  {key!r}: {format_value(item, preview).replace(chr(10), chr(10) + "  ")}'
            for key, item in value.items()) + '\n}'
    if isinstance(value, (list, tuple)):
        opening, closing = ('[', ']') if isinstance(value, list) else ('(', ')')
        return opening + '\n' + '\n'.join(
            f'  [{i}] {format_value(item, preview).replace(chr(10), chr(10) + "  ")}'
            for i, item in enumerate(value)) + '\n' + closing
    if isinstance(value, (float, np.floating)):
        return f'{float(value):.15g}'
    if isinstance(value, (complex, np.complexfloating)):
        return repr(complex(value))
    return str(value)


def _output_label(spec, panels, index):
    labels = (spec.returns or {}).get('labels') or []
    if index < len(labels):
        return str(labels[index])
    if index < len(panels):
        return panels[index].get('label') or f'Output {index + 1}'
    return f'Output {index + 1}'


def run_cases(spec, fn, input_opts, plan, seed, selected):
    rng = np.random.default_rng(int(seed))
    arrays = fk.gen_inputs(spec, input_opts, seed)
    cases = []
    for index, cell in enumerate(plan.cells):
        started = time.perf_counter()
        try:
            merged = fk.merged_vals(plan, cell, {}, 0.0)
            pos, kw = fk.build_args(spec, fn, input_opts, merged, rng,
                                    arrays=arrays)
            value = fn(*pos, **kw)
            panels = fk.classify_output(value)
            outputs = [(i, panel) for i, panel in enumerate(panels)
                       if i in selected]
            cases.append(dict(index=index, cell=cell, outputs=outputs,
                              error=None, elapsed=time.perf_counter() - started))
        except Exception as exc:                        # noqa: BLE001
            cases.append(dict(index=index, cell=cell, outputs=[], error=exc,
                              elapsed=time.perf_counter() - started))
    return dict(cases=cases, arrays=arrays, seed=seed,
                elapsed=sum(case['elapsed'] for case in cases))


def build_report(provider, spec, fn, plan, result):
    title = f'{spec.name}  [{spec.category} / {spec.sub}]'
    lines = [title, '=' * len(title),
             f'Provider: {provider.__name__}', f'Call: {spec.dotted}',
             f'Plan: {len(plan.cells)} case(s), seed={result["seed"]}',
             f'Elapsed: {result["elapsed"]:.6f} s', '']
    failed = 0
    for case in result['cases']:
        params = fk.label_of(case['cell'], [name for name, _ in plan.sub])
        lines.append(f'CASE {case["index"] + 1:03d}' + (f' | {params}' if params else ''))
        lines.append('-' * 72)
        if case['error'] is not None:
            failed += 1
            lines.append(f'ERROR {type(case["error"]).__name__}: {case["error"]}')
        else:
            lines.append(f'Call time: {case["elapsed"]:.6f} s')
            if not case['outputs']:
                lines.append('(no selected output)')
            for index, panel in case['outputs']:
                label = _output_label(spec, [panel], index)
                lines.append(f'{label}  <{panel["kind"]}>')
                lines.append(format_value(panel['data']))
        lines.append('')
    lines.append('INPUTS')
    lines.append('-' * 72)
    for key, value in result['arrays'].items():
        lines.append(f'{key}:')
        lines.append('  ' + format_value(value).replace('\n', '\n  '))
    lines.extend(['', f'SUMMARY: {len(result["cases"]) - failed} passed, {failed} failed'])
    return '\n'.join(lines) + '\n'


class TextTestApp:
    window_title = 'TextTest — 函数用例与结构化结果'
    window_geometry = '1240x840'
    window_minsize = (1060, 680)

    def __init__(self, root, providers, script=None):
        self.root = root
        root.title(self.window_title)
        root.geometry(self.window_geometry)
        root.minsize(*self.window_minsize)
        self.providers = tuple(providers)
        self.provider = next((m for m in self.providers
                              if m.__name__ == script), self.providers[0])
        self.catalog = self.provider.catalog()
        self.main_class = self.catalog[0][0]
        self.sub_class = None
        self.func_key = None
        self.spec = None
        self.fn = None
        self.plan = None
        self.probe_panels = []
        self.output_vars = []
        self._rows = {}
        self._generation = 0
        self._last_snapshot = None
        self._build_ui()
        self._on_main_changed()
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        root.bind('<F5>', lambda _event: self.run_tests())

    def _build_ui(self):
        left = ttk.Frame(self.root, width=455, padding=(10, 10, 8, 10))
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)
        host = ttk.Frame(self.root, padding=(4, 10, 10, 10))
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        box = ttk.LabelFrame(left, text=' 测试用例 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 7))
        self._provider_by_label = {
            getattr(mod, 'SCRIPT_INFO', {}).get('label', mod.__name__): mod
            for mod in self.providers}
        for row, label in enumerate(('脚本', '主类', '子类', '函数')):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky='w', pady=2)
        self.cmb_script = ttk.Combobox(
            box, state='readonly', values=list(self._provider_by_label))
        self.cmb_script.set(getattr(self.provider, 'SCRIPT_INFO', {}).get(
            'label', self.provider.__name__))
        self.cmb_main = ttk.Combobox(box, state='readonly',
                                     values=[name for name, _ in self.catalog])
        self.cmb_main.set(self.main_class)
        self.cmb_sub = ttk.Combobox(box, state='readonly')
        self.cmb_func = ttk.Combobox(box, state='readonly')
        for row, combo in enumerate((self.cmb_script, self.cmb_main,
                                     self.cmb_sub, self.cmb_func)):
            combo.grid(row=row, column=1, sticky='ew', padx=(8, 0), pady=2)
        self.cmb_script.bind('<<ComboboxSelected>>', self._on_script_changed)
        self.cmb_main.bind('<<ComboboxSelected>>', self._on_main_changed)
        self.cmb_sub.bind('<<ComboboxSelected>>', self._on_sub_changed)
        self.cmb_func.bind('<<ComboboxSelected>>', self._on_func_changed)
        box.columnconfigure(1, weight=1)

        actions = ttk.Frame(left)
        actions.pack(fill=tk.X, pady=(0, 7))
        self.btn_run = ttk.Button(actions, text='运行用例 (F5)',
                                  command=self.run_tests)
        self.btn_run.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(actions, text='重置', command=self._reset_params).pack(
            side=tk.LEFT, padx=(6, 0))
        ttk.Button(actions, text='生成代码', command=self.show_code).pack(
            side=tk.LEFT, padx=(6, 0))

        box = ttk.LabelFrame(left, text=' 参数与输入 ', padding=8)
        box.pack(fill=tk.BOTH, expand=True, pady=(0, 7))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(head, text='按函数签名顺序').pack(side=tk.LEFT)
        HelpButton(head, self._parameter_help(), title='TextTest 参数帮助').pack(
            side=tk.RIGHT)
        wrap = ttk.Frame(box)
        wrap.pack(fill=tk.BOTH, expand=True)
        self.param_canvas = tk.Canvas(wrap, highlightthickness=0, height=190)
        scroll = ttk.Scrollbar(wrap, orient=tk.VERTICAL,
                               command=self.param_canvas.yview)
        self.param_canvas.configure(yscrollcommand=scroll.set)
        self.param_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.param_frame = ttk.Frame(self.param_canvas)
        self.param_window = self.param_canvas.create_window(
            (0, 0), window=self.param_frame, anchor='nw')
        self.param_frame.bind('<Configure>', lambda _event:
                              self.param_canvas.configure(
                                  scrollregion=self.param_canvas.bbox('all')))
        self.param_canvas.bind('<Configure>', lambda event:
                               self.param_canvas.itemconfigure(
                                   self.param_window, width=event.width))
        self.param_canvas.bind('<MouseWheel>', self._on_wheel)

        box = ttk.LabelFrame(left, text=' 输出与执行 ', padding=8)
        box.pack(fill=tk.X)
        self.output_frame = ttk.Frame(box)
        self.output_frame.pack(fill=tk.X)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(row, text='随机种子').pack(side=tk.LEFT)
        self.seed_var = tk.StringVar(value='0')
        ttk.Entry(row, textvariable=self.seed_var, width=9).pack(
            side=tk.LEFT, padx=(6, 0))
        self.case_var = tk.StringVar(value='1 个用例')
        ttk.Label(row, textvariable=self.case_var).pack(side=tk.RIGHT)
        self.info = ttk.Label(left, text='', justify=tk.LEFT,
                              wraplength=430, foreground='#5f6b7a')
        self.info.pack(fill=tk.X, pady=(7, 0))

        out_box = ttk.LabelFrame(host, text=' 结构化结果 ', padding=8)
        out_box.pack(fill=tk.BOTH, expand=True)
        bar = ttk.Frame(out_box)
        bar.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value='就绪')
        ttk.Label(bar, textvariable=self.status_var).pack(side=tk.LEFT)
        ttk.Button(bar, text='复制', command=self.copy_result).pack(side=tk.RIGHT)
        ttk.Button(bar, text='保存结果', command=self.save_result).pack(
            side=tk.RIGHT, padx=(0, 6))
        theme = getattr(self.root, '_tkatomic_theme', None)
        ui = (theme or {'ui': themeKit.BASE_UI})['ui']
        self.text_result = ScrolledText(
            out_box, wrap=tk.WORD, font=(ui['font'], 10), padx=12, pady=10,
            bg=ui['surface'], fg=ui['text'], insertbackground=ui['text'])
        self.text_result.pack(fill=tk.BOTH, expand=True)
        self.text_result.tag_configure('heading', font=(ui['font'], 12, 'bold'))
        self.text_result.tag_configure('case', font=(ui['font'], 10, 'bold'),
                                       foreground=ui['accent'])
        self.text_result.tag_configure('error', foreground='#b00020')
        self._set_result('选择函数后按 F5 运行；结果按用例分组，数组显示类型、形状、统计与前 16 项预览。')

    @staticmethod
    def _parameter_help():
        return (
            '标量参数支持“固定值”和“组合用例”。组合参数用中英文逗号分隔，'
            '多个组合参数取笛卡尔积；None/True/False/inf 可直接输入。\n\n'
            '数组输入选择生成方式、点数或形状、范围与随机种子。一次运行只生成'
            '一份输入，全部用例复用，保证比较条件一致。\n\n'
            '输出按实际返回结构递归展开，可勾选；复数保持原值，不转换为模。'
            '字符串、标量和容器完整显示，大数组仅预览前 16 项并给出统计。')

    def _on_script_changed(self, _event=None):
        label = self.cmb_script.get()
        self.provider = self._provider_by_label.get(label, self.providers[0])
        self.catalog = self.provider.catalog()
        self.main_class = self.catalog[0][0]
        self.sub_class = None
        self.cmb_main['values'] = [name for name, _ in self.catalog]
        self.cmb_main.set(self.main_class)
        self._on_main_changed()

    def _sub_map(self):
        return next((pairs for name, pairs in self.catalog
                     if name == self.main_class), self.catalog[0][1])

    def _on_main_changed(self, _event=None):
        self.main_class = self.cmb_main.get() or self.catalog[0][0]
        names = [name for name, _ in self._sub_map()]
        self.cmb_sub['values'] = names
        if names:
            self.cmb_sub.current(0)
            self.sub_class = names[0]
        self._fill_func()

    def _on_sub_changed(self, _event=None):
        self.sub_class = self.cmb_sub.get()
        self._fill_func()

    def _fill_func(self):
        keys = next((keys for name, keys in self._sub_map()
                     if name == self.sub_class), [])
        self.cmb_func['values'] = keys
        if keys:
            self.cmb_func.current(0)
            self._on_func_changed()

    def _on_func_changed(self, _event=None):
        self._generation += 1
        self.func_key = self.cmb_func.get()
        if not self.func_key:
            return
        self.spec = self.provider.spec(self.func_key)
        self.fn = self.provider.resolve_fn(self.func_key)
        self._build_rows()
        self._probe_outputs()
        self._update_case_count()
        self.info.config(text=f'{self.spec.name}  [{self.spec.category} / {self.spec.sub}]\n'
                              f'{self.provider.__name__}.{self.spec.dotted}\n'
                              f'{self.spec.doc or "无函数说明"}')
        self.root.after_idle(self.run_tests)

    def _probe_outputs(self):
        for widget in self.output_frame.winfo_children():
            widget.destroy()
        self.output_vars = []
        try:
            values = {key: ((value.default,)
                            if isinstance(value.default, (list, tuple))
                            else value.default)
                      for key, value in self.spec.params.items()}
            plan = fk.compose_plan(list(self.spec.params), {}, values)
            frame = fk.compute_frame(self.spec, self.fn, {}, plan, {}, {}, 0.0,
                                     seed=0, show_inputs=False)
            self.probe_panels = frame['outputs']
        except Exception:                                  # noqa: BLE001
            self.probe_panels = []
        panels = self.probe_panels or [dict(kind='text', label='Output 1')]
        if len(panels) == 1:
            ttk.Checkbutton(self.output_frame,
                            text=_output_label(self.spec, panels, 0),
                            variable=self._add_output(0)).pack(anchor='w')
        else:
            for index, panel in enumerate(panels):
                var = self._add_output(index)
                ttk.Checkbutton(self.output_frame,
                                text=f'{_output_label(self.spec, panels, index)} '
                                     f'<{panel["kind"]}>',
                                variable=var).pack(anchor='w')

    def _add_output(self, index):
        var = tk.BooleanVar(value=True)
        self.output_vars.append(var)
        var.trace_add('write', lambda *_args: self._update_case_count())
        return var

    def _build_rows(self):
        self._building_rows = True
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self._rows = {}
        for index, arg in enumerate(self.spec.args):
            row = ttk.Frame(self.param_frame)
            row.pack(fill=tk.X, pady=(4, 4))
            row.columnconfigure(1, weight=1)
            ttk.Label(row, text=arg.key, width=12, anchor='w').grid(
                row=0, column=0, sticky='w')
            if arg.role == 'in':
                ttk.Label(row, text=self.spec.inputs[arg.key].kind).grid(
                    row=0, column=1, sticky='w')
                controls = self._input_controls(row, arg.key)
                row.columnconfigure(1, weight=0)
                controls['frame'].grid(row=1, column=0, columnspan=2,
                                       sticky='ew', pady=(3, 0))
            else:
                ps = self.spec.params[arg.key]
                sequence = isinstance(ps.default, (list, tuple))
                role_var = tk.StringVar(value=FIXED)
                roles = (FIXED,) if sequence else (FIXED, COMBO)
                combo = ttk.Combobox(row, state='readonly', width=10,
                                     values=list(roles), textvariable=role_var)
                combo.grid(row=0, column=1, sticky='e')
                value_frame = ttk.Frame(row)
                value_frame.grid(row=1, column=0, columnspan=2,
                                 sticky='ew', pady=(3, 0))
                entry = self._scalar_value(value_frame, ps)
                controls = dict(ps=ps, role=role_var, entry=entry,
                                sequence=sequence, vframe=value_frame)
                combo.bind('<<ComboboxSelected>>',
                           lambda _event, k=arg.key, c=controls:
                           self._on_scalar_role_changed(k, c))
                role_var.trace_add('write', lambda *_args:
                                   self._update_case_count())
            self._rows[arg.key] = controls
            if index != len(self.spec.args) - 1:
                ttk.Separator(self.param_frame).pack(fill=tk.X, padx=(0, 2))
        self._bind_wheel(self.param_frame)
        self._generator_changed()
        self.param_canvas.yview_moveto(0)
        self._building_rows = False

    def _on_scalar_role_changed(self, key, controls):
        role = controls['role'].get()
        controls['entry'] = self._scalar_value(
            controls['vframe'], controls['ps'], allow_choice=role == FIXED)
        self._update_case_count()

    def _scalar_value(self, parent, ps, allow_choice=True):
        for widget in parent.winfo_children():
            widget.destroy()
        if ps.choices and allow_choice:
            values = [default_text(value) for value in ps.choices]
            combo = ttk.Combobox(parent, state='readonly', values=values)
            combo.set(default_text(ps.default))
            combo.pack(fill=tk.X, expand=True)
            return combo
        entry = ttk.Entry(parent)
        text = (','.join(default_text(value) for value in ps.choices)
                if ps.choices else default_text(ps.default))
        entry.insert(0, text)
        entry.pack(fill=tk.X, expand=True)
        entry.bind('<Return>', lambda _event: self.run_tests())
        return entry

    def _input_controls(self, parent, key):
        inp = self.spec.inputs[key]
        frame = ttk.Frame(parent)
        gens = GENS_1D if inp.kind == fk.IN1 else GENS_2D
        gen_var = tk.StringVar(value=inp.gen)
        ttk.Label(frame, text='生成').grid(row=0, column=0, sticky='w')
        combo = ttk.Combobox(frame, state='readonly', width=11, values=gens,
                             textvariable=gen_var)
        combo.grid(row=0, column=1, sticky='w', padx=(4, 8))
        gen_var.trace_add('write', self._generator_changed)
        controls = dict(frame=frame, gen=gen_var)
        if inp.kind == fk.IN1:
            ttk.Label(frame, text='点数').grid(row=0, column=2, sticky='w')
            n_var = tk.StringVar(value=str(inp.n))
            ttk.Entry(frame, textvariable=n_var, width=7).grid(
                row=0, column=3, sticky='w', padx=(4, 8))
            controls['n'] = n_var
        else:
            ttk.Label(frame, text='形状').grid(row=0, column=2, sticky='w')
            rows = tk.StringVar(value=str(inp.shape[0]))
            cols = tk.StringVar(value=str(inp.shape[1]))
            ttk.Entry(frame, textvariable=rows, width=5).grid(
                row=0, column=3, sticky='w', padx=(4, 2))
            ttk.Label(frame, text='×').grid(row=0, column=4)
            ttk.Entry(frame, textvariable=cols, width=5).grid(
                row=0, column=5, sticky='w', padx=(2, 8))
            controls['shape'] = (rows, cols)
        lo_var = tk.StringVar(value=default_text(inp.range[0]))
        hi_var = tk.StringVar(value=default_text(inp.range[1]))
        ttk.Label(frame, text='范围').grid(row=1, column=0, sticky='w', pady=(4, 0))
        lo_entry = ttk.Entry(frame, textvariable=lo_var, width=9)
        lo_entry.grid(row=1, column=1, sticky='w', padx=(4, 0), pady=(4, 0))
        ttk.Label(frame, text='~').grid(row=1, column=2, pady=(4, 0))
        hi_entry = ttk.Entry(frame, textvariable=hi_var, width=9)
        hi_entry.grid(row=1, column=3, sticky='w', padx=(4, 0), pady=(4, 0))
        controls.update(lo=lo_var, hi=hi_var, lo_entry=lo_entry,
                        hi_entry=hi_entry)
        controls['combo'] = combo
        self._generator_changed()
        return controls

    def _generator_changed(self, *_args):
        for controls in self._rows.values():
            if 'gen' not in controls:
                continue
            disabled = controls['gen'].get() in ('ones', 'eye')
            controls['lo_entry'].config(state='disabled' if disabled else 'normal')
            controls['hi_entry'].config(state='disabled' if disabled else 'normal')

    def _snapshot(self):
        opts = {}
        for arg in self.spec.args:
            if arg.role != 'in':
                continue
            key = arg.key
            controls = self._rows[key]
            data = dict(gen=controls['gen'].get())
            if 'n' in controls:
                data['n'] = max(1, int(controls['n'].get()))
            if 'shape' in controls:
                data['shape'] = (max(1, int(controls['shape'][0].get())),
                                 max(1, int(controls['shape'][1].get())))
            lo, hi = float(controls['lo'].get()), float(controls['hi'].get())
            if lo < hi:
                data['range'] = (lo, hi)
            opts[key] = data
        keys = [arg.key for arg in self.spec.args if arg.role == 'param']
        roles, values = {}, {}
        for key in keys:
            controls = self._rows[key]
            role = controls['role'].get()
            roles[key] = 'sub' if role == COMBO else 'static'
            raw = parse_values(controls['entry'].get())
            values[key] = raw if role == COMBO else (raw[0],)
        plan = fk.compose_plan(keys, roles, values)
        if len(plan.cells) > MAX_CASES:
            raise ValueError(f'组合用例过多（{len(plan.cells)}），上限为 {MAX_CASES}')
        return dict(opts=opts, roles=roles, values=values, plan=plan,
                    seed=int(self.seed_var.get()),
                    selected={i for i, var in enumerate(self.output_vars)
                              if var.get()})

    def _update_case_count(self):
        if self.spec is None or getattr(self, '_building_rows', False):
            return
        try:
            plan = self._snapshot()['plan']
            self.case_var.set(f'{len(plan.cells)} 个用例')
        except (ValueError, TypeError, KeyError, tk.TclError):
            self.case_var.set('参数待检查')

    def _reset_params(self):
        if self.spec is not None:
            self.seed_var.set('0')
            self._on_func_changed()

    def run_tests(self):
        if self.spec is None or self.fn is None:
            return
        try:
            snapshot = self._snapshot()
        except (ValueError, TypeError, tk.TclError) as exc:
            messagebox.showerror('参数错误', str(exc), parent=self.root)
            return
        self._generation += 1
        generation = self._generation
        self._last_snapshot = snapshot
        self.btn_run.config(state='disabled')
        self.status_var.set(f'正在执行 {len(snapshot["plan"].cells)} 个用例…')
        provider, spec, fn, plan = self.provider, self.spec, self.fn, snapshot['plan']
        async_call(self.root,
                   lambda: run_cases(spec, fn, snapshot['opts'], plan,
                                     snapshot['seed'], snapshot['selected']),
                   lambda result: self._run_done(generation, provider, spec,
                                                 fn, plan, result))

    def _run_done(self, generation, provider, spec, fn, plan, result):
        if generation != self._generation:
            return
        self.btn_run.config(state='normal')
        failed = sum(case['error'] is not None for case in result['cases'])
        self.status_var.set(f'{len(result["cases"])} 个用例 · '
                            f'{len(result["cases"]) - failed} 通过 · {failed} 失败 · '
                            f'{result["elapsed"]:.4f} s')
        self._set_result(build_report(provider, spec, fn, plan, result))

    def _set_result(self, text):
        self.text_result.config(state=tk.NORMAL)
        self.text_result.delete('1.0', tk.END)
        self.text_result.insert('1.0', text)
        start = '1.0'
        while True:
            pos = self.text_result.search(r'^CASE |^ERROR |^SUMMARY:', start,
                                          tk.END, regexp=True)
            if not pos:
                break
            tag = ('error' if self.text_result.get(pos, pos + '+5c') == 'ERROR'
                   else 'summary' if self.text_result.get(pos, pos + '+7c') == 'SUMMARY'
                   else 'case')
            end = self.text_result.index(f'{pos} lineend')
            self.text_result.tag_add(tag, pos, end)
            start = f'{end}+1c'
        self.text_result.config(state=tk.DISABLED)
        self.text_result.yview_moveto(0)

    def copy_result(self):
        text = self.text_result.get('1.0', tk.END).rstrip()
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.status_var.set('结果已复制')

    def save_result(self):
        text = self.text_result.get('1.0', tk.END)
        path = filedialog.asksaveasfilename(
            parent=self.root, title='保存 TextTest 结果', defaultextension='.txt',
            initialfile=f'{self.spec.name if self.spec else "TextTest"}_result.txt',
            filetypes=[('Text files', '*.txt'), ('All files', '*.*')])
        if path:
            pathlib.Path(path).write_text(text, encoding='utf-8')
            self.status_var.set(f'已保存：{path}')

    def show_code(self):
        if self.spec is None:
            return
        try:
            snapshot = self._snapshot()
        except (ValueError, TypeError, tk.TclError) as exc:
            messagebox.showerror('参数错误', str(exc), parent=self.root)
            return
        selected = sorted(snapshot['selected'])
        code = (
            'import pprint\nimport numpy as np\nimport funcKit as fk\n'
            f'import {self.provider.__name__} as provider\n\n'
            f'spec = provider.spec({self.func_key!r})\n'
            f'fn = provider.resolve_fn({self.func_key!r})\n'
            f'input_opts = {snapshot["opts"]!r}\n'
            f'plan = fk.compose_plan({list(self.spec.params)!r}, '
            f'{snapshot["roles"]!r}, {snapshot["values"]!r})\n'
            f'selected = {selected!r}\n'
            'arrays = fk.gen_inputs(spec, input_opts, '
            f'{snapshot["seed"]!r})\n'
            'np.set_printoptions(precision=8, threshold=24, edgeitems=6)\n'
            'for index, cell in enumerate(plan.cells, 1):\n'
            '    print(f"CASE {index}: {cell}")\n'
            '    merged = fk.merged_vals(plan, cell, {}, 0.0)\n'
            '    pos, kw = fk.build_args(spec, fn, input_opts, merged,\n'
            '                            np.random.default_rng(0), arrays=arrays)\n'
            '    panels = fk.classify_output(fn(*pos, **kw))\n'
            '    for output_index, panel in enumerate(panels):\n'
            '        if output_index in selected:\n'
            '            pprint.pp(panel)\n')
        top = tk.Toplevel(self.root)
        top.title(f'TextTest 代码 — {self.spec.name}')
        top.geometry('860x620')
        frame = ttk.Frame(top, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)
        editor = ScrolledText(frame, wrap=tk.NONE, font=('Consolas', 10))
        editor.insert('1.0', code)
        editor.pack(fill=tk.BOTH, expand=True)
        bar = ttk.Frame(top, padding=(10, 0, 10, 10))
        bar.pack(fill=tk.X)
        ttk.Button(bar, text='复制', command=lambda: self._copy_code(editor)).pack(
            side=tk.LEFT)
        ttk.Button(bar, text='保存脚本', command=lambda: self._save_code(editor)).pack(
            side=tk.LEFT, padx=(6, 0))
        ttk.Button(bar, text='关闭', command=top.destroy).pack(side=tk.RIGHT)

    def _copy_code(self, editor):
        self.root.clipboard_clear()
        self.root.clipboard_append(editor.get('1.0', tk.END))

    def _save_code(self, editor):
        path = filedialog.asksaveasfilename(
            parent=self.root, title='保存 TextTest 脚本', defaultextension='.py',
            initialfile=f'{self.spec.name}_text_test.py',
            filetypes=[('Python files', '*.py'), ('All files', '*.*')])
        if path:
            pathlib.Path(path).write_text(editor.get('1.0', tk.END), encoding='utf-8')

    def _on_wheel(self, event):
        self.param_canvas.yview_scroll(-int(event.delta / 120), 'units')

    def _bind_wheel(self, widget):
        widget.bind('<MouseWheel>', self._on_wheel)
        for child in widget.winfo_children():
            self._bind_wheel(child)

    def _on_close(self):
        self._generation += 1
        self.root.destroy()


def main():
    root = tk.Tk()
    apply_theme(root, enabled=TextTest.TOOL_INFO.get('theme', True) is not False)
    script = sys.argv[1] if len(sys.argv) > 1 else None
    TextTestApp(root, TextTest.PROVIDERS, script)
    root.mainloop()


if __name__ == '__main__':
    main()
