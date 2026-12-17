"""dynSysCore — 经典动力系统数值工具箱（纯 NumPy，不依赖 Tkinter）。

内容：
- 9 个经典系统：单摆、受迫阻尼摆、双摆（混沌摆）、洛伦兹吸引子、
  罗斯勒吸引子、杜芬振子、范德波尔振子、逻辑斯蒂映射、海诺映射；
- 数值方法：RK4 定步长积分、映射迭代、双轨迹重正化最大李雅普诺夫指数、
  驱动周期频闪庞加莱截面、参数扫描分岔图、蛛网图、能量分量、初值敏感性；
- 统一入口 compute(system, params, ic, mode, settings)：返回可由 GUI
  直接绘制的数据字典（2D/3D 曲线、散点、参考线或摆动动画帧）。

界面在 dynSysGUI.py，系统目录与界面文案在 dynSysDict.py；本模块不反向
导入 GUI/Dict，可独立运行自检：python dynSysCore.py
"""
import math
from dataclasses import dataclass

import numpy as np

MODES = {
    'animation': '摆动动画',
    'trajectory': '时域曲线',
    'phase': '相图 / 吸引子',
    'poincare': '庞加莱截面',
    'bifurcation': '分岔图',
    'lyapunov': '李雅普诺夫指数',
    'sensitivity': '初值敏感性',
    'energy': '能量演化',
    'cobweb': '蛛网图',
}

MAX_FLOW_STEPS = 400_000
MAX_MAP_ITER = 120_000
MAX_BIFURCATION_ITER = 2_000_000
POINCARE_DISCARD = 0.2
SENSITIVITY_EPS = 1e-7
LYAPUNOV_EPS = 1e-8


@dataclass(frozen=True)
class Parameter:
    """模型参数：default 必须落在 [minimum, maximum]；step 用于步进控件。"""
    key: str
    label: str
    default: float
    minimum: float = -1e9
    maximum: float = 1e9
    step: float = 0.05
    unit: str = ''


@dataclass(frozen=True)
class System:
    """动力系统描述；kind 为 'flow'（连续）或 'map'（离散）。"""
    key: str
    name: str
    family: str
    kind: str
    dim: int
    state_labels: tuple
    ic: tuple
    params: tuple
    modes: tuple
    default_mode: str
    formula: str
    desc: str
    projections: tuple = ()
    trajectory_indices: tuple = ()
    driven_key: str = ''
    wrap_index: int = -1
    t_end: float = 40.0
    dt: float = 0.01
    sweep: tuple = ()


def _p(key, label, default, minimum=-1e9, maximum=1e9, step=0.05, unit=''):
    return Parameter(key, label, float(default), float(minimum),
                     float(maximum), float(step), unit)


