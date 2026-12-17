# optTrace — 分类优化算法动态演示

![optTrace 界面](../../utils/screenshots/optTrace.png)

*界面截图：粒子群优化（PSO）在球面函数上搜索：蓝色种群、红星历史最优点、橙色历史最优轨迹、绿叉已知全局最优。*

`optTrace` 是“框架 + 分类算法模块 + Tk 可视化”的优化教学工具。左侧显示目标函数
背景，右侧先选算法分类再选具体算法；底部播放、单步或拖动迭代帧。蓝点是当前种群，
红星是历史最好点，橙线是历史最好轨迹，绿叉是已知全局最优。状态区同时给出迭代号、
真实目标函数评估次数、最优值和**完整维度**的最优坐标。

## 1. 运行

在项目根目录执行：

```bash
D:/anaconda3/python.exe Algorithm/optTrace/optTraceGUI.py
D:/anaconda3/python.exe Algorithm/optTrace/optTrace.py
```

- 视图启动后在工作线程生成默认 PSO / 球函数演示。
- 核心自测最后输出 `OPTTRACE_SELFTEST_OK <count>`。
- 必需依赖只有 NumPy；Tk 视图还需要 Matplotlib、Tkinter 和 Pillow（`uiKit` 使用）。
- SciPy 是可选依赖。导入核心不会导入 SciPy，只有检测可用性或运行 SciPy 分类时才加载
  `scipy.optimize`；未安装时其余 10 种算法完整可用。
- Manager 自动发现本工具，并支持文档、代码统计、单文件/文件夹导出和 exe 打包。

## 2. 文件结构与分类框架

```text
Algorithm/optTrace/
├── optTrace.py                 # 公共 API、目标、注册表、上下文、帧与自测
├── optTraceGUI.py             # Tk/Matplotlib 可视化
├── optTraceReadme.md
└── optTraceCore/               # Manager 可迁移的辅助算法目录
    ├── SwarmOptimizers.py      # PSO / CSO / ABC / WCO
    ├── EvolutionOptimizers.py  # DE / GA / SFLA
    ├── StochasticOptimizers.py # SA / LAPO
    ├── LocalOptimizers.py      # 坐标下降
    └── ScipyOptimizers.py      # 7 种 SciPy 有界非线性优化器
```

新增辅助模块采用 PascalCase，避免与 `numpy`、`scipy` 等第三方包同名；既有工具入口
`optTrace.py` / `optTraceGUI.py` 保持不变，避免破坏现有调用与 Manager 记录。

`AlgorithmSpec` 注册 `key/name/category/kind/optional/description`，`CATEGORIES`
注册分类。视图通过 `algorithms_in_category(category)` 获取候选，核心通过统一
`_RUNNERS` 分派。每个算法模块只依赖 NumPy/stdlib，并接收同一个 `_OptimizerContext`，
因此不会与框架形成循环 import，也能被 Manager 作为独立模块内联导出。

## 3. 算法矩阵

| 分类 | key | 名称 | 类型 | 核心规则 |
|---|---|---|---|---|
| 群体智能 | `pso` | PSO 粒子群 | 种群 | 惯性 0.9→0.4，个体/全局最优引导 |
| 群体智能 | `cso` | CSO 鸡群 | 种群 | 公鸡、母鸡、小鸡分工；每 5 代重排角色 |
| 群体智能 | `abc` | ABC 人工蜂群 | 种群 | 雇佣蜂开发、逆质量概率选择、侦察蜂换源 |
| 群体智能 | `wco` | WCO 世界杯 | 种群 | 球队→国家→大洲竞赛，精英区与随机探索 |
| 进化计算 | `de` | DE 差分进化 | 种群 | `rand/1/bin`，F∈[0.5,0.95]，CR=0.9 |
| 进化计算 | `ga` | GA 遗传算法 | 种群 | 实数锦标赛选择、精英保留、算术交叉、高斯变异 |
| 进化计算 | `sfla` | SFLA 混合蛙跃 | 种群 | 分组后向局部最优、全局最优、随机位置跃迁 |
| 随机搜索 | `sa` | SA 模拟退火 | 单点 | 几何降温与 Metropolis 接受 |
| 随机搜索 | `lapo` | LAPO 闪电附着 | 种群 | 分支传播、尖端因子衰减、固定规模截断 |
| 局部优化 | `coordinate` | CD 坐标下降 | 单点 | 以历史最好点为中心做逐坐标黄金分割 |
| SciPy 非线性 | `lbfgsb` | L-BFGS-B | callback | 有界拟牛顿法 |
| SciPy 非线性 | `powell` | Powell | callback | 有界方向集法 |
| SciPy 非线性 | `nelder-mead` | Nelder-Mead | callback | 有界单纯形法 |
| SciPy 非线性 | `cobyqa` | COBYQA | callback | 有界导数-free 二次逼近 |
| SciPy 非线性 | `cobyla` | COBYLA | callback | 有界线性逼近 |
| SciPy 非线性 | `slsqp` | SLSQP | callback | 序列二次规划 |
| SciPy 非线性 | `trust-constr` | Trust-constr | callback | 信赖域约束优化 |

