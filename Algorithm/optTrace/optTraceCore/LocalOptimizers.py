# -*- coding: utf-8 -*-
"""以全局最好点为中心的有界黄金分割坐标下降。"""

import math

import numpy as np


def _golden_coordinate(recorder, center, axis, lo, hi):
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    a, b = float(lo), float(hi)
    c, d = b - ratio * (b - a), a + ratio * (b - a)

    def point_at(coordinate):
        point = center.copy()
        point[axis] = coordinate
        return point, recorder.counted(point)

    xc, fc = point_at(c)
    xd, fd = point_at(d)
    tolerance = max((b - a) * 1e-9, 1e-12)
    while b - a > tolerance:
        if fc <= fd:
            b, d, fd = d, c, fc
            c = b - ratio * (b - a)
            xc, fc = point_at(c)
        else:
            a, c, fc = c, d, fd
            d = a + ratio * (b - a)
            xd, fd = point_at(d)
    if fc <= fd:
        return xc, fc
    return xd, fd


def run_coordinate(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    recorder = ctx.recorder
    current = ctx.rng.uniform(lo, hi, size=spec.dim)
    value = recorder.counted(current)
    recorder.record(current[None, :], [value],
                    '坐标下降初始化；每次迭代优化一个坐标')

    for iteration in range(1, ctx.max_iter + 1):
        axis = (iteration - 1) % spec.dim
        center = recorder.best_position.copy()
        point, value = _golden_coordinate(recorder, center, axis, lo, hi)
        current = point
        recorder.record(current[None, :], [value],
                        f'坐标下降：优化 x{axis + 1}，累计已调用 '
                        f'{recorder.evaluations} 次目标评估')

    return recorder.finish(
        f'坐标下降完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')
