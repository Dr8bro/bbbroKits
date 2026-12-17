"""
foxLi — Fox-Li 腔模迭代核心
"""

# 自诉字典：manager 扫描时以 AST 读取，用于列表/详情展示
TOOL_INFO = {
    'desc': 'Fox-Li 腔模迭代动画：矩形/圆形镜，非阻塞迭代',
    'features': ['矩形/圆形腔镜 Fox-Li 迭代', '非阻塞分块迭代动画', '多算法运行效率基准'],
}
import numpy as np


def _circle_mask(x, y, r):
    return (x ** 2 + y ** 2 <= r ** 2).astype(float)


def _mirror_phase(x, y, k, flag, f, tilt=0.0):
    """镜面复反射率：曲率相位 / 高斯反射率幅值 + 倾斜线性相位。"""
    r2 = x ** 2 + y ** 2
    if flag == 'g' and f:
        m = np.exp(-r2 / f ** 2).astype(complex)
    elif flag in ('c', 'x', 'y') and f:
        rr = {'c': r2, 'x': x ** 2, 'y': y ** 2}[flag]
        m = np.exp(-1j * k / (2 * f) * rr)
    else:
        m = np.ones_like(np.asarray(x), dtype=complex)
    if tilt:
        m = m * np.exp(2j * k * tilt * x)
    return m


def _eigen_round(u0, u1):
    """往返本征值估计 gamma = <u0,u1>/||u0||^2 与单程损耗。"""
    g = np.vdot(u0, u1) / np.vdot(u0, u0)
    return abs(g), 1 - abs(g) ** 2


class FoxLi:
    """Fox-Li 往返迭代器：step() 推进一个往返，供动态演示逐步调用。

    shape: 'rect' 矩形（条形/方形）腔镜，'circle' 圆形腔镜（仅 2D）。
    deflate: 已求得的低阶模场列表，每往返投影去除以收敛到下一阶模。
    """

    def __init__(self, a=1e-3, L=0.1, dWave=1064e-9, nGrid=100, dim=1,
                 flag1='plane', f1=None, flag2='plane', f2=None, seed=1,
                 shape='rect', tilt1=0.0, tilt2=0.0, deflate=None):
        self.dim = dim
        self.shape = shape
        self.deflate = list(deflate) if deflate else []
        ax = np.linspace(-a, a, nGrid)
        k = 2 * np.pi / dWave
        d = np.linspace(-2 * a, 2 * a, 2 * nGrid - 1)
        if dim == 1:
            self.x = ax
            dx = ax[1] - ax[0]
            self.h = np.sqrt(np.exp(1j * k * L) / (1j * dWave * L)) * \
                np.exp(1j * k * d ** 2 / (2 * L)) * dx
            self.m1 = _mirror_phase(ax, 0.0, k, flag1, f1, tilt1)
            self.m2 = _mirror_phase(ax, 0.0, k, flag2, f2, tilt2)
            ushape = (nGrid,)
        else:
            self.x, self.y = np.meshgrid(ax, ax)
            dx = ax[1] - ax[0]
            X, Y = np.meshgrid(d, d)
            h = np.exp(1j * k * L) / (1j * dWave * L) * \
                np.exp(1j * k * (X ** 2 + Y ** 2) / (2 * L)) * dx * dx
            self.n = nGrid
            self.pad = 3 * nGrid - 2
            self.H = np.fft.fft2(h, s=(self.pad, self.pad))
            self.m1 = _mirror_phase(self.x, self.y, k, flag1, f1, tilt1)
            self.m2 = _mirror_phase(self.x, self.y, k, flag2, f2, tilt2)
            self.ap = _circle_mask(self.x, self.y, a) if shape == 'circle' \
                else np.ones((nGrid, nGrid))
            ushape = (nGrid, nGrid)
        rng = np.random.default_rng(seed)
        self.u = rng.random(ushape) + 1j * rng.random(ushape)
        self.u /= np.max(np.abs(self.u))
        self.hist = []
        self.it = 0
        self.gamma = None
        self.loss = None

    def _conv(self, v):
        c = np.fft.ifft2(np.fft.fft2(v, s=(self.pad, self.pad)) * self.H)
        n = self.n
        return c[n - 1:2 * n - 1, n - 1:2 * n - 1]

    def _project(self, u):
        for m in self.deflate:
            u = u - np.vdot(m, u) / np.vdot(m, m) * m
        return u

    def step(self):
        u0 = self.u
        if self.dim == 1:
            u = np.convolve(u0, self.h, 'valid') * self.m2
            u = np.convolve(u, self.h, 'valid') * self.m1
        else:
            u = self._conv(u0) * self.m2 * self.ap
            u = self._conv(u) * self.m1 * self.ap
        if self.deflate:
            u = self._project(u)
        self.gamma, self.loss = _eigen_round(u0, u)
        self.hist.append(self.gamma)
        self.u = u / np.max(np.abs(u))
        self.it += 1

    def spot_size(self):
        """二阶矩光斑 (wx, wy, cx, cy)；1D 时 wy=cy=None。"""
        I = np.abs(self.u) ** 2
        s = I.sum()
        cx = float(np.sum(I * self.x) / s)
        wx = float(2 * np.sqrt(np.sum(I * (self.x - cx) ** 2) / s))
        if self.dim == 1:
            return wx, None, cx, None
        cy = float(np.sum(I * self.y) / s)
        wy = float(2 * np.sqrt(np.sum(I * (self.y - cy) ** 2) / s))
        return wx, wy, cx, cy

    def result(self):
        d = {'x': self.x, 'u': self.u, 'loss': self.loss,
             'hist': np.array(self.hist)}
        if self.dim == 2:
            d['y'] = self.y
        return d

    def run(self, iters):
        for _ in range(iters):
            self.step()
        return self.result()