### 实现约定

- 所有算法使用 `numpy.random.default_rng(seed)`；同配置、同种子逐位复现。
- `evaluations` 只统计真实目标函数调用。SciPy callback 通过 `recorder.observe()` 更新
  历史最好点，但不增加评估计数；最终解若未被 callback 覆盖，则正常计数一次。
- 每个 `Frame` 保存当前位置、位置对应目标值、全局最好位置/值、有界历史最好轨迹、
  迭代号、评估数和算法操作文本；框架校验位置与值一致、最优值单调、边界与维度合法。
- 种群规模限制为 4–256；所有种群算法都使用传入的 `population`。LAPO 每代从
  “父代 + 有限分支”中截断，修复了参考文档中种群无限增长的问题。
- ABC 使用最小化对应的质量概率，不沿用参考文档示例中的错误 `argmax` 选择。
- CSO 按数学规则实现，不沿用参考文档中不一致的构造器代码。
- 最大迭代数核心限制为 1–5000；UI 限制为 600，种群最多 96。
- 轨迹最多 300 点，超过后逐步抽稀历史并保留最新点；任意帧都可反向 seek。

ACO 主要面向 TSP 离散图，GP 需要符号回归数据接口，均不适合直接塞入当前连续目标/
种群帧抽象，因此本期未强行加入。GA 采用实数编码而不是参考文档的二进制编码，以便
直接与连续目标函数和统一边界处理衔接。

## 4. 目标函数表

`OBJECTIVES` 提供独立预设，`objective_spec(name, dim, bounds)` 可创建指定维度或
统一边界的副本；固定维数预设不允许擅自改维。

| key | 公式 | 默认维数 | 默认统一边界 | 推荐全局最优 |
|---|---|---:|---|---|
| `sphere` | `Σxᵢ²` | 2，可扩展 1–32 | `[-5, 5]` | 全零，值 0 |
| `rosenbrock` | `Σ[100(xᵢ₊₁−xᵢ²)²+(1−xᵢ)²]` | 2，可扩展 2–32 | `[-2, 2]` | 全一，值 0 |
| `rastrigin` | `10d+Σ(xᵢ²−10cos2πxᵢ)` | 2，可扩展 1–32 | `[-5.12, 5.12]` | 全零，值 0 |
| `ackley` | `−20e^(−0.2√mean(x²))−e^(mean cos2πx)+e+20` | 2，可扩展 1–32 | `[-5, 5]` | 全零，值 0 |
| `himmelblau` | `(x²+y−11)²+(x+y²−7)²` | 固定 2 | `[-5, 5]` | `(3,2)`，值 0；另有三个等值最优 |
| `sphere3d` | `x²+y²+z²` | 固定 3 | `[-5, 5]` | 全零，值 0 |
| `ellipsoid3d` | `x²+100y²+10000z²` | 固定 3 | `[-5, 5]` | 全零，值 0 |

不提供 `eval` 或任意字符串表达式入口。需要其他目标时，在核心中增加明确、可测试的
数学函数和 `ObjectiveSpec`。

## 5. 二维 / 三维 / 高维渲染

### 5.1 二维目标

- **3D 曲面**：90×90 静态网格只构建一次；种群、最好点和轨迹是常驻 artist。
- **2D 等高线**：静态 `contourf` + 稀疏等值线，颜色上限按 99 分位截断。
- **坐标投影**：二维时仍使用同一目标的等高线背景。

### 5.2 三维与高维目标

默认使用二维坐标切片投影，而不是逐帧重画大型 Matplotlib 3D 伪彩色散点：

1. 用户选择投影 X/Y 坐标对。
2. 未投影坐标固定在推荐最优值；越界时固定为边界中点。
3. 静态背景是该切片上的目标等高线，固定值写在标题中。
4. 种群、最好点和轨迹投影到所选两轴。
5. 状态区始终输出完整维度最好坐标。

