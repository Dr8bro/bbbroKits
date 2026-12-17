# Mandelbrot / Julia 集探索工具

![mandelbrot 界面](../../utils/screenshots/mandelbrot.png)

*界面截图：Mandelbrot 集主窗口（缩放 1×）。*

基于 `tkinter + matplotlib + numpy` 的交互式复动力系统探索工具，float64 层可选用
**PyTorch CUDA** 加速（未安装或 CUDA 不可用时自动回退 NumPy）：主窗口为
**Mandelbrot 集**（参数平面），单击任意点即**弹出**该参数 $c$ 对应的 **Julia 集**
窗口（可同时开多个）；两个窗口都支持 **右键拖动框选矩形**放大、**滚轮缩放**、
键盘平移/缩放，且 **matplotlib 工具栏原有功能（平移/框选缩放/回退/前进/子图/保存）
全部保留**。画布上方提供自定义 Tk **视窗历史**导航，可后退/前进或直接选择；
记录的是高精度生成参数而非最终图像，恢复时会重新渲染。Shift+单击可追加任意多个轨迹点，并可清空；Julia 的 $c$ 沿多点折线
扫描时，Mandelbrot 上的**五角星**实时标记当前位置。动画步长可调，Julia 参数固定
为两行显示。所有帮助说明统一经界面中的 `?` 按钮弹出，不长期占用面板。

本工具的核心卖点是**真无限缩放**：参考需求文档中的缩放是「假缩放」（只缩小点距、
迭代数固定、全程 float64），放大到约 $10^{-13}$ 后图像就不再出现新结构。本核心
用「自适应迭代数 + 三级精度自动切换 + 十进制字符串坐标」三管齐下修正之，可一直
缩放到任意深度（实测 $10^{-45}$ 仍清晰）。详见 §2。

运行：

```
python mandelbrotGUI.py
```

核心自测（NumPy + 标准库；有 CUDA 时追加 CUDA 一致性检查，无 GUI）：

```
python mandelbrot.py
```

---

## 1. 数学背景：逃逸时间着色

### 1.1 两个集合的定义

对二次多项式 $f_c(z)=z^2+c$ 反复迭代：

- **Mandelbrot 集**（参数平面）：固定初值 $z_0=0$，把 $c$ 取遍复平面网格，
  使轨道 $\{f_c^n(0)\}$ 有界的 $c$ 构成 Mandelbrot 集。
- **Julia 集**（动力平面）：固定参数 $c$，把初值 $z_0$ 取遍复平面网格，
  使轨道 $\{f_c^n(z_0)\}$ 有界的 $z_0$ 构成该 $c$ 的 Julia 集（填充 Julia 集）。

二者由同一迭代 $z\mapsto z^2+c$ 生成，只是「谁固定、谁扫描」互换：Mandelbrot
是 $z_0=0$ 扫 $c$，Julia 是 $c$ 固定扫 $z_0$。代码中 `render(mode, ...)` 以
`mode='mandelbrot'` / `'julia'` 区分，`_escape_*` 内核共用。

### 1.2 逃逸判据与逃逸时间

若某步 $|z_n|>2$（逃逸半径 `BAILOUT=2`），则轨道必发散到无穷（对 $|c|\le 2$
可证 $|z|>2$ 后单调增）。记录**首次逃逸的迭代次数**作为颜色值；迭代上限内始终
不逃逸的点视为集内点，记 `inf`，显示为黑色（`cmap.set_bad('black')`）。

### 1.3 平滑着色

整数逃逸次数会产生色带。用连续势函数消除：逃逸时记

$$
\nu = n + 1 - \log_2\big(\log|z_n|\big)
$$

即把「第 $n$ 步逃逸」细化为带小数的位置（`smooth=True`）。`smooth=False` 时
退化为整数 $n$。二者逃逸掩膜完全一致（自测校验），仅颜色连续与否不同。

### 1.4 活性掩膜迭代

内核不应对已逃逸点继续迭代。`_escape_f64` 与 `_escape_cuda` 都维护布尔
`active` 掩膜，每步只对活性点做 $z^2+c$ 并检测逃逸，逃逸点写入结果后从掩膜剔除；
全不活性即提前退出。这将边界附近「早逃逸」像素的开销降为常数，是深缩放可行的
前提之一。

### 1.5 可选 CUDA 加速

`render(..., backend='auto')` 支持 `auto` / `numpy` / `cuda`：

