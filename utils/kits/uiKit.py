"""uiKit — tkinter + matplotlib 共享 UI 组件（各 xxxView/xxxAni 视图公用）。

涵盖：
- 字体与配色常量、setup_fonts(family)、apply_theme(root) 统一浅色主题
- 通用单色色图 linear_cmap / pick_cmap（基色由调用方传入）
- PlotPane：Figure + TkAgg 画布 + 导航工具栏（figsize 可参数化）
- InfoBox：自动换行的计算输出标签框（wrap 可参数化）
- HelpButton：统一的非模态帮助弹窗
- Tooltip：悬停浮出的短说明，文字不占用界面
- ScrollableFrame：竖向滚动容器，滚动条按内容高度自动显隐，滚轮跟随鼠标所在层
- ParamRow：标签 + 滑条 + 数值框，拖动/提交回调，set() 静默
- PanelMixin：参数防抖、参数行、下拉框与色条通用面板骨架
- CascadingComboBox：多级分类联动、默认子项、静默路径恢复与动态层级重建
- Transport：⏮ ▶ ⏭ ↺ 图标 + 速度 Spinbox + fps 文字，第二行为实时进度滑条
  与左右可编辑范围 Spinbox；set_busy 禁用计算相关控件但保留复位中断
- StepThread / async_call：计算放工作线程、结果经队列回 UI 线程，避免界面卡顿；
  StepThread 的 on_busy 回调反映工作线程是否正在计算

导入方式（共享模块现位于 utils/kits/ 文件夹）：
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve()
                           .parent.parent.parent / 'utils' / 'kits'))
    from uiKit import ...
    import funcKit
"""
import queue
import threading
import time
import traceback
import tkinter as tk
from tkinter import ttk

import numpy as np

import matplotlib
matplotlib.use('TkAgg')
from matplotlib import rcParams
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.collections import PathCollection
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import (FigureCanvasTkAgg,
                                               NavigationToolbar2Tk)
from matplotlib.backends._backend_tk import add_tooltip
from PIL import Image, ImageDraw, ImageTk

import themeKit

_ACTIVE_THEME = themeKit.selected_theme()
_UI_VALUES = (_ACTIVE_THEME or {'ui': themeKit.BASE_UI})['ui']
FONT_UI = _UI_VALUES['font']
COLOR_CURVE = _UI_VALUES['curve']
COLOR_BG = _UI_VALUES['bg']
COLOR_SURFACE = _UI_VALUES['surface']
COLOR_TEXT = _UI_VALUES['text']
COLOR_MUTED = _UI_VALUES['muted']
COLOR_ACCENT = _UI_VALUES['accent']
COLOR_BORDER = _UI_VALUES['border']


def plot_fonts(plot):
    fonts = [plot['font']]
    chinese_font = plot.get('font_zh', '').strip()
    if chinese_font and chinese_font not in fonts:
        fonts.append(chinese_font)
    return fonts


def configure_plot_theme(theme=None):
    plot = (theme or {'plot': themeKit.BASE_PLOT})['plot']
    fonts = plot_fonts(plot)
    rcParams['font.family'] = fonts
    rcParams['font.serif'] = fonts + ['DejaVu Serif']
    rcParams['font.sans-serif'] = fonts + ['DejaVu Sans']
    rcParams['axes.unicode_minus'] = False
    rcParams['figure.facecolor'] = plot['surface']
    rcParams['axes.facecolor'] = plot['bg']
    rcParams['axes.edgecolor'] = plot['edge']
    rcParams['axes.labelcolor'] = plot['text']
    rcParams['text.color'] = plot['text']
    rcParams['xtick.color'] = plot['muted']
    rcParams['ytick.color'] = plot['muted']
    rcParams['grid.color'] = plot['grid']
    rcParams['grid.alpha'] = plot['grid_alpha']


configure_plot_theme(_ACTIVE_THEME)


def axis_label(name, unit=None):
    return f'{name} ({unit})' if unit else str(name)


def setup_fonts(family=FONT_UI):
    """把 8 个 Tk 命名字体统一为指定族。"""
    from tkinter import font as tkfont
    for name in ('TkDefaultFont', 'TkTextFont', 'TkFixedFont', 'TkMenuFont',
                 'TkHeadingFont', 'TkCaptionFont', 'TkSmallCaptionFont',
                 'TkIconFont'):
        try:
            tkfont.nametofont(name).configure(family=family)
        except tk.TclError:
            pass


