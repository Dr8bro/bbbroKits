# PDF 工作台（pdfBox / pdfBoxGUI）

![pdfBox 界面](../../utils/screenshots/pdfBox.png)

*界面截图：在 pdfBox 中打开并渲染含中文内容的演示 PDF，页码导航与工具栏完整可见。*

基于 `tkinter + PyMuPDF` 的本地 PDF 工具：打开普通或加密文档后在窗口内
渲染预览，用统一的页码范围语法完成拆分提取、删除所选页、旋转另存、多文档
合并；还能提取文字、按 DPI 导出页面图像、读写元数据、清理压缩与 AES-256
加密保存。全部操作只生成新文件，不修改源文档。

```
python pdfBoxGUI.py       # 图形工作台（Ctrl+O 打开，Ctrl+0 适应窗口）
python pdfBoxCore.py      # 核心自检（41 项）
python pdfBoxDict.py      # 声明与文案自检（23 项）
```

核心逻辑在纯 Python 模块 `pdfBoxCore.py`，声明（TOOL_INFO）、界面文案、
提示与选项在 `pdfBoxDict.py`，交互界面在 `pdfBoxGUI.py`。三层严格单向依赖：
GUI → Dict/Core，Core 不反向导入 Dict 与 GUI，可独立被脚本复用。

---

## 1. 库选型：为什么用 PyMuPDF

对比 2026 年活跃维护的主流纯 Python PDF 库：

| 库 | 渲染页面 | 页面重组 | 文本提取 | 加密保存 | 速度 / 体积 | 结论 |
|---|---|---|---|---|---|---|
| **PyMuPDF（pymupdf）** | 有（高质量光栅化 + PIL 图像） | 有（`insert_pdf`/旋转/删除） | 有（`get_text`，版面保留好） | AES-256 | C 内核，快；wheel 自带来福士渲染器 | **选用** |
| pypdf | 无 | 有（纯 Python 页树操作） | 一般（无版面信息） | 支持 | 纯 Python，大文档慢 | 不能预览，且无渲染 |
| pdfplumber | 无（依赖 pdfminer 分析） | 无 | 强（表格/坐标） | 无 | 慢 | 定位是解析，不是编辑 |
| pikepdf | 无 | 有（基于 QPDF） | 弱 | 强 | 快 | 无渲染与文本能力 |

本工具需要「预览渲染 + 页面重组 + 文本提取 + 加密」在一套对象模型内完成，
只有 PyMuPDF 四项全覆盖，且有 C 内核保证翻页与导出速度。依赖仅
`pymupdf + Pillow`。

版本固定为 **1.28.2**（`pymupdf>=1.26,<2`）：2.x 为元包，会连带安装
`pymupdf-layout / pymupdf4llm / onnxruntime` 等数百 MB 组件并升级
`protobuf` 到 7.x，破坏本环境 streamlit 的 `protobuf<6` 约束；1.28 系列
API 稳定、功能完整。安装后已将 protobuf 回退到 5.29.6。

---

## 2. 最小用法（脚本内复用核心）

```python
import pdfBoxCore as core

doc, info = core.open_document('report.pdf')          # 加密文档传第二个参数
print(info['pages'], info['version'], info['encrypted'])

# 提取第 1-3、5 页为新 PDF
core.build_pdf(doc, core.parse_pages('1-3,5', info['pages']),
               'part.pdf', rotate={0: 90})           # 第 1 页叠加 90°

# 删除第 2 页后另存
keep = [i for i in range(info['pages']) if i != 1]
core.build_pdf(doc, keep, 'trimmed.pdf')

# 导出所选页为 150 DPI PNG，提取文本，加密另存
core.export_pages(doc, [0, 2], 'images', dpi=150, image_format='png')
core.extract_text(doc, core.parse_pages('', info['pages']), 'all.txt')
core.save_pdf(doc, 'locked.pdf', password='secret')

# 合并多个文档（加密文档传 (路径, 密码)）
core.merge_pdfs(['a.pdf', ('b.pdf', 'pw')], 'merged.pdf')
doc.close()
```

`open_document()` 返回 `(document, info)`；`info` 含
`name/path/pages/encrypted/version/size/metadata`。`build_pdf()` 的
`rotate` 是 `{源页索引: 角度}` 的相对旋转（与页面原有旋转叠加后对 360 取模）。

---

## 3. 页码范围语法

`parse_pages(spec, count)` 统一解析所有输入框，页码从 1 开始：

| 写法 | 含义 |
|---|---|
| 空 | 全部页面 |
| `5` | 第 5 页 |
| `2-3` | 闭区间第 2–3 页 |
| `3-` | 第 3 页至末页 |
| `-2` | 第 1–2 页 |
| `1，2；3 4` | 逗号/分号/空格均可分隔，重复页自动去重 |

