# 分形曲线演示工具

![fractal 界面](../../utils/screenshots/fractal.png)

*界面截图：迭代函数系统 Barnsley 蕨，迭代深度 8/8 的完整形态。*

基于 `tkinter + matplotlib + numpy` 的交互式分形曲线演示工具：左侧绘图窗格实时显示
当前迭代深度下的分形形态，右侧控制面板提供类别 / 分形选择、参数编辑与
开始 / 暂停 / 单帧步进 / 单帧后退 / 重置等动画控制。动画以**迭代深度 N** 逐帧递增，
直观展示「简单规则反复迭代」如何从一条线段 / 一个点生长出自相似结构。另提供
**x/y 独立坐标缩放**：每轴可选预设、自动比例或手动。自动输入 `lo,hi,n`，例如
`0.1,0.9,5` 表示每 5 步把当前视窗保留为原来的 10%～90%；`0,1,n` 不缩放，
周期 `0` 固定坐标轴。预设模式使用分形自带的局部焦点与缩放参数。详见 §7.5。

运行：

```
python fractalGUI.py
```

核心自测（纯 numpy，无 GUI）：

```
python fractal.py
```

本文档先按五大类给出各分形的**数学定义与推导**，并对应到 `fractal.py` 中的生成
函数；最后说明程序架构。所有生成器统一接口 `gen(n, p) -> (xs, ys)`，`n` 为迭代深度，
`p` 为参数字典。

---

## 1. 函数级数类（逐项叠加的「病态」函数）

这一类分形是函数图像 $y=f(x)$：把一族越来越细的三角波 / 余弦波按几何权重叠加，
极限函数处处连续却处处不可导，图像即为分形曲线。动画的 $N$ 就是叠加的项数。

### 1.1 牛奶冻曲线 / Takagi 函数 `gen_takagi`

定义三角波（到最近整数的距离）

$$
s(x)=\min\big(x-\lfloor x\rfloor,\ \lceil x\rceil-x\big)
$$

牛奶冻函数为

$$
b(x)=\sum_{k=0}^{\infty}\frac{s(2^k x)}{2^k},\qquad
B_N(x)=\sum_{k=0}^{N-1}\frac{s(2^k x)}{2^k}
$$

第 $k$ 项是频率 $2^k$、幅度 $2^{-k}$ 的三角波：频率翻倍的同时幅度减半，故级数一致
收敛（Weierstrass 判别法，$\sum 2^{-k}<\infty$），极限连续；但每一项在更细的二进网格
上引入新的折角，折角在极限处稠密，导致处处不可导。代码中 `_tri` 即 $s(x)$，
`gen_takagi` 用向量循环累加前 $N$ 项。

该函数满足自相似函数方程 $b(x)=s(x)+\tfrac12 b(2x)$，即「整体 = 一个三角波 + 半幅
缩放的自身」，这正是分形的自相似性在函数层面的体现。

### 1.2 Takagi–Landsberg 曲线 `gen_takagi_landsberg`

把权重 $1/2$ 推广为一般权重 $w$：

$$
T_w(x)=\sum_{k=0}^{\infty} w^k\, s(2^k x),\qquad |w|<1
$$

$|w|<1$ 保证一致收敛。$w=1/2$ 退化为牛奶冻曲线；$w$ 越接近 1，高频项衰减越慢，
曲线越「粗糙」；$w$ 越小则越光滑。参数面板中的 `w` 即此权重。

### 1.3 Weierstrass 函数 `gen_weierstrass`

$$
W(x)=\sum_{k=0}^{\infty} a^k \cos(b^k \pi x),\qquad 0<a<1,\ b>1
$$

幅度按 $a^k$ 衰减、频率按 $b^k$ 增长。当 $ab>1$ 时频率增长压倒幅度衰减，函数处处
不可导（Hardy 证明 $ab\ge 1$ 即不可导）。其图像的 Hausdorff 维数为

