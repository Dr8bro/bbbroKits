# -*- coding: utf-8 -*-
"""模拟退火与雷电附着传播优化的有界 NumPy 实现。"""

import math

import numpy as np


def run_sa(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    rng = ctx.rng
    recorder = ctx.recorder
    current = rng.uniform(lo, hi, size=spec.dim)
    current_value = recorder.counted(current)
    recorder.record(current[None, :], [current_value],
                    f'模拟退火初始化；T₀={span * span:.6g}')
    temperature0 = max(span * span, 1e-6)
    temperature_end = temperature0 * 1e-5

    for iteration in range(1, ctx.max_iter + 1):
        ratio = (iteration - 1) / max(1, ctx.max_iter - 1)
        temperature = temperature0 * (temperature_end / temperature0) ** ratio
        sigma = span * (0.03 + 0.47 * math.sqrt(temperature / temperature0))
        candidate = np.clip(current + rng.normal(0.0, sigma, spec.dim), lo, hi)
        candidate_value = recorder.counted(candidate)
        delta = candidate_value - current_value
        if delta <= 0.0:
            accepted = True
        else:
            exponent = min(delta / temperature, 745.0)
            accepted = rng.random() < math.exp(-exponent)
        if accepted:
            current, current_value = candidate, candidate_value
        recorder.record(current[None, :], [current_value],
                        f'SA：T={temperature:.4g}，Δf={delta:.4g}，'
                        f'{"接受" if accepted else "拒绝"}候选点')

    return recorder.finish(
        f'SA 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_lapo(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    dim = spec.dim
    population = ctx.population
    branches = 3
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    recorder.record(positions, values,
                    f'雷电传播初始化 {population} 个通道；每个通道生成 {branches} 个分支')

    for iteration in range(1, ctx.max_iter + 1):
        leader = recorder.best_position.copy()
        progress = (iteration - 1) / max(1, ctx.max_iter - 1)
        tip_factor = 0.5 * (1.0 - progress) + 0.05
        to_leader = leader[None, None, :] - positions[:, None, :]
        noise = rng.normal(size=(population, branches, dim))
        candidates = np.empty((population, branches, dim), dtype=float)
        attachment = rng.uniform(0.15, 1.0, size=(population, branches, 1))
        candidates[:, 0] = (positions
                            + attachment[:, 0, 0, None] * to_leader[:, 0]
                            + 0.25 * tip_factor * span * noise[:, 0])
        candidates[:, 1] = (positions
                            + tip_factor * to_leader[:, 0]
                            + 0.5 * tip_factor * span * noise[:, 1])
        candidates[:, 2] = (leader[None, :]
                            + tip_factor * span * noise[:, 2])
        candidates = np.clip(candidates, lo, hi)
        candidate_values = np.array([
            recorder.counted(point) for point in candidates.reshape(-1, dim)
        ]).reshape(population, branches)
        pool_positions = np.concatenate((positions, candidates.reshape(-1, dim)))
        pool_values = np.concatenate((values, candidate_values.ravel()))
        retained = np.argsort(pool_values, kind='stable')[:population]
        positions = pool_positions[retained].copy()
        values = pool_values[retained].copy()
        retained_children = int(np.count_nonzero(retained >= population))
        recorder.record(positions, values,
                        f'雷电附着/传播：尖端因子 {tip_factor:.3f}，'
                        f'{retained_children}/{population} 个分支进入下一代')

    return recorder.finish(
        f'雷电传播完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')
