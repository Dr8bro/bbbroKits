# 谐振腔分析工具（Cavity / CavityGUI）

![cavity 界面](../../utils/screenshots/cavity.png)

*界面截图：谐振腔结构与高斯模包络。*

基于 `tkinter + matplotlib + numpy` 的交互式线性谐振腔分析工具：左侧绘图窗格显示
腔结构与高斯模包络、g₁-g₂ 稳定性图或参数扫描曲线，右侧控制面板提供预设腔型选择、
元件序列增删改排序、波长编辑与扫描参数设置。

核心算法在纯 Python 模块 `cavity.py`（无第三方依赖），交互界面在 `cavityGUI.py`。
运行：

```
python cavityGUI.py      # 图形工作台
python cavity.py          # 核心自检（11 项）
```

本文档前半部分介绍谐振腔分析的**数学实现与推导过程**并对应到 `cavity.py` 中的函数，
后半部分（§8）说明两个文件的**程序架构与数据流**。

---

## 1. ABCD 矩阵与近轴光线传输

近轴光线用列向量 $(r, \theta)$ 描述（离轴高度、与轴夹角）。光线经过一个光学元件后
线性变换为

$$
\begin{pmatrix} r' \\ \theta' \end{pmatrix}
= \begin{pmatrix} A & B \\ C & D \end{pmatrix}
  \begin{pmatrix} r \\ \theta \end{pmatrix}
$$

基本元件矩阵（`mat_gap` / `mat_lens` / `mat_mirror`）：

| 元件 | 矩阵 | 代码 |
|---|---|---|
| 自由空间（长度 $d$） | $\begin{pmatrix}1 & d\\ 0 & 1\end{pmatrix}$ | `mat_gap(d)` |
| 薄透镜（焦距 $f$） | $\begin{pmatrix}1 & 0\\ -1/f & 1\end{pmatrix}$ | `mat_lens(f)` |
| 球面镜（曲率半径 $R$） | $\begin{pmatrix}1 & 0\\ -2/R & 1\end{pmatrix}$ | `mat_mirror(R)` |

平面镜 $R=\infty$ 时 $-2/R\to 0$，退化为单位阵（代码对 $|R|>10^{15}$ 直接置 $C=0$）。
多元件级联按光线先后顺序**左乘**：若光线依次经过 $M_1, M_2, \dots$，总矩阵为
$M = \cdots M_2 M_1$。`_fold(seq)` 即按此规则折叠元件序列：

$$
M = M_n M_{n-1}\cdots M_1, \qquad \text{实现为 } \texttt{m = mat\_mul(M_i, m)}
$$

`mat_mul` 为普通 $2\times2$ 矩阵乘法。自定义元件 `('matrix', [[A,B],[C,D]])` 由
`_elem_mat` 直接返回给定矩阵，便于插入任意等效光学系统。

## 2. 复 q 参数与高斯光束

高斯光束的复参数 $q$ 把波前曲率 $R$ 与光斑半径 $w$ 统一为

$$
\frac{1}{q} = \frac{1}{R} - i\,\frac{\lambda}{\pi w^2}
$$

$q$ 经 ABCD 系统的变换为分式线性（Möbius）变换（`_apply_q`）：

$$
q' = \frac{A q + B}{C q + D}
$$

由 $q$ 反求光斑半径（`beam_w`）：取 $1/q$ 的虚部，

$$
w = \sqrt{\frac{\lambda}{\pi\,\big(-\operatorname{Im}(1/q)\big)}}
$$

代码用 `max(-inv.imag, EPS)` 防止数值零除。自由空间中 $q(z) = q_0 + z$，故束腰处
$q$ 为纯虚数 $q_0 = i z_R$（$z_R$ 为瑞利长度），此时 $R=\infty$。

## 3. 往返矩阵与稳定性判据

