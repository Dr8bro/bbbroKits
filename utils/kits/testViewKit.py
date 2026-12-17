# -*- coding: utf-8 -*-
"""testViewKit — 函数测试工具的参数、计算、绘图与代码生成层。"""
import ast
import inspect
import pathlib
import re
import textwrap
import tkinter as tk
from types import SimpleNamespace
from tkinter import ttk, messagebox, filedialog
from tkinter.scrolledtext import ScrolledText

import numpy as np

import funcKit as fk
from uiKit import (
    Transport, PlotPane, InfoBox, StepThread, async_call, HelpButton,
    CascadingComboBox, ScrollableFrame, Tooltip, apply_theme)
from funcTestRender import (
    RenderMixin, CodeMixin, OUT_LINE, OUT_SUB, OUT_ANIM,
    parse_tokens, is_num, fmt_default)

R_STATIC, R_LINE, R_SUB, R_ANIM, R_REF, R_X = \
    '静态', '多线', '子图', '动图', '对照', '自变量'
ROLE_KEY = {R_STATIC: 'static', R_LINE: 'line', R_SUB: 'sub', R_ANIM: 'anim'}
MODE_KEY = {'模': 'abs', '实部': 'real', '虚部': 'imag'}
CMAPS = ('viridis', 'inferno', 'gray', 'jet', 'coolwarm')
GENS_1D = ('linspace', 'arange', 'random', 'randn', 'randint', 'ones', 'ramp')
GENS_2D = ('random', 'randn', 'randint', 'grid', 'eye', 'ones', 'ramp')
OUTPUT_ROLES = (OUT_LINE, OUT_SUB, OUT_ANIM)


def _parse_text(text):
    stripped = text.strip()
    low = stripped.lower()
    if low in ('none', 'null'):
        return None
    if low == 'true':
        return True
    if low == 'false':
        return False
    if len(stripped) >= 2 and stripped[0] == stripped[-1] \
            and stripped[0] in ('"', "'"):
        try:
            return ast.literal_eval(stripped)
        except (ValueError, SyntaxError):
            return stripped
    return stripped


def _parse_literal(text, key):
    try:
        return ast.literal_eval(text.strip())
    except (ValueError, SyntaxError) as exc:
        raise ValueError(f'{key} 需要合法的 Python 字面量：{text!r}') from exc


def _provider_label(mod):
    info = getattr(mod, 'SCRIPT_INFO', {})
    return info.get('label', mod.__name__)


def catalog_tree(catalog):
    tree = {}
    for main, pairs in catalog:
        node = tree.setdefault(main, {})
        for sub, keys in pairs:
            leaf = node.setdefault(sub, {})
            for key in keys:
                leaf[key] = {}
    return tree


_DESCRIPTION_FIELDS = ('description', 'help', 'meaning', 'doc', 'comment', 'note')
_PARAM_SECTIONS = {
    'parameters', 'other parameters', 'keyword arguments', 'args',
    'arguments', '参数', '输入参数',
}
_DOC_END_SECTIONS = {
    'returns', 'return', 'yields', 'examples', 'example', 'notes', 'note',
    'see also', 'references', 'attributes', 'methods', 'raises', 'warnings',
    '返回值', '返回', '示例', '备注', '参见', '警告',
}
_PARAM_LINE = re.compile(
    r'^\s*(\*{0,2}[A-Za-z_]\w*(?:\s*,\s*\*{0,2}[A-Za-z_]\w*)*)'
    r'\s*(?:\([^)]*\))?\s*:\s*(.*)$')
_PARAM_DIRECTIVE = re.compile(r'^\s*:param\s+([^:]+):\s*(.*)$')
_DOC_TYPE_PREFIX = re.compile(
    r'^(?:array[_ ]like|ndarray|array|float|double|int|integer|bool|boolean|'
    r'str|string|callable|scalar|object|None|\{[^}]+\}|\([^)]*\))'
    r'(?:\s*,?\s*(?:optional|or\s+None|of\s+shape|with\s+shape))?\s+')
_TYPE_NAMES = {fk.P_INT: '整数', fk.P_FLOAT: '浮点数',
               fk.P_BOOL: '布尔值', fk.P_CHOICE: '枚举',
               fk.P_TEXT: '文本', fk.P_LITERAL: '字面量'}
_NAME_HINTS = {
    'axis': '指定执行操作的轴；0/1 为对应轴，-1 为最后一轴，None 表示全部轴',
    'keepdims': '是否保留被规约的维度',
    'ddof': '方差或标准差计算中的自由度修正量',
    'decimals': '舍入或格式化时保留的小数位数',
    'deg': '是否以角度制（而非弧度制）表示',
    'degrees': '是否以角度制（而非弧度制）表示',
    'ord': '范数或排序的阶数',
    'bins': '直方图的分箱数量',
    'dtype': '计算结果的数据类型',
    'out': '可选的输出存放位置',
    'where': '选择执行计算的位置或条件',
    'n': '元素个数、样本量或取值个数（依函数而定）',
    'num': '生成或选取的元素个数',
    'size': '输出大小或元素个数',
    'shape': '输出数组的形状',
    'start': '区间或序列的起点',
    'stop': '区间或序列的终点',
    'step': '区间或序列的步长',
    'low': '随机生成或取值区间的下界',
    'high': '随机生成或取值区间的上界',
    'p': '概率或概率参数（依函数而定）',
    'q': '分位数或概率参数（依函数而定）',
    'mu': '分布的位置或均值参数',
    'sigma': '分布的标准差或尺度参数',
    'scale': '缩放系数或分布的尺度参数',
    'loc': '分布的位置参数',
    'rate': '分布的速率参数',
    'lam': '分布的速率参数',
    'df': '分布的自由度参数',
    'method': '计算方式或方法选项',
    'mode': '计算或处理模式',
    'kind': '类型或种类选项',
}


def _clean_description(value):
    if value is None:
        return ''
    text = ' '.join(str(value).split())
    return textwrap.shorten(text, width=180, placeholder='…') if text else ''


