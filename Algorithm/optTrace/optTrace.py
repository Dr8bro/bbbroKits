# -*- coding: utf-8 -*-
"""optTrace — 分类优化算法框架与逐帧演示核心。

目标函数、注册表、评估计数和帧快照由本模块统一管理；具体算法按类别放在
``optTraceCore`` 的独立模块中。视图只负责配置、播放和常驻 Matplotlib artist。
SciPy 仅在显式检测或运行相应算法时懒加载。
"""
from dataclasses import dataclass, replace
from functools import lru_cache
import math
import pathlib
import sys

import numpy as np

_ALGORITHM_DIR = pathlib.Path(__file__).resolve().parent / 'optTraceCore'
if str(_ALGORITHM_DIR) not in sys.path:
    sys.path.insert(0, str(_ALGORITHM_DIR))

from LocalOptimizers import run_coordinate
from ScipyOptimizers import run_scipy
from StochasticOptimizers import run_lapo, run_sa
from SwarmOptimizers import run_abc, run_cso, run_pso, run_wco
from EvolutionOptimizers import run_de, run_ga, run_sfla

TOOL_INFO = {
    'desc': '分类优化算法动态演示：群体/进化/随机/局部/SciPy 与目标轨迹',
    'features': ['7 个准确目标函数预设', '17 种算法按五类注册，SciPy 可选',
                 'GA / DE / PSO / 鸡群 / 蜂群 / 世界杯 / 蛙跳 / 闪电',
                 '2D 曲面、等高线及高维坐标投影', '可复现随机种子与完整评估计数'],
    'requires': ['numpy'],
    'optional': ['scipy'],
}

MAX_DIM = 32
MAX_ITERATIONS = 5000
MAX_POPULATION = 256
MAX_TRAJECTORY = 300


@dataclass(frozen=True)
class ObjectiveSpec:
    key: str
    name: str
    formula: str
    dim: int
    bounds: tuple
    optimum: np.ndarray
    description: str
    min_dim: int = 1
    max_dim: int = MAX_DIM

    def evaluate(self, x):
        """计算一个点或一批点的目标值；最后一维为决策变量维数。"""
        return evaluate(self, x)


@dataclass(frozen=True)
class AlgorithmSpec:
    key: str
    name: str
    category: str
    kind: str
    optional: bool
    description: str


@dataclass(frozen=True)
class CategorySpec:
    key: str
    name: str
    description: str


CATEGORIES = (
    CategorySpec('swarm', '群体智能', '多个个体通过分工、信息共享或竞争搜索。'),
    CategorySpec('evolutionary', '进化计算', '选择、交叉、变异与群体保留。'),
    CategorySpec('stochastic', '随机搜索', '接受准则或随机分支驱动搜索。'),
    CategorySpec('local', '局部优化', '沿坐标方向进行确定性有界细化。'),
    CategorySpec('scipy', 'SciPy 非线性', 'SciPy 约束优化器，按需加载。'),
)
CATEGORY_BY_KEY = {c.key: c for c in CATEGORIES}


@dataclass(frozen=True)
class Frame:
    algorithm: str
    objective: str
    iteration: int
    evaluations: int
    positions: np.ndarray          # (population, dim)
    values: np.ndarray             # (population,)
    best_position: np.ndarray      # (dim,)
    best_value: float
    trajectory: np.ndarray         # (<= MAX_TRAJECTORY, dim)，历史最好点
    operation: str
    total_iterations: int
    converged: bool = False


@dataclass(frozen=True)
class Run:
    objective: ObjectiveSpec
    algorithm: str
    seed: int
    max_iter: int
    population: int
    frames: tuple
    trajectory_limit: int = MAX_TRAJECTORY