$$
D = 2 + \frac{\ln a}{\ln b}
$$

例如默认 $a=0.5,\ b=7$ 时 $D\approx 1.64$。代码直接累加 $a^k\cos(b^k\pi x)$。

### 1.4 Riemann 病态函数 `gen_riemann`

$$
R(x)=\sum_{k=1}^{\infty}\frac{\sin(k^2 x)}{k^2}
$$

系数按 $1/k^2$ 衰减保证连续，但相位 $k^2$（而非 $k$）使振荡在局部高度不规则。
Riemann 曾猜想它处处不可导；后来 Gerver 证明它仅在少数有理点可导。代码累加
$\sin(k^2 x)/k^2$，$N$ 为项数上限。

---

## 2. 几何迭代类（线段替换 / 生成元）

这一类把一条**初始器**（线段或多边形）的每条边，反复替换为一个固定的**生成元**
（motif）。设生成元把单位线段换成 $N$ 条长度为 $r$ 的子段，则自相似维数为

$$
D=\frac{\ln N}{\ln(1/r)}
$$

实现上 `_motif_replace` 把折线的每条线段 $[a,b]$ 替换为 $a+(b-a)\cdot m$，其中 $m$
取遍生成元的复数点（$0\to 1$）；`_motif_curve` 迭代 $n$ 次。复数乘法自动完成缩放与
旋转，无需显式三角函数。

### 2.1 Koch 曲线 / 雪花 / 反雪花 `gen_koch_curve / gen_koch_snowflake / gen_koch_anti`

生成元把线段三等分、中段换成等边三角形的两腰：

$$
0\ \to\ \tfrac13\ \to\ \tfrac12+i\tfrac{\sqrt3}{6}\ \to\ \tfrac23\ \to\ 1
$$

即 $N=4,\ r=1/3$，故 $D=\ln 4/\ln 3\approx 1.2619$。顶点 $\tfrac12+i\tfrac{\sqrt3}{6}$
来自「中点 + 垂直方向 $\times\frac{\sqrt3}{2}\times\frac13$」。

- **Koch 曲线**：初始器为单线段 $[0,1]$。
- **Koch 雪花**：初始器为正三角形，三边同时替换。周长每级 $\times\frac43$ 趋于无穷，
  面积却收敛（几何级数），是「无限周长围有限面积」的经典例子。
- **Koch 反雪花**：生成元顶点取 $\tfrac12-i\tfrac{\sqrt3}{6}$（向内凹），得到镂空雪花。

### 2.2 Minkowski 香肠 / 二次 Koch 岛 `gen_minkowski / gen_koch_island`

生成元把线段四等分、中间两段换成两个正方形的三条边，共 $N=8$ 段、每段 $r=1/4$：

$$
D=\frac{\ln 8}{\ln 4}=1.5
$$

生成元点列为 $0,\tfrac14,\tfrac14+i\tfrac14,\tfrac12+i\tfrac14,\tfrac12,
\tfrac12-i\tfrac14,\tfrac34-i\tfrac14,\tfrac34,1$。
**香肠**以单线段为初始器；**二次 Koch 岛**以正方形为初始器施加同一生成元，得到
封闭的「岛」。

### 2.3 Lévy C 曲线 `gen_levy`

生成元把线段换成等腰直角三角形的两腰：$0\to\tfrac{1+i}{2}\to 1$，即 $N=2$、
$r=1/\sqrt2$，故 $D=\ln 2/\ln\sqrt2=2$。反复迭代后形似字母 C。

### 2.4 Heighway 龙形曲线 `gen_dragon`

龙形曲线用 **L-system** 生成：公理 `FX`，规则

$$
X\to X+YF+,\qquad Y\to -FX-Y
$$