def _metadata_description(record, key=None):
    """兼容现有 namedtuple 规格及 provider 扩展的说明字段/字典。"""
    if isinstance(record, str):
        return _clean_description(record)
    if isinstance(record, dict):
        for field in _DESCRIPTION_FIELDS:
            text = _clean_description(record.get(field))
            if text:
                return text
        label = _clean_description(record.get('label'))
    else:
        for field in _DESCRIPTION_FIELDS:
            text = _clean_description(getattr(record, field, None))
            if text:
                return text
        label = _clean_description(getattr(record, 'label', None))
    # ParamSpec.label 通常就是参数名，不能把它误当成含义。
    return label if key and label and label != key else ''


def _mapping_description(mapping, key):
    if not isinstance(mapping, dict):
        return ''
    record = mapping.get(key)
    return _metadata_description(record, key)


def _provider_description(provider, func_key, key):
    for attr in ('PARAM_HELP', 'PARAM_DOCS', 'PARAM_INFO', 'ARG_HELP',
                 'ARG_INFO', 'PARAM_METADATA'):
        mapping = getattr(provider, attr, None)
        if not isinstance(mapping, dict):
            continue
        text = _mapping_description(mapping.get(func_key, mapping), key)
        if text:
            return text
    # 静态 provider 的 FUNC 注册表也允许在 par/params/inp/inputs 中扩展说明。
    entry = getattr(provider, 'FUNC', {}).get(func_key, {})
    if isinstance(entry, dict):
        for section in ('par', 'params', 'inp', 'inputs'):
            text = _mapping_description(entry.get(section), key)
            if text:
                return text
    return ''


def _doc_parameter_descriptions(doc):
    """提取 NumPy/reST、Google 风格的 Parameters/Args 段落及 :param:。"""
    descriptions = {}
    lines = inspect.cleandoc(str(doc or '')).splitlines()
    for line in lines:
        match = _PARAM_DIRECTIVE.match(line)
        if match:
            key = match.group(1).strip().lstrip('*')
            if key:
                descriptions[key] = match.group(2).strip()
    in_params = False
    section_indent = 0
    current = None
    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        header = stripped.rstrip(':').lower()
        if header in _PARAM_SECTIONS:
            in_params = True
            section_indent = indent
            current = None
            continue
        if not in_params:
            continue
        if stripped and set(stripped) <= set('=-~_'):
            continue
        if stripped and indent <= section_indent and header in _DOC_END_SECTIONS:
            break
        match = _PARAM_LINE.match(line)
        if match:
            keys = [name.strip().lstrip('*') for name in match.group(1).split(',')]
            text = match.group(2).strip()
            current = []
            for key in keys:
                if key:
                    descriptions.setdefault(key, text)
                    current.append(key)
            continue
        if current and stripped and indent > section_indent:
            for key in current:
                descriptions[key] = (descriptions[key] + ' ' + stripped).strip()
        elif stripped and indent <= section_indent:
            in_params = False
            current = None
    return {key: _clean_description(_DOC_TYPE_PREFIX.sub('', text, count=1))
            for key, text in descriptions.items()
            if _clean_description(text)}


def _fallback_description(arg, inp=None, ps=None):
    if arg.role == 'in':
        ordinal = '输入数组'
        if inp.kind == fk.IN2:
            ordinal += '（二维）'
        hint = _NAME_HINTS.get(arg.key.lower().lstrip('_'), '')
        text = f'{arg.key} 是函数的{ordinal}'
        text += f'；{hint}' if hint else '，用于提供参与计算的数据'
        if inp.gen:
            detail = (f'形状 {inp.shape[0]}×{inp.shape[1]}' if inp.kind == fk.IN2
                      else f'{inp.n} 个元素')
            text += f'；默认按 {inp.gen} 生成{detail}'
        return text
    hint = _NAME_HINTS.get(arg.key.lower().lstrip('_'))
    text = f'{hint}。' if hint else f'{arg.key} 是函数的标量参数。'
    text += f'类型：{_TYPE_NAMES.get(ps.type, ps.type)}；默认值：{fmt_default(ps.default)}'
    if ps.choices:
        choices = '、'.join(fmt_default(value) for value in ps.choices[:5])
        if len(ps.choices) > 5:
            choices += '…'
        text += f'；可选值：{choices}'
    return text


