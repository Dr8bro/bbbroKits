# sortTrace — 排序算法逐步演示

![sortTrace 界面](../../utils/screenshots/sortTrace.png)

*界面截图：冒泡排序演示中途（第 130/237 步）：绿色为已排序区，当前比较与交换的柱子高亮。*

纯 NumPy/stdlib 排序核心与 TkAgg 柱状图界面，演示冒泡、选择、插入、快速、归并和堆排序。支持重复值、负数、逆序输入，以及播放、单步、反向步进和任意定位。

## 三层结构

- `sortTraceCore.py`：算法、轨迹/帧模型、校验与稳定算法键 `ALGORITHM_KEYS`。
- `sortTraceDict.py`：`TOOL_INFO`、算法显示名/复杂度/稳定性、界面默认值与文案。
- `sortTraceGUI.py`：Tk/Matplotlib 视图，只从 Core 取计算结果，从 Dict 取声明配置。

新增算法时，在 Core 实现并登记稳定键，再在 Dict 注册同名 `AlgorithmInfo`；新增预设式界面文案或修改默认元素数量时只改 Dict。Core 不反向导入 Dict。

## 运行方式

在项目根目录 `E:\work\QoderPath\bbbroKits` 下使用：

```bash
# 核心自测
D:/anaconda3/python.exe Algorithm/sortTrace/sortTraceCore.py
D:/anaconda3/python.exe Algorithm/sortTrace/sortTraceDict.py

# 启动图形界面
D:/anaconda3/python.exe Algorithm/sortTrace/sortTraceGUI.py

# 语法检查
D:/anaconda3/python.exe -m py_compile Algorithm/sortTrace/sortTraceCore.py Algorithm/sortTrace/sortTraceDict.py Algorithm/sortTrace/sortTraceGUI.py
```

界面标题为 `sortTrace — 排序算法逐步演示`。视图通过 `import sortTraceCore` 加载实现、`import sortTraceDict` 加载声明配置；Manager 可识别 Dict 文件，也可在 Dict 缺失时继续按 Core + GUI 启动。不需要修改 Manager 或其他项目。

## 核心 API

```python
import sortTraceCore as st

keys = st.available_algorithms()
run = st.build_run([5, -1, 3, 3, 0], 'quick')
first = st.frame(run, 0)
last = st.frame(run, run.total_steps)

for f in run.frames:
    print(f.index, f.comparisons, f.writes, f.operation)
```

- `available_algorithms()`：返回 `('bubble', 'selection', 'insertion', 'quick', 'merge', 'heap')`。
- `build_run(values, algorithm)`：验证输入并一次性生成完整轨迹；元素个数限制为 2–80，元素必须是有限实数。
- `frame(run, index)`：O(1) 取帧；越界、负数或非整数下标会明确报错。界面在调用前夹取到合法范围。
- `run.frames`：不可变元组；`run.total_steps == len(run.frames) - 1`。
- `run.initial_values` / `run.final_values`：初始值元组与最终只读数组。
- `Frame.frozen_indices`：从 `sorted_indices` 中筛出的、当前值已处于全局最终位置的下标；`Frame.comparison_count` / `write_count` 是计数的可读别名。

## 算法对照

下表的时间复杂度针对排序过程，空间复杂度指算法本身的工作空间，不含演示器预计算的快照存储。

| 算法 | 最好 | 平均 | 最坏 | 工作空间 | 稳定 |
|---|---|---|---|---|---|
| 冒泡 `bubble` | O(n) | O(n²) | O(n²) | O(1) | 是 |
| 选择 `selection` | O(n²) | O(n²) | O(n²) | O(1) | 否 |
| 插入 `insertion` | O(n) | O(n²) | O(n²) | O(1) | 是 |
| 快速 `quick` | O(n log n) | O(n log n) | O(n²) | 平均 O(log n)，最坏 O(n) 递归栈 | 否 |
| 归并 `merge` | O(n log n) | O(n log n) | O(n log n) | O(n) | 是 |
| 堆 `heap` | O(n log n) | O(n log n) | O(n log n) | O(1) | 否 |

实现约定：

- 冒泡使用相邻交换，某轮无交换时提前结束。
- 插入通过相邻交换完成，相等元素不交换，保持稳定。
- 快速排序使用 Lomuto 划分，以当前区间末元素为基准。
- 归并自顶向下进行，比较相等时取左支，保持稳定；写入次数按元素累计，整段写回后记录一帧，避免中途快照出现重复值。
- 堆排序建立大顶堆，再逐轮把堆顶交换到右侧。

## 帧模型

`Frame` 是冻结 dataclass，包含：

