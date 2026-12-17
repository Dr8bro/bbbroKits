# 工具箱统一管理工具

![manager 界面](../screenshots/manager.png)

*界面截图：工具箱管理工作台中文界面：左侧工具树，右侧分组操作区与实时输出窗格。*

基于 `tkinter + ttk` 的统一管理界面。根目录只保留启动脚本 `start.py`，由它打开
`utils/manager/managerGUI.py` 管理工作台。其余按 `utils/` 分层：
`utils/manager/`（`manager.py` 纯逻辑核心；`managerGUI.py` 入口；
`managerApp.py` App 界面组装/语言/主题/环境/输出轮询；`managerActions.py`
运行、进程、结构、文档与导出操作混入；`managerDialogs.py` AutoScrollbar 与
ThemeDialog；`managerTexts.py` / `managerToolTexts.py` 中英文文案与英文工具简介；
`managerSettings.py` 配置持久化、环境缓存与翻译；`managerConfig.py` /
`managerExports.py` / `managerReadme.md` 数据与文档）、`utils/kits/`（各视图共享的
`uiKit.py` / `funcKit.py` / `funcTestRender.py` / `resourceKit.py` /
`colorKit.py` / `testViewKit.py`）、
`utils/resources/`（外部资源：`imgs/` 图片、`texts/` 文本，工具专属资源可用 `<工具名>/`）。
工具列表**不硬编码**：启动时扫描根目录下各文件夹（`utils/` 除外，避免把基础设施当工具），
从大小写不敏感的 `GUI` 后缀反推工具名、核心与 Readme，并按顶层文件夹分组。
`xxxDict.py` / `xxxDict/` 是可选声明式配置层；有 Dict 时纳入依赖与导出，没有 Dict 时
仍按原「核心 + GUI」方式工作。FuncTest 组下的 `PlotTest`、`TextTest` 与 `LibTest`
也是普通工具，没有共享视图特例。辅助脚本可放入同目录的 `xxxCore` 文件夹，会随工具一起平铺/嵌套迁移并自动
纳入依赖与导出。文件夹改名、工具增删后点
「刷新列表」即可重新载入。功能：运行自测、
启动 GUI、文档预览与默认程序打开、代码统计、工具信息、导出可独立运行的完整脚本或文件夹
（**导出路径持久化记录、失效自动删除，并入左树「已导出工具」组**）、
**用 PyInstaller 打包为 exe（选中/全部）**、**强制关闭/关闭全部正在运行的脚本**、
**进入项目文件夹**、**平铺↔嵌套文件结构调整**。
左侧工具树双击直接启动 GUI，右侧按功能分组（当前工具 / 运行 / 进程管理 /
文档与输出 / 导出 / 列表与结构），下方实时输出窗格；
**每次关闭 manager 时按工具树格式重写本文第一章**。

各工具视图统一通过 `utils/kits/uiKit.py` 的 `apply_theme(root)` 应用浅色 Vista 主题、Times New Roman
字体、统一控件尺寸与 Treeview/Notebook 配色；Matplotlib 默认配色和字体也由该模块统一设置。
视图不再各自实现命名字体设置，一律调用 `apply_theme`（其内部 `setup_fonts` 配置全局
Tk 命名字体，故 Toplevel 子窗口同样生效）。工具专用的科学配色、周期表分区色、Canvas
光路与交互行为保持不变。

「当前工具」右上角的 `English / 中文` 按钮可即时切换全部界面文案、工具简介和状态消息，
切换时保留当前工具选择、运行状态和输出内容。语言选择保存在 `utils/manager/managerConfig.py`，
退出 Manager 时写回，下次启动自动恢复；文档正文与子进程原始输出仍按原语言显示。
旧 `managerConfig.json` 仅在 Python 配置文件缺失时迁移一次，之后不再读取。

运行：

```
python start.py
```

也可直接运行 `python utils/manager/managerGUI.py`；`start.py` 只是把 `utils/manager`
加入 `sys.path` 后调用 `managerGUI.main()`。

核心自测（GUI 后缀与核心逆推、可选 Dict、辅助目录依赖/迁移、两种导出往返、代码统计、exe 打包命令与
产物路径、进程注册表、结构调整沙箱往返、Python 导出记录与旧 JSON 迁移、Readme 同步沙箱）：

```
python utils/manager/manager.py
```

## 1. 工具列表

本章由 manager 关闭时自动写入，格式与左侧工具树一致：
二级标题为各子文件夹与已导出工具；标题下是由 TOOL_INFO 生成的
简介列表，已导出工具下仅列名称与路径。

### Algorithm
- graphTrace  —  图问题工作台：最短路径、蚁群/旅行商与最小生成树，含坐标构图和可选图库后端
- optTrace  —  分类优化算法动态演示：群体/进化/随机/局部/SciPy 与目标轨迹
- sortTrace  —  排序算法演示：六种经典排序的柱状图逐步播放、计数器与状态对照

### FuncTest
- ImgTest  —  ImgTest 图像算法测试台：NumPy/SciPy 滤波、频域、几何与形态学算法
- LibTest  —  LibTest 动态库检查台：按成员与签名快速测试未知库、未知类与未知函数
- PlotTest  —  PlotTest 函数绘图测试台：NumPy/SciPy/标准库测试，曲线、热图与三维绘图
- TextTest  —  TextTest 函数文本测试台：标准库/NumPy/架构测试的结构化文本结果