class App(RenderMixin, CodeMixin):
    use_plot = True
    auto_select_on_install = True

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
        self.out_kind = 'line'
        self.probe_panels = []
        self.output_vars = []
        self.output_role_vars = []
        self.anim_output_idx = 0
        self.plan = None
        self.anim_cur = 0.0
        self.playing = False
        self._seek_gen = 0
        self._anim_idx = 0
        self._snap = None
        self._rows = {}
        self._image_state = {}
        self._in_keys = []
        self._sc_keys = []
        self.ex = {}

        self._build_ui()
        if self.use_plot:
            self._drv = StepThread(root, self._step_compute, self._step_apply,
                                   lambda: (1000.0 / self.tr.speed.get()
                                            if self.tr.speed.get() > 0 else 0.0),
                                   on_busy=self.tr.set_busy)
        if self.auto_select_on_install:
            self._activate_path(self.selector.path)
        else:
            self.selector.set_levels(catalog_tree(self.catalog), path=())
            self._clear_function_view()
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    # ------------------------------------------------------------------
    # UI 构建
    # ------------------------------------------------------------------
    def _build_ui(self):
        right_outer = ttk.Frame(self.root, width=470, padding=(8, 8, 10, 8))
        right_outer.pack(side=tk.RIGHT, fill=tk.Y)
        right_outer.pack_propagate(False)
        self.panel_scroll = ScrollableFrame(right_outer)
        self.panel_scroll.pack(fill=tk.BOTH, expand=True)
        panel = self.panel = self.panel_scroll.frame

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        if self.use_plot:
            pane = PlotPane(host, figsize=(8.4, 7.4))
            pane.pack(fill=tk.BOTH, expand=True)
            self.fig = pane.fig
            self.canvas = pane.canvas

        box = ttk.LabelFrame(panel, text=' 函数选择 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        self._provider_by_label = {_provider_label(m): m for m in self.providers}
        ttk.Label(box, text='脚本:').grid(row=0, column=0, sticky='w', pady=2)
        self.cmb_script = ttk.Combobox(
            box, state='readonly', width=24,
            values=list(self._provider_by_label))
        self.cmb_script.set(_provider_label(self.provider))
        self.cmb_script.grid(row=0, column=1, sticky='we', padx=(6, 0), pady=2)
        self.cmb_script.bind('<<ComboboxSelected>>', self._on_script_changed)
        self.selector = CascadingComboBox(
            box, catalog_tree(self.catalog),
            labels=('主类', '子类', '函数'),
            on_change=self._on_catalog_selected)
        self.selector.grid(row=1, column=0, columnspan=2, sticky='we', pady=2)
        ttk.Button(box, text='生成测试代码',
                   command=self.show_test_code).grid(
                       row=2, column=1, sticky='e', pady=(4, 0))
        box.columnconfigure(1, weight=1)

        box = ttk.LabelFrame(panel, text=' 参数 ', padding=8)
        box.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        head = ttk.Frame(box)
        head.pack(fill=tk.X, pady=(0, 3))
        ttk.Label(head, text='参数', width=10).grid(row=0, column=0, sticky='w')
        ttk.Label(head, text='类型', width=4).grid(row=0, column=1, sticky='w')
        ttk.Label(head, text='角色', width=8).grid(row=0, column=2, sticky='w')
        ttk.Label(head, text='值 / 输入生成').grid(row=0, column=3, sticky='w')
        head.columnconfigure(3, weight=1)
        HelpButton(
            head,
            '静态参数参与计算，但不单独显示。对照输入会显示输入子图；\n'
            '自变量只提供横坐标，最多两个，两个时自动绘制三维图。\n'
            '标量角色为静态、多线、子图、动图；输出也可选择这三种角色。\n'
            '多值和动图区间支持中英文逗号。\n'
            '把鼠标停在参数名上可浮出该参数的详细说明。',
            title='统一参数表帮助').grid(row=0, column=4, sticky='e')
        self.param_scroll = ScrollableFrame(box, min_height=96, max_height=300)
        self.param_scroll.pack(fill=tk.BOTH, expand=True)
        self.param_canvas = self.param_scroll.canvas
        self.param_frame = self.param_scroll.frame
        self.param_window = self.param_scroll.window
        ttk.Button(box, text='应用参数', command=self._apply_params).pack(
            fill=tk.X, pady=(6, 0))

        if self.use_plot:
            out_box = ttk.LabelFrame(panel, text=' 输出（勾选 + 角色） ', padding=8)
            out_box.pack(fill=tk.X, pady=(0, 6))
            out_head = ttk.Frame(out_box)
            out_head.pack(fill=tk.X, pady=(0, 2))
            ttk.Label(out_head, text='输出', width=22).pack(side=tk.LEFT)
            ttk.Label(out_head, text='角色').pack(side=tk.LEFT, padx=(6, 0))
            self.output_frame = ttk.Frame(out_box)
            self.output_frame.pack(fill=tk.X)

        box = ttk.LabelFrame(panel, text=' 显示 ', padding=8)
        box.pack(fill=tk.X, pady=(0, 6))
        layout_row = ttk.Frame(box)
        layout_row.pack(fill=tk.X)
        ttk.Label(layout_row, text='布局:').pack(side=tk.LEFT)
        self.cmb_layout = ttk.Combobox(layout_row, state='readonly', width=8)
        self.cmb_layout.pack(side=tk.LEFT, padx=(6, 4))
        self.cmb_layout.bind('<<ComboboxSelected>>', lambda e: self.redraw())
        self.lbl_cells = ttk.Label(layout_row, text='单元格 1', foreground='#666666')
        self.lbl_cells.pack(side=tk.LEFT, padx=(4, 0))

        self.complex_row = ttk.Frame(box)
        self.complex_row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(self.complex_row, text='复数输出:').pack(side=tk.LEFT)
        self.cmb_mode = ttk.Combobox(self.complex_row, state='readonly', width=8,
                                     values=list(MODE_KEY))
        self.cmb_mode.set('模')
        self.cmb_mode.pack(side=tk.LEFT, padx=(6, 0))
        self.cmb_mode.bind('<<ComboboxSelected>>', lambda e: self.redraw())

        self.image_row = ttk.Frame(box)
        self.image_row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(self.image_row, text='色图:').pack(side=tk.LEFT)
        self.cmb_cmap = ttk.Combobox(self.image_row, state='readonly', width=12,
                                     values=list(CMAPS))
        self.cmb_cmap.set('viridis')
        self.cmb_cmap.pack(side=tk.LEFT, padx=(6, 0))
        self.cmb_cmap.bind('<<ComboboxSelected>>', lambda e: self.redraw())
        image_options = ttk.Frame(self.image_row)
        image_options.pack(fill=tk.X, pady=(2, 0))
        self.var_log = tk.BooleanVar(value=False)
        self.var_colorbar = tk.BooleanVar(value=True)
        self.var_annotate = tk.BooleanVar(value=True)
        self.var_equal = tk.BooleanVar(value=True)
        self.image_option_widgets = []
        for text, var in (('对数色标', self.var_log),
                          ('色标条', self.var_colorbar),
                          ('矩阵数值', self.var_annotate)):
            widget = ttk.Checkbutton(image_options, text=text, variable=var,
                                     command=self.redraw)
            widget.pack(side=tk.LEFT, padx=(0, 8))
            self.image_option_widgets.append(widget)
        self.aspect_widgets = []
        self.aspect_widgets.append(ttk.Label(image_options, text='比例:'))
        self.aspect_widgets[-1].pack(side=tk.LEFT)
        self.cmb_aspect = ttk.Combobox(image_options, state='readonly', width=8,
                                       values=('等比', '拉伸'))
        self.cmb_aspect.set('等比')
        self.cmb_aspect.pack(side=tk.LEFT, padx=(4, 0))
        self.cmb_aspect.bind('<<ComboboxSelected>>', lambda e: self.redraw())
        self.aspect_widgets.append(self.cmb_aspect)

        self.seed_row = ttk.Frame(box)
        self.seed_row.pack(fill=tk.X, pady=(2, 0))
        ttk.Label(self.seed_row, text='随机种子:').pack(side=tk.LEFT)
        e = ttk.Entry(self.seed_row, width=10)
        e.insert(0, '0')
        e.pack(side=tk.LEFT, padx=(6, 0))
        e.bind('<Return>', lambda ev: self.redraw())
        e.bind('<FocusOut>', lambda ev: self.redraw())
        self.ex['seed'] = e

        if self.use_plot:
            self.tr = Transport(panel, on_back=self.step_backward,
                                on_play=self._toggle_play,
                                on_play_reverse=self._toggle_play_reverse,
                                on_fwd=self.step_forward, on_reset=self.reset_anim,
                                prog_to=100, speed_to=30, speed_default=8,
                                speed_label='速度(帧/秒):',
                                show_from=True, show_to=True,
                                on_range=self._on_anim_range)
            self.tr.pack(fill=tk.X, pady=(0, 6))
            self.tr.prog.configure(command=self._on_anim_slide)
            self.lbl_anim = ttk.Label(self.tr, text='动图参数：无',
                                      font=('Times New Roman', 10, 'bold'))
            self.lbl_anim.pack(fill=tk.X, pady=(6, 0))
        else:
            self.tr = None
            self.text_result = ScrolledText(host, font=('Times New Roman', 11),
                                            wrap=tk.WORD, padx=12, pady=10)
            self.text_result.pack(fill=tk.BOTH, expand=True, padx=(8, 8), pady=8)

        self.info = InfoBox(panel, ' 当前函数 ')
        self.info.pack(fill=tk.X)

    # ------------------------------------------------------------------
    # 脚本 / 主类 / 子类 / 函数选择联动
    # ------------------------------------------------------------------
    def _on_script_changed(self, _e=None):
        label = self.cmb_script.get()
        self._install_provider(self._provider_by_label.get(
            label, self.providers[0]))

    def _install_provider(self, provider):
        self.provider = provider
        self.catalog = provider.catalog()
        self.func_key = None
        self.spec = None
        self.fn = None
        tree = catalog_tree(self.catalog)
        if self.auto_select_on_install:
            self.selector.set_levels(tree)
            self._activate_path(self.selector.path)
            if not self.selector.path:
                self._clear_function_view()
        else:
            self.selector.set_levels(tree, path=())
            self._clear_function_view()

    def _clear_function_view(self):
        self.plan = None
        self.current_panels = None
        self.probe_panels = []
        self.out_kind = 'line'
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self._rows = {}
        self._in_keys = []
        self._sc_keys = []
        if self.use_plot:
            for widget in self.output_frame.winfo_children():
                widget.destroy()
        self.output_vars = []
        self.output_role_vars = []

    def use_provider(self, provider):
        """替换为单一 provider（动态导入工具），同步脚本行与目录树。"""
        self.providers = (provider,)
        label = _provider_label(provider)
        self._provider_by_label = {label: provider}
        self.cmb_script['values'] = [label]
        self.cmb_script.set(label)
        self._install_provider(provider)

    def _activate_path(self, path):
        if not path:
            return
        self.main_class = path[0]
        self.sub_class = path[1] if len(path) > 1 else None
        key = path[2] if len(path) > 2 else None
        if key and key != self.func_key:
            self.load_function(key)

    def _on_catalog_selected(self, path):
        self._activate_path(path)

    def load_function(self, key):
        self.func_key = key
        self.spec = self.provider.spec(key)
        self.fn = self.provider.resolve_fn(key)
        self.out_kind, self.probe_panels = self._probe_kind()
        self.current_panels = None
        self.anim_output_idx = 0
        self._build_output_options()
        self._build_rows()
        self._sync_display_controls()
        self._apply_params(silent=True)

    def _probe_kind(self):
        try:
            vals = {k: (ps.default if not isinstance(ps.default, (list, tuple))
                        else (ps.default,))
                    for k, ps in self.spec.params.items()}
            plan = fk.compose_plan(list(self.spec.params), {}, vals)
            fr = fk.compute_frame(self.spec, self.fn, {}, plan, {}, {}, 0.0,
                                  out_mode='abs', seed=0, show_inputs=False)
            return fr['out_kind'], fr['outputs']
        except Exception:                              # noqa: BLE001
            return 'line', []

    def _output_label(self, index):
        labels = (self.spec.returns or {}).get('labels') or []
        if index < len(labels):
            return str(labels[index])
        if index < len(self.probe_panels):
            return self.probe_panels[index].get('label') or f'Output {index}'
        return f'Output {index}'

    @staticmethod
    def _output_roles_for(panel):
        roles = [OUT_SUB, OUT_ANIM]
        if panel.get('kind') == 'line':
            roles.insert(0, OUT_LINE)
        return tuple(roles)

    @staticmethod
    def _scalar_image(panel):
        return (panel.get('kind') == 'image'
                and np.asarray(panel.get('data')).ndim == 2)

    def _sync_display_controls(self):
        selected = (self.current_panels if self.current_panels is not None
                    else [p for i, p in enumerate(self.probe_panels)
                          if i < len(self.output_vars) and self.output_vars[i].get()])
        complex_output = any(p.get('complex') or p.get('complex_source')
                             for p in selected)
        matrix_output = any(self._scalar_image(p) for p in selected)
        input_matrix = any(inp.kind == fk.IN2
                           and self._rows[key]['role_cmb'].get() == R_REF
                           for key, inp in self.spec.inputs.items())
        surface_output = self.out_kind == 'line' and len(
            self._input_role_info()[1]) == 2
        show_image = matrix_output or input_matrix or surface_output
        random_input = any(self._rows[key]['gen'].get() in
                           ('random', 'randn', 'randint')
                           for key in self._in_keys)
        for row, visible in ((self.complex_row, complex_output),
                             (self.image_row, show_image),
                             (self.seed_row, random_input)):
            if visible:
                row.pack(fill=tk.X, pady=(2, 0))
            else:
                row.pack_forget()
        for widget in self.image_option_widgets + self.aspect_widgets:
            widget.config(state=tk.NORMAL if matrix_output else tk.DISABLED)

    def _build_output_options(self):
        if not self.use_plot:
            self.output_vars = [tk.BooleanVar(value=True) for _ in
                                range(max(1, len(self.probe_panels)))]
            self.output_role_vars = [tk.StringVar(value=OUT_SUB) for _ in
                                     self.output_vars]
            return
        for widget in self.output_frame.winfo_children():
            widget.destroy()
        self.output_vars = []
        self.output_role_vars = []
        n = max(1, len(self.probe_panels))
        for i in range(n):
            row = ttk.Frame(self.output_frame)
            row.pack(fill=tk.X, pady=1)
            var = tk.BooleanVar(value=True)
            self.output_vars.append(var)
            ttk.Checkbutton(row, text=self._output_label(i), width=22,
                            variable=var,
                            command=self._on_output_changed).pack(side=tk.LEFT)
            panel = self.probe_panels[i] if i < len(self.probe_panels) else {}
            roles = self._output_roles_for(panel)
            role_var = tk.StringVar(
                value=OUT_LINE if n > 1 and OUT_LINE in roles else OUT_SUB)
            self.output_role_vars.append(role_var)
            cmb = ttk.Combobox(row, state='readonly', width=8,
                               values=list(roles), textvariable=role_var)
            cmb.pack(side=tk.LEFT, padx=(6, 0))
            cmb.bind('<<ComboboxSelected>>', lambda e: self._on_output_changed())

    def _on_output_changed(self):
        for i, panel in enumerate(self.probe_panels):
            if i >= len(self.output_vars) or not self.output_vars[i].get():
                continue
            role_var = self.output_role_vars[i]
            if role_var.get() not in self._output_roles_for(panel):
                role_var.set(OUT_SUB)
        selected = [p for i, p in enumerate(self.probe_panels)
                    if i < len(self.output_vars) and self.output_vars[i].get()]
        if selected:
            self.out_kind = fk.primary_kind(selected)
        self._sync_anim_controls()
        self._sync_layout_options()
        self._sync_display_controls()
        self.redraw()

    # ------------------------------------------------------------------
    # 参数角色与统一参数行
    # ------------------------------------------------------------------
    def _roles_for_arg(self, key):
        arg = next(x for x in self.spec.args if x.key == key)
        if arg.role == 'in':
            inp = self.spec.inputs[key]
            if inp.kind == fk.IN2:
                return (R_STATIC, R_REF)
            roles = [R_STATIC, R_REF]
            if self.out_kind in ('line', 'image'):
                roles.append(R_X)
            return tuple(roles)
        ps = self.spec.params[key]
        if ps.type in (fk.P_TEXT, fk.P_LITERAL):
            return (R_STATIC,)
        roles = [R_STATIC]
        if self.out_kind == 'line' and not self._is_seq(ps):
            roles.append(R_LINE)
        if not self._is_seq(ps):
            roles.append(R_SUB)
        if ps.type in (fk.P_INT, fk.P_FLOAT):
            roles.append(R_ANIM)
        return tuple(roles)

    def _default_role(self, key):
        arg = next(x for x in self.spec.args if x.key == key)
        if arg.role == 'in':
            inp = self.spec.inputs[key]
            if inp.kind == fk.IN1 and self.out_kind in ('line', 'image'):
                earlier = self.spec.args[:self.spec.args.index(arg)]
                if not any(a.role == 'in' and a.key != key
                           and self.spec.inputs[a.key].kind == fk.IN1
                           for a in earlier):
                    return R_X
            return R_STATIC
        return R_STATIC

    def _parameter_description(self, arg):
        """按规格/provider 元数据、函数文档、通用规则依次说明当前参数。"""
        inp = self.spec.inputs.get(arg.key) if arg.role == 'in' else None
        ps = self.spec.params.get(arg.key) if arg.role == 'param' else None
        record = inp if inp is not None else ps
        text = _metadata_description(record, arg.key)
        if not text:
            text = _metadata_description(arg, arg.key)
        if not text:
            for attr in ('PARAM_HELP', 'PARAM_DOCS', 'PARAM_INFO',
                         'param_docs', 'parameter_docs'):
                text = _mapping_description(getattr(self.spec, attr, None), arg.key)
                if text:
                    break
        if not text:
            text = _provider_description(self.provider, self.func_key, arg.key)
        entry = getattr(self.provider, 'FUNC', {}).get(self.func_key, {})
        provider_doc = entry.get('doc') if isinstance(entry, dict) else None
        for doc in (getattr(self.fn, '__doc__', None), provider_doc, self.spec.doc):
            if not text:
                text = _doc_parameter_descriptions(doc).get(arg.key, '')
        return text or _fallback_description(arg, inp, ps)

    def _build_rows(self):
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self._rows = {}
        self._arg_descriptions = {}
        self._in_keys = [a.key for a in self.spec.args if a.role == 'in']
        self._sc_keys = [a.key for a in self.spec.args if a.role == 'param']
        self.param_frame.columnconfigure(0, minsize=82)
        self.param_frame.columnconfigure(1, minsize=34)
        self.param_frame.columnconfigure(2, minsize=68)
        self.param_frame.columnconfigure(3, weight=1)
        grid_row = 0
        for arg in self.spec.args:
            key = arg.key
            row = ttk.Frame(self.param_frame)
            row.grid(row=grid_row, column=0, columnspan=4,
                     sticky='ew', pady=(3, 1))
            roles = self._roles_for_arg(key)
            default = self._default_role(key)
            if arg.role == 'in':
                inp = self.spec.inputs[key]
                name = ttk.Label(row, text=key, width=10, anchor='w')
                name.grid(row=0, column=0, sticky='w')
                ttk.Label(row, text=inp.kind, width=4, anchor='center',
                          foreground='#888888').grid(
                              row=0, column=1, sticky='w')
                cmb = ttk.Combobox(row, state='readonly', width=8,
                                   values=list(roles))
                cmb.set(default)
                cmb.grid(row=0, column=2, sticky='w', padx=(2, 4))
                controls = {'kind': 'in', 'role_cmb': cmb, 'inp': inp,
                            'last_role': default, 'name_label': name}
                sub = ttk.Frame(row)
                sub.grid(row=1, column=0, columnspan=4, sticky='ew',
                         padx=(2, 0), pady=(1, 0))
                controls.update(self._build_gen_controls(sub, inp, key))
            else:
                ps = self.spec.params[key]
                name = ttk.Label(row, text=ps.label or key, width=10,
                                 anchor='w')
                name.grid(row=0, column=0, sticky='w')
                ttk.Label(row, text='标量', width=4, anchor='center',
                          foreground='#888888').grid(
                              row=0, column=1, sticky='w')
                cmb = ttk.Combobox(row, state='readonly', width=8,
                                   values=list(roles))
                cmb.set(default)
                cmb.grid(row=0, column=2, sticky='w', padx=(2, 4))
                vframe = ttk.Frame(row)
                vframe.grid(row=0, column=3, sticky='ew')
                row.columnconfigure(3, weight=1)
                controls = {'kind': 'sc', 'role_cmb': cmb, 'ps': ps,
                            'vframe': vframe, 'ent': None, 'combo': None,
                            'last_role': default, 'name_label': name}
                self._build_scalar_value(key, controls)
            cmb.bind('<<ComboboxSelected>>',
                     lambda ev, k=key: self._on_role_changed(k))
            description = self._parameter_description(arg)
            self._arg_descriptions[key] = description
            controls['tooltip'] = Tooltip(controls['name_label'], description,
                                          wraplength=420)
            self._rows[key] = controls
            grid_row += 1
            ttk.Separator(self.param_frame, orient=tk.HORIZONTAL).grid(
                row=grid_row, column=0, columnspan=4, sticky='ew')
            grid_row += 1
        self.param_canvas.yview_moveto(0)
        self.param_scroll.sync()
        self.panel_scroll.sync()

    def _select_image(self, key, combo):
        source = combo.get()
        if not source:
            return
        path = source if pathlib.Path(source).is_absolute() else None
        self._image_state[key] = {'source': source, 'path': path}
        self._rows[key]['image_path'] = path
        self.redraw()

    def _open_image(self, key, combo):
        path = filedialog.askopenfilename(
            title='打开图像', filetypes=(
                ('图像文件', '*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff'),
                ('全部文件', '*.*')))
        if not path:
            return
        values = list(combo['values'])
        if path not in values:
            values.append(path)
            combo['values'] = values
        combo.set(path)
        self._image_state[key] = {'source': path, 'path': path}
        self._rows[key]['image_path'] = path
        self.redraw()

    def _build_gen_controls(self, sub, inp, key):
        if inp.gen == 'image':
            sources = list(getattr(self.provider, 'available_images', lambda: ())())
            state = self._image_state.get(key, {})
            previous = state.get('source')
            if previous and previous not in sources:
                sources.append(previous)
            current = previous or (inp.default if inp.default in sources else (
                sources[0] if sources else ''))
            cmb = ttk.Combobox(sub, state='readonly', width=28,
                               values=sources)
            cmb.set(current)
            cmb.pack(side=tk.LEFT, padx=(0, 4))
            cmb.bind('<<ComboboxSelected>>',
                     lambda ev, k=key, c=cmb: self._select_image(k, c))
            ttk.Button(sub, text='打开图像...', width=10,
                       command=lambda k=key, c=cmb: self._open_image(k, c)
                       ).pack(side=tk.LEFT)
            return dict(gen=cmb, n=None, n0=0, lo=None, hi=None,
                        shape=None, image=cmb,
                        image_path=state.get('path') if previous == current else None)
        gens = GENS_1D if inp.kind == fk.IN1 else GENS_2D
        cmb = ttk.Combobox(sub, state='readonly', width=8, values=list(gens))
        cmb.set(inp.gen if inp.gen in gens else gens[0])
        cmb.pack(side=tk.LEFT, padx=(0, 4))
        ent_n = None
        if inp.kind == fk.IN1:
            ent_n = ttk.Entry(sub, width=6)
            ent_n.insert(0, str(inp.n))
            ent_n.pack(side=tk.LEFT, padx=(0, 4))
            self._bind_redraw(ent_n)
        lo = ttk.Entry(sub, width=7)
        lo.insert(0, f'{inp.range[0]:g}')
        lo.pack(side=tk.LEFT)
        ttk.Label(sub, text='~').pack(side=tk.LEFT)
        hi = ttk.Entry(sub, width=7)
        hi.insert(0, f'{inp.range[1]:g}')
        hi.pack(side=tk.LEFT, padx=(0, 4))
        self._bind_redraw(lo)
        self._bind_redraw(hi)
        shape_ents = None
        if inp.kind == fk.IN2:
            ttk.Label(sub, text='形').pack(side=tk.LEFT)
            e0 = ttk.Entry(sub, width=3)
            e0.insert(0, str(inp.shape[0]))
            e0.pack(side=tk.LEFT, padx=(2, 0))
            ttk.Label(sub, text='×').pack(side=tk.LEFT)
            e1 = ttk.Entry(sub, width=3)
            e1.insert(0, str(inp.shape[1]))
            e1.pack(side=tk.LEFT, padx=(0, 2))
            shape_ents = (e0, e1)
            self._bind_redraw(e0)
            self._bind_redraw(e1)
        cmb.bind('<<ComboboxSelected>>',
                 lambda ev, c=cmb, k=key: self._on_gen_changed(c, k))
        if cmb.get() in ('ones', 'eye'):
            for entry in (lo, hi):
                entry.config(state='disabled')
        return dict(gen=cmb, n=ent_n, n0=inp.n, lo=lo, hi=hi,
                    shape=shape_ents)

    def _bind_redraw(self, widget):
        widget.bind('<Return>', lambda ev: self.redraw())
        widget.bind('<FocusOut>', lambda ev: self.redraw())

    def _build_scalar_value(self, key, controls):
        for widget in controls['vframe'].winfo_children():
            widget.destroy()
        controls['ent'] = None
        controls['combo'] = None
        role = controls['role_cmb'].get()
        ps = controls['ps']
        if role == R_STATIC and ps.choices:
            vals = [fmt_default(c) for c in ps.choices]
            combo = ttk.Combobox(controls['vframe'], state='readonly', width=15,
                                 values=vals)
            default = fmt_default(ps.default)
            combo.set(default if default in vals else vals[0])
            combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
            combo.bind('<<ComboboxSelected>>', lambda ev: self._apply_params())
            controls['combo'] = combo
            return
        entry = ttk.Entry(controls['vframe'], width=19)
        entry.insert(0, self._scalar_sample_text(key, controls))
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        entry.bind('<Return>', lambda ev: self._apply_params())
        entry.bind('<FocusOut>', lambda ev: self._apply_params())
        controls['ent'] = entry

    def _scalar_sample_text(self, key, controls):
        ps = controls['ps']
        role = controls['role_cmb'].get()
        if role == R_STATIC:
            if ps.type == fk.P_LITERAL:
                return repr(ps.default)
            return fmt_default(ps.default)
        base = self._sample_for(ps)
        if role == R_ANIM:
            value = base if isinstance(base, float) else 0.0
            return f'{value:g},{value + 1:g}'
        if isinstance(base, str):
            return base
        return f'{base:g},{base + 1:g},{base + 2:g}'

    def _on_role_changed(self, key):
        controls = self._rows[key]
        old = controls.get('last_role', R_STATIC)
        new = controls['role_cmb'].get()
        if controls['kind'] == 'in':
            if new == R_X:
                existing = [k for k in self._in_keys if k != key
                            and self._rows[k]['role_cmb'].get() == R_X]
                if len(existing) >= 2:
                    messagebox.showinfo(
                        '至多两个自变量',
                        '二维图只允许一个 X 轴；两个自变量会切换为三维图。')
                    controls['role_cmb'].set(old)
                    return
        else:
            if new == R_ANIM:
                other = [k for k in self._sc_keys if k != key
                         and self._rows[k]['role_cmb'].get() == R_ANIM]
                if other:
                    messagebox.showinfo(
                        '至多一个动图参数',
                        f'参数 {other[0]} 已是动图，请先把它改回其它角色。')
                    controls['role_cmb'].set(old)
                    return
            self._build_scalar_value(key, controls)
        controls['last_role'] = controls['role_cmb'].get()
        self._apply_params(silent=True)

    def _on_gen_changed(self, cmb, key):
        controls = self._rows[key]
        disabled = cmb.get() in ('ones', 'eye')
        for entry in (controls['lo'], controls['hi']):
            entry.config(state='disabled' if disabled else '!disabled')
        self.redraw()

    def _is_seq(self, ps):
        return isinstance(ps.default, (list, tuple))

    def _sample_for(self, ps):
        if ps.choices:
            return ','.join(fmt_default(c) for c in ps.choices[:3])
        if ps.type == fk.P_BOOL:
            return 'True,False'
        try:
            return float(ps.default if is_num(ps.default) else 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _combo_choice(self, key):
        controls = self._rows[key]
        ps = controls['ps']
        selected = controls['combo'].get()
        for choice in ps.choices:
            if fmt_default(choice) == selected:
                return choice
        return ps.default

    # ------------------------------------------------------------------
    # 输入角色、组合方案与快照
    # ------------------------------------------------------------------
    def _input_role_info(self):
        shown, xkeys = [], []
        for key in self._in_keys:
            role = self._rows[key]['role_cmb'].get()
            if role == R_REF:
                shown.append(key)
            elif role == R_X:
                xkeys.append(key)
        return shown, xkeys

    def _collect(self):
        keys = self._sc_keys
        roles, values = {}, {}
        for key in keys:
            controls = self._rows[key]
            role = ROLE_KEY.get(controls['role_cmb'].get(), 'static')
            roles[key] = role
            ps = self.spec.params[key]
            if role == 'static' and controls.get('combo') is not None:
                values[key] = self._combo_choice(key)
                continue
            text = controls['ent'].get() if controls.get('ent') else ''
            if role == 'static' and ps.type == fk.P_TEXT:
                values[key] = _parse_text(text)
                continue
            if role == 'static' and ps.type == fk.P_LITERAL:
                values[key] = [_parse_literal(text, key)]
                continue
            try:
                tokens = parse_tokens(text)
            except ValueError:
                tokens = [ps.default]
            if role == 'anim':
                nums = [float(t) for t in tokens if is_num(t)]
                if len(nums) < 2:
                    nums = [0.0, 1.0]
                values[key] = (min(nums), max(nums))
            elif role in ('line', 'sub'):
                values[key] = tokens
            elif self._is_seq(ps):
                values[key] = (tokens,)
            else:
                values[key] = tokens[0]
        return fk.compose_plan(keys, roles, values)

    def _apply_params(self, silent=False):
        if self.spec is None:
            return
        try:
            plan = self._collect()
        except ValueError as exc:
            if not silent:
                messagebox.showerror('参数错误', str(exc))
            return
        self.plan = plan
        self._sync_anim_controls()
        self._sync_layout_options()
        self._sync_display_controls()
        self.redraw()

    def _sub_count(self):
        return len(self.plan.cells) if self.plan else 1

    def _sync_layout_options(self):
        if not self.use_plot:
            return
        groups = self._output_group_count()
        total = self._total_cells()
        labels = [f'{r}×{c}' for r, c in fk.layout_options(total)]
        current = self.cmb_layout.get()
        self.cmb_layout['values'] = labels
        if labels:
            self.cmb_layout.set(current if current in labels else labels[0])
        curves = len(self.plan.curves) if self.plan else 1
        kind_txt = {'scalar': '标量', 'line': '曲线', 'image': '热图',
                    'text': '文本'}.get(self.out_kind, self.out_kind)
        inputs = total - self._sub_count() * groups
        self.lbl_cells.config(
            text=f'输出{kind_txt} · 参数子图 {self._sub_count()} · '
                 f'输出组 {groups} · 输入格 {inputs} · 曲线 {curves}')

    def _snap_inputs(self):
        opts = {}
        for key in self._in_keys:
            controls = self._rows[key]
            data = {'gen': 'image' if controls.get('image') is not None
                    else controls['gen'].get()}
            if data['gen'] == 'image':
                data['image'] = controls['image'].get()
                if controls.get('image_path'):
                    data['path'] = controls['image_path']
                opts[key] = data
                continue
            if controls['n'] is not None:
                try:
                    data['n'] = max(1, int(float(controls['n'].get())))
                except (ValueError, tk.TclError):
                    data['n'] = controls['n0']
            if controls['shape'] is not None:
                try:
                    rows = max(1, int(float(controls['shape'][0].get())))
                    cols = max(1, int(float(controls['shape'][1].get())))
                    data['shape'] = (rows, cols)
                except (ValueError, tk.TclError):
                    pass
            try:
                lo = float(controls['lo'].get())
                hi = float(controls['hi'].get())
                if lo < hi:
                    data['range'] = (lo, hi)
            except (ValueError, tk.TclError):
                pass
            opts[key] = data
        if self.use_plot:
            try:
                seed = int(float(self.ex['seed'].get()))
            except (ValueError, tk.TclError):
                seed = 0
        else:
            seed = 0
        shown, xkeys = self._input_role_info()
        outputs = [i for i, var in enumerate(self.output_vars) if var.get()]
        if self.use_plot:
            display = dict(cmap=self.cmb_cmap.get(),
                           mode=MODE_KEY[self.cmb_mode.get()],
                           log=self.var_log.get(),
                           colorbar=self.var_colorbar.get(),
                           annotate=self.var_annotate.get(),
                           equal=self.var_equal.get())
        else:
            display = dict(cmap='viridis', mode='abs', log=False,
                           colorbar=True, annotate=True, equal=True)
        return dict(
            opts=opts, seed=seed, **display,
            shown_keys=shown, xkeys=xkeys, output_indices=outputs,
            output_roles={i: self.output_role_vars[i].get()
                          for i in range(len(self.output_role_vars))})

    # ------------------------------------------------------------------
    # 异步重绘
    # ------------------------------------------------------------------
    def redraw(self):
        if self.plan is None:
            return
        self.pause()
        self._seek_gen += 1
        generation = self._seek_gen
        anim_val = self.anim_cur if self.plan.has_anim else 0.0
        inp = self._snap_inputs()
        if self.use_plot:
            self.tr.set_busy(True)
        async_call(self.root, lambda: self._frame(inp, anim_val),
                   lambda result: self._seek_done(generation, anim_val,
                                                  result, inp))

    def _seek_done(self, generation, anim_val, frame, inp):
        if generation != self._seek_gen:
            return
        if self.use_plot and not self.playing:
            self.tr.set_busy(False)
        if frame is not None:
            self._paint(anim_val, frame, inp)

    def _on_close(self):
        self.pause()
        self.root.destroy()

    def _sync_anim_controls(self):
        if self.use_plot:
            super()._sync_anim_controls()

    def pause(self):
        if self.use_plot:
            super().pause()


def _self_test():
    """无需创建 Tk 窗口，检查元数据优先级、文档解析与通用说明。"""
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    doc = '''Compute a demo.

    Parameters
    ----------
    scale : float
        Multiplier applied to the input.
    mode : {'sin', 'cos'}
        Select the curve shape.

    Returns
    -------
    ndarray
        The transformed values.
    '''
    parsed = _doc_parameter_descriptions(doc)
    check('Multiplier applied to the input.' in parsed['scale'],
          'NumPy/reST 参数说明')
    check('Select the curve shape.' in parsed['mode'], '参数候选说明')
    check(not any(key in parsed for key in ('ndarray', 'Returns')),
          '参数字段不吞并返回字段')
    google = _doc_parameter_descriptions(
        'Args:\n    keepdims (bool): Keep reduced dimensions.\n'
        '    axis (int): Axis to reduce.\nReturns:\n    array: Result.')
    check(google.get('axis', '').startswith('Axis to reduce'),
          'Google 风格参数说明')
    check(_doc_parameter_descriptions(':param alpha: Gain.\n:param mode: Mode.') ==
          {'alpha': 'Gain.', 'mode': 'Mode.'}, 'Sphinx 参数说明')

    arg = fk.ArgMap('alpha', 'param', 'alpha', inspect.Parameter.empty, 'kw')
    app = object.__new__(App)
    app.spec = SimpleNamespace(
        args=[arg], inputs={},
        params={'alpha': SimpleNamespace(
            key='alpha', type=fk.P_FLOAT, default=2.0, choices=None,
            range=(0.0, 4.0), description='规格中的增益说明')}, doc='')
    app.provider = SimpleNamespace(FUNC={})
    app.func_key = 'demo'
    app.fn = lambda: None
    check(app._parameter_description(arg) == '规格中的增益说明', '规格元数据优先')

    del app.spec.params['alpha'].description
    app.provider.FUNC = {'demo': {'par': {'alpha': {'help': 'provider 的增益说明'}}}}
    check(app._parameter_description(arg) == 'provider 的增益说明', 'provider 元数据优先')

    app.provider.FUNC = {}
    app.fn = lambda: None
    app.fn.__doc__ = doc
    app.func_key = 'with_scale'
    app.spec.args = [fk.ArgMap('scale', 'param', 'scale',
                               inspect.Parameter.empty, 'kw')]
    app.spec.params = {'scale': SimpleNamespace(
        key='scale', type=fk.P_FLOAT, default=2.0, choices=None,
        range=(0.0, 4.0), label='scale')}
    check(app._parameter_description(app.spec.args[0]).startswith('Multiplier'),
          '当前函数文档说明')
    app.func_key = 'other'
    app.fn = lambda: None
    app.fn.__doc__ = None
    fallback = app._parameter_description(app.spec.args[0])
    check('缩放系数' in fallback and '默认值：2' in fallback,
          '按参数名与默认值生成通用说明')

    app.spec.args = [fk.ArgMap('mystery', 'param', 'mystery',
                               inspect.Parameter.empty, 'kw')]
    app.spec.params = {'mystery': SimpleNamespace(
        key='mystery', type=fk.P_BOOL, default=True, choices=[True, False],
        range=None, label='mystery')}
    fallback = app._parameter_description(app.spec.args[0])
    check('标量参数' in fallback and '布尔值' in fallback and
          '默认值：True' in fallback and 'True、False' in fallback,
          '未知标量参数的类型/默认值/候选说明')

    # 所有真实 provider 都必须能为每个参数给出非空说明，且不要求修改 provider。
    import plotProviders
    for provider in plotProviders.PROVIDERS:
        keys = [key for _, pairs in provider.catalog() for _, items in pairs
                for key in items]
        for key in keys:
            app.provider = provider
            app.func_key = key
            app.spec = provider.spec(key)
            app.fn = provider.resolve_fn(key)
            for current_arg in app.spec.args:
                check(bool(app._parameter_description(current_arg)),
                      f'{provider.__name__}/{key}/{current_arg.key} 参数说明')
    print(f'TESTVIEWKIT_SELFTEST_OK {len(checks)}')
    return len(checks)


if __name__ == '__main__':
    _self_test()