转角 $90^\circ$，`F` 前进、`+`/`-` 转向、`X`/`Y` 为占位符。`_lsys` 做字符串替换、
`_turtle` 做海龟绘图。每级段数翻倍、段长缩为 $1/\sqrt2$，故 $D=2$。其形态等价于
把纸条反复对折后展开成直角折痕。

| 曲线 | 生成元段数 $N$ | 缩放 $r$ | 维数 $D$ |
|---|---|---|---|
| Koch | 4 | 1/3 | 1.2619 |
| Minkowski | 8 | 1/4 | 1.5 |
| Lévy C | 2 | 1/√2 | 2 |
| 龙形 | 2 | 1/√2 | 2 |

---

## 3. 空间填充类

空间填充曲线是连续映射 $[0,1]\to[0,1]^2$ 的极限，像集充满整个正方形，故维数 $D=2$。
动画深度 $n$ 对应网格细分级数。

### 3.1 Hilbert 曲线 `gen_hilbert`

把正方形递归四分，按 Hilbert 顺序遍历 $2^n\times 2^n$ 网格。代码用经典的
**索引→坐标位变换** `_hilbert_d2xy`：对每个索引 $d$ 逐位提取 `rx`、`ry` 并做旋转 /
交换，累加得到 $(x,y)$。共 $4^n$ 个点，相邻点恰为网格邻居，连线即 Hilbert 曲线。
该构造保证局部性（相近索引映射到相近位置）。

### 3.2 Peano 曲线 `gen_peano`

最早的空間填充曲线，递归三分网格（$3\times3$）。用 L-system（转角 $90^\circ$）：
公理 `X`，规则

$$
X\to XFYFX+F+YFXFY-F-XFYFX,\quad
Y\to YFXFY-F-XFYFX+F+YFXFY
$$

每级段数 $\times 9$，共 $9^n$ 段，遍历 $3^n\times 3^n$ 网格。

### 3.3 Moore 曲线 `gen_moore`

Hilbert 曲线的**闭合**变体：把四条 Hilbert 曲线首尾相接成环。L-system 公理
`LFL+F+LFL`，规则 `L→+RF-LFL-RF+`、`R→-LF+RFR+FL-`，转角 $90^\circ$。

### 3.4 Gosper 曲线（流雪花）`gen_gosper`

在六边形网格上填充，边界呈雪花状。L-system 公理 `A`，规则

$$
A\to A-B--B+A++AA+B-,\qquad B\to +A-BB--B-A++A+B
$$

转角 $60^\circ$，`A`、`B` 均表示前进。每级段数 $\times 7$、段长缩为 $1/\sqrt7$，
故 $D=\ln 7/\ln\sqrt7=2$。

---

## 4. 递归分支类（分形树）

以线段为骨架，每根线段在末端或某位置生出若干子线段，子段长度按比例 $k$ 缩短、
方向偏转 $\theta$，迭代到深度 $N$。二维线段几何为

$$
dx=L\cos\theta,\qquad dy=L\sin\theta
$$

代码用复数表示方向：子方向 = 父方向 $\times e^{\pm i\theta}$，子长 = $kL$。
所有线段经 `_segments` 拼成带 `nan` 断点的折线，便于一次 `plot` 画出整棵树。

### 4.1 二叉分形树 `gen_tree_binary`

每枝末端生两枝，偏转 $\pm\theta$、长 $kL$。深度 $n$ 共 $2^{n+1}-1$ 根线段。
参数 `angle`（$\theta$）、`ratio`（$k$）。

### 4.2 毕达哥拉斯树 `gen_pythagoras`

每个正方形顶边架一个直角三角形，两腰上再各生一个正方形。设顶边向量 $t$（左端
$e$ 指向右端 $c$），三角形顶点为

$$
\text{apex}=e+t\cos\theta\, e^{i\theta}
$$

左子正方形底边为 $(e,\text{apex})$、右子为 $(\text{apex},c)$。$\theta=45^\circ$ 时
左右对称。勾股定理保证两子正方形面积之和等于父正方形面积。