def apply_theme(root, family=None, enabled=True):
    """Apply the selected preset, or the original theme when disabled/unsupported."""
    theme = themeKit.selected_theme() if enabled else None
    ui = (theme or {'ui': themeKit.BASE_UI})['ui']
    family = family or ui['font']
    root._tkatomic_theme = theme
    root._tkatomic_ui_font = family
    configure_plot_theme(theme)
    setup_fonts(family)
    try:
        root.configure(bg=ui['bg'])
    except tk.TclError:
        pass
    style = ttk.Style(root)
    try:
        style.theme_use('vista')
    except tk.TclError:
        pass
    style.configure('.', font=(family, 10), background=ui['bg'],
                    foreground=ui['text'])
    style.configure('TFrame', background=ui['bg'])
    style.configure('TLabel', background=ui['bg'], foreground=ui['text'])
    style.configure('TLabelframe', background=ui['bg'], bordercolor=ui['border'])
    style.configure('TLabelframe.Label', background=ui['bg'],
                    foreground=ui['text'], font=(family, 10, 'bold'))
    style.configure('TButton', padding=(6, 3), foreground=ui['text'],
                    background=ui['surface'])
    style.map('TButton', foreground=[('disabled', ui['muted'])])
    style.configure('TCombobox', padding=(3, 2), foreground=ui['text'],
                    fieldbackground=ui['surface'], background=ui['bg'],
                    selectbackground=ui['selected'],
                    selectforeground=ui['text'], arrowcolor=ui['text'])
    style.configure('TEntry', padding=(3, 2), foreground=ui['text'],
                    fieldbackground=ui['surface'])
    style.configure('TSpinbox', padding=(2, 2), foreground=ui['text'],
                    fieldbackground=ui['surface'], background=ui['bg'],
                    arrowcolor=ui['text'])
    style.configure('TCheckbutton', background=ui['bg'],
                    foreground=ui['text'], padding=(2, 1))
    style.configure('TRadiobutton', background=ui['bg'],
                    foreground=ui['text'], padding=(2, 1))
    style.configure('Treeview', background=ui['surface'],
                    fieldbackground=ui['surface'], foreground=ui['text'],
                    rowheight=24, borderwidth=0)
    style.configure('Treeview.Heading', background=ui['heading'],
                    foreground=ui['text'], font=(family, 10, 'bold'),
                    padding=(4, 2))
    style.map('Treeview', background=[('selected', ui['selected'])],
              foreground=[('selected', ui['text'])])
    style.configure('TNotebook', background=ui['bg'], borderwidth=0)
    style.configure('TNotebook.Tab', font=(family, 10), padding=(10, 4))
    style.map('TNotebook.Tab', background=[('selected', ui['surface'])],
              foreground=[('selected', ui['accent'])])
    style.configure('Emoji.TButton', font=('Segoe UI Symbol', 13),
                    padding=(4, 2))
    style.configure('Accent.TButton', font=(family, 10, 'bold'))
    root.option_add('*TCombobox*Listbox.background', ui['surface'])
    root.option_add('*TCombobox*Listbox.foreground', ui['text'])
    root.option_add('*TCombobox*Listbox.font', f'{{{family} 10}}')
    return style


