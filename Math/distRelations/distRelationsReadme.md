# 分布关联与对比工具

![distRelations 界面](../../utils/screenshots/distRelations.png)

*界面截图：分布之间的推导关系图与选中分布的 PDF / CDF 曲线。*

依据上传的分布家族图建立的独立工具。它把「**分布之间的推导关系**」与 ScipyDist 的
「**单个分布内部的参数扫描**」分开：前者是图结构，后者是笛卡尔积参数方案，强行合并
会让两种交互都变得拥挤。

运行 GUI：

```bash
python distRelationsGUI.py
```

核心自测（无 GUI）：

```bash
python distRelations.py
```

也可由统一管理台 manager 直接启动。依赖 `scipy`、`numpy`、`matplotlib` 与 `tkinter`。

---

## 1. 数据规模与组织

当前整理 **72 个节点、107 条有向关系**，按 8 个形态组着色：

- 离散计数；
- 正态与抽样；
- Gamma 与 Beta；
- 正半轴；
- 有界与均匀；
- 极值与重尾；
- Logistic 族；
- 其他。

每个节点记录显示名、形态组、可选的 `scipy.stats` 名称和说明。**51 个节点**能映射到
当前 SciPy 并参与数值对比；其余节点仍保留在关系图中，用白色虚线框表示。例如 Zeta、
Beta-binomial、Log gamma、Discrete Weibull 等图中分布当前没有直接对应的 SciPy 实现。

> 图中 Rectangular 是离散矩形分布，因此没有误映射到连续 `uniform`。Gamma-Poisson、
> Wald、Arctangent、Erlang 等节点使用同族 SciPy 实现时，只表示可计算代表，不自动把
> 关系条件换算成 SciPy 参数。

## 2. 四类关系

| 类型 | 图中线型 | 含义 |
|------|----------|------|
| 特例 `special` | 实线单向箭头 | 参数取特定值后成为另一个分布 |
| 变换 `transform` | 实线双向箭头 | 变量代换、求和、取比、取对数等 |
| 极限 `limit` | 虚线单向箭头 | 参数趋向边界时收敛到另一分布 |
| 贝叶斯/混合 `bayes` | 点线单向箭头 | 先验、后验或混合关系 |

每条边保存 `src`、`dst`、类型、英文关系名和中文条件。例如：

- Binomial → Poisson：`n → ∞，p → 0，np=μ`；
- Chi-square → Gamma：`α=n/2，β=1/2`；
- Beta → Arcsine：`α=β=1/2`；
- GEV → Gumbel：`ξ=0`。

箭头方向保留原图的推导方向；邻域查询本身按**无向关联**处理，因此从任一相关节点都能
找到这条边。

## 3. 关系图交互

1. 在「中心分布」选择任意节点；
2. 选择邻域跳数 `0 / 1 / 2`；
3. 选择径向 `radial` 或分层 `layered` 布局；
4. 用四个复选框筛选关系类型；
5. 在关系列表选择一条边，下方说明区显示类型和条件；
6. 若目标节点可计算，它会被自动设为对比 B；
7. 直接点击图中节点，可把它设为新的中心分布。

`neighborhood(focus, depth, edge_types)` 使用广度优先搜索。深度 2 的全邻域可能很大，
视图限制最多 32 个节点：始终保留中心，再按距离和稳定顺序截断，确保界面可读。
`graph_layout()` 是不依赖 networkx 的确定性布局，同样的选择每次得到同样的位置。

## 4. 分布对比

「对比」页签提供 A、B 两个下拉框，只列出可计算的 51 个节点。每个分布自动生成安全的
默认参数，用户可编辑 SciPy 原始参数名，如 `a`、`df`、`loc`、`scale` 等。

下方图绘制：

- 连续分布：PDF 实线；
- 离散分布：整数支撑上的 PMF 竖线与散点；
- 可选 CDF：同色虚线，使用右轴；
- 公共 x 范围：双方 `[0.05%, 99.95%]` 分位范围的并集；
- 混合连续/离散对比时，各自使用正确的 x 网格，PMF 不会在非整数点采样。

参数输入在工作线程求值，结果队列返回 UI 线程；过期请求会被 generation 丢弃。非法参数
会在对比图区域显示错误，点击「应用参数」时还会弹出具体原因。