### 4.3 随机分形树 `gen_tree_random`

在二叉树基础上对长度与角度加随机扰动：

$$
\text{rand}(r)=1+r\,(U-\tfrac12),\quad U\sim\mathcal U(0,1)
$$

子长 $=kL\cdot\text{rand}(r_L)$、偏角 $=\theta\cdot\text{rand}(r_{Th})$。使用**固定
种子**且按前序递归消耗随机数，因此深度 $n$ 与 $n+1$ 的前 $n$ 层完全一致——动画
逐帧加深时树是「生长」而非「重掷」。

### 4.4 三维分形树（投影）`gen_tree_3d`

三维线段几何多一个方位角 $\phi$：

$$
dx=L\cos\theta\cos\phi,\quad dy=L\cos\theta\sin\phi,\quad dz=L\sin\theta
$$

每枝按方位 $0^\circ,120^\circ,240^\circ$ 生三根子枝。`_tilt` 用与父方向正交的单位基
$(u,v)$ 构造子方向：$d\cos\theta+(u\cos\phi+v\sin\phi)\sin\theta$。最后正交投影
$(x,y,z)\mapsto(x+0.45y,\ z+0.25y)$ 到平面显示，保留立体感。

---

## 5. 迭代函数系统（IFS）

IFS 由一组**压缩仿射映射** $f_i(x)=A_i x+b_i$ 构成。其吸引子 $S$ 满足
Hutchinson 不动点方程 $S=\bigcup_i f_i(S)$。代码 `_ifs` 用**确定性迭代**：从种子点集
出发，每级把全部映射作用到当前点集（点数 $\times$ 映射个数），深度 $n$ 后点云稠密
地铺在吸引子上。相比随机「混沌游戏」，确定性迭代逐帧加深时点集是单调加密的，
动画更连贯。若各映射压缩比同为 $r$、个数 $N$，则相似维数 $D=\ln N/\ln(1/r)$。

### 5.1 Sierpinski 三角形 `gen_sierpinski_triangle`

三个映射 $f_i(x)=\tfrac{x}{2}+\tfrac{v_i}{2}$，$v_i$ 为三角形三顶点。$N=3,\ r=1/2$，
$D=\ln 3/\ln 2\approx 1.585$。

### 5.2 Sierpinski 地毯 `gen_sierpinski_carpet`

八个映射 $f_{ij}(x)=\tfrac{x}{3}+\tfrac{(i,j)}{3}$，$(i,j)\neq(1,1)$（挖去中心）。
$N=8,\ r=1/3$，$D=\ln 8/\ln 3\approx 1.893$。

### 5.3 Barnsley 蕨 `gen_barnsley_fern`

四个仿射映射（茎 / 主叶 / 左小叶 / 右小叶）：

| $i$ | $A_i$ | $b_i$ | 作用 |
|---|---|---|---|
| 1 | $\begin{bmatrix}0&0\\0&0.16\end{bmatrix}$ | $(0,0)$ | 茎 |
| 2 | $\begin{bmatrix}0.85&0.04\\-0.04&0.85\end{bmatrix}$ | $(0,1.6)$ | 主叶 |
| 3 | $\begin{bmatrix}0.2&-0.26\\0.23&0.22\end{bmatrix}$ | $(0,1.6)$ | 左小叶 |
| 4 | $\begin{bmatrix}-0.15&0.28\\0.26&0.24\end{bmatrix}$ | $(0,0.44)$ | 右小叶 |

各映射压缩比不同，不适用简单相似维数公式；吸引子即蕨类叶片形态。

### 5.4 Vicsek 十字分形 `gen_vicsek`

五个映射 $f(x)=\tfrac{x}{3}+b$，$b\in\{$中心, 四边中点$\}$。$N=5,\ r=1/3$，
$D=\ln 5/\ln 3\approx 1.465$，吸引子为十字骨架。

