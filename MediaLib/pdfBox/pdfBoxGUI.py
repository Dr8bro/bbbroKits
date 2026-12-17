"""pdfBoxGUI — PDF 工作台（tkinter/ttk，配套 pdfBoxCore.py）。

左侧为页面预览画布（缩放/翻页/适应窗口，支持滚动），右侧滚动面板分区：
文档（打开/重载/关闭/打开密码与文件信息）、页面操作（范围提取、删除所选页、
旋转、清理压缩、AES-256 加密保存）、文本与图像（文本提取、按 DPI 导出
PNG/JPEG）、元数据与合并。文件操作在后台线程执行，工作线程各自重新打开
文档，PyMuPDF 对象不与 UI 线程共享。
运行：python pdfBoxGUI.py
"""
import pathlib
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

from PIL import ImageTk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent
                       / 'utils' / 'kits'))

import pdfBoxCore as core
import pdfBoxDict as cfg
from uiKit import (HelpButton, InfoBox, ScrollableFrame, Tooltip, apply_theme,
                   async_call, ui_colors)


class PdfBoxApp:
    def __init__(self, root):
        self.root = root
        root.title(cfg.TEXT['title'])
        root.geometry('1240x840')
        root.minsize(1020, 700)
        apply_theme(root)
        self.doc = None
        self.info = None
        self.password = None
        self.page = 0
        self._photo = None
        self._busy = False
        self._resize_job = None
        self._doc_buttons = []
        self.v = {}
        self.meta_vars = {}
        self.pageinfo_var = tk.StringVar(value='')
        self._build_ui()
        self._bind_events()
        self._update_controls()
        self._render()
        self._set_status(cfg.TEXT['status_ready'])
        root.protocol('WM_DELETE_WINDOW', self._on_close)

    # ---------- 界面构建 ----------

    def _build_ui(self):
        self.status = ttk.Label(self.root, text='', anchor='w',
                                relief=tk.GROOVE, padding=(6, 2))
        self.status.pack(fill=tk.X, side=tk.BOTTOM)

        right = ttk.Frame(self.root, width=404, padding=(6, 8, 10, 8))
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)
        left = ttk.Frame(self.root, padding=(8, 8, 4, 8))
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._build_preview(left)

        header = ttk.Frame(right)
        header.pack(fill=tk.X)
        ttk.Label(header, text=cfg.TEXT['panel_title']).pack(side=tk.LEFT)
        HelpButton(header, cfg.TEXT['help'],
                   title=cfg.TEXT['help_title']).pack(side=tk.RIGHT)

        scroller = ScrollableFrame(right)
        scroller.pack(fill=tk.BOTH, expand=True, pady=(4, 4))
        self.panel = scroller.frame
        self._build_file()
        self._build_ops()
        self._build_text()
        self._build_meta()
        self._build_merge()

        self.output = InfoBox(right, title=cfg.TEXT['output_group'], wrap=360)
        self.output.pack(fill=tk.X)
        self.output.set(cfg.TEXT['status_ready'])

    def _build_preview(self, host):
        bar = ttk.Frame(host)
        bar.pack(fill=tk.X)
        self.btn_first = ttk.Button(bar, text='«', width=3,
                                    command=lambda: self._go(absolute=0))
        self.btn_first.pack(side=tk.LEFT)
        self.btn_prev = ttk.Button(bar, text='‹', width=3,
                                   command=lambda: self._go(delta=-1))
        self.btn_prev.pack(side=tk.LEFT, padx=(2, 0))
        self.btn_next = ttk.Button(bar, text='›', width=3,
                                   command=lambda: self._go(delta=1))
        self.btn_next.pack(side=tk.LEFT, padx=(2, 0))
        self.btn_last = ttk.Button(
            bar, text='»', width=3,
            command=lambda: self._go(absolute=self._page_count() - 1))
        self.btn_last.pack(side=tk.LEFT, padx=(2, 0))

        self.v['page'] = tk.StringVar(value='1')
        self.spin_page = ttk.Spinbox(bar, from_=1, to=1, width=5,
                                     textvariable=self.v['page'],
                                     command=self._on_page_spin)
        self.spin_page.pack(side=tk.LEFT, padx=(6, 2))
        self.spin_page.bind('<Return>', lambda _e: self._on_page_spin())
        self.lbl_pages = ttk.Label(bar, text='/ –')
        self.lbl_pages.pack(side=tk.LEFT)

        ttk.Label(bar, text=cfg.TEXT['zoom']).pack(side=tk.LEFT,
                                                   padx=(16, 4))
        self.v['zoom'] = tk.StringVar(value=cfg.DEFAULTS['zoom'])
        self.zoom_combo = ttk.Combobox(bar, width=8, state='readonly',
                                       values=cfg.ZOOM_CHOICES,
                                       textvariable=self.v['zoom'])
        self.zoom_combo.pack(side=tk.LEFT)
        self.zoom_combo.bind('<<ComboboxSelected>>',
                             lambda _e: self._render())
        Tooltip(self.zoom_combo, cfg.TIPS['zoom'])

        info = ttk.Label(host, textvariable=self.pageinfo_var, anchor='w',
                         foreground=ui_colors(self.root)['muted'])
        info.pack(fill=tk.X, pady=(3, 0))

        wrap = ttk.Frame(host)
        wrap.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.canvas = tk.Canvas(wrap, highlightthickness=0, bd=0,
                                background=ui_colors(self.root)['bg'])
        scroll_y = ttk.Scrollbar(wrap, orient=tk.VERTICAL,
                                 command=self.canvas.yview)
        scroll_x = ttk.Scrollbar(wrap, orient=tk.HORIZONTAL,
                                 command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=scroll_y.set,
                              xscrollcommand=scroll_x.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        scroll_y.grid(row=0, column=1, sticky='ns')
        scroll_x.grid(row=1, column=0, sticky='ew')
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.canvas.bind('<Configure>', self._on_canvas_resize)
        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self.canvas.bind('<Shift-MouseWheel>', self._on_shift_wheel)

        self._doc_buttons += [self.btn_first, self.btn_prev, self.btn_next,
                              self.btn_last, self.spin_page]

    def _build_file(self):
        box = self._group(cfg.TEXT['file_group'])
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(0, 3))
        self.btn_open = ttk.Button(row, text=cfg.TEXT['open'],
                                   command=self.open_pdf)
        self.btn_open.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_reload = ttk.Button(row, text=cfg.TEXT['reload'],
                                     command=self.reload_pdf)
        self.btn_reload.pack(side=tk.LEFT, padx=(4, 0))
        self.btn_close = ttk.Button(row, text=cfg.TEXT['close'], width=6,
                                    command=self.close_pdf)
        self.btn_close.pack(side=tk.LEFT, padx=(4, 0))
        self._doc_buttons += [self.btn_reload, self.btn_close]

        prow = self._row(box)
        lbl = ttk.Label(prow, text=cfg.TEXT['password'], width=9, anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['password'] = tk.StringVar(value=cfg.DEFAULTS['password'])
        entry = ttk.Entry(prow, textvariable=self.v['password'], show='*')
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        Tooltip(lbl, cfg.TIPS['password'])

        self.file_info_var = tk.StringVar(value=cfg.TEXT['empty_info'])
        ttk.Label(box, textvariable=self.file_info_var, justify=tk.LEFT,
                  wraplength=360).pack(anchor='w', pady=(3, 0))

    def _build_ops(self):
        box = self._group(cfg.TEXT['op_group'])
        row = self._row(box)
        lbl = ttk.Label(row, text=cfg.TEXT['range_label'], width=9, anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['range'] = tk.StringVar(value=cfg.DEFAULTS['range'])
        entry = ttk.Entry(row, textvariable=self.v['range'])
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        hint = ttk.Label(row, text=cfg.TEXT['range_default'],
                         foreground=ui_colors(self.root)['muted'])
        hint.pack(side=tk.LEFT, padx=(4, 0))
        Tooltip(entry, cfg.TIPS['range'])

        self.btn_extract = self._button(box, cfg.TEXT['extract'],
                                        self.extract_pages)
        Tooltip(self.btn_extract, cfg.TIPS['extract'])
        self.btn_delete = self._button(box, cfg.TEXT['delete_rest'],
                                       self.delete_pages)
        Tooltip(self.btn_delete, cfg.TIPS['delete_rest'])

        row = self._row(box)
        lbl = ttk.Label(row, text=cfg.TEXT['rotate'], width=9, anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['rotate'] = tk.StringVar(value=cfg.DEFAULTS['rotate'])
        combo = ttk.Combobox(row, width=6, state='readonly',
                             values=[label for label, _angle
                                     in cfg.ROTATE_CHOICES],
                             textvariable=self.v['rotate'])
        combo.pack(side=tk.LEFT)
        self.btn_rotate = ttk.Button(row, text=cfg.TEXT['rotate_apply'],
                                     command=self.rotate_pages)
        self.btn_rotate.pack(side=tk.LEFT, fill=tk.X, expand=True,
                             padx=(4, 0))
        Tooltip(combo, cfg.TIPS['rotate'])

        self.btn_optimize = self._button(box, cfg.TEXT['optimize'],
                                         self.optimize_copy)
        Tooltip(self.btn_optimize, cfg.TIPS['optimize'])

        prow = self._row(box)
        lbl = ttk.Label(prow, text=cfg.TEXT['encrypt_password'], width=9,
                        anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['encrypt_password'] = tk.StringVar(
            value=cfg.DEFAULTS['encrypt_password'])
        entry = ttk.Entry(prow, textvariable=self.v['encrypt_password'],
                          show='*')
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        Tooltip(lbl, cfg.TIPS['encrypt'])
        self.btn_encrypt = self._button(box, cfg.TEXT['encrypt'],
                                        self.encrypt_save)
        Tooltip(self.btn_encrypt, cfg.TIPS['encrypt'])

        self._doc_buttons += [self.btn_extract, self.btn_delete, combo,
                              self.btn_rotate, self.btn_optimize,
                              self.btn_encrypt, entry]

    def _build_text(self):
        box = self._group(cfg.TEXT['text_group'])
        self.btn_text = self._button(box, cfg.TEXT['extract_text'],
                                     self.extract_text)
        Tooltip(self.btn_text, cfg.TIPS['extract_text'])

        row = self._row(box)
        lbl = ttk.Label(row, text=cfg.TEXT['dpi'], width=9, anchor='w')
        lbl.pack(side=tk.LEFT)
        self.v['dpi'] = tk.StringVar(value=cfg.DEFAULTS['dpi'])
        combo_dpi = ttk.Combobox(row, width=6, state='readonly',
                                 values=cfg.DPI_CHOICES,
                                 textvariable=self.v['dpi'])
        combo_dpi.pack(side=tk.LEFT)
        Tooltip(lbl, cfg.TIPS['dpi'])
        lbl = ttk.Label(row, text=cfg.TEXT['format'])
        lbl.pack(side=tk.LEFT, padx=(10, 4))
        self.v['format'] = tk.StringVar(value=cfg.DEFAULTS['format'])
        combo_fmt = ttk.Combobox(row, width=6, state='readonly',
                                 values=[label for label, _value
                                         in cfg.FORMAT_CHOICES],
                                 textvariable=self.v['format'])
        combo_fmt.pack(side=tk.LEFT)
        Tooltip(combo_fmt, cfg.TIPS['format'])

        self.btn_images = self._button(box, cfg.TEXT['export_images'],
                                       self.export_images)
        Tooltip(self.btn_images, cfg.TIPS['export_images'])
        self._doc_buttons += [self.btn_text, self.btn_images]

    def _build_meta(self):
        box = self._group(cfg.TEXT['meta_group'])
        for key, label in (('title', cfg.TEXT['meta_title']),
                           ('author', cfg.TEXT['meta_author']),
                           ('subject', cfg.TEXT['meta_subject']),
                           ('keywords', cfg.TEXT['meta_keywords'])):
            row = self._row(box)
            ttk.Label(row, text=label, width=9, anchor='w').pack(
                side=tk.LEFT)
            var = tk.StringVar()
            ttk.Entry(row, textvariable=var).pack(side=tk.LEFT, fill=tk.X,
                                                  expand=True)
            self.meta_vars[key] = var
        Tooltip(box, cfg.TIPS['meta'])
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=(2, 0))
        self.btn_meta_read = ttk.Button(row, text=cfg.TEXT['meta_read'],
                                        command=self.read_metadata)
        self.btn_meta_read.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_meta_write = ttk.Button(row, text=cfg.TEXT['meta_write'],
                                         command=self.write_metadata)
        self.btn_meta_write.pack(side=tk.LEFT, fill=tk.X, expand=True,
                                 padx=(4, 0))
        self._doc_buttons += [self.btn_meta_read, self.btn_meta_write]

    def _build_merge(self):
        box = self._group(cfg.TEXT['merge_group'])
        self.btn_merge = self._button(box, cfg.TEXT['merge'], self.merge_pdfs)
        Tooltip(self.btn_merge, cfg.TIPS['merge'])

    def _group(self, title):
        box = ttk.LabelFrame(self.panel, text=title, padding=(8, 4, 8, 6))
        box.pack(fill=tk.X, pady=(0, 6))
        return box

    def _row(self, parent):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=1)
        return row

    def _button(self, parent, text, command):
        btn = ttk.Button(parent, text=text, command=command)
        btn.pack(fill=tk.X, pady=1)
        return btn

    def _bind_events(self):
        self.root.bind('<Control-o>', lambda _e: self.open_pdf())
        self.root.bind('<Left>', lambda _e: self._nav_key(-1))
        self.root.bind('<Right>', lambda _e: self._nav_key(1))
        self.root.bind('<Prior>', lambda _e: self._nav_key(-1))
        self.root.bind('<Next>', lambda _e: self._nav_key(1))
        self.root.bind('<Control-0>', lambda _e: self._set_fit_zoom())

    def _set_fit_zoom(self):
        self.v['zoom'].set(cfg.TEXT['fit'])
        self._render()

    def _nav_key(self, delta):
        focus = self.root.focus_get()
        if focus is not None and focus.winfo_class() in (
                'Entry', 'TEntry', 'TSpinbox', 'TCombobox', 'Text'):
            return
        self._go(delta=delta)

    # ---------- 预览 ----------

    def _page_count(self):
        return self.doc.page_count if self.doc else 0

    def _go(self, delta=None, absolute=None):
        count = self._page_count()
        if not count:
            return
        if absolute is None:
            target = self.page + (delta or 0)
        else:
            target = absolute
        target = min(max(int(target), 0), count - 1)
        self.page = target
        self.v['page'].set(str(target + 1))
        self._render()

    def _on_page_spin(self):
        if not self.doc:
            self.v['page'].set('1')
            return
        try:
            value = int(float(self.v['page'].get()))
        except ValueError:
            value = self.page + 1
        value = min(max(value, 1), self.doc.page_count)
        self.v['page'].set(str(value))
        if value - 1 != self.page:
            self.page = value - 1
            self._render()

    def _on_canvas_resize(self, _event=None):
        if self._resize_job:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(180, self._render)

    def _on_wheel(self, event):
        self.canvas.yview_scroll(-int(event.delta / 120), 'units')

    def _on_shift_wheel(self, event):
        self.canvas.xview_scroll(-int(event.delta / 120), 'units')

    def _render(self):
        if self._resize_job:
            try:
                self.root.after_cancel(self._resize_job)
            except tk.TclError:
                pass
            self._resize_job = None
        self.canvas.delete('all')
        if not self.doc:
            width = max(self.canvas.winfo_width(), 240)
            height = max(self.canvas.winfo_height(), 200)
            self.canvas.create_text(
                width // 2, height // 2, text=cfg.TEXT['no_page'],
                fill=ui_colors(self.root)['muted'])
            self.pageinfo_var.set('')
            return
        index = self.page
        width, height = core.page_size(self.doc, index)
        choice = self.v['zoom'].get()
        if choice == cfg.TEXT['fit']:
            cw = max(self.canvas.winfo_width(), 60)
            ch = max(self.canvas.winfo_height(), 60)
            zoom = min((cw - 6) / width, (ch - 6) / height, 4.0)
        else:
            zoom = int(choice.rstrip('%')) / 100
        try:
            image = core.render_page(self.doc, index, zoom)
        except Exception as exc:
            self._set_status(str(exc))
            return
        self._photo = ImageTk.PhotoImage(image)
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        iw, ih = image.size
        outline = ui_colors(self.root)['muted']
        if iw <= cw and ih <= ch:
            left = (cw - iw) // 2
            top = (ch - ih) // 2
            self.canvas.create_image(cw // 2, ch // 2, image=self._photo,
                                     anchor='center')
            self.canvas.create_rectangle(left, top, left + iw, top + ih,
                                         outline=outline)
            self.canvas.configure(scrollregion=(0, 0, cw, ch))
        else:
            self.canvas.create_image(2, 2, image=self._photo, anchor='nw')
            self.canvas.create_rectangle(2, 2, iw + 2, ih + 2,
                                         outline=outline)
            self.canvas.configure(scrollregion=(0, 0, iw + 6, ih + 6))
        self.pageinfo_var.set(cfg.TEXT['pageinfo'].format(
            page=index + 1, pages=self.doc.page_count, width=width,
            height=height, rotation=core.page_rotation(self.doc, index)))

    # ---------- 打开与关闭 ----------

    def open_pdf(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(
                title=cfg.TEXT['select_pdf'], parent=self.root,
                filetypes=[(cfg.TEXT['pdf_file'], '*.pdf'),
                           (cfg.TEXT['all_files'], '*.*')])
            if not path:
                return
        password = self.v['password'].get() or None
        try:
            doc, info = core.open_document(path, password)
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['open_failed'], str(exc),
                                 parent=self.root)
            return
        self._adopt(doc, info, password)

    def reload_pdf(self):
        if not self.info:
            return
        try:
            doc, info = core.open_document(self.info['path'], self.password)
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['open_failed'], str(exc),
                                 parent=self.root)
            return
        self._adopt(doc, info, self.password, keep_page=True)

    def _adopt(self, doc, info, password, keep_page=False):
        if self.doc is not None:
            self.doc.close()
        self.doc, self.info, self.password = doc, info, password
        self.page = min(self.page, info['pages'] - 1) if keep_page else 0
        self.spin_page.config(to=max(info['pages'], 1))
        self.lbl_pages.config(text=f"/ {info['pages']}")
        self.v['page'].set(str(self.page + 1))
        self._update_file_info()
        self._fill_metadata()
        self._update_controls()
        self._render()
        message = cfg.TEXT['status_opened'].format(
            name=info['name'], pages=info['pages'])
        self._set_status(message)
        self.output.set(message)

    def close_pdf(self):
        if self.doc is not None:
            self.doc.close()
        self.doc = None
        self.info = None
        self.password = None
        self.page = 0
        self.v['page'].set('1')
        self.spin_page.config(to=1)
        self.lbl_pages.config(text='/ –')
        self.file_info_var.set(cfg.TEXT['empty_info'])
        self._fill_metadata()
        self._update_controls()
        self._render()
        self._set_status(cfg.TEXT['status_ready'])
        self.output.set(cfg.TEXT['status_ready'])

    def _on_close(self):
        if self.doc is not None:
            self.doc.close()
        self.root.destroy()

    def _update_file_info(self):
        if not self.info:
            self.file_info_var.set(cfg.TEXT['empty_info'])
            return
        info = self.info
        encrypted = cfg.TEXT['encrypted_yes' if info['encrypted']
                               else 'encrypted_no']
        lines = [info['path'] or info['name'],
                 cfg.TEXT['file_line'].format(
                     pages=info['pages'], version=info['version'] or '-',
                     size=core.human_size(info['size']),
                     encrypted=encrypted)]
        title = info['metadata'].get('title')
        if title:
            lines.append(f"{cfg.TEXT['meta_title']}：{title}")
        self.file_info_var.set('\n'.join(lines))

    def _fill_metadata(self):
        values = (self.info or {}).get('metadata', {})
        for key, var in self.meta_vars.items():
            var.set(values.get(key, ''))

    def _update_controls(self):
        state = tk.NORMAL if self.doc is not None else tk.DISABLED
        for widget in self._doc_buttons:
            try:
                widget.config(state=state)
            except tk.TclError:
                pass

    # ---------- 通用辅助 ----------

    def _set_status(self, text):
        self.status.config(text=text)

    def _finish(self, message):
        self.output.set(message)
        self._set_status(message)

    def _require_doc(self):
        if self.doc is None:
            messagebox.showinfo(cfg.TEXT['title'], cfg.TEXT['no_doc'],
                                parent=self.root)
            return False
        return True

    def _parse_range(self):
        try:
            return core.parse_pages(self.v['range'].get(),
                                    self.doc.page_count)
        except ValueError as exc:
            messagebox.showerror(cfg.TEXT['range_invalid'], str(exc),
                                 parent=self.root)
            return None

    def _ask_save_pdf(self, suffix):
        stem = pathlib.Path(self.info['path']).stem
        return filedialog.asksaveasfilename(
            title=cfg.TEXT['save_pdf'], parent=self.root,
            defaultextension='.pdf', initialfile=f'{stem}_{suffix}.pdf',
            filetypes=[(cfg.TEXT['pdf_file'], '*.pdf'),
                       (cfg.TEXT['all_files'], '*.*')])

    def _run(self, task, work, done):
        if self._busy:
            self._set_status(cfg.TEXT['busy'])
            return
        self._busy = True
        self.root.config(cursor='watch')
        self._set_status(cfg.TEXT['status_running'].format(task=task))

        def finish(result):
            self._busy = False
            self.root.config(cursor='')
            done(result)

        def fail(exc):
            self._busy = False
            self.root.config(cursor='')
            self.output.set(str(exc))
            messagebox.showerror(cfg.TEXT['failed'], str(exc),
                                 parent=self.root)
            self._set_status(cfg.TEXT['failed'])

        async_call(self.root, work, finish, fail)

    def _reopen(self):
        doc, _info = core.open_document(self.info['path'], self.password)
        return doc

    # ---------- 页面操作 ----------

    def extract_pages(self):
        if not self._require_doc():
            return
        pages = self._parse_range()
        if pages is None:
            return
        out = self._ask_save_pdf('extract')
        if not out:
            return
        password = self.password

        def work():
            doc = self._reopen()
            try:
                core.build_pdf(doc, pages, out)
            finally:
                doc.close()
            return out

        self._run(cfg.TEXT['task_extract'], work,
                  lambda result: self._finish(cfg.TEXT['done_extract'].format(
                      count=len(pages), path=result)))

    def delete_pages(self):
        if not self._require_doc():
            return
        pages = self._parse_range()
        if pages is None:
            return
        removed = set(pages)
        keep = [index for index in range(self.doc.page_count)
                if index not in removed]
        if not keep:
            messagebox.showwarning(cfg.TEXT['range_invalid'],
                                   cfg.TEXT['all_pages_deleted'],
                                   parent=self.root)
            return
        out = self._ask_save_pdf('removed')
        if not out:
            return

        def work():
            doc = self._reopen()
            try:
                core.build_pdf(doc, keep, out)
            finally:
                doc.close()
            return out

        self._run(cfg.TEXT['task_delete'], work,
                  lambda result: self._finish(cfg.TEXT['done_delete'].format(
                      count=len(pages), path=result)))

    def rotate_pages(self):
        if not self._require_doc():
            return
        pages = self._parse_range()
        if pages is None:
            return
        angle = dict(cfg.ROTATE_CHOICES)[self.v['rotate'].get()]
        count = self.doc.page_count
        out = self._ask_save_pdf('rotated')
        if not out:
            return

        def work():
            doc = self._reopen()
            try:
                core.build_pdf(doc, list(range(count)), out,
                               rotate={index: angle for index in pages})
            finally:
                doc.close()
            return out

        self._run(cfg.TEXT['task_rotate'], work,
                  lambda result: self._finish(cfg.TEXT['done_rotate'].format(
                      count=len(pages), path=result)))

    def optimize_copy(self):
        if not self._require_doc():
            return
        out = self._ask_save_pdf('optimized')
        if not out:
            return
        path, password = self.info['path'], self.password

        def work():
            before, after = core.optimize_copy(path, out, password)
            return out, before, after

        self._run(
            cfg.TEXT['task_optimize'], work,
            lambda result: self._finish(cfg.TEXT['done_optimize'].format(
                path=result[0], before=core.human_size(result[1]),
                after=core.human_size(result[2]))))

    def encrypt_save(self):
        if not self._require_doc():
            return
        new_password = self.v['encrypt_password'].get().strip()
        if not new_password:
            messagebox.showwarning(cfg.TEXT['failed'],
                                   cfg.TEXT['no_password'],
                                   parent=self.root)
            return
        out = self._ask_save_pdf('encrypted')
        if not out:
            return

        def work():
            doc = self._reopen()
            try:
                core.save_pdf(doc, out, new_password)
            finally:
                doc.close()
            return out

        self._run(cfg.TEXT['task_encrypt'], work,
                  lambda result: self._finish(cfg.TEXT['done_encrypt'].format(
                      path=result)))

    # ---------- 文本与图像 ----------

    def extract_text(self):
        if not self._require_doc():
            return
        pages = self._parse_range()
        if pages is None:
            return
        stem = pathlib.Path(self.info['path']).stem
        out = filedialog.asksaveasfilename(
            title=cfg.TEXT['save_text'], parent=self.root,
            defaultextension='.txt', initialfile=f'{stem}.txt',
            filetypes=[(cfg.TEXT['text_file'], '*.txt'),
                       (cfg.TEXT['all_files'], '*.*')])
        if not out:
            return

        def work():
            doc = self._reopen()
            try:
                path, count = core.extract_text(doc, pages, out)
            finally:
                doc.close()
            return path, count

        self._run(cfg.TEXT['task_text'], work,
                  lambda result: self._finish(cfg.TEXT['done_text'].format(
                      count=result[1], path=result[0])))

    def export_images(self):
        if not self._require_doc():
            return
        pages = self._parse_range()
        if pages is None:
            return
        folder = filedialog.askdirectory(title=cfg.TEXT['save_dir'],
                                         parent=self.root)
        if not folder:
            return
        dpi = int(self.v['dpi'].get())
        fmt = dict(cfg.FORMAT_CHOICES)[self.v['format'].get()]

        def work():
            doc = self._reopen()
            try:
                files = core.export_pages(doc, pages, folder, dpi, fmt)
            finally:
                doc.close()
            return len(files)

        self._run(cfg.TEXT['task_images'], work,
                  lambda count: self._finish(cfg.TEXT['done_images'].format(
                      count=count, folder=folder)))

    # ---------- 元数据与合并 ----------

    def read_metadata(self):
        if not self._require_doc():
            return
        self.info['metadata'] = core.get_metadata(self.doc)
        self._fill_metadata()
        self._update_file_info()
        self._finish(cfg.TEXT['done_meta_read'])

    def write_metadata(self):
        if not self._require_doc():
            return
        values = {key: var.get().strip()
                  for key, var in self.meta_vars.items()}
        out = self._ask_save_pdf('meta')
        if not out:
            return

        def work():
            doc = self._reopen()
            try:
                core.set_metadata(doc, values)
                core.save_pdf(doc, out)
            finally:
                doc.close()
            return out

        self._run(cfg.TEXT['task_meta'], work,
                  lambda result: self._finish(cfg.TEXT['done_meta'].format(
                      path=result)))

    def merge_pdfs(self):
        paths = filedialog.askopenfilenames(
            title=cfg.TEXT['select_pdfs'], parent=self.root,
            filetypes=[(cfg.TEXT['pdf_file'], '*.pdf'),
                       (cfg.TEXT['all_files'], '*.*')])
        if not paths:
            return
        entries = []
        for path in paths:
            try:
                probe, _info = core.open_document(path)
                probe.close()
                entries.append(path)
            except ValueError as exc:
                if '密码' not in str(exc):
                    messagebox.showerror(cfg.TEXT['failed'],
                                         f'{path}\n{exc}', parent=self.root)
                    return
                password = simpledialog.askstring(
                    cfg.TEXT['title'],
                    cfg.TEXT['password_title'].format(
                        name=pathlib.Path(path).name),
                    show='*', parent=self.root)
                if password is None:
                    return
                entries.append((path, password))
        out = filedialog.asksaveasfilename(
            title=cfg.TEXT['save_pdf'], parent=self.root,
            defaultextension='.pdf', initialfile='merged.pdf',
            filetypes=[(cfg.TEXT['pdf_file'], '*.pdf'),
                       (cfg.TEXT['all_files'], '*.*')])
        if not out:
            return

        def work():
            merged = core.merge_pdfs(entries, out)
            doc, _info = core.open_document(merged)
            try:
                pages = doc.page_count
            finally:
                doc.close()
            return str(merged), pages

        self._run(
            cfg.TEXT['task_merge'], work,
            lambda result: self._finish(cfg.TEXT['done_merge'].format(
                count=len(entries), pages=result[1], path=result[0])))


def main():
    root = tk.Tk()
    PdfBoxApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