def fox_li_1d(a=1e-3, L=0.1, dWave=1064e-9, nGrid=100, iters=300,
              flag1='plane', f1=None, flag2='plane', f2=None, seed=1,
              tilt1=0.0, tilt2=0.0, deflate=None):
    """条形腔 Fox-Li：卷积核 exp(ikL)/(i lambda L) * exp(ik d^2/2L)。

    镜面 flag: 'plane'/'c'/'x'/'y'/'g'（'g' 时 f 为高斯反射率腰斑）。
    孔径 a 宜与模斑同量级：孔径过大时多个低损耗模幅值近简并，
    随机种子会收敛到混合态而非基模。
    返回 dict: x, u(复模场), loss(往返功率损耗), hist(|gamma| 序列)。
    """
    return FoxLi(a, L, dWave, nGrid, 1, flag1, f1, flag2, f2, seed,
                 tilt1=tilt1, tilt2=tilt2, deflate=deflate).run(iters)


def fox_li_2d(a=1e-3, L=0.1, dWave=1064e-9, nGrid=60, iters=100,
              flag1='plane', f1=None, flag2='plane', f2=None, seed=1,
              shape='rect', tilt1=0.0, tilt2=0.0, deflate=None):
    """矩形/圆形腔 Fox-Li：零填充 FFT 线性卷积，每往返归一化。"""
    return FoxLi(a, L, dWave, nGrid, 2, flag1, f1, flag2, f2, seed,
                 shape, tilt1, tilt2, deflate).run(iters)