class HelpButton(ttk.Button):
    """统一的非模态帮助按钮；说明文本只在此弹出，不长期占用界面。"""

    def __init__(self, master, content, title='帮助', text='?', width=3,
                 close_text='关闭', **kwargs):
        self.content = str(content)
        self.help_title = title
        self.close_text = close_text
        super().__init__(master, text=text, width=width,
                         command=self._show_help, **kwargs)

    def _show_help(self):
        top = tk.Toplevel(self)
        owner_theme = getattr(self.winfo_toplevel(), '_tkatomic_theme',
                              themeKit.selected_theme())
        apply_theme(top, enabled=owner_theme is not None)
        top.title(self.help_title)
        top.transient(self.winfo_toplevel())
        top.geometry('560x360')
        frame = ttk.Frame(top, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)
        txt = tk.Text(frame, wrap='word',
                      font=(getattr(self.winfo_toplevel(), '_tkatomic_ui_font',
                                    FONT_UI), 10),
                      relief='solid', borderwidth=1, padx=8, pady=8)
        sb = ttk.Scrollbar(frame, orient='vertical', command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        txt.insert('1.0', self.content)
        txt.config(state='disabled')
        ttk.Button(frame, text=self.close_text, command=top.destroy).pack(
            side=tk.BOTTOM, anchor='e', pady=(8, 0))
        top.lift()


def ui_colors(widget):
    """取控件所在窗口当前主题的 UI 颜色表。"""
    try:
        theme = widget.winfo_toplevel()._tkatomic_theme
    except (AttributeError, tk.TclError):
        theme = None
    return (theme or {'ui': themeKit.BASE_UI})['ui']


class Tooltip:
    """悬停浮出的短说明：文字不长期占用界面，指针离开或点击即收起。"""

    _current = None

    def __init__(self, widget, text, *, wraplength=360, delay=400):
        self.widget = widget
        self.text = text
        self.wraplength = int(wraplength)
        self.delay = int(delay)
        self._after = None
        self._top = None
        widget.bind('<Enter>', self._schedule, add='+')
        widget.bind('<Leave>', self.hide, add='+')
        widget.bind('<ButtonPress>', self.hide, add='+')
        widget.bind('<Destroy>', self.hide, add='+')

    def get_text(self):
        value = self.text() if callable(self.text) else self.text
        return str(value or '').strip()

    def _schedule(self, _event=None):
        self._cancel()
        if not self.get_text():
            return
        try:
            self._after = self.widget.after(self.delay, self.show)
        except tk.TclError:
            self._after = None

    def _cancel(self):
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def show(self, _event=None):
        self._after = None
        text = self.get_text()
        if not text or not self.widget.winfo_exists():
            return
        Tooltip.dismiss()
        ui = ui_colors(self.widget)
        top = tk.Toplevel(self.widget)
        top.withdraw()
        top.overrideredirect(True)
        box = tk.Frame(top, padx=8, pady=6, background=ui['surface'],
                       highlightthickness=1,
                       highlightbackground=ui['border'],
                       highlightcolor=ui['accent'])
        tk.Label(box, text=text, justify=tk.LEFT, background=ui['surface'],
                 foreground=ui['text'], font=(getattr(
                     self.widget.winfo_toplevel(), '_tkatomic_ui_font',
                     FONT_UI), 10),
                 wraplength=self.wraplength).pack()
        box.pack()
        top.update_idletasks()
        top.geometry('+%d+%d' % self._position(top))
        try:
            top.attributes('-topmost', True)
        except tk.TclError:
            pass
        top.deiconify()
        top.lift()
        self._top = top
        Tooltip._current = self

    def _position(self, top):
        root = self.widget.winfo_toplevel()
        width = top.winfo_reqwidth()
        height = top.winfo_reqheight()
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        x = self.widget.winfo_rootx() + 14
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        if x + width > screen_w:
            x = screen_w - width - 4
        if y + height > screen_h:
            y = self.widget.winfo_rooty() - height - 6
        return max(4, int(x)), max(4, int(y))

    def hide(self, _event=None):
        self._cancel()
        top, self._top = self._top, None
        if top is not None and top.winfo_exists():
            top.destroy()
        if Tooltip._current is self:
            Tooltip._current = None

    def visible(self):
        return (Tooltip._current is self and self._top is not None
                and self._top.winfo_exists() and self._top.winfo_viewable())

    @classmethod
    def dismiss(cls):
        if cls._current is not None:
            cls._current.hide()


def _on_scroll_wheel(event):
    root = event.widget.winfo_toplevel()
    try:
        node = root.winfo_containing(*root.winfo_pointerxy()) or root
    except (KeyError, tk.TclError):
        return None
    while node is not None:
        owner = getattr(node, '_tk_scrollable', None)
        if owner is not None and owner.bar_visible():
            return owner.on_wheel(event)
        node = getattr(node, 'master', None)
    return None


class ScrollableFrame(ttk.Frame):
    """竖向滚动容器：滚动条按内容高度自动显隐，滚轮只作用于指针所在的那一层。

    min_height / max_height 让画布高度跟随内容（夹在两者之间），用于在滚动面板
    里给出紧凑的固定高度区域；不传时画布高度由外层布局决定。
    """

    step = 24

    def __init__(self, master, *, min_height=None, max_height=None, **kwargs):
        super().__init__(master, **kwargs)
        self._min_height = min_height
        self._max_height = max_height
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0,
                                yscrollincrement=self.step)
        self.vsb = ttk.Scrollbar(self, orient=tk.VERTICAL,
                                 command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.vsb.grid(row=0, column=1, sticky='ns')
        self.vsb.grid_remove()
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.frame = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), window=self.frame,
                                                anchor='nw')
        for child in (self, self.canvas, self.frame):
            child._tk_scrollable = self
        self.frame.bind('<Configure>', self._on_configure, add='+')
        self.canvas.bind('<Configure>', self._on_configure, add='+')
        root = self.winfo_toplevel()
        if not getattr(root, '_tk_scrollable_hook', False):
            root.bind_all('<MouseWheel>', _on_scroll_wheel, add='+')
            root._tk_scrollable_hook = True

    def _on_configure(self, _event=None):
        self.canvas.itemconfigure(self.window,
                                  width=max(1, self.canvas.winfo_width()))
        self.sync()

    def _fit_height(self):
        if self._min_height is None and self._max_height is None:
            return
        height = self.frame.winfo_reqheight()
        if self._min_height is not None:
            height = max(height, int(self._min_height))
        if self._max_height is not None:
            height = min(height, int(self._max_height))
        if height and int(self.canvas.cget('height')) != height:
            self.canvas.configure(height=height)

    def sync(self):
        """刷新滚动区域，并按内容高度决定滚动条显隐。"""
        self._fit_height()
        box = self.canvas.bbox('all') or (0, 0, 0, 0)
        self.canvas.configure(scrollregion=box)
        actual = self.canvas.winfo_height()
        view = actual if actual > 1 else max(
            box[3], int(self.canvas.cget('height')))
        needed = box[3] > view
        if needed and not self.bar_visible():
            self.vsb.grid()
        elif not needed and self.bar_visible():
            self.vsb.grid_remove()
            self.canvas.yview_moveto(0)

    def bar_visible(self):
        return bool(self.vsb.winfo_ismapped())

    def on_wheel(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        return 'break'


def linear_cmap(color):
    """黑->指定 RGB 颜色的线性色图。"""
    rgb = tuple(float(channel) for channel in color)
    if max(rgb) > 1.0:
        rgb = tuple(channel / 255.0 for channel in rgb)
    return LinearSegmentedColormap.from_list('solid', [(0, 0, 0), rgb])


def pick_cmap(name, color):
    if name == '灰度':
        return 'gray'
    if name == '伪彩':
        return 'jet'
    return linear_cmap(color)


class PlotFigure(Figure):
    def __init__(self, *args, plot_pane=None, **kwargs):
        self._plot_pane = plot_pane
        super().__init__(*args, **kwargs)

    def draw(self, renderer):
        if self._plot_pane is not None:
            self._plot_pane._apply_plot_options()
        return super().draw(renderer)


class PlotToolbar(NavigationToolbar2Tk):
    def __init__(self, canvas, window):
        super().__init__(canvas, window)
        pane = getattr(canvas.figure, '_plot_pane', None)
        self.grid_button = self._extra_button(
            'grid', 'Toggle grid', pane._toggle_grid if pane else None)
        self.legend_button = self._extra_button(
            'legend', 'Toggle legend', pane._toggle_legend if pane else None)

    def _extra_button(self, kind, tooltip, command):
        size = max(18, self.winfo_pixels('18p'))
        scale = 4
        image = Image.new('RGBA', (size * scale, size * scale),
                          (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        unit = size * scale / 24.0

        def line(points, fill, width=1.4):
            draw.line([(round(x * unit), round(y * unit))
                       for x, y in points], fill=fill,
                      width=max(1, round(width * scale * size / 24.0)))

        if kind == 'grid':
            ink = (80, 80, 80, 255)
            for pos in (6, 12, 18):
                line([(pos, 3), (pos, 21)], ink)
                line([(3, pos), (21, pos)], ink)
        else:
            for y, color in zip((6, 12, 18),
                                ((31, 119, 180, 255),
                                 (255, 127, 14, 255),
                                 (44, 160, 44, 255))):
                draw.rectangle((round(3 * unit), round((y - 1.5) * unit),
                                round(6 * unit), round((y + 1.5) * unit)),
                               fill=color)
                line([(8, y), (21, y)], color)
        icon = ImageTk.PhotoImage(
            image.resize((size, size), Image.Resampling.LANCZOS),
            master=self)
        button = tk.Button(self, image=icon, command=command,
                           relief='flat', overrelief='groove', borderwidth=1)
        button._ntimage = icon
        button.pack(side=tk.LEFT)
        add_tooltip(button, tooltip)
        return button


class PlotPane(ttk.Frame):
    def __init__(self, master, figsize=(7.2, 6.4)):
        super().__init__(master)
        self.grid_visible = None
        self.legend_visible = None
        root = self.winfo_toplevel()
        self.theme = getattr(root, '_tkatomic_theme', themeKit.selected_theme())
        self.fig = PlotFigure(figsize=figsize, dpi=100, layout='constrained',
                              plot_pane=self)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.toolbar = PlotToolbar(self.canvas, self)
        self.toolbar.legend_button.config(relief='sunken')

    @staticmethod
    def _style_text(text, plot):
        text.set_fontfamily(plot_fonts(plot))
        size = text.get_fontsize()
        if isinstance(size, (int, float)) and size > 0:
            if not hasattr(text, '_theme_base_size'):
                text._theme_base_size = size
            text.set_fontsize(text._theme_base_size)

    def _apply_axes_theme(self):
        plot = (self.theme or {'plot': themeKit.BASE_PLOT})['plot']
        self.fig.set_facecolor(plot['surface'])
        suptitle = getattr(self.fig, '_suptitle', None)
        if suptitle is not None:
            self._style_text(suptitle, plot)
        for ax in self.fig.axes:
            ax.set_facecolor(plot['bg'])
            ax.tick_params(colors=plot['muted'])
            for spine in ax.spines.values():
                spine.set_color(plot['edge'])
            for gridline in ax.get_xgridlines() + ax.get_ygridlines():
                gridline.set_color(plot['grid'])
                gridline.set_alpha(plot['grid_alpha'])
            for label in (ax.xaxis.label, ax.yaxis.label, ax.title,
                          ax.xaxis.get_offset_text(), ax.yaxis.get_offset_text()):
                self._style_text(label, plot)
                label.set_color(plot['text'])
            for label in ax.get_xticklabels() + ax.get_yticklabels():
                self._style_text(label, plot)
                label.set_color(plot['muted'])
            for label in ax.texts:
                self._style_text(label, plot)
            for line in ax.lines:
                if not hasattr(line, '_theme_base_linewidth'):
                    line._theme_base_linewidth = line.get_linewidth()
                    line._theme_base_markersize = line.get_markersize()
                line.set_linewidth(line._theme_base_linewidth * plot['line_scale'])
                line.set_markersize(line._theme_base_markersize * plot['marker_scale'])
            for collection in ax.collections:
                if not isinstance(collection, PathCollection):
                    continue
                sizes = collection.get_sizes()
                if sizes is None or len(sizes) == 0:
                    continue
                if not hasattr(collection, '_theme_base_sizes'):
                    collection._theme_base_sizes = sizes.copy()
                collection.set_sizes(collection._theme_base_sizes
                                     * plot['marker_scale'])
            legend = ax.get_legend()
            if legend is not None:
                for text in legend.get_texts():
                    self._style_text(text, plot)
                    text.set_color(plot['text'])

    def _apply_plot_options(self):
        self._apply_axes_theme()
        if self.grid_visible is not None:
            for ax in self.fig.axes:
                ax.grid(self.grid_visible, which='major')
                ax.grid(self.grid_visible, which='minor')
        if self.legend_visible is not None:
            for ax in self.fig.axes:
                legend = ax.get_legend()
                if legend is not None:
                    legend.set_visible(self.legend_visible)

    def _toggle_grid(self):
        self.grid_visible = True if self.grid_visible is None \
            else not self.grid_visible
        self.toolbar.grid_button.config(
            relief='sunken' if self.grid_visible else 'flat')
        self.canvas.draw_idle()

    def _toggle_legend(self):
        self.legend_visible = False if self.legend_visible is None \
            else not self.legend_visible
        self.toolbar.legend_button.config(
            relief='sunken' if self.legend_visible else 'flat')
        self.canvas.draw_idle()


class InfoBox(ttk.LabelFrame):
    def __init__(self, master, title=' 计算输出 ', wrap=272):
        super().__init__(master, text=title, padding=8)
        self.lbl = ttk.Label(self, wraplength=wrap, justify=tk.LEFT,
                             foreground=COLOR_TEXT)
        self.lbl.pack(anchor='w')

    def set(self, text):
        self.lbl.config(text=text)


class CascadingComboBox(ttk.Frame):
    """多级只读下拉树；用户选择触发 on_change(path)，set_path 默认静默。

    levels 为嵌套字典（末层为叶子）；set_levels() 可整体重建，行按深度
    按需创建并只显示活动层级，适合运行期展开的动态层级。labels/widths
    可为列表或按层取值的函数，缺省层不显示标签。auto_expand=False 时
    用户选择仅覆盖到该层，不自动下钻到叶子。
    """

    def __init__(self, master, levels=None, value=None, on_change=None,
                 labels=None, layout='grid', widths=None, auto_expand=True):
        super().__init__(master)
        if layout not in ('grid', 'pack'):
            raise ValueError("layout must be 'grid' or 'pack'")
        self.levels = self._normalise(levels)
        self.on_change = on_change
        self.layout = layout
        self.auto_expand = auto_expand
        self.variables = []
        self.combos = []
        self.rows = []
        self._grid_opts = []
        self._labels = labels
        self._widths = widths
        self._active_depth = 0
        if layout == 'grid':
            self.columnconfigure(1, weight=1)
        self._build_rows(max(1, self._depth(self.levels)))
        self.refresh()
        if value is not None:
            self.set_path(value)

    def _label_at(self, index):
        labels = self._labels
        if callable(labels):
            return labels(index)
        if isinstance(labels, (list, tuple)):
            return labels[index] if index < len(labels) else None
        return None

    def _width_at(self, index):
        widths = self._widths
        if callable(widths):
            return widths(index)
        if isinstance(widths, (list, tuple)):
            return widths[index] if index < len(widths) else None
        return None

    def _build_rows(self, depth):
        while len(self.variables) < depth:
            index = len(self.variables)
            row = ttk.Frame(self)
            self.rows.append(row)
            if self.layout == 'grid':
                opts = dict(row=index, column=0, columnspan=2,
                            sticky='we', pady=2)
                self._grid_opts.append(opts)
                row.grid(**opts)
            else:
                row.pack(fill=tk.X, pady=2)
            label = self._label_at(index)
            if label:
                ttk.Label(row, text=label, width=9,
                          anchor='e').pack(side=tk.LEFT)
            var = tk.StringVar()
            combo = ttk.Combobox(row, textvariable=var, state='readonly',
                                 width=self._width_at(index) or 18)
            combo.pack(side=tk.LEFT, fill=tk.X, expand=True,
                       padx=(4 if label else 0, 0))
            combo.bind('<<ComboboxSelected>>',
                       lambda _e, i=index: self._selected(i))
            self.variables.append(var)
            self.combos.append(combo)

    @classmethod
    def _normalise(cls, levels):
        if isinstance(levels, dict):
            return {str(key): cls._normalise(child)
                    for key, child in levels.items()}
        if levels is None:
            return {}
        if isinstance(levels, str):
            return {levels: {}}
        out = {}
        for item in levels:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                key, child = item
                out[str(key)] = cls._normalise(child)
            else:
                out[str(item)] = {}
        return out

    @classmethod
    def _depth(cls, tree):
        if not tree:
            return 0
        return 1 + max(cls._depth(child) for child in tree.values())

    @classmethod
    def _children(cls, tree, path=()):
        node = tree
        for key in path:
            node = node[key]
        return node

    @classmethod
    def _find_leaf(cls, tree, value, path=()):
        for key, child in tree.items():
            current = path + (key,)
            if key == value:
                return current
            if child:
                found = cls._find_leaf(child, value, current)
                if found is not None:
                    return found
        return None

    @classmethod
    def _default_path(cls, tree, path=()):
        if not tree:
            return path
        key = next(iter(tree))
        return cls._default_path(tree[key], path + (key,))

    @classmethod
    def _validate_path(cls, tree, path):
        node = tree
        for key in path:
            if key not in node:
                raise ValueError(f'无效分类路径：{path!r}')
            node = node[key]
        return tuple(path)

    @property
    def path(self):
        return tuple(var.get() for var in self.variables[:self._active_depth])

    @property
    def depth(self):
        return self._active_depth

    @property
    def value(self):
        return self.path[-1] if self.path else None

    def options(self, path=()):
        if isinstance(path, str):
            found = self._find_leaf(self.levels, path)
            if found is None:
                return []
            path = found[:-1]
        path = tuple(path)
        return list(self._children(self.levels, path))

    def set_levels(self, levels, path=None, silent=True):
        self.levels = self._normalise(levels)
        self._build_rows(max(1, self._depth(self.levels)))
        if path is None:
            path = self._default_path(self.levels)
        try:
            resolved = list(self._validate_path(self.levels, path))
        except ValueError:
            resolved = list(self._default_path(self.levels))
        self._write_path(resolved)
        if not silent and self.on_change is not None:
            self.on_change(self.path)

    def _write_path(self, path):
        path = list(path[:len(self.variables)])
        node = self.levels
        for index, key in enumerate(path):
            choices = list(node)
            self.combos[index]['values'] = choices
            if choices:
                if key not in choices:
                    key = choices[0]
                self.combos[index].current(choices.index(key))
                node = node.get(key, {})
            else:
                self.combos[index].set('')
                node = {}
        self._active_depth = len(path)
        pending = list(node)
        visible = self._active_depth
        if pending and visible < len(self.variables):
            self.combos[visible]['values'] = pending
            self.combos[visible].set('')
            visible += 1
        for index in range(len(self.variables)):
            self.set_level_visible(index, index < visible)

    def refresh(self):
        self.set_path(self._default_path(self.levels))

    def set_path(self, path, silent=True):
        if isinstance(path, str):
            found = self._find_leaf(self.levels, path)
            if found is None:
                raise ValueError(f'无效分类：{path!r}')
            resolved = list(found)
        else:
            resolved = list(path)
            if not resolved:
                resolved = list(self._default_path(self.levels))
            resolved = list(self._validate_path(self.levels, resolved))
        self._write_path(resolved)
        if not silent and self.on_change is not None:
            self.on_change(self.path)

    def state(self):
        return list(self.path)

    def load_state(self, value):
        self.set_path(value)

    def set_level_visible(self, index, visible):
        if index >= len(self.rows):
            return
        if visible:
            if self.layout == 'grid':
                self.rows[index].grid(**self._grid_opts[index])
            else:
                self.rows[index].pack(fill=tk.X, pady=2)
        elif self.layout == 'grid':
            self.rows[index].grid_remove()
        else:
            self.rows[index].pack_forget()

    def set_enabled(self, enabled):
        state = 'readonly' if enabled else 'disabled'
        for combo in self.combos:
            combo.state([state])

    def set_labels(self, labels):
        """替换各层标签；行数不足时重建，保留当前活动路径。"""
        if labels == self._labels:
            return
        self._labels = labels
        path = list(self.path)
        depth = max(1, self._depth(self.levels), self._active_depth)
        self._rebuild_rows(depth)
        if path:
            try:
                self._write_path(path)
                return
            except (KeyError, TypeError, ValueError):
                pass
            self.refresh()
            return
        self._write_path([])

    def _rebuild_rows(self, depth):
        for row in self.rows:
            row.destroy()
        self.variables = []
        self.combos = []
        self.rows = []
        self._grid_opts = []
        self._active_depth = 0
        self._build_rows(depth)

    def _selected(self, index):
        prefix = tuple(self.variables[i].get()
                       for i in range(index + 1))
        if not all(prefix):
            return
        if not self.auto_expand:
            self._write_path(list(prefix))
        else:
            try:
                children = self._children(self.levels, prefix)
            except (KeyError, TypeError):
                children = {}
            self._write_path(list(self._default_path(children, prefix)))
        if self.on_change is not None:
            self.on_change(self.path)


class ParamRow:
    """标签 + ttk.Scale + 数值框；拖动或提交后回调（由页签防抖）。

    set() 只更新显示不触发回调；value() 按 res 量化。
    """

    def __init__(self, parent, label, frm, to, default, res, cmd):
        self.frame = ttk.Frame(parent)
        ttk.Label(self.frame, text=label, width=9, anchor='e').pack(
            side=tk.LEFT)
        self.res, self.cmd = res, cmd
        self.var = tk.DoubleVar(value=default)
        self.scale = ttk.Scale(self.frame, from_=frm, to=to,
                               variable=self.var, orient=tk.HORIZONTAL,
                               command=self._slide)
        self.scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 4))
        self.ent = ttk.Entry(self.frame, width=8)
        self.ent.insert(0, f'{default:g}')
        self.ent.pack(side=tk.LEFT)
        self.ent.bind('<Return>', self._commit)
        self.ent.bind('<FocusOut>', self._commit)
        self.frame.pack(fill=tk.X, pady=1)

    def _slide(self, _v):
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{self.value():g}')
        self.cmd()

    def _commit(self, _e=None):
        try:
            v = float(self.ent.get())
        except ValueError:
            self.ent.delete(0, tk.END)
            self.ent.insert(0, f'{self.value():g}')
            return
        v = min(float(self.scale.cget('to')),
                max(float(self.scale.cget('from')), v))
        changed = abs(v - self.var.get()) > 1e-12
        self.var.set(v)
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')
        if changed:
            self.cmd()

    def value(self):
        return round(self.var.get() / self.res) * self.res

    def set(self, v):
        self.var.set(v)
        self.ent.delete(0, tk.END)
        self.ent.insert(0, f'{v:g}')


class PanelMixin:
    """参数防抖、参数行、下拉框与色条通用面板骨架。"""

    def schedule(self, *_a):
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(150, self._run)

    def _run(self):
        self._after = None
        if hasattr(self, '_apos'):
            self._apos = min(1000, max(0, self._pos()))
        try:
            self.update()
        except Exception as e:
            self.info.set(f'计算错误：{e}')

    def rows(self, parent, specs, cmd=None):
        for widget in parent.winfo_children():
            widget.destroy()
        self.pr = {}
        for key, label, frm, to, default, res in specs:
            value = self._pending.pop(key, default)
            self.pr[key] = ParamRow(parent, label, frm, to, value, res,
                                    cmd or self.schedule)

    def vals(self):
        return {key: row.value() for key, row in self.pr.items()}

    def combo(self, parent, label, values, default, cmd=None):
        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text=label, width=9, anchor='e').pack(side=tk.LEFT)
        combo = ttk.Combobox(row, values=values, state='readonly', width=10)
        combo.set(default)
        combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))
        combo.bind('<<ComboboxSelected>>', cmd or self.schedule)
        return combo

    def drop_colorbar(self):
        if self.cb is not None:
            self.cb.remove()
            self.cb = None

    def add_colorbar(self, im, label='Relative intensity'):
        self.cb = self.pane.fig.colorbar(im, ax=self.ax, fraction=0.046,
                                         pad=0.04)
        self.cb.set_label(label)


