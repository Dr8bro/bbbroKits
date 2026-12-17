# graphTrace — 图问题工作台

![graphTrace 界面](../../utils/screenshots/graphTrace.png)

*界面截图：Dijkstra 最短路径动画中途（第 22/29 步）：已确定节点、候选节点与当前松弛边在图上高亮。*

`graphTrace` 是 `pathTrace` 的扩展版，使用纯计算核心与 Tk/Matplotlib 视图，支持最短路径、
旅行商问题（TSP）和最小生成树（MST）。左侧绘图与右侧 InfoBox 始终读取同一个不可变快照；
自定义算法逐步展示真实计算事件，NetworkX/rustworkx 算法明确标记为「结果回放」。

## 1. 运行与自测

在仓库根目录执行：

```bash
D:/anaconda3/python.exe Algorithm/graphTrace/graphTrace.py
D:/anaconda3/python.exe Algorithm/graphTrace/graphTraceGUI.py
```

核心自测最后输出：

```text
GRAPHTRACE_SELFTEST_OK <检查数>
```

三个辅助模块也可单独自测：

```bash
D:/anaconda3/python.exe Algorithm/graphTrace/graphTraceCore/graphTraceGeometry.py
D:/anaconda3/python.exe Algorithm/graphTrace/graphTraceCore/graphTraceCatalog.py
D:/anaconda3/python.exe Algorithm/graphTrace/graphTraceCore/graphTraceBackends.py
```

必需依赖为 `numpy`、`matplotlib`，共享界面组件位于 `utils/kits/uiKit.py`。
NetworkX 与 rustworkx 为可选依赖，未安装时不会出现在 Manager 的缺失环境提示中。
辅助目录 `graphTraceCore/` 会随工具平铺/嵌套迁移并纳入 Manager 导出。

## 2. 三层算法选择

界面依次选择「实现来源 → 任务 → 算法」，后一级选项随前一级联动：

| 实现来源 | 最短路径 | 旅行商 | 最小生成树 |
|---|---|---|---|
| 自定义 | Dijkstra、A*、Bellman-Ford、BFS | 最近邻 + 2-opt、Held-Karp 精确解、Ant Colony / ACO | Kruskal、Prim |
| NetworkX | Dijkstra、A*、Bellman-Ford、BFS | Christofides、贪心回路 | Kruskal、Prim、Borůvka |
| rustworkx | Dijkstra、A*、Bellman-Ford、BFS | 不提供 | Kruskal |

只有环境实际安装了对应库，该来源才可选择。rustworkx 当前版本没有 TSP 接口，因此不列出
TSP 任务；其 A* 必须指定终点，全树模式会自动改用 Dijkstra。图不满足任务或算法要求时，
核心会自动适配图或改用合适算法，并在 InfoBox 显示「自动调整」说明（见 §3.5）。

- **自定义后端**：保留可学习、可逐步前进/后退的真实算法状态。
- **库后端**：直接调用已安装图库求解，再按返回结果逐边回放；不伪造堆、队列、松弛或搜索轮次。
- 库后端回放时 InfoBox 显示后端名称、任务、算法和「结果回放」模式。

## 3. 数据输入、随机生成与绘图风格

「数据输入 / 随机生成」区域明确区分输入数据与绘图风格。输入数据决定算法使用的底层图；
绘图风格只决定画布内容，切换风格不会重新构图或改变边、边权和计算结果。

### 3.1 手写图数据

选择「手写图数据 N/E」后，编辑器每行一条记录，`#` 后为注释：

```text
# 节点：N 名称,x,y（坐标可省略）
N S,0,0
N A,1,1
N B,1,-1
N T,3,0
# 边：E 起点,终点,权重（无权时可省略权重）
E S,A,4
E S,B,2
E A,T,5
E B,T,1
```

简写 `A,B,3` 也表示边。节点名不可重复，边端点必须存在，同一对节点不可重复；
有向图允许 `A→B` 与 `B→A` 两条方向相反的边。未提供坐标的节点按编辑器中的节点顺序
放在圆周上，布局确定且不随播放变化。自环允许；Bellman-Ford 可据此检测负环。

### 3.2 手写坐标点与坐标构图

选择「手写坐标点」后，每行输入 `名称,x,y` 或匿名 `x,y`，中英文逗号和空白均可作分隔符。
匿名点自动命名为 `P1`、`P2`……。两种输入在演示视图中均最多接受 20 个节点/坐标点。

```text
# 五个城市
A,0,0
B,1,2
C,2,1
D,3,3
E,4,0
```

坐标点按所选「坐标构图」方式构造底层算法图：

