# -*- coding: utf-8 -*-
"""ImgTest 的 NumPy 矩阵与图像算法 provider。"""
import pathlib
import sys
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / 'utils' / 'kits'))
import funcKit as fk
from resourceKit import resource_path

SCRIPT_INFO = {'label': 'NumPy 图像算法'}
KNOWN_IMAGES = (
    'imgs/cameraman.tif', 'imgs/house.tif', 'imgs/lena256.tif',
    'imgs/lena512.tif', 'imgs/lenaGray256.tif', 'imgs/lenaGray512.tif',
    'imgs/mandrill.tif', 'imgs/mandrillGray.tif', 'imgs/earth.png',
)


def available_images():
    found = set(KNOWN_IMAGES)
    root = pathlib.Path(__file__).resolve().parents[3] / 'utils' / 'resources'
    if root.is_dir():
        for path in root.rglob('*'):
            if path.is_file() and path.suffix.lower() in {
                    '.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tif', '.tiff'}:
                found.add(path.relative_to(root).as_posix())
    return sorted(found)


def gray(image):
    arr = np.asarray(image)
    if arr.ndim == 3:
        return np.dot(arr[..., :3], [0.299, 0.587, 0.114]).astype(arr.dtype)
    return arr


def abs_image(image):
    return np.abs(gray(image).astype(float))


def sqrt_image(image):
    return np.sqrt(abs_image(image))


def log_image(image):
    return np.log1p(abs_image(image))


def fft_magnitude(image):
    return np.abs(np.fft.fftshift(np.fft.fft2(gray(image))))


def fft_image(image):
    return np.fft.fftshift(np.fft.fft2(gray(image)))


def low_pass(image, cutoff):
    arr = gray(image).astype(float)
    rows, cols = arr.shape
    yy = np.fft.fftfreq(rows)[:, None]
    xx = np.fft.fftfreq(cols)[None, :]
    radius = np.sqrt(xx * xx + yy * yy)
    weight = np.exp(-0.5 * (radius / max(float(cutoff), 1e-6)) ** 2)
    return np.abs(np.fft.ifft2(np.fft.fft2(arr) * weight))


def high_pass(image, cutoff):
    arr = gray(image).astype(float)
    return np.clip(arr - low_pass(arr, cutoff) + 127.5, 0, 255)


def sobel_image(image):
    arr = gray(image).astype(float)
    gx = (np.roll(arr, -1, 1) - np.roll(arr, 1, 1))
    gy = (np.roll(arr, -1, 0) - np.roll(arr, 1, 0))
    return np.hypot(gx, gy)


def box_blur(image):
    arr = gray(image).astype(float)
    padded = np.pad(arr, 1, mode='edge')
    return sum(padded[y:y + arr.shape[0], x:x + arr.shape[1]]
               for y in range(3) for x in range(3)) / 9.0


def median_image(image):
    arr = gray(image)
    padded = np.pad(arr, 1, mode='edge')
    windows = np.lib.stride_tricks.sliding_window_view(padded, (3, 3))
    return np.median(windows, axis=(-2, -1))


def resize_image(image, rows, cols):
    arr = gray(image)
    iy = np.linspace(0, arr.shape[0] - 1, int(rows)).astype(int)
    ix = np.linspace(0, arr.shape[1] - 1, int(cols)).astype(int)
    return arr[np.ix_(iy, ix)]


def rgb_gray(image):
    return gray(image)


def channel(image, index):
    arr = np.asarray(image)
    return arr if arr.ndim == 2 else arr[..., int(index) % arr.shape[-1]]


def pad_image(image, width):
    return np.pad(gray(image), int(width), mode='edge')


MAIN = {
    '逐元素运算': ['基础变换', '颜色通道'],
    '空间滤波': ['平滑', '边缘'],
    '频域变换': ['傅里叶分析', '频率滤波'],
    '矩阵与几何': ['形状与方向', '矩阵运算'],
}
SUB = {
    '基础变换': ['absolute', 'square', 'sqrt_abs', 'log1p_abs', 'clip',
                 'mean_axis', 'std_axis'],
    '颜色通道': ['rgb_to_gray', 'channel'],
    '平滑': ['box_blur', 'median_3x3', 'resize_nearest', 'pad_edge'],
    '边缘': ['sobel_magnitude'],
    '傅里叶分析': ['fft_magnitude', 'fft_complex'],
    '频率滤波': ['gaussian_lowpass', 'gaussian_highpass'],
    '形状与方向': ['transpose', 'rot90', 'flip_left_right'],
    '矩阵运算': ['matrix_norm', 'matrix_rank'],
}