SYSTEMS = (
    System(
        key='pendulum', name='单摆', family='摆与混沌', kind='flow', dim=2,
        state_labels=('θ', 'ω'), ic=(2.0, 0.0),
        params=(_p('g', '重力加速度 g', 9.81, 0.1, 50, 0.1, 'm/s²'),
                _p('L', '摆长 L', 1.0, 0.05, 10, 0.05, 'm'),
                _p('b', '阻尼系数 b', 0.0, 0.0, 5, 0.02, '1/s')),
        modes=('animation', 'trajectory', 'phase', 'energy', 'sensitivity'),
        default_mode='animation',
        formula='θ̈ = −(g/L) sin θ − b θ̇',
        desc='无阻尼时能量守恒；大摆角下周期随振幅变化，能量曲线用于检验积分精度。',
        projections=(('θ–ω', (0, 1)),),
        trajectory_indices=(0, 1), t_end=40.0, dt=0.005),
    System(
        key='driven', name='受迫阻尼摆', family='摆与混沌', kind='flow', dim=2,
        state_labels=('θ', 'ω'), ic=(1.0, 0.0),
        params=(_p('b', '阻尼系数 b', 0.22, 0.0, 2, 0.02, '1/s'),
                _p('A', '驱动幅度 A', 2.7, 0.0, 10, 0.1),
                _p('om', '驱动频率 Ω', 1.0, 0.05, 6, 0.05, 'rad/s')),
        modes=('animation', 'trajectory', 'phase', 'poincare', 'lyapunov',
               'sensitivity'),
        default_mode='animation',
        formula='θ̈ = −b θ̇ − sin θ + A cos(Ωt)',
        desc='经典混沌摆：默认参数 (b, A, Ω)=(0.22, 2.7, 1.0) 时最大指数为正。',
        projections=(('θ–ω', (0, 1)),),
        trajectory_indices=(0, 1), driven_key='om', wrap_index=0,
        t_end=120.0, dt=0.01),
    System(
        key='double', name='双摆（混沌摆）', family='摆与混沌', kind='flow',
        dim=4, state_labels=('θ₁', 'ω₁', 'θ₂', 'ω₂'),
        ic=(2.0944, 0.0, 2.0944, 0.0),
        params=(_p('m1', '上球质量 m₁', 1.0, 0.05, 20, 0.1, 'kg'),
                _p('m2', '下球质量 m₂', 1.0, 0.05, 20, 0.1, 'kg'),
                _p('l1', '上杆长 l₁', 1.0, 0.05, 5, 0.05, 'm'),
                _p('l2', '下杆长 l₂', 1.0, 0.05, 5, 0.05, 'm'),
                _p('g', '重力加速度 g', 9.81, 0.1, 50, 0.1, 'm/s²'),
                _p('b', '关节阻尼 b', 0.0, 0.0, 2, 0.01, '1/s')),
        modes=('animation', 'trajectory', 'phase', 'energy', 'sensitivity'),
        default_mode='animation',
        formula='拉格朗日方程；两杆角度 θ₁、θ₂ 强耦合',
        desc='从 120° 静止释放即进入混沌：轨迹对初值极端敏感，能量仍守恒。',
        projections=(('θ₁–ω₁', (0, 1)), ('θ₂–ω₂', (2, 3)),
                     ('θ₁–θ₂', (0, 2)), ('末端轨迹 x–y', 'tip')),
        trajectory_indices=(0, 2), t_end=40.0, dt=0.002),
    System(
        key='lorenz', name='洛伦兹吸引子', family='奇异吸引子', kind='flow',
        dim=3, state_labels=('x', 'y', 'z'), ic=(1.0, 1.0, 1.0),
        params=(_p('sigma', 'σ', 10.0, 0.1, 50, 0.1),
                _p('rho', 'ρ', 28.0, 0.1, 100, 0.5),
                _p('beta', 'β', 8 / 3, 0.05, 10, 0.05)),
        modes=('phase', 'trajectory', 'lyapunov'),
        default_mode='phase',
        formula='ẋ = σ(y−x)，ẏ = x(ρ−z)−y，ż = xy−βz',
        desc='经典奇异吸引子；两条无限接近的轨道指数分离却保持有界。',
        projections=(('x–y–z', (0, 1, 2)),),
        trajectory_indices=(0, 1, 2), t_end=40.0, dt=0.005),
    System(
        key='rossler', name='罗斯勒吸引子', family='奇异吸引子', kind='flow',
        dim=3, state_labels=('x', 'y', 'z'), ic=(1.0, 1.0, 1.0),
        params=(_p('a', 'a', 0.2, 0.01, 2, 0.01),
                _p('b', 'b', 0.2, 0.01, 2, 0.01),
                _p('c', 'c', 5.7, 0.5, 30, 0.1)),
        modes=('phase', 'trajectory', 'lyapunov'),
        default_mode='phase',
        formula='ẋ = −y−z，ẏ = x+ay，ż = b+z(x−c)',
        desc='单卷吸引子：螺旋缓慢向外、突然折返，形成纸带式回路。',
        projections=(('x–y–z', (0, 1, 2)),),
        trajectory_indices=(0, 1, 2), t_end=120.0, dt=0.01),
    System(
        key='duffing', name='杜芬振子', family='非线性振子', kind='flow', dim=2,
        state_labels=('x', 'v'), ic=(0.5, 0.0),
        params=(_p('delta', '阻尼 δ', 0.25, 0.0, 2, 0.01),
                _p('alpha', '线性刚度 α', -1.0, -5, 5, 0.05),
                _p('beta', '立方刚度 β', 1.0, 0.0, 5, 0.05),
                _p('gamma', '驱动幅度 γ', 0.3, 0.0, 5, 0.01),
                _p('om', '驱动频率 Ω', 1.0, 0.05, 6, 0.05)),
        modes=('phase', 'trajectory', 'poincare', 'lyapunov'),
        default_mode='phase',
        formula='ẍ + δẋ + αx + βx³ = γ cos(Ωt)',
        desc='双势井 + 周期驱动；默认 (δ, α, β, γ, Ω)=(0.25, −1, 1, 0.3, 1) 混沌。',
        projections=(('x–v', (0, 1)),),
        trajectory_indices=(0, 1), driven_key='om',
        t_end=100.0, dt=0.01),
    System(
        key='vdp', name='范德波尔振子', family='非线性振子', kind='flow',
        dim=2, state_labels=('x', 'v'), ic=(0.1, 0.0),
        params=(_p('mu', '非线性 μ', 1.0, 0.0, 10, 0.1),),
        modes=('phase', 'trajectory', 'lyapunov'),
        default_mode='phase',
        formula='ẍ − μ(1−x²)ẋ + x = 0',
        desc='自激振荡：相图收敛到稳定极限环，最大指数趋于 0。',
        projections=(('x–v', (0, 1)),),
        trajectory_indices=(0, 1), t_end=60.0, dt=0.01),
    System(
        key='logistic', name='逻辑斯蒂映射', family='离散映射', kind='map',
        dim=1, state_labels=('x',), ic=(0.2,),
        params=(_p('r', '增长参数 r', 3.9, 2.0, 4.0, 0.01),),
        modes=('bifurcation', 'cobweb', 'trajectory', 'lyapunov'),
        default_mode='bifurcation',
        formula='xₙ₊₁ = r xₙ(1−xₙ)',
        desc='倍周期通向混沌的标准模型；默认 r=3.9 时处于混沌带。',
        trajectory_indices=(0,), sweep=('r', 2.4, 4.0)),
    System(
        key='henon', name='海诺映射', family='离散映射', kind='map', dim=2,
        state_labels=('x', 'y'), ic=(0.1, 0.1),
        params=(_p('a', '参数 a', 1.4, 0.0, 2.0, 0.01),
                _p('b', '参数 b', 0.3, 0.0, 1.0, 0.01)),
        modes=('phase', 'trajectory', 'bifurcation', 'lyapunov'),
        default_mode='phase',
        formula='xₙ₊₁ = 1 − a xₙ² + yₙ，yₙ₊₁ = b xₙ',
        desc='二维耗散映射；默认 (a, b)=(1.4, 0.3) 给出细带奇异吸引子。',
        projections=(('x–y', (0, 1)),),
        trajectory_indices=(0, 1), sweep=('a', 0.8, 1.4)),
)

SYSTEM_BY_KEY = {system.key: system for system in SYSTEMS}
FAMILIES = tuple(dict.fromkeys(system.family for system in SYSTEMS))


def default_params(system):
    return {spec.key: spec.default for spec in system.params}


def family_systems(family):
    return tuple(system for system in SYSTEMS if system.family == family)


# ---------------------------------------------------------------- 右手边

def _rhs_pendulum(p):
    g, length, b = p['g'], p['L'], p['b']
    def rhs(_t, y):
        return np.array([y[1], -g / length * np.sin(y[0]) - b * y[1]])
    return rhs


def _rhs_driven(p):
    b, amp, om = p['b'], p['A'], p['om']
    def rhs(t, y):
        return np.array([y[1], -b * y[1] - np.sin(y[0])
                         + amp * math.cos(om * t)])
    return rhs


