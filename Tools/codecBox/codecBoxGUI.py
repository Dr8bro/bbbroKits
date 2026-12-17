# -*- coding: utf-8 -*-
"""codecBoxView — 左右格式转换工作台界面。"""
import datetime
import pathlib
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'codecBoxCore'))

import codecBox
from codecBox import codecEngine, codecTransform
from uiKit import COLOR_MUTED, COLOR_SURFACE, COLOR_TEXT, HelpButton, apply_theme

PANE_ACTIONS = ('示例', '导入', '导出', '复制', '清空')
MODES = (('static', '静态模式'), ('refresh', '自动刷新'), ('example', '自动示例'))


class EditorPane:
    def __init__(self, master, title, initial_group, initial_format,
                 on_action, on_format_change, on_text_change,
                 on_wrap_change):
        self.title = title
        self.role_text = title
        self.group_key = initial_group
        self.directional = initial_group in codecTransform.DIRECTIONAL_GROUP_BY_KEY
        self._formats = () if self.directional else codecEngine.formats(initial_group)
        self.on_action = on_action
        self.on_format_change = on_format_change
        self.on_text_change = on_text_change
        self.wrap_var = tk.BooleanVar(value=False)
        self.file_path = None
        self.param_controls = {}
        self.action_buttons = []
        self._programmatic = False
        self.frame = ttk.LabelFrame(master, text=f' {title} ', padding=7)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(2, weight=1)

        toolbar = ttk.Frame(self.frame)
        toolbar.grid(row=0, column=0, sticky='ew')
        self.selector_host = ttk.Frame(toolbar)
        self.selector_host.pack(side=tk.LEFT)
        self.format_var = tk.StringVar()
        self.cmb_format = ttk.Combobox(
            self.selector_host, state='readonly', textvariable=self.format_var,
            values=[spec.label for spec in self._formats], width=18)
        self.cmb_format.pack(side=tk.LEFT)
        self.direction_button = ttk.Button(
            self.selector_host, text='', width=3, style='CodecDirection.TButton')
        self.direction_button.pack(side=tk.LEFT, padx=(8, 0))
        self.direction_button.pack_forget()
        self.cmb_format.bind('<<ComboboxSelected>>',
                            lambda _event: on_format_change(self))
        if initial_format:
            self.format_var.set(codecEngine.FORMAT_LABELS[initial_format])
        if self.directional:
            self.cmb_format.pack_forget()

        buttons = ttk.Frame(toolbar)
        buttons.pack(side=tk.RIGHT)
        for action in PANE_ACTIONS:
            button = ttk.Button(buttons, text=action, width=5,
                                command=lambda value=action: self.on_action(value, self))
            button.pack(side=tk.LEFT, padx=(3, 0))
            self.action_buttons.append(button)
        self.wrap_check = ttk.Checkbutton(
            toolbar, text='自动换行', variable=self.wrap_var,
            command=lambda: on_wrap_change(self))
        self.wrap_check.pack(side=tk.RIGHT, padx=(0, 8))

        self.param_host = ttk.Frame(self.frame)
        self.param_host.grid(row=1, column=0, sticky='ew', pady=(6, 0))
        self.param_host.columnconfigure(1, weight=1)
        if not self.directional:
            self.param_host.grid_remove()

        self.text_frame = ttk.Frame(self.frame)
        self.text_frame.grid(row=2, column=0, sticky='nsew', pady=(6, 0))
        self.text_frame.columnconfigure(0, weight=1)
        self.text_frame.rowconfigure(0, weight=1)
        self.text = tk.Text(
            self.text_frame, wrap=tk.NONE, undo=True, font=('Consolas', 10),
            bg=COLOR_SURFACE, fg=COLOR_TEXT, insertbackground=COLOR_TEXT,
            relief='solid', borderwidth=1)
        self.text.grid(row=0, column=0, sticky='nsew')
        self.vertical = ttk.Scrollbar(self.text_frame, orient='vertical',
                                      command=self.text.yview)
        self.horizontal = ttk.Scrollbar(self.text_frame, orient='horizontal',
                                        command=self.text.xview)
        self._vertical_visible = False
        self._horizontal_visible = False
        self._scrollbar_update_id = None
        self.text.configure(yscrollcommand=self.vertical.set,
                            xscrollcommand=self.horizontal.set)
        self.text.bind('<<Modified>>', self._modified)
        self.text.bind('<Configure>', lambda _event: self._schedule_scrollbar_update())
        self.text_frame.bind('<Configure>', lambda _event: self._schedule_scrollbar_update())
        self.text.after_idle(self._update_scrollbars)

        self.file_frame = ttk.Frame(self.text_frame)
        self.file_frame.columnconfigure(0, weight=1)
        self.file_label = ttk.Label(
            self.file_frame, text='', wraplength=520, justify=tk.LEFT,
            foreground=COLOR_MUTED)
        self.file_label.grid(row=0, column=0, sticky='nsew', padx=8, pady=8)
        self.file_frame.grid_remove()

        self.count = ttk.Label(self.frame, text='0 字符 · 0 UTF-8 字节',
                               foreground=COLOR_MUTED)
        self.count.grid(row=3, column=0, sticky='e', pady=(3, 0))

    @property
    def format_key(self):
        if self.directional:
            return None
        label = self.format_var.get()
        return next(spec.key for spec in self._formats if spec.label == label)

    @property
    def format_spec(self):
        return None if self.directional else codecEngine.FORMAT_BY_KEY[self.format_key]

    @property
    def is_file(self):
        return self.file_path is not None

    @property
    def display_title(self):
        return self.role_text

    def set_group(self, group):
        if group == self.group_key:
            return
        current_key = self.format_key
        self.group_key = group
        self.directional = group in codecTransform.DIRECTIONAL_GROUP_BY_KEY
        if self.directional:
            self._formats = ()
            self.cmb_format.pack_forget()
            self.frame.config(text=f' {self.role_text} ')
            self.param_host.grid()
        else:
            self._formats = codecEngine.formats(group)
            self.cmb_format.config(values=[spec.label for spec in self._formats])
            selected = next((spec for spec in self._formats
                             if spec.key == current_key), self._formats[0])
            self.format_var.set(selected.label)
            self.cmb_format.pack(side=tk.LEFT)
            self.frame.config(text=f' {self.title} ')
            self.param_host.grid_remove()

    def set_format(self, key):
        if codecEngine.FORMAT_BY_KEY[key].kind != self.group_key:
            raise ValueError('格式不属于当前功能组')
        self.format_var.set(codecEngine.FORMAT_LABELS[key])

    def set_role(self, text):
        self.role_text = text
        self.frame.config(text=f' {text} ')

    def set_direction_button(self, text, command, before=None):
        self.direction_button.configure(text=text, command=command)
        if before is None:
            self.direction_button.pack(side=tk.LEFT, padx=(8, 0))
        else:
            self.direction_button.pack(side=tk.LEFT, padx=(8, 0), before=before)

    def hide_direction_button(self):
        self.direction_button.pack_forget()

    def show_parameters(self, specs, values, on_change):
        self.param_controls = {}
        for child in self.param_host.winfo_children():
            child.destroy()
        if not specs:
            self.param_host.grid_remove()
            return
        self.param_host.grid(row=1, column=0, sticky='ew', pady=(6, 0))
        for row, spec in enumerate(specs):
            ttk.Label(self.param_host, text=spec.label + '：').grid(
                row=row, column=0, sticky='e', padx=(0, 6), pady=2)
            if spec.kind == 'choice':
                var = tk.StringVar(value=str(values.get(spec.key, spec.default)))
                widget = ttk.Combobox(self.param_host, state='readonly',
                                      textvariable=var, values=list(spec.choices),
                                      width=24)
                widget.bind('<<ComboboxSelected>>',
                            lambda _event: on_change())
            else:
                var = tk.StringVar(value=str(values.get(spec.key, spec.default)))
                widget = ttk.Entry(self.param_host, textvariable=var, width=25,
                                   show='*' if spec.kind == 'password' else '')
                widget.bind('<Return>', lambda _event: on_change())
                widget.bind('<FocusOut>', lambda _event: on_change())
            widget.grid(row=row, column=1, sticky='ew', pady=2)
            self.param_controls[spec.key] = (spec, var, widget)

    def param_values(self):
        return {key: var.get() for key, (_spec, var, _widget) in self.param_controls.items()}

    def set_parameters_enabled(self, enabled):
        state = '!disabled' if enabled else 'disabled'
        for _spec, _var, widget in self.param_controls.values():
            widget.state([state])

    def set_actions_enabled(self, enabled):
        state = '!disabled' if enabled else 'disabled'
        for button in self.action_buttons:
            button.state([state])

    def set_wrap(self, enabled):
        self.text.config(wrap='word' if enabled else 'none')
        self._schedule_scrollbar_update()

    def _schedule_scrollbar_update(self):
        if self._scrollbar_update_id is not None:
            try:
                self.text.after_cancel(self._scrollbar_update_id)
            except tk.TclError:
                pass
        self._scrollbar_update_id = self.text.after_idle(self._update_scrollbars)

    def _update_scrollbars(self):
        self._scrollbar_update_id = None
        if self.is_file:
            vertical = horizontal = False
        else:
            top, bottom = self.text.yview()
            vertical = top > 0.001 or bottom < 0.999
            if self.text.cget('wrap') == 'none':
                left, right = self.text.xview()
                horizontal = left > 0.001 or right < 0.999
            else:
                horizontal = False
        if vertical != self._vertical_visible:
            self._vertical_visible = vertical
            if vertical:
                self.vertical.grid(row=0, column=1, sticky='ns')
            else:
                self.vertical.grid_remove()
        if horizontal != self._horizontal_visible:
            self._horizontal_visible = horizontal
            if horizontal:
                self.horizontal.grid(row=1, column=0, sticky='ew', pady=(2, 0))
            else:
                self.horizontal.grid_remove()

    def get_source(self):
        return self.file_path if self.is_file else self.get_text()

    def get_text(self):
        return self.text.get('1.0', 'end-1c')

    def set_text(self, value):
        self._programmatic = True
        self.file_path = None
        self.file_frame.grid_remove()
        self.text.grid(row=0, column=0, sticky='nsew')
        self.text.delete('1.0', tk.END)
        self.text.insert('1.0', value)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self._update_count()
        self.text.after_idle(self._finish_programmatic_edit)

    def _finish_programmatic_edit(self):
        self.text.edit_modified(False)
        self._programmatic = False
        self._schedule_scrollbar_update()

    def set_text_enabled(self, enabled):
        self.text.config(state='normal' if enabled else 'disabled')

    def set_file(self, info):
        self._programmatic = True
        self.text.delete('1.0', tk.END)
        self.text.edit_modified(False)
        self.text.after_idle(self._finish_programmatic_edit)
        self.file_path = pathlib.Path(info.path)
        self.text.grid_remove()
        self.file_frame.grid(row=0, column=0, sticky='nsew')
        modified = datetime.datetime.fromtimestamp(info.modified).strftime('%Y-%m-%d %H:%M:%S')
        self.file_label.config(
            text=f'文件模式（未加载文本）\n\n路径：{info.path}\n'
                 f'大小：{info.size:,} 字节（{info.size / 1024 / 1024:.2f} MiB）\n'
                 f'修改时间：{modified}\n\n转换与导出在后台读取文件。')
        self.count.config(text=f'{info.size:,} 字节 · 文件路径模式')

    def set_bytes(self, value):
        try:
            self.set_text(value.decode('utf-8'))
        except UnicodeDecodeError:
            self.set_text(value.hex(' '))

    def set_result(self, result):
        if result.kind == 'file':
            info = codecBox.file_info(result.value)
            self.set_file(info)
        elif result.kind == 'text':
            self.set_text(result.value)
        elif result.kind == 'bytes':
            self.set_bytes(result.value)
        else:
            raise ValueError(f'未知结果类型：{result.kind}')

    def clear(self):
        self.set_text('')

    def _update_count(self):
        if self.is_file:
            return
        text = self.get_text()
        try:
            size = len(text.encode('utf-8'))
        except UnicodeEncodeError:
            size = 0
        self.count.config(text=f'{len(text)} 字符 · {size} UTF-8 字节')

    def _modified(self, _event):
        if self._programmatic or not self.text.edit_modified():
            return
        self._update_count()
        self.text.edit_modified(False)
        self._schedule_scrollbar_update()
        self.on_text_change(self)