def _inp():
    return fk.InputSpec('image', fk.IN2, 'image', 0, (0.0, 255.0),
                        (16, 16), 'imgs/lenaGray256.tif')


def _par(key, ptype=fk.P_FLOAT, rng=(0.0, 255.0), default=0.0,
         choices=None):
    return fk.ParamSpec(key, ptype, rng, default, choices, key)


_DOTTED = {
    'absolute': 'imgNumpy.abs_image', 'square': 'np.square',
    'sqrt_abs': 'imgNumpy.sqrt_image', 'log1p_abs': 'imgNumpy.log_image',
    'clip': 'np.clip', 'mean_axis': 'np.mean', 'std_axis': 'np.std',
    'rgb_to_gray': 'imgNumpy.rgb_gray', 'channel': 'imgNumpy.channel',
    'box_blur': 'imgNumpy.box_blur', 'median_3x3': 'imgNumpy.median_image',
    'resize_nearest': 'imgNumpy.resize_image', 'pad_edge': 'imgNumpy.pad_image',
    'sobel_magnitude': 'imgNumpy.sobel_image',
    'fft_magnitude': 'imgNumpy.fft_magnitude',
    'fft_complex': 'imgNumpy.fft_image',
    'gaussian_lowpass': 'imgNumpy.low_pass',
    'gaussian_highpass': 'imgNumpy.high_pass',
    'transpose': 'np.transpose', 'rot90': 'np.rot90',
    'flip_left_right': 'np.fliplr', 'matrix_norm': 'np.linalg.norm',
    'matrix_rank': 'np.linalg.matrix_rank',
}


def spec(key):
    image = _inp()
    args = [fk.ArgMap('image', 'in', 'image', None, 'pos')]
    inputs = {'image': image}
    params = {}
    if key == 'clip':
        params = {'min': _par('min', default=20.0),
                  'max': _par('max', default=220.0)}
    elif key in ('mean_axis', 'std_axis'):
        params = {'axis': _par('axis', fk.P_INT, (-1, 1), 0, [-1, 0, 1])}
    elif key == 'resize_nearest':
        params = {'rows': _par('rows', fk.P_INT, (1, 1024), 128),
                  'cols': _par('cols', fk.P_INT, (1, 1024), 128)}
    elif key == 'pad_edge':
        params = {'width': _par('width', fk.P_INT, (0, 64), 8)}
    elif key == 'gaussian_lowpass':
        params = {'cutoff': _par('cutoff', rng=(0.001, 0.5), default=0.08)}
    elif key == 'gaussian_highpass':
        params = {'cutoff': _par('cutoff', rng=(0.001, 0.5), default=0.03)}
    elif key == 'rot90':
        params = {'k': _par('k', fk.P_INT, (0, 3), 1)}
    elif key == 'channel':
        params = {'index': _par('index', fk.P_INT, (0, 3), 0)}
    for name, param in params.items():
        args.append(fk.ArgMap(name, 'param', name, param.default, 'pos'))
    dotted = _DOTTED[key]
    labels = ['magnitude'] if key == 'fft_magnitude' else []
    return fk.FuncSpec(key, 'NumPy', next(sub for sub, keys in SUB.items()
                                        if key in keys), dotted, args,
                       inputs, params, {'kind': 'image', 'labels': labels},
                       'image', f'NumPy 图像算法：{key}', True)


def resolve_fn(key):
    obj = SimpleNamespace(np=np, imgNumpy=sys.modules[__name__])
    for part in _DOTTED[key].split('.'):
        obj = getattr(obj, part)
    return obj


def catalog():
    return [(main, [(sub, SUB[sub]) for sub in subs]) for main, subs in MAIN.items()]


def _self_test():
    from PIL import Image
    ok = 0
    for source in available_images():
        path = resource_path(*source.split('/', 1))
        if not path.is_file():
            continue
        with Image.open(path) as image:
            image.verify()
        ok += 1
    for key in (key for _, pairs in catalog() for _, keys in pairs for key in keys):
        sp = spec(key)
        values = {name: param.default for name, param in sp.params.items()}
        plan = fk.compose_plan(list(sp.params), {}, values)
        frame = fk.compute_frame(sp, resolve_fn(key), {}, plan, {}, {}, 0.0,
                                 show_inputs=False)
        assert frame['error'] is None, (key, frame['error'])
        ok += 1
    print(f'NUMPY_IMGTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