class Transport(ttk.LabelFrame):
    """紧凑动画控制：左键正放、右键倒放，含速度与实时进度行。"""

    def __init__(self, master, on_back, on_play, on_fwd, on_reset,
                 prog_from=0, prog_to=1000, speed_to=60, speed_default=25,
                 speed_label='速度(帧/秒):',
                 show_from=True, show_to=True, on_range=None,
                 on_play_reverse=None):
        super().__init__(master, text=' 动画控制 ', padding=8)
        self.on_range = on_range
        row = ttk.Frame(self)
        row.pack(fill=tk.X)
        self.btn_back = ttk.Button(row, text='⏮', width=4, command=on_back)
        self.btn_play = ttk.Button(row, text='▶', width=4, command=on_play)
        self.btn_play.bind('<Button-3>',
                           lambda _event: (on_play_reverse or on_play)())
        self.btn_fwd = ttk.Button(row, text='⏭', width=4, command=on_fwd)
        self.btn_reset = ttk.Button(row, text='↺', width=4, command=on_reset)
        for col, btn in enumerate((self.btn_back, self.btn_play,
                                   self.btn_fwd, self.btn_reset)):
            btn.grid(row=0, column=col, padx=(0, 6))
            btn.configure(style='Emoji.TButton')
        ttk.Style(self).configure('Emoji.TButton',
                                  font=('Segoe UI Symbol', 13),
                                  padding=(4, 2))
        self.speed = tk.IntVar(value=int(speed_default))
        self.spin_speed = ttk.Spinbox(row, from_=0, to=speed_to, width=5,
                                      textvariable=self.speed)
        self.spin_speed.grid(row=0, column=4, padx=(4, 2))
        ttk.Label(row, text='fps').grid(row=0, column=5)
        self.row_prog = ttk.Frame(self)
        self.row_prog.pack(fill=tk.X, pady=(6, 2))
        self.spin_from = self.spin_to = None
        if show_from:
            self.var_from = tk.StringVar(value=f'{prog_from:g}')
            self.spin_from = ttk.Spinbox(
                self.row_prog, from_=-float('inf'), to=float('inf'),
                width=6, textvariable=self.var_from,
                command=self._range_changed)
            self.spin_from.pack(side=tk.LEFT, padx=(0, 4))
            self.spin_from.bind('<Return>', self._range_changed)
            self.spin_from.bind('<FocusOut>', self._range_changed)
        self.prog = ttk.Scale(self.row_prog, from_=prog_from, to=prog_to,
                              orient=tk.HORIZONTAL)
        self.prog.pack(side=tk.LEFT, fill=tk.X, expand=True)
        if show_to:
            self.var_to = tk.StringVar(value=f'{prog_to:g}')
            self.spin_to = ttk.Spinbox(
                self.row_prog, from_=-float('inf'), to=float('inf'),
                width=6, textvariable=self.var_to,
                command=self._range_changed)
            self.spin_to.pack(side=tk.LEFT, padx=(4, 0))
            self.spin_to.bind('<Return>', self._range_changed)
            self.spin_to.bind('<FocusOut>', self._range_changed)

    def _sync_spins(self):
        if self.spin_from is not None:
            self.var_from.set(f'{float(self.prog.cget("from")):g}')
        if self.spin_to is not None:
            self.var_to.set(f'{float(self.prog.cget("to")):g}')

    def set_range(self, lo=None, hi=None):
        """静默改进度条范围并夹取当前值（不触发 on_range）。"""
        if lo is None:
            lo = float(self.prog.cget('from'))
        if hi is None:
            hi = float(self.prog.cget('to'))
        self.prog.configure(from_=lo, to=hi)
        v = float(self.prog.get())
        self.prog.set(min(max(v, lo), hi))
        self._sync_spins()

    def _range_changed(self, _event=None):
        try:
            lo = (float(self.var_from.get()) if self.spin_from is not None
                  else float(self.prog.cget('from')))
            hi = (float(self.var_to.get()) if self.spin_to is not None
                  else float(self.prog.cget('to')))
        except (ValueError, tk.TclError):
            self._sync_spins()
            return
        if not lo < hi:
            self._sync_spins()
            return
        self.set_range(lo, hi)
        if self.on_range is not None:
            self.on_range(lo, hi)

    def set_playing(self, playing):
        self.btn_play.config(text='⏸' if playing else '▶')

    def set_progress(self, v):
        self.prog.set(v)

    def set_busy(self, on):
        """计算时锁定控制和进度，保留复位按钮用于中断。"""
        self._set_controls(not on, reset_enabled=True)

    def _set_controls(self, enabled, reset_enabled=None):
        state = '!disabled' if enabled else 'disabled'
        for button in (self.btn_back, self.btn_play, self.btn_fwd):
            button.state([state])
        reset_state = state if reset_enabled is None else \
            ('!disabled' if reset_enabled else 'disabled')
        self.btn_reset.state([reset_state])
        self.prog.state([state])
        self.spin_speed.state([state])
        for spin in (self.spin_from, self.spin_to):
            if spin is not None:
                spin.state([state])

    def enable(self, on):
        self._set_controls(on)


