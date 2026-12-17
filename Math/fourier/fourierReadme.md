# 级数逼近演示工具

![fourier 界面](../../utils/screenshots/fourier.png)

*界面截图：方波级数逼近 N=12/20：部分和曲线与误差子图。*

基于 `tkinter + matplotlib + numpy` 的交互式级数逼近演示工具：左侧绘图窗格实时显示
目标函数与级数部分和的逼近过程及误差曲线，右侧控制面板提供函数/方案选择、参数编辑与
开始 / 暂停 / 单帧步进 / 重置等动画控制。

运行：

```
python fourierGUI.py
```

纯数学核心 `fourier.py` 可单独运行自测（无 GUI 依赖）：

```
python fourier.py
```

本文档着重介绍各演示信号与四种逼近方案的**数学实现与推导过程**，并对应到
`fourier.py` 中的实现函数。

## 1. 傅里叶级数（周期信号）

周期为 $T$ 的函数在满足 Dirichlet 条件时可展开为

$$
f(x) \sim \frac{a_0}{2} + \sum_{k=1}^{\infty}\Big[a_k \cos(k\omega x) + b_k \sin(k\omega x)\Big], \qquad \omega = \frac{2\pi}{T}
$$

系数由正交性（如 $\int_0^T \cos(k\omega x)\cos(j\omega x)\,dx = \frac{T}{2}\,\delta_{kj}$）得到：

$$
a_k = \frac{2}{T}\int_0^T f(x)\cos(k\omega x)\,dx, \qquad
b_k = \frac{2}{T}\int_0^T f(x)\sin(k\omega x)\,dx
$$

程序中每个周期信号直接硬编码其解析系数（见 `fourier_*` 函数），部分和即截断到前 $N$
个非零谐波。下面给出各波形的系数推导。

### 1.1 方波 `fourier_square`

取奇对称方波：$f = +A$（$0 < x < T/2$），$f = -A$（$T/2 < x < T$）。奇函数故 $a_k = 0$；

$$
\begin{aligned}
b_k =& \frac{2}{T}\left[\int_0^{T/2} A\sin(k\omega x)\,dx - \int_{T/2}^{T} A\sin(k\omega x)\,dx\right]\\
    =& \frac{2A}{T}\cdot\frac{\big(1-(-1)^k\big) - \big((-1)^k - 1\big)}{k\omega}\\
    =& \frac{2A\big(1-(-1)^k\big)}{\pi k}\quad \big(\text{带入}\omega = 2\pi/T\big)
\end{aligned}
$$

$k$ 为偶数时 $b_k = 0$；$k = 2j-1$；为奇数时$b_k = \dfrac{4A}{\pi(2j-1)}$，对应代码

$$
S_N = \sum_{j=1}^{N} \frac{4A}{\pi(2j-1)}\,\sin\big((2j-1)\omega x\big)
$$

系数按 $1/k$ 衰减（函数有跳变），部分和在跳变点出现**吉布斯现象**：约 9% 的过冲不随
$N$ 增大消失，只被压缩到越来越窄的区间内。

### 1.2 三角波 `fourier_triangle`

取奇对称三角波，峰值在 $x = T/4$：在 $(0, T/4)$ 上 $f = 4Ax/T$。它具有 quarter-wave 对称性
（奇函数且 $f(T/2 - x) = f(x)$），故仅奇次正弦谐波非零，且

$$
b_k = \frac{8}{T}\int_0^{T/4} f(x)\sin(k\omega x)\,dx = \frac{32A}{T^2}\int_0^{T/4} x\sin(k\omega x)\,dx
$$

用 $\int x\sin(cx)\,dx = \dfrac{\sin(cx) - cx\cos(cx)}{c^2}$（$c = k\omega$），在 $x = T/4$ 处
$cx = k\pi/2$；奇 $k$ 时 $\cos(k\pi/2) = 0$、$\sin(k\pi/2) = (-1)^{(k-1)/2}$，于是

$$
b_k = \frac{32A}{T^2}\cdot\frac{(-1)^{(k-1)/2}}{k^2\omega^2}
    = \frac{8A\,(-1)^{(k-1)/2}}{\pi^2 k^2}
$$

对应代码（记 $k = 2j+1$）：

$$
S_N = \sum_{j=0}^{N-1} \frac{8A\,(-1)^j}{\pi^2 (2j+1)^2}\,\sin\big((2j+1)\omega x\big)
$$

函数连续但导数不连续，系数按 $1/k^2$ 衰减 —— 与方波对比可直观看到光滑性对收敛速度的影响。

### 1.3 锯齿波 `fourier_sawtooth`

取奇对称锯齿波：在 $(-T/2, T/2)$ 上 $f = 2Ax/T$（跳变在 $\pm T/2$，与目标曲线 `eval` 的
相位一致）。

