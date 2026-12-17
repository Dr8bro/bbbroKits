# surfaceQuadrics — 二次曲面生成演示

![surfaceQuadrics 界面](../../utils/screenshots/surfaceQuadrics.png)

*界面截图：二次曲面演示：球面的三维绘制与方程读数。*

将二次曲面静态绘图重构为「纯 NumPy 数学核心 + 预设/文案字典 + Tk/Matplotlib 视图」。
重点不是只让曲面逐渐长出来，而是随播放进度同步变化**生成截面、母线/生成曲线、当前点和
方程读数**。首批试点将原单文件拆分为 Core、Dict 和 GUI 三个模块。

参考博客：[通过 Python 绘制九种二次曲面](https://blog.csdn.net/m0_37816922/article/details/120665783)。
保留其曲面目录与连续族思想，但不沿用博客中有缺陷的绘图实现。

## 1. 运行

```bash
python surfaceQuadricsCore.py   # 几何核心自测
python surfaceQuadricsDict.py   # 预设与配置自测
python surfaceQuadricsGUI.py   # 启动 Tk 演示
```

- `surfaceQuadricsCore.py`：几何、校验、`Parameter`/`Preset` 类型、Mesh/Layer/Frame 与
  数学自测；只依赖 `numpy`，不导入 Tk、Matplotlib 或 Dict。
- `surfaceQuadricsDict.py`：`TOOL_INFO`、`PRESETS`/`PRESET_BY_KEY`/`FAMILIES`/
  `SURFACE_KEYS`、`default_params`、界面文案/默认值与错误提示；只依赖 Core。
- `surfaceQuadricsGUI.py`：视图；计算使用 `sq`（Core），预设和文案使用 `cfg`（Dict）。

Core 的 `default_params`、`validate_params`、`equation_residual`、`make_frame` 只接受
`Preset` 实例；字符串 key 先通过 `surfaceQuadricsDict.PRESET_BY_KEY` 解析。视图依赖 Tk
与 Matplotlib，并复用
`utils/kits/uiKit.py` 的 `PlotPane`、`Transport`、`InfoBox`、`StepThread`、`async_call`、
`ParamRow`、`HelpButton` 和 `apply_theme`。视图文件会补齐共享模块路径，可单独启动。

当前核心自测输出：

```text
SURFACEQUADRICS_SELFTEST_OK 643
```

## 2. 曲面目录

共 11 种独立曲面，另含 1 个连续族模式。所有半轴/尺度参数必须为大于 0 的有限值。

| key | 曲面 | 方程 |
|---|---|---|
| `sphere` | 球面 | `x²+y²+z²=r²` |
| `ellipsoid` | 椭球面 | `x²/a²+y²/b²+z²/c²=1` |
| `cone` | 椭圆锥面 | `x²/a²+y²/b²−z²/c²=0` |
| `hyperboloid_one` | 单叶双曲面 | `x²/a²+y²/b²−z²/c²=1` |
| `hyperboloid_two` | 双叶双曲面 | `x²/a²+y²/b²−z²/c²=−1` |
| `elliptic_paraboloid` | 椭圆抛物面 | `z=c(x²/a²+y²/b²)` |
| `hyperbolic_paraboloid` | 双曲抛物面 | `z=c(x²/a²−y²/b²)` |
| `elliptic_cylinder` | 椭圆柱面 | `x²/a²+y²/b²=1` |
| `circular_cylinder` | 圆柱面 | `x²+y²=r²` |
| `hyperbolic_cylinder` | 双曲柱面 | `x²/a²−y²/b²=1` |
| `parabolic_cylinder` | 抛物柱面 | `y²=2px` |
| `family_morph` | 连续族 | `x²/a²+y²/b²−z²/c²=k` |

博客的抛物柱面使用 `y²=2px`，本工具保留该标准形式，`p>0` 为焦准距。抛物面中的 `c`
是高度尺度；取 `c=1` 即博客中的标准方程。

## 3. 生成机制

核心统一采用「截面位置 u + 截面内曲线 v」的参数化。播放进度 `q∈[0,1]` 同时决定 u 和
当前 v；闭合截面使用 `v=2πq`，开放截面使用 `v=sin(2πq)`。已生成网格是完整网格在 u
方向的前缀，而不是把最终曲面简单淡化。

- **球面 / 椭球面**：`θ=πu∈[0,π]`，水平圆/椭圆截面随 z 移动；当前经线绕 z 轴转动，
  已扫过的经线弧段和截面半径跟随进度。球面的 θ 范围包含完整的 0 到 π。
- **锥面**：两条直线母线绕 z 轴旋转，当前截面半径随 `|z/c|` 改变。
- **单叶双曲面**：双曲线母线绕 z 轴旋转，显示当前腰圆截面和两条母线。
- **双叶双曲面**：上、下分支分别参数化，z 的范围从喉圆延伸到 `2c`；禁止区
  `|z|<c√(-k)` 不进入任何开方运算。同一进度同时生成两片，并同时显示上下两个圆环。
- **椭圆 / 双曲抛物面**：`u=x/a`、`v=y/b`，`u,v∈[-1,1]`。x 固定的抛物线截面沿 x
  平移；y 取当前值的对应抛物线母线同步移动。
- **柱面**：椭圆、圆、双曲线或抛物线生成曲线沿 z 轴平移；当前截面、平移后的生成
  曲线、当前点及平移路径同步变化，并保留起始生成曲线作为对照。

颜色含义：蓝色为已生成网格，浅蓝为完整参考，橙色为移动截面，绿色虚线为母线/生成
曲线，红色为当前点。

## 4. 连续族形变

选择「连续族」后显示 k 滑块，范围为 `[-1.25,1.25]`，量化步长 0.01；另有双叶、锥、单叶
三个快捷按钮。

| k | 类型 | 参数化 |
|---|---|---|
| `k<0` | 双叶双曲面 | 显式上/下两支，`|z|≥c√(-k)` |
| `k=0` | 椭圆锥面 | 带符号半径参数化，覆盖上下锥 |
| `k>0` | 单叶双曲面 | `r(u)=√((z/c)²+k)` |

`classify_family(k)` 严格按符号分类；`forbidden_interval(k,c)` 给出双叶禁止区；
`family_radius_squared(z,k,a,b,c)` 在禁止区直接抛出 `ValueError`，不会先开方再屏蔽。
连续族使用覆盖所有允许 k 的固定自动范围，形变时相机范围不跳动。

## 5. 交互与线程

- 曲面族/曲面切换后恢复独立默认参数。
- 数学参数点击「应用参数」或按 Enter 生效；截面数控制 u 方向密度，播放固定 240 步。
- 完整参考网格、生成构造、半透明实体均可独立开关；关闭实体时绘制线框。
- 自动范围根据完整网格计算，关闭后可编辑 x/y/z 六个边界。
- Transport 支持后退、播放/暂停、前进、重置、进度拖动和速度调整；空格播放/暂停。
- k 滑块采用短暂防抖，每次重新计算仍为后台任务。
- 所有数学计算在后台线程执行；Tk 与 Matplotlib artist 更新只在 UI 线程完成。
- `plot_surface` 和线条 artist 可以逐帧重建，但 3D Axes 只在初始化时创建一次。

## 6. 核心接口与快照

```python
import surfaceQuadricsCore as sq
import surfaceQuadricsDict as cfg

preset = cfg.PRESET_BY_KEY['hyperboloid_two']
params = cfg.default_params(preset)  # 只接受 Preset 实例
frame = sq.make_frame(preset, params, progress=0.55,
                      samples=49, v_samples=73)

family = cfg.PRESET_BY_KEY['family_morph']
frame = sq.make_frame(family, cfg.default_params(family),
                      progress=0.4, k=-0.6)
```

字符串 key 先查 Dict，再调用 Core：

```python
import surfaceQuadricsCore as sq
import surfaceQuadricsDict as cfg

preset = cfg.PRESET_BY_KEY['hyperboloid_two']
params = sq.default_params(preset)
frame = sq.make_frame(preset, params, progress=0.55)
```

`Frame` 是冻结 dataclass，包含：

- `full_meshes` / `meshes`：完整参考网格 / 已生成网格；双叶各有上下两个 Mesh。
- `section_layers` / `generator_layers` / `layers`：当前截面、母线、全部构造层。
- `point`、`u`、`v`、`progress`、`count`、`total`：当前状态。
- `equation`、`params`、`k`、`kind`、`readout`：方程与读数。
- `bounds`、`forbidden_interval`、`parameter_domain`：范围和合法定义域。

Mesh/Layer 内的 NumPy 数组均设为只读。`show_full=False` 可省略参考网格以节省视图显示，
但自动范围仍按完整几何计算。`equation_residual()` 可独立检查任意点是否满足对应方程。

## 7. 针对博客缺陷的修正

1. 球面 θ 使用 `[0,π]`，不是博客中过大的角度范围。
2. 双叶不采用 `sqrt(z²+k)` 后掩盖 NaN，而是把 z 限制在合法分支，喉圆处半径精确为 0。
3. 不在播放中反复 `plt.gca(projection='3d')`；整个视图只有一个 Axes。
4. 不生成 JPG/GIF 中间文件；后台计算直接更新内存中的 Matplotlib artist。
5. 不只增长曲面：截面、母线、当前 v、当前点和读数均随进度改变，并有自测强制验证。

## 8. 验证覆盖

聚合入口 `_self_test()` 的 643 项检查包括：

- 11 种曲面在三个进度下的有限网格、方程残差、当前点、有限 bounds 和固定自动范围。
- 每个曲面在三个不同进度下，截面、母线、当前点和读数确实变化，生成网格确实增长。
- 双叶显式两支、中间禁止区、无 NaN、同一高度双圆环。
- 连续族五组正/零/负 k 的分类、残差、分支数和非法 k 拒绝。
- 双叶禁止区逐点拒绝、喉圆零半径、进度夹取、参考开关和不可变快照。
- 11 种独立曲面目录、连续族存在性，以及字符串默认参数、校验和帧生成/残差 API。

Core 自测默认使用本地通用 `Preset` 覆盖全部 12 个引擎，不依赖 Dict 或具体预设目录；
聚合入口向同一套数学回归注入具体 `PRESETS`，保留原有参数配置覆盖。

额外实际启动 Tk 视图检查了全部 11 种曲面、连续族三种符号、后台播放、双叶双截面和
k 滑块；始终只有一个 3D Axes。查看过球面、双叶和连续族截图，窗口高度 860px。
这些是本次本机运行结果，不替代其他操作系统上的 Manager 全量回归。