| 字段 | 含义 |
|---|---|
| `algorithm` | 算法键 |
| `index` / `total_steps` | 当前帧下标与最后一帧下标 |
| `values` | 当前完整数组的只读 NumPy 快照 |
| `active_indices` | 本步比较、交换或写入涉及的下标 |
| `sorted_indices` | 当前有序区或已确定最终位置的下标，可为前缀、后缀或散点 |
| `comparisons` / `writes` | 累计比较次数与数组写入次数 |
| `operation` / `operation_kind` | 当前操作说明与 `initial/compare/swap/write/mark/done` 类型 |

`values` 由不可变 `bytes` 构建，调用者不能改写帧数据。初始帧下标为 0，终态帧下标为 `run.total_steps`；终态包含完整有序数组、全部已定位下标和零活动下标。插入排序的绿色前缀表示“已有序但尚未冻结”，因为后续元素仍可能插入其中；其他算法标记的已定位位置具有最终位置语义。计数器在帧间单调不减，交换计 2 次写入，归并的每个数组赋值计 1 次写入。

排序轨迹在 `build_run()` 中预计算，因此播放、步进、回退和拖动都只读取已有帧，不会重跑算法。若一次运行有 S 帧、数组长度为 n，演示器额外保存快照的空间为 O(S·n)。

## 界面操作

- **算法**：切换六种算法后异步重建轨迹。
- **元素数量**：2–80；修改后生成对应长度的随机数组。
- **数组数据**：输入逗号分隔数值，支持 `,` 和 `，`；空项、非数值、非有限值或长度越界会弹出错误框。
- **随机 / 逆序 / 应用**：生成随机整数、生成降序数组、应用当前输入。
- **Transport**：`⏮` 上一步、`▶/⏸` 播放/暂停、`⏭` 下一步、`↺` 回到初始帧；进度条范围由 `build_run()` 的实际总步数决定，覆盖 `0–run.total_steps`，不显示可编辑的 min/max 端点；速度范围为 0–120 帧/秒。播放会到达并停在完整终态帧。
- **快捷键**：空格播放/暂停，左右方向键单步，Home 回到起点。
- **颜色**：灰色未排序，橙色当前比较，红色交换/写入，绿色有序区/已定位；元素数不超过 24 时柱顶/柱底显示数值。
- **状态框**：同步显示算法、步骤、比较次数、写入次数、当前下标、有序/已定位区间和操作说明。

生成轨迹和步进读取放在工作线程，Tk/matplotlib 只在 UI 线程更新。每次重建递增 generation token，过期异步结果会被忽略。逐帧播放复用已有柱体和数值文本，不清空坐标轴。

## 架构与自测

- `sortTraceCore.py`：排序算法、输入验证、不可变 `Frame`/`SortRun`、稳定算法键和取帧 API；
  核心不导入 Tk、Matplotlib 或 Dict。
- `sortTraceDict.py`：算法显示元数据、默认值、界面文案和目录完整性校验。
- `sortTraceGUI.py`：`SortTraceApp` 与 `main()`；使用共享 `PlotPane`、`Transport`、`StepThread`、`HelpButton`、`InfoBox` 和 `async_call`。
- `kits/uiKit.py`：共享 TkAgg 画布、工具栏、动画线程和帮助组件。

`_self_test()` 覆盖六种算法在混合、重复、负数、逆序、已排序、两元素和 80 元素输入下的终态；检查单调帧下标、只读快照、排列保持、计数器单调、活动/定位下标边界与互斥、定位位置正确、前缀正确、确定性重复运行、非法输入及越界取帧。成功时最后输出：

```text
SORTTRACE_SELFTEST_OK <count>
```

## GUI 验证命令

直接启动并检查界面：

```bash
D:/anaconda3/python.exe Algorithm/sortTrace/sortTraceGUI.py
```

无阻塞冒烟与截图（Git Bash）：

```bash
D:/anaconda3/python.exe - <<'PY'
import pathlib, sys, time, tkinter as tk
from PIL import ImageGrab
sys.path.insert(0, str(pathlib.Path('Algorithm/sortTrace').resolve()))
from sortTraceGUI import SortTraceApp
root = tk.Tk()
app = SortTraceApp(root)
for _ in range(200):
    root.update()
    if app.run is not None:
        break
    time.sleep(0.01)
root.update()
app.step_forward()
root.update()
x, y = root.winfo_rootx(), root.winfo_rooty()
ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(
    'C:/Users/wx/AppData/Local/Temp/sortTrace.png')
app.pause()
root.destroy()
PY
```

验证重点：初始与终态读数一致、颜色和数值同步变化、播放到末尾自动停止、单步可回退、拖动可定位、切换算法不显示旧结果、非法输入弹出错误框且保留当前轨迹。
