# 元素周期表与原子态查看器

![atomic 界面](../../utils/screenshots/atomic.png)

*界面截图：元素周期表主窗口：按 s/p/d/f 区与稀有气体着色，底部为图例。*

基于 `tkinter` 视图 + 纯 Python 标准库计算核心的交互式原子结构演示工具：主窗口为
118 元素周期表（按 s/p/d/f 区与稀有气体着色），点击任一元素弹出 `Toplevel` 详情窗口，
显示电子组态、微观态枚举法求得并按洪特规则排序的原子态（谱项）、基态朗德 g 因子与
同组态内 M1 允许跃迁，并支持逐级电离。全部界面文字使用 Microsoft YaHei 字体。

> 说明：本工具的核心 `atomic.py` 只依赖标准库（`itertools` / `collections`），
> 不使用 numpy；视图 `atomicGUI.py` 只用 tkinter，无 matplotlib 绘图与动画。

运行：

```
python atomicGUI.py        # 图形界面（周期表 + 原子态详情窗口）
python atomic.py            # 核心自测（8 项）
```

本文档着重介绍各物理模型的**数学实现与推导过程**，并对应到 `atomic.py` 中的实现函数。

## 1. 电子组态与逐级电离 `parse_config` / `Atom.ionize`

### 1.1 组态数据与解析

内嵌 `ELEMENTS` 表给出 118 种元素的基态组态，采用"稀有气体实 + 价层"记法
（`_NOBLE_CONFIGS` 存 He/Ne/Ar/Kr/Xe/Rn 六个闭壳层），如 Fe 为 `[Ar] 3d⁶ 4s²`。
`parse_config` 把 `'3d5 4s1'` 解析为字典 `{(n, l): 电子数}`，角量子数由字母
`s p d f g` 映射为 $l = 0,1,2,3,4$。每个亚层的容量由磁量子数与自旋的取值数给出
（`capacity`）：

$$
N_{\max}(l) = 2(2l+1)
$$

即 $m_l = -l,\dots,l$ 共 $2l+1$ 个轨道，每个轨道按泡利不相容原理容纳自旋
$m_s = \pm\tfrac{1}{2}$ 的两个电子。`Atom.__init__` 校验组态总电子数等于原子序数。

### 1.2 电离顺序 `ionize(n=1)`

电离时每次移走一个电子，规则为：**先失去 $n$ 最大者，同 $n$ 时先失去 $l$ 最大者**
（代码取 `max(config, key=(n, l))`）。故 6p 先于 6s、4s 先于 3d——这与填充顺序
（Madelung 规则）不同：填充时 4s 能量低于 3d，但电离后 3d 轨道收缩、能量降至 4s
之下，因此过渡金属电离总是先失 4s 电子。例如

$$
\mathrm{Fe}\ [\mathrm{Ar}]3d^6 4s^2
\ \xrightarrow{-2e^-}\
\mathrm{Fe}^{2+}\ [\mathrm{Ar}]3d^6
$$

（自测第 8 项验证）。`charge` 记录电离度，`n_electrons = order − charge`；
`reset()` 恢复中性组态。未满亚层由 `open_subshells()` 给出：电子数
$< 2(2l+1)$ 的亚层，按 $(n,l)$ 升序。闭壳层对总 $L$、$S$ 的贡献为零
（$M_L = M_S = 0$ 唯一），故谱项计算只需考虑未满亚层。

## 2. 微观态枚举法求谱项 `compute_terms`

### 2.1 微观态计数

在 LS（Russell–Saunders）耦合下，未满亚层 $l^k$ 的 $k$ 个等价电子从
$2(2l+1)$ 个单电子态 $(m_l, m_s)$ 中按泡利原理选取，微观态总数为组合数

$$
\Omega(l^k) = \binom{2(2l+1)}{k}
$$

多个未满亚层（非等价电子）之间无泡利限制，总微观态数为各亚层之积。代码对每个亚层
用 `itertools.combinations` 枚举全部占据方式，再对亚层间取 `product` 笛卡尔积，
统计每个微观态的总量子数

$$
M_L = \sum_i m_{l,i}, \qquad M_S = \sum_i m_{s,i}
$$

存入 `counts[(ML, 2MS)]`（自旋用 $\pm 1$ 整数表示 $2m_s$，全程整数运算避免浮点）。

### 2.2 从 $(M_L, M_S)$ 盒中剥离谱项

