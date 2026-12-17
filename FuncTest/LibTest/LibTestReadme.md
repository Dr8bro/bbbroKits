# LibTest 动态库检查台

![LibTest 界面](../../utils/screenshots/LibTest.png)

*界面截图：动态探查 NumPy 模块函数 convolve：勾选 guess_arrays 自动推测试探参数并绘制输入数组曲线。*

`FuncTest/LibTest/` 复用 PlotTest 的函数测试与绘图框架，面向**未知库、未知类、
未知函数**的快速探查。它不维护静态函数注册表，而是在导入目标后按成员和签名
动态生成测试项：

- 库：手写分类 + 环境检测到的全部库，按「库类别 → 库名 → 子库… →（本模块成员）」
  逐级选择，支持自动/手动下钻。
- 模块：`dir()` 枚举公开函数、类和非调用属性。
- 类：自动分组为「构造/实例化」「类/静态方法」「实例方法」「属性」。
- 函数：`inspect.signature()` 读取参数名、默认值、注解和返回注解；读不到签名
  或只有变参时改用 `*args` / `**kwargs` 原始参数。
- 调用：实例方法与属性会自动附带构造参数，先构造对象再读取或调用。
- 返回值：返回对象（含 `__slots__` 实例、ndarray）进入「对象上下文」，可继续
  选择它的可视化成员，代码按调用链生成。

导入库与切换库层级**不会调用任何成员函数**：只有用户在成员选择器里选定成员并
生成参数后，才会以当前参数执行一次探测计算。

## 运行与自测

```bash
python FuncTest/LibTest/LibTestGUI.py
python FuncTest/LibTest/LibTestGUI.py statistics
python FuncTest/LibTest/LibTest.py        # LIBTEST_CORE_SELFTEST_OK 42
python FuncTest/LibTest/LibTestDict.py    # LIBTEST_DICT_SELFTEST_OK 38
python utils/kits/testViewKit.py          # TESTVIEWKIT_SELFTEST_OK 588
python utils/kits/uiKit.py                # UIKIT_SELFTEST_OK 11
```

GUI 也支持把 `.py` 文件路径作为启动参数。「库层级」组自上而下是层级选择器、下钻
模式与深度、「库名 / 文件」行和成员开关；「库名 / 文件」行可直接输入模块名或
Python 文件，回车或点「导入」即异步扫描，「文件…」选择本地 `.py`。导入与切换
层级都会同步回填这一行，因此它既是手动入口也是当前目标的显示。

若 `testViewKit.py` 自测需要 PlotTest 的 provider，请在
`FuncTest/PlotTest/PlotTestCore/` 位于 `PYTHONPATH` 时运行。

## 库层级与下钻

层级由 `LibTestDict.CATEGORIES` 手写分类提供（如「科学计算」下的 numpy 及其子库、
scipy 系列），第一级末尾固定追加 **所有库（当前环境检测到的所有库）**，取自
`libInspector.list_installed_libraries()`（标准库 + 环境顶层包，按名排序）。
包级库的下一层子项首位是哨兵 **（本模块成员）**，表示「就测这个模块本身」，
其后才是该包的公开子模块；叶子模块没有子项。

- 自动模式：选中即按「最大深度」自动补全下级选项，默认 3（类别算第 1 级），
  可在 2–8 之间调整；选中「所有库」后不会自动导入任意库，需再选一个库名。
- 手动模式：禁用深度输入，「下钻」按钮把当前选中项推进到它的第一个子库，
  没有子库时给出状态提示而不改变目标。
- 「库名 / 文件」行与本组同属一个功能：输入模块名或 `.py` 路径即可直接导入，
  层级选择、下钻和导入结果都会回填该行，不再单设「手动导入」分组。

两种模式下都只展开当前选中路径（惰性 spine 树），因此「所有库」的数百个顶层库
不会被逐一导入或扫描。层级控件是 `utils/kits/uiKit.py` 的
`CascadingComboBox`，与 scipyDist、interfere 及 `testViewKit` 的成员目录共用。

## 成员发现

| 范围 | 内容 | 默认显示 |
|---|---|---|
| 模块函数 | `callable` 的模块成员；NumPy `ufunc` 单独标记 | 是 |
| 类 | 构造、类方法、静态方法、实例方法、`property` | 是 |
| 非调用属性 | 模块常量、类数据成员 | 否，勾选「非调用属性」 |
| 私有成员 | 以下划线开头的成员 | 否，勾选「私有成员」 |

切换「非调用属性」「私有成员」会重新扫描当前目标。类实例方法和属性在参数表
中会先出现 `init.*` 构造参数，后面才是方法自身参数。导入完成后成员选择器为空，
状态栏提示「请选择成员以生成参数」。

## 对象上下文

选中类构造、返回对象的函数或属性后，如果结果适合继续观察（ndarray、带
`__dict__`/`__slots__` 的实例），它会自动进入「返回值对象」列表：

- 列表标签形如 `NormalDist() → NormalDist`，即「来源成员 → 类型」。
- 选定对象后出现第二组成员选择器（类别 = 方法/属性，成员 = 该对象的公开成员），
  默认只显示适合可视化的成员，勾选「全部成员」列出 `dir()` 里的全部公开项。
- 调用链显示在下方，代码按链生成，如
  `result = lib.Box(size=2.0).child().area()`；链深最多 3 层，最多保留 8 个对象，
  超出后淘汰最早的对象及其派生成员。
- 清空/重扫（切换库、切换开关、重新导入）会同时清空对象上下文。

## 参数映射

未知签名按以下顺序转成 `funcKit` 的输入或标量参数：