class StepThread:
    """计算/UI 线程分离的步进驱动器。

    step() 在工作线程执行纯计算并返回结果快照（勿触碰 Tk/matplotlib）；
    apply(result) 在 UI 线程执行（更新控件与绘图）。UI 侧 after 泵从队列取
    最新结果（丢弃过期帧），计算再慢界面也不卡顿。interval() 在 UI 线程求值
    （毫秒，可读取速度控件；0 表示计算之间不间隔）。step 返回 None 表示自然
    结束，apply 负责收尾（调用 stop()）。on_busy(bool) 在泵内回调，反映工作
    线程是否正在计算（接 Transport.set_busy）。
    """

    def __init__(self, widget, step, apply, interval, pump_ms=15,
                 on_busy=None, on_error=None):
        self.widget, self.step, self.apply = widget, step, apply
        self.interval, self.pump_ms = interval, pump_ms
        self.on_busy = on_busy
        self.on_error = on_error
        self._q = queue.Queue()
        self._wake = threading.Event()
        self._run = False
        self._busy = False
        self._gen = 0
        self._interval_s = 0.1
        self._pump_id = None
        self._end_pending = False

    def _read_interval(self):
        try:
            return max(float(self.interval()), 0) / 1000.0
        except (tk.TclError, TypeError, ValueError):
            return self._interval_s

    def start(self):
        if self._run:
            return
        self._drain()
        self._end_pending = False
        self._gen += 1
        self._interval_s = self._read_interval()
        self._run = True
        self._wake.clear()
        threading.Thread(target=self._work, args=(self._gen,),
                         daemon=True).start()
        self._pump_id = self.widget.after(self.pump_ms, self._pump)

    def stop(self):
        self._run = False
        self._busy = False
        self._end_pending = False
        self._wake.set()
        if self._pump_id is not None:
            try:
                self.widget.after_cancel(self._pump_id)
            except tk.TclError:
                pass
            self._pump_id = None
        self._drain()
        if self.on_busy is not None:
            self.on_busy(False)

    def _drain(self):
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                return

    def _work(self, gen):
        while self._run and gen == self._gen:
            t0 = time.perf_counter()
            self._busy = True
            try:
                r = self.step()
            except Exception as exc:
                self._q.put((gen, None, exc))
                return
            finally:
                self._busy = False
            self._q.put((gen, r, None))
            if r is None:
                return
            remain = self._interval_s - (time.perf_counter() - t0)
            if remain > 0:
                self._wake.wait(remain)

    def _pump(self):
        self._pump_id = None
        if not self._run:
            return
        if self._end_pending:
            self._end_pending = False
            self.apply(None)
            return
        self._interval_s = self._read_interval()
        got, r, end_seen = False, None, False
        error = None
        while True:
            try:
                gen, item, failure = self._q.get_nowait()
            except queue.Empty:
                break
            if gen == self._gen:
                if failure is not None:
                    error = failure
                elif item is None:
                    end_seen = True
                else:
                    got, r = True, item
        if error is not None:
            self._run = False
            self._busy = False
            self._end_pending = False
            if self.on_busy is not None:
                self.on_busy(False)
            try:
                self.apply(None)
            except Exception:
                traceback.print_exc()
            if self.on_error is not None:
                self.on_error(error)
            else:
                traceback.print_exception(type(error), error, error.__traceback__)
            return
        if got:
            self.apply(r)
            if end_seen:
                self._end_pending = True
        elif end_seen:
            self.apply(None)
            return
        if self.on_busy is not None:
            self.on_busy(self._busy)
        if self._run:
            try:
                self._pump_id = self.widget.after(self.pump_ms, self._pump)
            except tk.TclError:
                self._run = False


