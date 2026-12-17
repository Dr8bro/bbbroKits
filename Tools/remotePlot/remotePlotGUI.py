# -*- coding: utf-8 -*-
"""remotePlotView — 远程绘图控制台与动态图窗。"""
import pathlib
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'remotePlotCore'))
import remotePlot
from remoteProtocol import DEFAULT_SETTINGS, SCHEME_LABELS, SCHEMES
from remoteRenderer import (
    RenderError, backend_status, image_data, render_png)
from uiKit import COLOR_TEXT, HelpButton, apply_theme, async_call

BACKEND_LABELS = {'auto': '自动', 'matplotlib': 'Matplotlib', 'pyvista': 'pyvista'}
RANGE_LABELS = {'auto': '自动范围', 'fixed': '固定范围', 'sliding': '滑动窗口'}
REFRESH_LABELS = {'replace': '覆盖刷新', 'append': '增量刷新'}
CAMERA_LABELS = {'iso': '等轴测', 'xy': 'XY 平面', 'xz': 'XZ 平面', 'yz': 'YZ 平面'}


class RenderWorker:
    def __init__(self, theme):
        self.theme = theme
        self.tasks = queue.Queue()
        self.results = queue.Queue()
        self.pending = {}
        self.queued = set()
        self.active = set()
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.threads = [threading.Thread(target=self._run,
                                         name=f'remotePlot-render-{index}',
                                         daemon=True)
                        for index in range(2)]
        for thread in self.threads:
            thread.start()

    def submit(self, key, snapshot):
        with self.lock:
            if self.stopped.is_set():
                return
            self.pending[key] = snapshot
            if key not in self.queued and key not in self.active:
                self.queued.add(key)
                self.tasks.put(key)

    def _run(self):
        while not self.stopped.is_set():
            try:
                key = self.tasks.get(timeout=0.2)
            except queue.Empty:
                continue
            with self.lock:
                snapshot = self.pending.pop(key, None)
                self.queued.discard(key)
                if snapshot is None:
                    continue
                self.active.add(key)
            started = time.monotonic()
            try:
                png, backend = render_png(snapshot, snapshot.settings.get('backend',
                                                                          'auto'),
                                          self.theme)
                result = (key, snapshot.updated, png, backend,
                          (time.monotonic() - started) * 1000.0, '',
                          snapshot.frames, snapshot.points, snapshot.scheme)
            except Exception as exc:
                result = (key, snapshot.updated, None, '', 0.0, str(exc),
                          snapshot.frames, snapshot.points, snapshot.scheme)
            self.results.put(result)
            with self.lock:
                self.active.discard(key)
                if not self.stopped.is_set() and key in self.pending:
                    self.queued.add(key)
                    self.tasks.put(key)

    def close(self):
        self.stopped.set()


class AutoScrollFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL,
                                       command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), anchor='nw',
                                                window=self.inner)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.inner.bind('<Configure>', self._inner_changed)
        self.canvas.bind('<Configure>', self._canvas_changed)
        self.canvas.bind('<Enter>', lambda _e: self._bind_wheel(True))
        self.canvas.bind('<Leave>', lambda _e: self._bind_wheel(False))

    def _inner_changed(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        self._update_scrollbar()

    def _canvas_changed(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)
        self._update_scrollbar()

    def _bind_wheel(self, enabled):
        self.canvas.bind_all('<MouseWheel>', self._wheel if enabled else '')

    def _wheel(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')

    def _update_scrollbar(self):
        if not self.winfo_exists():
            return
        top, bottom = self.canvas.yview()
        visible = top > 0.001 or bottom < 0.999
        if visible:
            self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        else:
            self.scrollbar.pack_forget()
        self.canvas.configure(width=self.canvas.winfo_width())


class SettingsPanel(ttk.LabelFrame):
    def __init__(self, master, on_change, title=' 图窗设置 ', defaults=False):
        super().__init__(master, text=title, padding=8)
        self.on_change = on_change
        self.defaults = defaults
        self.vars = {}
        self.widgets = {}
        self.identity = ttk.Label(self, text='尚未选择图窗', wraplength=310,
                                  foreground=COLOR_TEXT)
        self.identity.pack(fill=tk.X, pady=(0, 5))
        self.body = ttk.Frame(self)
        self.body.pack(fill=tk.BOTH, expand=True)
        self.body.columnconfigure(0, weight=1)
        self.body.columnconfigure(1, weight=1)
        self._build()

    def _combo(self, row, col, key, label, values, labels):
        ttk.Label(self.body, text=label).grid(row=row, column=col * 2,
                                             sticky='w', padx=(0, 4))
        var = tk.StringVar(value=labels[values[0]])
        widget = ttk.Combobox(self.body, values=[labels[v] for v in values],
                              textvariable=var, state='readonly', width=12)
        widget.grid(row=row, column=col * 2 + 1, sticky='ew', pady=2)
        widget.bind('<<ComboboxSelected>>', lambda _e, k=key: self._changed(k))
        self.vars[key], self.widgets[key] = var, widget

    def _spin(self, row, col, key, label, lo, hi, default, width=8):
        ttk.Label(self.body, text=label).grid(row=row, column=col * 2,
                                             sticky='w', padx=(0, 4))
        var = tk.DoubleVar(value=default)
        widget = ttk.Spinbox(self.body, from_=lo, to=hi, width=width,
                             textvariable=var, increment=1)
        widget.grid(row=row, column=col * 2 + 1, sticky='ew', pady=2)
        widget.bind('<Return>', lambda _e, k=key: self._changed(k))
        widget.bind('<FocusOut>', lambda _e, k=key: self._changed(k))
        self.vars[key], self.widgets[key] = var, widget

    def _entry(self, row, key, label, default='', col=0, span=True):
        ttk.Label(self.body, text=label).grid(row=row, column=col * 2,
                                             sticky='w', padx=(0, 4))
        var = tk.StringVar(value=default)
        widget = ttk.Entry(self.body, textvariable=var)
        widget.grid(row=row, column=col * 2 + 1, sticky='ew', pady=2,
                    columnspan=2 if span else 1)
        widget.bind('<Return>', lambda _e, k=key: self._changed(k))
        widget.bind('<FocusOut>', lambda _e, k=key: self._changed(k))
        self.vars[key], self.widgets[key] = var, widget

    def _check(self, row, col, key, label):
        var = tk.BooleanVar(value=DEFAULT_SETTINGS[key])
        widget = ttk.Checkbutton(self.body, text=label, variable=var,
                                 command=lambda k=key: self._changed(k))
        widget.grid(row=row, column=col * 2, columnspan=2, sticky='w', pady=2)
        self.vars[key], self.widgets[key] = var, widget

    def _build(self):
        row = 0
        if not self.defaults:
            self._combo(row, 0, 'scheme', '方案', SCHEMES, SCHEME_LABELS)
            self._combo(row, 1, 'backend', '后端', tuple(BACKEND_LABELS),
                        BACKEND_LABELS)
            row += 1
        self._combo(row, 0, 'refresh', '刷新', ('replace', 'append'),
                    REFRESH_LABELS)
        self._combo(row, 1, 'range_mode', '范围', tuple(RANGE_LABELS),
                    RANGE_LABELS)
        row += 1
        self.fixed = ttk.LabelFrame(self.body, text=' 固定范围 ', padding=4)
        self.fixed.grid(row=row, column=0, columnspan=4, sticky='ew', pady=3)
        for index, key in enumerate(('xmin', 'xmax', 'ymin', 'ymax', 'zmin',
                                     'zmax')):
            label = ('X min', 'X max', 'Y min', 'Y max', 'Z min', 'Z max')[index]
            ttk.Label(self.fixed, text=label).grid(row=index // 2,
                                                   column=(index % 2) * 2,
                                                   sticky='w')
            var = tk.DoubleVar(value=DEFAULT_SETTINGS[key])
            widget = ttk.Spinbox(self.fixed, from_=-1e9, to=1e9, width=8,
                                 textvariable=var)
            widget.grid(row=index // 2, column=(index % 2) * 2 + 1,
                        sticky='ew', padx=(0, 5), pady=1)
            widget.bind('<Return>', lambda _e, k=key: self._changed(k))
            widget.bind('<FocusOut>', lambda _e, k=key: self._changed(k))
            self.vars[key], self.widgets[key] = var, widget
        row += 1
        self._spin(row, 0, 'slide_span', '滑动跨度', 0.001, 1e9,
                   DEFAULT_SETTINGS['slide_span'])
        self._spin(row, 1, 'fps', '更新 FPS', 1, 120, DEFAULT_SETTINGS['fps'])
        row += 1
        self._spin(row, 0, 'max_points', '最大点数', 10, 1000000,
                   DEFAULT_SETTINGS['max_points'])
        self._spin(row, 1, 'line_width', '线宽', 0.1, 20,
                   DEFAULT_SETTINGS['line_width'])
        row += 1
        self._spin(row, 0, 'marker_size', '点大小', 0.1, 50,
                   DEFAULT_SETTINGS['marker_size'])
        self._combo(row, 1, 'colormap', '色图', ('viridis', 'plasma', 'inferno',
                                               'coolwarm', 'gray'),
                    {name: name for name in ('viridis', 'plasma', 'inferno',
                                              'coolwarm', 'gray')})
        row += 1
        self._entry(row, 'color', '曲线颜色', DEFAULT_SETTINGS['color'], col=0,
                    span=False)
        if not self.defaults:
            self._combo(row, 1, 'camera', '三维视角', tuple(CAMERA_LABELS),
                        CAMERA_LABELS)
        row += 1
        self._entry(row, 'title', '标题', '')
        row += 1
        self._check(row, 0, 'grid', '网格')
        self._check(row, 1, 'legend', '图例')
        row += 1
        self._check(row, 0, 'equal_aspect', '等比例坐标')
        if self.defaults:
            ttk.Label(self.body, text='仅影响之后新建的图窗').grid(
                row=row, column=2, columnspan=2, sticky='e')
        self._update_mode()

    def _changed(self, key):
        if key == 'range_mode':
            self._update_mode()
        self.on_change()

    def _update_mode(self):
        mode = self.vars['range_mode'].get()
        self._widget_state(self.fixed, mode == 'fixed')
        self.widgets['slide_span'].configure(state='normal' if mode == 'sliding'
                                             else 'disabled')

    @staticmethod
    def _widget_state(widget, enabled):
        state = 'normal' if enabled else 'disabled'
        try:
            widget.configure(state=state)
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            SettingsPanel._widget_state(child, enabled)

    def set_snapshot(self, snapshot):
        if snapshot is None:
            self.identity.configure(text='尚未选择图窗')
            return
        self.identity.configure(text=f'{snapshot.client_id} / {snapshot.data_id} / '
                                    f'{snapshot.window_id}\n'
                                    f'{SCHEME_LABELS[snapshot.scheme]} · '
                                    f'{snapshot.frames} 帧 · {snapshot.points} 点')
        self.set_values(dict(snapshot.settings, scheme=snapshot.scheme))

    def set_values(self, settings):
        for key, value in settings.items():
            if key not in self.vars:
                continue
            if isinstance(self.vars[key], tk.BooleanVar):
                self.vars[key].set(bool(value))
            elif key in BACKEND_LABELS or key in RANGE_LABELS or key in REFRESH_LABELS \
                    or key in CAMERA_LABELS or key in SCHEME_LABELS:
                labels = BACKEND_LABELS if key == 'backend' else \
                    RANGE_LABELS if key == 'range_mode' else \
                    REFRESH_LABELS if key == 'refresh' else \
                    CAMERA_LABELS if key == 'camera' else SCHEME_LABELS
                reverse = {label: name for name, label in labels.items()}
                self.vars[key].set(reverse.get(str(value), str(value)))
            else:
                self.vars[key].set(value)
        self._update_mode()

    def values(self):
        result = {}
        for key, var in self.vars.items():
            if key == 'scheme':
                labels = SCHEME_LABELS
            elif key == 'backend':
                labels = BACKEND_LABELS
            elif key == 'range_mode':
                labels = RANGE_LABELS
            elif key == 'refresh':
                labels = REFRESH_LABELS
            elif key == 'camera':
                labels = CAMERA_LABELS
            else:
                labels = None
            if labels is not None:
                reverse = {label: name for name, label in labels.items()}
                result[key] = reverse.get(var.get(), var.get())
            elif isinstance(var, tk.BooleanVar):
                result[key] = bool(var.get())
            elif isinstance(var, tk.DoubleVar):
                result[key] = float(var.get())
            else:
                result[key] = var.get().strip()
        return result


class PlotTab:
    def __init__(self, app, snapshot):
        self.app = app
        self.key = snapshot.key
        self.latest = snapshot
        self.paused = False
        self.dirty = False
        self.discard_before = 0.0
        self.next_render = 0.0
        self.window = tk.Toplevel(app.root)
        apply_theme(self.window)
        self.window.title(f'remotePlot — {snapshot.client_id} / '
                          f'{snapshot.data_id} / {snapshot.window_id}')
        offset = 24 * (len(app.plots) % 4)
        self.window.geometry(f'1060x720+{30 + offset}+{30 + offset}')
        self.window.minsize(720, 480)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.image = tk.Label(self.window, text='等待渲染…', anchor='center',
                              foreground=COLOR_TEXT)
        self.image.pack(fill=tk.BOTH, expand=True)
        self.photo = None
        self.status = ttk.Label(self.window, text='', anchor='w',
                                foreground=COLOR_TEXT)
        self.status.pack(fill=tk.X, padx=7, pady=3)

        self.frame = ttk.Frame(app.notebook)
        self.frame.rowconfigure(1, weight=1)
        self.frame.columnconfigure(0, weight=1)
        header = ttk.Frame(self.frame, padding=(6, 4))
        header.grid(row=0, column=0, sticky='ew')
        self.info = ttk.Label(header, text='', foreground=COLOR_TEXT)
        self.info.pack(side=tk.LEFT)
        self.btn_pause = ttk.Button(header, text='⏸ 暂停', width=8,
                                    command=self.toggle_pause)
        self.btn_pause.pack(side=tk.RIGHT, padx=3)
        ttk.Button(header, text='显示图像', command=self.show_window).pack(
            side=tk.RIGHT, padx=3)
        ttk.Button(header, text='清空', command=self.clear).pack(side=tk.RIGHT,
                                                                  padx=3)
        ttk.Button(header, text='关闭', command=self.close).pack(side=tk.RIGHT)
        self.control_status = ttk.Label(self.frame, text='', anchor='w',
                                        foreground=COLOR_TEXT)
        self.control_status.grid(row=2, column=0, sticky='ew', padx=7, pady=3)
        scroll = AutoScrollFrame(self.frame)
        scroll.grid(row=1, column=0, sticky='nsew')
        self.settings_panel = SettingsPanel(
            scroll.inner, lambda: app.apply_settings(self.key))
        self.settings_panel.pack(fill=tk.BOTH, expand=True)
        self.settings_panel.set_snapshot(snapshot)
        self.accept(snapshot)

    def accept(self, snapshot, force=False):
        self.latest = snapshot
        self.dirty = True
        text = (f'{snapshot.client_id} / {snapshot.data_id} / '
                f'{snapshot.window_id}  ·  {SCHEME_LABELS[snapshot.scheme]}  ·  '
                f'{snapshot.frames} 帧 / {snapshot.points} 点')
        self.info.configure(text=text)
        self.control_status.configure(text='已接收新数据，等待渲染' +
                                      ('（已暂停）' if self.paused else ''))
        self.status.configure(text='已接收新数据，等待渲染' +
                              ('（已暂停）' if self.paused else ''))
        if force:
            self.settings_panel.set_snapshot(snapshot)
        if force or not self.paused:
            self.maybe_render(force=force)

    def maybe_render(self, force=False):
        now = time.monotonic()
        fps = max(1.0, min(120.0, float(self.latest.settings.get('fps', 20))))
        if self.paused or (not self.dirty and not force):
            return
        if not force and now < self.next_render:
            return
        self.dirty = False
        self.next_render = now + 1.0 / fps
        self.status.configure(text='后台渲染中…')
        self.control_status.configure(text='后台渲染中…')
        self.app.worker.submit(self.key, self.latest)

    def show_result(self, updated, png, backend, elapsed, error, frames, points,
                    scheme):
        if updated < self.discard_before or scheme != self.latest.scheme:
            return
        if error:
            self.status.configure(text=f'渲染失败：{error}')
            self.control_status.configure(text=f'渲染失败：{error}')
            return
        self.photo = tk.PhotoImage(master=self.window, data=image_data(png))
        self.image.configure(image=self.photo, text='')
        lag = max(0, self.latest.frames - frames)
        text = (f'{BACKEND_LABELS.get(backend, backend)} · {elapsed:.1f} ms · '
                f'{frames} 帧 / {points} 点')
        if lag:
            text += f' · 等待 {lag} 帧'
        self.status.configure(text=text)
        self.control_status.configure(text=text)

    def show_window(self):
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()

    def toggle_pause(self):
        self.paused = not self.paused
        self.btn_pause.configure(text='▶ 继续' if self.paused else '⏸ 暂停')
        if self.paused:
            self.status.configure(text='渲染已暂停；网络数据继续缓存')
            self.control_status.configure(text='渲染已暂停；网络数据继续缓存')
        else:
            self.accept(self.latest, force=True)

    def clear(self):
        snapshot = self.app.registry.clear_data(self.key)
        if snapshot is not None:
            self.latest = snapshot
            self.discard_before = snapshot.updated + 1e-6
            self.dirty = False
            self.image.configure(image='', text='数据已清空，等待新数据')
            self.photo = None
            self.info.configure(text=f'{snapshot.client_id} / {snapshot.data_id} / '
                                     f'{snapshot.window_id}')
            self.status.configure(text='数据已清空，等待新数据')
            self.control_status.configure(text='数据已清空，等待新数据')

    def close(self):
        self.app.close_plot(self.key)


class RemotePlotApp:
    def __init__(self, root):
        self.root = root
        root.title('remotePlot — TCP 远程绘图')
        root.geometry('1480x900')
        root.minsize(1180, 720)
        apply_theme(root)
        theme = getattr(root, '_tkatomic_theme', None)
        self.plot_theme = (theme or {'plot': {
            'font': 'Times New Roman', 'font_zh': 'SimSun',
            'surface': '#ffffff', 'bg': '#fbfcfe', 'text': '#243447',
            'muted': '#5f6b7a', 'edge': '#6b7785', 'grid': '#d7dee8',
            'curve': '#1f77b4', 'line_scale': 1.0, 'marker_scale': 1.0,
            'grid_alpha': 0.55}})['plot']
        self.events = queue.Queue()
        self.registry = remotePlot.PlotRegistry()
        self.server = None
        self.test_client = None
        self.plots = {}
        self.client_rows = {}
        self.plot_rows = {}
        self.banned_rows = {}
        self.pending = {}
        self._selected_key = None
        self._closed = False
        self.host_var = tk.StringVar(value='127.0.0.1')
        self.port_var = tk.IntVar(value=remotePlot.DEFAULT_PORT)
        self._build_ui()
        self.worker = RenderWorker(self.plot_theme)
        self._refresh_plot_tree()
        self._set_status('服务未启动；可先调整默认设置，或启动后使用测试 Client')
        root.protocol('WM_DELETE_WINDOW', self.on_close)
        root.after(30, self._drain)
        root.after(250, self._tick_plots)

    def _build_ui(self):
        body = ttk.Frame(self.root)
        body.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.console = ttk.Frame(body, width=470)
        self.console.pack(side=tk.LEFT, fill=tk.Y)
        self.console.pack_propagate(False)
        self.notebook = ttk.Notebook(body)
        self.notebook.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))
        self.main_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.main_tab, text=' 服务 / 默认设置 / 测试 Client ')
        self._build_console(self.console)
        self._build_main(self.main_tab)

    def _build_main(self, master):
        paned = ttk.Panedwindow(master, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(paned)
        right = ttk.Frame(paned, width=430)
        paned.add(left, weight=1)
        paned.add(right, weight=0)
        self._build_defaults(left)
        self._build_test(right)

    def _build_console(self, master):
        client_box = ttk.LabelFrame(master, text=' Client 列表 ', padding=5)
        client_box.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.client_tree, self.client_scroll = self._tree(
            client_box, ('client', 'address', 'messages'), ('Client', '地址', '消息'),
            (135, 195, 60), height=5)
        self.client_scroll.pack(fill=tk.BOTH, expand=True)
        row = ttk.Frame(client_box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(row, text='封禁 Client', command=self.ban_client).pack(
            side=tk.LEFT)

        plot_box = ttk.LabelFrame(master, text=' 图窗列表 ', padding=5)
        plot_box.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.plot_tree, self.plot_scroll = self._tree(
            plot_box, ('client', 'data', 'window', 'scheme', 'frames'),
            ('Client', '数据 ID', '图窗', '方案', '帧'), (100, 100, 80, 70, 45),
            height=7)
        self.plot_scroll.pack(fill=tk.BOTH, expand=True)
        self.plot_tree.bind('<<TreeviewSelect>>', self.select_plot)
        self.plot_tree.bind('<Double-1>', lambda _e: self.focus_selected_plot())
        row = ttk.Frame(plot_box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(row, text='打开', command=self.focus_selected_plot).pack(
            side=tk.LEFT)
        ttk.Button(row, text='封禁图窗', command=self.ban_window).pack(
            side=tk.LEFT, padx=4)
        HelpButton(row, '封禁 Client 会断开其连接并移除其图窗；封禁图窗会关闭'
                    '对应 Tab，并拒绝该 Client/数据 ID/图窗组合的后续数据。',
                   text='?').pack(side=tk.RIGHT)

        banned_box = ttk.LabelFrame(master, text=' 封禁列表 ', padding=5)
        banned_box.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.banned_tree, self.banned_scroll = self._tree(
            banned_box, ('kind', 'identifier', 'detail'), ('类型', '标识', '说明'),
            (70, 140, 170), height=4)
        self.banned_scroll.pack(fill=tk.BOTH, expand=True)
        row = ttk.Frame(banned_box)
        row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(row, text='解除选中封禁', command=self.unban_selected).pack(
            side=tk.LEFT)

    def _build_defaults(self, master):
        server_box = ttk.LabelFrame(master, text=' TCP 服务 ', padding=8)
        server_box.pack(fill=tk.X, padx=6, pady=6)
        row = ttk.Frame(server_box)
        row.pack(fill=tk.X)
        ttk.Label(row, text='IP').pack(side=tk.LEFT)
        ttk.Entry(row, textvariable=self.host_var, width=18).pack(
            side=tk.LEFT, padx=(3, 8))
        ttk.Label(row, text='端口').pack(side=tk.LEFT)
        ttk.Spinbox(row, from_=0, to=65535, width=7,
                    textvariable=self.port_var).pack(side=tk.LEFT, padx=(3, 8))
        self.btn_start = ttk.Button(row, text='启动', command=self.start_server)
        self.btn_start.pack(side=tk.LEFT, padx=2)
        self.btn_stop = ttk.Button(row, text='停止', command=self.stop_server,
                                   state='disabled')
        self.btn_stop.pack(side=tk.LEFT)
        self.server_status = ttk.Label(server_box, text='未启动',
                                       foreground=COLOR_TEXT)
        self.server_status.pack(fill=tk.X, pady=(5, 0))
        scroll = AutoScrollFrame(master)
        scroll.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.default_panel = SettingsPanel(scroll.inner, self.apply_defaults,
                                           title=' 新图窗默认设置 ', defaults=True)
        self.default_panel.pack(fill=tk.BOTH, expand=True)
        ttk.Button(scroll.inner, text='恢复默认值',
                   command=self.reset_defaults).pack(fill=tk.X, pady=5)

    def _build_test(self, master):
        box = ttk.LabelFrame(master, text=' 内置测试 Client ', padding=12)
        box.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        ttk.Label(box, text='通过本机 TCP 发送真实协议数据，用于验证服务、'
                           '多图窗和全部绘图方案。', wraplength=520).pack(
                               fill=tk.X, pady=(0, 10))
        self.test_vars = {}
        fields = [
            ('host', '主机', '127.0.0.1', 20), ('port', '端口', 8765, 8),
            ('client', 'Client', 'test-client', 18),
            ('data_id', '数据 ID', 'sine', 18), ('windows', '图窗数', 2, 6),
            ('frames', '帧数', 240, 7), ('interval', '间隔(秒)', 0.08, 8),
        ]
        for key, label, default, width in fields:
            row = ttk.Frame(box)
            row.pack(fill=tk.X, pady=3)
            ttk.Label(row, text=label, width=12).pack(side=tk.LEFT)
            var = tk.DoubleVar(value=default) if key in ('port', 'windows',
                                                         'frames', 'interval') \
                else tk.StringVar(value=default)
            self.test_vars[key] = var
            ttk.Entry(row, textvariable=var, width=width).pack(side=tk.LEFT,
                                                               fill=tk.X,
                                                               expand=True)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=6)
        ttk.Label(row, text='方案', width=12).pack(side=tk.LEFT)
        self.test_scheme = tk.StringVar(value=SCHEME_LABELS['line'])
        ttk.Combobox(row, values=[SCHEME_LABELS[s] for s in SCHEMES],
                     textvariable=self.test_scheme, state='readonly').pack(
                         side=tk.LEFT, fill=tk.X, expand=True)
        row = ttk.Frame(box)
        row.pack(fill=tk.X, pady=8)
        self.btn_test = ttk.Button(row, text='▶ 开始测试', command=self.start_test)
        self.btn_test.pack(side=tk.LEFT)
        self.btn_test_stop = ttk.Button(row, text='■ 停止', command=self.stop_test,
                                        state='disabled')
        self.btn_test_stop.pack(side=tk.LEFT, padx=6)
        status = backend_status()
        self.backend_label = ttk.Label(box, text=status['message'], wraplength=520,
                                       foreground=COLOR_TEXT)
        self.backend_label.pack(fill=tk.X, pady=(10, 5))
        ttk.Label(box, text='自动后端在 pyvista 可用时优先渲染三维方案；'
                           '也可在每个图窗中固定为 Matplotlib 或 pyvista。',
                  wraplength=520, foreground=COLOR_TEXT).pack(fill=tk.X)
        ttk.Label(box, text='协议格式、数据布局与安全说明见 remotePlotReadme.md。',
                  wraplength=520, foreground=COLOR_TEXT).pack(fill=tk.X, pady=8)

    @staticmethod
    def _tree(master, keys, headings, widths, height=6):
        frame = ttk.Frame(master)
        tree = ttk.Treeview(frame, columns=keys, show='headings', height=height,
                            selectmode='browse')
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL,
                                  command=tree.yview)
        for key, heading, width in zip(keys, headings, widths):
            tree.heading(key, text=heading)
            tree.column(key, width=width, minwidth=45, stretch=True,
                        anchor='w')
        tree.configure(yscrollcommand=scrollbar.set)
        tree.grid(row=0, column=0, sticky='nsew')
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        def update():
            if not tree.winfo_exists():
                return
            top, bottom = tree.yview()
            if top > 0.001 or bottom < 0.999:
                scrollbar.grid(row=0, column=1, sticky='ns')
            else:
                scrollbar.grid_remove()

        tree.bind('<Configure>', lambda _e: tree.after_idle(update))
        frame.update = update
        return tree, frame

    def start_server(self):
        if self.server is not None and self.server.running:
            return
        host = self.host_var.get().strip()
        port = int(self.port_var.get())
        if not host:
            self._set_status('IP 不能为空')
            return
        self.btn_start.configure(state='disabled')
        self._set_status('正在启动 TCP 服务…')

        def work():
            try:
                server = remotePlot.RemoteServer(self.registry, self.events, host, port)
                server.start()
                return server, server.snapshot(), None
            except Exception as exc:
                return None, None, str(exc)

        def done(result):
            server, state, error = result
            if error is not None:
                self.btn_start.configure(state='normal')
                self._set_status(f'服务启动失败：{error}')
                return
            self.server, state = server, state
            self.host_var.set(state['host'])
            self.port_var.set(state['port'])
            self.test_vars['port'].set(state['port'])
            self.server_status.configure(text=f"运行中 · {state['host']}:"
                                              f"{state['port']}")
            self.btn_start.configure(state='normal')
            self.btn_stop.configure(state='normal')
            self._refresh_clients(state['clients'])

        async_call(self.root, work, done)

    def stop_server(self):
        server = self.server
        if server is None:
            return
        self.btn_stop.configure(state='disabled')
        self.stop_test()
        async_call(self.root, server.stop,
                   lambda _r: self._server_stopped())
        self._set_status('正在停止 TCP 服务…')

    def _server_stopped(self):
        self.server_status.configure(text='未启动')
        self.btn_start.configure(state='normal')
        self.btn_stop.configure(state='disabled')
        self._refresh_clients([])

    def start_test(self):
        if self.server is None or not self.server.running:
            self._set_status('请先在「服务与默认设置」中启动 TCP 服务')
            self.notebook.select(self.main_tab)
            return
        values = {key: var.get() for key, var in self.test_vars.items()}
        reverse = {label: name for name, label in SCHEME_LABELS.items()}
        scheme = reverse[self.test_scheme.get()]
        self.test_client = remotePlot.TestClient(
            str(values['host']), int(values['port']), str(values['client']),
            str(values['data_id']), int(values['windows']), int(values['frames']),
            float(values['interval']), scheme)
        self.test_client.start(
            on_error=lambda exc: self.events.put(('test_error', str(exc))),
            on_done=lambda: self.events.put(('test_done', None)))
        self.btn_test.configure(state='disabled')
        self.btn_test_stop.configure(state='normal')
        self._set_status(f'测试 Client 已启动：{scheme} / {int(values["windows"])} 图窗')

    def stop_test(self):
        if self.test_client is not None:
            self.test_client.stop()
        self.btn_test.configure(state='normal')
        self.btn_test_stop.configure(state='disabled')

    def apply_defaults(self):
        try:
            values = self.default_panel.values()
            values.pop('scheme', None)
            self.registry.set_defaults(values)
        except (ValueError, tk.TclError) as exc:
            self._set_status(f'默认设置无效：{exc}')
            return
        self._set_status('默认设置已更新，仅影响之后新建的图窗')

    def reset_defaults(self):
        self.registry.set_defaults(DEFAULT_SETTINGS)
        self.default_panel.set_values(DEFAULT_SETTINGS)
        self._set_status('已恢复新图窗默认设置')

    def apply_settings(self, key=None):
        key = self._selected_key if key is None else key
        tab = self.plots.get(key)
        if tab is None:
            return
        try:
            values = tab.settings_panel.values()
            scheme = values.pop('scheme')
            if scheme not in SCHEME_LABELS:
                raise ValueError('未知绘图方案')
            current = self.registry.get(key)
            snapshot = current
            if current is not None and current.scheme != scheme:
                snapshot = self.registry.set_scheme(key, scheme)
            snapshot = self.registry.configure(key, values)
        except (ValueError, tk.TclError) as exc:
            self._set_status(f'图窗设置无效：{exc}')
            return
        if snapshot is not None:
            tab.accept(snapshot, force=True)
        self._refresh_plot_tree()
        self._set_status('图窗设置已应用')

    def select_plot(self, _event=None):
        selection = self.plot_tree.selection()
        if not selection:
            return
        key = self.plot_rows.get(selection[0])
        if key is None:
            return
        self._selected_key = key

    def focus_selected_plot(self):
        key = self._selected_key
        if key is None:
            selection = self.plot_tree.selection()
            key = self.plot_rows.get(selection[0]) if selection else None
        if key in self.plots:
            self.notebook.select(self.plots[key].frame)
            self.plots[key].show_window()
        else:
            self._set_status('该图窗已关闭或尚未收到数据')

    def ban_client(self):
        selection = self.client_tree.selection()
        if not selection:
            self._set_status('请先选择一个 Client')
            return
        row = self.client_rows.get(selection[0])
        if row is None or self.server is None:
            return
        identifier = row['connection_id'] if row['client_id'] == row['address'].split(':')[0] \
            else row['client_id']
        self.server.ban_client(identifier)

    def unban_selected(self):
        selection = self.banned_tree.selection()
        entry = self.banned_rows.get(selection[0]) if selection else None
        if entry is None:
            self._set_status('请先在封禁列表中选择一项')
            return
        kind, identifier = entry
        if kind == 'client':
            if self.server is None:
                return
            self.server.unban_client(identifier)
        else:
            if self.server is not None:
                self.server.unban_window(identifier)
            else:
                self.registry.unban_window(identifier)
            self._set_status('已解除图窗封禁；等待后续数据')
        self._refresh_bans()

    def ban_window(self):
        key = self._selected_key
        if key is None:
            self._set_status('请先选择一个图窗')
            return
        if self.server is not None:
            self.server.ban_window(key)
        else:
            self.registry.ban_window(key)
        self.close_plot(key)

    def close_plot(self, key, remove=True):
        tab = self.plots.pop(key, None)
        if tab is not None:
            self.notebook.forget(tab.frame)
            tab.frame.destroy()
            tab.window.destroy()
        if remove:
            self.registry.remove(key)
        if self._selected_key == key:
            self._selected_key = None
        self._refresh_plot_tree()

    def _ensure_plot(self, snapshot):
        tab = self.plots.get(snapshot.key)
        if tab is None:
            tab = PlotTab(self, snapshot)
            self.plots[snapshot.key] = tab
            title = f' {snapshot.data_id} · {snapshot.window_id} '
            if len(title) > 30:
                title = title[:27] + '… '
            self.notebook.add(tab.frame, text=title)
            self.notebook.select(tab.frame)
        return tab

    def _refresh_clients(self, clients):
        selected = self.client_tree.selection()
        selected_id = selected[0] if selected else None
        self.client_tree.delete(*self.client_tree.get_children())
        self.client_rows = {}
        for index, row in enumerate(clients):
            iid = f'c{index}'
            self.client_rows[iid] = row
            self.client_tree.insert('', tk.END, iid=iid, values=(
                row['client_id'], row['address'], row['messages']))
        if selected_id in self.client_rows:
            self.client_tree.selection_set(selected_id)
        self._refresh_bans()
        self.client_scroll.update()

    def _refresh_bans(self):
        selected = self.banned_tree.selection()
        selected_entry = self.banned_rows.get(selected[0]) if selected else None
        rows = []
        clients = self.server.snapshot()['banned_clients'] if self.server else []
        rows.extend(('client', identifier, ('Client', identifier, '已断开并移除图窗'))
                    for identifier in clients)
        rows.extend(('window', key, ('图窗', ' / '.join(key), '拒绝后续数据'))
                    for key in sorted(self.registry.banned_windows()))
        self.banned_tree.delete(*self.banned_tree.get_children())
        self.banned_rows = {}
        for index, (kind, identifier, values) in enumerate(rows):
            iid = f'b{index}'
            self.banned_rows[iid] = (kind, identifier)
            self.banned_tree.insert('', tk.END, iid=iid, values=values)
            if (kind, identifier) == selected_entry:
                self.banned_tree.selection_set(iid)
        self.banned_scroll.update()

    def _refresh_plot_tree(self):
        records = {snapshot.key: snapshot for snapshot in self.registry.list()}
        banned = self.registry.banned_windows()
        for key in banned:
            records.setdefault(key, None)
        selected = self.plot_tree.selection()
        selected_id = selected[0] if selected else None
        self.plot_tree.delete(*self.plot_tree.get_children())
        self.plot_rows = {}
        for index, (key, snapshot) in enumerate(sorted(records.items())):
            iid = f'p{index}'
            self.plot_rows[iid] = key
            values = key if snapshot is None else (
                key[0], key[1], key[2], SCHEME_LABELS[snapshot.scheme],
                snapshot.frames)
            self.plot_tree.insert('', tk.END, iid=iid, values=values,
                                  tags=('banned',) if snapshot is None else ())
        self.plot_tree.tag_configure('banned', foreground='#8a6d3b')
        if selected_id in self.plot_rows:
            self.plot_tree.selection_set(selected_id)
        elif self._selected_key in self.plot_rows.values():
            for iid, key in self.plot_rows.items():
                if key == self._selected_key:
                    self.plot_tree.selection_set(iid)
                    break
        self.plot_scroll.update()
        self._refresh_bans()

    def _set_status(self, text):
        self.server_status.configure(text=text)

    def _drain(self):
        if self._closed:
            return
        for _ in range(300):
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'plot':
                self.pending[payload.key] = payload
            elif kind == 'clients':
                self._refresh_clients(payload)
            elif kind == 'server':
                state = payload
                self.server_status.configure(text=f"运行中 · {state['host']}:"
                                                  f"{state['port']}")
                self._refresh_clients(state['clients'])
            elif kind == 'status':
                self._set_status(payload)
            elif kind == 'error':
                self._set_status(payload)
            elif kind == 'ban_client':
                for key in payload['plots']:
                    self.close_plot(key, remove=False)
                self._refresh_plot_tree()
            elif kind == 'test_error':
                self._set_status(f'测试 Client 错误：{payload}')
                self.stop_test()
            elif kind == 'test_done':
                self.stop_test()
                self._set_status('测试 Client 已结束')
        if self.pending:
            pending, self.pending = self.pending, {}
            changed = False
            for snapshot in pending.values():
                if self.registry.get(snapshot.key) is None:
                    continue
                tab = self._ensure_plot(snapshot)
                if tab.latest.updated != snapshot.updated:
                    tab.accept(snapshot)
                self._selected_key = snapshot.key
                changed = True
            if changed:
                self._refresh_plot_tree()
        for _ in range(4):
            try:
                key, updated, png, backend, elapsed, error, frames, points, scheme = \
                    self.worker.results.get_nowait()
            except queue.Empty:
                break
            tab = self.plots.get(key)
            if tab is not None:
                tab.show_result(updated, png, backend, elapsed, error, frames,
                                points, scheme)
        self.root.after(30, self._drain)

    def _tick_plots(self):
        for tab in list(self.plots.values()):
            tab.maybe_render()
        self.root.after(50, self._tick_plots)

    def on_close(self):
        if self._closed:
            return
        self._closed = True
        self.stop_test()
        if self.server is not None:
            threading.Thread(target=self.server.stop, daemon=True).start()
        self.worker.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    RemotePlotApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
