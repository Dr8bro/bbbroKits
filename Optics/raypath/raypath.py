"""2D 几何光学核心（纯 Python，无第三方依赖）。

内容：
- 直线 / 圆弧 / 圆 的几何工具
- 光线与线段、圆弧的求交
- 反射、折射（矢量形式 Snell，含全反射判定）、Fresnel 反射率
- Element：光学元件（线段/圆弧边，可标记为全反镜），光线树递归追迹
- 元件构造器：透镜、平面镜、棱镜、正多边形
- 光源：单光线、扇形、平行光束

谐振腔 ABCD 分析见 cavity.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '几何光线追迹：自定义光学表面/渐晕/世界视图',
    'features': ['自定义光学表面序列插入', 'Snell/Fresnel 与全反射判定', '选中表面参数 ±50 滑条微调'],
}
import math

EPS = 1e-9
BIG = 1e6
TAU = 2 * math.pi

# ---------------- 向量 ----------------
dot = lambda a,b : a[0] * b[0] + a[1] * b[1]

norm = lambda a : math.hypot(a[0], a[1])

perp = lambda a : (-a[1], a[0])

def unit(a):
    r = norm(a)
    return (a[0] / r, a[1] / r)

# ---------------- 直线 ----------------
def line_from_points(p, q):
    """两点定直线，返回归一化 (a,b,c)，ax+by+c=0。"""
    a = q[1] - p[1]
    b = p[0] - q[0]
    r = math.hypot(a, b)
    if r < EPS:
        raise ValueError('两点重合，无法定直线')
    return (a / r, b / r, -(a * p[0] + b * p[1]) / r)

def line_from_angle(theta, p):
    """过 p、与 x 轴夹角 theta 的直线。"""
    a, b = math.sin(theta), -math.cos(theta)
    return (a, b, -(a * p[0] + b * p[1]))

def line_direction(abc):
    """直线正方向（与 x 轴夹角在 [0, pi) 内）。"""
    return (-abc[1], abc[0])

def line_angle(abc):
    d = line_direction(abc)
    return math.atan2(d[1], d[0])

# ---------------- 圆与弧 ----------------
# 弧统一表示为三点 (A, B, M)：两端点与弧上中点，约定为劣弧
def circle_from_three(p1, p2, p3):
    """三点定圆，返回 (center, radius)。"""
    ax, ay = p1
    bx, by = p2
    cx, cy = p3
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < EPS:
        raise ValueError('三点共线，无法定圆')
    ux = ((ax ** 2 + ay ** 2) * (by - cy) + (bx ** 2 + by ** 2) * (cy - ay)
          + (cx ** 2 + cy ** 2) * (ay - by)) / d
    uy = ((ax ** 2 + ay ** 2) * (cx - bx) + (bx ** 2 + by ** 2) * (ax - cx)
          + (cx ** 2 + cy ** 2) * (bx - ax)) / d
    return (ux, uy), math.hypot(ax - ux, ay - uy)


def arc_circle(arc):
    return circle_from_three(arc[0], arc[1], arc[2])

def arc_span(arc):
    """返回 (center, radius, lo, hi)：逆时针角区间 [lo, hi] 覆盖劣弧。"""
    center, r = arc_circle(arc)
    ang = [math.atan2(p[1] - center[1], p[0] - center[0]) for p in arc]
    a_ab = (ang[1] - ang[0]) % TAU
    a_am = (ang[2] - ang[0]) % TAU
    if a_am <= a_ab:
        return center, r, ang[0], ang[0] + a_ab
    return center, r, ang[0] - (TAU - a_ab), ang[0]


def angle_on_arc(center, lo, hi, p):
    a = math.atan2(p[1] - center[1], p[0] - center[0])
    return (a - lo) % TAU <= (hi - lo) + 1e-7


def tangent_line(point, arc):
    """弧在 point 处的切线（归一化 abc）。"""
    center, _ = arc_circle(arc)
    n = unit((point[0] - center[0], point[1] - center[1]))
    return (n[0], n[1], -dot(n, point))

# ---------------- 求交 ----------------
def ray_segment(p, d, seg):
    """光线 p+t d 与线段 seg=(a,b) 的交点参数 t；无交返回 None。"""
    a, b = seg
    e = (b[0] - a[0], b[1] - a[1])
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < EPS:
        return None
    w = (a[0] - p[0], a[1] - p[1])
    t = (e[1] * w[0] - e[0] * w[1]) / den
    s = (d[1] * w[0] - d[0] * w[1]) / den
    if t > 1e-7 and -1e-9 <= s <= 1 + 1e-9:
        return t
    return None


def ray_arc(p, d, arc):
    """光线与劣弧的最近交点参数 t；无交返回 None。"""
    center, r, lo, hi = arc_span(arc)
    f = (p[0] - center[0], p[1] - center[1])
    b = dot(f, d)
    c = dot(f, f) - r * r
    disc = b * b - c
    if disc < 0:
        return None
    sq = math.sqrt(disc)
    for t in (-b - sq, -b + sq):
        if t > 1e-7:
            q = (p[0] + t * d[0], p[1] + t * d[1])
            if angle_on_arc(center, lo, hi, q):
                return t
    return None


def ray_edge(p, d, edge):
    if edge['kind'] == 'seg':
        t = ray_segment(p, d, edge['p'])
    else:
        t = ray_arc(p, d, edge['p'])
    if t is None:
        return None
    q = (p[0] + t * d[0], p[1] + t * d[1])
    return t, q


def edge_normal(edge, q, d):
    """交点 q 处表面法线，方向调整为迎向入射光（n·d < 0）。"""
    if edge['kind'] == 'seg':
        n = unit(perp((edge['p'][1][0] - edge['p'][0][0],
                       edge['p'][1][1] - edge['p'][0][1])))
    else:
        center, _ = arc_circle(edge['p'])
        n = unit((q[0] - center[0], q[1] - center[1]))
    if dot(n, d) > 0:
        n = (-n[0], -n[1])
    return n


# ---------------- 反射 / 折射 ----------------

def reflect(d, n):
    """n 需迎向入射光（n·d<0）。"""
    c = -dot(d, n)
    return (d[0] + 2 * c * n[0], d[1] + 2 * c * n[1])


def refract(d, n, n1, n2):
    """矢量 Snell；全反射返回 None。n 需迎向入射光。"""
    c1 = -dot(d, n)
    ratio = n1 / n2
    sin2 = ratio * ratio * (1 - c1 * c1)
    if sin2 > 1:
        return None
    c2 = math.sqrt(1 - sin2)
    k = ratio * c1 - c2
    return unit((ratio * d[0] + k * n[0], ratio * d[1] + k * n[1]))


def fresnel_R(c1, c2, n1, n2):
    """非偏振光功率反射率；c1、c2 为入射/折射角余弦。"""
    rs = (n1 * c1 - n2 * c2) / (n1 * c1 + n2 * c2)
    rp = (n1 * c2 - n2 * c1) / (n1 * c2 + n2 * c1)
    return 0.5 * (rs * rs + rp * rp)


def interface_hit(edge, p, d, n1, n2):
    """单界面一次作用：返回 dict(point, normal, refl, refr, R, tir)。"""
    hit = ray_edge(p, d, edge)
    if hit is None:
        return None
    _, q = hit
    n = edge_normal(edge, q, d)
    c1 = -dot(d, n)
    r_dir = reflect(d, n)
    t_dir = refract(d, n, n1, n2)
    if t_dir is None:
        return {'point': q, 'normal': n, 'refl': r_dir,
                'refr': None, 'R': 1.0, 'tir': True}
    c2 = -dot(t_dir, n)
    return {'point': q, 'normal': n, 'refl': r_dir, 'refr': t_dir,
            'R': fresnel_R(c1, c2, n1, n2), 'tir': False}


# ---------------- 光学元件与光线树追迹 ----------------

class Element:
    """一个光学元件：若干边（线段/圆弧），折射率 n；边可标记 mirror。

    边若带 'n_side'/'n_left'，分别表示表面右侧/左侧介质折射率
    （按几何法线定向），用于自定义多表面系统。
    """

    def __init__(self, edges, n=1.5):
        self.edges = edges
        self.n = n

    def move(self, offset):
        for edge in self.edges:
            edge['p'] = tuple((pt[0] + offset[0], pt[1] + offset[1])
                              for pt in edge['p'])
        return self

    def hit(self, p, d):
        """最近交点：(t, q, edge)。"""
        best = None
        for edge in self.edges:
            res = ray_edge(p, d, edge)
            if res is not None and (best is None or res[0] < best[0]):
                best = (res[0], res[1], edge)
        return best

    def trace(self, origin, direction, n_env=1.0, max_depth=8,
              min_I=0.01, max_segs=400):
        """追迹一条入射光线，返回 (segments, hits)。

        segment: {'p0', 'p1', 'I', 'depth'}；hits 为交点列表。
        反射/折射分支按 Fresnel 分配光强，递归到深度或光强截止。
        """
        segments = []
        hits = []

        def propagate(p, d, n_cur, inside, depth, I):
            if depth > max_depth or I < min_I or len(segments) >= max_segs:
                segments.append({'p0': p,
                                 'p1': (p[0] + BIG * d[0], p[1] + BIG * d[1]),
                                 'I': I, 'depth': depth})
                return
            best = self.hit(p, d)
            if best is None:
                segments.append({'p0': p,
                                 'p1': (p[0] + BIG * d[0], p[1] + BIG * d[1]),
                                 'I': I, 'depth': depth})
                return
            _, q, edge = best
            segments.append({'p0': p, 'p1': q, 'I': I, 'depth': depth})
            hits.append(q)
            n = edge_normal(edge, q, d)
            if edge.get('mirror'):
                propagate(q, reflect(d, n), n_cur, inside, depth + 1, I)
                return
            if 'n_side' in edge:
                # 几何法线强制指向右行方向；n_side 为右侧介质，
                # n_left 为左侧介质（缺省 1.0）
                if edge['kind'] == 'arc':
                    cen = arc_circle(edge['p'])[0]
                    g = unit((q[0] - cen[0], q[1] - cen[1]))
                else:
                    g = unit(perp((edge['p'][1][0] - edge['p'][0][0],
                                   edge['p'][1][1] - edge['p'][0][1])))
                if g[0] < 0 or (abs(g[0]) < 1e-9 and g[1] < 0):
                    g = (-g[0], -g[1])
                n_next = (edge['n_side'] if dot(d, g) > 0
                          else edge.get('n_left', 1.0))
            else:
                n_next = n_env if inside else self.n
            c1 = -dot(d, n)
            t_dir = refract(d, n, n_cur, n_next)
            if t_dir is None:  # 全反射
                propagate(q, reflect(d, n), n_cur, inside, depth + 1, I)
                return
            c2 = -dot(t_dir, n)
            R = fresnel_R(c1, c2, n_cur, n_next)
            propagate(q, reflect(d, n), n_cur, inside, depth + 1, I * R)
            propagate(q, t_dir, n_next, not inside, depth + 1, I * (1 - R))

        propagate(origin, unit(direction), n_env, False, 0, 1.0)
        return segments, hits


# ---------------- 元件构造器 ----------------
def _arc_surface(cx, R, vx, D, right_cap):
    """圆心 (cx,0)、半径 |R| 的圆弧面，顶点 (vx,0)，口径 D。"""
    half = D / 2
    if half >= abs(R):
        half = 0.9 * abs(R)
    dx = math.sqrt(R * R - half * half)
    x = cx - dx if not right_cap else cx + dx
    return {'kind': 'arc',
            'p': ((x, half), (x, -half), (vx, 0)),
            'mirror': False}


def lens(f, D, n=1.5, thick=None, pos=(0, 0)):
    """薄/厚透镜：焦距 f（符号约定 f>0 为会聚），口径 D，折射率 n。"""
    if abs(f) < EPS:
        raise ValueError('焦距不能为 0')
    R = 2 * (n - 1) * f          # 对称双凸/双凹面半径
    if thick is None:
        thick = max(D * 0.15, 0.12 * abs(R))
    half = min(D, 1.8 * abs(R)) / 2
    # 左面：凸(R>0)时圆心在右、取左帽；凹时圆心在左、取右帽
    edges = [
        _arc_surface(pos[0] + R, R, pos[0], 2 * half, R < 0),
        _arc_surface(pos[0] + thick - R, -R, pos[0] + thick, 2 * half, R > 0),
    ]
    return Element(edges, n)


def mirror(length=200, pos=(0, 0), theta=math.pi / 2):
    """平面全反镜，theta 为镜面法线与 x 轴夹角。"""
    d = (math.cos(theta + math.pi / 2), math.sin(theta + math.pi / 2))
    h = length / 2
    return Element([{'kind': 'seg',
                     'p': ((pos[0] - h * d[0], pos[1] - h * d[1]),
                           (pos[0] + h * d[0], pos[1] + h * d[1])),
                     'mirror': True}], n=1.0)


def polygon(points, n=1.5, mirror_edges=False):
    """由顶点序列围成的多边形元件（如棱镜）。"""
    edges = []
    for i in range(len(points)):
        a = points[i]
        b = points[(i + 1) % len(points)]
        edges.append({'kind': 'seg', 'p': (a, b), 'mirror': mirror_edges})
    return Element(edges, n)


def regular_polygon(num, r, n=1.5, pos=(0, 0)):
    pts = [(pos[0] + r * math.cos(i * TAU / num),
            pos[1] + r * math.sin(i * TAU / num)) for i in range(num)]
    return polygon(pts, n)


# ---------------- 光源 ----------------

def single_source(pos, theta):
    return [(pos, (math.cos(theta), math.sin(theta)))]


def fan_source(pos, theta0, theta1, count):
    if count < 1:
        return []
    if count == 1:
        thetas = [0.5 * (theta0 + theta1)]
    else:
        step = (theta1 - theta0) / (count - 1)
        thetas = [theta0 + step * i for i in range(count)]
    return [(pos, (math.cos(t), math.sin(t))) for t in thetas]


def parallel_source(pos, theta, aperture, count):
    """以 pos 为中心、垂直于传播方向展开 aperture 的平行光束。"""
    if count < 1:
        return []
    d = (math.cos(theta), math.sin(theta))
    e = perp(d)
    if count == 1:
        offs = [0.0]
    else:
        step = aperture / (count - 1)
        offs = [-aperture / 2 + step * i for i in range(count)]
    return [((pos[0] + o * e[0], pos[1] + o * e[1]), d) for o in offs]


# ---------------- 自检 ----------------

def _self_test():
    n_ok = 0

    def ok(cond, msg):
        nonlocal n_ok
        print(f"[{'OK' if cond else 'FAIL'}] {msg}")
        if not cond:
            raise AssertionError(msg)
        n_ok += 1

    deg = math.pi / 180
    # Snell：n1=1 -> n2=1.5，入射 30°
    edge = {'kind': 'seg', 'p': ((0, 10), (0, -10)), 'mirror': False}
    r = interface_hit(edge, (-10, 0), (math.cos(30 * deg), math.sin(30 * deg)),
                      1.0, 1.5)
    t2 = math.degrees(math.acos(-dot(r['refr'], r['normal'])))
    expect = math.degrees(math.asin(math.sin(30 * deg) / 1.5))
    ok(abs(t2 - expect) < 1e-6,
       f'折射角 {t2:.4f}°（期望 {expect:.4f}°）')
    # 全反射：1.5 -> 1，60°
    r = interface_hit(edge, (5, 0), (-math.cos(60 * deg), math.sin(60 * deg)),
                      1.5, 1.0)
    ok(r['tir'], '全反射判定')
    # 透镜焦点：平行光经 f=100 双凸透镜
    el = lens(100, 40, 1.5, thick=5)
    xs = []
    for p, d in parallel_source((-200, 0), 0, 20, 5):
        segs, _ = el.trace(p, d)
        last = segs[-1]  # 主透射链的出射光线
        dy = last['p1'][1] - last['p0'][1]
        if abs(dy) > EPS:
            t = -last['p0'][1] / dy
            x = last['p0'][0] + t * (last['p1'][0] - last['p0'][0])
            if 0 < x < 1000:
                xs.append(x)
    ok(bool(xs) and all(abs(x - 102) < 8 for x in xs),
       f'平行光会聚点 x = {[round(x, 1) for x in xs]}（f=100 厚透镜略大于 100）')
    # 自定义表面：带 n_side 的独立平面，空气→玻璃
    el = Element([{'kind': 'seg', 'p': ((0, 10), (0, -10)),
                   'mirror': False, 'n_side': 1.5}])
    segs, _ = el.trace((-10, 2), (1, 0))
    last = segs[-1]
    dy = last['p1'][1] - last['p0'][1]
    dx = last['p1'][0] - last['p0'][0]
    straight = abs(dy / dx) < 1e-9  # 正入射不偏折
    segs2, _ = el.trace((-10, 0), (math.cos(30 * deg), math.sin(30 * deg)))
    last2 = segs2[-1]
    ang = math.degrees(math.atan2(last2['p1'][1] - last2['p0'][1],
                                  last2['p1'][0] - last2['p0'][0]))
    ok(straight and abs(ang - 19.4712) < 0.01,
       f'自定义 n_side 表面折射角 {ang:.4f}°（期望 19.4712°）')
    print(f'RAYPATH_SELFTEST_OK {n_ok}')


if __name__ == '__main__':
    _self_test()