一个谱项 $^{2S+1}L$ 包含 $(2L+1)(2S+1)$ 个微观态，恰好填满矩形
$M_L \in [-L, L]$、$M_S \in [-S, S]$。因此剩余盒中 **$2M_S$ 最大、其中 $M_L$ 最大**
的格子必属于某个尚未剥离的谱项，且给出

$$
S = \frac{(2M_S)_{\max}}{2}, \qquad L = (M_L)_{\max}\big|_{(2M_S)_{\max}}
$$

代码取该格子的计数 $m$（同一谱项可因不同耦合方式重复出现 $m$ 次），记入
`terms[(2S+1, L)] += m`，再从整个矩形中每格减去 $m$，总数相应减去
$m(2L+1)(2S+1)$，循环直到盒空。此即经典的"微观态表剥离法"，无需任何
角动量耦合系数（CG 系数）即可得到全部谱项及其重数。

闭壳层（无未满亚层）直接返回 $^1S$（`Counter({(1, 0): 1})`）。

## 3. J 能级展开与洪特规则排序 `expand_terms`

### 3.1 自旋–轨道耦合能级

每个谱项 $^{2S+1}L$ 经自旋–轨道耦合 $\hat H_{so} \propto \mathbf{L}\cdot\mathbf{S}$
分裂为总角动量

$$
\mathbf{J} = \mathbf{L} + \mathbf{S}, \qquad
J = |L-S|,\ |L-S|+1,\ \dots,\ L+S
$$

的能级 $^{2S+1}L_J$。代码用整数 $2J$ 表示（`j2 = range(abs(2L−2S), 2L+2S+1, 2)`），
半整数 $J$ 无浮点误差。

### 3.2 洪特三规则（能量排序）

对同一组态的能级，按以下次序排序（首项即基态）：

1. **$S$ 最大者能量最低**：自旋平行度越高，交换作用使电子空间上彼此回避越强，
   库仑排斥能越小；
2. $S$ 相同时 **$L$ 最大者最低**：轨道角动量同向的电子"追尾"运动，相遇概率小；
3. $S, L$ 均相同时由自旋–轨道耦合符号定 $J$ 次序：亚层**不到半满**时耦合常数
   $\zeta > 0$，$E_{so} = \tfrac{\zeta}{2}[J(J+1)-L(L+1)-S(S+1)]$ 随 $J$ 增大而升高，
   **$J$ 最小者最低**（正常多重态）；**超过半满**时等效为空穴耦合 $\zeta < 0$，
   **$J$ 最大者最低**（倒转多重态）。

代码判据 `more_than_half = 2 * n_open > cap_open`（未满亚层总电子数与总容量比较），
排序键为 `(-mult, -L, ±j2)`。例如 C 的 $2p^2$（不到半满）基态 $^3P_0$，
O 的 $2p^4$（超过半满）基态 $^3P_2$；Fe 的 $3d^6$ 基态 $^5D_4$（自测验证）。

`term_symbol` 把 `(mult, L, 2J)` 格式化为 Unicode 上下标字符串如 `³P₂`、`²S₁/₂`；
谱项字母表 `TERM_LETTERS = 'SPDFGHIKLMNOPQRSTUVWXYZ'` 按光谱学惯例**跳过 J**。

## 4. 朗德 g 因子 `lande_g`

弱磁场中能级 $^{2S+1}L_J$ 的塞曼分裂由朗德 g 因子描述。原子磁矩

$$
\boldsymbol{\mu} = -\frac{\mu_B}{\hbar}\,(\mathbf{L} + 2\mathbf{S})
$$

中 $\mathbf{L}$ 与 $\mathbf{S}$ 的 g 值不同（1 与 2），故 $\boldsymbol{\mu}$ 不平行于
$\mathbf{J}$。在矢量模型中 $\mathbf{L}, \mathbf{S}$ 绕 $\mathbf{J}$ 快速进动，只有沿
$\mathbf{J}$ 的投影分量有观测效应：

$$
\mu_J = \frac{(\mathbf{L}+2\mathbf{S})\cdot\mathbf{J}}{|\mathbf{J}|}
= \frac{J(J+1) + \mathbf{S}\cdot\mathbf{J}}{\sqrt{J(J+1)}}
$$

