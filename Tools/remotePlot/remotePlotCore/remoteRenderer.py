# -*- coding: utf-8 -*-
"""remotePlot 纯渲染后端：Matplotlib 与可选 pyvista，均输出 PNG。"""
import base64
import functools
import importlib.util
import io
import math
import threading
from dataclasses import replace

import numpy as np

from remoteProtocol import infer_scheme


class RenderError(ValueError):
    pass


def _plot_theme(theme):
    return theme or {
        'font': 'Times New Roman', 'font_zh': 'SimSun',
        'surface': '#ffffff', 'bg': '#fbfcfe', 'text': '#243447',
        'muted': '#5f6b7a', 'edge': '#6b7785', 'grid': '#d7dee8',
        'curve': '#1f77b4', 'line_scale': 1.0, 'marker_scale': 1.0,
        'grid_alpha': 0.55,
    }


def _array(value, name='数据'):
    try:
        result = np.asarray(value, dtype=float)
    except (TypeError, ValueError) as exc:
        raise RenderError(f'{name}包含非数值内容') from exc
    if result.size == 0:
        raise RenderError(f'{name}为空')
    if not np.isfinite(result).all():
        raise RenderError(f'{name}包含 NaN 或 Inf')
    return result


def _xy(data):
    y = _array(data.get('y'), 'y').reshape(-1)
    x = _array(data.get('x'), 'x').reshape(-1) if data.get('x') is not None \
        else np.arange(len(y), dtype=float)
    size = min(len(x), len(y))
    if size == 0:
        raise RenderError('x/y 没有可绘制的公共数据点')
    return x[:size], y[:size]


def _series(data):
    items = data.get('series')
    if not isinstance(items, list) or not items:
        raise RenderError('series 必须是非空数组')
    result = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise RenderError(f'series[{index}] 必须是对象')
        x, y = _xy(item)
        result.append((str(item.get('name', f'曲线 {index + 1}')), x, y))
    return result


def _field(data):
    z = _array(data.get('z'), 'z')
    if z.ndim == 1:
        z = z.reshape(1, -1)
    if z.ndim != 2:
        raise RenderError('image/heatmap 的 z 必须是一维或二维数组')
    return z


def _surface(data):
    z = _array(data.get('z'), 'z')
    if z.ndim != 2:
        raise RenderError('surface 的 z 必须是二维数组')
    rows, cols = z.shape
    x = _array(data['x'], 'x').reshape(-1) if data.get('x') is not None \
        else np.arange(cols, dtype=float)
    y = _array(data['y'], 'y').reshape(-1) if data.get('y') is not None \
        else np.arange(rows, dtype=float)
    if len(x) != cols or len(y) != rows:
        raise RenderError('surface 的 x/y 长度必须与 z 的列/行数一致')
    return np.meshgrid(x, y), z


def _mesh(data):
    vertices = _array(data.get('vertices'), 'vertices')
    if vertices.ndim != 2 or vertices.shape[1] != 3:
        raise RenderError('mesh.vertices 必须是 N×3 数组')
    raw_faces = data.get('faces')
    if raw_faces is None:
        if vertices.shape[0] == 3:
            faces = np.asarray([[0, 1, 2]], dtype=int)
        else:
            raise RenderError('mesh 需要 faces；仅三个顶点时可省略')
    else:
        try:
            faces = np.asarray(raw_faces, dtype=int)
        except (TypeError, ValueError) as exc:
            raise RenderError('mesh.faces 包含非整数内容') from exc
        if faces.ndim == 1:
            if faces.size % 3:
                raise RenderError('mesh.faces 展开形式必须按每三个索引一个三角面')
            faces = faces.reshape(-1, 3)
        if faces.ndim != 2 or faces.shape[1] not in (3, 4):
            raise RenderError('mesh.faces 必须是三角面或四边面数组')
    if faces.size and (faces.min() < 0 or faces.max() >= len(vertices)):
        raise RenderError('mesh.faces 的索引超出 vertices 范围')
    return vertices, faces