### Math
- curveTrace  —  曲线生成演示：33 种参数曲线逐点绘制，并显示焦点、切线、滚动圆等构造
- distRelations  —  分布关联与对比：家族关系图、关系条件、邻域探索与 PDF/PMF/CDF 叠加
- dynSys  —  动力系统工具箱：9 个经典混沌与振动模型，动画/相图/庞加莱截面/分岔图
- fourier  —  级数逼近演示：傅里叶/泰勒/勒让德/切比雪夫
- fractal  —  分形曲线演示：Koch/Hilbert/IFS/函数级数等 23 种
- mandelbrot  —  Mandelbrot/Julia 集：可选 CUDA 加速、真无限缩放、多轨迹 Julia 动画
- rot  —  三维旋转演示：双欧拉(12轴序)/轴角/四元数/4x4 + 物体动画
- scipyDist  —  scipy 概率分布演示：PDF 曲线 + 采样直方图，参数多线/子图/动图三方案组合
- surfaceQuadrics  —  二次曲面生成演示：11 种曲面与连续族形变，动态展示移动截面、母线和当前点

### MediaLib
- pdfBox  —  PDF 工作台：预览渲染、范围重组/删除/旋转、文本与图像提取、元数据与加密保存
- wordCloud  —  词云生成工作台：文本/链接 + jieba 分词/关键词 + 蒙版 WordCloud

### Optics
- cavity  —  谐振腔工作台：ABCD 矩阵/高斯模/稳定性图
- crystal  —  晶体光学与偏振：椭球/波片/锥光干涉/马吕斯
- diffraction  —  单帧衍射工作台：四种传播算法+基尔霍夫/透镜傅里叶
- foxLi  —  Fox-Li 腔模迭代动画：矩形/圆形镜，非阻塞迭代
- gain  —  增益与纵模工作台：线型/饱和/纵模频率
- interfere  —  干涉演示：杨氏/洛埃/牛顿环/迈克尔逊/FP 等 11 组
- rateEq  —  激光速率方程工作台：多能级/泵浦/光子数动力学
- raypath  —  几何光线追迹：自定义光学表面/渐晕/世界视图
- spectrum  —  波长颜色与辐射谱：黑体/色度图/六类氢原子线系/加色混合

### Physics
- atomic  —  原子物理演示：能级/跃迁/谱项（Toplevel 多窗口）
- electronCloud  —  电子云绘制：氢样轨道波函数、三维概率采样、截面与径向分布
- gravSim  —  多体引力系统仿真：2D/3D 轨道、三体特解、随机系统与守恒量诊断

### Tools
- codecBox  —  左右格式转换工作台：文本、结构化数据、字节表示、压缩解压与加密解密
- remotePlot  —  TCP 远程绘图：多客户端数据接入、动态图窗、增量刷新与可选三维渲染

## 2. 工具发现 `scan` / `refresh`

`os.walk` 遍历根目录（跳过 `.`/`_` 开头的目录如 `__pycache__`，并整体跳过 `utils/`
基础设施目录），在每个文件夹内按命名约定配对：

- **GUI 入口**：识别 `xxxGUI.py`，后缀比较不区分大小写（例如 `xxxGui.py` 也可发现）。
  为兼容历史文件，仍接受 `View`、`Ani`、`App`、`Window`、`Panel`；同一工具多个入口时
  优先 `GUI`，再按历史后缀顺序选择。管理器位于 `utils/manager/`，随 `utils/` 整体跳过；
- **核心逆推**：优先取同目录 `xxx.py`；否则解析 GUI 的顶层 import，选择带 `TOOL_INFO`
  的本地模块；再尝试大小写不敏感匹配。因而 `demoGUI.py` 可以搭配 `engine.py`，
  文档也可按 GUI 名 `demoReadme.md` 或核心名 `engineReadme.md` 推断；
- **可选 Dict**：同目录存在 `xxxDict.py` 或 `xxxDict/` 时记录到工具元数据 `dict`；
  GUI 正常导入后自动进入依赖闭包和两种导出。Dict 不是工具发现或启动的必需条件；
- **辅助目录**：同目录下含 `.py`、但自身不含 GUI 文件的直接子目录记为 `aux_dirs`，
  结构调整时整体迁移；其中的模块按文件名加入 `LOCAL`，经 import 闭包自动进入统计与导出；
- **文档** `xxxReadme.md`：可选；缺失时工具仍入表，「文档预览」与「查看文档」显示回退提示；
- **分组**：`group` 取相对路径的首段（顶层文件夹，根目录记为「（根目录）」），
  工具树按它建组；`dir` 记录完整相对路径，因此平铺（`Math/三件套`）与嵌套
  （`Math/rot/三件套`）两种布局都能被发现，文件夹名称变化无需改代码。

`refresh()` 重扫并重建 `TOOLS` / `BY_NAME` / `LOCAL`。`LOCAL` 索引工作区内全部
非隐藏 `.py` 模块（含辅助目录与 `utils/kits`，故 `uiKit` / `funcKit` /
`funcTestRender` / `resourceKit` 可参与依赖闭包），再用已发现工具的核心路径覆盖同名项，
因此分类算法文件可以参与依赖闭包。视图的「刷新列表」按钮调用它并重建树、清空选择。

### 2.1 自诉字典 `TOOL_INFO`

每个核心文件顶层内置一个自诉字典，供管理器展示相关信息；首批 Dict 试点也可把同一字典
放在 Dict 顶层，管理器优先读取 Dict，缺失时回退 Core：

```python
TOOL_INFO = {
    'desc': '谐振腔工作台：ABCD 矩阵/高斯模/稳定性图',   # 一行简介（树节点/详情）
    'features': ['ABCD 往返矩阵与 g 参数稳定性', ...],  # 特性列表（详情第三行）
}
```

`read_info(path)` 用 **AST 解析 + `literal_eval`** 读取该字典——不 import、不执行
核心或 Dict 代码，扫描快速且无副作用；字典缺失或非法时回退为空（desc 显示为空串）。
约定：`desc` 必填、`features` 可选；`requires` 可选（第三方依赖模块名列表，供环境
检测，见 §2.1）；`resource_dirs` 可选（整目录共享资源，如 ImgTest 的 `['imgs']`）；
`resources` 可选（逐文件内嵌清单，如 rot 的 `['imgs/earth.png']`、wordCloud 的
`['imgs/maoMask.png', 'texts/maoSelectedWorksVol1.txt']`），见 §5.4。