def _rhs_double(p):
    m1, m2 = p['m1'], p['m2']
    l1, l2, g, b = p['l1'], p['l2'], p['g'], p['b']
    def rhs(_t, y):
        th1, w1, th2, w2 = y
        d = th1 - th2
        den = 2 * m1 + m2 - m2 * math.cos(2 * d)
        a1 = (-g * (2 * m1 + m2) * math.sin(th1)
              - m2 * g * math.sin(th1 - 2 * th2)
              - 2 * math.sin(d) * m2 * (w2 ** 2 * l2
                                        + w1 ** 2 * l1 * math.cos(d))) \
            / (l1 * den)
        a2 = (2 * math.sin(d) * (w1 ** 2 * l1 * (m1 + m2)
                                 + g * (m1 + m2) * math.cos(th1)
                                 + w2 ** 2 * l2 * m2 * math.cos(d))) \
            / (l2 * den)
        return np.array([w1, a1 - b * w1, w2, a2 - b * w2])
    return rhs


def _rhs_lorenz(p):
    sigma, rho, beta = p['sigma'], p['rho'], p['beta']
    def rhs(_t, y):
        x, yy, z = y
        return np.array([sigma * (yy - x), x * (rho - z) - yy,
                         x * yy - beta * z])
    return rhs


def _rhs_rossler(p):
    a, b, c = p['a'], p['b'], p['c']
    def rhs(_t, y):
        x, yy, z = y
        return np.array([-yy - z, x + a * yy, b + z * (x - c)])
    return rhs


def _rhs_duffing(p):
    delta, alpha, beta = p['delta'], p['alpha'], p['beta']
    gamma, om = p['gamma'], p['om']
    def rhs(t, y):
        x, v = y
        return np.array([v, -delta * v - alpha * x - beta * x ** 3
                         + gamma * math.cos(om * t)])
    return rhs


def _rhs_vdp(p):
    mu = p['mu']
    def rhs(_t, y):
        x, v = y
        return np.array([v, mu * (1 - x * x) * v - x])
    return rhs


_FLOW_RHS = {
    'pendulum': _rhs_pendulum,
    'driven': _rhs_driven,
    'double': _rhs_double,
    'lorenz': _rhs_lorenz,
    'rossler': _rhs_rossler,
    'duffing': _rhs_duffing,
    'vdp': _rhs_vdp,
}


def _map_step_logistic(y, p):
    return np.array([p['r'] * y[0] * (1.0 - y[0])])


def _map_step_henon(y, p):
    return np.array([1.0 - p['a'] * y[0] ** 2 + y[1], p['b'] * y[0]])


_MAP_STEP = {'logistic': _map_step_logistic, 'henon': _map_step_henon}


# ---------------------------------------------------------------- 校验

def _numbers(params):
    out = {}
    for key, value in params.items():
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'参数 {key} 不是合法数字') from exc
        if not math.isfinite(number):
            raise ValueError(f'参数 {key} 必须是有限数值')
        out[key] = number
    return out


def _validate_flow_settings(t_end, dt):
    t_end, dt = float(t_end), float(dt)
    if not (math.isfinite(t_end) and math.isfinite(dt)):
        raise ValueError('积分时长与步长必须是有限数值')
    if not 0 < t_end <= 600:
        raise ValueError('积分时长必须在 (0, 600] 秒之间')
    if not 1e-5 <= dt <= 0.2:
        raise ValueError('积分步长必须在 1e-5–0.2 秒之间')
    steps = int(round(t_end / dt))
    if steps > MAX_FLOW_STEPS:
        raise ValueError(f'积分步数 {steps} 超过上限 {MAX_FLOW_STEPS}，'
                         '请增大步长或缩短时长')
    return t_end, dt, steps


def _validate_map_settings(n, transient=0):
    n, transient = int(n), int(transient)
    if not 1 <= n <= MAX_MAP_ITER:
        raise ValueError(f'迭代次数必须在 1–{MAX_MAP_ITER} 之间')
    if not 0 <= transient <= 10000:
        raise ValueError('暂态迭代必须在 0–10000 之间')
    return n, transient


def _validate_ic(system, ic):
    if len(ic) != system.dim:
        raise ValueError(f'{system.name} 需要 {system.dim} 个初始条件')
    values = np.asarray(ic, dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError('初始条件必须是有限数值')
    if system.key == 'logistic' and not 0.0 < values[0] < 1.0:
        raise ValueError('逻辑斯蒂映射的初始值必须满足 0 < x₀ < 1')
    return values


def _check_params_system(system, params):
    if len(params) != len(system.params):
        missing = [spec.key for spec in system.params if spec.key not in params]
        if missing:
            raise ValueError(f'缺少参数：{", ".join(missing)}')
    values = _numbers(params)
    for spec in system.params:
        value = values[spec.key]
        if not spec.minimum <= value <= spec.maximum:
            raise ValueError(f'{spec.label} 必须在 '
                             f'[{spec.minimum:g}, {spec.maximum:g}] 之间')
    return values


# ---------------------------------------------------------------- 积分与迭代

def _rk4_step(rhs, t, y, dt):
    k1 = rhs(t, y)
    k2 = rhs(t + dt / 2, y + dt / 2 * k1)
    k3 = rhs(t + dt / 2, y + dt / 2 * k2)
    k4 = rhs(t + dt, y + dt * k3)
    return y + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)


def integrate(system, params, ic, t_end, dt):
    """RK4 定步长积分；返回 (t, y)，y 形状 (steps+1, dim)。"""
    t_end, dt, steps = _validate_flow_settings(t_end, dt)
    rhs = _FLOW_RHS[system.key](_check_params_system(system, params))
    y = np.empty((steps + 1, system.dim))
    y[0] = _validate_ic(system, ic)
    t = 0.0
    for index in range(steps):
        y[index + 1] = _rk4_step(rhs, t, y[index], dt)
        t += dt
        if (index + 1) % 256 == 0 and not np.all(np.isfinite(y[index + 1])):
            raise ValueError('轨迹发散：请减小步长或调整参数')
    if not np.all(np.isfinite(y)):
        raise ValueError('轨迹发散：请减小步长或调整参数')
    return np.arange(steps + 1) * dt, y


