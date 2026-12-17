# -*- coding: utf-8 -*-
"""粒子群、鸡群、人工蜂群与世界杯优化的有界 NumPy 实现。"""

import numpy as np


def run_pso(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder

    positions = rng.uniform(lo, hi, size=(population, dim))
    velocities = rng.uniform(-0.1 * span, 0.1 * span, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    personal_best = positions.copy()
    personal_values = values.copy()
    global_index = int(np.argmin(values))
    recorder.record(positions, values,
                    f'初始化 {population} 个粒子；初始最优 f={recorder.best_value:.6g}')

    for iteration in range(1, ctx.max_iter + 1):
        inertia = 0.9 - 0.5 * (iteration - 1) / max(1, ctx.max_iter - 1)
        r1, r2 = rng.random((2, population, dim))
        velocities = (inertia * velocities
                      + 1.5 * r1 * (personal_best - positions)
                      + 1.5 * r2 * (positions[global_index] - positions))
        velocities = np.clip(velocities, -span, span)
        positions = np.clip(positions + velocities, lo, hi)
        old_values = values.copy()
        values = np.array([recorder.counted(x) for x in positions])
        improved = values < personal_values
        personal_best[improved] = positions[improved]
        personal_values[improved] = values[improved]
        global_index = int(np.argmin(personal_values))
        accepted = int(np.count_nonzero(values < old_values))
        recorder.record(positions, values,
                        f'PSO：惯性 ω={inertia:.3f}，{accepted}/{population} 个粒子改善')

    return recorder.finish(
        f'PSO 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_cso(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])

    def role_assignment():
        order = np.argsort(values, kind='stable')
        rooster_count = max(1, population // 5)
        hen_count = max(1, min(population - rooster_count - 1,
                               (3 * population) // 5))
        chick_count = population - rooster_count - hen_count
        roosters = order[:rooster_count]
        hens = order[rooster_count:rooster_count + hen_count]
        chicks = order[rooster_count + hen_count:]
        rooster_slots = (np.arange(hen_count) * rooster_count) // hen_count
        hen_slots = (np.arange(chick_count) * hen_count) // chick_count
        return (roosters, hens, chicks, rooster_slots, hen_slots,
                roosters[rooster_slots], hens[hen_slots])

    roosters, hens, chicks, rooster_slots, hen_slots, hen_rooster, chick_hen = \
        role_assignment()
    recorder.record(positions, values,
                    f'鸡群初始化：{len(roosters)} 只公鸡、{len(hens)} 只母鸡、'
                    f'{len(chicks)} 只小鸡')

    for iteration in range(1, ctx.max_iter + 1):
        old_values = values.copy()
        candidates = positions.copy()
        best = float(np.min(old_values))
        worst = float(np.max(old_values))
        fitness_ratio = np.clip((old_values[roosters] - best)
                                / max(worst - best, 1e-12), 0.0, 1.0)
        sigma = span * (0.05 + 0.45 * fitness_ratio)
        candidates[roosters] += (rng.normal(size=(len(roosters), dim))
                                 * sigma[:, None])

        adults = np.concatenate((roosters, hens))
        other_local = rng.integers(0, len(adults), size=len(hens))
        other_local = np.where(other_local == rooster_slots,
                               (other_local + 1) % len(adults), other_local)
        r1 = rng.random((len(hens), 1))
        r2 = rng.random((len(hens), 1))
        candidates[hens] += (r1 * (positions[hen_rooster] - positions[hens])
                             + r2 * (positions[adults[other_local]]
                                     - positions[hens]))
        r3 = rng.random((len(chicks), 1))
        candidates[chicks] += r3 * (positions[chick_hen] - positions[chicks])

        candidates = np.clip(candidates, lo, hi)
        candidate_values = np.array([recorder.counted(x) for x in candidates])
        improved = candidate_values < values
        positions[improved] = candidates[improved]
        values[improved] = candidate_values[improved]
        reassigned = iteration % 5 == 0
        if reassigned:
            (roosters, hens, chicks, rooster_slots, hen_slots,
             hen_rooster, chick_hen) = role_assignment()
        recorder.record(positions, values,
                        f'鸡群搜索：{int(np.count_nonzero(improved))}/{population} '
                        f'个位置改善；{"按适应度重组角色" if reassigned else "维持层级角色"}')

    return recorder.finish(
        f'鸡群搜索完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_abc(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    trials = np.zeros(population, dtype=int)
    limit = max(5, (population * dim) // 2)
    recorder.record(positions, values,
                    f'ABC 初始化 {population} 个蜜源；放弃阈值 limit={limit}')

    def neighbor_candidate(index):
        candidate = positions[index].copy()
        axis = int(rng.integers(dim))
        other_axis = ((axis + int(rng.integers(1, dim))) % dim
                      if dim > 1 else axis)
        partner = int(rng.integers(population - 1))
        if partner >= index:
            partner += 1
        candidate[axis] += rng.uniform(-1.0, 1.0) * (
            positions[index, axis] - positions[partner, axis])
        return np.clip(candidate, lo, hi)

    def try_source(index):
        candidate = neighbor_candidate(index)
        candidate_value = recorder.counted(candidate)
        improved = candidate_value < values[index]
        if improved:
            positions[index] = candidate
            values[index] = candidate_value
            trials[index] = 0
        else:
            trials[index] += 1
        scouted = False
        if trials[index] > limit:
            positions[index] = rng.uniform(lo, hi, size=dim)
            values[index] = recorder.counted(positions[index])
            trials[index] = 0
            scouted = True
        return improved, scouted

    for iteration in range(1, ctx.max_iter + 1):
        employed_improved = 0
        scouts = 0
        for index in range(population):
            improved, scouted = try_source(index)
            employed_improved += int(improved)
            scouts += int(scouted)

        losses = np.maximum(values - float(np.min(values)), 0.0)
        qualities = 1.0 / (1.0 + losses)
        probabilities = qualities / float(np.sum(qualities))
        onlooker_improved = 0
        for _ in range(population):
            index = int(rng.choice(population, p=probabilities))
            improved, scouted = try_source(index)
            onlooker_improved += int(improved)
            scouts += int(scouted)

        recorder.record(positions, values,
                        f'ABC：采蜜蜂改善 {employed_improved}，观察蜂改善 '
                        f'{onlooker_improved}，侦察蜂换源 {scouts} 次')

    return recorder.finish(
        f'ABC 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')


def run_wco(ctx):
    spec = ctx.spec
    lo, hi = spec.bounds
    span = hi - lo
    dim = spec.dim
    population = ctx.population
    rng = ctx.rng
    recorder = ctx.recorder
    positions = rng.uniform(lo, hi, size=(population, dim))
    values = np.array([recorder.counted(x) for x in positions])
    continent_count = min(4, population)
    country_count = min(3 * continent_count, population)
    continents = np.arange(population) * continent_count // population
    countries = np.arange(population) * country_count // population
    recorder.record(positions, values,
                    f'WCO 初始化：{population} 支球队、{country_count} 个国家、'
                    f'{continent_count} 个大洲')

    for iteration in range(1, ctx.max_iter + 1):
        continent_best = np.empty(continent_count, dtype=int)
        for continent in range(continent_count):
            members = np.flatnonzero(continents == continent)
            continent_best[continent] = members[int(np.argmin(values[members]))]
        ranking = np.argsort(values[continent_best], kind='stable')
        ranks = np.empty(continent_count, dtype=int)
        ranks[ranking] = np.arange(continent_count)
        country_best = np.empty(country_count, dtype=int)
        for country in range(country_count):
            members = np.flatnonzero(countries == country)
            country_best[country] = members[int(np.argmin(values[members]))]
        global_best = recorder.best_position.copy()
        progress = (iteration - 1) / max(1, ctx.max_iter - 1)

        candidates = np.empty((population, 4, dim), dtype=float)
        country_targets = positions[country_best[countries]]
        candidates[:, 0] = (positions
                            + rng.uniform(0.2, 1.0, size=(population, 1))
                            * (country_targets - positions))
        elite_centers = positions[continent_best[continents]]
        elite_scale = span * (0.01 + 0.2 * (ranks[continents] + 1)
                              / continent_count) * (1.0 - progress)
        candidates[:, 1] = (elite_centers
                            + rng.normal(size=(population, dim))
                            * elite_scale[:, None])
        candidates[:, 2] = (positions
                            + rng.uniform(0.1, 0.9, size=(population, 1))
                            * (global_best[None, :] - positions))
        candidates[:, 3] = rng.uniform(lo, hi, size=(population, dim))
        candidates = np.clip(candidates, lo, hi)
        candidate_values = np.array([
            recorder.counted(point) for point in candidates.reshape(-1, dim)
        ]).reshape(population, 4)
        choices = np.argmin(candidate_values, axis=1)
        rows = np.arange(population)
        chosen_values = candidate_values[rows, choices]
        improved = chosen_values < values
        positions[improved] = candidates[rows[improved], choices[improved]]
        values[improved] = chosen_values[improved]
        order_text = ' > '.join(f'C{int(index) + 1}' for index in ranking)
        recorder.record(positions, values,
                        f'WCO：大洲排名 {order_text}；精英区、国家、全局与随机候选'
                        f'改善 {int(np.count_nonzero(improved))}/{population}')

    return recorder.finish(
        f'WCO 完成：{recorder.evaluations} 次评估，最优 f={recorder.best_value:.6g}')