返回 0 基索引列表并保持输入顺序（`3,1,3` → `[2, 0]`），因此「提取为新
PDF」会按书写顺序重排页面，可直接用来调页序。越界、倒置区间与非数字
token 抛 `ValueError`，错误信息带合法范围提示。

---

## 4. 功能说明（按界面分组）

### 4.1 文档

- **打开 PDF…**（Ctrl+O）：`pymupdf.open` + `needs_pass` 认证。加密文档
  先在「打开密码」填密码；错误密码与缺失密码给出不同提示。
- 文件信息行实时显示
  `N 页 · PDF 版本 · 文件大小 · 已/未加密`，路径与标题同步到状态栏。
- **重新载入**保留当前页码重新打开；**关闭**释放文档与预览。
- 预览区：`« ‹ › »` 翻页、页码 Spinbox 回车跳转、缩放下拉
  （适应窗口 / 50%–300%）、左/右/PageUp/PageDown 键盘翻页（输入框聚焦时
  不触发）、滚轮垂直滚动、Shift+滚轮水平滚动。大页面超出视口时出现
  滚动条；页面带描边，在浅色画布上轮廓清晰。窗口缩放采用 180 ms 防抖
  重新渲染，翻页与缩放只渲染当前页，内存恒定。

### 4.2 页面操作

所有按钮共用「页码范围」输入框，结果一律 `另存为…`：

| 按钮 | 行为 |
|---|---|
| 提取为新 PDF… | `build_pdf(doc, pages)`，按范围顺序复制页面 |
| 删除所选页另存… | 保留范围之外的页面；范围覆盖全部页时拒绝 |
| 旋转并另存… | 对所选页叠加 90°/180°/270° 后另存 |
| 清理压缩另存… | `garbage=4 + deflate` 清理冗余对象并压缩流/图像/字体，输出前后字节数对比 |
| 加密保存… | 「加密密码」非空才执行，AES-256（owner 密码同 user 密码），密码无法找回 |

### 4.3 文本与图像

- **提取文本…**：所选页 `page.get_text()` 按页拼接，写 UTF-8 文本，
  返回字符数。
- **导出页面图像…**：DPI 下拉 72–600（默认 150），格式 PNG/JPEG（JPEG
  quality=90）。文件名 `{文档名}_p0001.png` 自动带 4 位页码，输出到所选
  文件夹。DPI 按 `zoom = dpi / 72` 映射到渲染矩阵。

### 4.4 元数据

读取按钮把标题/作者/主题/关键词填入输入框（`get_metadata` 缺失字段补
空串）；「写入并另存…」用 `set_metadata` 合并非空改动后 `save_pdf` 输出
副本，`creator/producer` 等未展示字段原样保留。

### 4.5 合并

多选 PDF 按**选择顺序**合并。合并前逐个探测：加密文档弹窗输入密码
（标题带文件名），取消即中止。输出默认 `merged.pdf`，完成后报告合并
文档数与总页数。

### 4.6 线程模型

文件操作（提取/删除/旋转/优化/加密/文本/图像/合并）全部经
`uiKit.async_call` 到工作线程执行，完成后回 UI 线程更新状态与 InfoBox；
忙碌期间置光标并在状态栏显示任务名。PyMuPDF 的 `Document` 对象不可跨
线程共享，所有 worker 通过 `core.open_document(info['path'], password)`
在工作线程内**重新打开**文件，预览渲染始终在 UI 线程完成。

---

## 5. 核心 API 一览

| 函数 | 说明 |
|---|---|
| `human_size(size)` | 字节转 `1.5 KB / 5.0 MB` 可读文本 |
| `parse_pages(spec, count)` | 页码范围 → 0 基索引列表（§3） |
| `open_document(path, password=None)` | 打开并认证，返回 `(doc, info)` |
| `document_info(doc, path=None)` | 页数/版本/加密/大小/元数据字典 |
| `page_size(doc, i)` / `page_rotation(doc, i)` | 页面尺寸（点，含旋转）/ 旋转角 |
| `render_page(doc, i, zoom=1.0)` | 渲染为 RGB PIL 图像（zoom 相对 72 DPI，限 0.05–8） |
| `get_metadata(doc)` / `set_metadata(doc, values)` | 读写元数据（六字段），写入时合并保留 |
| `extract_text(doc, pages, out, separator='\n\n')` | 页文本写 UTF-8，返回 `(路径, 字符数)` |
| `save_pdf(doc, out, password=None, owner_password=None)` | 清理压缩另存；有密码则 AES-256 |
| `build_pdf(src, pages, out=None, rotate=None)` | 按序重组/删除/旋转；`out=None` 返回内存文档 |
| `insert_pages(base, src, pages, position)` | 把源页插入指定位置，返回内存文档 |
| `merge_pdfs(entries, out)` | 顺序合并；元素为路径或 `(路径, 密码)` |
| `export_pages(doc, pages, out_dir, dpi=150, image_format='png', quality=90)` | 按 DPI 导出，返回路径列表 |
| `optimize_copy(path, out, password=None)` | 优化另存，返回 `(原字节, 新字节)` |

