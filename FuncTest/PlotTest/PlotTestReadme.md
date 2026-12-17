# PlotTest 函数绘图测试台

![PlotTest 界面](../../utils/screenshots/PlotTest.png)

*界面截图：函数绘图测试台：选择 sin 函数并生成静态曲线。*

`FuncTest/PlotTest/` 是普通 Manager 工具，与 `FuncTest/TextTest/` 平级。两者只共享
`utils/kits/` 中的 `funcKit` 计算引擎和通用 UI 组件；provider 与视图层各自归属，
不共享 `Core` 或视图层。

## 运行与自测

```bash
python FuncTest/PlotTest/PlotTestGUI.py numpyTest
python FuncTest/PlotTest/PlotTestGUI.py stdLibTest
python FuncTest/PlotTest/PlotTest.py
python utils/kits/testViewKit.py
```

不指定 provider 时默认打开 NumPy；界面顶部按「脚本 → 主类 → 子类 → 函数」选择用例。
依赖 NumPy、SciPy 与 Matplotlib。

## 测试数据

| Provider | 内容 | TextTest |
|---|---|---|
| `numpyTest.py` | NumPy 数学、线性代数、统计、形状、逻辑、聚合等 | 是 |
| `stdLibTest.py` | 36 项真实标准库函数，分 10 类 | 是 |
| `TestTest.py` | 0–10 参数、混合输入、关键字参数、多输出等架构测试 | 是 |
| `ScipySpecialTest.py` | Gamma/Beta、Bessel、椭圆积分、Airy 等 | 否 |
| `ScipyStatsTest.py` | 真实 `scipy.stats` 分布与统计函数 | 否 |

`plotProviders.py` 静态注册全部五个 provider。核心 `PlotTest.py` 只暴露 `PROVIDERS`、
`TOOL_INFO` 与自测，不包含 GUI。

## 参数与输入

参数按函数签名顺序排在可滚动区域，每个参数的含义在鼠标悬停于参数名时以浮动
ToolTip 显示，不占用界面；说明优先读取参数规格和 provider 的元数据，其次解析当前函数 docstring 的参数字段；缺少文档时按输入/标量角色、常见参数名、类型和默认值生成通用说明。切换脚本、主类、子类或函数会随新规格更新，不修改 provider 目录或既有选择状态。标量支持「静态 / 多线 / 子图 / 动图」；数组支持
「静态 / 对照 / 自变量」。多值与动图端点用中英文逗号分隔，`None/True/False/inf`
可直接输入。有限候选参数在静态角色下使用只读 Combobox。

数组生成方式：

- 1D：`linspace/arange/random/randn/randint/ones/ramp`。
- 2D：`random/randn/randint/grid/eye/ones/ramp`。
- `randint` 生成整数，适用于索引与位运算；随机种子保证可复现。
- 一个一维自变量提供 X 轴；两个一维自变量经 `meshgrid` 广播并绘制三维曲面。
- 对照输入只显示输入子图，不自动成为横坐标。

## 输出与绘图

`classify_output` 递归展开 tuple/list/dict，识别标量、一维曲线、二维矩阵与文本。
每个输出可勾选并选择「多线 / 子图 / 动图」角色；复数可按模、实部或虚部显示。

- 单元格包含对照输入、子图参数组合与输出组；静态参数不产生额外图格。
- 布局优先方形，限制单边长度与空位。
- 小矩阵在空间足够时标注数值；大矩阵退回纯热图。
- `PlotPane` 提供 Grid / Legend 开关与 Matplotlib 导航工具。
- 绘图计算在工作线程执行，UI 线程只接收结果；动画由 `StepThread` 推进。
- 「生成测试代码」根据当前函数、输入生成器、参数方案与输出勾选生成可执行脚本。

固定绘图文案使用英文 Times New Roman；坐标轴单位写成 `Name (unit)`。主题预设可
统一字体、背景、网格、曲线线宽与标记大小；工具可通过 `TOOL_INFO['theme'] = False`
选择不参与主题定制。

## 架构与导出

- `FuncTest/PlotTest/PlotTestGUI.py`：普通视图入口。
- `FuncTest/PlotTest/PlotTest.py`：核心与静态注册表。
- `FuncTest/PlotTest/PlotTestCore/plotProviders.py`：PlotTest 专属 provider 注册表。
- `FuncTest/PlotTest/PlotTestCore/*Test.py`：PlotTest 维护的基础与 SciPy 测试 provider。
- `utils/kits/testViewKit.py`：PlotTest/ImgTest 共享的参数、计算与代码生成层。
- `utils/kits/funcTestRender.py`：绘图、输出角色与动画混入。
- `utils/kits/funcKit.py`：中性的规格、输入生成、组合方案与调用引擎。
- `utils/kits/uiKit.py`：主题、UI 控件、`PlotPane` 与异步工具。

Manager 按工具解析顶层静态 import 闭包，同名 provider 使用当前工具 `PlotTestCore/`
中的文件，支持平铺/嵌套互转、单文件导出、文件夹导出和 PyInstaller 打包。
`PlotTestCore/` 在平铺与嵌套布局中保持同名。