def _extent(data, shape):
    bounds = []
    for name, size in zip(('x', 'y'), shape):
        values = data.get(name)
        if values is None:
            bounds.extend((-0.5, size - 0.5))
            continue
        values = _array(values, name).reshape(-1)
        if len(values) == size and size > 1:
            bounds.extend((float(values[0]), float(values[-1])))
        elif len(values) >= 2:
            bounds.extend((float(values[0]), float(values[1])))
        elif len(values) == 1:
            bounds.extend((float(values[0] - 0.5), float(values[0] + 0.5)))
        else:
            bounds.extend((-0.5, size - 0.5))
    return bounds


def _x_values(snapshot):
    data, scheme = snapshot.data, snapshot.scheme
    if scheme in ('line', 'scatter'):
        return _xy(data)[0]
    if scheme == 'multi_line':
        return np.concatenate([x for _, x, _ in _series(data)])
    if scheme == 'bar':
        return _array(data.get('x'), 'x').reshape(-1) if data.get('x') is not None \
            else np.arange(len(_array(data.get('values'), 'values').reshape(-1)),
                           dtype=float)
    return np.asarray([])


def _apply_range(ax, snapshot, is_3d=False):
    settings = snapshot.settings
    mode = settings.get('range_mode', 'auto')
    if mode == 'fixed':
        xlim = (float(settings['xmin']), float(settings['xmax']))
        ylim = (float(settings['ymin']), float(settings['ymax']))
        if xlim[0] < xlim[1]:
            ax.set_xlim(*xlim)
        if ylim[0] < ylim[1]:
            ax.set_ylim(*ylim)
        if is_3d and float(settings['zmin']) < float(settings['zmax']):
            ax.set_zlim(float(settings['zmin']), float(settings['zmax']))
    elif mode == 'sliding':
        values = _x_values(snapshot)
        if values.size:
            span = max(1e-9, float(settings.get('slide_span', 10.0)))
            ax.set_xlim(float(values[-1]) - span, float(values[-1]))


def _set_axes_font(ax, theme):
    fonts = [theme['font']]
    if theme.get('font_zh') and theme['font_zh'] not in fonts:
        fonts.append(theme['font_zh'])
    labels = [ax.title, ax.xaxis.label, ax.yaxis.label,
              ax.xaxis.get_offset_text(), ax.yaxis.get_offset_text()]
    if is_3d_axis(ax):
        labels.append(ax.zaxis.label)
        labels.append(ax.zaxis.get_offset_text())
    labels.extend(ax.get_xticklabels())
    labels.extend(ax.get_yticklabels())
    if is_3d_axis(ax):
        labels.extend(ax.get_zticklabels())
    legend = ax.get_legend()
    if legend is not None:
        labels.extend(legend.get_texts())
    for label in labels:
        label.set_fontfamily(fonts)


def _style_axes(ax, snapshot, theme):
    from matplotlib.ticker import MaxNLocator

    settings = snapshot.settings
    ax.set_facecolor(theme['bg'])
    ax.grid(bool(settings.get('grid', True)), alpha=theme['grid_alpha'],
            color=theme['grid'])
    ax.tick_params(colors=theme['muted'])
    for spine in ax.spines.values():
        spine.set_color(theme['edge'])
    title = settings.get('title') or (
        f'{snapshot.client_id} · {snapshot.data_id} · {snapshot.window_id}')
    ax.set_title(title, color=theme['text'])
    ax.xaxis.label.set_color(theme['text'])
    ax.yaxis.label.set_color(theme['text'])
    if is_3d_axis(ax):
        ax.zaxis.label.set_color(theme['text'])
    if data_label(snapshot, 'xlabel'):
        ax.set_xlabel(str(snapshot.data['xlabel']))
    if data_label(snapshot, 'ylabel'):
        ax.set_ylabel(str(snapshot.data['ylabel']))
    if snapshot.scheme != 'bar':
        ax.xaxis.set_major_locator(MaxNLocator(nbins=4))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
        if is_3d_axis(ax):
            ax.zaxis.set_major_locator(MaxNLocator(nbins=4))
    _set_axes_font(ax, theme)


def is_3d_axis(ax):
    return getattr(ax, 'name', '') == '3d'


