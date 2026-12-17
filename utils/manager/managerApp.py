"""managerApp — Manager GUI 主界面：App 界面组装、语言切换、主题与输出轮询。

运行、进程管理、结构调整、文档与导出等操作位于 managerActions.AppActions。
"""
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from managerSettings import (environment_cache, load_language,
                             save_environment_cache, translate)
import manager as mg
import themeKit
from uiKit import (COLOR_BG, COLOR_BORDER, COLOR_SURFACE, COLOR_TEXT,
                   HelpButton, apply_theme)
from managerToolTexts import TOOL_EN
from managerDialogs import AutoScrollbar, ThemeDialog
from managerActions import AppActions


class App(AppActions):
    def __init__(self, root):
        self.root = root
        self.language = load_language()
        if self.language not in ('zh', 'en'):
            self.language = 'zh'
        self.theme_settings = themeKit.settings()
        self.theme_enabled = tk.BooleanVar(value=self.theme_settings['enabled'])
        self.theme_preset = tk.StringVar(value=self.theme_settings['preset'])
        self._status_key = ('ready', {})
        root.title(self.tr('window_title'))
        root.geometry('1220x900')
        root.minsize(1080, 680)
        apply_theme(root)

        body = ttk.Frame(root, padding=8)
        body.pack(fill=tk.BOTH, expand=True)
        self.paned = paned = tk.PanedWindow(
            body, orient=tk.HORIZONTAL, sashwidth=2, sashrelief=tk.FLAT,
            bg=COLOR_BORDER, cursor='hand2', opaqueresize=True,
            showhandle=False)
        paned.pack(fill=tk.BOTH, expand=True)
        self.left_box = left = ttk.LabelFrame(
            paned, text=self.tr('tools'), padding=6, width=380)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(left, columns=(), show='tree',
                                 selectmode='browse', height=25)
        self.tree_scroll = sb = AutoScrollbar(left, orient=tk.VERTICAL,
                                              command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        sb.grid(row=0, column=1, sticky='ns')
        self.tree.column('#0', width=1, minwidth=240, stretch=True)
        self.items = {}
        self._build_tree()
        self.tree.bind('<<TreeviewSelect>>', self._select)
        self.tree.bind('<Configure>', lambda _event: self.tree_scroll.set(
            *self.tree.yview()))
        self.tree.bind('<Double-1>', lambda e: self.launch_gui())
        paned.add(left, width=380, minsize=260, stretch='never')

        right = ttk.Frame(paned)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        canvas = tk.Canvas(right, bg=COLOR_BG, highlightthickness=0)
        right_scroll = ttk.Scrollbar(right, orient=tk.VERTICAL,
                                     command=canvas.yview)
        canvas.configure(yscrollcommand=right_scroll.set)
        canvas.grid(row=0, column=0, sticky='nsew')
        right_scroll.grid(row=0, column=1, sticky='ns')
        content = ttk.Frame(canvas, padding=(8, 0, 0, 0))
        content_id = canvas.create_window(0, 0, anchor='nw', window=content)
        content_height = 1
        content_size = (0, 0)
        right_scroll_visible = True

        def update_right_scrollbar():
            nonlocal right_scroll_visible
            visible = content_height > right.winfo_height()
            if visible == right_scroll_visible:
                return
            right_scroll_visible = visible
            if visible:
                right_scroll.grid(row=0, column=1, sticky='ns')
            else:
                right_scroll.grid_remove()

        def sync_scroll():
            nonlocal content_height, content_size
            width = max(1, canvas.winfo_width())
            min_height = 0
            for child in content.pack_slaves():
                pady = child.pack_info().get('pady', 0)
                if isinstance(pady, (tuple, list)):
                    pady = sum(pady)
                min_height += child.winfo_reqheight() + int(pady)
            height = max(min_height, canvas.winfo_height())
            content_height = height
            if (width, height) == content_size:
                return
            content_size = (width, height)
            canvas.itemconfigure(content_id, width=width, height=height)
            canvas.configure(scrollregion=(0, 0, width, height))
            canvas.after_idle(update_right_scrollbar)

        content.bind('<Configure>', lambda _event: sync_scroll())
        canvas.bind('<Configure>', lambda _event: sync_scroll())
        paned.add(right, minsize=620, stretch='always')

        self.cur_box = cur_box = ttk.LabelFrame(
            content, text=self.tr('current_tool'), padding=6)
        cur_box.pack(fill=tk.X)
        head = ttk.Frame(cur_box)
        head.pack(fill=tk.X)
        self.help_button = HelpButton(
            head, self.tr('manager_help'),
            title=self.tr('manager_help_title'),
            close_text=self.tr('close'))
        self.help_button.pack(side=tk.RIGHT)
        self.btn_lang = ttk.Button(head, text='English', width=8,
                                   command=self.toggle_language)
        self.btn_lang.pack(side=tk.RIGHT, padx=(0, 6))
        self.lbl_desc = ttk.Label(cur_box, text=self.tr('no_selection'),
                                  wraplength=810, justify=tk.LEFT)
        self.lbl_desc.pack(anchor='w', pady=(4, 0))
        cur_box.bind('<Configure>', lambda event: self.lbl_desc.config(
            wraplength=max(300, event.width - 24)))
        self.lbl_desc.bind('<Configure>', lambda _event: sync_scroll())

        actions = ttk.Frame(content)
        actions.pack(fill=tk.X, pady=(6, 0))
        tool_column = ttk.Frame(actions)
        tool_column.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tool_box = tool_box = ttk.Frame(tool_column, padding=6)
        tool_box.pack(fill=tk.X)
        self.btn_preview_doc = ttk.Button(
            tool_box, text=self.tr('preview_doc'), command=self.preview_doc)
        self.btn_doc = ttk.Button(tool_box, text=self.tr('view_doc'),
                                  command=self.view_doc)
        self.btn_stats = ttk.Button(tool_box, text=self.tr('code_stats'),
                                    command=self.view_code_stats)
        self.btn_tool_info = ttk.Button(
            tool_box, text=self.tr('tool_information'), command=self.view_tool_info)
        self.btn_single = ttk.Button(tool_box, text=self.tr('export_single'),
                                     command=self.export_single)
        self.btn_bundle = ttk.Button(tool_box, text=self.tr('export_bundle'),
                                     command=self.export_bundle)
        self.btn_exe = ttk.Button(
            tool_box, text=self.tr('package_exe_selected'), command=self.build_exe)
        self.btn_open = ttk.Button(tool_box, text=self.tr('open_project_folder'),
                                   command=self.open_folder)
        tool_buttons = (self.btn_preview_doc, self.btn_doc, self.btn_stats,
                        self.btn_tool_info, self.btn_single, self.btn_bundle,
                        self.btn_exe, self.btn_open)
        for index, button in enumerate(tool_buttons):
            row, col = divmod(index, 2)
            button.grid(row=row, column=col, sticky='ew', padx=3, pady=2)
            tool_box.columnconfigure(col, weight=1)

        self.proc_box = proc_box = ttk.LabelFrame(
            tool_column, text=self.tr('process_management'), padding=6)
        proc_box.pack(fill=tk.X, pady=(6, 0))
        env_row = ttk.Frame(proc_box)
        env_row.pack(fill=tk.X, padx=2, pady=(2, 4))
        self.lbl_environment = ttk.Label(env_row, text=self.tr('environment'))
        self.lbl_environment.pack(side=tk.LEFT)
        self.cmb_environment = ttk.Combobox(env_row, state='readonly', width=24)
        self.cmb_environment.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                  padx=(5, 3))
        self.cmb_environment.bind('<<ComboboxSelected>>',
                                  self._on_environment_changed)
        self.btn_refresh_environment = ttk.Button(
            env_row, text='↻', width=3, command=self.refresh_environments)
        self.btn_refresh_environment.pack(side=tk.LEFT)
        run_buttons = ttk.Frame(proc_box)
        run_buttons.pack(fill=tk.X)
        self.btn_test = ttk.Button(run_buttons, text=self.tr('run_test'),
                                   command=self.run_test)
        self.btn_gui = ttk.Button(run_buttons, text=self.tr('launch_gui'),
                                  command=self.launch_gui)
        for col, button in enumerate((self.btn_test, self.btn_gui)):
            button.grid(row=0, column=col, sticky='ew', padx=2, pady=2)
            run_buttons.columnconfigure(col, weight=1)
        self.cmb_proc = ttk.Combobox(proc_box, state='readonly', width=26)
        self.cmb_proc.pack(fill=tk.X, padx=2, pady=2)
        proc_buttons = ttk.Frame(proc_box)
        proc_buttons.pack(fill=tk.X)
        self.btn_kill = ttk.Button(proc_buttons, text=self.tr('force_close'),
                                   command=self.kill_selected)
        self.btn_killall = ttk.Button(proc_buttons, text=self.tr('close_all'),
                                      command=self.kill_all_procs)
        for col, button in enumerate((self.btn_kill, self.btn_killall)):
            button.grid(row=0, column=col, sticky='ew', padx=2, pady=2)
            proc_buttons.columnconfigure(col, weight=1)
        self._proc_by_label = {}
        self._selection_buttons = (self.btn_test, self.btn_gui) + tool_buttons

        controls = ttk.Frame(actions)
        controls.pack(side=tk.LEFT, fill=tk.Y, expand=True, padx=(6, 0))
        self.global_box = global_box = ttk.LabelFrame(
            controls, text=self.tr('global_actions'), padding=6)
        global_box.pack(fill=tk.X)
        self.btn_all = ttk.Button(global_box, text=self.tr('run_all'),
                                  command=self.run_all)
        self.btn_global_stats = ttk.Button(
            global_box, text=self.tr('global_code_stats'),
            command=self.view_global_code_stats)
        self.btn_refresh = ttk.Button(global_box, text=self.tr('refresh'),
                                      command=self.refresh)
        self.btn_nested = ttk.Button(global_box, text=self.tr('nested_structure'),
                                     command=lambda: self.restructure(True))
        self.btn_flat = ttk.Button(global_box, text=self.tr('flat_structure'),
                                   command=lambda: self.restructure(False))
        self.btn_exe_all = ttk.Button(global_box, text=self.tr('package_exe_all'),
                                      command=self.build_exe_all)
        global_buttons = (self.btn_all, self.btn_global_stats,
                          self.btn_refresh, self.btn_nested, self.btn_flat)
        for index, button in enumerate(global_buttons):
            row, col = divmod(index, 2)
            button.grid(row=row, column=col, sticky='ew', padx=3, pady=2)
            global_box.columnconfigure(col, weight=1)
        self.btn_exe_all.grid(row=3, column=0, columnspan=2, sticky='ew',
                              padx=3, pady=2)

        self.theme_box = theme_box = ttk.LabelFrame(
            controls, text=self.tr('theme'), padding=6)
        theme_box.pack(fill=tk.X, pady=(6, 0))
        self.chk_theme = ttk.Checkbutton(
            theme_box, text=self.tr('theme_enabled'), variable=self.theme_enabled,
            command=self._theme_changed)
        self.chk_theme.pack(anchor='w')
        theme_row = ttk.Frame(theme_box)
        theme_row.pack(fill=tk.X, pady=(3, 0))
        self.lbl_theme_preset = ttk.Label(theme_row, text=self.tr('theme_preset'))
        self.lbl_theme_preset.pack(side=tk.LEFT)
        self.cmb_theme = ttk.Combobox(theme_row, state='readonly', width=22)
        self.cmb_theme.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))
        self.cmb_theme.bind('<<ComboboxSelected>>', self._theme_changed)
        self.btn_theme_settings = ttk.Button(
            theme_box, text=self.tr('theme_settings'),
            command=self.open_theme_settings)
        self.btn_theme_settings.pack(fill=tk.X, pady=(5, 0))
        self.theme_dialog = None

        self._busy_btns = (self.btn_test, self.btn_all,
                           self.btn_exe, self.btn_exe_all)

        self.out_box = out = ttk.LabelFrame(
            content, text=self.tr('output'), padding=6)
        out.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        out.columnconfigure(0, weight=1)
        out.rowconfigure(1, weight=1)
        output_tools = ttk.Frame(out)
        output_tools.grid(row=0, column=0, sticky='e', pady=(0, 3))
        self.auto_wrap = tk.BooleanVar(value=False)
        self.chk_wrap = ttk.Checkbutton(
            output_tools, text=self.tr('auto_wrap'), variable=self.auto_wrap,
            command=self._toggle_wrap)
        self.chk_wrap.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_clear = ttk.Button(output_tools, text=self.tr('clear_output'),
                                    command=self.clear_output)
        self.btn_clear.pack(side=tk.LEFT)
        self.txt = tk.Text(out, height=8, state=tk.DISABLED,
                           font=('Consolas', 9), wrap=tk.NONE,
                           bg=COLOR_SURFACE, fg=COLOR_TEXT,
                           insertbackground=COLOR_TEXT,
                           relief=tk.SUNKEN, borderwidth=1)
        vertical_scroll = AutoScrollbar(out, orient=tk.VERTICAL,
                                        command=self.txt.yview)
        self.horizontal_scroll = horizontal_scroll = AutoScrollbar(
            out, orient=tk.HORIZONTAL, command=self.txt.xview)
        self.txt.configure(yscrollcommand=vertical_scroll.set,
                           xscrollcommand=horizontal_scroll.set)
        self.txt.grid(row=1, column=0, sticky='nsew')
        vertical_scroll.grid(row=1, column=1, sticky='ns')
        horizontal_scroll.grid(row=2, column=0, sticky='ew')
        self.status = ttk.Label(root, text=self.tr('ready'), anchor='w',
                                relief=tk.GROOVE, padding=(6, 2))
        self.status.pack(fill=tk.X, side=tk.BOTTOM)

        self.q = queue.Queue()
        self.busy = False
        self.cur = None
        self.cur_exp = None
        self.executable = sys.executable
        self.environments = environment_cache()
        self._env_by_label = {}
        self._env_loading = False
        self._env_generation = 0
        self._apply_language()
        self._poll()
        self._update_procs()
        self.refresh_environments()
        root.protocol('WM_DELETE_WINDOW', self.on_close)

    def tr(self, key, **values):
        return translate(self.language, key, **values)

    def _tool_desc(self, tool):
        if self.language == 'en':
            return TOOL_EN.get(tool['name'], (tool['desc'], []))[0]
        return tool['desc']

    def _tool_features(self, tool):
        if self.language == 'en':
            return TOOL_EN.get(tool['name'], (tool['desc'], []))[1]
        return tool['features']

    def _kind_label(self, kind):
        return self.tr(f'kind_{kind}')

    def _export_label(self, record):
        return (f"{record['name']} ({self._kind_label(record['kind'])})"
                f"  —  {record['path']}")

    def _selected_token(self):
        selection = self.tree.selection()
        return self.items.get(selection[0]) if selection else None

    def _apply_language(self):
        selection = self._selected_token()
        self.root.title(self.tr('window_title'))
        for widget, key in (
                (self.left_box, 'tools'), (self.cur_box, 'current_tool'),
                (self.global_box, 'global_actions'),
                (self.theme_box, 'theme'),
                (self.proc_box, 'process_management'), (self.out_box, 'output')):
            widget.config(text=self.tr(key))
        self.chk_theme.config(text=self.tr('theme_enabled'))
        self.lbl_theme_preset.config(text=self.tr('theme_preset'))
        self.lbl_environment.config(text=self.tr('environment'))
        self.chk_wrap.config(text=self.tr('auto_wrap'))
        self._refresh_environment_choices()
        for button, key in (
                (self.btn_test, 'run_test'), (self.btn_gui, 'launch_gui'),
                (self.btn_all, 'run_all'), (self.btn_kill, 'force_close'),
                (self.btn_killall, 'close_all'),
                (self.btn_preview_doc, 'preview_doc'),
                (self.btn_doc, 'view_doc'),
                (self.btn_stats, 'code_stats'),
                (self.btn_tool_info, 'tool_information'),
                (self.btn_global_stats, 'global_code_stats'),
                (self.btn_clear, 'clear_output'),
                (self.btn_single, 'export_single'),
                (self.btn_bundle, 'export_bundle'),
                (self.btn_exe, 'package_exe_selected'),
                (self.btn_exe_all, 'package_exe_all'),
                (self.btn_refresh, 'refresh'),
                (self.btn_open, 'open_project_folder'),
                (self.btn_nested, 'nested_structure'),
                (self.btn_flat, 'flat_structure'),
                (self.btn_theme_settings, 'theme_settings')):
            button.config(text=self.tr(key))
        self._refresh_theme_controls()
        self.help_button.content = self.tr('manager_help')
        self.help_button.help_title = self.tr('manager_help_title')
        self.help_button.close_text = self.tr('close')
        self.btn_lang.config(text='English' if self.language == 'zh' else '中文')
        self._build_tree(select=selection)
        self._select()
        self._set_status(self._status_key[0], **self._status_key[1])

    def _theme_choices(self):
        return {themeKit.preset_label(key, self.language): key
                for key in themeKit.all_presets()}

    def _refresh_theme_controls(self):
        labels = {key: themeKit.preset_label(key, self.language)
                  for key in themeKit.all_presets()}
        self._theme_labels = labels
        self._theme_choices_by_label = self._theme_choices()
        preset = self.theme_preset.get()
        if preset not in labels:
            preset = 'academic'
            self.theme_preset.set(preset)
        self.cmb_theme['values'] = tuple(labels.values())
        self.cmb_theme.set(labels[preset])

    def open_theme_settings(self):
        if self.theme_dialog is not None and self.theme_dialog.winfo_exists():
            self.theme_dialog.lift()
            return
        self.theme_dialog = ThemeDialog(
            self.root, self.language, self.theme_preset.get(),
            self._theme_dialog_changed)

    def _theme_dialog_changed(self, preset=None):
        if preset is not None:
            self.theme_preset.set(preset)
        self._refresh_theme_controls()
        if preset is not None:
            self.theme_enabled.set(True)
        self._theme_changed()

    def _theme_changed(self, _event=None):
        label = self.cmb_theme.get()
        preset = self._theme_choices_by_label.get(label, self.theme_preset.get())
        if preset not in themeKit.all_presets():
            preset = 'academic'
        self.theme_preset.set(preset)
        settings = {'enabled': bool(self.theme_enabled.get()), 'preset': preset}
        try:
            themeKit.save_settings(settings)
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.tr('theme_write_failed'), str(exc),
                                 parent=self.root)
            return
        self.theme_settings = settings
        apply_theme(self.root)
        theme = themeKit.selected_theme()
        ui = (theme or {'ui': themeKit.BASE_UI})['ui']
        self.txt.config(bg=ui['surface'], fg=ui['text'],
                        insertbackground=ui['text'])
        self._set_status('theme_saved')

    def toggle_language(self):
        self.language = 'en' if self.language == 'zh' else 'zh'
        self._apply_language()

    def _set_status(self, key, **values):
        self._status_key = (key, values)
        self.status.config(text=self.tr(key, **values))

    # ---------------- 工具树 ----------------
    def _build_tree(self, select=None):
        self.tree.delete(*self.tree.get_children())
        self.items = {}
        groups = {}
        for t in mg.TOOLS:
            g = t['group'] or self.tr('root_group')
            if g not in groups:
                groups[g] = self.tree.insert('', 'end', text=g, open=True)
                self.items[groups[g]] = ('group', g)
            iid = self.tree.insert(
                groups[g], 'end',
                text=f"{t['name']}  —  {self._tool_desc(t)}")
            self.items[iid] = ('tool', t['name'])
        if mg.EXPORTS:
            gid = self.tree.insert('', 'end', text=self.tr('exported_tools'),
                                   open=True)
            self.items[gid] = ('export_group', self.tr('exported_tools'))
            for r in mg.EXPORTS:
                iid = self.tree.insert(gid, 'end', text=self._export_label(r))
                self.items[iid] = ('export', r)
        if select is not None:
            for iid, token in self.items.items():
                if token == select:
                    self.tree.selection_set(iid)
                    self.tree.focus(iid)
                    self.tree.see(iid)
                    break
        self.tree_scroll.set(*self.tree.yview())

    def _environment_label(self, entry):
        suffix = f" ({self.tr('environment_current')})" if entry['current'] else ''
        return f"{entry['name']}{suffix} — {entry['path']}"

    def _refresh_environment_choices(self):
        self._env_by_label = {self._environment_label(e): e
                              for e in self.environments}
        labels = list(self._env_by_label)
        self.cmb_environment['values'] = labels
        selected = next((label for label, entry in self._env_by_label.items()
                         if entry['path'] == self.executable), None)
        if selected is None and labels:
            selected = labels[0]
            self.executable = self._env_by_label[selected]['path']
        self.cmb_environment.set(selected or '')

    def _on_environment_changed(self, _event=None):
        entry = self._env_by_label.get(self.cmb_environment.get())
        if entry is None:
            return
        self.executable = entry['path']
        self._set_status('environment_changed', name=self._environment_label(entry))

    def refresh_environments(self):
        if self._env_loading:
            return
        self._env_loading = True
        self._env_generation += 1
        generation = self._env_generation
        self.btn_refresh_environment.config(state=tk.DISABLED)

        def work():
            try:
                environments = mg.discover_environments()
                self.q.put(('environments', (generation, environments)))
            except Exception as exc:
                self.q.put(('environments_error', (generation, str(exc))))

        threading.Thread(target=work, daemon=True).start()

    def _toggle_wrap(self):
        enabled = self.auto_wrap.get()
        self.txt.config(wrap=tk.WORD if enabled else tk.NONE)
        if enabled:
            self.horizontal_scroll.grid_remove()
        else:
            self.horizontal_scroll.grid(row=2, column=0, sticky='ew')
            self.horizontal_scroll.set(*self.txt.xview())

    def refresh(self):
        if self.busy:
            return
        mg.refresh()
        mg.prune_exports()
        self._build_tree(select=self._selected_token())
        self._select()
        self._set_status('refresh_done', count=len(mg.TOOLS))

    # ---------------- 选择与输出 ----------------
    def _update_selection_state(self):
        for button in self._selection_buttons:
            available = self.cur is not None or (
                button is self.btn_open and self.cur_exp is not None)
            button.config(state=tk.NORMAL if available and not self.busy
                          else tk.DISABLED)

    def _tool_detail_text(self, tool):
        t = mg.BY_NAME[tool]
        separator = '; ' if self.language == 'en' else '；'
        lines = [self.tr('tool_info', name=t['name'],
                         dir=t['dir'] or self.tr('root_group'),
                         desc=self._tool_desc(t)),
                 self.tr('core_view_doc', core=t['core'], view=t['view'],
                         doc=t['readme'] or self.tr('no_doc'))]
        features = self._tool_features(t)
        if features:
            lines.append(self.tr('features',
                                 features=separator.join(features)))
        missing = mg.check_env(t, self.executable)
        if missing:
            dep_separator = ', ' if self.language == 'en' else '、'
            lines.append(self.tr('missing_env',
                                 deps=dep_separator.join(missing)))
        supported = t.get('info', {}).get('theme', True) is not False
        lines.append(self.tr('theme_supported' if supported
                             else 'theme_unsupported'))
        return '\n'.join(lines)

    def _select(self, _e=None):
        sel = self.tree.selection()
        item = self.items.get(sel[0]) if sel else None
        kind = item[0] if item else 'manager'
        self.cur = item[1] if kind == 'tool' else None
        self.cur_exp = item[1] if kind == 'export' else None
        self._update_selection_state()
        if self.cur:
            t = mg.BY_NAME[self.cur]
            title = t['name']
            desc = (self.tr('tool_summary', name=t['name'],
                            desc=self._tool_desc(t))
                    + '\n' + self.tr('core_files', core=t['core'],
                                     view=t['view']))
        elif self.cur_exp:
            r = self.cur_exp
            title = r['name']
            desc = self.tr('exported_info', name=r['name'],
                           kind=self._kind_label(r['kind']), path=r['path'])
        elif kind == 'group':
            title = item[1] or self.tr('root_group')
            desc = mg.GROUP_INFO.get(item[1], {}).get(self.language, '')
        elif kind == 'export_group':
            title = item[1]
            desc = ''
        else:
            title = 'Manager'
            desc = self.tr('manager_info',
                           desc=mg.MANAGER_INFO.get(self.language, ''))
        self.cur_box.config(text=f' {self.tr("current_tool").strip()} · {title} ')
        self.lbl_desc.config(text=desc)

    def _emit(self, text):
        self.txt.config(state=tk.NORMAL)
        self.txt.insert(tk.END, text)
        self.txt.see(tk.END)
        self.txt.config(state=tk.DISABLED)

    def _clear(self):
        self.txt.config(state=tk.NORMAL)
        self.txt.delete('1.0', tk.END)
        self.txt.config(state=tk.DISABLED)

    def clear_output(self):
        self._clear()
        self._set_status('output_cleared')

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == 'line':
                    self._emit(payload)
                elif kind == 'environments':
                    generation, environments = payload
                    if generation != self._env_generation:
                        continue
                    self.environments = environments
                    self._refresh_environment_choices()
                    save_environment_cache(environments)
                    self._env_loading = False
                    self.btn_refresh_environment.config(state=tk.NORMAL)
                    self._set_status('environment_refreshed',
                                     count=len(environments))
                elif kind == 'environments_error':
                    generation, message = payload
                    if generation != self._env_generation:
                        continue
                    self._env_loading = False
                    self.btn_refresh_environment.config(state=tk.NORMAL)
                    self._emit(message + '\n')
                elif kind == 'rebuild_tree':
                    self._build_tree(select=self._selected_token())
                    self._select()
                elif kind == 'done':
                    self.busy = False
                    for b in self._busy_btns:
                        b.config(state=tk.NORMAL)
                    self._update_selection_state()
                    key, values = payload
                    self._set_status(key, **values)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _set_busy(self, key, **values):
        self.busy = True
        for b in self._busy_btns:
            b.config(state=tk.DISABLED)
        self._update_selection_state()
        self._set_status(key, **values)