首批 `curveTrace`、`sortTrace`、`surfaceQuadrics`、`gain`、`electronCloud` 采用
`xxxCore.py`（实现）、`xxxDict.py`（预设/默认值/文案）、`xxxGUI.py`（视图）三层结构。
Manager 优先把 `xxxCore.py` 识别为核心，避免误选含 `TOOL_INFO` 的 Dict；Dict 由 GUI 的
静态 import 进入依赖闭包，`TOOL_INFO` 优先从 Dict 读取。纯 Core 不反向导入 Dict 或 GUI，
工具没有 Dict 时仍按 Core + GUI 正常工作；已完成 Core/Dict/GUI 改造的工具不再保留
旧的 `xxx.py` 兼容入口，运行与导出也不依赖它们。

当前扫描结果：Algorithm（optTrace/graphTrace/sortTrace）、
FuncTest（ImgTest/LibTest/PlotTest/TextTest）、
Math（curveTrace/distRelations/dynSys/fourier/fractal/mandelbrot/rot/scipyDist/surfaceQuadrics）、
MediaLib（pdfBox/wordCloud）、
Optics（cavity/crystal/diffraction/foxLi/gain/interfere/rateEq/raypath/spectrum）、
Physics（atomic/electronCloud/gravSim）、Tools（codecBox/remotePlot）共 32 个工具。
所有视图共享 `utils/kits/` 文件夹内的 `uiKit.py` UI 组件（`setup_fonts` / `apply_theme` /
`PlotPane` /
`InfoBox` / `ParamRow` / `PanelMixin` / `Transport` / `StepThread` /
`async_call` / `linear_cmap` / `pick_cmap` / `axis_label` /
`ScrollableFrame` / `Tooltip`）；`ScrollableFrame` 是控制栏与参数表的竖向滚动容器，
滚动条按内容高度自动显隐，滚轮只作用于鼠标所在的那一层；`Tooltip` 负责悬停浮出的
参数说明，说明文字不再占用行高；`PlotPane` 的导航栏提供 Grid / Legend 图标开关与
ToolTip，Matplotlib 固定文案统一使用英文 Times New Roman，坐标轴单位统一为
`Name (unit)`；provider 名称与用户数据中的中文按原样保留；
FuncTest 组共享 `utils/kits/funcKit.py` 核函数（逆推/生成/调用/归类的通用引擎）；
`utils/kits/funcTestRender.py` 与 `utils/kits/testViewKit.py` 是 PlotTest/ImgTest/LibTest
共享的函数测试视图层。PlotTest 与 TextTest 各自维护 `PlotTestCore/`、`TextTestCore/` 中的
provider 和注册表，ImgTest 维护 `ImgTestCore/`；LibTest 不维护静态 provider，其
`LibTestCore/libInspector.py` 运行时按 dir()/inspect 动态扫描目标库并生成 provider，
库层级用「类别 → 库 → 子库… →（本模块成员）」惰性展开。多级下拉统一为
`uiKit.CascadingComboBox`（支持运行期改层级/改标签、`auto_expand` 自动补全下级与
待选行），testViewKit 的成员目录、scipyDist 与 interfere 的选择器都复用该控件；
这些工具只共享 `utils/kits/`，TextTest 使用独立文本工作台，不继承或导入 PlotTest 绘图模块。
Manager 按工具解析静态依赖，同名 provider 不会跨工具串用；导出时自动打包；带外部资源的工具（如 rot 的 `imgs/earth.png` 贴图、wordCloud 的 `texts/` 文本与 `imgs/` 蒙版）
统一用 `utils/kits/resourceKit.py` 的 `resource_path(文件夹, 文件名)` 定位，见 §5.4；
`raypathGUI` 与 `atomicGUI`
因架构不同（Canvas 世界视图 / Toplevel 多窗口）保留本地控件。
`Transport` 的进度滑条左右可选配无范围限制的 Spinbox（`show_from`/`show_to`）编辑
滑条 from/to，变更经 `on_range` 回调通知视图；四个动画按钮后紧凑排列速度 Spinbox 与固定
`fps` 标签（`tr.speed`，0 = 计算之间不间隔），下一行放进度滑条；`set_busy` 在计算期间
禁用按钮、速度与进度，仅保留复位按钮中断，不显示文字忙标志；`StepThread` /
`async_call` 把重计算放到工作线程、结果经队列回 UI 线程应用，`StepThread(on_busy=...)`
在工作线程忙/闲时回调（fourier/fractal/rot 播放与 rot/fractal 异步重绘已接）。
`mandelbrot` 只用 `PlotPane`/`InfoBox`/`StepThread`/`async_call`，不用 `Transport`
（其交互为滚轮缩放、右键拖动框选、Shift 单击取轨迹点，进度语义与 Transport 不符）。
`scipyDist` 用 `PlotPane`/`InfoBox`/`Transport`/`StepThread`/`async_call`：动图参数
按 `a,b,n` 生成扫描序列；n 是步长绝对值，b<a 时反向，n>abs(b-a) 时 n 为步数。
该工具隐藏 Transport 左右端点，区间由分布参数控制。
`curveTrace` 同样使用这些共享组件：工作线程生成曲线帧快照，UI 线程绘制已生成轨迹、
完整参考轨迹与当前几何构造，支持播放、步进和进度拖动。
`Algorithm` 下的三个工具也复用该结构：`sortTrace` 以持久柱状图展示比较/交换与已排序区间；
`graphTrace` 按「实现来源/任务/算法」三级联动，自定义后端绘制最短路径、TSP 回路和 MST
真实步骤，TSP 含最近邻 + 2-opt、Held-Karp 与逐代信息素更新的蚁群算法；
NetworkX/rustworkx 后端显示结果回放；数据输入支持手写图数据/手写坐标与随机点/随机连通图，
绘图风格独立选择拓扑图或散点图，散点风格保留算法状态着色但不画边和距离标注；
`electronCloud` 用 SciPy 计算氢样轨道波函数，异步生成可复现概率样本，播放时同步更新
三维电子云、截面密度、径向直方图与统计读数；`optTrace` 只在运行配置变化时重建
静态曲面/等高线，播放期间增量更新种群、最优点和有界轨迹。三维及更高维目标默认采用
二维坐标投影并显示完整坐标读数，避免逐帧重建大规模三维伪彩散点。

