"""多体引力仿真核心：Newton 引力、Velocity Verlet、预设系统与守恒量诊断。"""

TOOL_INFO = {
    'desc': '多体引力系统仿真：2D/3D 轨道、三体特解、随机系统与守恒量诊断',
    'features': [
        'Velocity Verlet 积分与可选 Plummer 软化',
        '太阳系、三体特解、双星、层级系统、小行星与星系预设',
        '惯性/质心/任意星体参考系与可配置轨迹',
        '逐星体参考缩放与覆盖至冥王星的全太阳系显示',
        '稳定多体预设与覆盖完整轨道的默认坐标范围',
        '总能量、动量、角动量、质心和能量漂移诊断',
        '可复现随机多体生成与核心自测',
    ],
    'requires': ['numpy'],
}

from collections import deque
from dataclasses import dataclass, field

import numpy as np


G = 4.0 * np.pi**2
AU_KM = 1.496e8
YEAR_S = 3.156e7
MIN_DISTANCE = 1e-12

PALETTE = (
    '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
    '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf',
    '#4ecdc4', '#ffe66d',
)


@dataclass
class Body:
    name: str = 'Body'
    mass: float = 1.0
    position: np.ndarray = field(default_factory=lambda: np.zeros(3))
    velocity: np.ndarray = field(default_factory=lambda: np.zeros(3))
    color: str = '#1f77b4'
    trail_length: int = 800
    marker_size: float = 22.0
    ref_name: str = ''
    draw_scale: float = 1.0

    def __post_init__(self):
        self.name = str(self.name).strip()
        if not self.name:
            raise ValueError('星体名称不能为空')
        self.mass = float(self.mass)
        if not np.isfinite(self.mass) or self.mass < 0:
            raise ValueError('质量必须为有限非负数')
        self.position = np.asarray(self.position, dtype=float).reshape(3).copy()
        self.velocity = np.asarray(self.velocity, dtype=float).reshape(3).copy()
        if not np.all(np.isfinite(self.position)) \
                or not np.all(np.isfinite(self.velocity)):
            raise ValueError('位置和速度必须为有限数值')
        self.color = str(self.color)
        self.trail_length = int(self.trail_length)
        if self.trail_length < 0:
            raise ValueError('轨迹长度不能为负数')
        self.marker_size = float(self.marker_size)
        if not np.isfinite(self.marker_size) or self.marker_size <= 0:
            raise ValueError('显示大小必须为正数')
        self.ref_name = str(self.ref_name).strip()
        self.draw_scale = float(self.draw_scale)
        if not np.isfinite(self.draw_scale) or self.draw_scale <= 0:
            raise ValueError('显示缩放必须为有限正数')

    def copy(self):
        return Body(self.name, self.mass, self.position, self.velocity,
                    self.color, self.trail_length, self.marker_size,
                    self.ref_name, self.draw_scale)

    def summary(self):
        radius = np.linalg.norm(self.position)
        speed = np.linalg.norm(self.velocity)
        return f'{self.name}  m={self.mass:.4g}  r={radius:.4g}  v={speed:.4g}'

    def state_dict(self):
        return {
            'name': self.name,
            'mass': self.mass,
            'position': self.position.tolist(),
            'velocity': self.velocity.tolist(),
            'color': self.color,
            'trail_length': self.trail_length,
            'marker_size': self.marker_size,
            'ref_name': self.ref_name,
            'draw_scale': self.draw_scale,
        }

    @classmethod
    def from_state(cls, state):
        return cls(
            name=state['name'], mass=state['mass'],
            position=state['position'], velocity=state['velocity'],
            color=state.get('color', '#1f77b4'),
            trail_length=state.get('trail_length', 800),
            marker_size=state.get('marker_size', 22.0),
            ref_name=state.get('ref_name', ''),
            draw_scale=state.get('draw_scale', 1.0),
        )


