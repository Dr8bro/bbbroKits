# -*- coding: utf-8 -*-
"""fractal — 分形曲线纯数学核心，纯 numpy，无 GUI 依赖。

涵盖：
- 函数级数类：Takagi gen_takagi / Takagi–Landsberg gen_takagi_landsberg /
  Weierstrass gen_weierstrass / Riemann gen_riemann
- 几何迭代类：Koch 曲线/雪花/反雪花、Minkowski 香肠、二次 Koch 岛、
  Lévy C 曲线、Heighway 龙形（motif 复数替换 / L-system 海龟）
- 空间填充类：Hilbert（位变换）、Peano、Moore、Gosper（L-system）
- 递归分支类：二叉树、毕达哥拉斯树、随机树（固定种子）、三维树投影
- 迭代函数系统：Sierpinski 三角/地毯、Barnsley 蕨、Vicsek（确定性 IFS）
- 通用工具：_tri/_motif_replace/_motif_curve/_lsys/_turtle/_ifs/_segments/
  _normalize/_hilbert_d2xy/_tilt/_scale_shift/zoom_domain
- 坐标视窗：AxisScale/fit_axis/frame_bounds，按 x/y 独立固定、手动或周期自适应
- 数据目录 CATEGORIES（5 类 23 个 entry，保留历史 "zoom" 元数据以兼容旧接口）

所有生成器统一接口 gen(n, p) -> (xs, ys)：
  kind='line'    折线, 不相交段之间用 np.nan 断开
  kind='scatter' 点云 (IFS 吸引子)

配套动图视图见 fractalGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '分形曲线演示：Koch/Hilbert/IFS/函数级数等 23 种',
    'features': ['23 种分形生成器', '逐级细化动画与局部缩放', 'IFS 迭代函数系与函数级数分形',
                 'x/y 独立固定、手动与周期自适应坐标'],
}
from dataclasses import dataclass
import numpy as np

GRID_X = 2400        # 函数级数类的采样点数
FULL_CAP = 4_000_000   # 全量生成的顶点/点数预算; 超出按索引数字分解精确 stride 采样
SEG_CAP = 2_000_000    # 树类线段预算; 超出对深层线段 stride 抽稀
AXIS_MARGIN = 0.1      # 自适应视窗在数据范围两侧各留 10%


@dataclass(frozen=True)
class AxisScale:
    """单轴视窗策略；auto 按比例收缩，fit 按数据范围适配，manual 固定。

    every=0 固定当前视窗；every=n 在第 n 的整数倍深度更新。
    lower/upper 是相对旧视窗的新边界，例如 0.1/0.9 保留中间 80%。
    """
    mode: str = 'auto'
    every: int = 1
    lower: float = 0.0
    upper: float = 1.0
    limits: tuple | None = None

    def __post_init__(self):
        if self.mode not in ('auto', 'fit', 'manual'):
            raise ValueError('坐标模式必须是 auto、fit 或 manual')
        if (isinstance(self.every, bool) or not isinstance(self.every, (int, np.integer))
                or self.every < 0):
            raise ValueError('缩放周期必须是非负整数')
        object.__setattr__(self, 'every', int(self.every))
        lower, upper = float(self.lower), float(self.upper)
        if not np.isfinite([lower, upper]).all() or not lower < upper:
            raise ValueError('自动缩放比例必须是有限数且下界小于上界')
        object.__setattr__(self, 'lower', lower)
        object.__setattr__(self, 'upper', upper)
        if self.limits is not None:
            if len(self.limits) != 2:
                raise ValueError('坐标限必须包含最小值、最大值')
            lo, hi = map(float, self.limits)
            if not np.isfinite([lo, hi]).all() or not lo < hi:
                raise ValueError('坐标限必须是有限且最小值小于最大值')
            object.__setattr__(self, 'limits', (lo, hi))
        elif self.mode == 'manual':
            raise ValueError('手动坐标必须提供 limits')


def fit_axis(values, fallback=(0.0, 1.0)):
    """当前有限数据范围外扩 10%；零跨度用绝对尺度 10% 防止退化。"""
    values = np.asarray(values, float)
    finite = values[np.isfinite(values)]
    if finite.size:
        lo, hi = float(finite.min()), float(finite.max())
    else:
        return tuple(map(float, fallback))
    span = hi - lo
    pad = AXIS_MARGIN * span if span > 0 else max(abs(lo) * AXIS_MARGIN, AXIS_MARGIN)
    return lo - pad, hi + pad


def frame_bounds(xs, ys, n, xscale, yscale, previous=None, force=False):
    """按 x/y 策略求 (x0,x1,y0,y1)，不修改数据或调用生成器。

    auto 在更新步把旧视窗映射到 [lower, upper]；fit 在同一周期扫描数据范围。
    force 只允许 fit 模式在同深度重算，比例缩放仍严格按步号周期触发。
    """
    if previous is None:
        previous = (0.0, 1.0, 0.0, 1.0)
    else:
        if len(previous) != 4 or not np.isfinite(previous).all():
            raise ValueError('上次视窗必须是四个有限坐标限')
        previous = tuple(map(float, previous))
    bounds = []
    for values, scale, old in (
            (xs, xscale, previous[:2]), (ys, yscale, previous[2:])):
        if scale.mode == 'manual':
            limits = scale.limits
        elif scale.every == 0:
            limits = scale.limits if scale.limits is not None else old
        elif n % scale.every == 0 or (force and scale.mode == 'fit'):
            if scale.mode == 'fit':
                limits = fit_axis(values, old)
            else:
                lo, hi = old
                span = hi - lo
                limits = lo + scale.lower * span, lo + scale.upper * span
        else:
            limits = old
        bounds.extend(limits)
    return tuple(bounds)


# ======================================================================
# 通用工具
# ======================================================================
def _tri(x):
    """三角波 s(x) = min(x - floor(x), ceil(x) - x), 即到最近整数的距离。"""
    return np.minimum(x - np.floor(x), np.ceil(x) - x)


def _motif_replace(z, motif):
    """把折线 z (复数顶点) 的每条线段替换为缩放的 motif (0→1 的复数点列)。"""
    m = np.asarray(motif, complex)[1:]
    a = z[:-1, None]
    d = (z[1:] - z[:-1])[:, None]
    out = np.empty((len(z) - 1) * len(m) + 1, complex)
    out[0] = z[0]
    out[1:] = (a + d * m[None, :]).ravel()
    return out


def _motif_sample(base, motif, n, idx):
    """全量路径中索引 idx 处的顶点 (精确子集, 不生成全量)。

    顶点索引按 m 进制分解: 高位逐层选定 motif 线段 (收缩仿射区间),
    最低位选定线段内 motif 点。O(len(idx)*n), 内存与 idx 同阶。
    """
    motif = np.asarray(motif, complex)
    base = np.asarray(base, complex)
    m = len(motif) - 1
    per = m ** n
    j0 = np.minimum(idx // per, len(base) - 2)
    rem = idx - j0 * per
    A = base[j0].copy()
    B = base[j0 + 1].copy()
    for k in range(n - 1, 0, -1):
        step = m ** k
        j = rem // step
        rem = rem - j * step
        d = B - A
        A, B = A + d * motif[j], A + d * motif[j + 1]
    return A + (B - A) * motif[rem]


def _motif_curve(base, motif, n):
    m = len(motif) - 1
    total = (len(base) - 1) * m ** n + 1
    if total <= FULL_CAP:
        z = np.array(base, complex)
        for _ in range(n):
            z = _motif_replace(z, motif)
        return z.real, z.imag
    stride = max(1, -(-total // FULL_CAP))
    idx = np.arange(0, total - 1, stride)
    z = np.append(_motif_sample(base, motif, n, idx), base[-1])
    return z.real, z.imag


def _lsys(axiom, rules, n):
    s = axiom
    for _ in range(n):
        s = "".join(rules.get(c, c) for c in s)
    return s


def _turtle(s, angle, forward="F", step=1.0):
    """L-system 海龟: F/forward 前进, + 左转, - 右转, 其余字符忽略。"""
    ops = np.frombuffer(s.encode("ascii"), dtype=np.uint8)
    fwd = np.isin(ops, np.frombuffer(forward.encode("ascii"), np.uint8))
    rot = np.exp(1j * np.deg2rad(angle))
    turn = np.where(ops == ord("+"), rot,
                    np.where(ops == ord("-"), 1 / rot, 1 + 0j))
    dirs = np.cumprod(turn)
    d_before = np.concatenate(([1 + 0j], dirs[:-1]))
    moves = np.where(fwd, d_before * step, 0j)
    z = np.concatenate(([0j], np.cumsum(moves)[fwd]))
    return z.real, z.imag


def _ifs(n, maps, seed):
    """确定性 IFS: 对点集反复施加全部仿射映射 x -> A x + b。"""
    seed = np.asarray(seed, float)
    total = len(seed) * len(maps) ** n
    if total <= FULL_CAP:
        pts = seed
        for _ in range(n):
            pts = np.concatenate([pts @ A.T + b for A, b in maps], axis=0)
        return pts[:, 0], pts[:, 1]
    stride = max(1, -(-total // FULL_CAP))
    idx = np.arange(0, total, stride)
    pts = _ifs_sample(maps, seed, n, idx)
    return pts[:, 0], pts[:, 1]


def _ifs_sample(maps, seed, n, idx):
    """全量点集中索引 idx 处的点 (精确子集): 索引 b 进制分解, 低位先复合映射。"""
    b = len(maps)
    per = b ** n
    pts = seed[idx // per].copy()
    rem = idx - (idx // per) * per
    A = np.stack([A for A, _ in maps])
    bb = np.stack([v for _, v in maps])
    for _ in range(n):
        j = rem % b
        rem = rem // b
        pts = np.einsum("sij,sj->si", A[j], pts) + bb[j]
    return pts


def _segments(segs):
    """把 [(复数起点, 复数终点), ...] 拼成带 nan 断点的折线数组。"""
    a = np.fromiter((u for u, _ in segs), complex, len(segs))
    b = np.fromiter((v for _, v in segs), complex, len(segs))
    return _segments_ab(a, b)


def _segments_ab(a, b):
    xs = np.empty(len(a) * 3)
    ys = np.empty(len(a) * 3)
    xs[0::3], xs[1::3], xs[2::3] = a.real, b.real, np.nan
    ys[0::3], ys[1::3], ys[2::3] = a.imag, b.imag, np.nan
    return xs, ys


def _tree_segments(levels):
    """逐层 (a, b) 线段数组拼折线; 超 SEG_CAP 时深层按 stride 抽稀。"""
    total = sum(len(a) for a, _ in levels)
    if total <= SEG_CAP:
        a = np.concatenate([a for a, _ in levels])
        b = np.concatenate([b for _, b in levels])
    else:
        ka, kb, left = [], [], SEG_CAP
        for a, b in levels:
            if left <= 0:
                break
            if len(a) <= left:
                ka.append(a)
                kb.append(b)
                left -= len(a)
            else:
                s = max(1, len(a) // left)
                ka.append(a[::s])
                kb.append(b[::s])
                left = 0
        a = np.concatenate(ka)
        b = np.concatenate(kb)
    return _segments_ab(a, b)


def _normalize(xs, ys):
    """把海龟坐标平移/缩放到单位框 (最长边=1), 使 contraction 比例统一。"""
    x0, x1 = np.nanmin(xs), np.nanmax(xs)
    y0, y1 = np.nanmin(ys), np.nanmax(ys)
    s = max(x1 - x0, y1 - y0)
    if s <= 0:
        return xs, ys
    return (xs - x0) / s, (ys - y0) / s


# ======================================================================
# 1. 函数级数类 (kind='line', equal=False)
# ======================================================================
def gen_takagi(n, p):
    x = np.linspace(*p.get("_win", (0.0, 1.0)), GRID_X)
    y = np.zeros_like(x)
    for k in range(n):
        y += _tri(2.0 ** k * x) / 2.0 ** k
    return x, y


def gen_takagi_landsberg(n, p):
    w = p["w"]
    x = np.linspace(*p.get("_win", (0.0, 1.0)), GRID_X)
    y = np.zeros_like(x)
    for k in range(n):
        y += w ** k * _tri(2.0 ** k * x)
    return x, y


def gen_weierstrass(n, p):
    a, b = p["a"], p["b"]
    x = np.linspace(*p.get("_win", (0.0, 2.0)), GRID_X)
    y = np.zeros_like(x)
    for k in range(n):
        y += a ** k * np.cos(b ** k * np.pi * x)
    return x, y


def gen_riemann(n, p):
    x = np.linspace(*p.get("_win", (0.0, 2.0 * np.pi)), GRID_X)
    y = np.zeros_like(x)
    for k in range(1, n + 1):
        y += np.sin(k * k * x) / k ** 2
    return x, y


# ======================================================================
# 2. 几何迭代类 (kind='line', equal=True)
# ======================================================================
_S3 = np.sqrt(3.0) / 6.0
KOCH = [0, 1 / 3, 0.5 + 1j * _S3, 2 / 3, 1]
KOCH_ANTI = [0, 1 / 3, 0.5 - 1j * _S3, 2 / 3, 1]
MINKOWSKI = [0, 0.25, 0.25 + 0.25j, 0.5 + 0.25j, 0.5,
             0.5 - 0.25j, 0.75 - 0.25j, 0.75, 1]
LEVY = [0, 0.5 + 0.5j, 1]


def gen_koch_curve(n, p):
    return _motif_curve([0, 1], KOCH, n)


def gen_koch_snowflake(n, p):
    base = [0, 0.5 + 1j * np.sqrt(3) / 2, 1, 0]
    return _motif_curve(base, KOCH, n)


def gen_koch_anti(n, p):
    base = [0, 0.5 + 1j * np.sqrt(3) / 2, 1, 0]
    return _motif_curve(base, KOCH_ANTI, n)


def gen_minkowski(n, p):
    return _motif_curve([0, 1], MINKOWSKI, n)


def gen_koch_island(n, p):
    base = [0, 1, 1 + 1j, 1j, 0]
    return _motif_curve(base, MINKOWSKI, n)


def gen_levy(n, p):
    return _motif_curve([0, 1], LEVY, n)


def gen_dragon(n, p):
    s = _lsys("FX", {"X": "X+YF+", "Y": "-FX-Y"}, n)
    return _normalize(*_turtle(s, 90.0, forward="F"))


# ======================================================================
# 3. 空间填充类 (kind='line', equal=True)
# ======================================================================
def _hilbert_d2xy(side, d):
    scalar = np.ndim(d) == 0
    t = np.asarray(d, dtype=np.int64)
    x = np.zeros_like(t)
    y = np.zeros_like(t)
    s = 1
    while s < side:
        rx = (t // 2) & 1
        ry = (t ^ rx) & 1
        flip = ry == 0
        m = flip & (rx == 1)
        x = np.where(m, s - 1 - x, x)
        y = np.where(m, s - 1 - y, y)
        x, y = np.where(flip, y, x), np.where(flip, x, y)
        x = x + s * rx
        y = y + s * ry
        t = t // 4
        s *= 2
    if scalar:
        return int(x), int(y)
    return x, y


def gen_hilbert(n, p):
    side = 2 ** n
    total = side * side
    if total <= FULL_CAP:
        d = np.arange(total)
    else:
        stride = max(1, -(-total // FULL_CAP))
        d = np.append(np.arange(0, total - 1, stride), total - 1)
    x, y = _hilbert_d2xy(side, d)
    pts = np.column_stack([x, y]).astype(float)
    if side > 1:
        pts /= side - 1
    return pts[:, 0], pts[:, 1]


def gen_peano(n, p):
    rules = {"X": "XFYFX+F+YFXFY-F-XFYFX",
             "Y": "YFXFY-F-XFYFX+F+YFXFY"}
    s = _lsys("X", rules, n)
    return _normalize(*_turtle(s, 90.0, forward="F"))


def gen_moore(n, p):
    rules = {"L": "+RF-LFL-RF+", "R": "-LF+RFR+FL-"}
    s = _lsys("LFL+F+LFL", rules, n)
    return _normalize(*_turtle(s, 90.0, forward="F"))


def gen_gosper(n, p):
    rules = {"A": "A-B--B+A++AA+B-", "B": "+A-BB--B-A++A+B"}
    s = _lsys("A", rules, n)
    return _normalize(*_turtle(s, 60.0, forward="AB"))


# ======================================================================
# 4. 递归分支类 (kind='line', equal=True)
# ======================================================================
def gen_tree_binary(n, p):
    ang = np.deg2rad(p["angle"])
    ratio = p["ratio"]
    e1, e2 = np.exp(1j * ang), np.exp(-1j * ang)
    st = np.array([0j])
    d = np.array([1j])
    L = np.array([1.0])
    levels = []
    for _ in range(n + 1):
        ed = st + d * L
        levels.append((st, ed))
        if len(st) >= SEG_CAP * 8:
            break
        st = np.repeat(ed, 2)
        d = np.stack([d * e1, d * e2], axis=1).ravel()
        L = np.repeat(L * ratio, 2)
    return _tree_segments(levels)


def gen_pythagoras(n, p):
    th = np.deg2rad(p["angle"])
    a = np.array([0j])
    b = np.array([1 + 0j])
    levels = []
    for _ in range(n + 1):
        d = b - a
        c = b + d * 1j
        e = a + d * 1j
        levels.extend([(a, b), (b, c), (c, e), (e, a)])
        if len(a) >= SEG_CAP * 8:
            break
        t = c - e
        apex = e + t * np.cos(th) * np.exp(1j * th)
        a = np.stack([e, apex], axis=1).ravel()
        b = np.stack([apex, c], axis=1).ravel()
    return _tree_segments(levels)


def gen_tree_random(n, p):
    rng = np.random.default_rng(2024)
    ang = np.deg2rad(p["angle"])
    ratio = p["ratio"]
    rL, rTh = p["rL"], p["rTh"]
    sgn = np.array([1.0, -1.0])
    st = np.array([0j])
    d = np.array([1j])
    L = np.array([1.0])
    levels = []
    for _ in range(n + 1):
        ed = st + d * L
        levels.append((st, ed))
        if len(st) >= SEG_CAP * 8:
            break
        rth = 1.0 + rTh * (rng.random((len(d), 2)) - 0.5)
        rl = 1.0 + rL * (rng.random((len(d), 2)) - 0.5)
        st = np.repeat(ed, 2)
        d = (d[:, None] * np.exp(1j * sgn * ang * rth)).ravel()
        L = (np.repeat(L * ratio, 2) * rl.ravel())
    return _tree_segments(levels)


def _tilt(d, ang, ph):
    d = d / np.linalg.norm(d, axis=-1, keepdims=True)
    ref = np.where((np.abs(d[..., 2]) < 0.9)[..., None],
                   [0., 0., 1.], [1., 0., 0.])
    u = np.cross(d, ref)
    u /= np.linalg.norm(u, axis=-1, keepdims=True)
    v = np.cross(d, u)
    return d * np.cos(ang) + (u * np.cos(ph) + v * np.sin(ph)) * np.sin(ang)


def gen_tree_3d(n, p):
    ang = np.deg2rad(p["angle"])
    ratio = p["ratio"]
    st = np.zeros((1, 3))
    d = np.array([[0., 0., 1.]])
    L = np.array([1.0])
    levels = []
    for _ in range(n + 1):
        ed = st + d * L[:, None]
        levels.append((st[:, 0] + 0.45 * st[:, 1]
                       + 1j * (st[:, 2] + 0.25 * st[:, 1]),
                       ed[:, 0] + 0.45 * ed[:, 1]
                       + 1j * (ed[:, 2] + 0.25 * ed[:, 1])))
        if len(st) >= SEG_CAP * 8:
            break
        st = np.repeat(ed, 3, axis=0)
        d = np.stack([_tilt(d, ang, 2 * np.pi * k / 3)
                      for k in range(3)], axis=1).reshape(-1, 3)
        L = np.repeat(L * ratio, 3)
    return _tree_segments(levels)


# ======================================================================
# 5. 迭代函数系统 IFS (kind='scatter', equal=True)
# ======================================================================
def _scale_shift(s, b):
    return (np.eye(2) * s, np.array(b, float))


def gen_sierpinski_triangle(n, p):
    verts = [(0.0, 0.0), (1.0, 0.0), (0.5, np.sqrt(3) / 2)]
    maps = [_scale_shift(0.5, (0.5 * vx, 0.5 * vy)) for vx, vy in verts]
    return _ifs(n, maps, verts)


def gen_sierpinski_carpet(n, p):
    maps = []
    for i in range(3):
        for j in range(3):
            if (i, j) == (1, 1):
                continue
            maps.append(_scale_shift(1 / 3, (i / 3, j / 3)))
    return _ifs(n, maps, [(0.5, 0.5)])


def gen_barnsley_fern(n, p):
    maps = [
        (np.array([[0.0, 0.0], [0.0, 0.16]]), np.array([0.0, 0.0])),
        (np.array([[0.85, 0.04], [-0.04, 0.85]]), np.array([0.0, 1.6])),
        (np.array([[0.2, -0.26], [0.23, 0.22]]), np.array([0.0, 1.6])),
        (np.array([[-0.15, 0.28], [0.26, 0.24]]), np.array([0.0, 0.44])),
    ]
    return _ifs(n, maps, [(0.0, 0.0)])


def gen_vicsek(n, p):
    offs = [(1 / 3, 1 / 3), (1 / 3, 0.0), (1 / 3, 2 / 3),
            (0.0, 1 / 3), (2 / 3, 1 / 3)]
    maps = [_scale_shift(1 / 3, b) for b in offs]
    return _ifs(n, maps, [(0.5, 0.5)])


# ======================================================================
# 分类目录
# ======================================================================
CATEGORIES = [
    ("函数级数类", [
        {"name": "牛奶冻曲线 (Takagi)",
         "desc": "b(x)=Σ s(2ᵏx)/2ᵏ, 处处连续却处处不可导的经典分形函数。",
         "formula": "b(x) = Σ_{k=0..N−1} s(2ᵏx)/2ᵏ,  s(x)=min(x−⌊x⌋, ⌈x⌉−x)",
         "kind": "line", "equal": False, "cap": 24, "init": 8,
         "params": [],
         "zoom": {"x": lambda n, p: (1 / 3 - (1 / 3) ** (n + 1),
                                     1 / 3 + (2 / 3) ** (n + 1))},
         "gen": gen_takagi},
        {"name": "Takagi–Landsberg 曲线",
         "desc": "把权重 1/2 推广为 w, |w|<1; w 越大曲线越「粗糙」。",
         "formula": "T_w(x) = Σ_{k=0..N−1} wᵏ·s(2ᵏx),  |w| < 1",
         "kind": "line", "equal": False, "cap": 24, "init": 8,
         "params": [{"key": "w", "label": "权重 w", "default": 0.6}],
         "zoom": {"x": lambda n, p: (1 / 3 - (1 / 3) ** (n + 1),
                                     1 / 3 + (2 / 3) ** (n + 1))},
         "gen": gen_takagi_landsberg},
        {"name": "Weierstrass 函数",
         "desc": "W(x)=Σ aᵏcos(bᵏπx), 0<a<1, b 为奇整数; ab>1 时处处不可导。",
         "formula": "W(x) = Σ_{k=0..N−1} aᵏ·cos(bᵏπx)",
         "kind": "line", "equal": False, "cap": 24, "init": 6,
         "params": [{"key": "a", "label": "振幅比 a", "default": 0.5},
                    {"key": "b", "label": "频率比 b", "default": 7.0}],
         "zoom": {"x": lambda n, p: (0.0, 2.0 / p["b"] ** n)},
         "gen": gen_weierstrass},
        {"name": "Riemann 病态函数",
         "desc": "R(x)=Σ sin(k²x)/k², 系数按 1/k² 衰减但相位 k² 使其高度振荡。",
         "formula": "R(x) = Σ_{k=1..N} sin(k²x)/k²",
         "kind": "line", "equal": False, "cap": 200, "init": 40,
         "params": [],
         "zoom": {"x": [5, 0.25, 0.75], "base": (0.0, 2 * np.pi)},
         "gen": gen_riemann},
    ]),
    ("几何迭代类", [
        {"name": "Koch 曲线",
         "desc": "每条线段三等分, 中段代之以等边三角形的两边, 反复迭代。",
         "formula": "生成元 0→1/3→(1/2+i√3/6)→2/3→1, 每段缩为 1/3",
         "kind": "line", "equal": True, "cap": 7, "init": 4,
         "params": [], "zoom": {"parts": 4}, "gen": gen_koch_curve},
        {"name": "Koch 雪花",
         "desc": "以正三角形为初始器, 三边同时做 Koch 替换, 周长无限而面积有限。",
         "formula": "初始器为正三角形, 生成元同 Koch 曲线",
         "kind": "line", "equal": True, "cap": 7, "init": 4,
         "params": [], "zoom": {"parts": 3, "base_segments": 3}, "gen": gen_koch_snowflake},
        {"name": "Koch 反雪花",
         "desc": "三角形向内凹陷的 Koch 变体, 形成镂空雪花。",
         "formula": "生成元 0→1/3→(1/2−i√3/6)→2/3→1 (向内)",
         "kind": "line", "equal": True, "cap": 7, "init": 4,
         "params": [], "zoom": {"parts": 3, "base_segments": 3}, "gen": gen_koch_anti},
        {"name": "Minkowski 香肠",
         "desc": "每段四等分, 中间两段代之以两个正方形的三条边, 共 8 段。",
         "formula": "生成元含 8 段, 每段缩为 1/4 (二次 Koch 型)",
         "kind": "line", "equal": True, "cap": 5, "init": 3,
         "params": [], "zoom": {"parts": 8}, "gen": gen_minkowski},
        {"name": "二次 Koch 岛",
         "desc": "以正方形为初始器施加 Minkowski 生成元, 得到封闭的「香肠岛」。",
         "formula": "初始器为正方形, 生成元同 Minkowski 香肠",
         "kind": "line", "equal": True, "cap": 5, "init": 3,
         "params": [], "zoom": {"parts": 4, "base_segments": 4}, "gen": gen_koch_island},
        {"name": "Lévy C 曲线",
         "desc": "每段代之以等腰直角三角形的两腰, 形似字母 C。",
         "formula": "生成元 0→(1+i)/2→1, 每段缩为 1/√2",
         "kind": "line", "equal": True, "cap": 14, "init": 8,
         "params": [], "zoom": {"parts": 2}, "gen": gen_levy},
        {"name": "Heighway 龙形曲线",
         "desc": "L-system: X→X+YF+, Y→−FX−Y, 直角转向, 折纸般的自相似龙。",
         "formula": "公理 FX, 规则 X→X+YF+, Y→−FX−Y, 转角 90°",
         "kind": "line", "equal": True, "cap": 16, "init": 10,
         "params": [], "zoom": {"parts": 2}, "gen": gen_dragon},
    ]),
    ("空间填充类", [
        {"name": "Hilbert 曲线",
         "desc": "递归四分网格的连续遍历, 极限充满整个正方形。",
         "formula": "2ⁿ×2ⁿ 网格, 索引 d 经位变换映射到 (x,y)",
         "kind": "line", "equal": True, "cap": 7, "init": 4,
         "params": [], "zoom": {"parts": 4}, "gen": gen_hilbert},
        {"name": "Peano 曲线",
         "desc": "最早的空間填充曲线, 递归三分网格 (3×3) 遍历。",
         "formula": "L-system 转角 90°, 每级细分为 9 段",
         "kind": "line", "equal": True, "cap": 5, "init": 3,
         "params": [], "zoom": {"parts": 9}, "gen": gen_peano},
        {"name": "Moore 曲线",
         "desc": "Hilbert 曲线的闭合变体, 首尾相接形成环路。",
         "formula": "公理 LFL+F+LFL, 规则同 Hilbert 型, 转角 90°",
         "kind": "line", "equal": True, "cap": 6, "init": 3,
         "params": [], "zoom": {"parts": 4}, "gen": gen_moore},
        {"name": "Gosper 曲线 (流雪花)",
         "desc": "六边形网格的空间填充曲线, 边界为分形雪花状。",
         "formula": "公理 A, 规则 A→A−B−−B+A++AA+B− 等, 转角 60°, 每级 7 段",
         "kind": "line", "equal": True, "cap": 5, "init": 3,
         "params": [], "zoom": {"parts": 7}, "gen": gen_gosper},
    ]),
    ("递归分支类", [
        {"name": "二叉分形树",
         "desc": "每根树枝末端生出两根子枝, 长度按比例缩短、方向偏转 ±θ。",
         "formula": "子枝长 = k·L, 方向 = 父方向旋转 ±θ",
         "kind": "line", "equal": True, "cap": 13, "init": 8,
         "params": [{"key": "angle", "label": "分岔角 θ/°", "default": 25.0},
                    {"key": "ratio", "label": "长度比 k", "default": 0.7}],
         "zoom": {"tree": 2, "focus": (0.0, 1.0),
                  "ratio": lambda p: p["ratio"], "span": 6.0},
         "gen": gen_tree_binary},
        {"name": "毕达哥拉斯树",
         "desc": "每个正方形顶边架一个直角三角形, 两腰上再各生一个正方形。",
         "formula": "顶边向量 t, 顶点 = 左端 + t·cosθ·e^{iθ}",
         "kind": "line", "equal": True, "cap": 11, "init": 7,
         "params": [{"key": "angle", "label": "三角角 θ/°", "default": 45.0}],
         "zoom": {"tree": 4, "focus": (0.0, 1.0),
                  "ratio": lambda p: np.cos(np.deg2rad(p["angle"])),
                  "span": 6.0},
         "gen": gen_pythagoras},
        {"name": "随机分形树",
         "desc": "在二叉树基础上对长度与角度加入随机扰动 (固定种子, 逐层一致)。",
         "formula": "子枝长 = k·L·rand(rL), 偏角 = θ·rand(rTh)",
         "kind": "line", "equal": True, "cap": 12, "init": 8,
         "params": [{"key": "angle", "label": "分岔角 θ/°", "default": 20.0},
                    {"key": "ratio", "label": "长度比 k", "default": 0.72},
                    {"key": "rL", "label": "长度随机度", "default": 0.5},
                    {"key": "rTh", "label": "角度随机度", "default": 0.6}],
         "zoom": {"tree": 2, "focus": (0.0, 1.0),
                  "ratio": lambda p: p["ratio"], "span": 6.0},
         "gen": gen_tree_random},
        {"name": "三维分形树 (投影)",
         "desc": "三维空间中每枝按 120° 方位生出三根子枝, 正交投影到平面显示。",
         "formula": "dx=Lcosθcosφ, dy=Lcosθsinφ, dz=Lsinθ; 投影 (x+0.45y, z+0.25y)",
         "kind": "line", "equal": True, "cap": 7, "init": 5,
         "params": [{"key": "angle", "label": "倾角 θ/°", "default": 35.0},
                    {"key": "ratio", "label": "长度比 k", "default": 0.6}],
         "zoom": {"tree": 3, "focus": (0.0, 1.0),
                  "ratio": lambda p: p["ratio"], "span": 6.0},
         "gen": gen_tree_3d},
    ]),
    ("迭代函数系统", [
        {"name": "Sierpinski 三角形",
         "desc": "三个压缩 1/2 的仿射映射反复作用, 吸引子为镂空三角形。",
         "formula": "f_i(x) = x/2 + v_i/2, v_i 为三角形三顶点",
         "kind": "scatter", "equal": True, "cap": 9, "init": 6,
         "params": [], "zoom": {"parts": 3}, "gen": gen_sierpinski_triangle},
        {"name": "Sierpinski 地毯",
         "desc": "八个压缩 1/3 的映射 (挖去中心), 吸引子为镂空正方形。",
         "formula": "f_ij(x) = x/3 + (i,j)/3, (i,j)≠(1,1)",
         "kind": "scatter", "equal": True, "cap": 5, "init": 4,
         "params": [], "zoom": {"parts": 8}, "gen": gen_sierpinski_carpet},
        {"name": "Barnsley 蕨",
         "desc": "四个仿射映射 (茎/主叶/左小叶/右小叶) 的吸引子, 形似蕨类叶片。",
         "formula": "x -> A_i x + b_i, i=1..4 (经典 Barnsley 系数)",
         "kind": "scatter", "equal": True, "cap": 8, "init": 6,
         "params": [],
         "zoom": {"focus": (0.0, 5.0), "ratio": 0.85, "span": 20.0},
         "gen": gen_barnsley_fern},
        {"name": "Vicsek 十字分形",
         "desc": "五个压缩 1/3 的映射 (中心 + 四边中点), 吸引子为十字骨架。",
         "formula": "f(x) = x/3 + offset, offset ∈ {中心, 四边中点}",
         "kind": "scatter", "equal": True, "cap": 6, "init": 4,
         "params": [], "zoom": {"parts": 5}, "gen": gen_vicsek},
    ]),
]


# ======================================================================
# 每曲线自动坐标变化参数: 见 CATEGORIES 各 entry 的 "zoom" 键。
#
# 函数级数类 —— 自变量 (定义域) 缩放, 而非绘图范围缩放:
#   "zoom": {"x": <规格>, "base": (a, b)}
#   <规格> 两种形式:
#     [every, lo, hi]  相对区间: 每 every 步把当前定义域 [a,b] 收缩到
#                      [a+lo(b-a), a+hi(b-a)]。如 [5,0.25,0.75] 作用于
#                      [1,2] 一步后得 [1.25,1.75]; 起始域取 base。
#     callable(n, p)   显式逐步: 直接返回第 n 步起止 (x0,x1), 可依赖参数 p。
#   缩放只改自变量定义域, 采样网格 GRID_X 恒定 —— 借自相似性在小域内重排
#   网格即可看清细节, 计算量不随 zoom 增长 (否则只能不断细分网格而爆炸)。
#   Y 轴一般不手动缩放, 由计算值自动适配。牛奶冻曲线参照 CSDN 博客方案:
#   定义域 [1/3-(1/3)^n, 1/3+(2/3)^n] 向 x=1/3 收缩 (1/3 的二进制 0.0101…
#   使低频项斜率正负交替相消, 去趋势后纯为自相似副本), 网格恒定、Y 自适配。
#
# 几何迭代 / 空间填充 / IFS / 递归分支类 —— 视窗缩放到自相似子副本:
#   "zoom": {"parts": N, "base_segments": B}
#                                       按首子副本自身坐标系取景并外扩 sqrt(N),
#                                       多段初始器用 B 定位真正的嵌套首副本
#   "zoom": {"tree": branching, ...}    按首枝路径的当前末端取景, 视窗随枝长收缩
#   "zoom": {"focus": (fx,fy), "ratio": r 或 callable(p), "span": s}
#                                       围绕焦点的方形视窗按 r^e 连续收缩
#   子副本包围盒直接来自生成器输出, 避免把不同迭代因子误写成固定倍率。
# ======================================================================
ZOOM_SPEED = 0.5


def preset_bounds(xs, ys, n, zoom, kind='line', params=None):
    """返回首子副本的预设视窗；函数级数类由 zoom_domain 处理。"""
    if not zoom or n <= 1:
        return None
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    if 'parts' in zoom:
        parts = int(zoom['parts'])
        count = ((len(xs) - 1) // (int(zoom.get('base_segments', 1)) *
                                   parts ** (n - 1)) + 1 if kind == 'line'
                 else len(xs) // parts)
        cx, cy = xs[:count], ys[:count]
        finite = np.isfinite(cx) & np.isfinite(cy)
        if not finite.any():
            return None
        inflation = parts ** (ZOOM_SPEED / 2.0) if kind == 'line' else 1.0
        if kind == 'line':
            indices = np.flatnonzero(finite)
            start = np.array([cx[indices[0]], cy[indices[0]]])
            end = np.array([cx[indices[-1]], cy[indices[-1]]])
            chord = end - start
            length = float(np.linalg.norm(chord))
            if length > 1e-15:
                u = chord / length
                v = np.array([-u[1], u[0]])
                delta = np.column_stack([cx[finite], cy[finite]]) - start
                along, across = delta @ u, delta @ v
                a0, a1 = float(along.min()), float(along.max())
                b0, b1 = float(across.min()), float(across.max())
                am, bm = (a0 + a1) / 2.0, (b0 + b1) / 2.0
                ah, bh = (a1 - a0) * inflation / 2.0, (b1 - b0) * inflation / 2.0
                corners = np.array([start + u * (am + da * ah) +
                                    v * (bm + db * bh)
                                    for da, db in ((-1, -1), (-1, 1),
                                                   (1, -1), (1, 1))])
                return (float(corners[:, 0].min()), float(corners[:, 0].max()),
                        float(corners[:, 1].min()), float(corners[:, 1].max()))
        all_finite = np.isfinite(xs) & np.isfinite(ys)
        fx0, fx1 = float(xs[all_finite].min()), float(xs[all_finite].max())
        fy0, fy1 = float(ys[all_finite].min()), float(ys[all_finite].max())
        x0, x1 = float(cx[finite].min()), float(cx[finite].max())
        y0, y1 = float(cy[finite].min()), float(cy[finite].max())
        extra = inflation - 1.0
        if (x0 + x1) <= (fx0 + fx1):
            xlo, xhi = x0, min(fx1, x1 + (x1 - x0) * extra)
        else:
            xlo, xhi = max(fx0, x0 - (x1 - x0) * extra), x1
        if (y0 + y1) <= (fy0 + fy1):
            ylo, yhi = y0, min(fy1, y1 + (y1 - y0) * extra)
        else:
            ylo, yhi = max(fy0, y0 - (y1 - y0) * extra), y1
        return xlo, xhi, ylo, yhi
    if 'tree' in zoom:
        branching = int(zoom['tree'])
        level_start = 0
        for level in range(n):
            level_start += branching ** level
        index = min(level_start * 3 + 1, len(xs) - 1)
        if not (np.isfinite(xs[index]) and np.isfinite(ys[index])):
            valid = np.flatnonzero(np.isfinite(xs[:index + 1]) &
                                   np.isfinite(ys[:index + 1]))
            if not valid.size:
                return None
            index = int(valid[-1])
        tipx, tipy = float(xs[index]), float(ys[index])
        ratio = zoom.get('ratio', 1.0)
        ratio = ratio(params or {}) if callable(ratio) else ratio
        if not np.isfinite(ratio) or ratio <= 0:
            return None
        half = float(zoom['span']) * float(ratio) ** n / 2.0
        return tipx - half, tipx + half, tipy - half, tipy + half
    if 'focus' in zoom and 'span' in zoom:
        ratio = zoom.get('ratio', 1.0)
        ratio = ratio(params or {}) if callable(ratio) else ratio
        if not np.isfinite(ratio) or ratio <= 0:
            return None
        half = float(zoom['span']) * float(ratio) ** (ZOOM_SPEED * (n - 1)) / 2.0
        focus = zoom['focus']
        return (float(focus[0]) - half, float(focus[0]) + half,
                float(focus[1]) - half, float(focus[1]) + half)
    return None


def zoom_domain(zoom, n, p):
    """函数级数类自变量定义域缩放: 由 zoom 规格求第 n 步的 (x0, x1)。

    zoom['x'] 为 [every, lo, hi] (相对区间, 起始域 zoom['base']) 或
    callable(n, p) -> (x0, x1) (显式逐步)。无 'x' 规格返回 None。
    返回的是自变量定义域, 采样网格恒定, 计算量不随 n 增长。
    """
    if not zoom or "x" not in zoom:
        return None
    zx = zoom["x"]
    if callable(zx):
        return tuple(zx(n, p))
    every, lo, hi = zx
    a, b = zoom.get("base", (0.0, 1.0))
    m = n // every
    if m <= 0:
        return (a, b)
    w = b - a
    r = hi - lo
    if r == 1.0:                      # 无收缩, 每步平移 lo*w
        a0 = a + lo * w * m
        return (a0, a0 + w)
    a0 = a + lo * w * (1.0 - r ** m) / (1.0 - r)
    return (a0, a0 + w * r ** m)


# ======================================================================
# 自测
# ======================================================================
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    # ---- 通用工具 ----
    check('_lsys Koch 一步替换',
          _lsys('F', {'F': 'F+F-F-F+F'}, 1) == 'F+F-F-F+F')
    check('_lsys 零步恒等', _lsys('FX', {'X': 'X+YF+'}, 0) == 'FX')
    xs, ys = _turtle('FF', 90.0)
    check('_turtle 直线前进', np.allclose(xs, [0, 1, 2]) and
          np.allclose(ys, [0, 0, 0]))
    xs, ys = _turtle('F+F', 90.0)
    check('_turtle 左转 90°', np.allclose(xs, [0, 1, 1]) and
          np.allclose(ys, [0, 0, 1]))
    xs, ys = _normalize(np.array([0., 2., np.nan]),
                        np.array([0., 1., np.nan]))
    check('_normalize 最长边=1 保纵横比',
          np.nanmax(xs) == 1.0 and np.nanmin(xs) == 0.0 and
          np.nanmax(ys) == 0.5 and np.isnan(xs[2]))
    xs, ys = _segments([(0j, 1 + 1j)])
    check('_segments nan 断点', len(xs) == 3 and np.isnan(xs[2]) and
          xs[0] == 0 and ys[1] == 1)
    check('_tri 三角波', np.allclose(_tri(np.array([0., .25, .5, 1.])),
                                     [0., .25, .5, 0.]))

    # ---- 几何迭代 ----
    for n in (1, 3, 5):
        xs, ys = gen_koch_curve(n, {})
        check(f'Koch 曲线 n={n} 段数=4^n',
              len(xs) == 4 ** n + 1 and np.isfinite(xs).all() and
              np.isfinite(ys).all() and xs.min() >= -1e-12 and
              xs.max() <= 1 + 1e-12)
    xs, ys = gen_koch_snowflake(3, {})
    check('Koch 雪花闭合', abs(xs[0] - xs[-1]) < 1e-12 and
          abs(ys[0] - ys[-1]) < 1e-12 and len(xs) == 3 * 4 ** 3 + 1)
    xs, ys = gen_koch_anti(2, {})
    _, ysf = gen_koch_snowflake(2, {})
    check('Koch 反雪花向内凹 (不低于底边, 与雪花相异)',
          ys.min() >= -1e-12 and ysf.min() < 0 and
          np.isfinite(ys).all())
    xs, ys = gen_minkowski(3, {})
    check('Minkowski 段数=8^n', len(xs) == 8 ** 3 + 1)
    xs, ys = gen_levy(4, {})
    check('Lévy 段数=2^n', len(xs) == 2 ** 4 + 1)
    xs, ys = gen_dragon(8, {})
    check('龙形归一化范围', len(xs) == 2 ** 8 + 1 and
          0 <= xs.min() and xs.max() <= 1 + 1e-12 and
          0 <= ys.min() and ys.max() <= 1 + 1e-12)

    # ---- 空间填充 ----
    for n in (2, 3):
        side = 2 ** n
        pts = [_hilbert_d2xy(side, d) for d in range(side * side)]
        check(f'Hilbert n={n} 网格双射',
              len(set(pts)) == 4 ** n and
              all(0 <= x < side and 0 <= y < side for x, y in pts))
        xs, ys = gen_hilbert(n, {})
        check(f'Hilbert n={n} 点数=4^n 且归一到 [0,1]',
              len(xs) == 4 ** n and xs.min() == 0 and xs.max() == 1 and
              ys.min() == 0 and ys.max() == 1)
    xs, ys = gen_peano(2, {})
    check('Peano 点数=9^n', len(xs) == 9 ** 2 and
          np.isfinite(xs).all())
    s = _lsys('LFL+F+LFL', {'L': '+RF-LFL-RF+', 'R': '-LF+RFR+FL-'}, 2)
    xr, yr = _turtle(s, 90.0)
    check('Moore 环路 (首尾相邻, 末边闭合)',
          abs(abs(complex(xr[-1] - xr[0], yr[-1] - yr[0])) - 1) < 1e-9
          and len(xr) == 4 ** 2 * 4)
    xs, ys = gen_gosper(2, {})
    check('Gosper 段数=7^n', len(xs) == 7 ** 2 + 1 and
          np.isfinite(xs).all())

    # ---- 函数级数 ----
    xs, ys = gen_takagi(12, {})
    check('Takagi 有限且连续', len(xs) == GRID_X and
          np.isfinite(ys).all() and np.max(np.abs(np.diff(ys))) < 0.01)
    check('Takagi 峰值≈2/3 且位置合理',
          abs(ys.max() - 2 / 3) < 0.01 and
          0.2 < xs[np.argmax(ys)] < 0.8 and ys[0] < 1e-12)
    xs, ys = gen_takagi_landsberg(10, {'w': 0.5})
    _, yt = gen_takagi(10, {})
    check('Takagi–Landsberg w=0.5 退化为 Takagi', np.allclose(ys, yt))
    pw = {'a': 0.5, 'b': 7.0}
    x6, y6 = gen_weierstrass(6, pw)
    x9, y9 = gen_weierstrass(9, pw)
    check('Weierstrass 有限且项数随 n 增加',
          len(x6) == len(x9) == GRID_X and np.isfinite(y9).all() and
          not np.allclose(y6, y9))
    x4, y4 = gen_riemann(4, {})
    x40, y40 = gen_riemann(40, {})
    check('Riemann 有限且项数随 n 增加',
          len(x4) == len(x40) == GRID_X and np.isfinite(y40).all() and
          not np.allclose(y4, y40))

    # ---- 递归分支 ----
    pt = {'angle': 25.0, 'ratio': 0.7}
    xs, ys = gen_tree_binary(5, pt)
    check('二叉树段数=2^(n+1)-1', np.isfinite(xs).sum() ==
          2 * (2 ** 6 - 1))
    pr = {'angle': 20.0, 'ratio': 0.72, 'rL': 0.5, 'rTh': 0.6}
    xa, ya = gen_tree_random(6, pr)
    xb, yb = gen_tree_random(6, pr)
    check('随机树固定种子可复现',
          np.array_equal(xa, xb, equal_nan=True) and
          np.array_equal(ya, yb, equal_nan=True))
    xs, ys = gen_tree_3d(3, {'angle': 35.0, 'ratio': 0.6})
    check('三维树段数=(3^(n+1)-1)/2', np.isfinite(xs).sum() ==
          2 * ((3 ** 4 - 1) // 2))
    d = _tilt(np.array([0., 0., 1.]), np.deg2rad(35.0), 0.0)
    check('_tilt 单位长且偏转角正确',
          abs(np.linalg.norm(d) - 1) < 1e-12 and
          abs(d[2] - np.cos(np.deg2rad(35.0))) < 1e-12)

    # ---- IFS ----
    xs, ys = gen_sierpinski_triangle(4, {})
    check('Sierpinski 三角点数=3^(n+1)', len(xs) == 3 ** 5 and
          np.isfinite(xs).all() and ys.max() <= np.sqrt(3) / 2 + 1e-12)
    xs, ys = gen_sierpinski_carpet(3, {})
    check('Sierpinski 地毯点数=8^n', len(xs) == 8 ** 3 and
          xs.min() >= 0 and xs.max() <= 1)
    xs, ys = gen_barnsley_fern(8, {})
    check('Barnsley 蕨有界 (y∈[0,10], 确定性迭代自种子加密)',
          len(xs) == 4 ** 8 and ys.min() >= -1e-9 and
          7 < ys.max() <= 10 and np.abs(xs).max() < 3)
    xs, ys = gen_vicsek(3, {})
    check('Vicsek 点数=5^n', len(xs) == 5 ** 3 and
          xs.min() >= 0 and xs.max() <= 1)

    # ---- 自变量缩放 zoom ----
    zrel = {"x": [5, 0.25, 0.75], "base": (1.0, 2.0)}
    check('zoom 相对形式 n<every 不收缩',
          zoom_domain(zrel, 4, {}) == (1.0, 2.0))
    check('zoom 相对形式 [5,.25,.75] 一步 [1,2]->[1.25,1.75]',
          np.allclose(zoom_domain(zrel, 5, {}), (1.25, 1.75)))
    check('zoom 相对形式两步 -> [1.375,1.625]',
          np.allclose(zoom_domain(zrel, 10, {}), (1.375, 1.625)))
    zexp = {"x": lambda n, p: (1 / 3 - (1 / 3) ** (n + 1),
                               1 / 3 + (2 / 3) ** (n + 1))}
    check('zoom 显式形式 n=0 完整域 [0,1]',
          np.allclose(zoom_domain(zexp, 0, {}), (0.0, 1.0)))
    check('zoom 显式形式 n=1 -> [2/9,7/9]',
          np.allclose(zoom_domain(zexp, 1, {}), (2 / 9, 7 / 9)))
    check('zoom 显式形式可依赖参数 p',
          np.allclose(zoom_domain(
              {"x": lambda n, p: (0.0, 2.0 / p["b"] ** n)},
              2, {"b": 7.0}), (0.0, 2.0 / 49)))
    check('zoom 无 x 规格返回 None',
          zoom_domain({"parts": 4}, 3, {}) is None and
          zoom_domain(None, 3, {}) is None)
    tk_zoom = CATEGORIES[0][1][0]["zoom"]
    d0 = zoom_domain(tk_zoom, 0, {})
    d5 = zoom_domain(tk_zoom, 5, {})
    xa, ya = gen_takagi(12, {"_win": d0})
    xb, yb = gen_takagi(12, {"_win": d5})
    check('Takagi 博客方案: 定义域向 1/3 收缩',
          np.allclose(d0, (0.0, 1.0)) and d5[0] < 1 / 3 < d5[1] and
          (d5[1] - d5[0]) < (d0[1] - d0[0]))
    check('Takagi zoom 网格恒定 (计算量不增)',
          len(xa) == len(xb) == GRID_X and
          np.allclose([xb[0], xb[-1]], d5) and np.isfinite(yb).all())

    # ---- x/y 坐标视窗: 0 固定, 比例/周期可设, 手动 ----
    check('数据适配两侧各留 10% 且忽略 NaN',
          np.allclose(fit_axis(np.array([0., 2., np.nan])), (-0.2, 2.2)))
    check('零跨度与空数据视窗不退化',
          np.allclose(fit_axis(np.array([1., 1.])), (0.9, 1.1)) and
          fit_axis(np.array([np.nan]), (-2., 3.)) == (-2., 3.))
    for kwargs in ({'mode': 'bad'}, {'every': -1}, {'every': 1.5},
                   {'mode': 'manual'}, {'limits': (2., 1.)},
                   {'lower': .8, 'upper': .2}):
        try:
            AxisScale(**kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f'非法坐标设置未拒绝: {kwargs}')
    check('AxisScale 拒绝非法模式、周期、比例与坐标限', True)
    xa = np.array([0., 1., 2.])
    ya = np.array([0., 2., 4.])
    base = (-2., 2., -4., 4.)
    ratio = AxisScale(every=5, lower=.1, upper=.9)
    cropped = frame_bounds(xa, ya, 5, ratio, ratio, base)
    check('每 5 步将 x/y 视窗收缩到原来的 0.1~0.9',
          np.allclose(cropped, (-1.6, 1.6, -3.2, 3.2)))
    held = frame_bounds(np.array([0., 3.]), np.array([0., 8.]), 4,
                        ratio, ratio, base)
    second = frame_bounds(np.array([0., 3.]), np.array([0., 8.]), 10,
                          ratio, ratio, cropped)
    check('周期内沿用旧视窗，下一周期基于上次视窗继续收缩',
          held == base and np.allclose(second, (-1.28, 1.28, -2.56, 2.56)))
    identity = AxisScale(lower=0., upper=1.)
    check('0,1,n 表示不缩放',
          frame_bounds(xa, ya, 7, identity, identity, base) == base)
    fixed = AxisScale(every=0, limits=(-5., 5.))
    check('周期 0 固定坐标轴',
          frame_bounds(xa, ya, 100, fixed, fixed, base)[:2] == (-5., 5.))
    mixed = frame_bounds(np.array([0., 3.]), np.array([0., 8.]), 1,
                         ratio, fixed, base)
    check('x/y 可分别设置比例周期与固定',
          mixed[:2] == base[:2] and mixed[2:] == (-5., 5.))
    fitting = AxisScale(mode='fit')
    check('数据适配模式按当前有限数据更新',
          np.allclose(frame_bounds(xa, ya, 1, fitting, fitting, base),
                      (-0.2, 2.2, -0.4, 4.4)))
    manual = AxisScale(mode='manual', limits=(-7., 9.))
    check('手动坐标优先于自动周期',
          frame_bounds(xa, ya, 2, manual, manual, base) ==
          (-7., 9., -7., 9.))

    check('预设视窗在初始深度沿用完整数据',
          preset_bounds(np.array([0., 1.]), np.array([0., 1.]), 0,
                        {'parts': 4}) is None)
    kx, ky = gen_koch_snowflake(3, {})
    snowflake_zoom = next(f['zoom'] for f in CATEGORIES[1][1]
                          if f['name'] == 'Koch 雪花')
    kb = preset_bounds(kx, ky, 3, snowflake_zoom)
    check('Koch 雪花按每级 3 段首子副本缩放',
          kb is not None and kb[1] - kb[0] < np.ptp(kx) and
          kb[3] - kb[2] < np.ptp(ky))
    for name in ('Koch 曲线', 'Minkowski 香肠', 'Hilbert 曲线',
                 'Sierpinski 三角形', 'Vicsek 十字分形'):
        f = next(item for _, fs in CATEGORIES for item in fs if item['name'] == name)
        p = {s['key']: s['default'] for s in f['params']}
        px, py = f['gen'](2, p)
        pb = preset_bounds(px, py, 2, f['zoom'], f['kind'], p)
        check(f'{name} 预设视窗进入首子副本',
              pb is not None and np.isfinite(pb).all() and
              pb[0] < pb[1] and pb[2] < pb[3])
    tree = next(f for f in CATEGORIES[3][1] if f['name'] == '二叉分形树')
    tp = {s['key']: s['default'] for s in tree['params']}
    tx, ty = gen_tree_binary(4, tp)
    tb = preset_bounds(tx, ty, 4, tree['zoom'], 'line', tp)
    check('树类预设视窗跟随首枝末端而非固定 y=1',
          tb is not None and np.isfinite(tb).all() and
          abs((tb[2] + tb[3]) / 2 - 1) > .5 and tb[3] - tb[2] < 2.0)

    # ---- 目录完整性: 全部 23 个生成器在初始深度可运行 ----
    entries = [f for _, fs in CATEGORIES for f in fs]
    check('CATEGORIES 5 类 23 个', len(CATEGORIES) == 5 and
          len(entries) == 23)
    check('全部 23 曲线均带 zoom 参数', all('zoom' in f for f in entries))
    bad = []
    bad_bounds = []
    for f in entries:
        p = {s['key']: s['default'] for s in f['params']}
        gx, gy = f['gen'](f['init'], p)
        if not (len(gx) == len(gy) and np.isfinite(gx).any()):
            bad.append(f['name'])
        if 'x' not in f['zoom']:
            bounds = preset_bounds(gx, gy, f['init'], f['zoom'], f['kind'], p)
            if bounds is None or not np.isfinite(bounds).all():
                bad_bounds.append(f['name'])
    check('全部生成器初始深度可运行', not bad)
    check('全部几何/分支/IFS 预设初始视窗有限', not bad_bounds)

    print(f'FRACTAL_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()