def data_label(snapshot, key):
    return snapshot.data.get(key, '')


def _draw_axes(ax, snapshot, theme, fig, scheme=None, data=None, settings=None):
    local = replace(snapshot, scheme=scheme or snapshot.scheme,
                    data=snapshot.data if data is None else data,
                    settings=snapshot.settings if settings is None else settings)
    scheme, data, settings = local.scheme, local.data, local.settings
    color = str(settings.get('color', theme['curve']))
    width = max(0.1, float(settings.get('line_width', 1.5)))
    marker = max(0.1, float(settings.get('marker_size', 4.0)))
    if scheme in ('line', 'scatter'):
        x, y = _xy(data)
        if scheme == 'line':
            ax.plot(x, y, color=color, linewidth=width,
                    marker='o' if len(y) <= 80 else None,
                    markersize=marker * 0.45)
        else:
            ax.scatter(x, y, color=color, s=marker ** 2, alpha=0.85)
    elif scheme == 'multi_line':
        for name, x, y in _series(data):
            ax.plot(x, y, linewidth=width, marker='o' if len(y) <= 60 else None,
                    markersize=marker * 0.4, label=name)
        if settings.get('legend', True):
            ax.legend()
    elif scheme == 'bar':
        values = _array(data.get('values'), 'values').reshape(-1)
        labels = data.get('labels')
        if labels is None:
            labels = [str(index) for index in range(len(values))]
        if len(labels) != len(values):
            raise RenderError('bar.labels 与 values 长度必须一致')
        ax.bar(range(len(values)), values, color=color, width=0.72)
        ax.set_xticks(range(len(values)))
        ax.set_xticklabels([str(item) for item in labels], rotation=30,
                           ha='right')
    elif scheme in ('image', 'heatmap'):
        z = _field(data)
        image = ax.imshow(z, origin='lower', aspect='auto',
                          extent=_extent(data, z.shape),
                          cmap=str(settings.get('colormap', 'viridis')))
        if scheme == 'heatmap':
            colorbar = fig.colorbar(image, ax=ax, shrink=0.86)
            colorbar.ax.tick_params(colors=theme['muted'])
            _set_axes_font(colorbar.ax, theme)
    elif scheme == 'surface':
        (x, y), z = _surface(data)
        stride = max(1, int(math.ceil(math.sqrt(z.size / 120000))))
        ax.plot_surface(x[::stride, ::stride], y[::stride, ::stride],
                        z[::stride, ::stride], cmap=str(settings.get('colormap',
                                                                     'viridis')),
                        linewidth=0, antialiased=True)
        ax.set_xlabel(str(data.get('xlabel') or 'X'))
        ax.set_ylabel(str(data.get('ylabel') or 'Y'))
        ax.set_zlabel(str(data.get('zlabel') or 'Z'))
        ax.view_init(elev=28, azim=-58)
    elif scheme == 'mesh':
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection

        vertices, faces = _mesh(data)
        polygons = vertices[faces]
        collection = Poly3DCollection(
            polygons, facecolors=color, edgecolors=theme['edge'],
            linewidths=width * 0.55, alpha=0.88)
        ax.add_collection3d(collection)
        ax.auto_scale_xyz(vertices[:, 0], vertices[:, 1], vertices[:, 2])
        ax.set_xlabel('X')
        ax.set_ylabel('Y')
        ax.set_zlabel('Z')
        ax.view_init(elev=28, azim=-58)
    else:
        raise RenderError(f'未知绘图方案：{scheme}')
    _style_axes(ax, local, theme)
    if settings.get('legend', True) and scheme != 'multi_line':
        legend = ax.get_legend()
        if legend is not None:
            legend.set_visible(False)
    is_3d = scheme in ('surface', 'mesh')
    if settings.get('equal_aspect', False) and not is_3d and scheme not in ('image',
                                                                          'heatmap'):
        ax.set_aspect('equal', adjustable='datalim')
    _apply_range(ax, local, is_3d)


# Matplotlib artists must remain on the worker thread that created them.
_FAST_PLOT_CACHE = threading.local()


