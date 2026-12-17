# -*- coding: utf-8 -*-
"""ImgTest 的 SciPy 图像与矩阵算法 provider。"""
import pathlib
import sys

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / 'utils' / 'kits'))
import funcKit as fk
from numpyImgTest import available_images, gray

SCRIPT_INFO = {'label': 'SciPy 图像算法'}
MAIN = {
    '平滑与滤波': ['平滑滤波', '梯度与边缘'],
    '几何变换': ['缩放旋转'],
    '形态学': ['二值形态学', '距离与标注'],
}
SUB = {
    '平滑滤波': ['gaussian_filter', 'median_filter', 'uniform_filter',
                 'gaussian_laplace'],
    '梯度与边缘': ['sobel', 'laplace', 'prewitt'],
    '缩放旋转': ['rotate', 'zoom'],
    '二值形态学': ['binary_dilation', 'binary_erosion', 'binary_opening',
                   'binary_closing', 'fill_holes'],
    '距离与标注': ['distance_transform_edt', 'label', 'center_of_mass'],
}


def _binary(image, threshold):
    return gray(image) > float(threshold)


def gaussian_filter(image, sigma):
    return ndimage.gaussian_filter(gray(image).astype(float), sigma)


def median_filter(image, size):
    return ndimage.median_filter(gray(image), size)


def uniform_filter(image, size):
    return ndimage.uniform_filter(gray(image).astype(float), size)


def gaussian_laplace(image, sigma):
    return ndimage.gaussian_laplace(gray(image).astype(float), sigma)


def sobel(image, axis):
    return ndimage.sobel(gray(image).astype(float), axis)


def laplace(image):
    return ndimage.laplace(gray(image).astype(float))


def prewitt(image, axis):
    return ndimage.prewitt(gray(image).astype(float), axis)


def rotate(image, angle, reshape, order):
    return ndimage.rotate(gray(image), angle, reshape=bool(reshape),
                          order=int(order))


def zoom(image, zoom):
    return ndimage.zoom(gray(image), zoom, order=1)


def binary_dilation(image, threshold, iterations):
    return ndimage.binary_dilation(_binary(image, threshold),
                                   iterations=int(iterations))


def binary_erosion(image, threshold, iterations):
    return ndimage.binary_erosion(_binary(image, threshold),
                                  iterations=int(iterations))


def binary_opening(image, threshold, iterations):
    return ndimage.binary_opening(_binary(image, threshold),
                                  iterations=int(iterations))


def binary_closing(image, threshold, iterations):
    return ndimage.binary_closing(_binary(image, threshold),
                                  iterations=int(iterations))


def fill_holes(image, threshold):
    return ndimage.binary_fill_holes(_binary(image, threshold))


def distance_transform_edt(image, threshold):
    return ndimage.distance_transform_edt(_binary(image, threshold))


def label(image, threshold):
    return ndimage.label(_binary(image, threshold))[0]


def center_of_mass(image, threshold):
    return ndimage.center_of_mass(_binary(image, threshold))


_DOTTED = {key: f'imgScipy.{key}' for keys in SUB.values() for key in keys}


def _inp():
    return fk.InputSpec('image', fk.IN2, 'image', 0, (0.0, 255.0),
                        (16, 16), 'imgs/lenaGray256.tif')


def _par(key, ptype=fk.P_FLOAT, rng=(0.0, 255.0), default=0.0,
         choices=None):
    return fk.ParamSpec(key, ptype, rng, default, choices, key)


def spec(key):
    image = _inp()
    args = [fk.ArgMap('image', 'in', 'image', None, 'pos')]
    inputs = {'image': image}
    params = {}
    if key in ('gaussian_filter', 'gaussian_laplace'):
        params = {'sigma': _par('sigma', rng=(0.1, 8.0), default=1.5)}
    elif key in ('median_filter', 'uniform_filter'):
        params = {'size': _par('size', fk.P_INT, (1, 15), 3)}
    elif key in ('sobel', 'prewitt'):
        params = {'axis': _par('axis', fk.P_INT, (-1, 1), -1)}
    elif key == 'rotate':
        params = {
            'angle': _par('angle', rng=(-180.0, 180.0), default=30.0),
            'reshape': _par('reshape', fk.P_BOOL, None, True, [True, False]),
            'order': _par('order', fk.P_INT, (0, 5), 1),
        }
    elif key == 'zoom':
        params = {'zoom': _par('zoom', rng=(0.1, 3.0), default=0.75)}
    elif key == 'fill_holes':
        params = {'threshold': _par('threshold', default=127.0)}
    elif key in ('binary_dilation', 'binary_erosion', 'binary_opening',
                 'binary_closing'):
        params = {'threshold': _par('threshold', default=127.0),
                  'iterations': _par('iterations', fk.P_INT, (1, 8), 1)}
    elif key in ('distance_transform_edt', 'label', 'center_of_mass'):
        params = {'threshold': _par('threshold', default=127.0)}
    for name, param in params.items():
        args.append(fk.ArgMap(name, 'param', name, param.default, 'pos'))
    labels = ['labels', 'count'] if key == 'label' else []
    return fk.FuncSpec(key, 'SciPy', next(sub for sub, keys in SUB.items()
                                        if key in keys), _DOTTED[key], args,
                       inputs, params, {'kind': 'image', 'labels': labels},
                       'image', f'SciPy ndimage 图像算法：{key}', True)


def resolve_fn(key):
    return getattr(sys.modules[__name__], _DOTTED[key].split('.')[-1])


def catalog():
    return [(main, [(sub, SUB[sub]) for sub in subs]) for main, subs in MAIN.items()]


def _self_test():
    ok = 0
    for key in (key for _, pairs in catalog() for _, keys in pairs for key in keys):
        sp = spec(key)
        values = {name: param.default for name, param in sp.params.items()}
        plan = fk.compose_plan(list(sp.params), {}, values)
        frame = fk.compute_frame(sp, resolve_fn(key), {}, plan, {}, {}, 0.0,
                                 show_inputs=False)
        assert frame['error'] is None, (key, frame['error'])
        ok += 1
    print(f'SCIPY_IMGTEST_OK {ok}')
    return ok


if __name__ == '__main__':
    _self_test()