class Simulation:
    def __init__(self, bodies=None, g=G, softening=0.0):
        self.g = float(g)
        self.softening = float(softening)
        if not np.isfinite(self.g) or self.g < 0:
            raise ValueError('引力常数必须为有限非负数')
        if not np.isfinite(self.softening) or self.softening < 0:
            raise ValueError('软化长度必须为有限非负数')
        self.bodies = [body.copy() for body in (bodies or [])]
        self.time = 0.0
        self.steps = 0
        self._rebuild_arrays()
        self._resize_history()
        self.clear_trails()
        self._update_accelerations()
        self.save_initial()

    def _rebuild_arrays(self):
        count = len(self.bodies)
        self.masses = np.asarray([b.mass for b in self.bodies], dtype=float)
        if count:
            self.positions = np.vstack([b.position for b in self.bodies])
            self.velocities = np.vstack([b.velocity for b in self.bodies])
        else:
            self.positions = np.empty((0, 3), dtype=float)
            self.velocities = np.empty((0, 3), dtype=float)
        for body, position, velocity in zip(
                self.bodies, self.positions, self.velocities):
            body.position = position
            body.velocity = velocity
        self.accelerations = np.zeros((count, 3), dtype=float)

    def _resize_history(self):
        capacity = max([b.trail_length for b in self.bodies] + [1])
        self.frames = deque(maxlen=capacity)
        self.frame_times = deque(maxlen=capacity)
        self._states = deque(maxlen=capacity)

    def _record_frame(self):
        self.frames.append(self.positions.copy())
        self.frame_times.append(self.time)

    def _record_state(self):
        self._states.append((self.positions.copy(), self.velocities.copy(),
                             self.time, self.steps))

    def clear_trails(self):
        self.frames.clear()
        self.frame_times.clear()
        self._states.clear()
        self._record_frame()
        self._record_state()

    def compute_accelerations(self, positions=None):
        positions = self.positions if positions is None else positions
        count = len(self.bodies)
        if count < 2:
            return np.zeros((count, 3), dtype=float)
        delta = positions[None, :, :] - positions[:, None, :]
        distance2 = np.einsum('ijk,ijk->ij', delta, delta)
        if self.softening:
            distance2 += self.softening**2
        distance2 = np.maximum(distance2, MIN_DISTANCE**2)
        np.fill_diagonal(distance2, np.inf)
        inverse3 = distance2**-1.5
        weighted = self.masses[None, :, None] * inverse3[:, :, None]
        return self.g * np.sum(delta * weighted, axis=1)

    def _update_accelerations(self):
        self.accelerations = self.compute_accelerations()

    def refresh(self):
        self._rebuild_arrays()
        self._resize_history()
        self.clear_trails()
        self._update_accelerations()

    def step(self, dt):
        dt = float(dt)
        if not np.isfinite(dt) or dt <= 0:
            raise ValueError('时间步长必须为正数')
        old_accelerations = self.accelerations
        new_positions = (self.positions + self.velocities * dt
                         + 0.5 * old_accelerations * dt**2)
        new_accelerations = self.compute_accelerations(new_positions)
        new_velocities = (self.velocities
                          + 0.5 * (old_accelerations + new_accelerations) * dt)
        if not np.all(np.isfinite(new_positions)) \
                or not np.all(np.isfinite(new_velocities)):
            raise FloatingPointError('仿真状态失去有限性，请减小步长或检查初始条件')
        self.positions[:] = new_positions
        self.velocities[:] = new_velocities
        self.accelerations = new_accelerations
        self.time += dt
        self.steps += 1
        self._record_frame()
        self._record_state()

    def can_step_back(self):
        return len(self._states) > 1

    def step_back(self):
        if not self.can_step_back():
            return False
        self._states.pop()
        self.frames.pop()
        self.frame_times.pop()
        positions, velocities, self.time, self.steps = self._states[-1]
        self.positions[:] = positions
        self.velocities[:] = velocities
        self.accelerations = self.compute_accelerations()
        return True

    def history_bounds(self):
        if not self._states:
            return self.steps, self.steps
        return self._states[0][3], self._states[-1][3]

    def seek_step(self, step):
        if not self._states:
            return False
        low, high = self.history_bounds()
        target = max(low, min(high, int(round(step))))
        index = target - low
        positions, velocities, self.time, self.steps = self._states[index]
        self.positions[:] = positions
        self.velocities[:] = velocities
        self.accelerations = self.compute_accelerations()
        while len(self._states) > index + 1:
            self._states.pop()
            self.frames.pop()
            self.frame_times.pop()
        return True

    def advance(self, dt, steps):
        steps = int(steps)
        if steps < 0:
            raise ValueError('步数不能为负数')
        for _ in range(steps):
            self.step(dt)

    def body_history(self, index, length=None):
        if not self.frames:
            return self.positions[index:index + 1].copy()
        limit = self.bodies[index].trail_length if length is None else int(length)
        limit = max(1, min(limit, len(self.frames)))
        selected = list(self.frames)[-limit:]
        return np.asarray([frame[index] for frame in selected])

    def center_of_mass_history(self, length=None):
        if not self.frames:
            return self.center_of_mass()[0][None, :]
        limit = len(self.frames) if length is None else max(1, int(length))
        selected = list(self.frames)[-min(limit, len(self.frames)):]
        total = self.masses.sum()
        if total <= 0:
            return np.zeros((len(selected), 3))
        return np.asarray([np.sum(frame * self.masses[:, None], axis=0) / total
                           for frame in selected])

    def _display_reference_index(self, index):
        name = self.bodies[index].ref_name
        if not name:
            return None
        return next((candidate for candidate, body in enumerate(self.bodies)
                     if candidate != index and body.name == name), None)

    def display_positions(self):
        displayed = self.positions.copy()
        for index, body in enumerate(self.bodies):
            reference = self._display_reference_index(index)
            if reference is not None:
                origin = self.positions[reference]
                displayed[index] = origin + (displayed[index] - origin) * body.draw_scale
        return displayed

    def display_history(self, index):
        trail = self.body_history(index)
        reference = self._display_reference_index(index)
        if reference is None or self.bodies[index].draw_scale == 1.0:
            return trail
        selected = list(self.frames)[-len(trail):]
        if not selected:
            return trail
        reference_trail = np.asarray([frame[reference] for frame in selected])
        scale = self.bodies[index].draw_scale
        return reference_trail + (trail - reference_trail) * scale

    def _rename_references(self, old_name, new_name):
        if not old_name or old_name == new_name:
            return
        for body in self.bodies:
            if body.ref_name == old_name:
                body.ref_name = new_name
        for state in self._initial_states:
            if state['ref_name'] == old_name:
                state['ref_name'] = new_name

    def save_initial(self):
        self._initial_states = [body.state_dict() for body in self.bodies]

    def reset(self):
        self.bodies = [Body.from_state(state) for state in self._initial_states]
        self.time = 0.0
        self.steps = 0
        self._rebuild_arrays()
        self._resize_history()
        self.clear_trails()
        self._update_accelerations()

    def add_body(self, body):
        self.bodies.append(body.copy())
        self.refresh()
        self.save_initial()

    def update_body(self, index, body):
        old_name = self.bodies[index].name
        updated = body.copy()
        if updated.ref_name == updated.name:
            updated.ref_name = ''
        self.bodies[index] = updated
        self._rename_references(old_name, updated.name)
        self.refresh()
        self.save_initial()

    def update_display(self, index, body):
        current = self.bodies[index]
        updated = body.copy()
        old_name = current.name
        current.name = updated.name
        current.color = updated.color
        current.marker_size = updated.marker_size
        current.ref_name = ('' if updated.ref_name == updated.name
                            else updated.ref_name)
        current.draw_scale = updated.draw_scale
        state = self._initial_states[index]
        state.update(name=current.name, color=current.color,
                     marker_size=current.marker_size, ref_name=current.ref_name,
                     draw_scale=current.draw_scale)
        self._rename_references(old_name, current.name)

    def remove_body(self, index):
        name = self.bodies[index].name
        del self.bodies[index]
        self._rename_references(name, '')
        self.refresh()
        self.save_initial()

    def kinetic_energy(self):
        return float(0.5 * np.sum(self.masses[:, None] * self.velocities**2))

    def potential_energy(self):
        count = len(self.bodies)
        if count < 2:
            return 0.0
        i, j = np.triu_indices(count, 1)
        delta = self.positions[j] - self.positions[i]
        distance2 = np.einsum('ij,ij->i', delta, delta)
        if self.softening:
            distance2 += self.softening**2
        distance = np.sqrt(np.maximum(distance2, MIN_DISTANCE**2))
        return float(-self.g * np.sum(self.masses[i] * self.masses[j] / distance))

    def energy(self):
        return self.kinetic_energy() + self.potential_energy()

    def momentum(self):
        return np.sum(self.masses[:, None] * self.velocities, axis=0)

    def angular_momentum(self):
        return np.sum(self.masses[:, None] * np.cross(self.positions, self.velocities),
                      axis=0)

    def center_of_mass(self):
        total = self.masses.sum()
        if total <= 0:
            return np.zeros(3), np.zeros(3)
        position = np.sum(self.masses[:, None] * self.positions, axis=0) / total
        velocity = np.sum(self.masses[:, None] * self.velocities, axis=0) / total
        return position, velocity

    def minimum_separation(self):
        if len(self.bodies) < 2:
            return float('inf')
        i, j = np.triu_indices(len(self.bodies), 1)
        return float(np.min(np.linalg.norm(self.positions[j] - self.positions[i],
                                           axis=1)))

    def is_finite(self):
        return bool(np.all(np.isfinite(self.positions))
                    and np.all(np.isfinite(self.velocities))
                    and np.isfinite(self.energy()))

    def state_dict(self):
        return {
            'g': self.g,
            'softening': self.softening,
            'time': self.time,
            'steps': self.steps,
            'bodies': [body.state_dict() for body in self.bodies],
        }

    @classmethod
    def from_state(cls, state):
        simulation = cls(
            [Body.from_state(item) for item in state['bodies']],
            g=state.get('g', G), softening=state.get('softening', 0.0),
        )
        simulation.time = float(state.get('time', 0.0))
        simulation.steps = int(state.get('steps', 0))
        simulation.clear_trails()
        return simulation