def _fast_style(snapshot, theme):
    items = snapshot.data.get('series') if snapshot.scheme == 'multi_line' else None
    names = ()
    if isinstance(items, list):
        names = tuple(
            str(item.get('name', f'曲线 {index + 1}'))
            for index, item in enumerate(items) if isinstance(item, dict))
    marker_mode = False
    if snapshot.scheme == 'line':
        marker_mode = len(_xy(snapshot.data)[1]) <= 80
    return (
        snapshot.scheme, tuple(sorted(snapshot.settings.items())),
        str(snapshot.data.get('xlabel', '')), str(snapshot.data.get('ylabel', '')),
        tuple(sorted(theme.items())), names, marker_mode,
    )


def _fast_cache():
    cache = getattr(_FAST_PLOT_CACHE, 'plots', None)
    if cache is None:
        cache = {}
        _FAST_PLOT_CACHE.plots = cache
    return cache


def _figure_png(fig, canvas=None):
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    buffer = io.BytesIO()
    (canvas or FigureCanvasAgg(fig)).print_png(
        buffer, pil_kwargs={'compress_level': 1})
    return buffer.getvalue()


def _fast_matplotlib(snapshot, theme):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    if snapshot.scheme not in ('line', 'scatter', 'multi_line'):
        return None
    cache = _fast_cache()
    style = _fast_style(snapshot, theme)
    entry = cache.get(snapshot.key)
    if entry is not None and entry[0] == style:
        _, fig, ax, canvas, artists = entry
    else:
        if entry is not None:
            cache.pop(snapshot.key, None)
        fig = Figure(figsize=(10.4, 6.7), dpi=100, facecolor=theme['surface'])
        ax = fig.add_subplot(111, facecolor=theme['bg'])
        _draw_axes(ax, snapshot, theme, fig)
        fig.subplots_adjust(left=0.09, right=0.97, bottom=0.12, top=0.90)
        canvas = FigureCanvasAgg(fig)
        if snapshot.scheme == 'multi_line':
            artists = tuple(ax.lines)
        else:
            artists = (ax.lines[0] if snapshot.scheme == 'line' else ax.collections[0],)
        cache[snapshot.key] = (style, fig, ax, canvas, artists)
        while len(cache) > 8:
            cache.pop(next(iter(cache)))
    if snapshot.scheme in ('line', 'scatter'):
        x, y = _xy(snapshot.data)
        if snapshot.scheme == 'line':
            artists[0].set_data(x, y)
        else:
            artists[0].set_offsets(np.column_stack((x, y)))
    else:
        for artist, (_, x, y) in zip(artists, _series(snapshot.data)):
            artist.set_data(x, y)
    ax.relim()
    ax.autoscale_view()
    _apply_range(ax, snapshot)
    return _figure_png(fig, canvas)


def render_matplotlib(snapshot, theme):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    theme = _plot_theme(theme)
    if snapshot.scheme != 'subplots':
        fast_png = _fast_matplotlib(snapshot, theme)
        if fast_png is not None:
            return fast_png, 'matplotlib'
    _fast_cache().pop(snapshot.key, None)
    fig = Figure(figsize=(10.4, 6.7), dpi=100, facecolor=theme['surface'])
    settings = snapshot.settings
    if snapshot.scheme == 'subplots':
        plots = snapshot.data.get('plots')
        if not isinstance(plots, list) or not plots:
            raise RenderError('subplots.plots 必须是非空数组')
        rows = int(snapshot.data.get('rows', math.ceil(math.sqrt(len(plots)))))
        cols = int(snapshot.data.get('cols', math.ceil(len(plots) / rows)))
        for index, item in enumerate(plots):
            scheme = str(item.get('scheme') or infer_scheme(item['data']))
            ax = fig.add_subplot(rows, cols, index + 1,
                                 projection='3d' if scheme in ('surface', 'mesh') else None,
                                 facecolor=theme['bg'])
            item_settings = dict(settings,
                                 title=str(item.get('title') or f'子图 {index + 1}'))
            item_settings.update(item.get('settings') or {})
            _draw_axes(ax, snapshot, theme, fig, scheme, item['data'], item_settings)
        title = settings.get('title') or (
            f'{snapshot.client_id} · {snapshot.data_id} · {snapshot.window_id}')
        suptitle = fig.suptitle(title, color=theme['text'])
        suptitle.set_fontfamily([theme['font'], theme['font_zh']])
        fig.subplots_adjust(left=0.07, right=0.97, bottom=0.08, top=0.90,
                            wspace=0.28, hspace=0.34)
    else:
        is_3d = snapshot.scheme in ('surface', 'mesh')
        ax = fig.add_subplot(111, projection='3d' if is_3d else None,
                             facecolor=theme['bg'])
        _draw_axes(ax, snapshot, theme, fig)
        fig.subplots_adjust(left=0.09, right=0.97, bottom=0.12, top=0.90)
    buffer = io.BytesIO()
    FigureCanvasAgg(fig).print_png(buffer, pil_kwargs={'compress_level': 1})
    return buffer.getvalue(), 'matplotlib'


