# -*- coding: utf-8 -*-
"""fourier — 级数逼近演示核心，纯 numpy，无 GUI 依赖。

涵盖：
- 泰勒(麦克劳林)部分和 taylor_sin/cos/exp/ln1px/arctan/geom/binom
  （迭代递推通项，避免大数阶乘）
- 傅里叶部分和 fourier_square/triangle/sawtooth/pulse/rectified
  （解析系数硬编码）
- 勒让德最小二乘投影 legendre_coefs/legendre_eval（Gauss-Legendre 求积）
- 切比雪夫插值 chebyshev_coefs/chebyshev_eval（Chebyshev-Gauss 离散余弦投影）
- 演示函数目录 CATEGORIES（周期信号 + 初等函数，纯数据与数学函数引用）

配套动图视图见 fourierGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': '级数逼近演示：傅里叶/泰勒/勒让德/切比雪夫',
    'features': ['四类级数逐项逼近动画', '吉布斯现象与收敛行为观察', '勒让德/切比雪夫正交多项式展开'],
}
import numpy as np

GRID = 1200          # 绘图采样点数
LS_QUAD = 400        # 勒让德求积节点数
CHEB_M = 512         # 切比雪夫插值节点数


# ----------------------------------------------------------------------
# 泰勒(麦克劳林)部分和: 迭代计算通项, 避免大数阶乘
# ----------------------------------------------------------------------
def taylor_sin(x, n, p):
    s = np.zeros_like(x)
    t = x.copy()
    for k in range(n):
        s += t
        t = t * (-x * x) / ((2 * k + 2) * (2 * k + 3))
    return s

def taylor_cos(x, n, p):
    s = np.zeros_like(x)
    t = np.ones_like(x)
    for k in range(n):
        s += t
        t = t * (-x * x) / ((2 * k + 1) * (2 * k + 2))
    return s

def taylor_exp(x, n, p):
    s = np.zeros_like(x)
    t = np.ones_like(x)
    for k in range(n):
        s += t
        t = t * x / (k + 1)
    return s

def taylor_ln1px(x, n, p):
    s = np.zeros_like(x)
    t = x.copy()
    for k in range(1, n + 1):
        s += t
        t = t * (-x) * k / (k + 1)
    return s

def taylor_arctan(x, n, p):
    s = np.zeros_like(x)
    t = x.copy()
    for k in range(n):
        s += t
        t = t * (-x * x) * (2 * k + 1) / (2 * k + 3)
    return s

def taylor_geom(x, n, p):
    s = np.zeros_like(x)
    t = np.ones_like(x)
    for k in range(n):
        s += t
        t = t * x
    return s

def taylor_binom(x, n, p):
    m = p["m"]
    s = np.zeros_like(x)
    t = np.ones_like(x)
    for k in range(n):
        s += t
        t = t * x * (m - k) / (k + 1)
    return s

# ----------------------------------------------------------------------
# 傅里叶部分和
# ----------------------------------------------------------------------
def fourier_square(x, n, p):
    w = 2 * np.pi / p["T"]
    s = np.zeros_like(x)
    for k in range(1, n + 1):
        j = 2 * k - 1
        s += 4 * p["A"] / (np.pi * j) * np.sin(j * w * x)
    return s

def fourier_triangle(x, n, p):
    w = 2 * np.pi / p["T"]
    s = np.zeros_like(x)
    for k in range(n):
        j = 2 * k + 1
        s += 8 * p["A"] * (-1) ** k / (np.pi ** 2 * j ** 2) * np.sin(j * w * x)
    return s

def fourier_sawtooth(x, n, p):
    w = 2 * np.pi / p["T"]
    s = np.zeros_like(x)
    for k in range(1, n + 1):
        s += 2 * p["A"] * (-1) ** (k + 1) / (np.pi * k) * np.sin(k * w * x)
    return s

def fourier_pulse(x, n, p):
    w = 2 * np.pi / p["T"]
    d = p["duty"]
    s = np.full_like(x, p["A"] * d)
    for k in range(1, n + 1):
        s += 2 * p["A"] * np.sin(np.pi * k * d) / (np.pi * k) * np.cos(k * w * x)
    return s

def fourier_rectified(x, n, p):
    w = 2 * np.pi / p["T"]
    s = np.full_like(x, 2 * p["A"] / np.pi)
    for k in range(1, n + 1):
        s -= 4 * p["A"] / (np.pi * (4 * k ** 2 - 1)) * np.cos(2 * k * w * x)
    return s

# ----------------------------------------------------------------------
# 多项式逼近系数 (缓存, 每个函数/参数只算一次)
# ----------------------------------------------------------------------
def legendre_coefs(f, a, b, nmax):
    """Gauss-Legendre 求积投影: c_n = (2n+1)/2 * ∫ f P_n dx"""
    xs, ws = np.polynomial.legendre.leggauss(LS_QUAD)
    t = a + (b - a) * (xs + 1) / 2
    with np.errstate(all="ignore"):
        fv = np.nan_to_num(f(t), nan=0.0, posinf=0.0, neginf=0.0)
    v = np.polynomial.legendre.legvander(xs, nmax)          # (Q, nmax+1)
    integ = (ws * fv) @ v                                   # ∫_{-1}^{1} f P_n du
    n = np.arange(nmax + 1)
    return (2 * n + 1) / 2 * integ

def chebyshev_coefs(f, a, b, nmax):
    """切比雪夫-高斯点离散余弦投影(即切比雪夫插值)"""
    m = CHEB_M
    th = np.pi * (np.arange(m) + 0.5) / m
    t = np.cos(th)
    x = (a + b) / 2 + (b - a) / 2 * t
    with np.errstate(all="ignore"):
        fv = np.nan_to_num(f(x), nan=0.0, posinf=0.0, neginf=0.0)
    c = 2.0 / m * np.cos(np.outer(np.arange(nmax + 1), th)) @ fv
    c[0] /= 2
    return c

def legendre_eval(c, n, x, a, b):
    u = (2 * x - a - b) / (b - a)
    v = np.polynomial.legendre.legvander(u, n)
    return v @ c[: n + 1]


def chebyshev_eval(c, n, x, a, b):
    u = (2 * x - a - b) / (b - a)
    return np.polynomial.chebyshev.chebval(u, c[: n + 1])


# ----------------------------------------------------------------------
# 演示函数目录
# ----------------------------------------------------------------------
TAU = 2 * np.pi

PERIODIC_SCHEMES = ("fourier", "legendre", "chebyshev")
ELEMENTARY_SCHEMES = ("taylor", "legendre", "chebyshev")

CATEGORIES = [
    ("周期信号", [
        {
            "name": "方波",
            "desc": "奇对称方波, 吉布斯(Gibbs)现象经典示例",
            "formulas": {
                "fourier": "Σ_{k=1..N} 4A/((2k−1)π)·sin((2k−1)ωx),  ω=2π/T",
                "legendre": "在 [−T/2, T/2] 上做勒让德最小二乘投影",
                "chebyshev": "在 [−T/2, T/2] 上做切比雪夫插值",
            },
            "params": [
                {"key": "A", "label": "振幅 A", "default": 1.0},
                {"key": "T", "label": "周期 T", "default": TAU},
            ],
            "eval": lambda x, p: p["A"] * np.sign(np.sin(TAU * x / p["T"])),
            "fourier": fourier_square,
            "schemes": PERIODIC_SCHEMES,
            "xrange": lambda p: (-1.5 * p["T"], 1.5 * p["T"]),
            "interval": lambda p: (-p["T"] / 2, p["T"] / 2),
        },
        {
            "name": "三角波",
            "desc": "连续但导数不连续, 傅里叶系数按 1/k² 衰减, 收敛远快于方波。",
            "formulas": {
                "fourier": "Σ_{k=0..N−1} 8A(−1)^k/(π²(2k+1)²)·sin((2k+1)ωx)",
                "legendre": "在 [−T/2, T/2] 上做勒让德最小二乘投影",
                "chebyshev": "在 [−T/2, T/2] 上做切比雪夫插值",
            },
            "params": [
                {"key": "A", "label": "振幅 A", "default": 1.0},
                {"key": "T", "label": "周期 T", "default": TAU},
            ],
            "eval": lambda x, p: 2 * p["A"] / np.pi * np.arcsin(
                np.sin(TAU * x / p["T"])),
            "fourier": fourier_triangle,
            "schemes": PERIODIC_SCHEMES,
            "xrange": lambda p: (-1.5 * p["T"], 1.5 * p["T"]),
            "interval": lambda p: (-p["T"] / 2, p["T"] / 2),
        },
        {
            "name": "锯齿波",
            "desc": "奇对称锯齿波, 系数按 1/k 衰减, 同样可见吉布斯现象。",
            "formulas": {
                "fourier": "Σ_{k=1..N} 2A(−1)^(k+1)/(πk)·sin(kωx)",
                "legendre": "在 [−T/2, T/2] 上做勒让德最小二乘投影",
                "chebyshev": "在 [−T/2, T/2] 上做切比雪夫插值",
            },
            "params": [
                {"key": "A", "label": "振幅 A", "default": 1.0},
                {"key": "T", "label": "周期 T", "default": TAU},
            ],
            "eval": lambda x, p: 2 * p["A"] / p["T"] * (
                np.mod(x + p["T"] / 2, p["T"]) - p["T"] / 2),
            "fourier": fourier_sawtooth,
            "schemes": PERIODIC_SCHEMES,
            "xrange": lambda p: (-1.5 * p["T"], 1.5 * p["T"]),
            "interval": lambda p: (-p["T"] / 2, p["T"] / 2),
        },
        {
            "name": "脉冲波(可调占空比)",
            "desc": "占空比 d 可调的矩形脉冲, 含直流分量, 展示频谱随 d 的变化。",
            "formulas": {
                "fourier": "A·d + Σ_{k=1..N} 2A·sin(πkd)/(πk)·cos(kωx)",
                "legendre": "在 [−T/2, T/2] 上做勒让德最小二乘投影",
                "chebyshev": "在 [−T/2, T/2] 上做切比雪夫插值",
            },
            "params": [
                {"key": "A", "label": "振幅 A", "default": 1.0},
                {"key": "T", "label": "周期 T", "default": TAU},
                {"key": "duty", "label": "占空比 d", "default": 0.25},
            ],
            "eval": lambda x, p: p["A"] * (np.abs(
                np.mod(x + p["T"] / 2, p["T"]) - p["T"] / 2
            ) < p["duty"] * p["T"] / 2).astype(float),
            "fourier": fourier_pulse,
            "schemes": PERIODIC_SCHEMES,
            "xrange": lambda p: (-1.5 * p["T"], 1.5 * p["T"]),
            "interval": lambda p: (-p["T"] / 2, p["T"] / 2),
        },
        {
            "name": "全波整流 |sin|",
            "desc": "全波整流正弦, 只含偶次余弦谐波, 收敛按 1/k²。",
            "formulas": {
                "fourier": "2A/π − Σ_{k=1..N} 4A/(π(4k²−1))·cos(2kωx)",
                "legendre": "在 [−T/2, T/2] 上做勒让德最小二乘投影",
                "chebyshev": "在 [−T/2, T/2] 上做切比雪夫插值",
            },
            "params": [
                {"key": "A", "label": "振幅 A", "default": 1.0},
                {"key": "T", "label": "周期 T", "default": TAU},
            ],
            "eval": lambda x, p: p["A"] * np.abs(np.sin(TAU * x / p["T"])),
            "fourier": fourier_rectified,
            "schemes": PERIODIC_SCHEMES,
            "xrange": lambda p: (-1.5 * p["T"], 1.5 * p["T"]),
            "interval": lambda p: (-p["T"] / 2, p["T"] / 2),
        },
    ]),
    ("初等函数", [
        {
            "name": "sin(x)",
            "desc": "整函数, 泰勒级数在全实轴收敛。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} (−1)^k·x^(2k+1)/(2k+1)!",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -3.0,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 3.0,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.sin(x),
            "taylor": taylor_sin,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (p["a"] - 2, p["b"] + 2),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "cos(x)",
            "desc": "整函数, 与 sin 类似但为偶函数。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} (−1)^k·x^(2k)/(2k)!",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -3.0,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 3.0,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.cos(x),
            "taylor": taylor_cos,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (p["a"] - 2, p["b"] + 2),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "exp(x)",
            "desc": "指数函数, 泰勒级数全实轴收敛, 但远离 0 处需要很多项。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} x^k/k!",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -2.0,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 2.0,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.exp(x),
            "taylor": taylor_exp,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (p["a"] - 1, p["b"] + 1),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "ln(1+x)",
            "desc": "收敛半径为 1, 在 x=1 处条件收敛(交替调和级数)。",
            "formulas": {
                "taylor": "Σ_{k=1..N} (−1)^(k+1)·x^k/k",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -0.9,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 2.0,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.log1p(x),
            "taylor": taylor_ln1px,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (-1.2, p["b"] + 1),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "arctan(x)",
            "desc": "收敛半径为 1, 代入 x=1 即得莱布尼茨公式 π/4。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} (−1)^k·x^(2k+1)/(2k+1)",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -1.5,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 1.5,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.arctan(x),
            "taylor": taylor_arctan,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (p["a"] - 1, p["b"] + 1),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "1/(1−x)",
            "desc": "几何级数, 收敛半径 1, 区间外发散最直观的例子。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} x^k",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "a", "label": "区间左端 a", "default": -0.9,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 0.9,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: 1.0 / (1.0 - x),
            "taylor": taylor_geom,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (-2.0, 2.0),
            "interval": lambda p: (p["a"], p["b"]),
        },
        {
            "name": "(1+x)^m (二项级数)",
            "desc": "广义二项展开, m 非整数时收敛半径为 1。",
            "formulas": {
                "taylor": "Σ_{k=0..N−1} C(m,k)·x^k,  C(m,k)=m(m−1)…(m−k+1)/k!",
                "legendre": "在 [a, b] 上做勒让德最小二乘投影",
                "chebyshev": "在 [a, b] 上做切比雪夫插值",
            },
            "params": [
                {"key": "m", "label": "指数 m", "default": 0.5},
                {"key": "a", "label": "区间左端 a", "default": -0.9,
                 "schemes": ("legendre", "chebyshev")},
                {"key": "b", "label": "区间右端 b", "default": 3.0,
                 "schemes": ("legendre", "chebyshev")},
            ],
            "eval": lambda x, p: np.power(
                np.clip(1.0 + x, 0, None), p["m"]),
            "taylor": taylor_binom,
            "schemes": ELEMENTARY_SCHEMES,
            "xrange": lambda p: (-1.5, p["b"] + 0.5),
            "interval": lambda p: (p["a"], p["b"]),
        },
    ]),
]


# ----------------------------------------------------------------------
# 自测
# ----------------------------------------------------------------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f"  OK {name}")

    # ---- 泰勒: 整函数在收敛域内与 numpy 对应函数一致 ----
    x = np.linspace(-3.0, 3.0, 61)
    check("taylor_sin 收敛域内误差<1e-8",
          np.max(np.abs(taylor_sin(x, 30, {}) - np.sin(x))) < 1e-8)
    check("taylor_cos 收敛域内误差<1e-8",
          np.max(np.abs(taylor_cos(x, 30, {}) - np.cos(x))) < 1e-8)
    xe = np.linspace(-2.0, 2.0, 41)
    check("taylor_exp 收敛域内误差<1e-8",
          np.max(np.abs(taylor_exp(xe, 40, {}) - np.exp(xe))) < 1e-8)

    # ---- 泰勒: 收敛半径 1 的级数, |x|<1 收敛 / |x|>1 发散 ----
    xin = np.array([0.5, -0.5, 0.9])
    xd = np.array([1.5])
    check("taylor_ln1px |x|<1 收敛",
          np.max(np.abs(taylor_ln1px(xin, 300, {})
                        - np.log1p(xin))) < 1e-8)
    check("taylor_ln1px |x|>1 发散",
          abs(taylor_ln1px(xd, 60, {})[0] - np.log1p(1.5)) > 1.0)
    check("taylor_arctan |x|<1 收敛",
          np.max(np.abs(taylor_arctan(xin, 300, {})
                        - np.arctan(xin))) < 1e-8)
    check("taylor_arctan |x|>1 发散",
          abs(taylor_arctan(xd, 60, {})[0] - np.arctan(1.5)) > 1.0)
    check("taylor_geom |x|<1 收敛",
          np.max(np.abs(taylor_geom(xin, 300, {})
                        - 1.0 / (1.0 - xin))) < 1e-8)
    check("taylor_geom |x|>1 发散",
          abs(taylor_geom(xd, 60, {})[0] - 1.0 / (1.0 - 1.5)) > 1.0)
    check("taylor_geom 发散随 N 加剧",
          abs(taylor_geom(xd, 60, {})[0]) >
          abs(taylor_geom(xd, 30, {})[0]))
    pb = {"m": 0.5}
    check("taylor_binom |x|<1 收敛",
          np.max(np.abs(taylor_binom(xin, 300, pb)
                        - np.power(1.0 + xin, 0.5))) < 1e-8)
    check("taylor_binom |x|>1 发散",
          abs(taylor_binom(xd, 60, pb)[0] - np.sqrt(2.5)) > 1.0)

    # ---- 傅里叶方波: 连续点逼近 ±A, 吉布斯过冲约 9%(相对跳变 2A) ----
    p = {"A": 1.0, "T": TAU}
    xc = np.array([np.pi / 2, 3 * np.pi / 2])
    s200 = fourier_square(xc, 200, p)
    check("方波连续点逼近 ±A",
          abs(s200[0] - 1.0) < 0.01 and abs(s200[1] + 1.0) < 0.01)

    def gibbs_peak(n):
        # 首个过冲峰位于 x = pi/(2n) (S_N' = sin(2nx)/(2sin x) 的首个零点)
        xp = np.pi / (2 * n) * np.linspace(0.5, 1.5, 2001)
        return float(np.max(fourier_square(xp, n, p)))

    g50, g200 = gibbs_peak(50), gibbs_peak(200)
    check("吉布斯过冲约 9%(N=50)", 0.08 < (g50 - 1.0) / 2 < 0.10)
    check("吉布斯过冲约 9%(N=200)", 0.08 < (g200 - 1.0) / 2 < 0.10)
    check("过冲不随 N 消失", g200 > 1.17 and abs(g200 - g50) < 0.01)

    # ---- 其余波形: 采样点误差随 N 减小 (与目录中的解析波形对比) ----
    cat = {f["name"]: f for _, funcs in CATEGORIES for f in funcs}
    xs = np.array([0.3, 1.0, 2.0, -1.2])   # 避开各波形跳变点
    for name in ("三角波", "锯齿波", "脉冲波(可调占空比)", "全波整流 |sin|"):
        f = cat[name]
        pp = {s["key"]: s["default"] for s in f["params"]}
        yt = f["eval"](xs, pp)
        e10 = float(np.max(np.abs(f["fourier"](xs, 10, pp) - yt)))
        e100 = float(np.max(np.abs(f["fourier"](xs, 100, pp) - yt)))
        check(f"{name} 误差随 N 减小", e100 < e10 and e100 < 0.05)

    # ---- 脉冲波直流项 = A*d ----
    pp = {"A": 2.0, "T": TAU, "duty": 0.3}
    xg = np.linspace(0.0, TAU, 1000, endpoint=False)
    check("脉冲直流项 = A*d (N=0)",
          np.all(fourier_pulse(xg, 0, pp) == 0.6))
    check("脉冲周期均值 = A*d (N=7)",
          abs(float(np.mean(fourier_pulse(xg, 7, pp))) - 0.6) < 1e-9)

    # ---- 勒让德 / 切比雪夫: 光滑函数 N=12 最大误差 <1e-6 ----
    xg2 = np.linspace(-2.0, 2.0, 501)
    cl = legendre_coefs(np.exp, -2.0, 2.0, 12)
    cc = chebyshev_coefs(np.exp, -2.0, 2.0, 12)
    check("勒让德 exp N=12 误差<1e-6",
          np.max(np.abs(legendre_eval(cl, 12, xg2, -2.0, 2.0)
                        - np.exp(xg2))) < 1e-6)
    check("切比雪夫 exp N=12 误差<1e-6",
          np.max(np.abs(chebyshev_eval(cc, 12, xg2, -2.0, 2.0)
                        - np.exp(xg2))) < 1e-6)
    xg3 = np.linspace(-3.0, 3.0, 501)
    cc3 = chebyshev_coefs(np.cos, -3.0, 3.0, 12)
    check("切比雪夫 cos N=12 误差<1e-6",
          np.max(np.abs(chebyshev_eval(cc3, 12, xg3, -3.0, 3.0)
                        - np.cos(xg3))) < 1e-6)

    # ---- 系数缓存语义: 同参数重复计算结果完全一致 ----
    check("勒让德系数同参数同结果",
          np.array_equal(cl, legendre_coefs(np.exp, -2.0, 2.0, 12)))
    check("切比雪夫系数同参数同结果",
          np.array_equal(cc, chebyshev_coefs(np.exp, -2.0, 2.0, 12)))

    # ---- 目录结构完整性 ----
    keys = {"name", "desc", "formulas", "params", "eval",
            "schemes", "xrange", "interval"}
    check("CATEGORIES 目录完整",
          len(CATEGORIES) == 2 and all(
              keys <= set(f) and
              ("fourier" in f if f["schemes"] is PERIODIC_SCHEMES
               else "taylor" in f)
              for _, funcs in CATEGORIES for f in funcs))
    print(f"FOURIER_SELFTEST_OK {ok}")


if __name__ == "__main__":
    _self_test()