- 仅 `float64` 精度层会检查 CUDA；`double-double` 与任意精度 `fixed` 层始终使用
  NumPy，避免高精度数据被降级。
- `auto` 延迟导入 PyTorch，只有安装 PyTorch 且 `torch.cuda.is_available()` 为真时
  才启用 CUDA；否则自动使用 NumPy，不把 PyTorch 作为必需依赖。
- CUDA 内核使用 `complex128` 和与 NumPy 相同的平滑逃逸公式，计算结果传回 CPU，
  对外仍返回 NumPy 数组；`meta['backend']` / `meta['device']` 记录实际后端。
- 有 CUDA 时自测追加 Julia 图的掩膜与平滑值一致性检查；无 CUDA 时始终验证强制
  NumPy 与自动回退结果完全一致。

---

## 2. 真无限缩放：假缩放的病因与三级精度修正

### 2.1 参考文档「假缩放」的三个病因

参考代码的缩放只做「中心不变、点距 $\delta$ 缩小」，且：

1. **迭代数固定**（如 $n=40$）。边界细节的逃逸时间随深度近似线性增长：海马谷
   $10^{-14}$ 处实测需约 3000 次迭代才见结构，固定 40 次时几乎所有点都「未逃逸」
   被画成集内，图像糊成黑块。
2. **全程 float64**。坐标量级 $|c|\sim 1$ 时 float64 相对精度 $\varepsilon\approx
   2.2\times10^{-16}$；当点距 $\delta < 64\,\varepsilon\,|c|$（约放大 $10^{11}$ 倍）
   相邻网格点在 float64 下舍入到同一值，网格退化为条纹/噪点。
3. **中心经 float64 传递**。每次平移/缩放把中心转成 float 再转回，深位数字被
   截断，累积误差使视窗漂移。

### 2.2 修正一：自适应迭代数 `auto_iters`

$$
\text{iters}(\text{span}) = \min\big(8000,\ 100 + 200\log_{10}(3/\text{span})\big)
$$

随深度（以 10 为底）线性增长，斜率 200/十倍程（实测海马谷标定），封顶 8000。
用户可用「迭代上限」Spinbox 手动加码（关闭自动后生效）。

### 2.3 修正二：三级精度自动切换 `tier_for`

按**点距** $\delta=\text{span}/n_x$ 与**坐标量级** $|c|$ 选层：

| 层级 | 触发条件 | 表示 | 可达放大 |
|---|---|---|---|
| `float64` | $\delta \ge 64\,\varepsilon_{64}\,|c|$ | 单个 float64 | $\lesssim 10^{11}$ |
| `double-double` | $\delta \ge 64\,\varepsilon_{dd}\,|c|$ | 两个 float64 拼 ~106 位尾数 | $\lesssim 10^{26}$ |
| `fixed` | 其余 | Python int 定点（$2^p$ 标度） | 无深度限制 |

- **double-double**：每个实数存 `(hi, lo)` 两个 float64，用 Dekker/Knuth
  无误差变换（`_two_sum`/`_quick_two_sum`/`_split`/`_two_prod`）实现向量化
  加/乘（`_dd_add`/`_dd_mul`），相对精度 $\varepsilon_{dd}=2^{-100}\approx
  7.9\times10^{-31}$。逃逸判据只用 hi 部 $|z|^2>4$。
- **任意精度定点**：把实数表示为 `int` 数组、标度 $2^p$，
  $p=\lceil\log_2(\text{iters}\cdot n_x/\text{span})\rceil+24$ 随深度自适应；
  乘法后右移 $p$ 位（半入 rounding），逃逸阈 $|z|^2>4$ 对应 `1<<(2p+2)`。
  原理上无深度限制，代价是逐元素大整数运算较慢，故该层自动把网格上限压到
  `FIXED_NX_CAP=160`（`snapshot()` 中处理）。

三层内核 `_escape_f64` / `_escape_dd` / `_escape_fixed` 输出语义一致，自测以
「同视窗掩膜一致率」交叉验证（dd vs fixed ≥95%、fixed vs float64 ≥98%）。

### 2.4 修正三：十进制字符串坐标

中心与 Julia 参数 $c$ 全程以**十进制字符串对**保存（`DEFAULT_CENTER=('-0.5','0')`）。
平移 `shift_center`、以锚点缩放 `_zoom_about`、像素取点 `pixel_parts` 都在
`Decimal(prec=60)` 下完成，**不经过 float64**。像素→复平面用「像素比例偏移」
$(x-bb.x_0)/bb.width-0.5$ 乘 span 再加中心，避免深缩放下 float 中心截断。
`c_parts(c)` 统一接受复数或字符串对，深缩放取 $c$ 时用后者保精度。