# ---------------- 自测 ----------------
def _self_test():
    ok = 0

    def check(name, cond):
        nonlocal ok
        if not cond:
            raise AssertionError(name)
        ok += 1
        print(f'  OK {name}')

    r1 = fox_li_1d(a=3e-4, L=0.1, nGrid=160, iters=300,
                   flag1='c', f1=0.1, flag2='c', f2=0.1)
    amp = abs(r1['u'])
    check('稳定条形腔基模', r1['loss'] < 0.05 and
          np.argmax(amp) == amp.size // 2 and
          np.allclose(amp, amp[::-1], atol=0.05))
    check('Fox-Li 收敛', np.std(r1['hist'][-20:]) < 1e-3)
    s = FoxLi(a=3e-4, L=0.1, nGrid=60, dim=1, flag1='c', f1=0.1,
              flag2='c', f2=0.1)
    for _ in range(50):
        s.step()
    rb = fox_li_1d(a=3e-4, L=0.1, nGrid=60, iters=50,
                   flag1='c', f1=0.1, flag2='c', f2=0.1)
    check('FoxLi 逐步与批量一致', abs(s.loss - rb['loss']) < 1e-12 and
          np.allclose(s.u, rb['u']))
    wx, wy, cx, cy = s.spot_size()
    check('光斑尺寸合理', 0 < wx < 6e-4 and wy is None and abs(cx) < 1e-6)

    r2 = fox_li_2d(a=3e-4, L=0.1, nGrid=40, iters=60)
    a2 = abs(r2['u'])
    check('矩形腔模', 0 < r2['loss'] < 1 and a2.shape == (40, 40) and
          np.allclose(a2, a2[::-1, :], atol=0.1) and
          np.allclose(a2, a2[:, ::-1], atol=0.1))
    rc = fox_li_2d(a=3e-4, L=0.1, nGrid=40, iters=60, shape='circle')
    ac = abs(rc['u'])
    outside = _circle_mask(rc['x'], rc['y'], 3e-4) == 0
    check('圆形腔模', 0 < rc['loss'] < 1 and np.all(ac[outside] == 0) and
          np.allclose(ac, ac.T, atol=0.1) and
          np.allclose(ac, ac[::-1, :], atol=0.1))

    rg = fox_li_1d(a=1e-3, L=0.1, nGrid=200, iters=200,
                   flag1='g', f1=3e-4, flag2='g', f2=3e-4)
    ag = abs(rg['u'])
    wg = FoxLi(a=1e-3, L=0.1, nGrid=200, dim=1,
               flag1='g', f1=3e-4, flag2='g', f2=3e-4)
    wg.run(200)
    wxg = wg.spot_size()[0]
    check('高斯反射率镜', 0 < rg['loss'] < 1 and
          ag[0] < 0.05 and ag[-1] < 0.05 and 0 < wxg < 6e-4)

    base = FoxLi(a=3e-4, L=0.1, nGrid=160, dim=1, flag1='c', f1=0.1,
                 flag2='c', f2=0.1)
    base.run(300)
    u0 = base.u.copy()
    hi = FoxLi(a=3e-4, L=0.1, nGrid=160, dim=1, flag1='c', f1=0.1,
               flag2='c', f2=0.1, deflate=[u0])
    hi.run(400)
    u1 = hi.u
    ov = abs(np.vdot(u0, u1)) / (np.linalg.norm(u0) * np.linalg.norm(u1))
    amp1 = abs(u1)
    check('高阶模正交', ov < 1e-3)
    check('一阶模中心节点', amp1[80] < 0.2 * amp1.max() and
          np.allclose(amp1, amp1[::-1], atol=0.05))
    check('高阶模损耗更大', hi.loss > base.loss)

    rt = fox_li_1d(a=3e-4, L=0.1, nGrid=160, iters=300,
                   flag1='c', f1=0.1, flag2='c', f2=0.1, tilt1=5e-4)
    st = FoxLi(a=3e-4, L=0.1, nGrid=160, dim=1, flag1='c', f1=0.1,
               flag2='c', f2=0.1, tilt1=5e-4)
    st.run(300)
    cxt = st.spot_size()[2]
    check('倾斜镜模偏移', 0 < rt['loss'] < 1 and abs(cxt) > 1e-6)
    print(f'FOXLI_SELFTEST_OK {ok}')


if __name__ == '__main__':
    _self_test()