### 2.1 环境发现与检测 `discover_environments` / `check_env`

Manager 启动后在线程中嗅探 Python 环境：当前解释器始终优先，随后补充 `VIRTUAL_ENV`、
Conda 环境、Windows Python Launcher（`py -0p`）与 PATH 中的 Python，并按真实路径去重。
「进程管理」顶部的环境列表默认选中当前环境，点击 ↻ 可重新嗅探；选择其他环境后，
自测、启动 GUI、依赖检测与 exe 打包均使用该解释器。

某些工具依赖第三方库（如 `scipyDist` 与 `electronCloud` 需 `scipy`）。核心 `TOOL_INFO` 可声明
`'requires': ['scipy', ...]`，`scan` 把它读入工具表。`check_env(t, executable=None)` 返回所选
解释器缺失的模块名列表（空=就绪）：当前环境直接使用 `importlib.util.find_spec`，其他环境
通过一次性子进程查询，避免导入工具代码。`managerGUI` 的「工具信息」操作把依赖检测结果
输出到下方输出窗格；「当前工具」仅保留一行简介与核心/视图文件。
`manager.py` 自测覆盖：环境发现包含且优先当前解释器、路径去重、显式解释器检测、无 requires
视为就绪、已装模块不误报、缺失模块被检出，以及 scipyDist/electronCloud 的声明与检测一致。

## 3. 依赖解析 `deps`

导出前需要知道一个视图运行所需的本地模块。`deps(t)` 从视图源码的**顶层** import
出发做传递闭包：

- `rateEq.py` 在工具核心内实现光速常量、增益线型与纵模展开，不借用 gain 的私有模块；
- `uiKit.linear_cmap` / `pick_cmap` 只接收调用方提供的基色；波长色标由 crystal、
  diffraction、interfere、spectrum 各自 Core 定义，经通用 `colorKit.piecewise_rgb`
  插值，公共层不包含光学语义；
- crystal / diffraction / foxLi / interfere / spectrum 的视图继承通用
  `uiKit.PanelMixin`，共享参数防抖、参数行、下拉框与色条骨架；
  工具自己的演示定义、算法、动画和特殊参数控件仍留在各自目录；
- foxLi / cavity / gain / rateEq / fourier / fractal 只用 uiKit 的控件部分，
  依赖公共组件但不连带其他光学工具；
- rot 的视图使用 uiKit（PlotPane / Transport / InfoBox）与 resourceKit（贴图定位），
  依赖为 rot + uiKit + resourceKit；
  raypath 使用 uiKit 的统一 HelpButton，依赖为 raypath + uiKit；
  atomic 的视图不使用 uiKit，只带各自核心；
- PlotTest 通过 `plotProviders` 静态注册 NumPy、Python 标准库、架构测试及两个 SciPy
  provider；TextTest 通过 `textProviders` 只注册 NumPy、标准库与架构测试。两者都以
  `funcKit` 为计算引擎，TextTest 不继承绘图视图，也不引入 SciPy 专用 provider；
- LibTest 不写静态注册表：`LibTestCore/libInspector.py` 导入目标库或 .py 文件后，
  用 dir()/inspect 枚举模块、类、函数、方法与属性成员，并为选中项即时生成 FuncSpec；
  库层级由 `LibTestDict.CATEGORIES` 手写分类 + 环境检测到的所有库组成，第一级末尾是
  「所有库」，包级库以「（本模块成员）」哨兵停在当前模块；自动模式按最大深度（默认 3）
  补全下级，手动模式用「下钻」按钮推进子库。构造参数以 `init.<名称>` 合成并参与实例方法
  调用；读不到签名或只有变参的成员改用 `*args`/`**kwargs` 字面量；返回对象进入
  「对象上下文」，其成员沿用同一参数表与代码链生成；
- `optTrace.py` 从 `optTraceCore/` 导入五个分类算法模块，这些 PascalCase 模块登记进
  `LOCAL` 后自动进入统计、单文件内联和文件夹导出，不需要为每个辅助模块创建工具入口；
- `graphTrace.py` 顶层平铺导入 `graphTraceCore/` 中的目录、后端与几何模块，三者自动进入
  统计与导出；NetworkX/rustworkx 为动态可选依赖，不写入必填 `requires`；
- `electronCloudGUI.py` 导入 `electronCloudCore` 与声明配置 `electronCloudDict`，
  两者进入依赖闭包；SciPy 是核心必需依赖，通过 Dict 的 `requires` 声明而不作为
  本地模块导出。

## 4. 运行、进程与结构

- **运行自测**：`spawn(t, 'test', executable=None)` 以所选解释器（默认 `sys.executable`）
  `-X utf8 <core>` 在工具目录启动子进程（`CREATE_NO_WINDOW`，stdout 合并 stderr），
  后台线程逐行读入队列，GUI 每 100 ms 抽取追加到输出窗格——不阻塞 UI；结束后状态栏显示退出码。
  按钮位于「进程管理」中。
- **全部自测**：顺序运行全部已发现核心（同样经 `spawn` 登记，可被强制关闭），
  逐个打印末行（`XXX_SELFTEST_OK n`），汇总通过数；失败时打印完整输出。
- **启动 GUI**：`spawn(t, 'gui', executable=None)` 以所选解释器 `DETACHED_PROCESS`
  启动视图，独立进程，
  管理器关闭不影响已启动的工具。PlotTest、TextTest 与 LibTest 分别启动对应的
  `xxxGUI.py`，不追加特殊 provider 参数；PlotTest/TextTest 顶部「脚本」下拉切换静态
  注册的测试数据，LibTest 顶部「库层级」组内的选择器与「库名 / 文件」行切换导入目标。