**静态对比**中，选择关系边只会切换对比对象，不会自动代入关系条件；需要按说明手动
设置 A、B 的参数。

### 极限动态演示

对于可直接用 SciPy 参数表达的极限关系，选中关系后会自动切换到「对比」页签并配置
动画：A 为起点分布，B 为固定的极限目标，PDF/PMF 与可选 CDF 仍使用原来的绘图逻辑。
当前提供 11 条路径：

- Binomial → Poisson：固定 `μ=np=4`，`n: 5 → 300`；
- Negative binomial → Poisson：固定均值 `μ=4`，`n: 2 → 300`；
- Poisson → Normal：`μ: 4 → 100`，目标固定为 `N(100,10²)`；
- Student t → Normal：`df: 5 → 300`；
- Chi-square → Normal：`df: 2 → 200`，目标固定为 `N(200,20²)`；
- Noncentral chi-square/t/F → 对应的中心分布：非中心参数 `δ: 6 → 0`；
- Generalized Pareto → Exponential：`κ: 0.8 → 0`；
- von Mises → Normal：`κ: 10 → 100`；
- von Mises → Standard uniform：`κ: 10 → 0`。

控制条支持播放/暂停、前后单步、回到起点、拖动进度和调整帧率。动画的公共 x 范围由
起点、终点及中间采样点的分位范围并集确定，因此播放时坐标轴不会来回跳动。修改 A/B
选择或点击「应用参数」会退出演示，恢复静态对比。

并非所有极限关系都适合直接动画。例如 Binomial → Normal 通常需要先标准化
`(X-np)/sqrt(np(1-p))`，Geometric → Exponential 需要把 `X` 缩放为 `pX`；当前视图
只绘制原始变量，因此不为这些关系生成会误导的路径。Zipf → Zeta 等目标没有 SciPy
实现时也保持静态说明。

## 5. 程序架构

- `distRelations.py`：纯核心。包含 `NODES`、`EDGES`、关系筛选、邻域搜索、手工布局、
  默认参数、`comparison_data()`、极限动画路径 `demo_args()`/`demo_frame()` 和自测。
- `distRelationsGUI.py`：tkinter 视图。复用 `kits/uiKit.py` 的 `PlotPane`、`InfoBox`、
  `HelpButton`、`Transport`、`StepThread` 与 `async_call`；上图关系图，下图参数对比，
  极限演示在工作线程逐帧计算，UI 线程只负责控件与绘图。
- `distRelationsReadme.md`：本说明。

核心复用了 ScipyDist 的分布描述、分位范围、离散整数网格和 PDF/PMF 求值，但关系图与
对比交互独立，不进入 ScipyDist 的参数角色规划。

## 6. 自测覆盖

`python distRelations.py` 检查：

- 节点、关系、端点和类型完整；
- SciPy 映射存在，所有可计算节点默认参数可解析；
- **全部 51 个可计算节点与 Normal 的默认对比均为有限数值**；
- 邻域距离、节点上限和筛选正确；
- 布局覆盖全部节点；
- 连续与离散对比数据正确；
- 全部 11 条极限演示在起点、中点和终点的曲线均为有限数值，且公共坐标范围固定；
- 二项—泊松路径保持均值不变，t 分布路径自由度递增，非中心路径非中心参数归零；
- 动画进度越界会报错；
- 不可计算节点给出明确错误。

## 7. 如何扩展

在 `NODES` 中增加节点，若当前 SciPy 有直接实现，填写准确的分布名；没有则保持
`scipy=None`。在 `EDGES` 中增加五元组：

```python
(src, dst, kind, label, condition)
```

新增关系应同时给出可读名称和参数条件。若某个节点名与 SciPy 的参数化不同，应在节点
`note` 中说明，不要静默把它当作精确实现。

若新增极限关系可以仅通过 SciPy 参数连续变化演示，可在 `_DEMO_SPECS` 注册 `(src, dst)`：
路径函数接收 `t ∈ [0, 1]`，返回 `(args_a, args_b, 当前参数文本)`，元数据提供 `parameter`、
`start`、`end` 和 `note`。路径必须使用原始变量的可比尺度，不能省略标准化或缩放；注册后还应
在 `_self_test()` 中检查有限曲线、固定范围以及关键参数的变化。