由 $\mathbf{L} = \mathbf{J} - \mathbf{S}$ 得
$\mathbf{S}\cdot\mathbf{J} = \tfrac{1}{2}[J(J+1) + S(S+1) - L(L+1)]$，代入即

$$
g_J = 1 + \frac{J(J+1) + S(S+1) - L(L+1)}{2J(J+1)}
$$

塞曼能移 $\Delta E = g_J\,\mu_B\,B\,M_J$。极限情形：纯自旋（$L=0$）$g=2$，
纯轨道（$S=0$）$g=1$。$J=0$ 时无磁矩、公式分母为零，函数返回 `None`
（视图对 $J=0$ 基态不显示 g 值）。详情窗口对基态打印 $g$ 至 3 位小数。

## 5. 同组态内 M1 允许跃迁 `m1_transitions`

磁偶极（M1）跃迁算符 $\propto \mathbf{L} + 2\mathbf{S}$ 是作用于自旋–轨道空间的
一阶张量且不改变空间波函数，故同一组态内的 M1 选择定则为

$$
\Delta S = 0, \qquad \Delta L = 0, \qquad \Delta J = 0, \pm 1,
\qquad J=0 \nrightarrow J=0
$$

（$\Delta S = \Delta L = 0$ 意味着跃迁只发生在**同一谱项的精细结构能级之间**；
$0 \to 0$ 被禁是因为一阶张量在两 $J=0$ 态间矩阵元恒为零。）宇称不变，这正是
M1 与 E1（要求宇称改变、$\Delta L = \pm 1$）的关键区别——同组态内 E1 禁戒而 M1
允许，如天体光谱中著名的 [O III]、[Fe II] 禁线即属此类精细结构/同组态跃迁。

代码实现：先对 `expand_terms` 结果**去重**（同一 $(2S+1, L, 2J)$ 可能多次出现），
按 $(2S+1, L)$ 分组，组内按 $2J$ 降序两两配对，保留 $2J_1 - 2J_2 \le 2$
（即 $|\Delta J| \le 1$）且非 $0 \to 0$ 的对，返回 `[(term1, term2)]`，
方向统一为 **J 从高到低**。例如 $^3P$ 组给出 $^3P_2 \to {}^3P_1$、
$^3P_2 \to {}^3P_0$、$^3P_1 \to {}^3P_0$ 三条。

## 6. 视图与交互 `atomicGUI.py`

### 6.1 主窗口：周期表 `PeriodicTableApp`

- 118 个 `tk.Button` 按标准 18 列周期表排布（`grid_pos` 给出 z → (行, 列)：
  第 2/3 周期 p 区右移 10 列，第 7 行为空行，第 8/9 行为镧系/锕系），按钮文字为
  "原子序数\n符号\n中文名" 三行，Microsoft YaHei 8 号字，扁平无边框；
- 着色 `block_color`：稀有气体（He/Ne/Ar/Kr/Xe/Rn/Og）青色优先，其次
  f 区淡紫、s 区（第 0–1 列）橙、d 区（第 2–11 列）蓝、p 区绿；主表第 5/6 行
  第 2 列放 "La–Lu" / "Ac–Lr" 占位标签；18 列等宽（`uniform='cell'`）；
- 底部图例：s 区 / d 区 / p 区 / f 区 / 稀有气体五色色块；
- 点击元素调用 `open_atom`：每元素**至多一个**详情窗口，已存在则 `lift()` 置前，
  否则新建 `AtomWindow`。

### 6.2 详情窗口 `AtomWindow(tk.Toplevel)`

固定大小（`resizable(False, False)`），左右两栏：

**左栏（信息与操作）**：
- 元素瓷贴：底色同周期表分区色，符号（电离后显示离子记号如 `Fe²⁺`，
  `ion_string` 用 Unicode 上标）30 号粗体 + "中文名 · 英文名"；
- 原子序数与当前电子数标签；电离度标签（"中性" 或 "+n 价离子"）；
- 按钮 **"电离（−1 e⁻）"**：调用 `atom.ionize()` 移走一个电子并刷新；
  电子全部移空后按钮置灰（`DISABLED`）；
- 按钮 **"重置为中性"**：调用 `atom.reset()` 恢复中性组态并刷新。

**右栏（只读文本区）**：`ScrolledText`（52 字符 × 30 行，不自动换行，
常态 `DISABLED` 仅刷新时短暂可写），`refresh()` 依次输出：