def _balance(bodies):
    total = sum(body.mass for body in bodies)
    if total <= 0:
        return bodies
    center = sum((body.mass * body.position for body in bodies),
                 np.zeros(3)) / total
    velocity = sum((body.mass * body.velocity for body in bodies),
                   np.zeros(3)) / total
    for body in bodies:
        body.position -= center
        body.velocity -= velocity
    return bodies


def _orbital_tangent(angle, inclination=0.0):
    theta = np.radians(angle)
    inc = np.radians(inclination)
    return np.array([
        -np.sin(theta),
        np.cos(theta) * np.cos(inc),
        np.cos(theta) * np.sin(inc),
    ])


def _orbit(name, mass, radius, angle=0.0, central_mass=1.0,
           inclination=0.0, color='#1f77b4', trail=1000, marker=18):
    radius = float(radius)
    central_mass = float(central_mass)
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError('轨道半径必须为正数')
    if not np.isfinite(central_mass) or central_mass < 0:
        raise ValueError('中心质量必须为有限非负数')
    theta = np.radians(angle)
    inc = np.radians(inclination)
    radial = np.array([
        np.cos(theta),
        np.sin(theta) * np.cos(inc),
        np.sin(theta) * np.sin(inc),
    ])
    speed = np.sqrt(G * central_mass / radius)
    return Body(name, mass, radius * radial,
                speed * _orbital_tangent(angle, inclination),
                color, trail, marker)


def _binary(mass_a, mass_b, separation, prefix='A', trail=1000):
    total = mass_a + mass_b
    relative_speed = np.sqrt(G * total / separation)
    speed_a = relative_speed * mass_b / total
    speed_b = relative_speed * mass_a / total
    return _balance([
        Body(f'{prefix}A', mass_a, [-separation * mass_b / total, 0, 0],
             [0, -speed_a, 0], '#ff6b6b', trail, 28),
        Body(f'{prefix}B', mass_b, [separation * mass_a / total, 0, 0],
             [0, speed_b, 0], '#4ecdc4', trail, 26),
    ])


def _central(name='太阳', mass=1.0, color='#ffd700', trail=1400, marker=34):
    return Body(name, mass, [0, 0, 0], [0, 0, 0], color, trail, marker)


def _figure_eight():
    scale = np.sqrt(G)
    x, y = 0.97058482610697405, 0.24320679534378919
    u, v = 0.46605475861996976, 0.4322496357848401
    return [
        Body('A', 1.0, [-x, y, 0], scale * np.array([u, v, 0]),
             '#ff6b6b', 1800, 24),
        Body('B', 1.0, [x, -y, 0], scale * np.array([u, v, 0]),
             '#4ecdc4', 1800, 24),
        Body('C', 1.0, [0, 0, 0], scale * np.array([-2 * u, -2 * v, 0]),
             '#ffe66d', 1800, 24),
    ]


def _equilateral():
    speed = np.sqrt(G / np.sqrt(3.0))
    return [
        Body('A', 1.0, [1, 0, 0], [0, speed, 0], '#ff6b6b', 1600, 24),
        Body('B', 1.0, [-0.5, np.sqrt(3) / 2, 0],
             [-speed * np.sqrt(3) / 2, -speed / 2, 0], '#4ecdc4', 1600, 24),
        Body('C', 1.0, [-0.5, -np.sqrt(3) / 2, 0],
             [speed * np.sqrt(3) / 2, -speed / 2, 0], '#ffe66d', 1600, 24),
    ]


def _euler():
    speed = np.sqrt(1.25 * G)
    return [
        Body('A', 1.0, [-1, 0, 0], [0, -speed, 0], '#ff6b6b', 1400, 24),
        Body('B', 1.0, [0, 0, 0], [0, 0, 0], '#4ecdc4', 1400, 24),
        Body('C', 1.0, [1, 0, 0], [0, speed, 0], '#ffe66d', 1400, 24),
    ]