---

## 6. 分形维数小结

对自相似曲线，相似维数 $D=\ln N/\ln(1/r)$（$N$ 为自相似块数、$r$ 为压缩比）：

| 分形 | $N$ | $r$ | $D$ |
|---|---|---|---|
| Koch 曲线/雪花 | 4 | 1/3 | 1.2619 |
| Minkowski 香肠 | 8 | 1/4 | 1.5 |
| Sierpinski 三角形 | 3 | 1/2 | 1.585 |
| Vicsek 十字 | 5 | 1/3 | 1.465 |
| Sierpinski 地毯 | 8 | 1/3 | 1.893 |
| Lévy C / 龙形 | 2 | 1/√2 | 2 |
| Hilbert/Peano/Moore/Gosper | — | — | 2 |
| Weierstrass 图像 | — | — | $2+\ln a/\ln b$ |

函数级数类（Takagi 等）的图像维数介于 1 与 2 之间，体现「比曲线粗、比平面细」。

---

## 7. 程序架构

### 7.1 分层

「核心 + 视图」两文件结构（`fractal.py` + `fractalGUI.py`），UI 复用根目录共享
模块 `uiKit.py`：

1. **纯数学核心 `fractal.py`**：`gen_*` 生成器、通用工具、分类目录 `CATEGORIES`、
   `AxisScale` / `fit_axis` / `frame_bounds` 坐标视窗助手，以及预设局部缩放所用的
   `zoom_domain`。核心只依赖 numpy，可单独调用 / 测试（`python fractal.py` 运行
   `_self_test()`，逐项断言并打印 `FRACTAL_SELFTEST_OK <数量>`，当前为 57）。
2. **分类目录 `CATEGORIES`**（位于 `fractal.py`）：数据驱动的函数字典列表，
   界面完全由目录生成。
3. **视图 `fractalGUI.py` 的 `FractalDemoApp`**：tkinter/ttk + matplotlib 界面与
   深度动画，`import fractal as fr` 引用核心；绘图窗格用 `uiKit.PlotPane`
   （Figure + TkAgg 画布 + 导航工具栏），动画控制用 `uiKit.Transport`
   （第一行图标/速度/fps，第二行进度滑条与左右深度端点；忙时禁用控件但保留复位）。

### 7.2 目录数据模型

`CATEGORIES = [(类别名, [entry, ...]), ...]`，每个条目字段：

| 字段 | 含义 |
|---|---|
| `name` / `desc` / `formula` | 显示名 / 说明 / 公式文本 |
| `kind` | `'line'` 折线 或 `'scatter'` 点云 |
| `equal` | 是否等比例坐标（几何 / IFS 为 True，函数图像为 False） |
| `cap` | 切换分形时的默认深度上限（Transport 右侧范围 Spinbox 可自由上调，无硬上限） |
| `init` | 切换时的初始深度（保证首屏即可辨认） |
| `params` | 参数规格列表 `{key,label,default}` |
| `zoom` | 预设局部缩放元数据：focus/span/ratio 与可选自变量域，供 GUI 预设模式使用 |
| `gen` | `gen(n,p)->(xs,ys)` 生成器 |

### 7.3 生成器接口与通用工具

统一返回 `(xs, ys)` 两个 numpy 数组。`kind='line'` 时不相交线段之间插入 `np.nan`
使 matplotlib 自动断笔；`kind='scatter'` 时为纯点云。以下工具均位于 `fractal.py`：