线性腔由首尾两面反射镜夹一段元件序列构成。`Cavity.elements` 形如
`[('mirror',R1), ('gap',d), ('lens',f), ..., ('mirror',R2)]`。

设中间元件单程矩阵为 $S$（`one_way()`，镜1→镜2），反向为 $S_{\rm rev}$（元件逆序），
两镜矩阵 $M_1, M_2$。自镜1出发的**往返矩阵**（`round_trip`）为

$$
T = M_1\, S_{\rm rev}\, M_2\, S
$$

稳定性由往返矩阵的迹决定（`stability`）：

$$
m = \frac{A + D}{2}, \qquad \text{稳定} \iff -1 \le m \le 1
$$

`is_stable()` 即 $|m|\le 1+\varepsilon$。物理上 $m$ 是往返本征值的实部，$|m|>1$ 时
本征值为实数且一个模发散（光线逐次往返偏离轴），腔不构成束缚模。

## 4. 自洽高斯模

腔内自洽模要求往返一周后 $q$ 复原（`gaussian`）：

$$
q = \frac{A q + B}{C q + D}
\;\Longrightarrow\;
C q^2 + (D - A) q - B = 0
$$

解此二次方程：

$$
q = \frac{(A - D) \pm \sqrt{(D - A)^2 + 4 B C}}{2 C}
$$

代码取判别式 `disc = (D-A)**2 + 4*B*C` 的复平方根，并在两根中选
$\operatorname{Im}(q) > 0$ 者（物理上对应有限光斑；$\operatorname{Im}(1/q)<0$）。
若 $|C|<\varepsilon$（如平行平面腔）或无正虚部根（不稳定腔），返回 `None`。由自洽 $q$ 得

$$
z_R = \operatorname{Im}(q), \qquad
w_0 = \sqrt{\frac{\lambda z_R}{\pi}}, \qquad
\text{束腰位置} = -\operatorname{Re}(q)\ (\text{距镜1})
$$

返回字典 `{'q','zR','w0','waist_at'}`。

**光斑包络**（`beam_profile`）：从镜1处的 $q$ 出发沿单程逐元件推进，自由空间段细分为
若干采样点 $q\to q+z$ 并按 `beam_w` 取 $w$，透镜/矩阵处用 `_apply_q` 变换，得到
$(x, w)$ 列表。**两镜光斑**（`mirror_spots`）：$w_1=$`beam_w(q1)`，
$q_2=$`_apply_q(one_way, q1)`，$w_2=$`beam_w(q2)`。

**远场发散半角**（`divergence`）：

$$
\theta = \frac{\lambda}{\pi w_0}
$$

## 5. 等效空腔（antiABCD 逆推）

任意含内元件的腔，其往返矩阵 $T$ 可等效为一个两镜空腔（镜曲率 $R_1,R_2$、腔长 $L$）。
`equivalent()` 由 $T=\begin{pmatrix}A&B\\C&D\end{pmatrix}$ 逆推。对两镜空腔可推出

$$
L = \frac{B}{1 + A}, \qquad R_2 = \frac{2L}{1 - A}
$$

再由 $C$ 与 $R_2$ 定 $R_1$。代码对退化情形分支处理：

- $|1+A|<\varepsilon$：共焦型 $T\approx -I$，等效腔不唯一 → 抛 `ValueError`；
- $L\le 0$：等效腔长非正 → 抛 `ValueError`；
- $|1-A|<\varepsilon$：$R_2=\infty$（平面），按 $D$ 定 $R_1$；
- $|A|<\varepsilon$ 或 $C R_2 + 2\approx 0$ 等奇异分母同样单独处理。

自检中以逆推所得 $(L,R_1,R_2)$ 重建空腔，验证其往返矩阵与原腔逐元素一致
（误差 $<10^{-6}$）。

## 6. 等效共焦腔

以束腰为原点，两镜坐标 $z_1, z_2$，共焦参数 $f=z_R$（`confocal_equiv`）：

