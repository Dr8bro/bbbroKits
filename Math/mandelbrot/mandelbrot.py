# -*- coding: utf-8 -*-
"""mandelbrot — Mandelbrot / Julia 集纯数学核心，纯 numpy + 标准库，无 GUI。

逃逸时间算法：对 f(z) = z^2 + c 迭代，|z| 超过逃逸半径 2 即判发散，
记录发散时的迭代次数（颜色）；迭代上限内不发散视为集内点（out = inf）。
  Mandelbrot 集：z0 = 0，c 取网格点（c = z 的参数平面）
  Julia 集：    c 固定，z0 取网格点（动力平面）

真无限缩放（修正参考文档的「假缩放」）：
  参考代码只缩小点距 delta 而迭代数固定为 40，且全程 float64——
  放大到 ~1e-13 后坐标被舍入噪声淹没、边界细节需要成百上千次迭代，
  图像遂不再出现新结构。本核心三管齐下：
  1. 自适应迭代数 auto_iters：随缩放深度对数增长（深细节需要更多迭代）；
  2. 三级精度自动切换 tier_for：
       float64        —— 点距 ≫ 64·eps·|c|（约放大 1e11 倍以内）
       double-double  —— 两个 float64 拼 ~106 位尾数（Dekker/Knuth
                         无误差变换，向量化），再深入 ~1e15 倍
       任意精度定点    —— Python int 定点数（2^p 标度，p 随深度自适应），
                         原理上无深度限制，代价是逐元素大整数运算
  3. 网格始终以缩放中心对称生成，中心坐标以十进制字符串保存，
     平移/缩放在 Decimal 下完成，不经过 float64 损失。

配套动图视图见 mandelbrotGUI.py。
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': 'Mandelbrot/Julia 集：可选 CUDA 加速、真无限缩放、多轨迹 Julia 动画',
    'features': ['可选 PyTorch CUDA float64 加速，无 CUDA 自动回退 NumPy',
                 '三级精度自适应真无限缩放（float64/double-double/任意精度定点）',
                 '滚轮/右键框选缩放，单击 Mandelbrot 弹出对应 Julia 集',
                 'Shift+单击添加任意轨迹点，五角星同步显示 Julia 参数位置',
                 '可回退/前进的生成参数历史，完整恢复高精度视窗、迭代与网格',
                 '连续缩放 / 迭代生长动画，保留 matplotlib 工具栏并辅以快捷键'],
}

import importlib.util
import math
from decimal import Decimal, localcontext

import numpy as np

BAILOUT = 2.0            # 逃逸半径 |z| > 2 判发散
DEFAULT_CENTER = ('-0.5', '0')
DEFAULT_SPAN = 3.0
F64_EPS = float(np.finfo(float).eps)     # 2.22e-16
DD_EPS = 2.0 ** -100                     # double-double 保守相对精度 ~7.9e-31
FIXED_NX_CAP = 160       # 任意精度层建议网格上限（逐元素大整数运算较慢）
_CUDA_CACHE = None


def cuda_info():
    """返回可用 CUDA 的 (torch, device_name)；未安装/不可用时返回 (None, None)。"""
    global _CUDA_CACHE
    if _CUDA_CACHE is None:
        try:
            if importlib.util.find_spec('torch') is None:
                _CUDA_CACHE = (None, None)
            else:
                import torch
                if torch.cuda.is_available():
                    _CUDA_CACHE = (torch, torch.cuda.get_device_name(0))
                else:
                    _CUDA_CACHE = (None, None)
        except (ImportError, AttributeError, OSError, RuntimeError, ValueError):
            _CUDA_CACHE = (None, None)
    return _CUDA_CACHE


# ======================================================================
# 视图 / 迭代数 / 精度分级
# ======================================================================
def auto_iters(span, base=100):
    """自适应迭代上限：随缩放深度（以 10 为底）线性增长，封顶 8000。

    斜率 200/十倍程：边界附近（如海马谷）逃逸时间随深度近似线性增长，
    实测 1e-14 处需 ~3000 次；不够时可用视图迭代上限 Spinbox 手动加码。
    """
    depth = max(0.0, math.log10(DEFAULT_SPAN / max(span, 1e-300)))
    return int(min(8000, base + 200 * depth))


def tier_for(span, nx, center):
    """按点距与坐标量级选精度层级：float64 / double-double / fixed。"""
    delta = span / max(nx, 1)
    mag = max(1.0, abs(float(center[0])), abs(float(center[1])))
    if delta >= 64 * F64_EPS * mag:
        return 'float64'
    if delta >= 64 * DD_EPS * mag:
        return 'double-double'
    return 'fixed'


def shift_center(center, dx, dy):
    """中心平移（Decimal 高精度，返回字符串对，不经过 float64）。"""
    with localcontext() as ctx:
        ctx.prec = 60
        return (str(Decimal(str(center[0])) + Decimal(str(dx))),
                str(Decimal(str(center[1])) + Decimal(str(dy))))


def grid_offsets(span, nx, ny):
    """以 0 为中心的对称网格偏移（方形像素，点距 span/nx）。"""
    d = span / nx
    return ((np.arange(nx) - (nx - 1) / 2) * d,
            (np.arange(ny) - (ny - 1) / 2) * d)


def c_parts(c):
    """Julia 参数 c 的字符串对表示：复数或 (x, y) 字符串对（深缩放保精度）。"""
    if isinstance(c, (tuple, list)):
        return str(c[0]), str(c[1])
    cc = complex(c)
    return repr(cc.real), repr(cc.imag)


def polyline_length(points):
    """折线总弧长；点坐标为复数或 (实部, 虚部) 字符串对。"""
    vals = [complex(float(p[0]), float(p[1])) if isinstance(p, (tuple, list))
            else complex(p) for p in points]
    return math.fsum(abs(b - a) for a, b in zip(vals, vals[1:]))


def polyline_point(points, t):
    """按弧长比例取折线上的点，t∈[0,1]，坐标以 Decimal 插值。"""
    if not points:
        raise ValueError('trajectory must contain at least one point')
    if len(points) == 1:
        return c_parts(points[0])
    t = min(1.0, max(0.0, float(t)))
    total = polyline_length(points)
    if total == 0 or t == 1:
        return c_parts(points[-1])
    target = t * total
    walked = 0.0
    for a, b in zip(points, points[1:]):
        ax, ay = c_parts(a)
        bx, by = c_parts(b)
        seg = math.hypot(float(bx) - float(ax), float(by) - float(ay))
        if walked + seg >= target:
            f = 0.0 if seg == 0 else (target - walked) / seg
            if f <= 0:
                return ax, ay
            if f >= 1:
                return bx, by
            with localcontext() as ctx:
                ctx.prec = 60
                ff = Decimal(str(f))
                return (str(Decimal(ax) + (Decimal(bx) - Decimal(ax)) * ff),
                        str(Decimal(ay) + (Decimal(by) - Decimal(ay)) * ff))
        walked += seg
    return c_parts(points[-1])


# ======================================================================
# float64 层
# ======================================================================
def _escape_f64(Z, C, iters, smooth):
    out = np.full(C.shape, np.inf)
    active = np.ones(C.shape, bool)
    for i in range(iters):
        Z[active] = Z[active] ** 2 + C[active]
        absz = np.abs(Z)
        esc = active & (absz > BAILOUT)
        if esc.any():
            if smooth:
                out[esc] = i + 1 - np.log2(np.log(absz[esc]))
            else:
                out[esc] = i
            active[esc] = False
            Z[esc] = 0.0
        if not active.any():
            break
    return out


def _escape_cuda(Z, C, iters, smooth, torch):
    dev = torch.device('cuda')
    z = torch.as_tensor(Z, dtype=torch.complex128, device=dev)
    cc = torch.as_tensor(C, dtype=torch.complex128, device=dev)
    out = torch.full(z.shape, float('inf'), dtype=torch.float64, device=dev)
    active = torch.ones(z.shape, dtype=torch.bool, device=dev)
    with torch.no_grad():
        for i in range(iters):
            z[active] = z[active].square() + cc[active]
            absz = z.abs()
            esc = active & (absz > BAILOUT)
            if bool(esc.any()):
                vals = absz[esc]
                out[esc] = (i + 1 - torch.log2(torch.log(vals))
                            if smooth else i)
                active[esc] = False
                z[esc] = 0
            if not bool(active.any()):
                break
    return out.cpu().numpy()


# ======================================================================
# double-double 层（两个 float64 表示一个实数: x = hi + lo）
# ======================================================================
def _two_sum(a, b):
    s = a + b
    bb = s - a
    return s, (a - (s - bb)) + (b - bb)


def _quick_two_sum(a, b):
    s = a + b
    return s, b - (s - a)


def _split(a):
    c = 134217729.0 * a          # 2^27 + 1, Dekker 分裂
    hi = c - (c - a)
    return hi, a - hi


def _two_prod(a, b):
    p = a * b
    ah, al = _split(a)
    bh, bl = _split(b)
    return p, ((ah * bh - p) + ah * bl + al * bh) + al * bl


def _dd_add(ah, al, bh, bl):
    s, e = _two_sum(ah, bh)
    return _quick_two_sum(s, e + (al + bl))


def _dd_mul(ah, al, bh, bl):
    p, e = _two_prod(ah, bh)
    return _quick_two_sum(p, e + (ah * bl + al * bh))


def _dd_from_str(s):
    with localcontext() as ctx:
        ctx.prec = 40
        d = Decimal(str(s))
        hi = float(d)
        return hi, float(d - Decimal(hi))


def _escape_dd(crh, crl, cih, cil, zrh, zrl, zih, zil, iters, smooth):
    out = np.full(crh.shape, np.inf)
    active = np.ones(crh.shape, bool)
    for i in range(iters):
        rh, rl = zrh[active], zrl[active]
        ih, il = zih[active], zil[active]
        r2h, r2l = _dd_mul(rh, rl, rh, rl)
        i2h, i2l = _dd_mul(ih, il, ih, il)
        nrh, nrl = _dd_add(r2h, r2l, -i2h, -i2l)
        nih, nil = _dd_mul(rh, rl, ih, il)
        nrh, nrl = _dd_add(nrh, nrl, crh[active], crl[active])
        nih, nil = _dd_add(2 * nih, 2 * nil, cih[active], cil[active])
        zrh[active], zrl[active] = nrh, nrl
        zih[active], zil[active] = nih, nil
        mag2 = nrh * nrh + nih * nih
        esc = active.copy()
        esc[active] = mag2 > BAILOUT ** 2
        if esc.any():
            if smooth:
                mag = np.sqrt(mag2[esc[active]])
                out[esc] = i + 1 - np.log2(np.log(mag))
            else:
                out[esc] = i
            active[esc] = False
            zrh[esc] = zrl[esc] = zih[esc] = zil[esc] = 0.0
        if not active.any():
            break
    return out


# ======================================================================
# 任意精度定点层（Python int, 标度 2^p; numpy object 数组逐元素运算）
# ======================================================================
def _fixed_p(span, nx, iters):
    """标度位数：舍入误差累积 ~ iters·2^-p 须远小于点距 span/nx。"""
    return int(math.ceil(math.log2(max(iters, 1) * nx / max(span, 1e-300)))) + 24


def _fixed_grid(center, xoff, yoff, p):
    S = 1 << p
    with localcontext() as ctx:
        ctx.prec = int(p * 0.31) + 25
        cx = int(Decimal(str(center[0])) * S)
        cy = int(Decimal(str(center[1])) * S)
    xi = np.array([int(round(v * S)) for v in xoff], dtype=object)
    yi = np.array([int(round(v * S)) for v in yoff], dtype=object)
    ny, nx = len(yoff), len(xoff)
    Cr = np.broadcast_to(cx + xi[None, :], (ny, nx))
    Ci = np.broadcast_to(cy + yi[:, None], (ny, nx))
    return Cr, Ci


def _escape_fixed(Cr, Ci, Zr, Zi, p, iters, smooth):
    out = np.full(Cr.shape, np.inf)
    active = np.ones(Cr.shape, bool)
    half = 1 << (p - 1)
    thr = 1 << (2 * p + 2)                 # 4·S^2
    shift = max(0, 2 * p - 100)            # 防 float(mag2) 溢出
    for i in range(iters):
        zr, zi = Zr[active], Zi[active]
        nr = ((zr * zr - zi * zi + half) >> p) + Cr[active]
        ni = ((2 * zr * zi + half) >> p) + Ci[active]
        Zr[active], Zi[active] = nr, ni
        mag2 = nr * nr + ni * ni
        esc = active.copy()
        esc[active] = mag2 > thr
        if esc.any():
            if smooth:
                m2 = mag2[esc[active]]
                mag = np.array([math.sqrt(float(int(v) >> shift))
                                for v in m2]) * 2.0 ** (shift / 2 - p)
                out[esc] = i + 1 - np.log2(np.log(mag))
            else:
                out[esc] = i
            active[esc] = False
            Zr[esc] = Zi[esc] = 0
        if not active.any():
            break
    return out


# ======================================================================
# 统一渲染入口
# ======================================================================
def render(mode, center, span, nx, max_iter=None, c=None, smooth=True,
           ny=None, backend='auto'):
    """渲染一帧逃逸时间图。

    mode    'mandelbrot'（z0=0, c=网格）或 'julia'（c 固定, z0=网格）
    center  (x, y) 字符串或实数对；span 视窗宽度；nx/ny 网格点数
    max_iter None 表示 auto_iters(span)；c 为 julia 参数（复数或高精度
            (x, y) 字符串对，深缩放取 c 时用后者保精度）
    backend 'auto' / 'numpy' / 'cuda'：仅 float64 层可走 CUDA；auto 无
            可用 CUDA 时使用 NumPy，double-double/fixed 始终使用 NumPy
    返回 (out, meta)：out 为 NumPy 数组，发散迭代数（平滑着色时为连续值），
            集内点 inf；meta 含 tier / iters / nx / ny / extent / seconds /
            backend / device。
    """
    import time
    if backend not in ('auto', 'numpy', 'cuda'):
        raise ValueError("backend must be 'auto', 'numpy' or 'cuda'")
    t0 = time.perf_counter()
    ny = nx if ny is None else ny
    iters = auto_iters(span) if max_iter is None else int(max_iter)
    tier = tier_for(span, nx, center)
    xoff, yoff = grid_offsets(span, nx, ny)
    cxf, cyf = float(center[0]), float(center[1])
    h = span * ny / nx
    extent = (cxf - span / 2, cxf + span / 2, cyf - h / 2, cyf + h / 2)
    actual, device = 'numpy', None
    if tier == 'float64':
        G = (cxf + xoff[None, :]) + 1j * (cyf + yoff[:, None])
        torch, device_name = cuda_info() if backend != 'numpy' else (None, None)
        if backend == 'cuda' and torch is None:
            raise RuntimeError('CUDA backend requested but CUDA is unavailable')
        if torch is not None:
            actual, device = 'cuda', device_name
            if mode == 'mandelbrot':
                out = _escape_cuda(np.zeros_like(G), G, iters, smooth, torch)
            else:
                cr, ci = c_parts(c)
                cc = complex(float(cr), float(ci))
                out = _escape_cuda(G, np.full(G.shape, cc), iters, smooth, torch)
        elif mode == 'mandelbrot':
            out = _escape_f64(np.zeros_like(G), G, iters, smooth)
        else:
            cr, ci = c_parts(c)
            cc = complex(float(cr), float(ci))
            out = _escape_f64(G, np.full(G.shape, cc), iters, smooth)
    elif tier == 'double-double':
        cxh, cxl = _dd_from_str(center[0])
        cyh, cyl = _dd_from_str(center[1])
        zero = np.zeros((ny, nx))
        crh, crl = _dd_add(cxh, cxl, np.broadcast_to(xoff[None, :], (ny, nx)), zero)
        cih, cil = _dd_add(cyh, cyl, np.broadcast_to(yoff[:, None], (ny, nx)), zero)
        if mode == 'mandelbrot':
            zrh, zrl = zero, zero.copy()
            zih, zil = zero.copy(), zero.copy()
        else:
            cr, ci = c_parts(c)
            ch, cl = _dd_from_str(cr)
            ih, il = _dd_from_str(ci)
            zrh, zrl = crh, crl
            zih, zil = cih, cil
            crh = np.full((ny, nx), ch)
            crl = np.full((ny, nx), cl)
            cih = np.full((ny, nx), ih)
            cil = np.full((ny, nx), il)
        out = _escape_dd(crh, crl, cih, cil, zrh, zrl, zih, zil, iters, smooth)
    else:
        p = _fixed_p(span, nx, iters)
        Cr, Ci = _fixed_grid(center, xoff, yoff, p)
        if mode == 'mandelbrot':
            Zr = np.zeros((ny, nx), dtype=object)
            Zi = np.zeros((ny, nx), dtype=object)
        else:
            Zr, Zi = Cr.copy(), Ci.copy()
            S = 1 << p
            cr, ci = c_parts(c)
            with localcontext() as ctx:
                ctx.prec = int(p * 0.31) + 25
                Cr = np.full((ny, nx), int(Decimal(cr) * S), dtype=object)
                Ci = np.full((ny, nx), int(Decimal(ci) * S), dtype=object)
        out = _escape_fixed(Cr, Ci, Zr, Zi, p, iters, smooth)
    meta = {'tier': tier, 'iters': iters, 'nx': nx, 'ny': ny,
            'extent': extent, 'seconds': time.perf_counter() - t0,
            'backend': actual, 'device': device}
    return out, meta


# ======================================================================
# Julia 参数动画路径（t ∈ [0,1]）
# ======================================================================
JULIA_PATHS = {
    '单位圆 c=e^{2πit}': lambda t: complex(math.cos(2 * math.pi * t),
                                          math.sin(2 * math.pi * t)),
    '直线 y=x (0.5→1)': lambda t: complex(0.5 + 0.5 * t, 0.5 + 0.5 * t),
    '实轴 (-2→0.25)': lambda t: complex(-2 + 2.25 * t, 0.0),
}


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
        print('OK', name)

    def at(out, meta, x, y):
        x0, x1, y0, y1 = meta['extent']
        j = int(round((x - x0) / (x1 - x0) * (meta['nx'] - 1)))
        i = int(round((y - y0) / (y1 - y0) * (meta['ny'] - 1)))
        return out[i, j]

    # ---- 后端选择 ----
    oN, mN = render('mandelbrot', DEFAULT_CENTER, 3.0, 31, max_iter=60,
                    smooth=False, backend='numpy')
    check('强制 NumPy 后端', mN['backend'] == 'numpy')
    oA, mA = render('mandelbrot', DEFAULT_CENTER, 3.0, 31, max_iter=60,
                    smooth=False, backend='auto')
    torch_cuda, _ = cuda_info()
    check('自动后端选择', mA['backend'] ==
          ('cuda' if torch_cuda is not None else 'numpy'))
    check('自动后端结果一致', np.array_equal(oA, oN))
    if torch_cuda is not None:
        oJc, mJc = render('julia', ('0', '0'), 4.0, 41, c=-0.8 + 0.156j,
                          max_iter=120, backend='cuda')
        oJn, _ = render('julia', ('0', '0'), 4.0, 41, c=-0.8 + 0.156j,
                        max_iter=120, backend='numpy')
        check('CUDA Julia 元信息', mJc['backend'] == 'cuda' and mJc['device'])
        check('CUDA 与 NumPy 掩膜一致',
              np.array_equal(np.isinf(oJc), np.isinf(oJn)))
        check('CUDA 与 NumPy 平滑值一致',
              np.allclose(oJc, oJn, rtol=1e-12, atol=1e-12))

    # ---- 逐点动力学判定 ----
    o, m = render('mandelbrot', ('0', '0'), 0.5, 21, max_iter=200)
    check('c=0 集内', np.isinf(at(o, m, 0, 0)))
    o, m = render('mandelbrot', ('-1', '0'), 0.2, 21, max_iter=200)
    check('c=-1 周期2 集内', np.isinf(at(o, m, -1, 0)))
    o, m = render('mandelbrot', ('-2', '0'), 0.02, 21, max_iter=300)
    check('c=-2 边界不发散', np.isinf(at(o, m, -2, 0)))
    o, m = render('mandelbrot', ('0.25', '0'), 0.02, 21, max_iter=300)
    check('c=1/4 抛物点集内', np.isinf(at(o, m, 0.25, 0)))
    o, m = render('mandelbrot', ('1', '0'), 0.2, 21, max_iter=50)
    check('c=1 快速发散', np.isfinite(at(o, m, 1, 0)) and at(o, m, 1, 0) <= 3)
    o, m = render('mandelbrot', ('3', '0'), 0.2, 11, max_iter=50)
    check('|c|>2 立即发散', np.isfinite(o).all() and o.max() <= 2)

    # ---- Julia c=0 单位圆 ----
    o, m = render('julia', ('0', '0'), 4.0, 61, c=0j, max_iter=200)
    check('Julia c=0 圆心集内', np.isinf(at(o, m, 0, 0)))
    check('Julia c=0 圆内集内', np.isinf(at(o, m, 0.9, 0)))
    check('Julia c=0 圆外发散', np.isfinite(at(o, m, 1.2, 0)))
    o, m = render('julia', ('0', '0'), 4.0, 41, c=-1 + 0j, max_iter=200)
    check('Julia c=-1 原点周期2', np.isinf(at(o, m, 0, 0)))

    # ---- 平滑着色 / 对称性 / 元数据 ----
    oi, mi = render('mandelbrot', DEFAULT_CENTER, 3.0, 61, max_iter=80,
                    smooth=False)
    os_, ms = render('mandelbrot', DEFAULT_CENTER, 3.0, 61, max_iter=80,
                     smooth=True)
    check('平滑与整数内部掩码一致',
          np.array_equal(np.isinf(oi), np.isinf(os_)))
    fin = np.isfinite(oi)
    check('平滑值非整数且同量级',
          np.any(os_[fin] % 1 != 0) and np.all(np.abs(os_[fin] - oi[fin]) < 2))
    o, m = render('mandelbrot', ('-0.5', '0'), 3.0, 41, max_iter=60)
    check('关于实轴对称', np.array_equal(o, o[::-1, :]))
    check('extent 正确', m['extent'] == (-2.0, 1.0, -1.5, 1.5))
    o, m = render('mandelbrot', DEFAULT_CENTER, 3.0, 31, ny=21, max_iter=40)
    check('ny 独立与方形像素', m['ny'] == 21 and
          abs((m['extent'][3] - m['extent'][2]) - 3.0 * 21 / 31) < 1e-12)
    o, m = render('mandelbrot', DEFAULT_CENTER, 3.0, 31, max_iter=77)
    check('max_iter 覆盖', m['iters'] == 77)

    # ---- 自适应迭代与精度分级 ----
    check('auto_iters 随深度增长',
          auto_iters(3.0) < auto_iters(1e-6) < auto_iters(1e-20))
    check('auto_iters 封顶', auto_iters(1e-200) <= 8000)
    check('分级 float64', tier_for(3.0, 700, ('-0.5', '0')) == 'float64')
    check('分级 double-double',
          tier_for(1e-15, 700, ('-0.5', '0')) == 'double-double')
    check('分级 fixed', tier_for(1e-30, 700, ('-0.5', '0')) == 'fixed')
    check('中心平移高精度',
          shift_center(('-0.75', '0'), 1e-25, 0)[0] == '-0.7499999999999999999999999')

    # ---- double-double 算术 ----
    with localcontext() as ctx:
        ctx.prec = 40
        a = Decimal('0.1') + Decimal('0.2')
        h, l = _dd_add(*_dd_from_str('0.1'), *_dd_from_str('0.2'))
        check('dd 加法 0.1+0.2', abs(Decimal(h) + Decimal(l) - a) < Decimal('1e-30'))
        x = Decimal(1) + Decimal(2) ** -60
        hh, ll = _dd_mul(*_dd_from_str(str(x)), *_dd_from_str(str(x)))
        check('dd 乘法 (1+2^-60)^2',
              abs(Decimal(hh) + Decimal(ll) - x * x) < Decimal('1e-30'))

    # ---- 跨精度一致性（尖端 c=-2 附近，逃逸动力学快，适合深缩放断言）----
    ctr = ('-2', '0')
    od, md = render('mandelbrot', ctr, 1e-27, 8, max_iter=300)
    check('深缩放触发 dd 层', md['tier'] == 'double-double')
    check('dd 层保持 NumPy', md['backend'] == 'numpy' and md['device'] is None)
    # 同视图用定点层复核 dd（强制 fixed 内部接口）
    p = _fixed_p(1e-27, 8, 300)
    xo, yo = grid_offsets(1e-27, 8, 8)
    Cr, Ci = _fixed_grid(ctr, xo, yo, p)
    Zr = np.zeros((8, 8), dtype=object)
    Zi = np.zeros((8, 8), dtype=object)
    oF = _escape_fixed(Cr, Ci, Zr, Zi, p, 300, False)
    check('更深触发 fixed 层',
          tier_for(1e-30, 8, ctr) == 'fixed')
    check('dd 与 fixed 同视图掩码一致 ≥95%',
          np.mean(np.isinf(oF) == np.isinf(od)) >= 0.95)
    check('dd 深缩放非平凡', np.isfinite(od).any() and
          od[np.isfinite(od)].max() > 20)
    check('fixed 深缩放非平凡', np.isfinite(oF).any() and
          oF[np.isfinite(oF)].max() > 20)
    o64, m64 = render('mandelbrot', ('-0.75', '0.1'), 1e-8, 24, max_iter=300)
    check('中深缩放 float64 层', m64['tier'] == 'float64')
    p = _fixed_p(1e-8, 24, 300)
    xo, yo = grid_offsets(1e-8, 24, 24)
    Cr, Ci = _fixed_grid(('-0.75', '0.1'), xo, yo, p)
    Zr = np.zeros((24, 24), dtype=object)
    Zi = np.zeros((24, 24), dtype=object)
    oF2 = _escape_fixed(Cr, Ci, Zr, Zi, p, 300, False)
    agree = np.mean(np.isinf(oF2) == np.isinf(o64))
    check('fixed 与 float64 掩码一致 ≥98%', agree >= 0.98)
    both = np.isfinite(oF2) & np.isfinite(o64)
    check('fixed 与 float64 迭代数差 ≤2',
          not both.any() or np.max(np.abs(oF2[both] - o64[both])) <= 2)

    # ---- 极深缩放（任意精度层，尖端 c=-2 附近）----
    oD, mD = render('mandelbrot', ctr, 1e-40, 24, max_iter=1200)
    check('1e-40 深缩放可算', mD['tier'] == 'fixed' and oD.shape == (24, 24))
    check('fixed 层保持 NumPy', mD['backend'] == 'numpy' and mD['device'] is None)
    check('1e-40 出现新结构（高迭代发散）',
          np.isfinite(oD).any() and np.nanmax(oD[np.isfinite(oD)]) > 50)
    oJ, mJ = render('julia', ('0', '0'), 4.0, 21, c=-0.8 + 0.156j,
                    max_iter=150)
    check('Julia 经典 c 渲染', np.isfinite(oJ).any() and np.isinf(oJ).any())
    oJ2, _ = render('julia', ('0', '0'), 4.0, 21, c=('-0.8', '0.156'),
                    max_iter=150)
    check('c 字符串对与复数等价', np.array_equal(np.isinf(oJ), np.isinf(oJ2)))

    # ---- Julia 动画路径 ----
    for name, f in JULIA_PATHS.items():
        cs = [f(t / 37) for t in range(38)]
        check(f'路径 {name} 有限', all(np.isfinite(complex(v)) for v in cs))
    check('单位圆路径模长 1',
          all(abs(abs(JULIA_PATHS['单位圆 c=e^{2πit}'](t / 10)) - 1) < 1e-12
              for t in range(11)))
    check('直线路径 y=x',
          all((lambda v: v.real == v.imag)(JULIA_PATHS['直线 y=x (0.5→1)'](t / 10))
              for t in range(11)))

    # ---- 任意多点轨迹 ----
    pts = [('0', '0'), ('3', '0'), ('3', '4')]
    check('折线总弧长', polyline_length(pts) == 7)
    mid = polyline_point(pts, 0.5)
    check('折线按弧长比例取点', float(mid[0]) == 3 and float(mid[1]) == .5)
    check('折线端点', polyline_point(pts, 0) == ('0', '0') and
          polyline_point(pts, 1) == ('3', '4'))
    deep_pt = polyline_point([('0', '0'), ('1e-30', '0')], 0.5)
    check('折线 Decimal 插值保精度',
          Decimal(deep_pt[0]) == Decimal('5e-31'))

    print(f'MANDELBROT_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()