| 工具 | 作用 | 服务类别 |
|---|---|---|
| `_tri` | 三角波 $s(x)$ | 函数级数 |
| `_motif_replace` / `_motif_curve` / `_motif_sample` | 复数线段替换迭代（向量化；超预算精确采样） | 几何迭代 |
| `_lsys` / `_turtle` | L-system 字符串替换 + 海龟绘图（向量化） | 几何 / 空间填充 |
| `_hilbert_d2xy` | Hilbert 索引→坐标位变换（向量化，兼容标量） | 空间填充 |
| `_segments` / `_segments_ab` / `_tree_segments` | 线段列表→带 nan 折线；树线段按预算抽稀 | 递归分支 |
| `_tilt` | 三维方向偏转（正交基，向量化） | 递归分支 |
| `_ifs` / `_ifs_sample` / `_scale_shift` | 确定性 IFS 迭代（向量化；超预算精确采样）/ 构造缩放平移映射 | IFS |
| `_normalize` | 海龟坐标归一到单位框（供几何坐标统一） | 几何 / 空间填充 |
| `AxisScale` / `fit_axis` / `frame_bounds` | x/y 独立固定、手动、每步或周期自适应视窗 | 坐标显示 |

**向量化与预算采样**：所有生成器均为 numpy 向量化实现（无逐点 Python 循环）。
几何 / 空间填充 / IFS 的顶点数随深度指数增长（Koch $4^n$、地毯 $8^n$），核心设
两个预算：`FULL_CAP = 4_000_000`（顶点/点数）、`SEG_CAP = 2_000_000`（树线段）。
总量不超预算时完整生成；超预算时按**等步长索引采样**生成恰好约 `FULL_CAP` 个点，
内存与耗时封顶。采样是**精确子集**而非近似：`_motif_sample` 把顶点索引按生成元
段数 $m$ 进制分解，高位数字逐级收窄仿射子段、最低位取生成元点；`_ifs_sample`
把点索引按映射数 $b$ 进制分解、从低位到高位依次施加仿射映射；Hilbert 直接对
采样索引做向量化 `d2xy`。因此采样点与完整路径的等步长子序列逐点一致，zoom 到
首子副本时细节保真不受影响。树类按层 BFS 向量化生长，线段总量超 `SEG_CAP` 时
逐层等步长抽稀（`_tree_segments`），分支数达 `SEG_CAP*8` 即停止生长。

### 7.4 GUI 与深度动画

`FractalDemoApp` 右侧面板依次为：数据源（类别 / 分形下拉）、说明（desc + formula）、
参数（动态 Entry + 应用）、坐标缩放（x/y 各自预设/自动/手动、自动比例与周期、手动边界）、
动画控制（`uiKit.Transport`：第一行 ⏮ ▶ ⏭ ↺、速度与 fps；第二行进度滑条和左右深度
端点）、当前状态（类别 / 类型 / 点数 / 深度 / 坐标策略）。左侧为
`uiKit.PlotPane`（figsize=(7.4, 6.6)）提供的单 axes 画布 + 导航工具栏。
Transport 接线：⏮/⏭ 接 `step_backward`/`step_forward`
（先暂停再单帧步进），▶ 接 `_toggle_play`（⏸/▶ 切换由 `tr.set_playing` 完成），
↺ 接 `reset`；进度滑条 command 接 `_on_n_slide`（拖动即暂停并跳到该深度），左右
端点经 `on_range` → `_on_nmax_range` 定义实际回放子区间；速度变量
`tr.speed`（0–20 级/秒，默认 4，**0 = 计算之间不间隔**，算完立即下一帧）由
`StepThread` 的间隔回调读取；`set_busy` 在计算时禁用播放、步进、滑条、端点和速度，
但保留复位按钮以中断当前重算。

- 切换分形：重建参数面板、把深度上限重置为默认 `cap`（`tr.set_range`）、初始深度
  设为 `init` 并重绘。
- 深度端点 **不设硬上限**（Transport 范围 Spinbox 无界，仅下限 0）：切换
  分形时重置为该分形默认 `cap`，之后可任意上调或键入。函数级数类采样网格恒定、
  计算量不随深度增长；几何 / 空间填充 / IFS / 树的顶点（线段）数虽随深度指数增长，
  但核心按 `FULL_CAP` / `SEG_CAP` 预算精确采样（§7.3），单帧计算量与内存封顶，
  加深只是每帧耗时略增，不会失控。