$$
z_1 = -\text{waist\_at}, \quad z_2 = L - \text{waist\_at}, \quad
f = z_R, \quad L_{\rm conf} = 2 z_R
$$

等效共焦腔长 $2z_R$ 与原腔有相同的束腰与瑞利长度，便于用共焦腔公式估算模参数。

## 7. g 参数与稳定性图

对等效两镜腔定义 g 参数（`g_parameters`）：

$$
g_1 = 1 - \frac{L}{R_1}, \qquad g_2 = 1 - \frac{L}{R_2}
$$

平面镜 $R=\infty$ 时 $g=1$。往返矩阵迹与 g 参数满足

$$
m = \frac{A+D}{2} = 2 g_1 g_2 - 1
$$

故稳定性判据 $-1\le m\le 1$ 等价于

$$
0 \le g_1 g_2 \le 1
$$

在 $g_1$-$g_2$ 平面上，稳定区是双曲线 $g_1 g_2 = 1$ 与坐标轴 $g_1=0,\ g_2=0$ 围成的
区域（第一、第三象限各一支）。`cavityGUI.py` 的稳定性图模式即在 $[-2,2]^2$ 网格上
对 $Z=g_1 g_2$ 作 `contourf(levels=[0,1])` 着色稳定区，叠加预设腔型点（灰）与当前腔
点（红星）。退化腔（`equivalent` 抛错）`g_parameters` 返回 `None`，图上不标点。

自检包含：对称腔 $g_1=g_2=0.7$、$g_1 g_2=0.49$、$m=2(0.49)-1=-0.02$ 与往返矩阵一致；
平凹腔平面镜侧 $g_1=1$。

---

## 8. 程序架构

### 8.1 模块分层

```
cavity.py        纯 Python 核心（仅 import math）
   │  ABCD 矩阵工具 + Cavity 类 + g_parameters/divergence
   │  自带常量 EPS、INF；无任何 GUI / numpy 依赖
   ▼
cavityGUI.py    tkinter/ttk + matplotlib + numpy 界面
   import cavity as cv；所有物理计算委托给核心，自身只做布局与绘图
```

核心与视图严格分离：`cavity.py` 可独立运行自检、被其他脚本 import；
`cavityGUI.py` 不重复实现任何物理公式，仅调用 `Cavity` 的方法取结果再绘制。
同项目其余程序（gain / rateEq）遵循相同的 `X.py + XGUI.py` 分层约定。

### 8.2 核心结构对照（cavity.py）

| 对象 | 位置 | 说明 |
|---|---|---|
| `mat_mul/mat_gap/mat_lens/mat_mirror` | ABCD 工具 | 矩阵乘与基本元件矩阵，见 §1 |
| `_elem_mat / _fold / _apply_q` | 内部辅助 | 元件→矩阵、序列折叠、q 变换 |
| `beam_w` | 光斑 | 由 $1/q$ 虚部求 $w$，见 §2 |
| `Cavity.elements` | 数据 | 元件序列 `[(kind, val), ...]`，首尾须为 mirror |
| `Cavity.length` | 属性 | 所有 gap 长度之和 |
| `one_way / round_trip` | 矩阵 | 单程 $S$ 与往返 $T=M_1 S_{\rm rev} M_2 S$，见 §3 |
| `stability / is_stable` | 判据 | $m=(A+D)/2$，$|m|\le1$ |
| `gaussian` | 自洽模 | 解 $Cq^2+(D-A)q-B=0$，见 §4 |
| `beam_profile / mirror_spots` | 光斑 | 单程包络采样 / 两镜光斑 |
| `equivalent / confocal_equiv` | 等效腔 | antiABCD 逆推 / 等效共焦，见 §5–6 |
| `g_parameters / divergence` | 助手 | g 参数（稳定性图）/ 远场发散角，见 §7、§4 |
| `_self_test` | 自检 | 11 项断言，`python cavity.py` 运行 |