ALGORITHMS = (
    AlgorithmSpec('pso', 'PSO 粒子群', 'swarm', 'population', False,
                  '全局最优粒子引导，惯性权重由 0.9 线性降至 0.4。'),
    AlgorithmSpec('cso', 'CSO 鸡群', 'swarm', 'population', False,
                  '公鸡/母鸡/小鸡分工搜索，定期按适应度重排角色。'),
    AlgorithmSpec('abc', 'ABC 人工蜂群', 'swarm', 'population', False,
                  '雇佣蜂开发、跟随蜂概率选择、侦察蜂替换停滞蜜源。'),
    AlgorithmSpec('wco', 'WCO 世界杯', 'swarm', 'population', False,
                  '队—国家—洲层级竞赛，精英区域开发与随机探索并存。'),
    AlgorithmSpec('de', 'DE 差分进化', 'evolutionary', 'population', False,
                  'rand/1/bin 变异、二项交叉和贪心选择。'),
    AlgorithmSpec('ga', 'GA 遗传算法', 'evolutionary', 'population', False,
                  '实数锦标赛选择、精英保留、算术交叉与高斯变异。'),
    AlgorithmSpec('sfla', 'SFLA 混合蛙跃', 'evolutionary', 'population', False,
                  '分组蛙群依次向局部最优、全局最优和随机位置跃迁。'),
    AlgorithmSpec('sa', 'SA 模拟退火', 'stochastic', 'single', False,
                  '几何降温与 Metropolis 接受准则。'),
    AlgorithmSpec('lapo', 'LAPO 闪电附着', 'stochastic', 'population', False,
                  '分支传播与尖端放电，逐代截断为固定规模种群。'),
    AlgorithmSpec('coordinate', 'CD 坐标下降', 'local', 'single', False,
                  '逐坐标有界黄金分割搜索。'),
    AlgorithmSpec('lbfgsb', 'SciPy L-BFGS-B', 'scipy', 'minimize', True,
                  '有界拟牛顿法；目标包装器提供真实函数评估计数。'),
    AlgorithmSpec('powell', 'SciPy Powell', 'scipy', 'minimize', True,
                  '有界方向集方法；记录 callback 迭代点。'),
    AlgorithmSpec('nelder-mead', 'SciPy Nelder-Mead', 'scipy', 'minimize', True,
                  '有界单纯形法；记录 callback 迭代点。'),
    AlgorithmSpec('cobyqa', 'SciPy COBYQA', 'scipy', 'minimize', True,
                  '较新的有界导数-free 二次逼近优化器。'),
    AlgorithmSpec('cobyla', 'SciPy COBYLA', 'scipy', 'minimize', True,
                  '有界线性逼近优化器，适合小规模约束问题。'),
    AlgorithmSpec('slsqp', 'SciPy SLSQP', 'scipy', 'minimize', True,
                  '序列二次规划，数值梯度求解有界非线性问题。'),
    AlgorithmSpec('trust-constr', 'SciPy Trust-constr', 'scipy', 'minimize', True,
                  '信赖域约束优化器，适合一般光滑非线性目标。'),
)
ALGORITHM_BY_KEY = {a.key: a for a in ALGORITHMS}


def _objective(key, dim=2, bounds=None):
    if key == 'sphere':
        return ObjectiveSpec(key, '球函数 Sphere', 'Σ xᵢ²', dim,
                             (-5.0, 5.0), np.zeros(dim),
                             '凸单峰函数，适合验证收敛速度、边界和随机复现。')
    if key == 'rosenbrock':
        return ObjectiveSpec(key, 'Rosenbrock 山谷',
                             'Σ[100(xᵢ₊₁−xᵢ²)²+(1−xᵢ)²]', dim,
                             (-2.0, 2.0), np.ones(dim),
                             '狭长弯曲山谷，检验局部方法与种群方法的差异。', 2)
    if key == 'rastrigin':
        return ObjectiveSpec(key, 'Rastrigin 多峰', '10d+Σ(xᵢ²−10cos2πxᵢ)', dim,
                             (-5.12, 5.12), np.zeros(dim),
                             '大量局部极小，适合观察早熟收敛与全局搜索。')
    if key == 'ackley':
        return ObjectiveSpec(key, 'Ackley 多峰',
                             '−20e^(−0.2√(mean x²))−e^(mean cos2πx)+e+20', dim,
                             (-5.0, 5.0), np.zeros(dim),
                             '中心深阱叠加周期振荡，全局最优值为 0。')
    if key == 'himmelblau':
        return ObjectiveSpec(key, 'Himmelblau 多峰（2D）',
                             '(x²+y−11)²+(x+y²−7)²', 2,
                             (-5.0, 5.0), np.array([3.0, 2.0]),
                             '四个等值全局极小；推荐点为 (3, 2)。', 2, 2)
    if key == 'sphere3d':
        return ObjectiveSpec(key, '三维球函数 Sphere 3D', 'x²+y²+z²', 3,
                             (-5.0, 5.0), np.zeros(3),
                             '三维球面目标，默认使用前两坐标投影并显示完整三维读数。', 3, 3)
    if key == 'ellipsoid3d':
        return ObjectiveSpec(key, '三维病态椭球 Ellipsoid 3D',
                             'x²+100y²+10000z²', 3,
                             (-5.0, 5.0), np.zeros(3),
                             '条件数 10000，展示不同坐标方向的收敛难度。', 3, 3)
    raise ValueError(f'未知目标函数：{key}')