- **启动环境**：`spawn` 的 `PYTHONPATH` = 根目录 + `deps(t)` 各依赖模块所在目录
  （嵌套布局下公共模块位于 utils/kits，须补路径；平铺导出 bundle
  中依赖已同目录，此项无副作用）。
- **文档预览**：在下方输出窗格显示对应 `xxxReadme.md` 原文；无文档时显示回退提示。
- **查看文档**：调用 `open_readme()`，用系统默认程序打开 Readme 文件；无文档时转为预览回退提示。
- **代码统计**：统计核心、视图及本地依赖模块的总行数、代码行、整行 `#` 注释、空行和
  文件实际字节数，并在下方输出窗格显示对齐的纯文本表格。全局操作中的同名按钮统计全部工具，
  按文件路径去重共享模块，给出总行数、总代码行、总字节数等汇总；不再提供统计导出按钮。
- **工具信息**：把当前工具的目录、简介、核心/视图/文档、特性、依赖检测与主题支持详情
  输出到下方输出窗格；当前工具区域只显示一行简介和核心文件。
- **清空输出**：立即清空下方输出窗格，不影响后台任务后续追加输出。
- **刷新列表**：`mg.refresh()` 重扫文件夹并重建树（运行中禁用），
  状态栏显示工具总数。

### 4.1 进程管理（强制关闭 / 关闭全部）

`spawn` 启动的每个子进程（自测与 GUI 均含）都经 `track(popen, name, kind)` 登记进
`RUNNING` 注册表；`_prune()` 用 `poll()` 剔除已退出者，故列表只含活进程。

- `running()` 返回活进程快照；`kill(entry)` 对其 `terminate()`；`kill_all()`
  终止全部活进程并返回个数。
- 视图「进程管理」组：只读下拉框列出 `name [kind] pid…`（每 500 ms 随注册表刷新，
  进程退出后自动从列表移除），「强制关闭」终止选中项；其右侧「关闭全部」
  先弹确认框再 `kill_all()`。两者都在输出窗格留痕、状态栏提示。
- 「全部自测」改走 `spawn + communicate`，因此批量自测期间也能从下拉框强制关闭
  某个卡住的自测子进程（被关闭者计为失败）。

### 4.2 文件结构调整（平铺 ↔ 嵌套）

「子文件夹/三件套」为平铺；「整理为项目文件夹」把每个工具移入
`子文件夹/工具名/` 形成「子文件夹/项目文件夹/三件套」，「还原为平铺」反向移回。
若工具存在 `xxxDict.py` / `xxxDict/`，它作为可选第四件随核心、GUI 与文档一起迁移。
PlotTest、TextTest、ImgTest、LibTest 按普通工具规则处理：三件套与各自的
`PlotTestCore/`、`TextTestCore/`、`ImgTestCore/`、`LibTestCore/` 一起迁入项目目录。工具专属 Core
目录在平铺与嵌套布局中保持同名，不再使用通用 `Core/` 或 `Core_<工具名>`；核心、GUI、
Dict 与辅助模块中的路径补丁同步改写。辅助目录归属由核心/GUI 的静态导入或路径声明识别。

- `restructure(t, nested)`：移动核心/GUI/文档以及可选 Dict，并把所属辅助脚本目录
  （如 `optTraceCore/`、`PlotTestCore/`）整体迁移；目标已存在同名文件或目录时抛
  `FileExistsError` 拒绝覆盖；移动前按目标深度改写视图的
  `sys.path.insert(0, …parent… / 'kits')` 补丁行（`_SYS_PATH_RE` 匹配任意深度、
  `_with_depth` 重写到目标层数：平铺 2 个 `.parent`、嵌套 3 个，并保留尾随
  ` / 'kits'` 段），保证视图在两种布局下都能 import `kits/` 内共享模块。
- `restructure_all(nested)`：逐工具调用并跳过已在目标布局者，
  结束后 `refresh()` 重扫，返回移动的工具名列表。
- 视图按钮先弹确认框说明目标布局与影响，成功后重建树、清空选择并在输出窗格列出
  移动清单；运行中（busy）禁用。
- 两种布局都被 `scan` 天然支持（§2），导出时 `_strip_view_patches` 用同一正则剥除
  任意深度的补丁行，故结构调整不影响单文件/文件夹导出。

### 4.3 进入文件夹与关闭时 Readme 同步

- **进入项目文件夹**：资源管理器打开所选工具的目录（`reveal`，`os.startfile`）；
  选中「已导出工具」记录时打开捆绑文件夹本身或单文件所在目录。
- **关闭时同步 Readme**：`WM_DELETE_WINDOW` 走 `on_close` → `sync_readme()`：
  先 `prune_exports()`，再把 `managerReadme.md` 自 `## 1.` 起至下一个 `## ` 之前
  的第一章替换为 `_readme_chapter()`——二级标题为各子文件夹（group）与
  「已导出工具」，标题下是与左树同格式的 `- 名称  —  简介` 列表（简介取自
  TOOL_INFO），已导出工具下仅 `- 名称 (单文件/文件夹)  —  路径`；其余章节不受影响。

## 5. 导出完整脚本

「导出单文件」「导出文件夹」「打包选中为 exe」「全部打包 exe」合并在一个「导出」
GroupBox 中。两种导出模式的产物均不依赖工作区目录结构（通常仍需 numpy / matplotlib，
scipyDist 与 electronCloud 另需 SciPy，rot 另需 Pillow）。导出成功后 `record_export` 把路径写入 `utils/manager/managerExports.py`
（同路径覆盖旧记录），左树「已导出工具」组随之显示（名称+类型+路径）；启动、刷新列表与关闭时
`prune_exports` 检测路径失效即删除记录并立即落盘。数据文件通过 AST 字面量解析，不执行其中代码；
旧 `managerExports.json` 仅在 Python 记录文件缺失时迁移一次。