@functools.lru_cache(maxsize=1)
def _pyvista_module():
    import pyvista as pv
    return pv


def _pyvista_available():
    try:
        if importlib.util.find_spec('pyvista') is None:
            return False
        _pyvista_module()
        return True
    except Exception:
        return False


def render_pyvista(snapshot, theme):
    theme = _plot_theme(theme)
    pv = _pyvista_module()
    from PIL import Image

    data = snapshot.data
    plotter = pv.Plotter(off_screen=True, window_size=(1040, 670),
                         background=theme['bg'])
    try:
        if snapshot.scheme == 'surface':
            (x, y), z = _surface(data)
            grid = pv.StructuredGrid(*np.meshgrid(x, y, indexing='xy'), z)
            plotter.add_mesh(grid, scalars=z.reshape(-1),
                             cmap=str(snapshot.settings.get('colormap', 'viridis')),
                             show_scalar_bar=True)
        elif snapshot.scheme == 'mesh':
            vertices, faces = _mesh(data)
            flattened = []
            for face in faces:
                flattened.append(len(face))
                flattened.extend(face.tolist())
            mesh = pv.PolyData(vertices, np.asarray(flattened, dtype=np.int64))
            plotter.add_mesh(mesh, color=str(snapshot.settings.get('color',
                                                                   theme['curve'])),
                             show_edges=True,
                             edge_color=theme['edge'],
                             line_width=max(0.1, float(snapshot.settings.get(
                                 'line_width', 1.5))))
        else:
            raise RenderError('pyvista 后端仅支持 surface/mesh；二维方案请使用 Matplotlib')
        camera = snapshot.settings.get('camera', 'iso')
        if camera == 'xy':
            plotter.view_xy()
        elif camera == 'xz':
            plotter.view_xz()
        elif camera == 'yz':
            plotter.view_yz()
        else:
            plotter.view_isometric()
        title = snapshot.settings.get('title') or (
            f'{snapshot.client_id} · {snapshot.data_id} · {snapshot.window_id}')
        plotter.add_text(title, position='upper_left', color=theme['text'],
                         font_size=14)
        plotter.render()
        image = np.asarray(plotter.screenshot(return_img=True))
        if image.ndim != 3 or image.shape[2] < 3:
            raise RenderError('pyvista 返回了无效图像')
        buffer = io.BytesIO()
        Image.fromarray(image[:, :, :3]).save(buffer, format='PNG')
        return buffer.getvalue(), 'pyvista'
    finally:
        plotter.close()


def render_png(snapshot, backend='auto', theme=None):
    backend = str(backend or 'auto')
    if backend == 'pyvista' or (backend == 'auto' and
                                snapshot.scheme in ('surface', 'mesh') and
                                _pyvista_available()):
        try:
            return render_pyvista(snapshot, theme)
        except Exception:
            if backend == 'pyvista':
                raise
    return render_matplotlib(snapshot, theme)


def image_data(png):
    return base64.b64encode(png).decode('ascii')


def backend_status():
    available = _pyvista_available()
    return {'matplotlib': True, 'pyvista': available,
            'message': 'pyvista 可用' if available else
            '未检测到 pyvista；三维方案将使用 Matplotlib 后备'}