def _solar_system(three_d=False):
    inclinations = (7.0, 3.4, 0.0, 1.85, 1.3, 2.49) if three_d else (0,) * 6
    planets = [
        ('水星', 1.660e-7, 0.387, 0, '#a0a0a0', 14),
        ('金星', 2.447e-6, 0.723, 45, '#e8cd64', 18),
        ('地球', 3.003e-6, 1.000, 90, '#4a90d9', 20),
        ('火星', 3.227e-7, 1.524, 135, '#c1440e', 16),
        ('木星', 9.545e-4, 5.203, 180, '#c88b3a', 28),
        ('土星', 2.858e-4, 9.537, 225, '#e8d5a3', 26),
    ]
    bodies = [_central()]
    for (name, mass, radius, angle, color, marker), inc in zip(planets, inclinations):
        bodies.append(_orbit(name, mass, radius, angle, 1.0, inc, color,
                             1600, marker))
    return _balance(bodies)


def _sun_earth_moon():
    earth_speed = np.sqrt(G)
    moon_speed = np.sqrt(G * 3.003e-6 / 0.00257)
    moon = Body('月球', 3.694e-8, [1.00257, 0, 0],
                [0, earth_speed + moon_speed, 0], '#c0c0c0', 900, 14)
    moon.ref_name = '地球'
    moon.draw_scale = 40.0
    return _balance([
        _central(),
        Body('地球', 3.003e-6, [1, 0, 0], [0, earth_speed, 0],
             '#4a90d9', 1800, 22),
        moon,
    ])


def _sun_earth_mars():
    return _balance([
        _central(),
        _orbit('地球', 3.003e-6, 1.0, 0, 1, 0, '#4a90d9', 1800, 22),
        _orbit('火星', 3.227e-7, 1.524, 120, 1, 0, '#c1440e', 1800, 18),
    ])


def _hot_jupiter():
    star, planet = _binary(1.0, 0.01, 0.05, '', trail=1800)
    star.name = '恒星'
    star.color = '#ffd700'
    star.marker_size = 40
    planet.name = '热木星'
    planet.color = '#ff6b6b'
    planet.marker_size = 26
    return [star, planet]


def _resonant_planets():
    outer_radius = 2.0**(2.0 / 3.0)
    return _balance([
        _central(),
        _orbit('内行星', 1e-4, 1.0, 0, 1, 0, '#4a90d9', 1800, 20),
        _orbit('外行星', 1e-4, outer_radius, 180, 1, 0, '#ff7f0e', 1800, 22),
    ])


def _five_planets():
    bodies = [_central()]
    for index, (radius, angle, color) in enumerate((
            (1.0, 0, '#4a90d9'), (1.8, 72, '#e8cd64'),
            (3.2, 144, '#c1440e'), (5.8, 216, '#9467bd'))):
        bodies.append(_orbit(f'行星{index + 1}', 1e-4, radius, angle, 1, 0,
                             color, 2000, 16 + index * 2))
    return _balance(bodies)


def _binary_double_planets():
    binary = _binary(0.5, 0.5, 1.0, '恒星', trail=2000)
    planets = [
        Body('内行星', 1e-4, [3, 0, 0], [0, np.sqrt(G / 3), 0],
             '#4a90d9', 2000, 18),
        Body('外行星', 1e-4, [6, 0, 0], [0, np.sqrt(G / 6), 0],
             '#c1440e', 2000, 20),
    ]
    return _balance(binary + planets)


def _full_solar_system(three_d=False):
    inclinations = ((7.0, 3.4, 0.0, 1.85, 1.3, 2.49, 0.77, 1.77, 17.16)
                    if three_d else (0.0,) * 9)
    planets = [
        ('水星', 1.660e-7, 0.387, 0, '#a0a0a0', 14),
        ('金星', 2.447e-6, 0.723, 45, '#e8cd64', 18),
        ('地球', 3.003e-6, 1.000, 90, '#4a90d9', 20),
        ('火星', 3.227e-7, 1.524, 135, '#c1440e', 16),
        ('木星', 9.545e-4, 5.203, 180, '#c88b3a', 28),
        ('土星', 2.858e-4, 9.537, 225, '#e8d5a3', 26),
        ('天王星', 4.366e-5, 19.191, 315, '#7fc8d8', 22),
        ('海王星', 5.151e-5, 30.069, 0, '#4169e1', 22),
        ('冥王星', 6.55e-9, 39.482, 135, '#b0a0a8', 14),
    ]
    scales = {'水星': 8.0, '金星': 5.0, '地球': 4.0, '火星': 3.0}
    bodies = [_central(trail=5000)]
    for (name, mass, radius, angle, color, marker), inc in zip(planets, inclinations):
        body = _orbit(name, mass, radius, angle, 1.0, inc, color, 5000, marker)
        body.ref_name = '太阳'
        body.draw_scale = scales.get(name, 1.0)
        bodies.append(body)
    return _balance(bodies)


def _hierarchical_triple():
    binary = _binary(1.0, 1.0, 0.5, '恒星')
    planet = Body('行星', 1e-3, [6, 0, 0], [0, np.sqrt(G * 2 / 6), 0],
                  '#4a90d9', 1800, 18)
    return _balance(binary + [planet])


def _binary_with_planet():
    binary = _binary(0.5, 0.6, 0.8, '恒星')
    planet = Body('行星', 1e-3, [5, 0, 0], [0, np.sqrt(G * 1.1 / 5), 0],
                  '#4a90d9', 1800, 18)
    return _balance(binary + [planet])


def _four_body_hierarchy():
    binary = _binary(1.0, 0.6, 0.4, '恒星')
    planets = [
        Body('行星1', 1e-3, [3, 0, 0], [0, np.sqrt(G * 1.6 / 3), 0],
             '#4a90d9', 1600, 17),
        Body('行星2', 1e-3, [6, 0, 0], [0, np.sqrt(G * 1.6 / 6), 0],
             '#c1440e', 1600, 17),
    ]
    return _balance(binary + planets)


def _trojans():
    return _balance([
        _central(),
        _orbit('木星', 9.545e-4, 5.2, 0, 1, 0, '#c88b3a', 1800, 26),
        _orbit('L4 特洛伊', 1e-8, 5.2, 60, 1, 0, '#a0a0a0', 1400, 12),
        _orbit('L5 特洛伊', 1e-8, 5.2, -60, 1, 0, '#808080', 1400, 12),
    ])


