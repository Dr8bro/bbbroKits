"""managerDialogs — Manager GUI 独立控件：AutoScrollbar 与 ThemeDialog。"""
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser

from managerSettings import translate
import themeKit
from uiKit import COLOR_MUTED, apply_theme


class AutoScrollbar(ttk.Scrollbar):
    def set(self, first, last):
        visible = float(first) > 0 or float(last) < 1
        if visible != self._shown:
            if self._layout is None:
                manager = self.winfo_manager()
                options = (self.pack_info() if manager == 'pack'
                           else self.grid_info())
                self._layout = manager, options
            self._shown = visible
            self.after_idle(self._apply_visibility)
        super().set(first, last)

    def _apply_visibility(self):
        if self._shown == self._applied:
            return
        manager, options = self._layout
        if self._shown:
            getattr(self, manager)(**options)
        elif manager == 'pack':
            self.pack_forget()
        else:
            self.grid_remove()
        self._applied = self._shown

    def __init__(self, master=None, **kwargs):
        self._layout = None
        self._shown = True
        self._applied = True
        super().__init__(master, **kwargs)


class ThemeDialog(tk.Toplevel):
    def __init__(self, master, language, current, on_change):
        super().__init__(master)
        self.language = language
        self.current = current
        self.on_change = on_change
        self.presets = themeKit.all_presets()
        self.editing_key = current
        self.fields = {'ui': {}, 'plot': {}}
        self.color_buttons = {}
        self._item_keys = {}
        apply_theme(self, enabled=themeKit.settings()['enabled'])
        self.title(self.tr('theme_settings_title'))
        self.geometry('1000x720')
        self.minsize(900, 640)
        self.transient(master)

        outer = ttk.Frame(self, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)
        identity = ttk.Frame(outer)
        identity.pack(fill=tk.X)
        self.key_var = tk.StringVar()
        self.zh_var = tk.StringVar()
        self.en_var = tk.StringVar()
        for col, (key, var, width) in enumerate((
                ('theme_key', self.key_var, 18),
                ('theme_name_zh', self.zh_var, 28),
                ('theme_name_en', self.en_var, 28))):
            cell = ttk.Frame(identity)
            cell.grid(row=0, column=col, sticky='ew', padx=(0, 10))
            ttk.Label(cell, text=self.tr(key)).pack(anchor='w')
            self.identity_entries = getattr(self, 'identity_entries', [])
            self.identity_entries.append(ttk.Entry(cell, textvariable=var, width=width))
            self.identity_entries[-1].pack(fill=tk.X)
            identity.columnconfigure(col, weight=1)

        body = ttk.Frame(outer)
        body.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        left = ttk.Frame(body, width=240)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        list_area = ttk.Frame(left)
        list_area.grid(row=0, column=0, sticky='nsew')
        list_area.rowconfigure(0, weight=1)
        list_area.columnconfigure(0, weight=1)
        self.theme_list = ttk.Treeview(list_area, show='tree', selectmode='browse',
                                       height=18)
        self.theme_list.column('#0', width=1, minwidth=160, stretch=True)
        self.theme_scroll = list_scroll = AutoScrollbar(
            list_area, orient=tk.VERTICAL, command=self.theme_list.yview)
        self.theme_list.configure(yscrollcommand=list_scroll.set)
        self.theme_list.bind('<<TreeviewSelect>>', self._select_theme)
        self.theme_list.bind('<Configure>', lambda _event: self.theme_scroll.set(
            *self.theme_list.yview()))
        self.theme_list.grid(row=0, column=0, sticky='nsew')
        list_scroll.grid(row=0, column=1, sticky='ns')
        list_buttons = ttk.Frame(left)
        list_buttons.grid(row=1, column=0, sticky='ew', pady=(6, 0))
        self.btn_add = ttk.Button(list_buttons, text=self.tr('theme_add'),
                                  command=self._add_custom)
        self.btn_delete = ttk.Button(list_buttons, text=self.tr('theme_delete'),
                                     command=self._delete_theme)
        self.btn_add.pack(side=tk.LEFT, expand=True, fill=tk.X)
        self.btn_delete.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))
        self.info = ttk.Label(left, text=self.tr('theme_edit_hint'), width=28,
                              wraplength=225, justify=tk.LEFT)
        self.info.grid(row=2, column=0, sticky='w', pady=(8, 0))

        self.notebook = ttk.Notebook(body)
        self.notebook.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                           padx=(10, 0))
        for section, title, fields in (
                ('ui', 'theme_ui_settings', themeKit.BASE_UI),
                ('plot', 'theme_plot_settings', themeKit.BASE_PLOT)):
            page = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(page, text=self.tr(title))
            grid = ttk.Frame(page)
            grid.pack(fill=tk.BOTH, expand=True)
            names = list(fields)
            for index, field in enumerate(names):
                row, col = divmod(index, 2)
                cell = ttk.Frame(grid)
                cell.grid(row=row, column=col, sticky='ew', padx=4, pady=5)
                ttk.Label(cell, text=self.tr('theme_' + field),
                          width=13).pack(side=tk.LEFT)
                var = tk.StringVar()
                entry = ttk.Entry(cell, textvariable=var, width=15)
                entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))
                self.fields[section][field] = var
                self._form_entries = getattr(self, '_form_entries', [])
                self._form_entries.append(entry)
                if field not in themeKit._NUMERIC_PLOT_FIELDS \
                        and field not in ('font', 'font_zh'):
                    button = ttk.Button(cell, text='…', width=3,
                                        command=lambda v=var: self._pick_color(v))
                    button.pack(side=tk.LEFT, padx=(4, 0))
                    self.color_buttons[(section, field)] = button
                grid.columnconfigure(col, weight=1)
            for row in range((len(names) + 1) // 2):
                grid.rowconfigure(row, weight=1)
            if section == 'plot':
                ttk.Label(page, text=self.tr('theme_font_zh_hint'),
                          foreground=COLOR_MUTED, wraplength=620,
                          justify=tk.LEFT).pack(anchor='w', pady=(6, 0))

        buttons = ttk.Frame(outer)
        buttons.pack(fill=tk.X, pady=(10, 0))
        self.btn_close = ttk.Button(buttons, text=self.tr('close'),
                                    command=self.destroy)
        self.btn_close.pack(side=tk.RIGHT)
        self.btn_save = ttk.Button(buttons, text=self.tr('theme_save_custom'),
                                   command=self._save_custom)
        self.btn_save.pack(side=tk.RIGHT, padx=(0, 6))
        self.btn_apply = ttk.Button(buttons, text=self.tr('theme_apply'),
                                    command=self._apply)
        self.btn_apply.pack(side=tk.RIGHT, padx=(0, 6))
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        self._refresh_list(self.current)
        self._load_theme(self.current)

    def tr(self, key, **values):
        return translate(self.language, key, **values)

    def _refresh_list(self, select=None):
        self.presets = themeKit.all_presets()
        self.theme_list.delete(*self.theme_list.get_children())
        self._item_keys = {}
        for key, theme in self.presets.items():
            kind = self.tr('theme_builtin' if themeKit.is_builtin(key)
                           else 'theme_custom')
            label = theme['en' if self.language == 'en' else 'zh']
            item = self.theme_list.insert('', 'end', text=f'{label}  [{kind}]')
            self._item_keys[item] = key
        if select in self.presets:
            for item, key in self._item_keys.items():
                if key == select:
                    self.theme_list.selection_set(item)
                    self.theme_list.see(item)
                    break
        self.theme_scroll.set(*self.theme_list.yview())

    def _select_theme(self, _event=None):
        selection = self.theme_list.selection()
        if selection:
            self._load_theme(self._item_keys[selection[0]])

    def _load_theme(self, key):
        theme = self.presets[key]
        self.editing_key = key
        self.key_var.set(key)
        self.zh_var.set(theme['zh'])
        self.en_var.set(theme['en'])
        for section in ('ui', 'plot'):
            for field, var in self.fields[section].items():
                var.set(str(theme[section][field]))
        builtin = themeKit.is_builtin(key)
        state = tk.DISABLED if builtin else tk.NORMAL
        for entry in self.identity_entries + self._form_entries:
            entry.config(state=state)
        for button in self.color_buttons.values():
            button.config(state=state)
        self.btn_save.config(state=tk.NORMAL if not builtin else tk.DISABLED)
        self.btn_delete.config(state=tk.NORMAL if not builtin else tk.DISABLED)
        self.info.config(text=self.tr('theme_edit_hint' if builtin
                                      else 'theme_custom_saved'))

    def _add_custom(self):
        values = self._read_theme()
        if values is None:
            return
        index = 1
        while f'custom_{index}' in self.presets:
            index += 1
        key = f'custom_{index}'
        values['key'] = key
        values['zh'] = self.tr('theme_new')
        values['en'] = 'Custom theme'
        self._refresh_list()
        self.theme_list.selection_remove(*self.theme_list.selection())
        self._load_values(values)
        self.editing_key = key
        self.info.config(text=self.tr('theme_new'))

    def _read_theme(self):
        theme = {'zh': self.zh_var.get().strip(),
                 'en': self.en_var.get().strip(), 'ui': {}, 'plot': {}}
        for section in ('ui', 'plot'):
            for field, var in self.fields[section].items():
                value = var.get().strip()
                if section == 'plot' and field in themeKit._NUMERIC_PLOT_FIELDS:
                    value = float(value)
                theme[section][field] = value
        return theme

    def _load_values(self, theme):
        self.key_var.set(theme['key'])
        self.zh_var.set(theme['zh'])
        self.en_var.set(theme['en'])
        for section in ('ui', 'plot'):
            for field, var in self.fields[section].items():
                var.set(str(theme[section][field]))
        for entry in self.identity_entries + self._form_entries:
            entry.config(state=tk.NORMAL)
        for button in self.color_buttons.values():
            button.config(state=tk.NORMAL)
        self.btn_save.config(state=tk.NORMAL)
        self.btn_delete.config(state=tk.DISABLED)

    def _pick_color(self, var):
        try:
            result = colorchooser.askcolor(
                color=var.get(), title=self.tr('theme_pick_color'), parent=self)
        except tk.TclError:
            result = colorchooser.askcolor(title=self.tr('theme_pick_color'),
                                           parent=self)
        if result[1]:
            var.set(result[1])

    def _custom_values(self):
        return {key: themeKit.get_preset(key) for key in self.presets
                if not themeKit.is_builtin(key)}

    def _save_custom(self):
        key = self.key_var.get().strip()
        if not key or themeKit.is_builtin(key):
            messagebox.showerror(self.tr('theme_invalid'),
                                 self.tr('theme_key'), parent=self)
            return None
        try:
            theme = self._read_theme()
            custom = self._custom_values()
            custom.pop(self.editing_key, None)
            custom[key] = theme
            themeKit.save_custom_themes(custom)
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.tr('theme_invalid'), str(exc), parent=self)
            return None
        self._refresh_list(key)
        self._load_theme(key)
        self.on_change()
        self.info.config(text=self.tr('theme_custom_saved'))
        return key

    def _delete_theme(self):
        key = self.editing_key
        if themeKit.is_builtin(key):
            return
        name = self.presets[key]['zh' if self.language == 'zh' else 'en']
        if not messagebox.askyesno(self.tr('theme_delete_title'),
                                   self.tr('theme_delete_prompt', name=name),
                                   parent=self):
            return
        try:
            custom = self._custom_values()
            custom.pop(key, None)
            themeKit.save_custom_themes(custom)
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.tr('theme_invalid'), str(exc), parent=self)
            return
        self._refresh_list('academic')
        self._load_theme('academic')
        self.on_change()

    def _apply(self):
        if themeKit.is_builtin(self.editing_key):
            key = self.editing_key
        else:
            key = self._save_custom()
        if key is not None:
            self.on_change(key)
            self.destroy()