$$
\begin{aligned}
b_k =& \frac{4}{T}\int_0^{T/2} \frac{2Ax}{T}\sin(k\omega x)\,dx\\
    =& \frac{8A}{T^2}\cdot\frac{\sin(k\omega x) - k\omega x\cos(k\omega x)}{(k\omega)^2}\bigg|_0^{T/2}\\
    =& \frac{8A}{T^2}\cdot\frac{-k\pi(-1)^k}{k^2\omega^2}\\
    =& \frac{2A\,(-1)^{k+1}}{\pi k}\\
    
\end{aligned}
$$

对应代码

$$
S_N = \sum_{k=1}^{N} \frac{2A\,(-1)^{k+1}}{\pi k}\,\sin(k\omega x)
$$

系数按 $1/k$ 衰减，同样有吉布斯现象。

### 1.4 脉冲波（可调占空比） `fourier_pulse`

取以 $x = 0$ 为中心的矩形脉冲：$|x| < dT/2$ 时 $f = A$（$d$ 为占空比）。偶函数故
$b_k = 0$；

$$
a_0 = \frac{2}{T}\int_{-dT/2}^{dT/2} A\,dx = 2Ad \quad\Longrightarrow\quad \text{直流项 } \frac{a_0}{2} = Ad
$$

$$
a_k = \frac{2}{T}\int_{-dT/2}^{dT/2} A\cos(k\omega x)\,dx
    = \frac{4A}{Tk\omega}\sin\!\Big(\frac{k\omega dT}{2}\Big)
    = \frac{2A\sin(\pi k d)}{\pi k}
$$

对应代码

$$
S_N = Ad + \sum_{k=1}^{N} \frac{2A\sin(\pi k d)}{\pi k}\,\cos(k\omega x)
$$

频谱包络为 $\left|\dfrac{\sin(\pi k d)}{\pi k}\right|$（sinc 形状），调节 $d$ 可观察包络零点
$k = 1/d,\ 2/d,\ \dots$ 的移动。

### 1.5 全波整流 `fourier_rectified`

$f = A|\sin(\omega x)|$，偶函数且自身周期为 $T/2$。令 $t = \omega x$，

$$
a_k = \frac{2}{\pi}\int_0^{\pi} A\sin t\,\cos(kt)\,dt
$$

用积化和差 $\sin t\cos(kt) = \tfrac{1}{2}\big[\sin((1+k)t) + \sin((1-k)t)\big]$ 积分得：
$k$ 为奇数时 $a_k = 0$；$k$ 为偶数时

$$
a_k = \frac{2A}{\pi}\cdot\frac{2}{1-k^2} = -\frac{4A}{\pi(k^2-1)}
$$

均值 $a_0/2 = 2A/\pi$。代入 $k = 2j$ 即代码形式：

$$
S_N = \frac{2A}{\pi} - \sum_{j=1}^{N} \frac{4A}{\pi(4j^2-1)}\,\cos(2j\omega x)
$$

系数按 $1/k^2$ 衰减（函数连续、导数不连续），收敛很快。

---

## 2. 泰勒级数（麦克劳林，初等函数）

Taylor级数展开公示为

$$
f(x) = \sum_{k=0}^{\infty} \frac{f^{(k)}(0)}{k!}\,x^k
$$

各函数的系数推导：

| 函数 | 推导要点 | 级数 |
|---|---|---|
| $\sin x$ | 导数以 4 为周期循环，$f^{(2k+1)}(0) = (-1)^k$，偶阶导为 0 | $\sum_k (-1)^k \dfrac{x^{2k+1}}{(2k+1)!}$ |
| $\cos x$ | 同上，$f^{(2k)}(0) = (-1)^k$ | $\sum_k (-1)^k \dfrac{x^{2k}}{(2k)!}$ |
| $e^x$ | 各阶导数在 0 处均为 1 | $\sum_k \dfrac{x^k}{k!}$ |
| $\ln(1+x)$ | $f^{(k)}(x) = (-1)^{k-1}(k-1)!\,(1+x)^{-k}$，故系数为 $(-1)^{k-1}/k$ | $\sum_{k\ge 1} (-1)^{k-1} \dfrac{x^k}{k}$ |
| $\arctan x$ | 对 $f'(x) = \dfrac{1}{1+x^2} = \sum_k (-x^2)^k$（$\lvert x\rvert<1$）逐项积分 | $\sum_k (-1)^k \dfrac{x^{2k+1}}{2k+1}$ |
| $\dfrac{1}{1-x}$ | 几何级数 | $\sum_k x^k$ |
| $(1+x)^m$ | 广义二项系数 $C(m,k) = \dfrac{m(m-1)\cdots(m-k+1)}{k!}$ | $\sum_k C(m,k)\,x^k$ |