“实验性 3D 散点兜底”默认关闭，仅显式开启且维数至少为 3 时使用；它只绘制小型常驻
3D artist，不构建大体量目标伪彩色散点网格。

## 6. 控件与交互

- **分类 / 算法**：分类切换后算法下拉立即过滤；环境提示区显示分类说明、算法规则、
  SciPy 状态和颜色含义。
- **目标 / 维数 / 边界 / 随机种子 / 最大迭代 / 种群规模**：点击“运行 / 重新生成帧”。
- **运行**：工作线程调用 `build_run()` 预计算全部帧；generation token 丢弃过期结果。
- **模式**：`3D 曲面` 仅用于二维；三维/高维自动切到 `坐标投影`。
- **投影 X / Y**：选择相同轴时自动改为下一个不同坐标。
- **Transport**：后退、播放/暂停、前进、重置和拖动 seek；速度 0 表示帧间不等待。
- **快捷键**：空格播放/暂停。
- 播放、单步和 seek 不调用 `fig.clear()`，只更新常驻 artist。

## 7. 核心 API

```python
import optTrace as ot

print(ot.scipy_available())
print([(c.key, [a.key for a in ot.algorithms_in_category(c.key)])
       for c in ot.CATEGORIES])
print([a.key for a in ot.available_algorithms('swarm')])

spec = ot.objective_spec('sphere', dim=3, bounds=(-5, 5))
run = ot.build_run(spec, 'cso', seed=7, max_iter=140, population=24)

first = ot.frame(run, 0)
last = ot.frame(run, len(run.frames) - 1)
reverse = ot.frame(run, 3)
print(last.best_value, last.best_position, last.evaluations)
print(last.positions.shape, last.trajectory.shape, last.operation)
```

`build_run()` 也接受目标配置字典：

```python
run = ot.build_run({'objective': 'sphere', 'dim': 8, 'bounds': (-3, 3)},
                   'de', seed=2, max_iter=100, population=24)
```

`Frame` / `Run` 是 dataclass 快照，核心不依赖 Tk 或 Matplotlib。非法目标、维度、边界、
种子、迭代数、种群和帧索引均抛出 `ValueError`；缺少 SciPy 时运行 SciPy 算法抛出
`RuntimeError`。

新增算法时，在合适的 `optTraceCore` 模块中实现 `run_xxx(ctx)`，使用
`ctx.counted()` 评估、`ctx.record()` 记录、`ctx.finish()` 返回；然后在 `ALGORITHMS`
和 `_RUNNERS` 各注册一次。无需修改视图即可出现在对应分类中。

## 8. 架构与线程边界

| 层 | 文件 | 职责 |
|---|---|---|
| 框架核心 | `optTrace.py` | 目标、分类注册、上下文、帧模型、校验、自测 |
| 分类算法 | `optTraceCore/*.py` | 独立算法实现，只依赖 NumPy/stdlib 与惰性 SciPy |
| Tk/Matplotlib 视图 | `optTraceGUI.py` | 控件、工作线程、静态背景、常驻 artist |
| 共享 UI | `kits/uiKit.py` | 画布工具栏、Transport、StepThread、异步队列、帮助与信息框 |

生成阶段使用 `async_call`，播放阶段使用 `StepThread`。Tk 和 Matplotlib 调用全部发生在
UI 线程。Manager 将 `optTraceCore` 识别为辅助目录，平铺/嵌套时整体迁移，导出时按依赖
闭包复制或内联其中的模块。

## 9. 验证

核心 `_selftest()` 覆盖：

- 七个目标的独立公式参考值、推荐最优点、维度与边界校验。
- 四种原有算法的球函数收敛阈值；六种新增 NumPy 算法的持续改善、固定种群和边界。
- 十七种算法唯一注册、五类完整、同种子复现、帧索引/评估数/最优值单调。
- 三维、八维帧形状，长运行轨迹抽稀，预计算帧反向 seek。
- 非法目标、算法、种子、迭代数、种群、spec 字典和帧索引拒绝。
- SciPy 可用时验证七种优化器的 callback、真实评估计数和收敛改善。

交付前另执行 `py_compile`、真实 Tk 冒烟、Manager 回归和隔离单文件/文件夹导出。
本轮验证还覆盖 17 种算法 × 7 种目标的 136 项矩阵检查、阻断 SciPy 后的 10 种算法回退、
分类切换与无 SciPy 提示、GA/CSO/ABC/COBYQA 实际运行，以及 `optTraceCore` 的隔离
平铺→嵌套→平铺往返。