OBJECTIVES = {key: _objective(key) for key in (
    'sphere', 'rosenbrock', 'rastrigin', 'ackley', 'himmelblau',
    'sphere3d', 'ellipsoid3d')}


def _as_int(value, label, minimum, maximum):
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f'{label}必须是整数')
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label}必须是整数') from exc
    if not math.isfinite(number) or number != int(number):
        raise ValueError(f'{label}必须是整数')
    number = int(number)
    if not minimum <= number <= maximum:
        raise ValueError(f'{label}必须在 {minimum}–{maximum} 之间')
    return number


def _normalise_bounds(bounds, dim):
    try:
        array = np.asarray(bounds, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError('bounds 必须是统一的有限数对 (lo, hi)') from exc
    if array.shape == (2,):
        lo = np.full(dim, float(array[0]))
        hi = np.full(dim, float(array[1]))
    else:
        raise ValueError('bounds 必须是统一的有限数对 (lo, hi)')
    if not (np.all(np.isfinite(lo)) and np.all(np.isfinite(hi))):
        raise ValueError('bounds 必须是有限数值')
    if np.any(lo >= hi):
        raise ValueError('每个坐标下界必须严格小于上界')
    if np.max(np.abs(lo)) > 1e6 or np.max(np.abs(hi)) > 1e6:
        raise ValueError('bounds 绝对值不能超过 1e6')
    return (float(np.min(lo)), float(np.max(hi)))


def objective_spec(name, dim=None, bounds=None):
    """按名称创建独立 ObjectiveSpec；固定维数预设不允许擅自改维。"""
    if isinstance(name, ObjectiveSpec):
        if dim is not None and int(dim) != name.dim:
            raise ValueError(f'{name.name} 固定为 {name.dim} 维')
        spec = name
    else:
        if not isinstance(name, str) or name not in OBJECTIVES:
            raise ValueError('未知目标函数；可选：' + ', '.join(OBJECTIVES))
        spec = OBJECTIVES[name]
        if dim is not None:
            requested = _as_int(dim, '维数', 1, MAX_DIM)
            if not spec.min_dim <= requested <= spec.max_dim:
                raise ValueError(f'{spec.name} 的维数必须在 {spec.min_dim}–{spec.max_dim} 之间')
            spec = _objective(name, requested)
    if bounds is not None:
        spec = replace(spec, bounds=_normalise_bounds(bounds, spec.dim))
    _validate_spec(spec)
    return spec


def _validate_spec(spec):
    if not isinstance(spec, ObjectiveSpec):
        raise ValueError('spec 必须是 ObjectiveSpec、目标名称或配置字典')
    if spec.key not in OBJECTIVES:
        raise ValueError(f'未知目标函数：{spec.key}')
    dim = _as_int(spec.dim, '维数', 1, MAX_DIM)
    if not spec.min_dim <= dim <= spec.max_dim:
        raise ValueError(f'{spec.name} 的维数必须在 {spec.min_dim}–{spec.max_dim} 之间')
    bounds = _normalise_bounds(spec.bounds, dim)
    optimum = np.asarray(spec.optimum, dtype=float)
    if optimum.shape != (dim,) or not np.all(np.isfinite(optimum)):
        raise ValueError('optimum 必须是有限的 dim 维向量')
    return replace(spec, dim=dim, bounds=bounds, optimum=optimum.copy())


def _resolve_spec(spec):
    if isinstance(spec, dict):
        unknown = set(spec) - {'objective', 'key', 'name', 'dim', 'dimension', 'bounds'}
        if unknown:
            raise ValueError('未知 spec 字段：' + ', '.join(sorted(unknown)))
        name = spec.get('objective', spec.get('key', spec.get('name')))
        dim = spec.get('dim', spec.get('dimension'))
        return objective_spec(name, dim=dim, bounds=spec.get('bounds'))
    return _validate_spec(objective_spec(spec))


def _values(key, x):
    x = np.asarray(x, dtype=float)
    if key in ('sphere', 'sphere3d'):
        return np.sum(x * x, axis=-1)
    if key == 'rosenbrock':
        return np.sum(100.0 * (x[..., 1:] - x[..., :-1] ** 2) ** 2
                      + (1.0 - x[..., :-1]) ** 2, axis=-1)
    if key == 'rastrigin':
        return 10.0 * x.shape[-1] + np.sum(
            x * x - 10.0 * np.cos(2.0 * np.pi * x), axis=-1)
    if key == 'ackley':
        mean_square = np.mean(x * x, axis=-1)
        mean_cos = np.mean(np.cos(2.0 * np.pi * x), axis=-1)
        return (-20.0 * np.exp(-0.2 * np.sqrt(mean_square))
                - np.exp(mean_cos) + math.e + 20.0)
    if key == 'himmelblau':
        a, b = x[..., 0], x[..., 1]
        return (a * a + b - 11.0) ** 2 + (a + b * b - 7.0) ** 2
    if key == 'ellipsoid3d':
        weights = np.array([1.0, 100.0, 10000.0])
        return np.sum(weights * x * x, axis=-1)
    raise ValueError(f'未知目标函数：{key}')


def evaluate(spec, x):
    """公共目标函数接口；单点返回 float，批量点返回 ndarray。"""
    spec = _resolve_spec(spec)
    array = np.asarray(x, dtype=float)
    if array.ndim == 0 or array.shape[-1] != spec.dim:
        raise ValueError(f'x 的最后一维必须是 {spec.dim}')
    if not np.all(np.isfinite(array)):
        raise ValueError('x 必须是有限数值')
    result = _values(spec.key, array)
    return float(result) if array.ndim == 1 else result


@lru_cache(maxsize=1)
def scipy_available():
    """懒加载检测 scipy.optimize；核心算法路径不会调用此函数。"""
    try:
        from scipy import optimize  # noqa: F401
        return True
    except (ImportError, OSError):
        return False


def available_algorithms(category=None):
    """返回当前环境可运行的算法目录（含惰性 SciPy 检测结果）。"""
    algorithms = ALGORITHMS if category is None else algorithms_in_category(category)
    return tuple(a for a in algorithms if not a.optional or scipy_available())


def algorithms_in_category(category):
    """按分类键返回注册算法；未知分类抛出 ValueError。"""
    if category not in CATEGORY_BY_KEY:
        raise ValueError('未知算法分类；可选：' + ', '.join(CATEGORY_BY_KEY))
    return tuple(a for a in ALGORITHMS if a.category == category)


class _Recorder:
    def __init__(self, spec, algorithm, seed, max_iter, population):
        self.spec = spec
        self.algorithm = algorithm
        self.seed = seed
        self.max_iter = max_iter
        self.population = population
        self.evaluations = 0
        self.best_value = math.inf
        self.best_position = None
        self.trajectory = np.empty((0, spec.dim), dtype=float)
        self.frames = []
        lo, hi = spec.bounds

    def observe(self, x, value):
        point = np.asarray(x, dtype=float)
        value = float(value)
        if point.shape != (self.spec.dim,) or not np.all(np.isfinite(point)):
            raise ValueError('目标函数收到非法决策点')
        if not math.isfinite(value):
            raise ValueError('目标函数值不是有限数值')
        if value < self.best_value:
            self.best_value = value
            self.best_position = point.copy()
        return value

    def counted(self, x):
        point = np.asarray(x, dtype=float)
        value = float(_values(self.spec.key, point))
        self.evaluations += 1
        return self.observe(point, value)

    def _append_best(self):
        point = self.best_position.reshape(1, -1).copy()
        if self.trajectory.shape[0] < MAX_TRAJECTORY:
            self.trajectory = np.vstack((self.trajectory, point))
            return
        # 达到上限后逐步抽稀历史并保留最新点，任意 seek 帧仍有完整走势摘要。
        keep = self.trajectory[::2]
        combined = np.vstack((keep, point))
        if combined.shape[0] > MAX_TRAJECTORY:
            indices = np.linspace(0, combined.shape[0] - 1, MAX_TRAJECTORY).astype(int)
            combined = combined[indices]
        self.trajectory = combined

    def record(self, positions, values, operation):
        positions = np.asarray(positions, dtype=float).reshape(-1, self.spec.dim).copy()
        values = np.asarray(values, dtype=float).reshape(-1).copy()
        if positions.shape[0] != values.shape[0]:
            raise ValueError('种群位置与目标值数量不一致')
        self._append_best()
        self.frames.append(Frame(
            algorithm=self.algorithm, objective=self.spec.key,
            iteration=len(self.frames), evaluations=self.evaluations,
            positions=positions, values=values,
            best_position=self.best_position.copy(), best_value=float(self.best_value),
            trajectory=self.trajectory.copy(), operation=str(operation),
            total_iterations=self.max_iter))

    def finish(self, message='', converged=False):
        if not self.frames:
            raise RuntimeError('优化器没有生成任何帧')
        last = self.frames[-1]
        self.frames[-1] = replace(
            last, operation=message or last.operation, converged=bool(converged))
        return Run(self.spec, self.algorithm, self.seed, self.max_iter,
                   self.population, tuple(self.frames), MAX_TRAJECTORY)


class _OptimizerContext:
    def __init__(self, spec, algorithm, seed, max_iter, population):
        self.spec = spec
        self.key = algorithm
        self.seed = seed
        self.max_iter = max_iter
        self.population = population
        self.rng = np.random.default_rng(seed)
        self.recorder = _Recorder(spec, algorithm, seed, max_iter, population)

    @property
    def counted(self):
        return self.recorder.counted

    @property
    def record(self):
        return self.recorder.record

    @property
    def finish(self):
        return self.recorder.finish


_RUNNERS = {
    'pso': run_pso, 'cso': run_cso, 'abc': run_abc, 'wco': run_wco,
    'de': run_de, 'ga': run_ga, 'sfla': run_sfla,
    'sa': run_sa, 'lapo': run_lapo, 'coordinate': run_coordinate,
    'lbfgsb': run_scipy, 'powell': run_scipy, 'nelder-mead': run_scipy,
    'cobyqa': run_scipy, 'cobyla': run_scipy, 'slsqp': run_scipy,
    'trust-constr': run_scipy,
}


def build_run(spec, algorithm, seed=0, max_iter=100, population=30):
    """预计算全部帧并返回 Run。

    ``spec`` 可为 ObjectiveSpec、目标名称或含 objective/dim/bounds 的字典。
    ``population`` 对种群算法有效；SA/坐标下降记录单点，但仍保留该配置值。
    SciPy 的迭代点由 callback 记录，评估次数只统计真实目标函数调用。
    """
    spec = _resolve_spec(spec)
    if not isinstance(algorithm, str) or algorithm not in ALGORITHM_BY_KEY:
        raise ValueError('未知算法；可选：' + ', '.join(a.key for a in ALGORITHMS))
    info = ALGORITHM_BY_KEY[algorithm]
    if info.optional and not scipy_available():
        raise RuntimeError(f'{info.name} 需要可选依赖 SciPy')
    seed = _as_int(seed, '随机种子', 0, 2 ** 32 - 1)
    max_iter = _as_int(max_iter, '最大迭代数', 1, MAX_ITERATIONS)
    population = _as_int(population, '种群规模', 4, MAX_POPULATION)
    context = _OptimizerContext(spec, algorithm, seed, max_iter, population)
    run = _RUNNERS[algorithm](context)
    _validate_run(run)
    return run


def _validate_run(run):
    previous_value = math.inf
    previous_evaluations = -1
    lo, hi = run.objective.bounds
    for index, item in enumerate(run.frames):
        if item.iteration != index:
            raise RuntimeError('帧迭代号不连续')
        if item.best_value > previous_value + 1e-12:
            raise RuntimeError('历史最优值出现上升')
        if item.evaluations < previous_evaluations:
            raise RuntimeError('评估计数出现倒退')
        if item.positions.ndim != 2 or item.positions.shape[1] != run.objective.dim:
            raise RuntimeError('帧维度错误')
        if item.values.shape != (item.positions.shape[0],):
            raise RuntimeError('帧种群值形状错误')
        if not np.all(np.isfinite(item.values)):
            raise RuntimeError('帧种群值不是有限数值')
        if not np.allclose(item.values, _values(run.objective.key, item.positions),
                           rtol=1e-9, atol=1e-10):
            raise RuntimeError('种群位置与目标值不一致')
        if item.algorithm != run.algorithm:
            raise RuntimeError('帧算法标识不一致')
        for points in (item.positions, item.best_position[None, :], item.trajectory):
            if np.any(points < lo - 1e-12) or np.any(points > hi + 1e-12):
                raise RuntimeError('优化器越界')
        if item.trajectory.shape[0] > MAX_TRAJECTORY:
            raise RuntimeError('轨迹内存超过上限')
        if not np.isclose(item.best_value,
                          float(_values(run.objective.key, item.best_position)),
                          rtol=1e-9, atol=1e-10):
            raise RuntimeError('最优点与最优值不一致')
        previous_value = item.best_value
        previous_evaluations = item.evaluations


def frame(run, index):
    """按预计算帧索引取快照；支持反向 seek，不重新运行算法。"""
    if not isinstance(run, Run):
        raise ValueError('run 必须是 build_run 返回的 Run')
    index = _as_int(index, '帧索引', 0, len(run.frames) - 1)
    return run.frames[index]


def _selftest():
    checks = []

    def check(ok, label):
        if not ok:
            raise AssertionError(label)
        checks.append(label)

    def rejects(label, fn):
        try:
            fn()
        except (ValueError, RuntimeError):
            checks.append(label)
        else:
            raise AssertionError(label + ' 未拒绝非法输入')

    check(np.isclose(evaluate(objective_spec('sphere', dim=3),
                              [1.0, -2.0, 3.0]), 14.0), '球函数独立参考值')
    x = np.array([-1.2, 1.0])
    reference_rosen = 100.0 * (x[1] - x[0] ** 2) ** 2 + (1.0 - x[0]) ** 2
    check(np.isclose(evaluate('rosenbrock', x), reference_rosen), 'Rosenbrock 独立参考值')
    rastrigin_reference = 20.0 + sum(v * v - 10.0 * math.cos(2.0 * math.pi * v)
                                     for v in [1.0, -1.0])
    check(np.isclose(evaluate('rastrigin', [1.0, -1.0]), rastrigin_reference),
          'Rastrigin 独立参考值')
    ackley_reference = (-20.0 * math.exp(-0.2) - math.exp(1.0) + math.e + 20.0)
    check(np.isclose(evaluate('ackley', [1.0, -1.0]), ackley_reference),
          'Ackley 独立参考值')
    check(evaluate('himmelblau', [3.0, 2.0]) == 0.0, 'Himmelblau 已知最优值')
    check(evaluate('ellipsoid3d', [1.0, 2.0, 3.0]) == 90401.0,
          '病态椭球独立参考值')
    check(np.isclose(evaluate('ackley', [0.0, 0.0]), 0.0, atol=1e-14),
          'Ackley 零点数值稳定')

    for key, default in OBJECTIVES.items():
        spec = objective_spec(key)
        check(spec.dim == default.dim, f'{key} 默认维数')
        check(float(evaluate(spec, spec.optimum)) < 1e-10, f'{key} 推荐最优点')
    check(objective_spec('sphere', dim=7).dim == 7, '球函数高维扩展')
    rejects('Himmelblau 固定二维', lambda: objective_spec('himmelblau', dim=3))
    rejects('非法 bounds', lambda: objective_spec('sphere', bounds=(2, -2)))
    rejects('未知目标', lambda: objective_spec('not-an-objective'))

    thresholds = {'pso': 1e-7, 'de': 1e-12, 'sa': 0.5, 'coordinate': 1e-9}
    for algorithm in ('pso', 'de', 'sa', 'coordinate'):
        run = build_run('sphere', algorithm, seed=7, max_iter=140, population=24)
        last = frame(run, len(run.frames) - 1)
        check(last.best_value < thresholds[algorithm],
              f'{algorithm} 球函数达到阈值 {last.best_value:.4g}')
        check([f.iteration for f in run.frames] == list(range(len(run.frames))),
              f'{algorithm} 帧索引单调')
        check(all(b.evaluations >= a.evaluations for a, b in zip(run.frames, run.frames[1:])),
              f'{algorithm} 评估计数单调')
        check(all(b.best_value <= a.best_value + 1e-12
                  for a, b in zip(run.frames, run.frames[1:])),
              f'{algorithm} 最优值不增')
        check(run.frames[0].evaluations >= 1 and last.evaluations > run.frames[0].evaluations,
              f'{algorithm} 实际评估计数')
        lo, hi = run.objective.bounds
        check(all(np.all(f.positions >= lo) and np.all(f.positions <= hi)
                  for f in run.frames), f'{algorithm} 种群边界')
        check(all(np.all(f.best_position >= lo) and np.all(f.best_position <= hi)
                  for f in run.frames), f'{algorithm} 最优边界')
        check(all(f.trajectory.shape[0] <= MAX_TRAJECTORY for f in run.frames),
              f'{algorithm} 轨迹上限')
        check(frame(run, 3) is run.frames[3] and frame(run, 0).best_value
              >= frame(run, len(run.frames) - 1).best_value,
              f'{algorithm} 反向 seek 使用预计算帧')
        repeat = build_run('sphere', algorithm, seed=7, max_iter=140, population=24)
        check(np.array_equal(last.positions, repeat.frames[-1].positions)
              and last.best_value == repeat.frames[-1].best_value
              and last.evaluations == repeat.frames[-1].evaluations,
              f'{algorithm} 种子完全复现')

    run3 = build_run('ellipsoid3d', 'pso', seed=11, max_iter=100, population=20)
    check(run3.objective.dim == 3 and all(f.positions.shape[1] == 3 for f in run3.frames),
          '三维算法帧维度')
    check(run3.frames[-1].best_value < run3.frames[0].best_value, '三维病态目标有改善')
    run_hi = build_run({'objective': 'sphere', 'dim': 8, 'bounds': (-3, 3)},
                       'de', seed=2, max_iter=30, population=12)
    check(all(f.positions.shape == (12, 8) for f in run_hi.frames), '八维批量帧')
    long_run = build_run('sphere', 'pso', seed=1, max_iter=330, population=8)
    check(long_run.frames[-1].trajectory.shape[0] <= MAX_TRAJECTORY,
          '长运行轨迹抽稀仍有界')
    rejects('非法算法', lambda: build_run('sphere', 'unknown'))
    rejects('非法种子', lambda: build_run('sphere', 'pso', seed=-1))
    rejects('非整数迭代', lambda: build_run('sphere', 'pso', max_iter=2.5))
    rejects('过大迭代', lambda: build_run('sphere', 'pso', max_iter=MAX_ITERATIONS + 1))
    rejects('非法种群', lambda: build_run('sphere', 'pso', population=3))
    rejects('非法 spec 字典', lambda: build_run({'objective': 'sphere', 'oops': 1}, 'pso'))
    rejects('非法帧索引', lambda: frame(run3, -1))
    rejects('目标输入维错', lambda: evaluate('sphere3d', [1, 2]))

    check(len(ALGORITHMS) == 17 and len(ALGORITHM_BY_KEY) == 17,
          '十七种算法唯一注册')
    check(tuple(CATEGORY_BY_KEY) == tuple(c.key for c in CATEGORIES)
          and set(a.category for a in ALGORITHMS) == set(CATEGORY_BY_KEY),
          '五类算法分类完整')
    check(all(a in ALGORITHMS for a in available_algorithms()),
          '可用算法均来自注册表')
    for algorithm in ('cso', 'abc', 'wco', 'ga', 'sfla', 'lapo'):
        run = build_run('sphere', algorithm, seed=7, max_iter=120, population=24)
        last = frame(run, len(run.frames) - 1)
        check(last.best_value < run.frames[0].best_value,
              f'{algorithm} 球函数持续改善')
        check(all(np.all(f.positions >= -5.0) and np.all(f.positions <= 5.0)
                  for f in run.frames), f'{algorithm} 固定种群边界')
        check(all(f.values.shape == (24,) for f in run.frames),
              f'{algorithm} 固定种群规模')

    if scipy_available():
        for algorithm in ('lbfgsb', 'powell', 'nelder-mead', 'cobyqa',
                          'cobyla', 'slsqp', 'trust-constr'):
            run = build_run('sphere', algorithm, seed=5, max_iter=100, population=8)
            last = frame(run, len(run.frames) - 1)
            check(last.best_value < run.frames[0].best_value, f'{algorithm} 收敛改善')
            check(last.evaluations >= 1 and len(run.frames) >= 2,
                  f'{algorithm} callback 与目标计数')
            check('SciPy' in last.operation, f'{algorithm} 操作文本')
    check(len(available_algorithms()) >= 10, '算法目录至少包含十种无 SciPy 算法')
    print(f'OPTTRACE_SELFTEST_OK {len(checks)}')


if __name__ == '__main__':
    _selftest()