后四个的收敛半径为 1（奇点/分支点在 $x = \pm 1$），在 $|x| > 1$ 处部分和发散 —— 把显示范围拉出收敛圆即可直观看到；$\sin/\cos/\exp$ 为整函数，全实轴收敛但远离 0 处需要更多项。

直接计算 $x^k/k!$ 在大 $k$ 时会溢出/损失精度。程序对每个级数维护当前通项 $t$，用相邻项比值递推（$S \mathrel{+}= t;\ t \mathrel{*}= r_k(x)$），比值由通项公式相除得到：

| 级数 | 首项 $t_0$ | 递推比 $t_{k+1}/t_k$ |
|---|---|---|
| $\sin$ | $x$ | $-\dfrac{x^2}{(2k+2)(2k+3)}$ |
| $\cos$ | $1$ | $-\dfrac{x^2}{(2k+1)(2k+2)}$ |
| $\exp$ | $1$ | $\dfrac{x}{k+1}$ |
| $\ln(1+x)$ | $x$（$k$ 从 1 起） | $-\dfrac{x\,k}{k+1}$ |
| $\arctan$ | $x$ | $-\dfrac{x^2(2k+1)}{2k+3}$ |
| $\dfrac{1}{1-x}$ | $1$ | $x$ |
| $(1+x)^m$ | $1$ | $\dfrac{x\,(m-k)}{k+1}$ |

每一步都是逐元素向量运算，$N$ 步即得部分和，无阶乘、无幂函数调用。


## 3. 勒让德多项式最小二乘（`legendre_coefs` / `legendre_eval`）

**原理：正交投影即最小二乘**

在区间 $[a,b]$ 上求次数 $\le N$ 的多项式 $S_N$ 使 $\|f - S_N\|_2$ 最小。勒让德多项式
$P_n$ 在 $[-1,1]$ 上正交：

$$
\int_{-1}^{1} P_m(u)P_n(u)\,du = \frac{2}{2n+1}\,\delta_{mn}
$$

做变量代换 $x = \dfrac{a+b}{2} + \dfrac{b-a}{2}u$，把 $f$ 视为 $u$ 的函数
$g(u) = f(x(u))$，则最小二乘解就是正交投影

$$
g(u) \approx \sum_{n=0}^{N} c_n P_n(u), \qquad
c_n = \frac{2n+1}{2}\int_{-1}^{1} g(u)P_n(u)\,du
$$

（正交基下投影系数即最小二乘解：当误差与所有基函数正交时 $\|f - S\|_2$ 取极小。）

**数值实现：Gauss–Legendre 求积**

积分用 400 点 Gauss–Legendre 求积（`np.polynomial.legendre.leggauss`）：该求积对次数
$\le 799$ 的多项式精确成立，而被积函数 $g\cdot P_n$ 中 $P_n$ 为多项式、$g$ 光滑，故系数
达到机器精度。实现为一次矩阵乘：

$$
c_n = \frac{2n+1}{2}\sum_j w_j\, g(u_j)\, P_n(u_j)
\quad\Longleftrightarrow\quad
\mathbf{c} = \frac{2\mathbf{n}+1}{2}\odot\Big[\big(\mathbf{w}\odot \mathbf{g}\big)^{\!\top} \operatorname{legvander}(\mathbf{u}, N)\Big]
$$

部分和用 $\operatorname{legvander}(u(x), N)\,\mathbf{c}_{[:N+1]}$ 求值。系数只依赖函数与区间，
故按 (函数, 方案, 参数, $N_{max}$) 缓存，动画逐帧只重算部分和。

---

## 4. 切比雪夫多项式逼近（`chebyshev_coefs` / `chebyshev_eval`）

**原理：Chebyshev 节点插值 ≈ 近最佳一致逼近**

$T_k(u) = \cos(k\arccos u)$ 在 $[-1,1]$ 上关于权 $1/\sqrt{1-u^2}$ 正交。程序不做连续投影，
而在 **Chebyshev–Gauss 节点**上取插值：

$$
u_j = \cos\theta_j, \qquad \theta_j = \frac{\pi\left(j+\tfrac{1}{2}\right)}{M}, \qquad j = 0,\dots,M-1 \ (M = 512)
$$

利用离散正交性 $\sum_j \cos(k\theta_j)\cos(l\theta_j) = \frac{M}{2}\delta_{kl}$，插值多项式的
系数由离散余弦投影直接给出：

$$
c_k = \frac{2}{M}\sum_{j=0}^{M-1} g(u_j)\cos(k\theta_j), \qquad c_0 \text{ 再减半}
$$