### 5.1 单文件 `export_single`

把所需核心、公共模块（`uiKit`、`colorKit`、
`funcKit`/`funcTestRender`/`testViewKit`）及辅助算法
模块的**源码原样**塞回一个 `.py`，视图代码附后。直接拼接会让多个模块的同名私有符号（`_self_test`、
`_g`、`_ax` …）互相覆盖，故每个模块包进一个闭包工厂；
`_ordered_deps` 先按依赖关系排列内联与注册顺序，保证 provider 执行时 `funcKit` 已注册：

```python
def _ns_interfere():
    __name__ = 'interfere'
    # interfere.py 源码（缩进一级，去掉 __main__ 自测守卫）
    ...
    return dict(locals())

def _register(_name, _ns):
    _m = _types.ModuleType(_name)
    _m.__dict__.update(_ns)
    _sys.modules[_name] = _m
    return _m

interfere = _register('interfere', _ns_interfere())
```

要点：

- 核心函数引用本模块常量（如 `planck` 用 `H_PLANCK`）时，这些名字是外层工厂函数的
  局部变量，Python 以**闭包单元**解析——各模块命名空间天然隔离，无需改名；
- 工厂显式绑定本模块的 `__name__`，保证 `sys.modules[__name__]` 等 provider 自注册/解析
  逻辑仍指向正确模块；返回 `dict(locals())` 注册为真实模块对象后，视图的
  `import interfere as itf` / `from uiKit import Transport` **原样保留**即可命中 `sys.modules`；
- 核心的 `if __name__ == '__main__': _self_test()` 守卫被剥除（否则在合并文件里
  `__name__` 为 `__main__` 会误触发自测）；视图自己的 `__main__` 入口保留，
  导出文件 `python xxx_standalone.py` 直接打开 GUI；
- 视图的 `sys.path.insert(0, …parent.parent)` 补丁行与随之失效的 `import pathlib`
  一并去除；
- PlotTest/TextTest 的全部已注册 provider 由静态 import 闭包确定，单文件按
  `funcKit → provider → 注册表 → 核心` 顺序内联，不写 provider 白名单，也不扫描兄弟目录。
- LibTest 单文件把 `funcKit`、`libInspector`、`LibTestDict` 与入口一并内联，动态扫描
  在导出环境中照常工作（目标库由用户运行时输入）。

### 5.2 文件夹捆绑 `export_bundle`

在目标位置建 `<name>_bundle/`，平铺复制核心 + 共享模块 + 视图（readme 存在时一并
复制）；仅去除视图的 sys.path 补丁行（共享模块与视图同级，import 直接可用），其余
import 不动。PlotTest 复制全部五个绘图 provider，TextTest 复制三个文本 provider；
两者都带对应注册表、`testProviders`、`testViewKit` 与共享引擎，适合想继续分文件维护
的场景。LibTest 复制 `LibTestCore/`、`LibTestDict.py`、`testViewKit` 与共享引擎。

### 5.3 打包为 exe（`spawn_exe` / PyInstaller）

「打包选中为 exe」「全部打包 exe」两个按钮调用 `spawn_exe(t, out_dir, executable=None)`：
先 `export_single` 生成自包含单文件，再以其为入口跑所选解释器的
`python -m PyInstaller --onefile --windowed`，产物 `exe_path(name, out_dir)`（Windows 带 `.exe`）。

- **环境检测**：`exe_ready(executable=None)` 判断所选解释器（默认 `sys.executable`）是否装了
  PyInstaller；当前环境直接 `find_spec`，其他环境通过子进程检查。视图在打包前检查，
  缺失时弹「缺少 PyInstaller」提示，不启动子进程。
- **单文件 + 无控制台**：`--onefile --windowed`，`--distpath` 直接输出到所选目录，
  `--workpath`/`--specpath` 落在 `<name>_build` 与同名目录，避免污染工作区。
- **进程登记**：打包子进程经 `track(popen, name, 'exe')` 登记进 `RUNNING`，可在「进程
  管理」下拉框强制关闭；输出逐行进队列，不阻塞 UI。
- **记录产物**：退出码 0 且 exe 存在时 `record_export(name, 'exe', exe)`（左树「已导出
  工具」新增 `exe` 类型，`KIND_LABEL` 含 `'exe': 'exe'`），并即时重建树。
- **全部打包**：顺序遍历 `TOOLS`，逐个 `spawn_exe + communicate`，统计成功数，逐个记录。

### 5.4 工具资源规则（`utils/resources` / `resourceKit`）

资源统一放在 `utils/resources/`，按类型分目录：`imgs/` 存放全部图片（`lena*.tif`、
`cameraman.tif`、`house.tif`、`mandrill*.tif`、`earth.png`、`mao.png`、`maoMask.png`），
`texts/` 存放全部文本（`maoSelectedWorksVol1.txt`、`maoSelectedWorksFull.txt`，后者仅作存档）。
工具仍可拥有 `utils/resources/<工具名>/` 专属目录。视图只调用
`resourceKit.resource_path(文件夹, 文件名)` 取路径（如
`resource_path('imgs', 'earth.png')`、`resource_path('texts', 'maoSelectedWorksVol1.txt')`、
`resource_path('imgs', 'maoMask.png')`），绝不拼工作区绝对路径：

- wordCloud：预设文本经 `resource_path('texts', preset['text'])` 载入，蒙版经
  `resource_path('imgs', preset['mask_file'])`（`maoMask.png`）载入；
- rot：默认球体贴图经 `resource_path('imgs', 'earth.png')` 载入；
- ImgTest：`TOOL_INFO.resource_dirs = ['imgs']`，`available_images()` 递归扫描
  `utils/resources` 中的图片；`funcKit` 的 `imgs/...` 输入路径按首段拆为
  `resource_path('imgs', 'lenaGray256.tif')` 一类调用。