def iterate_map(system, params, ic, n, transient=0):
    """映射迭代；返回保留段数组 (n, dim)（不含暂态）。"""
    n, transient = _validate_map_settings(n, transient)
    step = _MAP_STEP[system.key]
    p = _check_params_system(system, params)
    y = _validate_ic(system, ic).copy()
    for _ in range(transient):
        y = step(y, p)
        if not np.all(np.isfinite(y)):
            raise ValueError('映射发散：请检查参数与初始条件')
    out = np.empty((n, system.dim))
    for index in range(n):
        y = step(y, p)
        if not np.all(np.isfinite(y)):
            raise ValueError('映射发散：请检查参数与初始条件')
        out[index] = y
    return out


def lyapunov_flow(system, params, ic, t_end, dt, eps=LYAPUNOV_EPS,
                  renorm_dt=0.5):
    """双轨迹重正化估计最大李雅普诺夫指数；返回 (t, λ(t))。"""
    t_end, dt, steps = _validate_flow_settings(t_end, dt)
    rhs = _FLOW_RHS[system.key](_check_params_system(system, params))
    base = _validate_ic(system, ic)
    probe = base.copy()
    probe[0] += eps
    every = max(1, int(round(renorm_dt / dt)))
    t = 0.0
    total = 0.0
    times, values = [], []
    for index in range(steps):
        base = _rk4_step(rhs, t, base, dt)
        probe = _rk4_step(rhs, t, probe, dt)
        t += dt
        if (index + 1) % every == 0:
            distance = float(np.linalg.norm(probe - base))
            if distance == 0.0 or not math.isfinite(distance):
                raise ValueError('扰动轨迹失效：请调整参数或初值')
            total += math.log(distance / eps)
            probe = base + (probe - base) * (eps / distance)
            times.append(t)
            values.append(total / t)
    if not times:
        raise ValueError('积分步数不足以完成一次重正化')
    return np.array(times), np.array(values)


def lyapunov_map(system, params, ic, n, eps=LYAPUNOV_EPS):
    """映射最大指数：每步重正化双轨迹；返回 (迭代号, λₙ)。"""
    n, _ = _validate_map_settings(n, 0)
    step = _MAP_STEP[system.key]
    p = _check_params_system(system, params)
    base = _validate_ic(system, ic)
    probe = base.copy()
    probe[0] += eps
    total = 0.0
    values = np.empty(n)
    for index in range(n):
        base = step(base, p)
        probe = step(probe, p)
        distance = float(np.linalg.norm(probe - base))
        if distance == 0.0 or not math.isfinite(distance):
            raise ValueError('扰动迭代失效：请调整参数或初值')
        total += math.log(distance / eps)
        probe = base + (probe - base) * (eps / distance)
        values[index] = total / (index + 1)
    return np.arange(1, n + 1), values


# ---------------------------------------------------------------- 几何与能量

def pendulum_joints(system, params, y):
    """把状态序列转换为动画关节点；返回 (frames, joints, 2) 数组。"""
    p = _numbers(params)
    y = np.asarray(y, dtype=float)
    if system.key == 'pendulum':
        length = p['L']
        bob = np.stack([length * np.sin(y[:, 0]),
                        -length * np.cos(y[:, 0])], axis=1)
        pivot = np.zeros_like(bob)
        return np.stack([pivot, bob], axis=1)
    if system.key == 'driven':
        bob = np.stack([np.sin(y[:, 0]), -np.cos(y[:, 0])], axis=1)
        pivot = np.zeros_like(bob)
        return np.stack([pivot, bob], axis=1)
    if system.key == 'double':
        l1, l2 = p['l1'], p['l2']
        joint = np.stack([l1 * np.sin(y[:, 0]),
                          -l1 * np.cos(y[:, 0])], axis=1)
        tip = joint + np.stack([l2 * np.sin(y[:, 2]),
                                -l2 * np.cos(y[:, 2])], axis=1)
        pivot = np.zeros_like(joint)
        return np.stack([pivot, joint, tip], axis=1)
    raise ValueError(f'{system.name} 不支持摆动动画')


def animation_data(system, params, ic, t_end, dt, max_frames=720):
    t, y = integrate(system, params, ic, t_end, dt)
    stride = max(1, int(math.ceil(len(t) / max_frames)))
    index = np.arange(0, len(t), stride)
    joints = pendulum_joints(system, params, y[index])
    p = _numbers(params)
    if system.key == 'double':
        masses = (p['m1'], p['m2'])
        rods = ((0, 1), (1, 2))
        reach = p['l1'] + p['l2']
        trail = 2
    else:
        masses = (1.0,)
        rods = ((0, 1),)
        reach = p['L'] if system.key == 'pendulum' else 1.0
        trail = 1
    return {
        'kind': 'animation', 'mode': 'animation',
        'title': f'{system.name} — 摆动动画',
        'joints': joints, 'rods': rods, 'masses': masses,
        'trail_joint': trail, 'reach': reach,
        't': t[index], 'frame_dt': stride * dt,
        'readout': [f'动画 {len(index)} 帧（总时长 {t[-1]:.2f} s，'
                    f'帧步长 {stride * dt:.3g} s）',
                    '空格暂停/继续；生成后自动循环播放。'],
    }


def _wrap_angle(values):
    return (np.asarray(values, dtype=float) + np.pi) % (2 * np.pi) - np.pi


def energy_series(system, params, y):
    """返回 (T, V, E) 能量分量序列；仅单摆与双摆支持。"""
    p = _numbers(params)
    if system.key == 'pendulum':
        g, length = p['g'], p['L']
        kinetic = 0.5 * (length * y[:, 1]) ** 2
        potential = g * length * (1.0 - np.cos(y[:, 0]))
        return kinetic, potential, kinetic + potential
    if system.key == 'double':
        m1, m2 = p['m1'], p['m2']
        l1, l2, g = p['l1'], p['l2'], p['g']
        th1, w1, th2, w2 = y[:, 0], y[:, 1], y[:, 2], y[:, 3]
        kinetic = 0.5 * m1 * (l1 * w1) ** 2 + 0.5 * m2 * (
            (l1 * w1) ** 2 + (l2 * w2) ** 2
            + 2 * l1 * l2 * w1 * w2 * np.cos(th1 - th2))
        potential = (-(m1 + m2) * g * l1 * np.cos(th1)
                     - m2 * g * l2 * np.cos(th2))
        return kinetic, potential, kinetic + potential
    raise ValueError(f'{system.name} 没有定义能量函数')