def async_call(widget, fn, done, on_error=None):
    """一次性异步计算：工作线程执行 fn()，完成后 UI 线程执行 done(result)。

    工作线程只往队列放结果， Tk 调用全部在 UI 线程（after 轮询）。
    """
    q = queue.Queue()

    def work():
        try:
            q.put((True, fn()))
        except Exception as exc:
            q.put((False, exc))

    def poll():
        try:
            ok, value = q.get_nowait()
        except queue.Empty:
            try:
                widget.after(10, poll)
            except tk.TclError:
                pass
            return
        if ok:
            done(value)
        elif on_error is not None:
            on_error(value)
        else:
            traceback.print_exception(type(value), value, value.__traceback__)

    threading.Thread(target=work, daemon=True).start()
    try:
        widget.after(10, poll)
    except tk.TclError:
        pass


def _widget_self_test():
    """透明窗口里检查滚动条显隐与 Tooltip 生命周期，无显示器时跳过。"""
    try:
        root = tk.Tk()
    except tk.TclError:
        return 0
    root.attributes('-alpha', 0.0)
    root.geometry('260x120+0+0')
    holder = ttk.Frame(root, width=240, height=110)
    holder.pack(fill=tk.BOTH, expand=True)
    outer = ScrollableFrame(holder)
    outer.pack(fill=tk.BOTH, expand=True)
    state = {'rows': []}

    def fill(count):
        for widget in state['rows']:
            widget.destroy()
        state['rows'] = [ttk.Label(outer.frame, text=f'row {index}')
                         for index in range(count)]
        for widget in state['rows']:
            widget.pack(fill=tk.X)
        root.update_idletasks()
        root.update()
        outer.sync()

    checks = []
    fill(3)
    checks.append(('内容不足时自动隐藏滚动条', not outer.bar_visible()))
    fill(40)
    checks.append(('内容超出时自动显示滚动条', outer.bar_visible()))
    outer.canvas.yview_moveto(0)

    class Event:
        delta = -120

    scrolled = outer.on_wheel(Event())
    checks.append(('滚轮向下滚动并拦截事件',
                   scrolled == 'break' and outer.canvas.yview()[0] > 0))
    fill(3)
    checks.append(('回落后滚动条再次隐藏', not outer.bar_visible()))

    target = ttk.Label(root, text='x')
    target.pack()
    root.update_idletasks()
    tip = Tooltip(target, '  参数说明  ')
    checks.append(('Tooltip 文本自动去空白', tip.get_text() == '参数说明'))
    tip.show()
    checks.append(('Tooltip 浮出可见', tip.visible()))
    tip.hide()
    checks.append(('Tooltip 收起销毁', not tip.visible()))
    tip._schedule()
    tip._cancel()
    checks.append(('Tooltip 计时可取消', tip._after is None))
    empty = Tooltip(target, '')
    empty._schedule()
    checks.append(('空说明不排队显示', empty._after is None))
    other = Tooltip(target, '第二条')
    tip._top = None
    Tooltip._current = tip
    other.show()
    checks.append(('同一时刻只有一个 Tooltip',
                   Tooltip._current is other and not tip.visible()))
    Tooltip.dismiss()
    checks.append(('dismiss 收起当前 Tooltip', not other.visible()))
    target.destroy()
    root.destroy()
    for name, ok in checks:
        assert ok, name
    return len(checks)