def _asteroid_belt():
    bodies = [
        _central(),
        _orbit('木星', 9.545e-4, 5.2, 0, 1, 0, '#c88b3a', 1600, 26),
    ]
    for index, (name, radius, angle, inc) in enumerate((
            ('谷神星', 2.77, 45, 5), ('智神星', 2.77, 135, 7),
            ('婚神星', 2.67, 225, 3), ('灶神星', 2.36, 315, 2))):
        bodies.append(_orbit(name, 1e-9, radius, angle, 1, inc,
                             PALETTE[index + 3], 1300, 12))
    return _balance(bodies)


def _galaxy_encounter():
    bodies = []
    for prefix, mass, center, velocity, phase, color in (
            ('银河', 8.0, [-1.8, -0.5, 0], [0, 1.35, 0.15], 0, '#ffd700'),
            ('大麦', 5.0, [1.8, 0.5, 0], [0, -1.35, -0.15], 35, '#ff8c69')):
        center = np.asarray(center, dtype=float)
        velocity = np.asarray(velocity, dtype=float)
        bodies.append(Body(prefix, mass, center, velocity, color, 1600, 36))
        for index in range(6):
            radius = 0.32 + 0.11 * index
            angle = np.radians(phase + index * 60)
            inc = np.radians(8 * (-1)**index)
            radial = np.array([
                np.cos(angle), np.sin(angle) * np.cos(inc),
                np.sin(angle) * np.sin(inc),
            ])
            tangent = np.array([
                -np.sin(angle), np.cos(angle) * np.cos(inc),
                np.cos(angle) * np.sin(inc),
            ])
            speed = np.sqrt(G * mass / radius)
            bodies.append(Body(
                f'{prefix}{index + 1}', 1e-4,
                center + radius * radial,
                velocity + speed * tangent,
                PALETTE[(index + 2) % len(PALETTE)], 1000, 11,
            ))
    return _balance(bodies)


