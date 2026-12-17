"""wordCloudGUI — 词云生成工作台（tkinter/ttk，配套 wordCloudCore.py）。

左侧显示词云结果（含 Matplotlib 导航工具栏），右侧滚动面板分区：
预设方案、文本来源（本地文件/链接）、jieba 分词与关键词抽取、蒙版与轮廓
（文件蒙版或几何形状）、画布与配色、布局与词云参数、生成与导出。
生成为一次性异步任务，界面不阻塞；结果可保存为 PNG/JPEG 等图像或导出
UTF-8-SIG 词频 CSV。
"""
import pathlib
import re
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser

import numpy as np
from PIL import Image, ImageTk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))

import matplotlib

import wordCloudCore as wcc
import wordCloudDict as cfg
import resourceKit
from uiKit import (apply_theme, PlotPane, InfoBox, HelpButton, ScrollableFrame,
                   Tooltip, async_call)

SPLIT_WORDS_RE = re.compile(r'[\s,，;；、]+')


class WordCloudApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1320x860')
        root.minsize(1120, 720)
        self.v = {}
        self._busy = False
        self._result = None
        self._text_cache = {}
        self._color_buttons = {}
        apply_theme(root)
        self._build_ui()
        self.reset_defaults(notify=False)
        self.status_var.set(cfg.TEXT['ready'])
        root.bind('<Control-Return>', lambda _event: self.generate())
        root.bind('<Control-s>', lambda _event: self.save_image())

    # ---------- 界面构建 ----------

    def _build_ui(self):
        right = ttk.Frame(self.root, width=408, padding=(6, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        host = ttk.Frame(self.root)
        host.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.pane = PlotPane(host, figsize=(8.0, 7.2))
        self.pane.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(right)
        header.pack(fill=tk.X)
        ttk.Label(header, text=cfg.TEXT['panel_title']).pack(side=tk.LEFT)
        HelpButton(header, cfg.TEXT['help'],
                   title=cfg.TEXT['help_title']).pack(side=tk.RIGHT)

        scroller = ScrollableFrame(right)
        scroller.pack(fill=tk.BOTH, expand=True, pady=(4, 4))
        self.panel = scroller.frame

        self._build_preset()
        self._build_source()
        self._build_segment()
        self._build_mask()
        self._build_canvas()
        self._build_layout()
        self._build_actions()

        self.info = InfoBox(right, title=cfg.TEXT['info'], wrap=370)
        self.info.pack(fill=tk.X)
        self.info.set(cfg.TEXT['ready'])

        self._source_changed()
        self._mask_mode_changed()

    def _group(self, title):
        box = ttk.LabelFrame(self.panel, text=title, padding=(8, 4, 8, 6))
        box.pack(fill=tk.X, pady=(0, 6))
        return box

    def _tip(self, widget, key):
        text = cfg.TIPS.get(key)
        if text:
            Tooltip(widget, text)
        return widget

    def _row(self, parent):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        return row

    def _pair(self, parent):
        row = self._row(parent)
        left = ttk.Frame(row)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        right = ttk.Frame(row)
        right.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))
        return left, right

    def _spin_row(self, parent, label, key, default, lo, hi, tip=None,
                  increment=1, label_width=9, width=8):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=label, width=label_width, anchor='w')
        lbl.pack(side=tk.LEFT)
        var = tk.StringVar(value=str(default))
        spin = ttk.Spinbox(row, from_=lo, to=hi, increment=increment,
                           width=width, textvariable=var)
        spin.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.v[key] = var
        if tip:
            self._tip(lbl, tip)
        return var

    def _check_row(self, parent, label, key, default, tip=None):
        var = tk.BooleanVar(value=bool(default))
        box = ttk.Checkbutton(parent, text=label, variable=var)
        box.pack(anchor='w', pady=1)
        self.v[key] = var
        if tip:
            self._tip(box, tip)
        return var

    def _combo_row(self, parent, label, key, values, default, tip=None,
                   editable=False, label_width=9, width=12):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=label, width=label_width, anchor='w')
        lbl.pack(side=tk.LEFT)
        var = tk.StringVar(value=str(default))
        combo = ttk.Combobox(row, values=values, textvariable=var, width=width,
                             state='normal' if editable else 'readonly')
        combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.v[key] = var
        if tip:
            self._tip(lbl, tip)
        return combo

    def _path_row(self, parent, label, key, tip=None, browse=None,
                  label_width=9):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=label, width=label_width, anchor='w')
        lbl.pack(side=tk.LEFT)
        var = tk.StringVar()
        ttk.Entry(row, textvariable=var).pack(side=tk.LEFT, fill=tk.X,
                                               expand=True)
        if browse is not None:
            ttk.Button(row, text=cfg.TEXT['browse'], width=6,
                       command=browse).pack(side=tk.LEFT, padx=(4, 0))
        self.v[key] = var
        if tip:
            self._tip(lbl, tip)
        return var

    def _color_row(self, parent, label, key, default, tip=None,
                   label_width=9):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=label, width=label_width, anchor='w')
        lbl.pack(side=tk.LEFT)
        var = tk.StringVar(value=default)
        button = tk.Button(row, text=default, width=8, relief='groove',
                           command=lambda: self._pick_color(key))
        button.pack(side=tk.LEFT)
        self.v[key] = var
        self._color_buttons[key] = button
        if tip:
            self._tip(lbl, tip)
        return var

    def _pick_color(self, key):
        var = self.v[key]
        _rgb, hex_color = colorchooser.askcolor(color=var.get(),
                                                parent=self.root)
        if hex_color:
            var.set(hex_color)
            self._sync_color(key)

    def _sync_color(self, key):
        button = self._color_buttons.get(key)
        if button is None:
            return
        color = self.v[key].get() or '#ffffff'
        try:
            button.configure(text=color, bg=color,
                             activebackground=color)
        except tk.TclError:
            button.configure(text=color)

    def _sync_colors(self):
        for key in self._color_buttons:
            self._sync_color(key)

    def _build_preset(self):
        box = self._group(cfg.TEXT['preset_group'])
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        self.preset_var = tk.StringVar()
        self.preset_combo = ttk.Combobox(
            row, textvariable=self.preset_var, state='readonly',
            values=[preset['name'] for preset in cfg.PRESETS])
        self.preset_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text=cfg.TEXT['preset_apply'], width=9,
                   command=self.apply_preset).pack(side=tk.LEFT, padx=(4, 0))
        self._tip(self.preset_combo, 'preset')
        self.preset_combo.bind('<<ComboboxSelected>>',
                               self._preset_changed)
        self.preset_hint = ttk.Label(box, text=cfg.TEXT['preset_hint'],
                                     wraplength=350, justify=tk.LEFT,
                                     foreground='#5f6b7a')
        self.preset_hint.pack(anchor='w', pady=(3, 0))

    def _build_source(self):
        box = self._group(cfg.TEXT['source'])
        row = ttk.Frame(box)
        row.pack(fill=tk.X)
        self.source_var = tk.StringVar(value='file')
        for label, value in ((cfg.TEXT['source_file'], 'file'),
                              (cfg.TEXT['source_url'], 'url')):
            ttk.Radiobutton(row, text=label, value=value,
                            variable=self.source_var,
                            command=self._source_changed).pack(
                side=tk.LEFT, padx=(0, 12))

        self.file_row = ttk.Frame(box)
        self.v['text_file'] = tk.StringVar()
        entry = ttk.Entry(self.file_row, textvariable=self.v['text_file'])
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=2)
        ttk.Button(self.file_row, text=cfg.TEXT['browse'], width=6,
                   command=self._browse_text).pack(side=tk.LEFT, padx=(4, 0))
        self._tip(entry, 'file')

        self.url_row = ttk.Frame(box)
        self.v['text_url'] = tk.StringVar()
        entry = ttk.Entry(self.url_row, textvariable=self.v['text_url'])
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=2)
        self._tip(entry, 'url')

    def _build_segment(self):
        box = self._group(cfg.TEXT['segment'])
        left, right = self._pair(box)
        self._combo_row(left, cfg.TEXT['seg_mode'], 'seg_mode',
                        [label for label, _key in cfg.SEG_MODES],
                        cfg.DEFAULT_VARS['seg_mode'], tip='seg_mode',
                        width=10)
        self._combo_row(right, cfg.TEXT['pos'], 'pos',
                        [label for label, _key in cfg.POS_MODES],
                        cfg.DEFAULT_VARS['pos'], tip='pos', width=10)
        left, right = self._pair(box)
        self._combo_row(left, cfg.TEXT['keyword'], 'keyword',
                        [label for label, _key in cfg.KEYWORD_MODES],
                        cfg.DEFAULT_VARS['keyword'], tip='keyword', width=10)
        self._spin_row(right, cfg.TEXT['topk'], 'topk',
                       cfg.DEFAULT_VARS['topk'], 10, 1000, tip='topk')
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['min_len'], 'min_len',
                       cfg.DEFAULT_VARS['min_len'], 1, 20, tip='min_len')
        self._spin_row(right, cfg.TEXT['max_len'], 'max_len',
                       cfg.DEFAULT_VARS['max_len'], 0, 50, tip='max_len')
        left, right = self._pair(box)
        self._check_row(left, cfg.TEXT['drop_numbers'], 'drop_numbers',
                        cfg.DEFAULT_VARS['drop_numbers'], tip='drop_numbers')
        self._check_row(right, cfg.TEXT['lowercase'], 'lowercase',
                        cfg.DEFAULT_VARS['lowercase'], tip='lowercase')
        self._check_row(box, cfg.TEXT['hmm'], 'hmm',
                        cfg.DEFAULT_VARS['hmm'], tip='hmm')
        self._path_row(box, cfg.TEXT['stopfile'], 'stopfile', tip='stopfile',
                       browse=self._browse_stopwords)
        self._path_row(box, cfg.TEXT['userdict'], 'userdict', tip='userdict',
                       browse=self._browse_userdict)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=cfg.TEXT['extra_words'], width=9,
                        anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['extra_words'] = tk.StringVar()
        ttk.Entry(row, textvariable=self.v['extra_words']).pack(
            side=tk.LEFT, fill=tk.X, expand=True)
        self._tip(lbl, 'extra_words')

    def _build_mask(self):
        box = self._group(cfg.TEXT['mask_group'])
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=1)
        lbl = ttk.Label(row, text=cfg.TEXT['mask_source'], width=9,
                        anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['mask_mode'] = tk.StringVar(value=cfg.DEFAULT_VARS['mask_mode'])
        combo = ttk.Combobox(row, textvariable=self.v['mask_mode'], width=12,
                             state='readonly',
                             values=[label for label, _key
                                     in cfg.MASK_SOURCES])
        combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        combo.bind('<<ComboboxSelected>>',
                   lambda _event: self._mask_mode_changed())
        self._tip(lbl, 'mask_source')

        self.mask_file_row = ttk.Frame(box)
        self.v['mask'] = tk.StringVar()
        entry = ttk.Entry(self.mask_file_row, textvariable=self.v['mask'])
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=2)
        ttk.Button(self.mask_file_row, text=cfg.TEXT['browse'], width=6,
                   command=self._browse_mask).pack(side=tk.LEFT, padx=(4, 0))
        self._tip(entry, 'maskfile')

        self.mask_file_buttons = ttk.Frame(box)
        ttk.Button(self.mask_file_buttons, text=cfg.TEXT['mask_clear'],
                   width=8, command=lambda: self.v['mask'].set('')).pack(
            side=tk.LEFT)
        ttk.Button(self.mask_file_buttons, text=cfg.TEXT['preview_mask'],
                   width=10, command=self.preview_mask).pack(
            side=tk.LEFT, padx=(6, 0))

        self.mask_shape_row = ttk.Frame(box)
        self._combo_row(self.mask_shape_row, cfg.TEXT['mask_shape'],
                        'mask_shape',
                        [label for label, _key in cfg.SHAPE_CHOICES],
                        cfg.DEFAULT_VARS['mask_shape'], tip='mask_shape',
                        width=12)

        left, right = self._pair(box)
        self.mask_tail_row = left.master
        self._check_row(left, cfg.TEXT['invert'], 'invert',
                        cfg.DEFAULT_VARS['invert'], tip='invert')
        self._check_row(right, cfg.TEXT['shade'], 'shade',
                        cfg.DEFAULT_VARS['shade'], tip='shade')
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['contour_width'], 'contour_width',
                       cfg.DEFAULT_VARS['contour_width'], 0, 20,
                       tip='contour_width')
        self._color_row(right, cfg.TEXT['contour_color'], 'contour_color',
                        cfg.DEFAULT_VARS['contour_color'],
                        tip='contour_color')

    def _build_canvas(self):
        box = self._group(cfg.TEXT['canvas'])
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['width'], 'width',
                       cfg.DEFAULT_VARS['width'], 100, 4000, tip='width',
                       increment=50)
        self._spin_row(right, cfg.TEXT['height'], 'height',
                       cfg.DEFAULT_VARS['height'], 100, 4000, tip='height',
                       increment=50)
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['scale'], 'scale',
                       cfg.DEFAULT_VARS['scale'], 1, 6, tip='scale')
        self._spin_row(right, cfg.TEXT['seed'], 'seed',
                       cfg.DEFAULT_VARS['seed'], -1, 999999, tip='seed')
        left, right = self._pair(box)
        self._color_row(left, cfg.TEXT['background'], 'background',
                        cfg.DEFAULT_VARS['background'], tip='background')
        self._color_row(right, cfg.TEXT['single_color'], 'single_color',
                        cfg.DEFAULT_VARS['single_color'], tip='single')
        left, right = self._pair(box)
        self._combo_row(left, cfg.TEXT['colormap'], 'colormap',
                        self._colormap_values(), cfg.DEFAULT_VARS['colormap'],
                        tip='colormap', width=10)
        self._combo_row(right, cfg.TEXT['mode'], 'mode', cfg.COLOR_MODES,
                        cfg.DEFAULT_VARS['mode'], tip='mode', width=10)
        self._check_row(box, cfg.TEXT['single'], 'single',
                        cfg.DEFAULT_VARS['single'], tip='single')

    @staticmethod
    def _colormap_values():
        preferred = ('viridis', 'Reds', 'Blues', 'Greens', 'plasma',
                     'inferno', 'magma', 'cividis', 'tab20', 'Set2',
                     'YlOrRd', 'RdYlBu')
        names = sorted(matplotlib.colormaps)
        return tuple(dict.fromkeys(preferred + tuple(names)))

    def _build_layout(self):
        box = self._group(cfg.TEXT['layout_group'])
        left, right = self._pair(box)
        self._combo_row(left, cfg.TEXT['layout'], 'layout',
                        [label for label, _key in cfg.LAYOUT_MODES],
                        cfg.DEFAULT_VARS['layout'], tip='layout', width=10)
        self._combo_row(right, cfg.TEXT['rel_scaling'], 'rel_scaling',
                        cfg.REL_SCALING, cfg.DEFAULT_VARS['rel_scaling'],
                        tip='rel_scaling', width=10)
        font_row = ttk.Frame(box)
        font_row.pack(fill=tk.X, pady=1)
        font_lbl = ttk.Label(font_row, text=cfg.TEXT['font'], width=9,
                             anchor='w')
        font_lbl.pack(side=tk.LEFT)
        self.v['font'] = tk.StringVar(value=cfg.DEFAULT_VARS['font'])
        ttk.Combobox(font_row, textvariable=self.v['font'], width=16,
                     values=[label for label, _name in cfg.FONT_CHOICES]
                     ).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(font_row, text='…', width=3,
                   command=self._browse_font).pack(side=tk.LEFT, padx=(4, 0))
        self._tip(font_lbl, 'font')

        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['max_words'], 'max_words',
                       cfg.DEFAULT_VARS['max_words'], 10, 5000,
                       tip='max_words', increment=50)
        self._spin_row(right, cfg.TEXT['min_font'], 'min_font',
                       cfg.DEFAULT_VARS['min_font'], 1, 100, tip='min_font')
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['max_font'], 'max_font',
                       cfg.DEFAULT_VARS['max_font'], 0, 600, tip='max_font',
                       increment=10)
        self._spin_row(right, cfg.TEXT['font_step'], 'font_step',
                       cfg.DEFAULT_VARS['font_step'], 1, 10, tip='font_step')
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['prefer_h'], 'prefer_h',
                       cfg.DEFAULT_VARS['prefer_h'], 0, 1,
                       tip='prefer_h', increment=0.05)
        self._spin_row(right, cfg.TEXT['margin'], 'margin',
                       cfg.DEFAULT_VARS['margin'], 0, 50, tip='margin')
        left, right = self._pair(box)
        self._check_row(left, cfg.TEXT['repeat'], 'repeat',
                        cfg.DEFAULT_VARS['repeat'], tip='repeat')
        self._check_row(right, cfg.TEXT['normalize_plurals'],
                        'normalize_plurals',
                        cfg.DEFAULT_VARS['normalize_plurals'],
                        tip='normalize_plurals')
        left, right = self._pair(box)
        self._check_row(left, cfg.TEXT['include_numbers'], 'include_numbers',
                        cfg.DEFAULT_VARS['include_numbers'],
                        tip='include_numbers')
        self._check_row(right, cfg.TEXT['collocations'], 'collocations',
                        cfg.DEFAULT_VARS['collocations'], tip='collocations')
        left, right = self._pair(box)
        self._spin_row(left, cfg.TEXT['min_word_length'], 'min_word_length',
                       cfg.DEFAULT_VARS['min_word_length'], 0, 20,
                       tip='min_word_length')
        self._spin_row(right, cfg.TEXT['collocation_threshold'],
                       'collocation_threshold',
                       cfg.DEFAULT_VARS['collocation_threshold'], 0, 200,
                       tip='collocation_threshold')

    def _build_actions(self):
        box = self._group(cfg.TEXT['actions'])
        self.btn_generate = ttk.Button(box, text=cfg.TEXT['generate'],
                                       style='Accent.TButton',
                                       command=self.generate)
        self.btn_generate.pack(fill=tk.X, pady=(2, 4))
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=1)
        self.btn_save_image = ttk.Button(row, text=cfg.TEXT['save_image'],
                                         command=self.save_image)
        self.btn_save_image.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_save_freq = ttk.Button(row, text=cfg.TEXT['save_freq'],
                                        command=self.save_frequencies)
        self.btn_save_freq.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                padx=(6, 0))
        ttk.Button(row, text=cfg.TEXT['reset'],
                   command=self.reset_defaults).pack(side=tk.LEFT, fill=tk.X,
                                                     expand=True, padx=(6, 0))
        self.status_var = tk.StringVar(value=cfg.TEXT['ready'])
        ttk.Label(box, textvariable=self.status_var, foreground='#5f6b7a',
                  wraplength=356, justify=tk.LEFT).pack(
            anchor='w', pady=(4, 0))

    # ---------- 文件与来源 ----------

    def _browse_text(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['source_file'],
            filetypes=[('文本文件', '*.txt *.md *.csv *.html *.htm'),
                       ('所有文件', '*.*')])
        if path:
            self.v['text_file'].set(path)
            self.source_var.set('file')
            self._source_changed()

    def _browse_stopwords(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['stopfile'],
            filetypes=[('文本文件', '*.txt *.dic'), ('所有文件', '*.*')])
        if path:
            self.v['stopfile'].set(path)

    def _browse_userdict(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['userdict'],
            filetypes=[('词典文件', '*.txt *.dic'), ('所有文件', '*.*')])
        if path:
            self.v['userdict'].set(path)

    def _browse_mask(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['maskfile'],
            filetypes=[('图像', '*.png *.jpg *.jpeg *.bmp *.tif *.tiff'),
                       ('所有文件', '*.*')])
        if path:
            self.v['mask'].set(path)

    def _browse_font(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=cfg.TEXT['font'],
            filetypes=[('字体', '*.ttf *.ttc *.otf'), ('所有文件', '*.*')])
        if path:
            self.v['font'].set(path)

    def _source_changed(self):
        for row in (self.file_row, self.url_row):
            row.pack_forget()
        target = {'file': self.file_row, 'url': self.url_row}.get(
            self.source_var.get())
        if target is not None:
            target.pack(fill=tk.X, pady=(2, 0))

    def _mask_mode_changed(self):
        mode = dict(cfg.MASK_SOURCES).get(
            self.v['mask_mode'].get(), 'file')
        for widget in (self.mask_file_row, self.mask_file_buttons,
                       self.mask_shape_row):
            widget.pack_forget()
        if mode == 'file':
            self.mask_file_row.pack(fill=tk.X, pady=(2, 0),
                                    before=self.mask_tail_row)
            self.mask_file_buttons.pack(fill=tk.X, pady=1,
                                        before=self.mask_tail_row)
        else:
            self.mask_shape_row.pack(fill=tk.X, pady=(2, 0),
                                     before=self.mask_tail_row)

    def _set_var(self, key, value):
        var = self.v.get(key)
        if var is None:
            return
        if isinstance(var, tk.BooleanVar):
            var.set(bool(value))
        else:
            var.set(str(value))

    def _preset_changed(self, _event=None):
        index = self.preset_combo.current()
        if index >= 0:
            self.preset_hint.configure(
                text=cfg.PRESETS[index]['desc'])

    def reset_defaults(self, notify=True, clear_preset=True):
        """恢复出厂参数：本地文件来源、无蒙版图片，其余取 DEFAULT_VARS。"""
        for key, value in cfg.DEFAULT_VARS.items():
            self._set_var(key, value)
        self.source_var.set('file')
        if clear_preset:
            self.preset_combo.set('')
            self.preset_hint.configure(text=cfg.TEXT['preset_hint'])
        self._source_changed()
        self._mask_mode_changed()
        self._sync_colors()
        if notify:
            self.status_var.set(cfg.TEXT['ready'])

    def apply_preset(self):
        """应用预设：重置参数后套用预设变量、示例文本与蒙版设置。"""
        index = self.preset_combo.current()
        if index < 0:
            messagebox.showinfo(cfg.TEXT['title'], cfg.TEXT['preset_missing'],
                                parent=self.root)
            return
        preset = cfg.PRESETS[index]
        current_file = self.v['text_file'].get().strip()
        self.reset_defaults(notify=False, clear_preset=False)
        for key, value in preset.get('vars', {}).items():
            self._set_var(key, value)
        if preset.get('text'):
            self.v['text_file'].set(str(
                resourceKit.resource_path('texts', preset['text'])))
            self.source_var.set('file')
        elif current_file:
            self.v['text_file'].set(current_file)
        self.v['mask_mode'].set(preset.get('mask_mode', '蒙版文件'))
        mask_file = preset.get('mask_file')
        self.v['mask'].set(
            str(resourceKit.resource_path('imgs', mask_file))
            if mask_file else '')
        self.v['mask_shape'].set(preset.get('mask_shape', '圆形'))
        self.v['shade'].set(bool(preset.get('shade', False)))
        self._source_changed()
        self._mask_mode_changed()
        self._sync_colors()
        self.status_var.set(preset['desc'])

    def preview_mask(self):
        mode = dict(cfg.MASK_SOURCES).get(
            self.v['mask_mode'].get(), 'file')
        try:
            if mode == 'file':
                value = self.v['mask'].get().strip()
                if not value:
                    messagebox.showinfo(cfg.TEXT['title'],
                                        cfg.TEXT['mask_missing'],
                                        parent=self.root)
                    return
                image = wcc.mask_image(value)
                title = f"{cfg.TEXT['preview_mask']} — {pathlib.Path(value).name}"
                caption = f'{value}\n{image.width} × {image.height}'
            else:
                shape_name = self.v['mask_shape'].get()
                shape = dict(cfg.SHAPE_CHOICES)[shape_name]
                array = wcc.shape_mask(shape, self._int('width', 1200),
                                       self._int('height', 900))
                image = Image.fromarray(array)
                title = f"{cfg.TEXT['preview_mask']} — {shape_name}"
                caption = f'{shape_name}  {image.width} × {image.height}'
        except (KeyError, ValueError) as exc:
            messagebox.showerror(cfg.TEXT['title'], str(exc),
                                 parent=self.root)
            return
        top = tk.Toplevel(self.root)
        top.title(title)
        top.transient(self.root)
        apply_theme(top)
        preview = image.copy().convert('RGB')
        preview.thumbnail((520, 520))
        photo = ImageTk.PhotoImage(preview, master=top)
        label = ttk.Label(top, image=photo)
        label.image = photo
        label.pack(padx=10, pady=(10, 4))
        ttk.Label(top, text=caption).pack(padx=10, pady=(0, 10))
        top.lift()

    # ---------- 参数收集 ----------

    def _int(self, key, fallback):
        try:
            return int(float(self.v[key].get()))
        except (KeyError, TypeError, ValueError):
            return fallback

    def _float(self, key, fallback):
        try:
            return float(self.v[key].get())
        except (KeyError, TypeError, ValueError):
            return fallback

    def _token_cfg(self):
        seg_key = dict(cfg.SEG_MODES)[self.v['seg_mode'].get()]
        pos = dict(cfg.POS_MODES)[self.v['pos'].get()]
        keyword = dict(cfg.KEYWORD_MODES)[self.v['keyword'].get()]
        stopwords = set(cfg.STOPWORDS)
        stopfile = self.v['stopfile'].get().strip()
        if stopfile:
            stopwords |= wcc.load_stopwords(stopfile)
        extra = tuple(token for token in
                      SPLIT_WORDS_RE.split(self.v['extra_words'].get())
                      if token)
        return wcc.TokenConfig(
            mode=seg_key,
            hmm=self.v['hmm'].get(),
            min_len=self._int('min_len', 2),
            max_len=self._int('max_len', 0),
            drop_numbers=self.v['drop_numbers'].get(),
            lowercase=self.v['lowercase'].get(),
            pos_keep=tuple(pos),
            stopwords=frozenset(stopwords),
            user_dict=self.v['userdict'].get().strip(),
            extra_words=extra,
            keyword=keyword,
            topk=self._int('topk', 100))

    def _wc_params(self):
        params = {
            'width': self._int('width', 1200),
            'height': self._int('height', 900),
            'scale': self._int('scale', 2),
            'background_color': self.v['background'].get().strip() or 'white',
            'mode': self.v['mode'].get(),
            'max_words': self._int('max_words', 600),
            'min_font_size': self._int('min_font', 6),
            'font_step': self._int('font_step', 1),
            'prefer_horizontal': self._float('prefer_h', 0.9),
            'margin': self._int('margin', 4),
            'repeat': self.v['repeat'].get(),
            'include_numbers': self.v['include_numbers'].get(),
            'min_word_length': self._int('min_word_length', 0),
            'collocations': self.v['collocations'].get(),
            'collocation_threshold': self._int('collocation_threshold', 30),
            'normalize_plurals': self.v['normalize_plurals'].get(),
            'contour_width': self._int('contour_width', 0),
            'contour_color': self.v['contour_color'].get(),
        }
        max_font = self._int('max_font', 0)
        if max_font > 0:
            params['max_font_size'] = max_font
        scaling = self.v['rel_scaling'].get()
        params['relative_scaling'] = ('auto' if scaling == 'auto'
                                      else float(scaling))
        seed = self.v['seed'].get().strip()
        params['random_state'] = int(float(seed)) if seed else None
        if self.v['single'].get():
            color = self.v['single_color'].get().strip() or '#b91c1c'
            try:
                rgb = tuple(int(round(channel * 255)) for channel in
                            matplotlib.colors.to_rgb(color))
            except ValueError:
                rgb = (179, 28, 28)
            params['color_func'] = lambda *_args, **_kwargs: rgb
        else:
            params['colormap'] = self.v['colormap'].get() or 'viridis'
        return params

    def _font_value(self):
        value = self.v['font'].get().strip()
        if not value:
            return None
        return dict(cfg.FONT_CHOICES).get(value, value)

    def _mask_value(self):
        mode = dict(cfg.MASK_SOURCES).get(
            self.v['mask_mode'].get(), 'file')
        if mode == 'file':
            return self.v['mask'].get().strip() or None, None
        return None, dict(cfg.SHAPE_CHOICES)[self.v['mask_shape'].get()]

    # ---------- 生成 ----------

    def _collect_source(self):
        kind = self.source_var.get()
        if kind == 'url':
            value = self.v['text_url'].get().strip()
            if not value.lower().startswith(('http://', 'https://')):
                raise ValueError(cfg.TEXT['url_invalid'])
            return {'kind': 'url', 'value': value}
        value = self.v['text_file'].get().strip()
        if not value or not pathlib.Path(value).is_file():
            raise ValueError(cfg.TEXT['file_missing'])
        return {'kind': 'file', 'value': value}

    def _set_busy(self, busy):
        self._busy = busy
        for button in (self.btn_generate, self.btn_save_image,
                       self.btn_save_freq):
            button.state(['disabled'] if busy else ['!disabled'])
        self.status_var.set(cfg.TEXT['working'] if busy else '')
        self.root.configure(cursor='watch' if busy else '')

    def generate(self):
        if self._busy:
            return
        try:
            source = self._collect_source()
            token_cfg = self._token_cfg()
            params = self._wc_params()
            mask_path, shape = self._mask_value()
            invert = self.v['invert'].get()
            shade = self.v['shade'].get()
            layout = dict(cfg.LAYOUT_MODES)[self.v['layout'].get()]
            font = self._font_value()
        except (KeyError, ValueError) as exc:
            messagebox.showerror(cfg.TEXT['title'], str(exc),
                                 parent=self.root)
            return
        self._set_busy(True)

        def work():
            text, label = self._load_source_text(source)
            result = wcc.build(text, token_cfg, params, mask_path, invert,
                               layout, font, shape=shape, shade=shade)
            result['source'] = label
            return result

        async_call(self.root, work, self._done, self._failed)

    def _load_source_text(self, source):
        kind = source['kind']
        if kind == 'file':
            path = pathlib.Path(source['value'])
            key = ('file', str(path), path.stat().st_mtime_ns)
        else:
            key = ('url', source['value'])
        cached = self._text_cache.get(key)
        if cached is not None:
            return cached
        if kind == 'file':
            text, encoding = wcc.read_text_file(path)
            label = f'{pathlib.Path(path).name}（{encoding}）'
        else:
            info = wcc.fetch_url(source['value'])
            text = info['text']
            extra = '，已提取正文' if info['html'] else ''
            label = (f"{source['value']}（{info['encoding']}，"
                     f"{info['bytes']} 字节{extra}）")
        cached = (text, label)
        self._text_cache[key] = cached
        return cached

    def _done(self, result):
        self._result = result
        self._set_busy(False)
        self._draw(result['image'])
        self.info.set(self._info_text(result))
        self.status_var.set(cfg.TEXT['done'].format(
            elapsed=result['stats']['elapsed']))

    def _failed(self, exc):
        self._set_busy(False)
        self.status_var.set(cfg.TEXT['failed'])
        self.info.set(f"{cfg.TEXT['failed']}：{exc}")
        messagebox.showerror(cfg.TEXT['failed'], str(exc),
                             parent=self.root)

    def _draw(self, image):
        fig = self.pane.fig
        fig.clear()
        ax = fig.add_subplot(111)
        ax.imshow(np.asarray(image), interpolation='nearest')
        ax.set_axis_off()
        self.pane.canvas.draw_idle()

    @staticmethod
    def _info_text(result):
        stats = result['stats']
        top = '，'.join(f'{word}({count})'
                       for word, count in
                       result['frequencies'].most_common(8))
        mask = {'file': '文件', 'shape': '几何', 'none': '画布'}
        return (f"词元 {stats['tokens']}，唯一词 {stats['unique']}，"
                f"放置 {stats['placed']}\n"
                f"画布 {stats['width']}×{stats['height']}，"
                f"蒙版 {mask.get(stats['mask_kind'], '无')}，"
                f"用时 {stats['elapsed']:.2f} s"
                f"（布局 {stats['layout_seconds']:.2f} s）\n"
                f"高频词：{top}\n来源：{result['source']}")

    # ---------- 导出 ----------

    def save_image(self):
        if self._result is None:
            messagebox.showinfo(cfg.TEXT['title'], cfg.TEXT['no_result'],
                                parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title=cfg.TEXT['save_image'],
            defaultextension='.png', initialfile='wordcloud.png',
            filetypes=[('PNG 图像', '*.png'), ('JPEG 图像', '*.jpg'),
                       ('WebP 图像', '*.webp'), ('BMP 图像', '*.bmp'),
                       ('TIFF 图像', '*.tif')])
        if not path:
            return
        try:
            wcc.save_image(self._result['image'], path)
        except OSError as exc:
            messagebox.showerror(cfg.TEXT['save_image'], str(exc),
                                 parent=self.root)
            return
        self.status_var.set(cfg.TEXT['saved_image'].format(path=path))

    def save_frequencies(self):
        if self._result is None:
            messagebox.showinfo(cfg.TEXT['title'], cfg.TEXT['no_result'],
                                parent=self.root)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title=cfg.TEXT['save_freq'],
            defaultextension='.csv', initialfile='wordcloud_freq.csv',
            filetypes=[('CSV 表格', '*.csv'), ('所有文件', '*.*')])
        if not path:
            return
        try:
            count = wcc.save_frequencies(self._result['frequencies'], path)
        except OSError as exc:
            messagebox.showerror(cfg.TEXT['save_freq'], str(exc),
                                 parent=self.root)
            return
        self.status_var.set(cfg.TEXT['saved_freq'].format(count=count,
                                                          path=path))


def main():
    root = tk.Tk()
    WordCloudApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