常量：`ZOOM_MIN/ZOOM_MAX`（0.05/8.0）、`IMAGE_FORMATS`
（`{'png':'PNG','jpg':'JPEG'}`）、`METADATA_KEYS`（title/author/subject/
keywords/creator/producer）。

---

## 6. 程序架构

```
pdfBoxCore.py    纯计算：打开认证、范围解析、渲染、重组/删除/旋转/插入/
   │             合并、文本与图像导出、元数据、压缩与 AES-256 保存
   │             仅依赖 pymupdf + PIL，无 Tk
   ▼
pdfBoxDict.py    声明：TOOL_INFO（manager 读取）、TEXT（78 键文案）、
   │             TIPS（14 条控件提示）、ZOOM/DPI/FORMAT/ROTATE 选项、DEFAULTS
   ▼
pdfBoxGUI.py     tkinter/ttk：1240×840（最小 1020×700），左预览右面板
                 工作线程经 async_call 执行，文档按路径重开保证线程安全
```

### 6.1 界面结构

左侧预览区：翻页工具行（`« ‹ › »` + 页码 Spinbox + 缩放下拉）、
Canvas + 双向滚动条、页信息行（`页码/总页数 · 宽×高 pt · 旋转角`）。
右侧 ScrollableFrame 面板五组 `LabelFrame`：文档、页面操作、文本与图像、
元数据、合并，底部 InfoBox「输出」与状态栏。所有输入控件挂 Tooltip；
标题行 HelpButton 弹出使用说明。

### 6.2 关键取舍

- 预览渲染与文档对象只在 UI 线程持有；后台任务用路径重开文档，避免
  PyMuPDF 对象跨线程；
- 所有写操作先聚合参数再进工作线程，涉及的文件对话框全部留在 UI 线程；
- 旋转是「相对叠加」而非覆盖，`(page.rotation + angle) % 360`，重复旋转
  可预期；
- 页码解析单点收敛在 `parse_pages`，GUI 只做错误转译，脚本与界面行为
  完全一致；
- 「删除所选页」在 UI 线程先校验范围不得覆盖全部页，避免产出空文档。

---

## 7. 自检与 manager 集成

`python pdfBoxCore.py` 运行 41 项断言，覆盖：范围解析 7 种写法与 6 类
非法输入；打开/页数/版本/大小/加密状态；元数据读写与字段保留；渲染
尺寸（595×842 → 100% 与 50%）；文本提取；调序重组；提取+旋转；删除；
合并（4+4=8 页）；插入指定位置与越界拒绝；PNG（144 DPI→1190px）/JPEG
导出与非法格式拒绝；加密保存后错误密码/缺密码拒绝、正确密码通过；
优化另存前后打开验证；`human_size` 边界。成功输出
`PDFBOX_SELFTEST_OK 41`。

`python pdfBoxDict.py` 运行 23 项断言：必要文案齐全且非空、14 条提示、
TOOL_INFO 功能与 `pymupdf` 依赖声明、缩放/DPI/旋转/格式选项一致性、
DEFAULTS 键与取值有效性、核心页码示例联动。输出
`PDFBOX_DICT_SELFTEST_OK 23`。

GUI 冒烟（真实 mainloop + 模拟对话框）13 个场景全部通过：打开、翻页
缩放、截图、提取、删除、旋转、文本、图像、加密回车验证、优化、元数据、
合并、重载关闭。

manager 规范适配（`utils/manager/manager.py` 扫描）：

- 目录 `MediaLib/pdfBox/`，视图 `pdfBoxGUI.py` → 基名 `pdfBox`；
- 核心自动识别为 `pdfBoxCore.py`，声明文件 `pdfBoxDict.py`；
- `TOOL_INFO.requires = ['pymupdf', 'PIL']`，manager 环境检查据此确认
  依赖（本机 base 环境已装 pymupdf 1.28.2 与 Pillow）；
- 视图首部 `sys.path.insert(...utils/kits)` 行符合 manager 重写规则；
- 分组 `MediaLib` 已在 `GROUP_INFO` 中登记（本工具已并入中/英描述）。