导出时由 `resource_entries(t)` 汇总三类资源键：工具专属目录 `<工具名>/…`、
`TOOL_INFO.resource_dirs` 声明的共享目录整体 `<目录名>/…`（如 ImgTest 整个 `imgs/`）、
`TOOL_INFO.resources` 逐文件声明的键（如 rot 的 `imgs/earth.png`、wordCloud 的
`imgs/maoMask.png` 与 `texts/maoSelectedWorksVol1.txt`）。Manager 据此自动处理三种导出：

- **文件夹导出** `export_bundle`：把每个资源键复制为 `<bundle>/resources/<key>`，与代码
  平铺共存，`resourceKit` 从同级 `resources/` 命中；
- **单文件导出** `export_single`：`_resource_payload` 把每个资源 Base64 内嵌为
  `_tk_atomic_resources.RESOURCES = {'<key>': '<base64>'}`，键与 `resource_path` 拼出的
  `文件夹/文件名` 一致；
- **exe 打包**：入口是内嵌资源的单文件，故随 `export_single` 一并带上资源。

`resourceKit.resource_path` 的解析顺序：环境变量 `TKATOMIC_RESOURCE_ROOT` →
frozen exe 目录 → `sys.argv[0]` 目录 → 各候选 `resources/`（含仓库 `utils/resources`）
→ Base64 内嵌（按需还原到临时缓存 `tempfile/tkAtomicResources`）。找不到时返回仓库规范
路径 `utils/resources/<key>`，由调用方用 `is_file()` 判断并回退。新工具接入资源只需把
文件放进 `imgs/` 或 `texts/`（或自己的工具目录），在 `TOOL_INFO` 声明 `resource_dirs` /
`resources` 并在视图调用 `resource_path`，Manager 无需改动。

## 6. 代码结构对照

| 模块 | 位置 | 说明 |
|---|---|---|
| `scan` / `refresh` | manager.py | 文件夹扫描发现工具、重建 TOOLS/BY_NAME/LOCAL |
| `read_info` | manager.py | AST 读取核心顶层 TOOL_INFO 自诉字典 |
| `deps` / `_ordered_deps` | manager.py | 本地依赖闭包 + 导出时的拓扑内联顺序 |
| `spawn` | manager.py | 自测（捕获输出）/ GUI（独立进程）子进程，登记进 RUNNING |
| `track` / `running` / `kill` / `kill_all` | manager.py | 进程注册表与强制关闭，见 §4.1 |
| `restructure` / `restructure_all` | manager.py | 平铺↔嵌套移动三件套与辅助目录 + sys.path 深度改写，见 §4.2 |
| `reveal` / `on_close`→`sync_readme` | manager.py / managerActions.py | 进入文件夹 / 关闭时同步 Readme，见 §4.3 |
| `readme_text` / `open_readme` | manager.py | 读取文档 / 用系统默认程序打开 Readme |
| `code_stats` / `code_stats_text` / `code_stats_markdown` / `export_code_stats` | manager.py | 核心、视图与本地依赖的纯文本/Markdown 代码统计及导出 |
| `all_code_stats` / `all_code_stats_text` / `all_code_stats_markdown` / `export_all_code_stats` | manager.py | 全局唯一文件汇总、总行数与总字节数统计 |
| `export_single` / `export_bundle` | manager.py | 两种导出，见 §5 |
| `exe_ready` / `exe_path` / `_exe_argv` / `spawn_exe` | manager.py | PyInstaller 打包 exe（单文件+无控制台），见 §5.3 |
| `record_export` / `load_exports` / `prune_exports` / `save_exports` | manager.py | 导出记录持久化与失效清理（含 exe），见 §5 |
| `_strip_view_patches` / `_SYS_PATH_RE` / `_with_depth` / `_MAIN_GUARD` | manager.py | 任意深度 sys.path 补丁剥除/重写 / 自测守卫正则 |
| `App` | managerApp.py | 界面组装、工具树（group 分组+已导出工具组）、语言/主题切换、环境列表、输出轮询与选择状态；继承 `AppActions` |
| `AppActions` | managerActions.py | 运行自测/全部自测、启动 GUI、进程强制关闭、结构调整确认、进入文件夹、文档预览/默认程序打开、工具信息、代码统计、导出单文件/文件夹、exe 打包、关闭写 Readme |
| `AutoScrollbar` / `ThemeDialog` | managerDialogs.py | 自动显隐滚动条与主题预设/自定义主题设置对话框 |
| `ZH` / `EN` | managerTexts.py | Manager GUI 中英文界面文案 |
| `TOOL_EN` | managerToolTexts.py | 工具英文简介与特性 |
| `load_language` / `save_config` / `environment_cache` / `translate` | managerSettings.py | 语言与配置持久化、环境列表缓存、文案翻译；并负责把 kits 与 manager 目录加入 `sys.path` |
| `main` | managerGUI.py / start.py | 创建 Tk 根窗口并启动 `App`；根目录 `start.py` 为统一启动入口 |
| `uiKit.py` | utils/kits/ | 各视图共享 UI 组件（见其模块 docstring） |
| `colorKit.py` | utils/kits/ | 与领域无关的分段颜色插值 |
| `funcKit.py` | utils/kits/ | PlotTest/TextTest/LibTest 共享核函数：逆推/生成/调用/归类（见其模块 docstring） |
| `funcTestRender.py` | utils/kits/ | PlotTest 共享渲染：二维/三维绘图、输出角色、动画、矩阵标注与代码生成 |
| `testViewKit.py` | utils/kits/ | PlotTest/ImgTest/LibTest 共享参数表、异步计算、绘图与代码生成视图层 |
| `plotProviders.py` / `textProviders.py` / `imgProviders.py` | FuncTest/PlotTest/PlotTestCore/ / FuncTest/TextTest/TextTestCore/ / FuncTest/ImgTest/ImgTestCore/ | 三个工具各自的静态 provider 注册表 |
| `libInspector.py` | FuncTest/LibTest/LibTestCore/ | dir()/inspect 动态成员扫描、子库与环境库发现、FuncSpec 生成、返回值对象上下文与调用链代码（LibTest 专属核心） |
| `themeKit.py` / `themeConfig.py` | utils/kits/ | 主题预设、质朴主题、自定义主题与 Python 字面量配置持久化 |
| `codecBox.py` / `codecBoxGUI.py` | Tools/codecBox/ | 分类编码、结构化数据、压缩与二进制转换工具 |
| `remotePlot.py` / `remotePlotGUI.py` / `remotePlotCore/` | Tools/remotePlot/ | TCP 协议、并发数据服务、后台渲染与动态图窗界面 |
| `resourceKit.py` | utils/kits/ | 工具外部资源统一定位与 Base64 内嵌还原，见 §5.4 |
| `resource_entries` / `_resource_payload` / `_embedded_resource_code` | manager.py | 工具目录、共享目录与显式资源清单汇总，捆绑复制与单文件内嵌，见 §5.4 |
| `_replace_path` | manager.py | 文件夹导出改名遇 Windows 短暂占用的退避重试 |