实现为一个 $(N+1)\times M$ 余弦矩阵与采样向量的乘积。Chebyshev 节点在端点加密，抑制了
等距节点插值的 **Runge 现象**；且该插值的最大误差接近最佳一致逼近（minimax），通常
明显优于同次数最小二乘多项式在区间端点附近的表现。求值用
`np.polynomial.chebyshev.chebval`（Clenshaw 算法，数值稳定）。

**与勒让德方案的对比**

- 勒让德：最小化 **L2（均方）误差**，误差在区间内分布均匀，但端点处可能出现较大偏差；
- 切比雪夫：逼近 **最小最大误差**，误差在区间内近似等波纹振荡，端点附近的最大偏差
  通常小于同次数的最小二乘（勒让德）多项式。

两者对光滑函数都呈指数收敛；对不连续的周期信号（方波等）两者都只能给出多项式意义上的
光滑拟合，可与傅里叶方案对照观察。

---

## 5. 误差度量与显示

在绘图网格 $x_g$（默认 1200 点）上计算

$$
\mathrm{RMSE} = \sqrt{\frac{1}{|G|}\sum_{x\in G}\big(S_N(x) - f(x)\big)^2}, \qquad
\mathrm{MaxErr} = \max_{x\in G} \big|S_N(x) - f(x)\big|
$$

（跳过 $f$ 或 $S_N$ 非有限的点，如 $\ln(1+x)$ 在 $x \le -1$）。下方子图绘制带符号误差
$S_N(x) - f(x)$，便于观察吉布斯过冲、收敛圆边界发散等特征。纵轴范围按目标函数固定，
因此泰勒级数在收敛圆外的发散会被裁剪显示而非压缩目标曲线。

---

## 6. 代码结构对照

三件套结构：`fourier.py`（纯 numpy 数学核心）+ `fourierGUI.py`（tkinter 视图）+
本文档；动画控制与绘图窗格复用根目录共享 UI 模块 `../uiKit.py`。

| 模块 | 位置 | 说明 |
|---|---|---|
| `taylor_*` | `fourier.py` | 泰勒部分和：递推通项求和，见 §2 |
| `fourier_*` | `fourier.py` | 傅里叶部分和：解析系数硬编码，见 §1.1–§1.5 |
| `legendre_coefs/eval` | `fourier.py` | 勒让德投影：Gauss 求积系数 + `legvander` 求值，见 §3 |
| `chebyshev_coefs/eval` | `fourier.py` | 切比雪夫插值：离散余弦投影 + `chebval` 求值，见 §4 |
| `GRID/LS_QUAD/CHEB_M` | `fourier.py` | 采样/求积/插值节点数常量（1200 / 400 / 512） |
| `CATEGORIES` | `fourier.py` | 函数目录：每个函数含 `eval`（目标曲线）、参数预设、各方案入口、默认显示范围 |
| `_self_test()` | `fourier.py` | 逐项断言自测（收敛/发散、吉布斯过冲、直流项、多项式精度、系数缓存语义） |
| `SCHEMES` | `fourierGUI.py` | 方案元数据（GUI）：标签与 N 上限硬帽（傅里叶 300 / 泰勒 120 / 勒让德·切比雪夫 150） |
| `SeriesDemoApp` | `fourierGUI.py` | GUI 与动画：系数缓存、逐帧重绘、开始/暂停/单帧/重置、N 与速度控制 |
| `Transport` | `../uiKit.py` | 共享两行动画控制：图标/速度/fps + 进度滑条与左右 N 端点；忙时禁用计算控件但保留复位 |
| `StepThread` | `../uiKit.py` | 计算/UI 线程分离驱动器：工作线程步进计算入队，UI 线程 pump 应用；`on_busy` 接 `tr.set_busy` |
| `PlotPane` / `setup_fonts` | `../uiKit.py` | 共享绘图窗格（Figure + TkAgg 画布 + 导航工具栏）与 Tk 字体统一 |

动画每帧仅将项数 $N$ 加 1 并重绘：傅里叶/泰勒重新累加部分和（向量循环，$N$ 步），
多项式方案从缓存系数中取前 $N+1$ 个求值，因此高 $N$ 下仍保持流畅。播放经
`StepThread`：`_step_compute` 在工作线程累加部分和（纯计算 `_approx_n`），
`_step_apply` 在 UI 线程写 N/进度滑条并 `_paint`，到窗口末端自动停；速度为单个
Spinbox（项/秒，**0 = 计算之间不间隔**）。Transport 第二行左右端点经
`on_range` → `_on_nmax_range` 按 SCHEMES 硬帽 clamp，定义实际回放子区间；单帧
步进、后退、复位与播放均以该子区间为边界。计算期间播放、步进、滑条、端点和速度
禁用，复位按钮保持可用。

```
```