- 动画：`uiKit.StepThread` 驱动——工作线程按速度间隔调 `_frame_data(n, ...)`
  （纯计算：仅在深度/参数变化时调用 `gen_*`，再按 x/y 策略求视窗），结果入队；
  UI 线程 pump 取最新帧 `_paint` 使深度 +1 并重绘；到上限自动停。计算不占用
  UI 线程，高深度下界面不卡。
- 重绘 `_redraw`（scrub / ⏮⏭ / 重置 / 参数应用 / 坐标变化共用）同样异步：
  递增 `_seek_gen` 快照当前 n/func/params/坐标策略，`tr.set_busy(True)` 后经
  `uiKit.async_call` 在工作线程算 `_frame_data`，回调 `_seek_done` 按代号丢弃
  过期帧后 `_paint`。单帧缓存保存数据键、`xs/ys/finite` 和有限点数；同一深度仅
  切换坐标策略时直接复用缓存，不调用生成器，也不重新统计全量点数。`_paint` 在
  UI 线程只做增量绘图：折线 `Line2D.set_data`、点云 `PathCollection.set_offsets`
  （不重建图元）；显示点数超 `DISPLAY_CAP = 120_000` 时等步长抽稀——点云直接
  跨步取点，带 nan 断笔的线段数组按整段 `reshape(-1,3)` 抽稀以免跨断点连线，
  状态栏附「显示抽稀: 原数→显示数」注记。坐标限由 x/y 策略决定，并设 `equal` /
  `auto` 比例。
- 参数校验 `_validate`：对 `w/a/b/ratio/rL/rTh` 做范围检查，非法弹框不重绘。

### 7.5 x/y 独立坐标缩放

X、Y 可分别选择「预设 / 自动 / 手动」。自动模式输入比例 `lo,hi` 与周期 `n`：

| 设置 | 语义 |
|---|---|
| 自动 `0.1,0.9,5` | 每逢深度为 5 的倍数，把**当前视窗**映射到其 10%～90%，即保留中间 80% |
| 自动 `0,1,n` | 比例不缩放；周期 `n` 仍控制坐标更新节奏，非更新步沿用上次视窗 |
| 自动周期 `0` | 坐标轴固定；采用切换为固定模式时当前显示的 x/y 视窗快照 |
| 自动周期 `1` | 每个深度按所设比例更新 |
| 自动周期 `n` (`n>1`) | 仅在深度编号能被 `n` 整除时更新，其余步沿用上次视窗 |
| 手动 | x/y 各自使用面板中的最小值、最大值，优先于自动比例与周期 |
| 预设 | 使用当前分形 `zoom.focus/span/ratio` 的局部视窗；函数级数同时按 `zoom_domain` 注入自变量域 |

设旧视窗为 $[L,R]$，自动比例更新后的边界为
$[L+\mathrm{lo}(R-L),\ L+\mathrm{hi}(R-L)]$。例如 $[-2,2]$ 在
`0.1,0.9,5` 下于第 5 步变为 $[-1.6,1.6]$，第 10 步再基于上次结果变为
$[-1.28,1.28]$。坐标更新不改变生成参数，也不为纯视窗调整重新生成分形。

实现由 `fractal.AxisScale`、`fit_axis`、`frame_bounds` 完成。固定和手动轴不扫描
数据；比例轴只在周期更新步计算；没有显式比例的预设轴若缺少局部元数据，则按有限
数据范围适配并留 10% 边距。视图把坐标策略与数据键一起做异步快照，播放时仅在
新深度或预设自变量域变化时重新调用生成器；同一深度、同一数据域的自动/固定/手动
切换复用 `_frame_cache`。状态栏显示每轴当前模式、周期、比例和实际坐标限。

