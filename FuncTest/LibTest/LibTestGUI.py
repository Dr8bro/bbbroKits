# -*- coding: utf-8 -*-
"""LibTestGUI — 动态库检查台视图，复用 PlotTest 的函数测试框架。"""
import inspect
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'LibTestCore'))
from uiKit import apply_theme, async_call, CascadingComboBox
from testViewKit import App

import funcKit as fk
import LibTest
import LibTestDict as cfg


class LibTestApp(App):
    window_title = cfg.TEXT['title']
    window_geometry = '1400x940'
    window_minsize = (1120, 760)
    use_plot = True
    auto_select_on_install = False

    def __init__(self, root, target=None):
        self._load_gen = 0
        self._loading = False
        self._lib_gen = 0
        self._lib_target = ''
        self._syncing_lib = False
        self._category_map = None
        self._installed = None
        self._ctx_map = {}
        self._ctx_names = {}
        self._ctx_active = ''
        self._ctx_member_key = ''
        self._startup_error = None
        options = self._option_values(cfg.DEFAULTS)
        initial = target or cfg.DEFAULTS['target']
        try:
            provider = LibTest.make_provider(initial, **options)
        except Exception as exc:                   # noqa: BLE001
            self._startup_error = str(exc)
            initial = cfg.DEFAULTS['target']
            provider = LibTest.make_provider(initial, **options)
        super().__init__(root, (provider,), None)
        self._build_target_box()
        self.selector.set_labels(('成员组', '子组', '成员'))
        self.selector.master.configure(text=cfg.TEXT['member_box'])
        self._build_context_box()
        self._reset_context_panel()
        self._lib_target = getattr(provider, 'target', '')
        self._sync_lib_to_target(self._lib_target)
        if self._startup_error:
            self._set_status(cfg.TEXT['failed'] + '：' + self._startup_error,
                             error=True)
        else:
            self._set_status(self._loaded_status(self.provider))

    def _option_values(self, source):
        return {
            'show_private': bool(source.get('show_private', False)),
            'show_attrs': bool(source.get('show_attrs', False)),
            'guess_arrays': bool(source.get('guess_arrays', False)),
        }

    # ------------------------------------------------------------------
    # 库层级：分类 → 库名 → 子库… →（本模块成员）
    # ------------------------------------------------------------------
    def _build_target_box(self):
        box = ttk.LabelFrame(self.panel, text=cfg.TEXT['lib_box'], padding=8)
        first = self.panel.pack_slaves()[0]
        box.pack(fill=tk.X, pady=(0, 6), before=first)
        self.lib_selector = CascadingComboBox(
            box, {}, labels=self._level_label, auto_expand=True,
            on_change=self._on_lib_selected)
        self.lib_selector.pack(fill=tk.X)

        mode_row = ttk.Frame(box)
        mode_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(mode_row, text=cfg.TEXT['drill_mode'] + ':').pack(
            side=tk.LEFT)
        self.cmb_drill = ttk.Combobox(
            mode_row, state='readonly', width=6,
            values=(cfg.TEXT['drill_auto'], cfg.TEXT['drill_manual']))
        auto_default = cfg.DEFAULTS['drill_mode'] != 'manual'
        self.cmb_drill.set(cfg.TEXT['drill_auto'] if auto_default
                           else cfg.TEXT['drill_manual'])
        self.cmb_drill.pack(side=tk.LEFT, padx=(6, 10))
        self.cmb_drill.bind('<<ComboboxSelected>>',
                            lambda _e: self._on_drill_mode())
        ttk.Label(mode_row, text=cfg.TEXT['depth'] + ':').pack(side=tk.LEFT)
        self.var_depth = tk.StringVar(value=str(cfg.DEFAULTS['max_depth']))
        self.spn_depth = ttk.Spinbox(mode_row, from_=2, to=8, width=4,
                                     textvariable=self.var_depth,
                                     command=self._on_depth_changed)
        self.spn_depth.pack(side=tk.LEFT, padx=(6, 10))
        self.spn_depth.bind('<Return>', lambda _e: self._on_depth_changed())
        self.spn_depth.bind('<FocusOut>',
                            lambda _e: self._on_depth_changed())
        self.btn_drill = ttk.Button(mode_row, text=cfg.TEXT['drill'],
                                    width=6, command=self._drill)
        self.btn_drill.pack(side=tk.LEFT)
        self._apply_drill_widgets()

        manual = ttk.Frame(box)
        manual.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(manual, text=cfg.TEXT['target'] + ':').pack(side=tk.LEFT)
        self.ent_target = ttk.Entry(manual, width=20)
        self.ent_target.pack(side=tk.LEFT, fill=tk.X, expand=True,
                             padx=(6, 6))
        self.ent_target.bind('<Return>', lambda _e: self._import_entry())
        ttk.Button(manual, text=cfg.TEXT['browse'], command=self._browse).pack(
            side=tk.RIGHT)
        self.btn_import = ttk.Button(manual, text=cfg.TEXT['import'],
                                     command=self._import_entry)
        self.btn_import.pack(side=tk.RIGHT, padx=(0, 4))
        self._show_target(self.provider.target)

        options = ttk.Frame(box)
        options.pack(fill=tk.X, pady=(6, 0))
        self.var_private = tk.BooleanVar(
            value=bool(cfg.DEFAULTS['show_private']))
        self.var_attrs = tk.BooleanVar(value=bool(cfg.DEFAULTS['show_attrs']))
        self.var_guess = tk.BooleanVar(
            value=bool(cfg.DEFAULTS['guess_arrays']))
        for var, text in ((self.var_private, cfg.TEXT['private']),
                          (self.var_attrs, cfg.TEXT['attrs']),
                          (self.var_guess, cfg.TEXT['guess'])):
            ttk.Checkbutton(options, text=text, variable=var,
                            command=self._reload_current).pack(side=tk.LEFT,
                                                               padx=(0, 8))

        ttk.Label(box, text=cfg.TEXT['hint'], foreground='#666666',
                  wraplength=430, justify=tk.LEFT).pack(fill=tk.X,
                                                        pady=(4, 0))
        self.lbl_status = ttk.Label(box, text=cfg.TEXT['no_module'],
                                    wraplength=430, justify=tk.LEFT)
        self.lbl_status.pack(fill=tk.X, pady=(4, 0))
        for widget in self.cmb_script.master.grid_slaves(row=0):
            widget.grid_remove()

    def _level_label(self, index):
        if index == 0:
            return cfg.TEXT['level_category']
        if index == 1:
            return cfg.TEXT['level_library']
        return cfg.TEXT['level_sub'].format(index=index - 1)

    def _categories(self):
        if self._category_map is None:
            self._category_map = dict(cfg.CATEGORIES)
        return self._category_map

    def _all_libraries(self):
        if self._installed is None:
            self._installed = tuple(LibTest.list_installed_libraries())
        return self._installed

    def _node_choices(self, path):
        if not path:
            return (tuple(self._categories())
                    + (cfg.ALL_LIBRARIES_LABEL,))
        head = path[0]
        if len(path) == 1:
            if head == cfg.ALL_LIBRARIES_LABEL:
                return self._all_libraries()
            return tuple(self._categories().get(head, ()))
        if path[-1] == cfg.MODULE_MEMBERS:
            return ()
        target = self._module_of(path)
        if not target:
            return ()
        submodules = LibTest.list_submodules(target)
        if not submodules:
            return ()
        return (cfg.MODULE_MEMBERS,) + tuple(submodules)

    @staticmethod
    def _module_of(path):
        parts = []
        for name in path[1:]:
            if name == cfg.MODULE_MEMBERS:
                break
            parts.append(name)
        return '.'.join(parts)

    def _spine(self, path, limit):
        def build(prefix, level):
            if limit is not None and level >= limit:
                return {}
            branch = {}
            for key in self._node_choices(prefix):
                if level < len(path) and key == path[level]:
                    branch[key] = build(prefix + (key,), level + 1)
                else:
                    branch[key] = {}
            return branch
        return build((), 0)

    def _valid_prefix(self, path):
        prefix = ()
        for key in path:
            if key not in self._node_choices(prefix):
                break
            prefix += (key,)
        return prefix

    def _auto_advance(self, path, limit):
        path = tuple(path)
        while len(path) < limit:
            if path == (cfg.ALL_LIBRARIES_LABEL,):
                break
            choices = self._node_choices(path)
            if not choices:
                break
            path += (choices[0],)
        return path

    def _depth_limit(self):
        try:
            value = int(float(self.var_depth.get()))
        except (ValueError, tk.TclError):
            value = int(cfg.DEFAULTS['max_depth'])
        return max(2, min(8, value))

    def _set_lib_path(self, path, quiet=False):
        path = tuple(path)
        auto = self.cmb_drill.get() == cfg.TEXT['drill_auto']
        limit = self._depth_limit() if auto else None
        if auto:
            path = self._auto_advance(path[:limit], limit)
        path = self._valid_prefix(path)
        tree = self._spine(path, limit)
        self._syncing_lib = True
        try:
            self.lib_selector.set_levels(tree, path=path)
        finally:
            self._syncing_lib = False
        self._load_selected_module(path, quiet=quiet)

    def _on_lib_selected(self, path):
        if self._syncing_lib:
            return
        self._set_lib_path(path)

    def _path_for_target(self, target):
        target = str(target or '').strip()
        if not target:
            return None
        for category, libs in self._categories().items():
            if target in libs:
                return (category, target)
        for category, libs in self._categories().items():
            for lib in sorted(libs, key=len, reverse=True):
                if target.startswith(lib + '.'):
                    rest = tuple(target[len(lib) + 1:].split('.'))
                    return (category, lib) + rest
        return None

    def _sync_lib_to_target(self, target):
        path = self._path_for_target(target)
        if path is not None:
            self._set_lib_path(path, quiet=True)

    def _load_selected_module(self, path, quiet=False):
        module = self._module_of(path) if len(path) >= 2 else ''
        if not module:
            if not quiet:
                self._set_status(cfg.TEXT['pick_library'])
            return
        if module == self._lib_target:
            return
        self._lib_gen += 1
        generation = self._lib_gen
        options = self._current_options()
        self._set_status(cfg.TEXT['lib_loading'].format(target=module))

        def work():
            return LibTest.make_provider(module, **options)

        async_call(self.root, work,
                   lambda provider: self._lib_loaded(generation, module,
                                                     provider),
                   lambda exc: self._lib_failed(generation, module, exc))

    def _lib_loaded(self, generation, module, provider):
        if generation != self._lib_gen:
            return
        self._lib_target = module
        self._show_target(module)
        self.use_provider(provider)
        self._reset_context_panel()
        if not provider.catalog():
            self._set_status(cfg.TEXT['empty'], error=True)
            return
        self._set_status(self._loaded_status(provider))

    def _loaded_status(self, provider):
        text = cfg.TEXT['loaded'].format(summary=provider.summary())
        if not self.selector.path:
            text = f'{text} · {cfg.TEXT["pick_member"]}'
        return text

    def _parameter_description(self, arg):
        text = super()._parameter_description(arg)
        note = self.provider.spec_note(self.func_key)
        return f'{text}（{note}）' if note else text

    def _lib_failed(self, generation, module, exc):
        if generation != self._lib_gen:
            return
        self._set_status(f'{cfg.TEXT["lib_failed"].format(target=module)}'
                         f'：{exc}', error=True)

    def _apply_drill_widgets(self):
        auto = self.cmb_drill.get() == cfg.TEXT['drill_auto']
        self.lib_selector.auto_expand = auto
        self.spn_depth.config(state=tk.NORMAL if auto else tk.DISABLED)
        self.btn_drill.config(state=tk.DISABLED if auto else tk.NORMAL)

    def _on_drill_mode(self):
        self._apply_drill_widgets()
        self._set_lib_path(self.lib_selector.path, quiet=True)

    def _on_depth_changed(self):
        if self.cmb_drill.get() == cfg.TEXT['drill_auto']:
            self._set_lib_path(self.lib_selector.path, quiet=True)

    def _drill(self):
        path = tuple(self.lib_selector.path)
        choices = [item for item in self._node_choices(path)
                   if item != cfg.MODULE_MEMBERS]
        if not choices:
            self._set_status(cfg.TEXT['drill_none'])
            return
        self._set_lib_path(path + (choices[0],))

    # ------------------------------------------------------------------
    # 返回值对象：构造/调用结果可继续选择其可视化成员
    # ------------------------------------------------------------------
    def _build_context_box(self):
        box = ttk.LabelFrame(self.panel, text=cfg.TEXT['context_box'],
                             padding=8)
        first = self.panel.pack_slaves()[0]
        box.pack(fill=tk.X, pady=(0, 6), before=first)
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        ttk.Label(row, text=cfg.TEXT['object'] + ':').pack(side=tk.LEFT)
        self.cmb_object = ttk.Combobox(row, state='readonly', width=28)
        self.cmb_object.pack(side=tk.LEFT, fill=tk.X, expand=True,
                             padx=(6, 0))
        self.cmb_object.bind('<<ComboboxSelected>>',
                             lambda _e: self._on_context_object())
        self.ctx_selector = CascadingComboBox(
            box, {},
            labels=(cfg.TEXT['object_group'], cfg.TEXT['object_member']),
            on_change=self._on_context_member)
        self.ctx_selector.pack(fill=tk.X, pady=(4, 0))
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(4, 0))
        self.var_ctx_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text=cfg.TEXT['context_all'],
                        variable=self.var_ctx_all,
                        command=self._rebuild_context_tree).pack(side=tk.LEFT)
        self.lbl_chain = ttk.Label(row, text='', foreground='#666666')
        self.lbl_chain.pack(side=tk.LEFT, padx=(8, 0), fill=tk.X,
                            expand=True)

    def _reset_context_panel(self):
        self._ctx_map = {}
        self._ctx_names = {}
        self._ctx_active = ''
        self._ctx_member_key = ''
        self.cmb_object.set('')
        self.cmb_object['values'] = []
        self.ctx_selector.set_levels({})
        self.lbl_chain.config(text=cfg.TEXT['context_empty'])

    def _refresh_objects(self):
        objects = self.provider.objects() if hasattr(
            self.provider, 'objects') else []
        labels = {rec.label: rec.key for rec in objects}
        current = self.cmb_object.get()
        self._ctx_map = labels
        self.cmb_object['values'] = list(labels)
        if not labels:
            self.cmb_object.set('')
            self._ctx_active = ''
            self.ctx_selector.set_levels({})
            self.lbl_chain.config(text=cfg.TEXT['context_empty'])
            return
        if current in labels:
            self._ctx_active = labels[current]
            self.cmb_object.set(current)
            self._rebuild_context_tree()

    def _on_context_object(self):
        key = self._ctx_map.get(self.cmb_object.get())
        if not key or key == self._ctx_active:
            return
        self._ctx_active = key
        self._ctx_member_key = ''
        self._rebuild_context_tree()

    def _rebuild_context_tree(self):
        key = self._ctx_active
        if not key or key not in getattr(self.provider, '_objects', {}):
            self.ctx_selector.set_levels({})
            self.lbl_chain.config(text=cfg.TEXT['context_empty'])
            return
        tree = self.provider.context_catalog(key, self.var_ctx_all.get())
        previous = self.ctx_selector.path
        names = {}
        for group, members in tree.items():
            for name in members:
                member = self.provider.context_key(key, name)
                if member:
                    names[name] = member
        self.ctx_selector.set_levels(tree)
        self._ctx_names = names
        chosen = None
        if previous and previous[-1] in names:
            group = previous[-2] if len(previous) > 1 else None
            if group and previous[-1] in tree.get(group, {}):
                self.ctx_selector.set_path((group, previous[-1]))
                chosen = previous[-1]
        if chosen is None and self.ctx_selector.path:
            chosen = self.ctx_selector.path[-1]
        if chosen:
            self._activate_context(chosen)

    def _activate_context(self, name):
        member = self._ctx_names.get(name)
        if not member or member == self._ctx_member_key:
            return
        self._ctx_member_key = member
        self.load_function(member)
        chain = self.provider.context_chain(member)
        self.lbl_chain.config(
            text=f'{cfg.TEXT["context_chain"]}: {chain}' if chain else '')

    def _on_context_member(self, path):
        if not path:
            return
        self._activate_context(path[-1])

    def _poll_pending(self):
        take = getattr(self.provider, 'take_pending', None)
        if take is None:
            return
        pending = take()
        if not pending:
            return
        self.provider.add_object(*pending)
        self._refresh_objects()

    def _seek_done(self, generation, anim_val, frame, inp):
        current = generation == self._seek_gen
        super()._seek_done(generation, anim_val, frame, inp)
        if current:
            self._poll_pending()

    def _on_catalog_selected(self, path):
        self._ctx_member_key = ''
        if hasattr(self, 'lbl_chain'):
            self.lbl_chain.config(text='')
        super()._on_catalog_selected(path)

    def _set_status(self, text, error=False):
        self.lbl_status.configure(
            text=text, foreground='#b00020' if error else '#333333')

    def _current_options(self):
        return {
            'show_private': self.var_private.get(),
            'show_attrs': self.var_attrs.get(),
            'guess_arrays': self.var_guess.get(),
        }

    def _show_target(self, target):
        entry = getattr(self, 'ent_target', None)
        if entry is None or not entry.winfo_exists():
            return
        entry.delete(0, tk.END)
        entry.insert(0, str(target or ''))

    def _import_entry(self):
        target = self.ent_target.get().strip()
        if target:
            self._load_target(target)
        else:
            self._set_status(cfg.TEXT['empty'], error=True)

    def _browse(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['target'],
            filetypes=list(cfg.TEXT['file_types']))
        if path:
            self._show_target(path)
            self._load_target(path)

    def _reload_current(self):
        target = self._lib_target or getattr(self.provider, 'target', '')
        if target:
            self._load_target(target)

    def _load_target(self, target):
        if self._loading:
            return
        self._load_gen += 1
        generation = self._load_gen
        self._loading = True
        self.btn_import.config(state=tk.DISABLED)
        self._set_status(cfg.TEXT['loading'].format(target=target))
        options = self._current_options()

        def work():
            return LibTest.make_provider(target, **options)

        async_call(self.root, work,
                   lambda provider: self._load_done(generation, provider),
                   lambda exc: self._load_failed(generation, exc))

    def _load_done(self, generation, provider):
        if generation != self._load_gen:
            return
        self._loading = False
        self.btn_import.config(state=tk.NORMAL)
        catalog = provider.catalog()
        self.provider = provider
        self.catalog = catalog
        self._lib_target = getattr(provider, 'target', '')
        self._show_target(self._lib_target)
        self.use_provider(provider)
        self._reset_context_panel()
        self._sync_lib_to_target(self._lib_target)
        if not catalog:
            self._set_status(cfg.TEXT['empty'], error=True)
            return
        self._set_status(self._loaded_status(provider))

    def _load_failed(self, generation, exc):
        if generation != self._load_gen:
            return
        self._loading = False
        self.btn_import.config(state=tk.NORMAL)
        self._set_status(f'{cfg.TEXT["failed"]}：{exc}', error=True)
        messagebox.showerror(cfg.TEXT['failed'], str(exc), parent=self.root)

    def _probe_kind(self):
        returns = getattr(self.spec, 'returns', {}) or {}
        kind = returns.get('kind') or 'line'
        labels = returns.get('labels') or ['Output 0']
        panels = [dict(kind=kind if kind in
                       ('scalar', 'line', 'image', 'text') else 'line',
                       data=None, label=label, complex=False)
                  for label in labels]
        return kind, panels

    def test_code(self):
        inp = self._snap_inputs()
        plan = self._collect()
        cell = plan.cells[0] if plan.cells else {}
        curve = plan.curves[0] if plan.curves else {}
        merged = fk.merged_vals(plan, cell, curve, self.anim_cur)
        record = self.provider.record(self.func_key)
        lines = ['import numpy as np', *self.provider.code_import_lines('lib'),
                 f'rng = np.random.default_rng({inp["seed"]})']
        input_exprs = {}
        for arg in self.spec.args:
            if arg.role != 'in':
                continue
            expr = self._input_expr(arg.key, inp['opts'].get(arg.key, {}),
                                    self.spec.inputs[arg.key])
            if len(self.spec.inputs) > 1:
                lines.append(f'{arg.key} = {expr}')
                expr = arg.key
            input_exprs[arg.key] = expr
        if len(inp['xkeys']) == 2:
            first, second = inp['xkeys']
            lines.append(f'{first}, {second} = np.meshgrid({first}, {second})')
        ctor_exprs, call_pos, call_kw = {}, [], {}
        raw_mode = getattr(self.provider, 'is_raw', lambda key: False)(
            self.func_key)
        raw_pos = list(merged.get('args') or ()) if raw_mode else []
        raw_kw = dict(merged.get('kwargs') or {}) if raw_mode else {}
        for arg in self.spec.args:
            if raw_mode and arg.key in ('args', 'kwargs'):
                continue
            if arg.role == 'in':
                expr = input_exprs[arg.key]
            else:
                expr = repr(merged.get(arg.key,
                                       self.spec.params[arg.key].default))
            if arg.arg.startswith('_init_'):
                ctor_exprs[arg.key] = expr
            elif arg.kind == 'pos':
                call_pos.append(expr)
            else:
                call_kw[arg.arg] = expr
        if raw_mode:
            call_pos.extend(repr(value) for value in raw_pos)
            call_kw.update({name: repr(value) for name, value in
                            raw_kw.items()})

        def call_text(pos, kw):
            return ', '.join(pos + [f'{k}={v}' for k, v in kw.items()])

        owner = self.provider.code_owner_expr(self.func_key, 'lib')
        if record.kind in ('context_property', 'context_attribute'):
            lines.append(f'result = {owner}')
        elif record.kind == 'context_method':
            lines.append(f'result = {owner}({call_text(call_pos, call_kw)})')
        elif record.kind == 'class':
            lines.append(f'result = {owner}({call_text(call_pos, call_kw)})')
        elif record.kind in ('property', 'instance_method'):
            ctor_pos, ctor_kw = [], {}
            for item in record.ctor:
                expr = ctor_exprs.get(
                    f'init.{item.actual}',
                    repr(item.default if item.default is not
                         inspect.Parameter.empty else None))
                if item.kind == inspect.Parameter.KEYWORD_ONLY:
                    ctor_kw[item.actual] = expr
                else:
                    ctor_pos.append(expr)
            lines.append(
                f'obj = {owner.rsplit(".", 1)[0]}'
                f'({call_text(ctor_pos, ctor_kw)})')
            if record.kind == 'property':
                lines.append(f'result = obj.{record.name}')
            else:
                lines.append(
                    f'result = obj.{record.name}'
                    f'({call_text(call_pos, call_kw)})')
        elif record.kind == 'class_attribute':
            lines.append(f'result = {owner}')
        else:
            lines.append(f'result = {owner}({call_text(call_pos, call_kw)})')
        lines.append('print(result)')
        return '\n'.join(lines) + '\n'

    def show_test_code(self):
        super().show_test_code()
        top = getattr(self, '_code_top', None)
        if top is not None and top.winfo_exists():
            top.title(cfg.TEXT['code_title'].format(
                name=self.provider.__name__, key=self.func_key))


def main():
    root = tk.Tk()
    apply_theme(root, enabled=LibTest.TOOL_INFO.get('theme', True) is not False)
    target = sys.argv[1] if len(sys.argv) > 1 else None
    LibTestApp(root, target)
    root.mainloop()


if __name__ == '__main__':
    main()