def double_tip(params, y):
    p = _numbers(params)
    l1, l2 = p['l1'], p['l2']
    x = l1 * np.sin(y[:, 0]) + l2 * np.sin(y[:, 2])
    yy = -l1 * np.cos(y[:, 0]) - l2 * np.cos(y[:, 2])
    return x, yy


def poincare_data(system, params, ic, t_end, dt):
    """驱动系统频闪截面：按驱动周期取样并包裹角度。"""
    if not system.driven_key:
        raise ValueError(f'{system.name} 不支持庞加莱截面')
    p = _numbers(params)
    period = 2 * math.pi / p[system.driven_key]
    t, y = integrate(system, params, ic, t_end, dt)
    count = int(t_end / period)
    if count < 3:
        raise ValueError('截面点太少：请增大积分时长（至少 3 个驱动周期）')
    indices = np.round(np.arange(1, count + 1) * period / dt).astype(int)
    indices = indices[indices < len(t)]
    start = int(len(indices) * POINCARE_DISCARD)
    indices = indices[start:]
    states = y[indices].copy()
    if system.wrap_index >= 0:
        states[:, system.wrap_index] = _wrap_angle(
            states[:, system.wrap_index])
    return states, period


def bifurcation_data(system, params, ic, sweep_key, lo, hi, count,
                     transient, keep):
    """参数扫描分岔图：返回 (参数序列, 状态序列)。"""
    if not system.sweep:
        raise ValueError(f'{system.name} 不支持分岔图')
    if sweep_key not in {spec.key for spec in system.params}:
        raise ValueError(f'未知扫描参数：{sweep_key}')
    lo, hi, count = float(lo), float(hi), int(count)
    transient, keep = int(transient), int(keep)
    if not lo < hi:
        raise ValueError('扫描起点必须小于终点')
    if not 50 <= count <= 3000:
        raise ValueError('扫描点数必须在 50–3000 之间')
    if not 5 <= keep <= 400:
        raise ValueError('保留点数必须在 5–400 之间')
    total = count * (transient + keep)
    if total > MAX_BIFURCATION_ITER:
        raise ValueError(f'分岔扫描总迭代 {total} 超过上限 '
                         f'{MAX_BIFURCATION_ITER}')
    p = _check_params_system(system, params)
    step = _MAP_STEP[system.key]
    icv = _validate_ic(system, ic)
    values = np.linspace(lo, hi, count)
    parameters = np.empty(count * keep)
    states = np.empty(count * keep)
    for index, value in enumerate(values):
        p[sweep_key] = float(value)
        y = icv.copy()
        for _ in range(transient):
            y = step(y, p)
            if not np.all(np.isfinite(y)):
                raise ValueError(f'参数 {sweep_key}={value:g} 时映射发散')
        sl = slice(index * keep, (index + 1) * keep)
        for k in range(keep):
            y = step(y, p)
            if not np.all(np.isfinite(y)):
                raise ValueError(f'参数 {sweep_key}={value:g} 时映射发散')
            states[sl.start + k] = y[0]
        parameters[sl] = value
    return parameters, states


def cobweb_data(system, params, ic, n):
    """蛛网图：返回映射采样曲线、恒等线、迭代折线。"""
    if system.key != 'logistic':
        raise ValueError(f'{system.name} 不支持蛛网图')
    n, _ = _validate_map_settings(n, 0)
    if n > 500:
        raise ValueError('蛛网迭代次数必须在 1–500 之间')
    p = _check_params_system(system, params)
    step = _MAP_STEP[system.key]
    x0 = float(_validate_ic(system, ic)[0])
    span = np.linspace(0.0, 1.0, 400)
    curve = p['r'] * span * (1.0 - span)
    xs, ys = [x0], [0.0]
    x = x0
    for _ in range(n):
        xn = float(step(np.array([x]), p)[0])
        if not math.isfinite(xn):
            raise ValueError('蛛网迭代发散：请检查参数')
        xs.extend([x, xn])
        ys.extend([xn, xn])
        x = xn
    return span, curve, np.array(xs), np.array(ys), x


# ---------------------------------------------------------------- 绘图数据

def _series(x, y, label='', style='line', **extra):
    data = {'x': np.asarray(x), 'y': np.asarray(y), 'label': label,
            'style': style}
    data.update(extra)
    return data


def _plot_data(mode, title, series, xlabel='', ylabel='', zlabel='',
               axes=2, readout=(), yscale='linear', legend=True):
    return {'kind': 'plot', 'mode': mode, 'title': title,
            'series': list(series), 'axes': axes,
            'xlabel': xlabel, 'ylabel': ylabel, 'zlabel': zlabel,
            'readout': list(readout), 'yscale': yscale,
            'legend': legend}


def _phase_series(system, params, y, projection):
    projection = int(projection)
    if not 0 <= projection < len(system.projections):
        raise ValueError('相图投影序号越界')
    label, mapping = system.projections[projection]
    if mapping == 'tip':
        xs, ys = double_tip(params, y)
        return [_series(xs, ys, f'末端轨迹 {label}')], 2
    if len(mapping) == 3:
        data = _series(y[:, mapping[0]], y[:, mapping[1]],
                       label, z=y[:, mapping[2]], style='dots3d',
                       c=np.arange(len(y)))
        return [data], 3
    return [_series(y[:, mapping[0]], y[:, mapping[1]], label)], 2


def _lyapunov_verdict(value):
    if value > 0.05:
        return '混沌'
    if abs(value) <= 0.05:
        return '临界/周期'
    return '稳定收敛'


def _readout_flow(system, t_end, dt, steps):
    return f'积分 {steps} 步（t_end={t_end:g} s，dt={dt:g} s，RK4）'