**单位约定**：长度自洽（界面建议 mm），波长同单位（界面以 nm 输入，内部 $\times10^{-6}$
转 mm）。平面镜用 `INF`。`Cavity._norm` 在构造时把元件值规范化为 float（矩阵规范化为
float 二维元组），保证后续计算类型一致。

### 8.3 视图结构（cavityGUI.py）

| 对象 | 职责 |
|---|---|
| `setup_fonts` | 统一 Tk 原生字体；matplotlib 字体链 `Times New Roman → DejaVu Sans → SimSun`（兜底数学符号与中文） |
| `PlotPane` | 左侧 matplotlib 画布 + 导航工具栏 |
| `InfoBox` | 右下角只读文本框，显示计算输出 |
| `ask_element` | 模态元件对话框：类型下拉（空间/透镜/反射镜/矩阵）+ 单值输入或 A/B/C/D 四元素，返回 `(kind, val)` |
| `App` | 主控制器：持有 `self.cav`、面板控件、绘图模式分发 |

`App` 的面板自上而下为：预设腔型下拉、绘图模式下拉、元件 Treeview（# / 类型 / 参数）
与六个操作按钮（添加/插入/编辑/删除/上移/下移）、波长输入、参数扫描控件（仅扫描模式
显示）、底部 InfoBox。预设 `PRESETS` 为 8 个 `(名称, 元件序列)`，含两镜经典腔与含透镜腔。

### 8.4 数据流与三种绘图模式

所有交互最终汇入单一入口 `App.update()`：

```
控件事件（预设/模式/波长/元件操作/扫描参数）
   │  修改 self.cav.elements 或读取参数
   ▼
update()
   │  fig.clear() → 新建 ax → 读取波长 self.lam
   ├── 模式 = 高斯模包络  → draw_beam()      调用 beam_profile/gaussian/equivalent...
   ├── 模式 = g 参数稳定性图 → draw_stability()  调用 g_parameters()，contourf 稳定区
   └── 模式 = 参数扫描    → draw_scan()       逐点构造临时 Cavity 计算物理量
   ▼
canvas.draw_idle()  +  InfoBox.set(计算输出)
```

- **元件操作**：`add_elem` 在末镜前插入、`insert_elem` 在选中后插入、`edit_elem` 替换、
  `delete_elem` 删除（保护至少两面镜）、`move_elem(±1)` 交换相邻。每次操作后
  `refresh_list()` 重填表格并 `update()` 重绘。非法结构（首尾非镜）由核心 `round_trip`
  抛 `ValueError`，绘图分支捕获后在 InfoBox 提示，不崩溃。
- **参数扫描**：`draw_scan` 取选中元件索引，在 `[from, to]` 上取 $N$ 点，每点把该元件值
  替换后构造**临时** `Cavity`（不改动当前腔），按所选物理量（束腰 $w_0$ / 稳定性 $m$ /
  瑞利长度 $z_R$ / 镜1光斑 $w_1$）调用 `_scan_value` 求值；不稳定处返回 `NaN`，matplotlib
  自动断线留白。当前参数值以虚线标出。矩阵元件无单一标量参数，给出提示而非扫描。

### 8.5 状态持久化

`state()` 序列化腔元件（矩阵展开为嵌套列表）、波长、模式、扫描控件值为 dict；
`save/load` 经 `filedialog` 读写 `.cavity` JSON。`load` 校验首尾为镜后重建元件，
恢复各控件并触发 `_mode_changed()`（控制扫描框显隐）与重绘。

### 8.6 关键设计取舍

- **退化/不稳定腔统一以 `None` 或 `ValueError` 表达**，视图层捕获后降级显示，
  保证任意元件序列下界面不崩溃。
- **扫描用临时对象**而非反复修改 `self.cav`，避免污染当前腔与表格状态。
- **绘图模式切换清空 figure 重建 axes**，规避不同模式坐标轴类型（线性/等比例）残留。