---

## 3. 交互设计（保留 matplotlib 工具栏 + 快捷键）

自定义右键框选使用坐标轴内的黄色虚线矩形；工具栏激活时，自定义单击与滚轮
仍按原逻辑让位。原 Ctrl+拖动连续缩放手势已移除。

| 操作 | 效果 | 适用 |
|---|---|---|
| **右键拖动** | 框选矩形，释放后以选中区域为新视窗 | Mandelbrot + Julia |
| **单击** | 弹出该点 $c$ 的 Julia 集窗口（可多个） | Mandelbrot |
| **Shift+单击** | 追加一个轨迹点，不限点数；面板可清空全部轨迹 | Mandelbrot |
| **滚轮** | 以光标为中心缩放（每格 1.25×） | 两者 |
| **视窗历史** | 后退/前进或选择历史项，恢复生成参数并重渲染 | 两者 |
| `+`/`−` | 中心缩放 0.5×/2× | 两者 |
| 方向键 | 平移 0.1·span | 两者 |
| `R` | 复位视图 | 两者 |
| 空格 | 播放/暂停动画 | 两者 |
| 工具栏 | 平移/框选缩放/回退/前进/子图/保存 **原样保留** | 两者 |

右键框选的角点先经 `pixel_parts` 转成 Decimal 坐标，再取中心与较大边长；非正方形
选区会扩展较短边以保持方形像素。位移 <4px 的右键操作不触发缩放。左键按下/释放
位移 <4px 且工具栏未激活才算单击；输入框/滑条聚焦时键盘快捷键被 `_key_guard`
屏蔽，避免误触。

`HistoryNavigator` 在每个成功生成的视图完成后入历史。快照包含十进制字符串
`center`、精确 `span`、有效/请求网格 `nx/ny/nx_requested`、实际迭代数与自动/手动
迭代设置、Julia `c`、平滑着色和色图。后退时恢复这些参数并调用同一异步渲染入口，
不复用旧图像；连续主动画/轨迹动画只保留该段最后一帧，避免交互历史被动画帧挤掉。
Julia 历史同时恢复轨迹进度 `t`，五角星仍随恢复后的 $c$ 同步。

---

## 4. 三种动画

- **连续缩放**（主窗口）：中心 = 当前视图中心（可方向键/键入设置），
  每帧 span ×$1.15^{-1}$，迭代数随深度自动增长；span<$10^{-290}$ 自然停止。
  播放经 `StepThread`：工作线程渲染入队，UI 线程取最新帧应用并同步视图输入框；
  共享 `Transport` 的滑条与左右帧端点可定位和回放任意子区间。
- **迭代生长**（主窗口）：先渲染一帧完整逃逸图缓存，第 $k$ 帧把 $>k$ 的值置
  `inf`（`np.where(out<=k, out, inf)`），直观展示「迭代次数从 1 增长到上限」时
  边界如何逐渐显形。缓存以快照为键，视图不变时不重复渲染。
- **Julia 轨迹扫描**（Julia 窗口）：$c$ 沿轨迹 $c(t)$ 移动（$t\in[0,1)$ 循环）。
  轨迹可选：定点 $c$（禁用播放）、单位圆 $e^{2\pi i t}$、直线 $y=x$、实轴
  $-2\to0.25$、**自定义多点轨迹**。自定义轨迹按 Shift+单击顺序连接所有点，
  `polyline_point` 按各段弧长比例定位，再用 Decimal 插值，兼顾视觉匀速与深位
  精度。每帧推进量由「步长 t」设置，默认 $1/240$；例如 0.01 表示约 100 帧一圈。
  进度滑条可 scrub 到所选回放子区间内任意 $t$（`_sync_guard` 防回环）；
  左右端点把归一化进度限制为例如 0.2～0.4，播放在该区间内循环。

自定义轨迹窗口打开后，Mandelbrot 上的黄色五角星随播放/scrub 实时移动；继续
Shift+单击或清空轨迹会同步更新已打开的自定义轨迹窗口。Julia 参数的实部、虚部分别
占固定一行，长坐标只裁切显示，不改变面板高度。

