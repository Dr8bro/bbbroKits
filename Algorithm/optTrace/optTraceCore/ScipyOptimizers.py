# -*- coding: utf-8 -*-
"""SciPy 有界局部优化器的运行与轨迹记录适配。"""

import warnings

import numpy as np


_METHODS = {
    'lbfgsb': 'L-BFGS-B',
    'powell': 'Powell',
    'nelder-mead': 'Nelder-Mead',
    'cobyqa': 'COBYQA',
    'cobyla': 'COBYLA',
    'slsqp': 'SLSQP',
    'trust-constr': 'Trust-constr',
}


def run_scipy(ctx):
    """运行 ``ctx.key`` 指定的 SciPy 优化器，并返回记录器的结果。"""
    try:
        method = _METHODS[ctx.key]
    except KeyError as exc:
        raise ValueError(f'未知 SciPy 优化器：{ctx.key}') from exc

    try:
        from scipy.optimize import minimize
    except ImportError as exc:
        raise RuntimeError('未安装 SciPy；无法运行 SciPy 优化器') from exc

    spec = ctx.spec
    recorder = ctx.recorder
    dim = int(spec.dim)
    lo, hi = spec.bounds
    lower = np.broadcast_to(np.asarray(lo, dtype=float), (dim,)).copy()
    upper = np.broadcast_to(np.asarray(hi, dtype=float), (dim,)).copy()
    bounds = list(zip(lower.tolist(), upper.tolist()))

    def bounded(x):
        point = np.asarray(x, dtype=float).reshape(dim)
        return np.clip(point, lower, upper)

    def objective(x):
        return float(recorder.counted(bounded(x)))

    x0 = bounded(ctx.rng.uniform(lower, upper, size=dim))
    initial_value = objective(x0)
    best_recorded_value = initial_value
    recorder.record(
        x0[None, :], [initial_value],
        f'SciPy {method}：初始化，随机种子 {ctx.seed}',
    )

    callback_iteration = 0
    last_callback_point = None

    def callback(xk, *args, **kwargs):
        nonlocal callback_iteration, last_callback_point, best_recorded_value
        point = bounded(xk)
        value = recorder.observe(
            point, float(np.asarray(spec.evaluate(point), dtype=float).reshape(-1)[0]))
        callback_iteration += 1
        last_callback_point = point.copy()
        if value < best_recorded_value:
            best_recorded_value = value
        recorder.record(
            point[None, :], [value],
            f'SciPy {method}：第 {callback_iteration} 次迭代回调',
        )

    def minimize_with_optional_callback(use_callback):
        with warnings.catch_warnings():
            if method == 'Trust-constr':
                # 约束投影在边界处偶发的奇异 Jacobian 会由 SciPy 自动改用 SVD。
                warnings.filterwarnings(
                    'ignore',
                    message=(
                        r'Singular Jacobian matrix\. Using (?:dense )?SVD '
                        r'decomposition to perform the factorizations\.'
                    ),
                    category=UserWarning,
                )
            return minimize(
                objective,
                x0,
                method=method,
                bounds=bounds,
                callback=callback if use_callback else None,
                options={'maxiter': int(ctx.max_iter)},
            )

    try:
        result = minimize_with_optional_callback(True)
    except (TypeError, ValueError) as exc:
        # 旧版 SciPy 的 COBYQA 等求解器不接受 callback 参数。
        if 'callback' not in str(exc).lower():
            raise
        result = minimize_with_optional_callback(False)

    final_point = bounded(result.x)
    duplicate_callback = (
        last_callback_point is not None
        and np.array_equal(final_point, last_callback_point)
    )
    if not duplicate_callback:
        final_value = objective(final_point)
        if final_value < best_recorded_value:
            best_recorded_value = final_value
            recorder.record(
                final_point[None, :], [final_value],
                f'SciPy {method}：最终解改善，f={final_value:.6g}',
            )

    return recorder.finish(
        f'SciPy {method} 结束：{result.message}',
        converged=bool(result.success),
    )