## 7. 自测覆盖（`python utils/manager/manager.py`）

- 扫描发现工具、核心/视图齐全、自诉字典 desc 齐全、manager/uiKit/funcKit 不入表、
  group 为顶层文件夹；
- **文件夹变化探针**：临时新建 `scanprobe/`（probe.py + probeGUI.py）应被发现
  （含 desc/features、readme 缺失回退），补 readme 后识别，删除目录后工具消失；
- **GUI 后缀与 Dict 探针**：`demoGUI.py` 反推异名核心 `engine.py` 与 `demoReadme.md`，
  辅助模块 `helper.py` 进入依赖闭包；改为 `demoGui.py` / `demoGUI.py` 仍能发现；
  随后添加 `demoDict.py`，验证有 Dict 时被识别并进入依赖闭包，无 Dict 时工具照常工作；
- **进程注册表**：休眠子进程经 track 登记后出现在 running，kill 后退出并出表；
  两个休眠子进程 kill_all 全部退出；
- 依赖解析：所有 Optics 工具不跨借其他工具私有模块；rateEq 的纵模机制内聚在自身核心；
  interfere / spectrum 含 colorKit+uiKit；foxLi 不含 spectrum 且使用通用 PanelMixin；
  rot 含 uiKit+resourceKit；raypath 含 uiKit；PlotTest/TextTest 均为 FuncTest 下普通工具，
  静态依赖含注册表、标准库 provider、funcKit/uiKit/testViewKit；PlotTest 含全部五个 provider，
  TextTest 不含 SciPy 专用 provider，单文件顺序先 funcKit 再 provider/注册表/核心；
  LibTest 为 FuncTest 下带可选 Dict 的普通工具，动态检查核心 libInspector 归 LibTestCore，
  依赖含 LibTestDict/libInspector/funcKit/uiKit/testViewKit，导出顺序先引擎后动态核心与入口；
  electronCloud 位于 Physics，依赖 electronCloudCore/electronCloudDict/uiKit，Dict 中 requires 含 numpy/scipy；
  codecBox 位于 Tools，依赖 codecBox/uiKit/themeKit，YAML/TOML 保持可选；
  remotePlot 位于 Tools，依赖 remotePlot/remoteProtocol/remoteServer/remoteRenderer/uiKit/themeKit，
  必需 NumPy/Matplotlib，PyVista 为可选三维后端；
- **资源布局**：`utils/resources/imgs` 与 `texts` 目录存在且旧 `rot`/`wordCloud`/`_archive`
  目录已移除；wordCloud 内嵌键为 `imgs/maoMask.png` + `texts/maoSelectedWorksVol1.txt`，
  rot 为 `imgs/earth.png`，ImgTest 共享 `imgs` 目录且含 `imgs/earth.png`；
- 导出往返（spectrum / rateEq / gain / rot / fourier / sortTrace / graphTrace / optTrace /
  electronCloud / PlotTest / TextTest / ImgTest / LibTest / codecBox / remotePlot 十五代表，缺失时取前两个工具）：单文件 `py_compile` 通过、
  核心自测守卫无残留、视图 `__main__` 入口保留；内嵌资源键与声明清单一致；
  PlotTest/TextTest 不写 provider 白名单；LibTest 单文件内联动态检查核心与字典；
  捆绑文件夹文件集合与依赖一致（readme 可选、有资源时含 `resources/` 且逐文件复制）、视图可编译；
- **代码统计**：覆盖核心、视图及本地依赖，逐行分类与实际文件字节合计正确；文本框纯文本
  与 Markdown 导出格式不同，全局统计共享文件只计一次并包含总代码行数与总字节数；
- **exe 打包命令**（仅校验命令构造，不实际跑 PyInstaller 以免拖慢自测）：`exe_ready`
  返回布尔、`_exe_argv` 用当前解释器 `-m PyInstaller`、含 `--onefile --windowed` 与
  `--name <工具>`、`--distpath` 指向 out_dir 且入口单文件收尾、`exe_path` 产物名带
  扩展（Windows `.exe`）；
- **结构调整沙箱往返**（临时目录内，不动真实工作区）：平铺探针整理为嵌套后
  dir/group 正确、辅助目录 `pbCore/` 随工具迁移且依赖可见、视图 sys.path 改写为
  3 个 `.parent`、嵌套单文件导出剥除补丁且可编译；还原平铺后辅助目录保持独立，
  sys.path 回到 2 个 `.parent`；
- **导出记录 / Readme 同步沙箱**：record_export 落盘 Python 字面量；sync_readme 替换第一章
  （分组标题+自诉简介、后续章节保留）、已导出工具列名称与路径；路径失效后
  sync 删除记录与标题；load_exports 空表往返。