def _self_test():
    class Widget:
        def __init__(self):
            self.callbacks = []

        def after(self, _ms, callback):
            self.callbacks.append(callback)
            return len(self.callbacks)

        def after_cancel(self, _ident):
            pass

    widget = Widget()
    entered = threading.Event()
    errors = []
    applied = []

    def fail():
        entered.set()
        raise RuntimeError('step failed')

    driver = StepThread(widget, fail, applied.append, lambda: 10,
                        on_error=errors.append)
    driver.start()
    assert entered.wait(1)
    for _ in range(100):
        if not driver._q.empty():
            break
        time.sleep(0.01)
    widget.callbacks.pop(0)()
    assert not driver._run and not driver._busy
    assert len(errors) == 1 and applied == [None]

    invalid = StepThread(widget, lambda: None, lambda _r: None,
                         lambda: tk.TclError('invalid speed'))
    invalid._run = True
    invalid._pump()
    assert invalid._run and widget.callbacks
    invalid.stop()
    widget.callbacks.clear()

    async_errors = []
    async_entered = threading.Event()

    def async_fail():
        async_entered.set()
        raise RuntimeError('async failed')

    async_call(widget, async_fail, lambda _r: None,
               on_error=async_errors.append)
    assert async_entered.wait(1)
    for _ in range(100):
        if widget.callbacks:
            break
        time.sleep(0.01)
    widget.callbacks.pop(0)()
    for _ in range(100):
        if async_errors:
            break
        time.sleep(0.01)
    assert len(async_errors) == 1 and not widget.callbacks
    print(f'UIKIT_SELFTEST_OK {_widget_self_test()}')
    return 3


if __name__ == '__main__':
    _self_test()