- **完全图**：所有不同点两两相连。
- **K 近邻**：每个点连接最近的 K 个点，有向图允许单向近邻边。
- **半径图**：两点距离不超过给定半径时连边。

边权直接取欧氏距离 `hypot(dx, dy)`。无论之后选择拓扑图还是散点图，这些边和边权都保持不变。
TSP 需要完全图，MST 需要连通无向图；不满足时核心会自动适配并说明（见 §3.5），不会报错。

### 3.3 随机生成

「随机生成」按钮无需参数：手写图数据模式生成随机坐标、随机连通骨架和额外随机边；
手写坐标点模式只生成随机坐标，再按当前完全图/K 近邻/半径图选项构图。坐标不再固定为圆周，
而是在均匀分布与随机聚类点之间变化，节点数默认为 7~10。

纯函数接口位于 `graphTraceGeometry`，支持 `seed` 或调用者提供的 `random.Random`，便于复现测试：

```python
import graphTrace as pt

points = pt.geometry.random_points(seed=7)
graph = pt.geometry.random_graph(seed=7, directed=False, weighted=True)
```

不传种子时使用独立随机源；生成函数不读取或修改全局随机状态。随机图的骨架在忽略方向后连通，
额外边随机增加；无向图不会重复，有向图允许两个方向分别存在。

### 3.4 拓扑图与散点图

- **拓扑图**：绘制全部图边、边权，以及当前边、前驱/生成树、最终路径/回路和负环等算法覆盖层。
- **散点图**：只绘制节点及算法状态颜色、节点名称（起点/终点标识保留）；不绘制任何边、边权、
  `d`/`key` 距离、前驱/树/路径边、当前边或负环边，也不显示节点间的目测距离。

散点图不会把算法数据改成空图，InfoBox 中的距离、路径和成本等文字状态仍可查看。
切换到散点图时默认开启坐标系；「坐标系」复选框是独立开关，可随时显示/隐藏坐标轴和网格。

### 3.5 方向、边权与自动适配

图不满足当前任务/算法要求时，`build_task_run`（以及 `adapt_graph`）会自动调整图或改用
合适算法，并把每条调整写入 `Run.details['adjustments']`，界面在 InfoBox 的「自动调整」
一行展示，不弹出错误框：

| 场景 | 自动调整 |
|---|---|
| TSP 缺少边/弧 | 自动补全为完全图：有坐标用欧氏距离，无坐标用全源最短路距离，不可达补 1 |
| 有向图运行 MST | 转为无向图；`A→B` 与 `B→A` 合并为一条边，取较小权重 |
| 非连通图运行 MST | 按最小欧氏距离（无坐标时按默认权重 1 成链）补连桥边 |
| 有向图运行 NetworkX TSP | 先转无向图（反向弧取较小权重），再补全完全图 |
| BFS 遇到加权图 | 自动忽略边权，全部边权按 1（跳数）计算 |
| Dijkstra/A* 遇到负权边 | 自动改用 Bellman-Ford |
| rustworkx A* 未指定终点 | 自动改用 Dijkstra 生成全树 |
| ACO 遇到负权边 | 全部边权整体平移 `+(-min w)`，最优回路不变，成本含偏移 |

- TSP 至少需要 2 个节点，两节点回路为 `A→B→A`；缺少的边会按上表自动补全。
- 自定义 TSP 支持有向完全图（最近邻、Held-Karp 与 ACO 使用有向弧，2-opt 仅对无向图执行）；
  NetworkX TSP 适配要求无向完全图，核心会先自动转换。
- 方向与加权控件始终可编辑，不再被禁用或强制改写；最短路径、MST、TSP 均按用户输入构图。
- 底层 `validate_graph(graph, algorithm)` 与 `solve_backend` 仍保持严格校验，
  自动适配只发生在任务调度层；`adapt_graph` 对已满足要求的图幂等（无调整、无说明）。

## 4. 算法与动画语义

### 4.1 最短路径

| 算法 | 边权要求 | 距离含义 | 自定义时间复杂度 |
|---|---|---|---|
| Dijkstra | 非负 | 权重和 | `O((V+E) log V)` |
| A* | 非负 | 权重和 | 与 Dijkstra 同量级，取决于启发式 |
| Bellman-Ford | 可负 | 权重和 | `O(VE)` |
| BFS | 无权 | 最少跳数 | `O(V+E)` |