主窗口与 Julia 轨迹动画统一使用 `uiKit.Transport`：第一行为 ⏮ ▶ ⏭ ↺、速度与
fps，第二行为实时滑条和左右回放端点，不显示额外的 N 或“计算中”文字。速度
Spinbox 的 **0 = 计算之间不间隔**。`StepThread` / `async_call` 的忙回调接
`tr.set_busy`，计算时禁用播放、步进、滑条、端点和速度，但保留复位按钮中断。

---

## 5. uiKit 复用与取舍

复用 `kits/uiKit.py` 的 `PlotPane`（Figure+TkAgg+工具栏）、`InfoBox`（状态标签）、
`Transport`（两行动画控制与忙状态）、`StepThread`（计算/UI 线程分离步进）、
`async_call`（一次性异步重算）和 `HelpButton`（统一非模态帮助弹窗）。
渲染一律在工作线程（`async_call`/`StepThread`），UI 线程只 `set_data`+`draw_idle`，
深缩放重算时界面仍响应。视窗历史另用本工具的 `HistoryNavigator`，因为其语义是
恢复完整生成参数，而不是普通动画帧。

---

## 6. 代码结构对照

| 符号 | 位置 | 说明 |
|---|---|---|
| `render(mode,center,span,nx,...)` | `mandelbrot.py` | 统一渲染入口，返回 `(out, meta)`；支持 `backend='auto'` |
| `cuda_info` / `_escape_cuda` | `mandelbrot.py` | 可选 CUDA 检测与 float64 GPU 内核 |
| `auto_iters` / `tier_for` | `mandelbrot.py` | 自适应迭代数 / 三级精度选择 |
| `_escape_f64/_dd/_fixed/_cuda` | `mandelbrot.py` | 逃逸时间内核（活性掩膜） |
| `_two_sum/_split/_two_prod/_dd_*` | `mandelbrot.py` | double-double 无误差变换 |
| `shift_center` / `c_parts` / `grid_offsets` | `mandelbrot.py` | Decimal 平移 / $c$ 字符串对 / 对称网格 |
| `polyline_length` / `polyline_point` | `mandelbrot.py` | 任意多点轨迹的弧长与 Decimal 插值 |
| `JULIA_PATHS` | `mandelbrot.py` | 预设轨迹 $c(t)$ |
| `_self_test()` | `mandelbrot.py` | 50 项断言（后端/点动力学/掩膜一致/深缩放/精度/轨迹） |
| `_Explorer` | `mandelbrotGUI.py` | 画布+视图状态+异步渲染+右键框选/滚轮/键盘基类 |
| `HistoryNavigator` | `mandelbrotGUI.py` | 自定义 Tk 生成参数历史导航，后退/前进/选择后恢复重渲染 |
| `_zoom_about` / `pixel_parts` | `mandelbrotGUI.py` | Decimal 锚点缩放 / 像素保精度取点 |
| `JuliaWindow` | `mandelbrotGUI.py` | 弹出 Julia 窗口 + 可调步长轨迹动画（StepThread） |
| `MandelbrotApp` | `mandelbrotGUI.py` | 主窗口：弹窗/无限轨迹点/五角星同步/连续缩放/迭代生长 |

---

## 7. 自测覆盖（`python mandelbrot.py`，50 项）

CUDA 探测/回退与 NumPy 后端等价性、点动力学（$c=0,-1,-2,0.25,1,3$
的逃逸/有界）、Julia $c=0$ 单位盘、$c=-1$ basilica、平滑/整数掩膜一致、
实轴对称、extent/ny/max_iter/backend 元信息、`auto_iters` 增长与封顶、
`tier_for` 分层、`shift_center` 精度、dd 加/乘对 Decimal 校验、dd vs fixed
同视窗掩膜 ≥95%（$10^{-27}$）、fixed vs float64 ≥98%（$10^{-8}$）、
$10^{-40}$ 定点非平凡、Julia 混合逃逸、$c$ 字符串对等价、预设轨迹、
任意多点折线弧长与按弧长比例插值。视图另有无头冒烟（右键框选/单击弹窗/
无限 Shift 轨迹点/清空轨迹/轨迹播放/scrub/步长/五角星同步/连续缩放/迭代
生长/dd/fixed 深缩放/滚轮/键盘/工具栏保留/面板滚轮路由）。真实 Tk 回归另覆盖
按钮/滚轮/框选历史、手动迭代与网格恢复、$10^{-26}$ double-double 高精度中心恢复、
后退后可见像素完全一致、前进、多个 Julia 窗口历史及自定义轨迹 $c/t$/五角星同步。
