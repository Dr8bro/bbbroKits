# TextTest 函数用例与结构化结果

![TextTest 界面](../../utils/screenshots/TextTest.png)

*界面截图：结构化文本结果视图：按用例列出参数、耗时、选中输出与异常信息。*

`FuncTest/TextTest/` 是独立设计的普通 Manager 工具。它不继承 PlotTest 的参数视图，
不导入 `testViewKit` / `funcTestRender`，不创建 Matplotlib Figure、Transport 或动画循环。

## 运行与自测

```bash
python FuncTest/TextTest/TextTestGUI.py stdLibTest
python FuncTest/TextTest/TextTest.py
python FuncTest/TextTest/TextTestCore/stdLibTest.py
```

只依赖 NumPy 与通用 UI 组件。界面按「脚本 → 主类 → 子类 → 函数」选择真实函数，
按 F5 异步执行。

## 工作流

1. 选择测试脚本、主类、子类和函数。
2. 为数组输入设置生成方式、点数/形状、范围与随机种子。
3. 标量参数选择「固定值」或「组合用例」。组合值用中英文逗号分隔，多个组合参数
   取笛卡尔积；`None/True/False/inf` 可直接输入。列表/元组参数作为一个完整参数值。
4. 勾选需要检查的返回项，执行全部用例。
5. 查看、复制或保存结构化结果；也可生成独立测试代码草稿。

一次运行只生成一份输入数组，全部用例复用，保证比较条件一致。组合上限 4096，
防止误输入导致笛卡尔积失控。

## 结果格式

每个用例包含参数标题、调用耗时、选中输出与异常信息；报告末尾统一列出实际输入。

- 标量、字符串和布尔值完整显示。
- 复数保留原值，不转换为模。
- 数组显示 `shape/dtype/size`、前 16 项、有限值数量，以及最小值、最大值、均值和标准差。
- tuple/list/dict 按层级展开；返回结构递归分类，输出名称优先采用 provider 标签。
- 单个用例失败不会中断其余用例，最后给出通过/失败汇总。

结果区支持复制与 UTF-8 文本保存。生成代码使用当前 provider、`funcKit`、输入选项、
组合方案与输出勾选，可编辑、复制或另存为 `.py`。

## Provider 与架构

`textProviders.py` 注册 NumPy、标准库和架构测试三个 provider：

- `numpyTest.py`：NumPy 代表函数。
- `stdLibTest.py`：36 项标准库测试，分 10 类。
- `TestTest.py`：0–10 参数、混合输入、多输出与关键字参数等架构测试。

```text
FuncTest/TextTest/TextTest.py          核心与静态注册表
FuncTest/TextTest/TextTestGUI.py      独立文本工作台
FuncTest/TextTest/TextTestCore/textProviders.py  文本 provider 注册表
FuncTest/TextTest/TextTestCore/*Test.py         TextTest 维护的测试 provider
utils/kits/funcKit.py                  中性的规格、生成、组合与调用引擎
utils/kits/uiKit.py                    主题、帮助与异步工具
```

TextTest 的执行函数直接组合 `gen_inputs + build_args + classify_output`，保留原始
返回类型；只有视图与代码生成属于 TextTest 自身。Manager 通过普通静态 import 闭包
发现依赖，支持结构转换、单文件/文件夹导出与 exe 打包，不含 SciPy 专用 provider。
`TextTestCore/` 在平铺与嵌套布局中保持同名，不再使用通用 `Core/`。