A* 默认使用节点坐标到终点的欧氏距离。核心检查启发式的一致性与可采纳性；手动启发
可写为 `S=4, A=2, B=1, T=0`、`S:4, A:2, B:1, T:0` 或 `S 4, A 2, B 1, T 0`。
终点留空时 A* 自动使用零启发并生成最短路径树。选择 Dijkstra/A* 但图中存在负权边时，
核心自动改用 Bellman-Ford；选择 BFS 但图带权时自动忽略边权，按跳数计算成本。

自定义算法逐帧展示检查边、松弛、入队/出队、节点确定、轮次结束和最终结果。
Dijkstra/A* 的「已确定」集合不回退；Bellman-Ford 的中间距离和前驱允许重连；
BFS 已发现节点不重复入队。指定终点时仅在终点确定/到达或算法完成后显示最终路径。

Bellman-Ford 若发现从起点可达的负环，将标记 `done=True`、给出错误说明；拓扑图中用深红虚线
标出回溯找到的负环，散点图中仅保留节点状态，不显示虚假的有限路径或负环边。

### 4.2 最小生成树

- **Kruskal**：按边权排序，以并查集判断是否成环，逐条接受/拒绝边。
- **Prim**：维护候选键值和最佳候选边，逐步扩展已选节点集合。
- 两种算法要求连通无向图；有向图自动转为无向图，非连通图自动补连桥边，
  最终树包含 `V-1` 条边，InfoBox 显示边数与总成本。

### 4.3 旅行商问题

- **最近邻 + 2-opt**：从指定起点构造回路，再对无向图执行真实的 2-opt 改进；
  有向图明确跳过反向 2-opt。它是启发式解，不保证全局最优。
- **Held-Karp**：子集动态规划求精确最优回路；为限制指数级内存和时间，最多允许 12 个节点。
- **Ant Colony / ACO**：在有限非负边权完全图上运行真实蚁群搜索。每只蚂蚁从指定起点出发，
  对未访问节点按 `P(i→j) ∝ τ_ij^α · η_ij^β` 概率转移，其中 `η_ij = 1/d_ij`；
  每代先蒸发 `τ ← (1−ρ)τ`，再按回路成本反向强化本代最优与历史最优回路。
  动画逐只展示完整构造回路，并在每代结束展示更新后的只读信息素矩阵。
- 回路必须闭合且恰好访问每个节点一次。InfoBox 显示完整路线与总成本。
  稀疏图会自动补全完全图（按欧氏距离或最短路距离），负权边会整体平移为非负（见 §3.5）。

ACO 默认参数为 24 只蚂蚁、40 代、`α=1`、`β=3`、蒸发率 `ρ=0.1`、沉积强度 `1`、
随机种子 `7`；界面可在该算法下调整全部参数。`alpha/beta` 必须非负，`evaporation` 在
`(0,1)` 内，`deposit` 必须为正；同一种子与参数可复现全部帧。为保持演示响应，最多支持
50 个节点和 500,000 次蚂蚁转移。ACO 是随机启发式，不保证全局最优；需要精确结果时使用
Held-Karp。

## 5. 预设、控件与异步构建

预设包括「网格 3×3」「小型网络」「负边示例」「坐标点示例」和随机图/随机点生成。
算法、来源、任务、起点、终点、方向或输入数据改变后会重新构建。输入方式只切换编辑器格式与
坐标构图控件，点击「应用并计算」后生效。绘图风格切换仅重绘当前快照，不触发重新构建。
终点选择空项表示不指定终点。选择 ACO 后会显示蚂蚁数、代数、`α`、`β`、蒸发率、沉积强度和随机种子输入框。

动画条为「后退 / 播放暂停 / 前进 / 重置」，右侧紧接速度 Spinbox 与 `fps`；
下一行是进度滑条和计算忙标志。速度为帧/秒，0 表示帧间不等待，空格键播放/暂停。
速度 Spinbox 两侧可选配进度范围输入框，供扫描类工具使用。

视图通过 `async_call` 在后台构建，并用 generation 编号丢弃过期结果；计算线程不接触 Tk
或 Matplotlib。全部快照在构建时预计算，播放和反向步进只按索引查表，不在任意两帧间重算。

## 6. 核心接口与文件结构

| 文件/类型 | 职责 |
|---|---|
| `graphTrace.py` | 数据模型、校验、布局、自定义算法、快照、任务调度与自测 |
| `graphTraceGUI.py` | Tk 控件、三级联动、异步构建、播放和 Matplotlib 绘制 |
| `graphTraceCore/graphTraceGeometry.py` | 坐标解析、完全/KNN/半径构图、确定性随机点/随机图与距离矩阵 |
| `graphTraceCore/graphTraceCatalog.py` | 来源/任务/算法目录及可选库探测 |
| `graphTraceCore/graphTraceBackends.py` | NetworkX/rustworkx 原生调用与结果适配 |
| `graphTraceReadme.md` | 使用说明 |