def _cluster():
    bodies = [_central('核心', 4.0, '#ffd700', 1600, 38)]
    for index in range(12):
        radius = 0.8 + 0.28 * (index // 6)
        angle = 2 * np.pi * (index % 6) / 6 + 0.17 * (index // 6)
        inc = np.radians(18 * (-1)**index)
        position = radius * np.array([
            np.cos(angle), np.sin(angle) * np.cos(inc),
            np.sin(angle) * np.sin(inc),
        ])
        tangent = np.array([
            -np.sin(angle), np.cos(angle) * np.cos(inc),
            np.cos(angle) * np.sin(inc),
        ])
        bodies.append(Body(
            f'恒星{index + 1}', 0.08 + 0.01 * (index % 3), position,
            np.sqrt(G * 4.0 / radius) * tangent,
            PALETTE[index % len(PALETTE)], 1100, 13,
        ))
    return _balance(bodies)


SYSTEM_PRESETS = {
    '太阳系(2D)': _solar_system(False),
    '太阳系(3D)': _solar_system(True),
    '太阳系全景(2D)': _full_solar_system(False),
    '太阳系全景(3D)': _full_solar_system(True),
    '日地月': _sun_earth_moon(),
    '日地火': _sun_earth_mars(),
    '热木星': _hot_jupiter(),
    '共振轨道': _resonant_planets(),
    '五星系统': _five_planets(),
    '双星双行星': _binary_double_planets(),
    '内行星': _balance([
        _central(),
        _orbit('水星', 1.660e-7, 0.387, 0, 1, 0, '#a0a0a0', 1600, 14),
        _orbit('金星', 2.447e-6, 0.723, 120, 1, 0, '#e8cd64', 1600, 18),
        _orbit('地球', 3.003e-6, 1.0, 240, 1, 0, '#4a90d9', 1600, 20),
    ]),
    '日木特洛伊': _trojans(),
    'Figure-8': _figure_eight(),
    'Euler 共线': _euler(),
    'Lagrange 等边': _equilateral(),
    '双星系统': _binary(1.0, 1.0, 1.2),
    '恒星-行星': _balance([
        _central(),
        _orbit('行星', 1e-3, 1.0, 0, 1, 0, '#4a90d9', 1400, 20),
    ]),
    '层级三体': _hierarchical_triple(),
    '双星+行星': _binary_with_planet(),
    '恒星+双行星': _balance([
        _central(),
        _orbit('内行星', 1e-3, 1.0, 0, 1, 0, '#4a90d9', 1600, 18),
        _orbit('外行星', 1e-3, 2.5, 180, 1, 0, '#c1440e', 1600, 18),
    ]),
    '四体层级': _four_body_hierarchy(),
    '小行星带': _asteroid_belt(),
    '彗星轨道': _balance([
        _central(),
        Body('哈雷', 1e-10, [0.586, 0, 0], [0, 10.3, 0],
             '#00bfff', 2200, 14),
    ]),
    '星系相遇': _galaxy_encounter(),
    '球状星团': _cluster(),
}

SYSTEM_CATEGORIES = {
    '太阳系': ['太阳系(2D)', '太阳系(3D)', '太阳系全景(2D)',
               '太阳系全景(3D)', '日地月', '内行星', '日木特洛伊'],
    '规则多体': ['Figure-8', 'Euler 共线', 'Lagrange 等边', '双星系统', '恒星-行星'],
    '稳定多体': ['日地火', '热木星', '共振轨道', '五星系统', '双星双行星'],
    '层级系统': ['层级三体', '双星+行星', '恒星+双行星', '四体层级'],
    '小行星与彗星': ['小行星带', '彗星轨道'],
    '星系与星团': ['星系相遇', '球状星团'],
}


def _view(radius, auto=False, z_radius=None):
    z_radius = radius if z_radius is None else z_radius
    return {
        'xmin': -radius, 'xmax': radius,
        'ymin': -radius, 'ymax': radius,
        'zmin': -z_radius, 'zmax': z_radius,
        'auto': auto,
    }


def _stable_view(name, margin=1.2, z_radius=None):
    # 20% 余量覆盖圆轨道的小幅扰动与逐星体显示缩放。
    simulation = Simulation(SYSTEM_PRESETS[name])
    displayed = simulation.display_positions()
    radius = float(np.max(np.linalg.norm(displayed, axis=1))) if len(displayed) else 1.0
    return _view(max(radius * margin, 1e-3), z_radius=z_radius)


SYSTEM_SETTINGS = {
    '太阳系(2D)': {'dt': 5e-4, 'view': _stable_view('太阳系(2D)')},
    '太阳系(3D)': {'dt': 5e-4, 'view': _stable_view('太阳系(3D)', z_radius=5)},
    '太阳系全景(2D)': {'dt': 5e-4, 'view': _stable_view('太阳系全景(2D)')},
    '太阳系全景(3D)': {'dt': 5e-4, 'view': _stable_view('太阳系全景(3D)', z_radius=14)},
    '日地月': {'dt': 1e-5, 'view': _stable_view('日地月', margin=1.1)},
    '日地火': {'dt': 5e-4, 'view': _stable_view('日地火')},
    '热木星': {'dt': 1e-5, 'view': _stable_view('热木星')},
    '共振轨道': {'dt': 5e-4, 'view': _stable_view('共振轨道')},
    '五星系统': {'dt': 5e-4, 'view': _stable_view('五星系统')},
    '双星双行星': {'dt': 2e-4, 'view': _stable_view('双星双行星')},
    '内行星': {'dt': 5e-4, 'view': _stable_view('内行星')},
    '日木特洛伊': {'dt': 1e-3, 'view': _stable_view('日木特洛伊')},
    'Figure-8': {'dt': 2e-4, 'view': _view(1.7)},
    'Euler 共线': {'dt': 2e-4, 'view': _view(2.5)},
    'Lagrange 等边': {'dt': 2e-4, 'view': _view(1.7)},
    '双星系统': {'dt': 5e-4, 'view': _stable_view('双星系统')},
    '恒星-行星': {'dt': 1e-3, 'view': _stable_view('恒星-行星')},
    '层级三体': {'dt': 2e-4, 'view': _stable_view('层级三体')},
    '双星+行星': {'dt': 2e-4, 'view': _stable_view('双星+行星')},
    '恒星+双行星': {'dt': 5e-4, 'view': _stable_view('恒星+双行星')},
    '四体层级': {'dt': 2e-4, 'view': _stable_view('四体层级')},
    '小行星带': {'dt': 1e-3, 'view': _view(8)},
    '彗星轨道': {'dt': 2e-4, 'view': _view(3, True)},
    '星系相遇': {'dt': 5e-4, 'view': _view(5)},
    '球状星团': {'dt': 5e-4, 'view': _view(3.5)},
}

SYSTEM_DESCRIPTIONS = {
    '太阳系(2D)': '太阳与六大行星的共面近似；行星质量与半长轴采用真实量级。',
    '太阳系(3D)': '在二维太阳系基础上加入各行星的轨道倾角。',
    '太阳系全景(2D)': '八大行星与冥王星；水星/金星/地球/火星按太阳参考放大'
                    ' 8/5/4/3 倍显示，物理轨道不变。',
    '太阳系全景(3D)': '全太阳系三维轨道；内行星采用相同的参考缩放以保持可见。',
    '日地月': '日地月三级近似；月球以地球为参考放大 40 倍显示，物理轨道不变。',
    '日地火': '太阳、地球与火星的共面圆轨道近似，采用真实质量和半长轴。',
    '热木星': '1 M☉ 恒星与 0.01 M☉ 行星的紧密双体圆轨道，间距 0.05 AU。',
    '共振轨道': '轨道半径 1 与 2^(2/3) AU，公转周期比为 2:1 的双行星系统。',
    '五星系统': '一颗恒星与四颗不同半径、均匀分布相位的行星。',
    '双星双行星': '等质量双星外有两颗 3 AU 与 6 AU 的圆轨道行星。',
    '内行星': '水星、金星、地球围绕太阳的共面轨道。',
    '日木特洛伊': '木星 L4/L5 拉格朗日点附近的小质量天体。',
    'Figure-8': 'Chenciner–Montgomery 八字形周期解的常用初值。',
    'Euler 共线': '等质量三体共线中心构型，整体绕质心匀速旋转。',
    'Lagrange 边': '等质量三体等边中心构型，整体绕质心匀速旋转。',
    '双星系统': '等质量双星的圆轨道，总动量为零。',
    '恒星-行星': '最简单的恒星—行星二体圆轨道。',
    '层级三体': '紧密双星与远距离行星组成的三层近似系统。',
    '双星+行星': '双星质心外的圆轨道行星。',
    '恒星+双行星': '不同轨道半径的双行星系统。',
    '四体层级': '紧密双星与两颗远距离行星。',
    '小行星带': '太阳、木星与四颗主带小行星的示意系统。',
    '彗星轨道': '高偏心率彗星轨道，自动范围随远日点扩展。',
    '星系相遇': '两个点质量星系核及各自盘状恒星群的引力相遇。',
    '球状星团': '中心集中质量与多层恒星环构成的动态星团示意。',
}
SYSTEM_DESCRIPTIONS['Lagrange 等边'] = SYSTEM_DESCRIPTIONS.pop('Lagrange 边')


def load_preset(name):
    if name not in SYSTEM_PRESETS:
        raise KeyError(f'未知预设：{name}')
    return Simulation(SYSTEM_PRESETS[name])


def random_system(count=8, mass_range=(0.1, 2.0), radius=3.0,
                  speed=2.0, seed=7, central=True):
    count = int(count)
    if not 2 <= count <= 128:
        raise ValueError('随机星体数量必须在 2~128 之间')
    mass_min, mass_max = map(float, mass_range)
    radius, speed = float(radius), float(speed)
    if not 0 < mass_min <= mass_max:
        raise ValueError('质量范围必须满足 0 < 最小值 <= 最大值')
    if radius <= 0 or speed < 0:
        raise ValueError('位置范围必须为正，速度范围必须非负')
    rng = np.random.default_rng(int(seed))
    bodies = []
    central_mass = 0.0
    if central:
        central_mass = max(10.0 * mass_max, 1e-6)
        bodies.append(Body('中心', central_mass, [0, 0, 0], [0, 0, 0],
                           '#ffd700', 1600, 36))
    for index in range(count):
        direction = rng.normal(size=3)
        direction /= np.linalg.norm(direction)
        distance = radius * rng.uniform(0.25, 1.0)
        position = distance * direction
        if central:
            helper = np.array([0.0, 0.0, 1.0])
            if abs(np.dot(helper, direction)) > 0.9:
                helper = np.array([0.0, 1.0, 0.0])
            tangent = np.cross(direction, helper)
            tangent /= np.linalg.norm(tangent)
            magnitude = np.sqrt(G * central_mass / distance) * rng.uniform(0.85, 1.15)
            velocity = magnitude * tangent
            velocity += direction * rng.normal(0.0, 0.04 * magnitude)
            velocity += rng.normal(0.0, 0.06 * magnitude, size=3)
        else:
            velocity = rng.normal(size=3)
            velocity /= np.linalg.norm(velocity)
            velocity *= speed * rng.uniform(0.2, 1.0)
        bodies.append(Body(
            f'随机{index + 1}', rng.uniform(mass_min, mass_max),
            position, velocity, PALETTE[index % len(PALETTE)],
            1200, 12 + 4 * (index % 4),
        ))
    return Simulation(_balance(bodies))


def _self_test():
    passed = 0

    def ok(condition, message):
        nonlocal passed
        if not condition:
            raise AssertionError(message)
        passed += 1
        print(f'[OK] {message}')

    star = Body('恒星', 1.0, marker_size=30)
    planet = Body('行星', 1e-12, [1, 0, 0], [0, np.sqrt(G), 0])
    orbit = Simulation([star, planet])
    initial_energy = orbit.energy()
    initial_momentum = orbit.momentum().copy()
    orbit.advance(2e-4, 10000)
    ok(abs(orbit.time - 2.0) < 1e-12, '仿真时间累计')
    ok(np.linalg.norm(orbit.positions[1] - [1, 0, 0]) < 1e-5,
       'Velocity Verlet 二体圆轨道周期')
    ok(abs(orbit.energy() - initial_energy) / abs(initial_energy) < 1e-9,
       '二体轨道能量守恒')
    ok(np.linalg.norm(orbit.momentum() - initial_momentum) < 1e-11,
       '总动量守恒')
    final_positions = orbit.positions.copy()
    history_low, history_high = orbit.history_bounds()
    orbit.seek_step(history_low)
    orbit.advance(2e-4, history_high - history_low)
    ok(orbit.steps == history_high
       and np.allclose(orbit.positions, final_positions, atol=1e-12),
       '按历史步数定位后可确定性重放')

    for inclination in (0.0, 7.0, 90.0):
        generated = _orbit('测试轨道', 1e-6, 0.7, 37.0, 1.0, inclination)
        radial = generated.position / 0.7
        speed = np.sqrt(G / 0.7)
        expected = speed * np.array([
            -np.sin(np.radians(37.0)),
            np.cos(np.radians(37.0)) * np.cos(np.radians(inclination)),
            np.cos(np.radians(37.0)) * np.sin(np.radians(inclination)),
        ])
        ok(np.allclose(generated.velocity, expected, atol=1e-13)
           and abs(np.dot(radial, generated.velocity)) < 1e-13,
           f'轨道初速度位于轨道平面切向：倾角 {inclination:g}°')

    solar = load_preset('太阳系(3D)')
    solar_radii = np.linalg.norm(solar.positions[1:] - solar.positions[0], axis=1)
    solar.advance(5e-5, 2000)
    final_radii = np.linalg.norm(solar.positions[1:] - solar.positions[0], axis=1)
    ok(np.all(np.abs(final_radii / solar_radii - 1.0) < 0.03),
       '太阳系行星在短时积分后仍保持有界轨道')

    for preset in ('太阳系(3D)', '日地火', '共振轨道', '五星系统',
                   '日木特洛伊', '小行星带', '球状星团'):
        simulation = load_preset(preset)
        relative_positions = simulation.positions[1:] - simulation.positions[0]
        relative_velocities = simulation.velocities[1:] - simulation.velocities[0]
        radial_velocity = np.einsum('ij,ij->i', relative_positions, relative_velocities)
        scale = np.linalg.norm(relative_positions, axis=1) \
            * np.linalg.norm(relative_velocities, axis=1)
        ok(np.all(np.abs(radial_velocity) <= 1e-10 * np.maximum(scale, 1e-30)),
           f'预设轨道速度无径向分量：{preset}')

    galaxies = load_preset('星系相遇')
    for center in (0, 7):
        members = slice(center + 1, center + 7)
        relative_positions = galaxies.positions[members] - galaxies.positions[center]
        relative_velocities = galaxies.velocities[members] - galaxies.velocities[center]
        radial_velocity = np.einsum('ij,ij->i', relative_positions, relative_velocities)
        scale = np.linalg.norm(relative_positions, axis=1) \
            * np.linalg.norm(relative_velocities, axis=1)
        ok(np.all(np.abs(radial_velocity) <= 1e-10 * np.maximum(scale, 1e-30)),
           f'星系盘轨道速度无径向分量：中心 {center}')

    hot = load_preset('热木星')
    hot_radial = np.dot(hot.positions[1] - hot.positions[0],
                        hot.velocities[1] - hot.velocities[0])
    ok(abs(hot_radial) < 1e-13, '热木星双体初速度无径向分量')

    binary_planets = load_preset('双星双行星')
    binary_mass = binary_planets.masses[:2].sum()
    binary_center = np.sum(binary_planets.positions[:2]
                           * binary_planets.masses[:2, None], axis=0) / binary_mass
    binary_velocity = np.sum(binary_planets.velocities[:2]
                             * binary_planets.masses[:2, None], axis=0) / binary_mass
    relative_positions = binary_planets.positions[2:] - binary_center
    relative_velocities = binary_planets.velocities[2:] - binary_velocity
    radial_velocity = np.einsum('ij,ij->i', relative_positions, relative_velocities)
    ok(np.all(np.abs(radial_velocity) < 1e-13),
       '双星双行星初速度无径向分量')

    resonance = load_preset('共振轨道')
    resonance_radii = np.linalg.norm(resonance.positions[1:] - resonance.positions[0],
                                     axis=1)
    ok(abs((resonance_radii[1] / resonance_radii[0])**1.5 - 2.0) < 1e-12,
       '共振轨道周期比为 2:1')

    figure8 = Simulation(_figure_eight())
    period8 = 6.331532697801576 / (2 * np.pi)
    dt8 = 2e-4
    start = figure8.positions.copy()
    full_steps = int(period8 // dt8)
    figure8.advance(dt8, full_steps)
    figure8.step(period8 - full_steps * dt8)
    ok(np.max(np.linalg.norm(figure8.positions - start, axis=1)) < 1e-5,
       'Figure-8 周期解回归')

    equilateral = Simulation(_equilateral())
    separations = np.linalg.norm(
        equilateral.positions[[0, 0, 1]] - equilateral.positions[[1, 2, 2]],
        axis=1)
    equilateral.advance(5e-4, 2000)
    final_separations = np.linalg.norm(
        equilateral.positions[[0, 0, 1]] - equilateral.positions[[1, 2, 2]],
        axis=1)
    ok(np.allclose(separations, final_separations, atol=2e-7),
       'Lagrange 等边构型保持')

    euler = Simulation(_euler())
    euler_start = euler.positions.copy()
    euler_period = 2 * np.pi / np.sqrt(1.25 * G)
    euler_dt = 1e-4
    euler_steps = int(euler_period // euler_dt)
    euler.advance(euler_dt, euler_steps)
    euler.step(euler_period - euler_steps * euler_dt)
    ok(np.max(np.linalg.norm(euler.positions - euler_start, axis=1)) < 1e-5,
       'Euler 共线构型按正确角速度周期回归')

    softened = Simulation([
        Body('A', 1.0, [0, 0, 0]), Body('B', 1.0, [0, 0, 0]),
    ], softening=0.1)
    softened.step(1e-3)
    ok(softened.is_finite(), '重合星体在软化模型下保持有限')

    for name in SYSTEM_PRESETS:
        simulation = load_preset(name)
        simulation.step(SYSTEM_SETTINGS[name]['dt'])
        ok(simulation.is_finite(), f'预设可积分：{name}')

    stable_checks = (
        ('日地月', 0.08), ('日地火', 2.0), ('热木星', 0.02),
        ('共振轨道', 2.0), ('五星系统', 15.0), ('双星双行星', 15.0),
    )
    for name, duration in stable_checks:
        simulation = load_preset(name)
        settings = SYSTEM_SETTINGS[name]
        view = settings['view']
        limits = np.array([view['xmax'], view['ymax'], view['zmax']])
        initial_energy = simulation.energy()
        dt = settings['dt']
        steps = int(np.ceil(duration / dt))
        max_ratio = 0.0
        for step in range(1, steps + 1):
            simulation.step(dt)
            if step % 10 == 0 or step == steps:
                displayed = np.abs(simulation.display_positions())
                max_ratio = max(max_ratio, float(np.max(displayed / limits)))
        drift = abs(simulation.energy() - initial_energy) / max(abs(initial_energy), 1e-30)
        ok(not view['auto'] and max_ratio < 1.0 and drift < 1e-6,
           f'稳定预设默认范围覆盖完整轨道：{name}')

    first = random_system(seed=42)
    second = random_system(seed=42)
    ok(np.allclose(first.positions, second.positions)
       and np.allclose(first.velocities, second.velocities),
       '随机系统可按种子复现')
    ok(np.linalg.norm(first.momentum()) < 1e-10,
       '随机系统总动量为零')

    state = first.state_dict()
    restored = Simulation.from_state(state)
    ok(np.allclose(restored.positions, first.positions)
       and np.allclose(restored.velocities, first.velocities),
       '仿真状态序列化 round-trip')

    moon_system = load_preset('日地月')
    physical = moon_system.positions.copy()
    displayed = moon_system.display_positions()
    moon = moon_system.bodies[2]
    earth = moon_system.bodies[1]
    expected_moon = earth.position + (moon.position - earth.position) * 40.0
    ok(moon.ref_name == '地球' and moon.draw_scale == 40.0
       and np.allclose(displayed[2], expected_moon)
       and np.array_equal(moon_system.positions, physical),
       '月球参考缩放只改变显示位置')
    moon_system.advance(1e-5, 20)
    trail = moon_system.body_history(2)
    reference_trail = moon_system.body_history(1, len(trail))
    expected_trail = reference_trail + (trail - reference_trail) * 40.0
    ok(np.allclose(moon_system.display_history(2), expected_trail),
       '月球参考缩放同步作用于历史轨迹')
    moon_state = moon_system.state_dict()
    moon_restored = Simulation.from_state(moon_state)
    ok(moon_restored.bodies[2].ref_name == '地球'
       and moon_restored.bodies[2].draw_scale == 40.0,
       '参考缩放序列化 round-trip')

    full_solar = load_preset('太阳系全景(2D)')
    full_display = full_solar.display_positions()
    full_radii = np.linalg.norm(full_display[1:] - full_display[0], axis=1)
    ok(np.all(full_radii[:4] > 3.0) and abs(full_radii[-1] - 39.482) < 1e-9,
       '全太阳系内行星保持可见且冥王星位于真实尺度')

    before = orbit.positions.copy(), orbit.velocities.copy(), orbit.time, orbit.steps
    orbit.step(2e-4)
    ok(orbit.step_back() and np.array_equal(orbit.positions, before[0])
       and np.array_equal(orbit.velocities, before[1])
       and orbit.time == before[2] and orbit.steps == before[3],
       '单步后退精确恢复积分状态')

    short = Body('短轨迹', 1.0, trail_length=3)
    trail_sim = Simulation([short])
    trail_sim.advance(0.01, 10)
    ok(len(trail_sim.frames) == 3 and len(trail_sim.body_history(0)) == 3,
       '轨迹容量限制')
    print(f'GRAVSIM_SELFTEST_OK {passed}')


if __name__ == '__main__':
    _self_test()