- `np.ndarray`、`NDArray`、`ArrayLike` 注解 → 一维/二维数组输入。
- 名称启发 `x/y/a/data/...` 与 `A/M/X/...` → 一维/二维数组输入；未注解的
  参数默认仍按标量处理，可勾选「未注解参数按数组」启用名称启发。
- `Literal[...]`、`Enum` → 枚举下拉。
- `bool`、`int`、`float`、`complex` → 对应标量控件。
- `str` 或字符串默认值 → 文本参数，`None/True/False` 可输入。
- 列表、元组、字典、集合默认值 → Python 字面量参数，支持
  `None`、嵌套列表、元组和字典；非法字面量会给出参数错误。
- 其余必填参数按名称和默认值兜底；`n/k/order/...` 等常见整数名优先整数。

读不到签名（如多数 NumPy ufunc、C 扩展内建函数）或签名里只有 `*args`/`**kwargs`
时，该成员进入**原始参数模式**：参数表给出 `*args（元组/列表字面量）` 与
`**kwargs（字典字面量）` 两行，调用时展开为 `fn(*args, **kwargs)`，生成的测试代码
同样展开为具体实参，例如 `result = lib.add(1.0, 2.0)`。类实例方法的构造参数仍按
签名生成，只有方法本身读不到签名时才使用原始参数。有正常签名但含变参时，变参不
展开，调用时省略，并在说明里标注「忽略变参」。

参数说明优先使用函数 docstring 的 NumPy/reST、Google 或 Sphinx 参数字段。

## 界面布局

右侧控制栏是 `uiKit.ScrollableFrame`：窗口变矮、分组放不下时自动出现竖向滚动条，
放得下时自动隐藏；滚轮只滚动指针所在的那一层（控制栏或参数表），悬停在绘图区时不
滚动控制栏。参数不再在行下方显示说明文字，改为鼠标悬停在参数名上时由
`uiKit.Tooltip` 浮出；原始参数模式与「忽略变参」的补充说明也追加在对应参数的浮动
说明里，因此「无可用签名」的原因仍然可见。

## 输出与绘图

输出类型优先来自返回注解；无法确定时按曲线输出显示。实际返回值仍由
`funcKit.classify_output()` 分类，标量、曲线、矩阵、文本均可显示。
输出可勾选并选择「多线 / 子图 / 动图」；数组输入可作对照或自变量。
矩阵、复数、随机种子等显示选项与 PlotTest 一致。计算在工作线程执行，
导入库也通过 `uiKit.async_call` 异步完成，避免阻塞 Tk 主线程。

## 测试代码

「生成测试代码」不再经过 provider 模块，而是直接生成目标库调用：

- 模块名：`import <target> as lib`。
- `.py` 文件：`importlib.util.spec_from_file_location` 加载。
- 实例方法/属性：先生成 `obj = lib.Class(...)`，再生成
  `result = obj.method(...)` 或 `result = obj.property`。
- 类/静态方法：直接生成 `lib.Class.method(...)`。
- 对象上下文成员：按调用链内联展开，如
  `result = lib.Wave(amp=2.0).child().sample(k=1.5)`、属性读取
  `result = lib.Wave(amp=2.0).peak`。
- 原始参数成员：`*args` / `**kwargs` 的字面量直接展开成实参列表。
- 输出用 `print(result)`，可直接复制到普通 Python 环境运行。

## 架构与导出

- `FuncTest/LibTest/LibTestGUI.py`：普通视图入口，增加库层级面板与对象上下文面板。
- `FuncTest/LibTest/LibTest.py`：导入入口与 `make_provider()`，转发
  `list_submodules` / `list_installed_libraries` / `module_available`。
- `FuncTest/LibTest/LibTestDict.py`：工具声明、手写库分类 `CATEGORIES`、
  「所有库」标签、哨兵「（本模块成员）」、默认选项（含下钻模式与最大深度）与文案。
- `FuncTest/LibTest/LibTestCore/libInspector.py`：成员扫描、签名转换与原始参数、
  构造/方法/属性包装、返回值对象捕获与调用链代码、模块/子模块/环境库发现；
  `is_raw()` / `spec_note()` 对外暴露原始参数模式与其补充说明。
- `utils/kits/uiKit.py`：`CascadingComboBox` 支持运行期 `set_levels` 改层级、
  `set_labels` 改标签、`auto_expand` 自动补全与「待选下一层」行；
  `ScrollableFrame` 提供滚动条自动显隐的竖向滚动容器与分层滚轮路由；
  `Tooltip` 提供悬停浮出的说明气泡。
- `utils/kits/testViewKit.py`：PlotTest/LibTest/ImgTest 共享的参数、计算、
  输出角色与代码窗口框架；成员目录已改用 `CascadingComboBox`，新增
  `auto_select_on_install`（LibTest 置 `False`，导入 provider 不自动选中成员）；
  控制栏与参数表改用 `ScrollableFrame`，参数说明改用 `Tooltip`。
- `utils/kits/funcKit.py`：中性规格、输入生成、组合方案与调用引擎。

Manager 将 `LibTestCore/` 识别为工具专属辅助目录；单文件导出会内联
`libInspector`、`LibTestDict` 与共享 UI 模块，文件夹导出会平铺同名模块。
动态导入的第三方库与 `.py` 文件不进入导出闭包，保持运行期可替换。
两种导出都已在「无工作区」子进程中实测：导入 `statistics`、选择 `NormalDist()`、
捕获对象上下文并生成调用链代码，同时确认导出文件里没有独立的「手动导入」分组、
「库名 / 文件」行可切换库、控制栏滚动容器、参数行与悬停说明都可用。