主要接口：

```python
import graphTrace as pt

graph = pt.Graph(
    nodes=('S', 'A', 'T'),
    edges=(pt.Edge('S', 'A', 2), pt.Edge('A', 'T', 3)),
    directed=True,
    weighted=True,
    positions=(('S', 0, 0), ('A', 1, 1), ('T', 2, 0)),
)
graph = pt.validate_graph(graph, 'Dijkstra')
run = pt.build_task_run(
    graph, 'shortest_path', 'dijkstra', source='S', target='T',
    backend='custom')
snapshot = pt.frame(run, index=0)
final = pt.frame(run, index=len(run.frames) - 1)
```

旧接口 `build_run(graph, algorithm, source, target=None, heuristic=None)` 保留，等价于
自定义后端的 `build_task_run(..., task='shortest_path', backend='custom')`。
`adapt_graph(graph, task, algorithm=None, backend='custom', target=None)` 只做同样的
自动适配而不求解，返回 `(调整后的图, 实际使用的算法键, 说明元组)`；`build_task_run`
把说明以 `；` 连接写入 `Run.details['adjustments']`：

```python
sparse = pt.Graph(('A', 'B', 'C'),
                  (pt.Edge('A', 'B', 1), pt.Edge('B', 'C', 2)),
                  directed=False, weighted=True)
adapted, key, notes = pt.adapt_graph(sparse, 'traveling_salesman',
                                     'nearest_neighbor_2opt')
run = pt.build_task_run(sparse, 'traveling_salesman', 'nearest_neighbor_2opt')
assert run.details['adjustments'] == '；'.join(notes)
```

`task` 可取 `shortest_path`、`traveling_salesman`、`minimum_spanning_tree`；
`backend` 可取 `custom`、`networkx`、`rustworkx`。使用库后端时需指定相应 `source/target`：

```python
points = pt.geometry.points_from_text('A,0,0\nB,3,4')
complete = pt.geometry.graph_from_points(points, mode='complete')
mst = pt.build_task_run(complete, 'minimum_spanning_tree', 'kruskal', backend='custom')
tsp = pt.build_task_run(complete, 'traveling_salesman', 'held_karp',
                        source='A', backend='custom')
aco = pt.build_task_run(
    complete, 'traveling_salesman', 'ant_colony', source='A', backend='custom',
    aco=pt.ACOOptions(ants=24, generations=40, seed=7))
```

`Graph`、`Edge`、`Run`、`Frame` 都是冻结数据类。帧中的节点、边、坐标、前沿、路径、
回路和树均为元组；距离、前驱与 details 为只读映射。`Run.frames` 也是元组。

## 7. 自测与导出覆盖

核心自测覆盖：

- 四种最短路径与 Floyd-Warshall 参考结果、前驱树、路径成本、不可达与起点即终点。
- 有向/无向、BFS 跳数、负边、可达/不可达负环与启发式校验。
- 坐标完全图、KNN/半径构图、欧氏边权、距离矩阵，以及随机点/随机图的种子确定性、
  非圆周坐标、连通骨架、无重复边和全局随机状态隔离。
- Kruskal/Prim 的树边数与成本；Held-Karp 与穷举参考比较；2-opt 不优于精确最优。
- ACO 同种子确定性、闭合哈密顿回路、成本一致性、不优于 Held-Karp 精确解、全局最优单调性、
  每代信息素确实变化、不同种子构造不同、有向完全图与非法参数拒绝。
- Held-Karp 节点上限、TSP 至少 2 个节点与 MST 方向/连通性底层校验。
- 自动适配：负权图 Dijkstra/A* 改用 Bellman-Ford、加权图 BFS 忽略边权、稀疏/有向/无坐标/
  含孤立节点图补全 TSP 完全图、两节点 TSP、ACO 负权平移、有向与非连通图 MST 适配、
  NetworkX TSP 有向稀疏图转换、`adapt_graph` 幂等，以及底层 `validate_graph` 仍然严格。
- 已安装 NetworkX/rustworkx 的最短路径和 MST 交叉验证，以及 NetworkX TSP 回路验证。
- 库后端结果回放标签、原始 `Edge` 对象映射与不可变快照。
- 帧总数、计数器、重复构建确定性与文本解析。

Manager 将核心和三个辅助模块同时纳入单文件与文件夹导出。两种导出均可在脱离仓库目录后
导入核心、运行自测和启动视图；可选图库仍按运行环境动态探测。