1. 电子组态（Unicode 上标占据数，如 `1s² 2s² 2p⁶ … 3d⁶`）；
2. 未满亚层（无则显示"无（闭壳层）"）；
3. 原子态列表：洪特排序、总数、每项 `谱项 ×N`（N 为出现次数），首项标
   "← 基态" 并附朗德 g 因子（$J=0$ 时不显示）；
4. 同组态内 M1 允许跃迁：定则说明、总条数、逐条 `谱项₁ → 谱项₂`；超过
   `MAX_TRANS_LINES = 200` 条时截断并注明"其余 … 条从略"。

完全电离（0 电子）时显示"原子态：无（已完全电离）"。

## 7. 代码结构对照

两件套结构：`atomic.py`（纯标准库计算核心）+ `atomicGUI.py`（tkinter 视图）+
本文档；不依赖根目录共享 UI 模块，无绘图与动画组件。

| 模块 | 位置 | 说明 |
|---|---|---|
| `ELEMENTS` / `_NOBLE_CONFIGS` | `atomic.py` | 118 元素基态组态数据（稀有气体实 + 价层），见 §1.1 |
| `parse_config` / `subshell_str` / `capacity` | `atomic.py` | 组态解析/上标格式化/亚层容量 $2(2l+1)$，见 §1.1 |
| `compute_terms` | `atomic.py` | 微观态枚举 + $(M_L, M_S)$ 盒剥离求谱项，见 §2 |
| `expand_terms` | `atomic.py` | J 能级展开与洪特三规则排序，见 §3 |
| `term_symbol` / `TERM_LETTERS` | `atomic.py` | 谱项 Unicode 记号（字母表跳过 J），见 §3.2 |
| `lande_g` | `atomic.py` | 朗德 g 因子（$J=0$ 返回 None），见 §4 |
| `m1_transitions` | `atomic.py` | 同组态 M1 允许跃迁配对，见 §5 |
| `Atom` | `atomic.py` | 元素/离子对象：`ionize(n=1)` 逐级电离、`reset`、`terms()` 谱项缓存、组态/离子字符串 |
| `_self_test()` | `atomic.py` | 8 项自测：7 个已知基态谱项 + Fe²⁺ 电离，见 §8 |
| `grid_pos` / `block_color` / `NOBLE_GASES` | `atomicGUI.py` | 周期表格位与 s/p/d/f/稀有气体着色，见 §6.1 |
| `PeriodicTableApp` | `atomicGUI.py` | 主窗口：118 按钮周期表、f 区占位、图例、单例详情窗口管理 |
| `AtomWindow` | `atomicGUI.py` | Toplevel 详情窗口：电离/重置按钮 + 只读文本区（`MAX_TRANS_LINES = 200`），见 §6.2 |
| `FONT_UI` / `COLOR_*` | `atomicGUI.py` | Microsoft YaHei 字体与分区配色常量 |

## 8. 自测覆盖清单

`python atomic.py` 运行 `_self_test()`，共 **8 项**（逐项打印 OK/FAIL 与期望值）：

| # | 检查对象 | 验证内容 | 期望 |
|---|---|---|---|
| 1 | H（Z=1） | 单电子 $1s^1$ 基态 | ²S₁/₂ |
| 2 | C（Z=6） | $2p^2$ 不到半满、洪特第三规则正常序 | ³P₀ |
| 3 | Cr（Z=24） | $3d^5 4s^1$ 半满特例组态、最大 S | ⁷S₃ |
| 4 | Fe（Z=26） | $3d^6$ 超过半满、倒转多重态 | ⁵D₄ |
| 5 | Gd（Z=64） | $4f^7 5d^1 6s^2$ 多开亚层耦合 | ⁹D₂ |
| 6 | Ne（Z=10） | 闭壳层直接返回 ¹S | ¹S₀ |
| 7 | Ag（Z=47） | $4d^{10} 5s^1$ 满 d 壳层只剩单 s 电子 | ²S₁/₂ |
| 8 | Fe²⁺ | `ionize(2)` 先失 4s：组态变为 `[Ar]3d⁶` 且基态不变 | 3d⁶ → ⁵D₄ |

覆盖了：单电子/闭壳层边界、p/d/f 未满亚层的微观态枚举、半满与超半满的洪特
第三规则两个方向、多开亚层（f+d+s）耦合、以及电离顺序（4s 先于 3d）。