class CodecBoxApp:
    def __init__(self, root):
        self.root = root
        root.title('codecBox — 左右格式转换工作台')
        root.geometry('1500x920')
        root.minsize(1160, 760)
        apply_theme(root)
        self.mode = 'static'
        self.direction = 'encode'
        self.subgroup_key = None
        self.algorithm_key = None
        self.algorithm_params = {}
        self._job = None
        self._job_gen = 0
        self._refresh_id = None
        self._temp_results = []
        self._job_events = []
        self._result_lock = threading.Lock()
        self._rebuilding = False
        self._closing = False

        outer = ttk.Frame(root, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)

        config = ttk.Frame(outer)
        config.pack(fill=tk.X, pady=(8, 0))
        self.mode_var = tk.StringVar(value='静态模式')
        self.cmb_mode = ttk.Combobox(
            config, state='readonly', textvariable=self.mode_var,
            values=[label for _key, label in MODES], width=12)
        self.cmb_mode.pack(side=tk.LEFT, padx=(0, 8))
        self.cmb_mode.bind('<<ComboboxSelected>>', self._mode_selected)
        self.group_var = tk.StringVar(value=codecEngine.FORMAT_GROUP_LABELS['structured'])
        self.cmb_group = ttk.Combobox(
            config, state='readonly', textvariable=self.group_var,
            values=[label for _key, label in codecTransform.WORK_GROUPS], width=18)
        self.cmb_group.pack(side=tk.LEFT, padx=(0, 8))
        self.cmb_group.bind('<<ComboboxSelected>>', self._group_selected)
        self.subgroup_var = tk.StringVar()
        self.cmb_subgroup = ttk.Combobox(
            config, state='readonly', textvariable=self.subgroup_var,
            values=[], width=16)
        self.cmb_subgroup.pack(side=tk.LEFT)
        self.cmb_subgroup.pack_forget()
        self.cmb_subgroup.bind('<<ComboboxSelected>>', self._subgroup_selected)
        self.running_label = ttk.Label(config, text='', foreground='#b06000')
        self.running_label.pack(side=tk.RIGHT, padx=(8, 0))
        self.cancel_button = ttk.Button(config, text='中断', command=self.cancel_job)
        self.cancel_button.pack(side=tk.RIGHT)
        self.cancel_button.pack_forget()
        HelpButton(
            config,
            '静态模式：点击箭头手动转换。\n'
            '自动刷新：格式、算法、参数或文本变化后，按另一侧数据自动转换。\n'
            '自动示例：格式或算法变化后，自动填入对应示例。\n'
            '⏭ 执行压缩或加密，⏮ 执行解压或解密。\n'
            '大文件只在两侧显示路径和元数据，转换与导出均在后台执行。\n'
            'AES-GCM、ChaCha20-Poly1305 和 Fernet 需要 cryptography；XOR 仅用于教学。',
            title='使用说明').pack(side=tk.RIGHT)

        self.help_label = ttk.Label(outer, text='', wraplength=1100,
                                    foreground=COLOR_MUTED, justify=tk.LEFT)
        self.help_label.pack(fill=tk.X, pady=(5, 0))
        self.help_label.bind('<Configure>', lambda event: self.help_label.config(
            wraplength=max(500, event.width)))

        work = ttk.Frame(outer)
        work.pack(fill=tk.BOTH, expand=True, pady=(7, 0))
        work.columnconfigure(0, weight=1, uniform='pane')
        work.columnconfigure(1, weight=0)
        work.columnconfigure(2, weight=1, uniform='pane')
        work.rowconfigure(0, weight=1)
        self.left = EditorPane(work, '左侧', 'structured', 'json',
                               self._pane_action, self._format_changed,
                               self._pane_text_changed, self._wrap_changed)
        self.right = EditorPane(work, '右侧', 'structured', 'yaml',
                                self._pane_action, self._format_changed,
                                self._pane_text_changed, self._wrap_changed)
        self.left.frame.grid(row=0, column=0, sticky='nsew', padx=(0, 5))
        self.right.frame.grid(row=0, column=2, sticky='nsew', padx=(5, 0))

        self.algorithm_var = tk.StringVar()
        self.cmb_algorithm = ttk.Combobox(
            self.left.selector_host, state='readonly',
            textvariable=self.algorithm_var, values=[], width=24)
        self.cmb_algorithm.pack(side=tk.LEFT)
        self.cmb_algorithm.pack_forget()
        self.cmb_algorithm.bind('<<ComboboxSelected>>', self._algorithm_selected)
        button_font = ('TkDefaultFont', 14, 'bold')
        ttk.Style(root).configure('CodecDirection.TButton', font=button_font)
        self.left.set_direction_button('⏭', lambda: self.convert(True))
        self.right.set_direction_button('⏮', lambda: self.convert(False))

        # 两侧转换键始终位于各自 GroupBox 的工具栏，中间仅保留布局间距。
        self.center = ttk.Frame(work, width=16)
        self.center.grid(row=0, column=1, sticky='ns')
        self.center.grid_propagate(False)

        actions = ttk.Frame(outer)
        actions.pack(fill=tk.X, pady=(8, 0))
        self.summary = ttk.Label(actions, text='', foreground=COLOR_MUTED)
        self.summary.pack(side=tk.LEFT)
        self.status = ttk.Label(actions, text='请选择左右格式并输入内容',
                                foreground=COLOR_MUTED, anchor='e',
                                wraplength=760, justify=tk.RIGHT)
        self.status.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(12, 0))
        self._refresh_summary()
        self._format_changed(update_status=False)
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    @property
    def group_key(self):
        return codecTransform.WORK_GROUP_BY_LABEL[self.group_var.get()]

    @property
    def is_directional(self):
        return self.group_key in codecTransform.DIRECTIONAL_GROUP_BY_KEY

    def _set_status(self, text, error=False):
        self.status.config(text=text, foreground='#b3261e' if error else COLOR_MUTED)

    def _refresh_summary(self):
        self.summary.config(
            text=f'{len(codecTransform.WORK_GROUPS)} 个功能组 · '
                 f'{len(codecEngine.FORMATS)} 种格式 · '
                 f'{len(codecTransform.ALGORITHMS)} 种压缩/加密算法')

    def _group_selected(self, _event):
        self.set_format_group(self.group_key)

    def set_format_group(self, group, update_status=True):
        if group not in codecTransform.WORK_GROUP_LABELS:
            raise ValueError(f'未知格式功能组：{group}')
        if self._job:
            self.cancel_job()
        self.group_var.set(codecTransform.WORK_GROUP_LABELS[group])
        self.left.set_group(group)
        self.right.set_group(group)
        self.subgroup_key = None
        self.algorithm_key = None
        self.algorithm_params = {}
        if self.is_directional:
            self.cmb_subgroup.pack(side=tk.LEFT)
            self.left.set_direction_button('⏭', lambda: self.convert(True))
            self.cmb_algorithm.pack(side=tk.LEFT, before=self.left.direction_button)
            self.right.set_direction_button('⏮', lambda: self.convert(False))
            self.direction = 'encode'
            self._set_subgroups(group)
            self.left.set_role(codecTransform.DIRECTIONAL_GROUP_BY_KEY[group].source_label)
            self.right.set_role(codecTransform.DIRECTIONAL_GROUP_BY_KEY[group].target_label)
        else:
            self.cmb_subgroup.pack_forget()
            self.cmb_algorithm.pack_forget()
            self.left.set_direction_button('⏭', lambda: self.convert(True))
            self.right.set_direction_button('⏮', lambda: self.convert(False))
            self.left.cmb_format.pack(side=tk.LEFT)
            self.left.set_role('左侧')
            self.right.set_role('右侧')
        self._format_changed(update_status=update_status)
        if self.mode == 'example':
            if self.is_directional:
                self._load_direction_sample()
            else:
                self._load_sample(self.left)
                self._load_sample(self.right)
        elif self.mode == 'refresh':
            self._schedule_refresh(self.left, self.right)

    def _set_subgroups(self, group):
        items = codecTransform.SUBGROUPS[group]
        self.cmb_subgroup.config(values=[codecTransform.SUBGROUP_LABELS[group][key]
                                         for key, _label in items])
        preferred = ('modern' if group == 'encryption' else 'stream')
        self.subgroup_key = preferred if preferred in dict(items) else items[0][0]
        self.subgroup_var.set(codecTransform.SUBGROUP_LABELS[group][self.subgroup_key])
        self._set_algorithms()

    def _set_algorithms(self):
        items = codecTransform.algorithms(self.group_key, self.subgroup_key)
        keys = [algorithm.key for algorithm in items]
        self.cmb_algorithm.config(values=[
            algorithm.label + ('' if codecTransform.algorithm_available(algorithm.key)
                               else '（缺少 cryptography）')
            for algorithm in items])
        self.algorithm_key = codecTransform.default_algorithm(self.group_key) \
            if self.subgroup_key == codecTransform.SUBGROUPS[self.group_key][0][0] \
            else items[0].key
        if self.algorithm_key not in keys:
            self.algorithm_key = items[0].key
        algorithm = codecTransform.ALGORITHM_BY_KEY[self.algorithm_key]
        self.algorithm_var.set(algorithm.label)
        self.algorithm_params = codecTransform.default_params(self.algorithm_key)
        self._rebuild_parameters()

    def _subgroup_selected(self, _event):
        label = self.subgroup_var.get()
        self.subgroup_key = next(key for key, value in
                                 codecTransform.SUBGROUPS[self.group_key]
                                 if codecTransform.SUBGROUP_LABELS[self.group_key][key] == label)
        self._set_algorithms()
        self._selection_changed()

    def _algorithm_selected(self, _event):
        label = self.algorithm_var.get().replace('（缺少 cryptography）', '')
        self.algorithm_key = next(algorithm.key for algorithm in
                                  codecTransform.algorithms(self.group_key, self.subgroup_key)
                                  if algorithm.label == label)
        self.algorithm_params = codecTransform.default_params(self.algorithm_key)
        self._rebuild_parameters()
        self._selection_changed()

    def _rebuild_parameters(self):
        if not self.is_directional or not self.algorithm_key:
            self.left.show_parameters((), {}, self._parameter_changed)
            return
        self._rebuilding = True
        try:
            specs = codecTransform.visible_parameters(
                self.algorithm_key, self.direction, self.algorithm_params)
            self.left.show_parameters(specs, self.algorithm_params,
                                      self._parameter_changed)
        finally:
            self._rebuilding = False

    def _parameter_changed(self):
        if self._rebuilding or self._job or not self.algorithm_key:
            return
        values = self.left.param_values()
        old_kdf = self.algorithm_params.get('kdf')
        self.algorithm_params.update(values)
        if values.get('kdf') != old_kdf:
            self._rebuild_parameters()
        self._selection_changed()

    def _selection_changed(self):
        self._update_help()
        if self.mode == 'example':
            self._load_direction_sample()
        elif self.mode == 'refresh':
            source, target = ((self.left, self.right) if self.direction == 'encode'
                              else (self.right, self.left))
            self._schedule_refresh(source, target)

    def _mode_selected(self, _event):
        label = self.mode_var.get()
        self.mode = next(key for key, value in MODES if value == label)
        if self.mode == 'example':
            if self.is_directional:
                self._load_direction_sample()
            else:
                self._load_sample(self.left)
                self._load_sample(self.right)
        elif self.mode == 'refresh':
            self._schedule_refresh(self.left, self.right)
        self._set_status(f'工作模式：{label}')

    def _wrap_changed(self, pane):
        enabled = bool(pane.wrap_var.get())
        pane.set_wrap(enabled)
        self._set_status(f'{pane.display_title}自动换行已开启' if enabled
                         else f'{pane.display_title}自动换行已关闭')

    def _format_changed(self, pane=None, update_status=True):
        group_key = self.group_key
        if self.is_directional:
            algorithm = codecTransform.ALGORITHM_BY_KEY[self.algorithm_key]
            action = '压缩' if group_key == 'compression' else '加密'
            reverse = '解压' if group_key == 'compression' else '解密'
            self._update_help()
            if update_status:
                self._set_status(f'{algorithm.label}：⏭ {action}，⏮ {reverse}')
            return
        left = self.left.format_spec.label
        right = self.right.format_spec.label
        self.help_label.config(
            text=f'当前功能组：{codecEngine.FORMAT_GROUP_LABELS[group_key]}'
                 f'（{len(codecEngine.formats(group_key))} 种格式）。'
                 f'当前组合：{left} ⇄ {right}。⏭ 将左侧内容转换为右侧格式；'
                 f'⏮ 将右侧内容转换为左侧格式。')
        if update_status:
            self._set_status(f'格式已更新：{left} ⇄ {right}')
        if pane is not None and self.mode == 'example':
            self._load_sample(pane)
        elif pane is not None and self.mode == 'refresh':
            source, target = ((self.right, self.left) if pane is self.left
                              else (self.left, self.right))
            self._schedule_refresh(source, target)

    def _update_help(self):
        if not self.is_directional:
            return
        group = codecTransform.DIRECTIONAL_GROUP_BY_KEY[self.group_key]
        algorithm = codecTransform.ALGORITHM_BY_KEY[self.algorithm_key]
        action = '压缩' if self.group_key == 'compression' else '加密'
        reverse = '解压' if self.group_key == 'compression' else '解密'
        self.help_label.config(
            text=f'当前功能组：{group.label}。算法：{algorithm.label}。'
                 f'⏭ 执行{action}，⏮ 执行{reverse}。{algorithm.help}')

    def _pane_text_changed(self, pane):
        if self._job or self.mode != 'refresh':
            return
        if self.is_directional:
            direction = 'encode' if pane is self.left else 'decode'
            if direction != self.direction:
                self.direction = direction
                self._rebuild_parameters()
            source, target = ((self.left, self.right) if self.direction == 'encode'
                              else (self.right, self.left))
        else:
            source, target = pane, self.right if pane is self.left else self.left
        self._schedule_refresh(source, target)

    def _schedule_refresh(self, source, target):
        if self.mode != 'refresh' or self._job:
            return
        if self._refresh_id is not None:
            try:
                self.root.after_cancel(self._refresh_id)
            except tk.TclError:
                pass
        self._refresh_id = self.root.after(300, lambda: self._run_refresh(source, target))

    def _run_refresh(self, source, target):
        self._refresh_id = None
        if self.mode != 'refresh' or self._job:
            return
        self._convert_source_target(source, target)

    def _convert_source_target(self, source, target):
        if self.is_directional:
            direction = 'encode' if source is self.left else 'decode'
            if direction != self.direction:
                self.direction = direction
                self._rebuild_parameters()
            self._start_transform(direction)
        else:
            self._start_format(source is self.left)

    def convert(self, to_right=True):
        if self._job:
            return
        if self.is_directional:
            self.direction = 'encode' if to_right else 'decode'
            self._rebuild_parameters()
            self._start_transform(self.direction)
        else:
            self._start_format(to_right)

    def _start_format(self, to_right):
        source, target = (self.left, self.right) if to_right else (self.right, self.left)
        source_key, target_key = source.format_key, target.format_key
        value = source.get_source()
        self._start_job(
            f'{source.format_spec.label} → {target.format_spec.label}',
            lambda token: codecBox.run_format(source_key, target_key, value, token),
            target)

    def _start_transform(self, direction):
        source, target = ((self.left, self.right) if direction == 'encode'
                          else (self.right, self.left))
        key = self.algorithm_key
        params = dict(self.algorithm_params)
        value = source.get_source()
        action = ('压缩' if self.group_key == 'compression' else '加密') \
            if direction == 'encode' else ('解压' if self.group_key == 'compression' else '解密')
        self._start_job(
            f'{codecTransform.ALGORITHM_BY_KEY[key].label} · {action}',
            lambda token: codecBox.run_transform(key, direction, value, params, token),
            target)

    def _start_job(self, label, fn, target=None, on_success=None):
        if self._job:
            return
        token = codecBox.CancelToken()
        events = queue.Queue()
        self._job_events.append(events)
        self._job_gen += 1
        generation = self._job_gen
        self._job = {'token': token, 'label': label}

        def work():
            try:
                result = fn(token)
                with self._result_lock:
                    if self._closing:
                        codecBox.cleanup_result(result)
                    else:
                        events.put(('ok', result))
            except codecBox.Cancelled:
                events.put(('cancelled', None))
            except Exception as exc:
                events.put(('error', exc))

        threading.Thread(target=work, daemon=True).start()
        self._set_busy(True, label)
        self._poll_job(generation, events, target, on_success)

    def _poll_job(self, generation, events, target, on_success):
        if self._closing:
            return
        try:
            state, value = events.get_nowait()
        except queue.Empty:
            self.root.after(50, lambda: self._poll_job(
                generation, events, target, on_success))
            return
        if events in self._job_events:
            self._job_events.remove(events)
        if generation != self._job_gen:
            if state == 'ok':
                codecBox.cleanup_result(value)
            return
        self._job = None
        self._set_busy(False)
        if state == 'cancelled':
            self._set_status('任务已中断')
        elif state == 'error':
            self._set_status(f'运行失败：{value}', error=True)
        else:
            if target is not None:
                self._discard_temp(target)
                target.set_result(value)
                if value.kind == 'file':
                    self._temp_results.append(value)
                self._set_status(
                    f'{self._job_label if hasattr(self, "_job_label") else "转换"}完成：'
                    f'输入 {value.source_size:,} 字节，结果 {value.size:,} 字节')
            elif on_success is not None:
                on_success(value)
            else:
                self._set_status(f'完成：{value}')
        if self.mode == 'refresh' and target is not None:
            pass

    def _discard_temp(self, pane):
        if not pane.is_file:
            return
        for result in list(self._temp_results):
            if result.kind == 'file' and result.value == pane.file_path:
                codecBox.cleanup_result(result)
                self._temp_results.remove(result)

    def _set_busy(self, busy, label=''):
        self._job_label = label
        self.running_label.config(text=f'运行中：{label}' if busy else '')
        if busy:
            self.cancel_button.pack(side=tk.RIGHT)
        else:
            self.cancel_button.pack_forget()
        controls = [self.cmb_group, self.cmb_mode,
                    self.cmb_subgroup, self.cmb_algorithm,
                    self.left.direction_button, self.right.direction_button,
                    self.left.wrap_check, self.right.wrap_check,
                    self.left.cmb_format, self.right.cmb_format]
        for control in controls:
            control.state(['disabled' if busy else '!disabled'])
        self.cancel_button.config(state='!disabled' if busy else 'disabled')
        self.left.set_actions_enabled(not busy)
        self.right.set_actions_enabled(not busy)
        self.left.set_parameters_enabled(not busy)
        self.left.set_text_enabled(not busy)
        self.right.set_text_enabled(not busy)
        if busy:
            self._set_status(f'运行中：{label}')

    def cancel_job(self):
        if not self._job:
            return
        self._job['token'].cancel()
        self._job_gen += 1
        self._job = None
        self._set_busy(False)
        self._set_status('任务已中断')

    def _pane_action(self, action, pane):
        if action == '示例':
            self._load_sample(pane)
        elif action == '导入':
            self._import_file(pane)
        elif action == '导出':
            self._export_file(pane)
        elif action == '复制':
            self._copy(pane)
        elif action == '清空':
            pane.clear()
            self._set_status(f'{pane.display_title}已清空')

    def _load_sample(self, pane):
        try:
            if self.is_directional:
                direction = 'encode' if pane is self.left else 'decode'
                self.direction = direction
                params = dict(self.algorithm_params)
                if direction == 'decode':
                    if self.algorithm_key == 'xor' and not params.get('key'):
                        params['key'] = '示例密钥'
                    elif self.algorithm_key != 'xor' and not params.get('password'):
                        params['password'] = '示例密码'
                    self.algorithm_params = params
                    self._rebuild_parameters()
                sample = codecTransform.sample_for(
                    self.algorithm_key, direction, self.algorithm_params)
            else:
                sample = codecEngine.sample_for_format(pane.format_key)
        except Exception as exc:
            self._set_status(f'示例加载失败：{exc}', error=True)
            return
        pane.set_text(sample)
        self._set_status(f'已向{pane.display_title}载入示例')
        if self.mode == 'refresh':
            source, target = ((self.left, self.right) if pane is self.left
                              else (self.right, self.left))
            self._schedule_refresh(source, target)

    def _load_direction_sample(self):
        if not self.is_directional:
            return
        source, target = ((self.left, self.right) if self.direction == 'encode'
                          else (self.right, self.left))
        try:
            if self.direction == 'decode':
                params = dict(self.algorithm_params)
                if self.algorithm_key == 'xor' and not params.get('key'):
                    params['key'] = '示例密钥'
                elif self.algorithm_key != 'xor' and not params.get('password'):
                    params['password'] = '示例密码'
                self.algorithm_params = params
                self._rebuild_parameters()
            source.set_text(codecTransform.sample_for(
                self.algorithm_key, self.direction, self.algorithm_params))
            target.clear()
        except Exception as exc:
            self._set_status(f'示例加载失败：{exc}', error=True)

    def _import_file(self, pane):
        path = filedialog.askopenfilename(title=f'导入到{pane.display_title}', parent=self.root)
        if not path:
            return
        try:
            info = codecBox.file_info(path)
        except (OSError, ValueError) as exc:
            self._set_status(f'读取失败：{exc}', error=True)
            return
        if info.size > codecBox.INLINE_LIMIT:
            pane.set_file(info)
            self._set_status(f'{pane.display_title}已导入文件路径：{info.path}（{info.size:,} 字节）')
            self._pane_text_changed(pane)
            return
        try:
            data = info.path.read_bytes()
            if self.is_directional:
                try:
                    pane.set_text(data.decode('utf-8'))
                except UnicodeDecodeError:
                    pane.set_file(info)
            elif pane.format_spec.kind == 'bytes':
                pane.set_text(codecEngine.encode_format(pane.format_key, data))
            else:
                try:
                    pane.set_text(data.decode('utf-8'))
                except UnicodeDecodeError:
                    self.set_format_group('bytes', update_status=False)
                    pane.set_format('hex')
                    pane.set_text(codecEngine.encode_format('hex', data))
                    self._format_changed(update_status=False)
        except Exception as exc:
            self._set_status(f'导入失败：{exc}', error=True)
            return
        self._set_status(f'{pane.display_title}已导入 {len(data):,} 字节：{info.path}')
        self._pane_text_changed(pane)

    def _export_file(self, pane):
        if self.is_directional:
            extension = '.txt' if pane is self.left else '.bin'
        else:
            extension = '.bin' if pane.format_spec.kind == 'bytes' else '.txt'
        path = filedialog.asksaveasfilename(
            title=f'导出{pane.display_title}', defaultextension=extension,
            filetypes=[('文本文件', '*.txt'), ('二进制文件', '*.bin'),
                       ('所有文件', '*.*')], parent=self.root)
        if not path:
            return
        source = pane.get_source()
        group = self.group_key
        format_key = None if self.is_directional else pane.format_key
        algorithm_key = self.algorithm_key
        params = dict(self.algorithm_params)
        role = 'target' if pane is self.right else 'source'

        def done(size):
            self._set_status(f'{pane.display_title}已导出 {size:,} 字节：{path}')

        self._start_job(
            f'导出 {pane.display_title}',
            lambda token: codecBox.export_pane(
                group, source, path, format_key=format_key,
                algorithm_key=algorithm_key, role=role, params=params, cancel=token),
            on_success=done)

    def _copy(self, pane):
        text = str(pane.file_path) if pane.is_file else pane.get_text()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self._set_status(f'{pane.display_title}已复制到剪贴板')

    def _on_close(self):
        with self._result_lock:
            self._closing = True
            if self._job:
                self._job['token'].cancel()
            if self._refresh_id is not None:
                try:
                    self.root.after_cancel(self._refresh_id)
                except tk.TclError:
                    pass
            for result in self._temp_results:
                codecBox.cleanup_result(result)
            self._temp_results.clear()
            for events in self._job_events:
                while True:
                    try:
                        state, value = events.get_nowait()
                    except queue.Empty:
                        break
                    if state == 'ok':
                        codecBox.cleanup_result(value)
            self._job_events.clear()
        self.root.destroy()


def main():
    root = tk.Tk()
    CodecBoxApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