def compute(system, params, ic, mode, settings=None):
    """统一计算入口：返回 GUI 可绘制的数据字典。

    settings 依模式取键：flows 用 t_end/dt；maps 用 n/transient；
    分岔图用 sweep_lo/sweep_hi/sweep_count/transient/keep；
    动画用 max_frames。缺省取 System 的默认值。
    """
    if mode not in system.modes:
        raise ValueError(f'{system.name} 不支持模式：{MODES.get(mode, mode)}')
    settings = dict(settings or {})

    if mode == 'animation':
        t_end = float(settings.get('t_end', min(system.t_end, 24.0)))
        dt = float(settings.get('dt', system.dt))
        frames = int(settings.get('max_frames', 720))
        return animation_data(system, params, ic, t_end, dt, frames)

    if system.kind == 'flow':
        t_end = float(settings.get('t_end', system.t_end))
        dt = float(settings.get('dt', system.dt))
        t_end, dt, steps = _validate_flow_settings(t_end, dt)
        t, y = integrate(system, params, ic, t_end, dt)
        base_readout = _readout_flow(system, t_end, dt, steps)

        if mode == 'trajectory':
            series = []
            for index in system.trajectory_indices:
                label = system.state_labels[index]
                series.append(_series(t, y[:, index], f'{label}(t)'))
            return _plot_data(mode, f'{system.name} — 时域曲线', series,
                              't / s', '', readout=[base_readout,
                                                    f'终点状态：'
                                                    + '，'.join(
                                                        f'{lab}={val:.4g}'
                                                        for lab, val in
                                                        zip(system.state_labels,
                                                            y[-1]))])

        if mode == 'phase':
            series, axes = _phase_series(
                system, params, y, settings.get('projection', 0))
            labels = ('x', 'y', 'z') if axes == 3 else ('x', 'y')
            return _plot_data(mode, f'{system.name} — 相图', series,
                              *labels, axes=axes,
                              readout=[base_readout, f'轨迹点 {len(y)}'])

        if mode == 'poincare':
            states, period = poincare_data(system, params, ic, t_end, dt)
            series = [_series(states[:, 0], states[:, 1], '截面点',
                              style='dots')]
            return _plot_data(
                mode, f'{system.name} — 庞加莱截面', series,
                system.state_labels[0], system.state_labels[1],
                readout=[base_readout,
                         f'驱动周期 T={period:.4f} s，截面点 {len(states)} 个',
                         f'舍弃每个参数下前 {POINCARE_DISCARD:.0%} 的频闪点'])

        if mode == 'lyapunov':
            ts, values = lyapunov_flow(system, params, ic, t_end, dt)
            late = values[len(values) // 2:]
            estimate = float(late.mean())
            series = [_series(ts, values, 'λ(t)'),
                      _series([ts[0], ts[-1]], [0.0, 0.0], 'λ=0',
                              style='ref')]
            return _plot_data(
                mode, f'{system.name} — 最大李雅普诺夫指数', series,
                't / s', 'λ / s⁻¹', legend=True,
                readout=[base_readout,
                         f'λ ≈ {estimate:+.3f} /s（后半段均值）→ '
                         f'{_lyapunov_verdict(estimate)}',
                         f'扰动 ε={LYAPUNOV_EPS:g}，每 0.5 s 重正化'])

        if mode == 'sensitivity':
            base = integrate(system, params, ic, t_end, dt)
            t = base[0]
            shifted = np.array(ic, dtype=float)
            shifted[0] += SENSITIVITY_EPS
            other = integrate(system, params, shifted, t_end, dt)[1]
            distance = np.linalg.norm(other - base[1], axis=1)
            distance = np.maximum(distance, 1e-16)
            estimate = _fit_growth(t, distance)
            series = [_series(t, distance, '|δ(t)|')]
            return _plot_data(
                mode, f'{system.name} — 初值敏感性', series,
                't / s', '|δ(t)|', yscale='log',
                readout=[base_readout,
                         f'初始扰动 ε={SENSITIVITY_EPS:g}，'
                         f'末端距离 {distance[-1]:.3g}',
                         f'增长段拟合 λ ≈ {estimate:+.2f} /s'])

        if mode == 'energy':
            kinetic, potential, total = energy_series(system, params, y)
            drift = float((total.max() - total.min())
                          / max(abs(total.mean()), 1e-12))
            series = [_series(t, total, '总能量 E'),
                      _series(t, kinetic, '动能 T'),
                      _series(t, potential, '势能 V')]
            return _plot_data(
                mode, f'{system.name} — 能量演化', series, 't / s', '能量',
                readout=[base_readout,
                         f'E₀={total[0]:.6g}，相对漂移 {drift:.2e}',
                         f'T∈[{kinetic.min():.3g}, {kinetic.max():.3g}]，'
                         f'V∈[{potential.min():.3g}, {potential.max():.3g}]'])

        raise ValueError(f'未知模式：{mode}')

    # ---- 离散映射 ----
    if mode == 'bifurcation':
        if not system.sweep:
            raise ValueError(f'{system.name} 不支持分岔图')
        sweep_key, lo, hi = system.sweep
        lo = float(settings.get('sweep_lo', lo))
        hi = float(settings.get('sweep_hi', hi))
        count = int(settings.get('sweep_count', 1200))
        transient = int(settings.get('transient', 300))
        keep = int(settings.get('keep', 80))
        parameters, states = bifurcation_data(
            system, params, ic, sweep_key, lo, hi, count, transient, keep)
        series = [_series(parameters, states, '分岔点', style='dots')]
        return _plot_data(
            mode, f'{system.name} — 分岔图（扫描 {sweep_key}）', series,
            sweep_key, system.state_labels[0],
            readout=[f'{sweep_key} ∈ [{lo:g}, {hi:g}]，{count} 个取值',
                     f'每个取值舍弃 {transient} 步暂态，保留 {keep} 步',
                     f'总迭代 {count * (transient + keep)}'])

    n = int(settings.get('n', 200))
    transient = int(settings.get('transient', 0))
    if mode == 'phase':
        n = int(settings.get('n', 4000))
        transient = int(settings.get('transient', 500))
        points = iterate_map(system, params, ic, n, transient)
        series, axes = _phase_series(system, params, points, 0)
        for item in series:
            item['style'] = 'dots'
        return _plot_data(
            mode, f'{system.name} — 吸引子', series,
            *((('x', 'y', 'z') if axes == 3 else ('x', 'y'))),
            axes=axes,
            readout=[f'舍弃 {transient} 步暂态，绘制 {n} 步',
                     f'x ∈ [{points[:, 0].min():.4g}, '
                     f'{points[:, 0].max():.4g}]'])

    if mode == 'trajectory':
        points = iterate_map(system, params, ic, n, transient)
        series = []
        index_axis = np.arange(1, n + 1)
        for index in system.trajectory_indices:
            series.append(_series(index_axis, points[:, index],
                                  f'{system.state_labels[index]}ₙ'))
        return _plot_data(
            mode, f'{system.name} — 迭代序列', series, 'n', '',
            readout=[f'{n} 次迭代（暂态 {transient}）',
                     '末值：' + '，'.join(
                         f'{lab}={val:.6f}'
                         for lab, val in zip(system.state_labels,
                                             points[-1]))])

    if mode == 'lyapunov':
        n = int(settings.get('n', 2000))
        index_axis, values = lyapunov_map(system, params, ic, n)
        late = values[len(values) // 2:]
        estimate = float(late.mean())
        series = [_series(index_axis, values, 'λₙ'),
                  _series([1, n], [0.0, 0.0], 'λ=0', style='ref')]
        return _plot_data(
            mode, f'{system.name} — 最大李雅普诺夫指数', series,
            'n', 'λ', readout=[f'迭代 {n} 步，每步重正化（ε={LYAPUNOV_EPS:g}）',
                               f'λ ≈ {estimate:+.4f} → '
                               f'{_lyapunov_verdict(estimate)}'])

    if mode == 'cobweb':
        n = int(settings.get('n', 40))
        span, curve, xs, ys, final = cobweb_data(
            system, params, ic, n)
        series = [_series(span, curve, 'f(x)'),
                  _series([0.0, 1.0], [0.0, 1.0], 'y=x', style='ref'),
                  _series(xs, ys, f'迭代 {n} 步')]
        return _plot_data(
            mode, f'{system.name} — 蛛网图', series, 'xₙ', 'xₙ₊₁',
            readout=[f'x₀={float(np.asarray(ic)[0]):g}，迭代 {n} 步',
                     f'末值 xₙ={final:.6f}'])

    raise ValueError(f'未知模式：{mode}')


def _fit_growth(t, distance):
    """在指数增长窗口内对 ln|δ| 做最小二乘，返回增长率估计。"""
    mask = (distance > 10 * SENSITIVITY_EPS)
    if mask.sum() >= 8:
        tail = np.zeros_like(mask)
        tail[np.argmax(mask):] = True
        mask = mask & tail
        tt = t[mask]
        yy = np.log(distance[mask])
        slope = float(np.polyfit(tt, yy, 1)[0])
        if math.isfinite(slope):
            return slope
    return 0.0


def _self_test():
    count = 0

    def check(condition, message):
        nonlocal count
        count += 1
        print(f"[{'OK' if condition else 'FAIL'}] {message}")
        if not condition:
            raise AssertionError(message)

    check(len(SYSTEMS) == 9 and len(SYSTEM_BY_KEY) == 9, '注册 9 个唯一系统')
    check(len(FAMILIES) == 4, '四个系统族')
    check(all(set(system.modes) <= set(MODES) for system in SYSTEMS),
          '所有模式均有中文标签')
    check(all(system.default_mode in system.modes for system in SYSTEMS),
          '默认模式在支持列表内')

    pendulum = SYSTEM_BY_KEY['pendulum']
    params = default_params(pendulum)
    period = 2 * math.pi * math.sqrt(params['L'] / params['g'])
    t, y = integrate(pendulum, params, (0.01, 0.0), period, 0.001)
    check(abs(y[-1, 0] - 0.01) < 2e-3 and abs(y[-1, 1]) < 2e-3,
          '小角度单摆周期与解析解一致')

    t, y = integrate(pendulum, params, (2.0, 0.0), 20.0, 0.005)
    kinetic, potential, total = energy_series(pendulum, params, y)
    drift = (total.max() - total.min()) / abs(total.mean())
    check(drift < 1e-6, '无阻尼单摆能量守恒（RK4 漂移 < 1e-6）')
    check(np.allclose(kinetic + potential, total), '能量分量可直接相加')

    animation = animation_data(pendulum, params, (2.0, 0.0), 12.0, 0.005,
                               max_frames=300)
    check(animation['kind'] == 'animation'
          and animation['joints'].shape[1:] == (2, 2), '单摆动画关节形状')
    check(np.allclose(np.hypot(animation['joints'][:, 1, 0],
                               animation['joints'][:, 1, 1]),
                      params['L']), '单摆摆杆长度恒为 L')

    double = SYSTEM_BY_KEY['double']
    dparams = default_params(double)
    t, y = integrate(double, dparams, double.ic, 20.0, 0.002)
    kinetic, potential, total = energy_series(double, dparams, y)
    drift = (total.max() - total.min()) / abs(total.mean())
    check(drift < 1e-4, '双摆能量守恒（RK4 相对漂移 < 1e-4）')
    check(np.all(np.isfinite(y)), '双摆轨迹 20 s 内有界')
    danim = animation_data(double, dparams, double.ic, 8.0, 0.002,
                           max_frames=240)
    check(danim['joints'].shape[1:] == (3, 2)
          and danim['rods'] == ((0, 1), (1, 2)), '双摆动画含三关节点')

    driven = SYSTEM_BY_KEY['driven']
    fparams = default_params(driven)
    ts, values = lyapunov_flow(driven, fparams, driven.ic, 120.0, 0.01)
    check(values[-len(values) // 2:].mean() > 0.05, '受迫摆默认参数混沌（λ>0）')
    states, period = poincare_data(driven, fparams, driven.ic, 120.0, 0.01)
    check(len(states) >= 5 and np.all(np.abs(states[:, 0]) <= np.pi + 1e-9),
          '庞加莱频闪点数量与角度包裹')
    check(abs(period - 2 * math.pi) < 1e-9, '驱动周期与 Ω 一致')

    duffing = SYSTEM_BY_KEY['duffing']
    dparams = default_params(duffing)
    ts, values = lyapunov_flow(duffing, dparams, duffing.ic, 150.0, 0.01)
    check(values[-len(values) // 2:].mean() > 0.03, '杜芬振子默认参数混沌')

    vdp = SYSTEM_BY_KEY['vdp']
    vparams = default_params(vdp)
    ts, values = lyapunov_flow(vdp, vparams, vdp.ic, 80.0, 0.01)
    estimate = values[-len(values) // 2:].mean()
    check(abs(estimate) < 0.05, '范德波尔极限环指数趋近 0')
    check(_lyapunov_verdict(0.5) == '混沌'
          and _lyapunov_verdict(0.02) == '临界/周期'
          and _lyapunov_verdict(-0.1) == '稳定收敛',
          '李雅普诺夫判定阈值一致')
    t, y = integrate(vdp, vparams, vdp.ic, 60.0, 0.01)
    check(abs(y[:, 0]).max() < 3.0, '范德波尔极限环有界')

    lorenz = SYSTEM_BY_KEY['lorenz']
    lparams = default_params(lorenz)
    ts, values = lyapunov_flow(lorenz, lparams, lorenz.ic, 40.0, 0.005)
    check(values[-len(values) // 2:].mean() > 0.5, '洛伦兹指数 λ≈0.8')
    t, y = integrate(lorenz, lparams, lorenz.ic, 30.0, 0.005)
    check(np.abs(y).max() < 100, '洛伦兹轨迹有界')

    rossler = SYSTEM_BY_KEY['rossler']
    rparams = default_params(rossler)
    ts, values = lyapunov_flow(rossler, rparams, rossler.ic, 200.0, 0.01)
    check(values[-len(values) // 2:].mean() > 0.02, '罗斯勒指数为正')

    logistic = SYSTEM_BY_KEY['logistic']
    rparams = {'r': 2.8}
    points = iterate_map(logistic, rparams, (0.3,), 220, 80)
    check(np.ptp(points[-20:, 0]) < 1e-6, '逻辑斯蒂 r=2.8 收敛到不动点')
    rparams = {'r': 3.2}
    points = iterate_map(logistic, rparams, (0.3,), 220, 80)
    check(np.ptp(points[-20:, 0]) > 0.2, '逻辑斯蒂 r=3.2 为二周期')
    idx, values = lyapunov_map(logistic, {'r': 3.9}, (0.3,), 1200)
    late = values[len(values) // 2:].mean()
    check(late > 0.3, '逻辑斯蒂 r=3.9 指数为正')
    idx, values = lyapunov_map(logistic, {'r': 2.5}, (0.3,), 600)
    check(values[-1] < 0.0, '逻辑斯蒂 r=2.5 指数为负')
    parameters, states = bifurcation_data(
        logistic, {'r': 3.9}, (0.3,), 'r', 3.0, 3.6, 200, 100, 40)
    check(len(parameters) == 200 * 40 and np.all(np.diff(parameters) >= 0)
          and states.min() > 0 and states.max() < 1, '分岔图参数有序且状态有界')
    span, curve, xs, ys, final = cobweb_data(logistic, {'r': 3.9}, (0.3,), 30)
    on_curve = np.allclose(ys[1::2], 3.9 * xs[1::2] * (1 - xs[1::2]))
    check(len(xs) == 1 + 2 * 30 and xs[-1] == final and on_curve
          and np.allclose(ys[2::2], xs[2::2]),
          '蛛网折线顶点落在映射曲线与对角线上')

    henon = SYSTEM_BY_KEY['henon']
    hparams = default_params(henon)
    points = iterate_map(henon, hparams, henon.ic, 5000, 500)
    check(np.abs(points[:, 0]).max() < 1.5 and np.abs(points[:, 1]).max() < 0.5,
          '海诺吸引子有界')
    idx, values = lyapunov_map(henon, hparams, henon.ic, 3000)
    check(values[-len(values) // 2:].mean() > 0.2, '海诺映射指数为正')
    parameters, states = bifurcation_data(
        henon, hparams, henon.ic, 'a', 0.8, 1.2, 100, 60, 20)
    check(len(parameters) == 2000, '海诺分岔图点数正确')

    for system in SYSTEMS:
        settings = {}
        if system.kind == 'flow':
            settings = {'t_end': 1.0, 'dt': 0.01}
        elif system.sweep and system.default_mode == 'bifurcation':
            settings = {'sweep_count': 50, 'transient': 40, 'keep': 10}
        else:
            settings = {'n': 60, 'transient': 10}
        if system.default_mode == 'animation':
            settings = {'t_end': 1.0, 'dt': system.dt, 'max_frames': 60}
        data = compute(system, default_params(system), system.ic,
                       system.default_mode, settings)
        check(data['kind'] in ('plot', 'animation'), f'{system.name} 默认模式可计算')

    try:
        integrate(pendulum, params, (1.0, 0.0), 10.0, 0.0)
    except ValueError:
        check(True, '零步长给出明确错误')
    else:
        check(False, '零步长给出明确错误')
    try:
        compute(pendulum, params, (1.0, 0.0), 'cobweb')
    except ValueError:
        check(True, '不支持的模式给出明确错误')
    else:
        check(False, '不支持的模式给出明确错误')
    try:
        iterate_map(logistic, {'r': 3.9}, (1.2,), 10)
    except ValueError:
        check(True, '逻辑斯蒂初始值越界给出明确错误')
    else:
        check(False, '逻辑斯蒂初始值越界给出明确错误')

    print(f'DYNSYS_SELFTEST_OK {count}')


if __name__ == '__main__':
    _self_test()
