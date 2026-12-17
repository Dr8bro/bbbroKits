# -*- coding: utf-8 -*-
"""差分进化、实数遗传算法与混合蛙跳算法的有界 NumPy 实现。"""

import numpy as np


def run_de(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    recorder.record(positions, values,
                    f'初始化 {population} 个个体；初始最优 f={recorder.best_value:.6g}')

    for iteration in range(1, ctx.max_iter + 1):
        factor = float(rng.uniform(0.5, 0.95))
        crossover = 0.9
        trials = positions.copy()
        trial_values = np.empty(population)
        for index in range(population):
            choices = rng.choice(population - 1, size=3, replace=False)
            r1, r2, r3 = [int(j + (j >= index)) for j in choices]
            mutant = positions[r1] + factor * (positions[r2] - positions[r3])
            mutant = np.clip(mutant, lo, hi)
            mask = rng.random(dim) < crossover
            mask[int(rng.integers(dim))] = True
            candidate = np.where(mask, mutant, positions[index])
            trials[index] = candidate
            trial_values[index] = recorder.counted(candidate)
        accepted = trial_values < values
        positions[accepted] = trials[accepted]
        values[accepted] = trial_values[accepted]
        recorder.record(positions, values,
                        f'DE rand/1/bin：F={factor:.3f}，CR={crossover:.1f}，'
                        f'{int(np.count_nonzero(accepted))}/{population} 个替换')

    return recorder.finish(
        f'DE 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_ga(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    elite_count = min(2, population)
    recorder.record(positions, values,
                    f'实数 GA 初始化 {population} 个个体；保留 {elite_count} 个精英')

    for iteration in range(1, ctx.max_iter + 1):
        offspring_count = population - elite_count
        competitors = rng.integers(0, population,
                                   size=(offspring_count, 2, 3))
        winner_slots = np.argmin(values[competitors], axis=2)
        rows = np.arange(offspring_count)[:, None]
        parent_slots = np.arange(2)[None, :]
        parents = competitors[rows, parent_slots, winner_slots]
        alpha = rng.random((offspring_count, 1))
        children = ((1.0 - alpha) * positions[parents[:, 0]]
                    + alpha * positions[parents[:, 1]])
        crossed = rng.random(offspring_count) < 0.9
        children[~crossed] = positions[parents[~crossed, 0]]
        mutation_rate = 1.0 / dim
        mutation_mask = rng.random(children.shape) < mutation_rate
        progress = (iteration - 1) / max(1, ctx.max_iter - 1)
        sigma = span * (0.02 + 0.18 * (1.0 - progress))
        children += mutation_mask * rng.normal(size=children.shape) * sigma
        children = np.clip(children, lo, hi)
        child_values = np.array([recorder.counted(x) for x in children])
        elites = np.argsort(values, kind='stable')[:elite_count]
        positions = np.vstack((positions[elites], children))
        values = np.concatenate((values[elites], child_values))
        recorder.record(positions, values,
                        f'GA：锦标赛选择、算术交叉率 0.9，高斯变异 '
                        f'σ={sigma:.4g}，精英数 {elite_count}')

    return recorder.finish(
        f'GA 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_sfla(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    group_count = min(6, population)
    groups = np.array_split(np.argsort(values, kind='stable'), group_count)
    recorder.record(positions, values,
                    f'蛙跳初始化 {population} 只青蛙；确定性划分为 {group_count} 个族群')

    for iteration in range(1, ctx.max_iter + 1):
        groups = np.array_split(np.argsort(values, kind='stable'), group_count)
        global_best = recorder.best_position.copy()
        local_jumps = 0
        global_jumps = 0
        random_jumps = 0
        for group in groups:
            local_best = group[int(np.argmin(values[group]))]
            worst = group[int(np.argmax(values[group]))]
            old_value = values[worst]
            candidate = (positions[worst]
                         + rng.random() * (positions[local_best] - positions[worst]))
            candidate = np.clip(candidate, lo, hi)
            candidate_value = recorder.counted(candidate)
            if candidate_value < old_value:
                positions[worst] = candidate
                values[worst] = candidate_value
                local_jumps += 1
                continue
            candidate = (positions[worst]
                         + rng.random() * (global_best - positions[worst]))
            candidate = np.clip(candidate, lo, hi)
            candidate_value = recorder.counted(candidate)
            if candidate_value < old_value:
                positions[worst] = candidate
                values[worst] = candidate_value
                global_jumps += 1
                continue
            positions[worst] = rng.uniform(lo, hi, size=dim)
            values[worst] = recorder.counted(positions[worst])
            random_jumps += 1
        recorder.record(positions, values,
                        f'混合蛙跳：局部最优跳 {local_jumps}，全局最优跳 '
                        f'{global_jumps}，随机重置 {random_jumps}')

    return recorder.finish(
        f'混合蛙跳完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')