### 7.6 分类与规模

| 类别 | 个数 | 代表 |
|---|---|---|
| 函数级数类 | 4 | Takagi、Weierstrass、Riemann |
| 几何迭代类 | 7 | Koch 三态、Minkowski、Lévy、龙形 |
| 空间填充类 | 4 | Hilbert、Peano、Moore、Gosper |
| 递归分支类 | 4 | 二叉树、毕达哥拉斯、随机树、三维树 |
| 迭代函数系统 | 4 | Sierpinski 三角/地毯、Barnsley 蕨、Vicsek |

合计 **5 类 23 个**分形，远超参考文档的牛奶冻 / Minkowski / Koch / 树寥寥数种。

### 7.7 设计取舍

- **确定性 IFS 而非混沌游戏**：点集随深度单调加密，动画连贯、可复现。
- **固定种子随机树**：前序消耗随机数保证逐帧「生长」一致性。
- **深度上限无硬帽**：`cap` 仅作切换分形时的默认值，右侧范围 Spinbox 可自由上调。函数级数
  类计算量恒定故加深无代价；几何 / IFS 段数 / 点数随深度指数增长（如龙形 $2^n$、
  地毯 $8^n$），超 `FULL_CAP` / `SEG_CAP` 预算后转为精确等步长采样（§7.3），
  单帧规模封顶，任意深度可算；显示端再按 `DISPLAY_CAP` 抽稀（§7.4），绘图耗时恒定。
- **等比例坐标**：几何 / 空间填充 / IFS / 树设 `equal`，避免形状被拉伸失真；函数
  图像用 `auto` 以充分利用画布。

---

## 8. 代码结构对照

| 模块 / 函数 | 位置 | 说明 |
|---|---|---|
| `fractal.py` | 纯数学核心 | 纯 numpy，无 GUI；末尾 `_self_test()` 自测（`python fractal.py`） |
| `gen_takagi*` / `gen_weierstrass` / `gen_riemann` | `fractal.py` 函数级数 | 逐项叠加，见 §1 |
| `gen_koch_*` / `gen_minkowski` / `gen_koch_island` / `gen_levy` | `fractal.py` 几何迭代 | 生成元替换，见 §2 |
| `gen_dragon` / `gen_peano` / `gen_moore` / `gen_gosper` | `fractal.py` L-system | 海龟绘图，见 §2.4 / §3 |
| `gen_hilbert` | `fractal.py` 空间填充 | 位变换，见 §3.1 |
| `gen_tree_*` / `gen_pythagoras` | `fractal.py` 递归分支 | 树几何，见 §4 |
| `gen_sierpinski_*` / `gen_barnsley_fern` / `gen_vicsek` | `fractal.py` IFS | 仿射吸引子，见 §5 |
| `CATEGORIES` | `fractal.py` 分类目录 | 5 类 23 个 entry，见 §7.2 |
| `AxisScale` / `fit_axis` / `frame_bounds` | `fractal.py` 坐标视窗 | x/y 独立固定、手动、比例缩放、周期更新与数据适配，见 §7.5 |
| `zoom` / `zoom_domain` / `ZOOM_SPEED` | `fractal.py` 预设局部缩放 | GUI 预设模式使用；函数级数按深度注入 `_win` 自变量域，见 §7.5 |
| `_normalize` 等通用工具 | `fractal.py` | 海龟曲线归一到单位框等，见 §7.3 / §7.5 |
| `uiKit.py`（根目录共享） | 共享 UI 组件 | `Transport` 两行动画控制与忙状态、`StepThread` 计算/UI 线程分离、`async_call` 异步重计算、`PlotPane` 绘图窗格、字体/配色等 |
| `FractalDemoApp` | `fractalGUI.py` GUI 与动画 | 深度递增动画 + x/y 独立坐标策略 + 同深度数据缓存，见 §7.4 / §7.5 |
