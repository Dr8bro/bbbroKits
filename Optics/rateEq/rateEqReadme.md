# 激光速率方程工具（RateEq / RateEqGUI）

![rateEq 界面](../../utils/screenshots/rateEq.png)

*界面截图：能级图与布居 / 光子数时域轨迹双图。*

基于 `tkinter + matplotlib + numpy` 的激光速率方程工作台：左侧并排显示能级图（含按
类型着色的跃迁箭头）与布居/光子数的时域轨迹（log₁₀ 坐标），右侧控制面板提供 7 个
预设增益介质、任意数目能级与四类跃迁的表格编辑、仿真参数，以及分块仿真与
实时时域轨迹。

核心算法在纯 Python 模块 `rateEq.py`（光速常量、增益线型与纵模工具均在模块内实现），
交互界面在 `rateEqGUI.py`。运行：

```
python rateEqGUI.py      # 图形工作台
python rateEq.py          # 核心自检（24 项）
```

本文档前半部分介绍速率方程模型的**数学实现与推导**并对应到 `rateEq.py`，
后半部分（§10）说明两个文件的**程序架构与数据流**。

---

## 1. 速率方程框架

设介质有若干能级，第 $i$ 级粒子数 $N_i$、能量 $E_i$（cm⁻¹）、简并度 $g_i$。
辐射通道按能级对 $(up, lo)$ 存储腔内光子数 $n_{\rm ph}$（可分纵模）。能级布居的
连续方程为流入减流出：

$$
\frac{dN_i}{dt} = \sum_{j\to i} R_{ji} - \sum_{i\to j} R_{ij}
$$

跃迁速率 $R$ 按类型（`FLAGS = ('S','A','sigma','P')`）区分：

| 类型 | 物理 | 速率 $R_{i\to j}$ |
|---|---|---|
| `S` | 无辐射弛豫 | $A_{ij} N_i$（$A$ 单位 s⁻¹） |
| `A` | 自发辐射 | $A_{ij} N_i$，同时产生光子 |
| `sigma` | 受激（发射/吸收） | $\sigma c\,\frac{n_{\rm ph}}{V}\,N$（截面 $\sigma$ cm²） |
| `P` | 泵浦 | $P(t)$（粒子数 s⁻¹，可为时间函数） |

光子方程（每通道）：

$$
\frac{dn_{\rm ph}}{dt}
= \underbrace{R_{\rm stim}^{\rm em}}_{\text{受激发射}}
- \underbrace{R_{\rm stim}^{\rm abs}}_{\text{受激吸收}}
+ \underbrace{\beta\,R_{\rm spont}}_{\text{自发辐射耦合}}
- \underbrace{\delta\,n_{\rm ph}}_{\text{腔损耗}}
$$

其中 $V$ 为模体积（cm³），$c$ 用 cgs 光速 `C_CGS`（cm/s），$\delta$ 为损耗率（`loss`），
$\beta$ 为自发辐射进入激射模的比例。`LevelSys.oneStep(dt)` 用算符分裂逐跃迁推进上述
方程，`run(steps, dt)` 循环调用并把每步快照存入 `records`。

## 2. 四类跃迁的离散化

`oneStep` 对每条跃迁按类型计算转移量 $d$（粒子数），从 `nums[fr]` 减、`nums[to]` 加：

**泵浦 P**（常数或时变速率，受源能级粒子数限制）：

$$
d = \min\big(N_{\rm fr},\;P(t)\,\Delta t\big)
$$

**无辐射弛豫 S**（衰减率 $A$ 的精确指数解）：

$$
d = N_{\rm fr}\big(1 - e^{-A\,\Delta t}\big)
$$

**自发辐射 A**（同指数衰减，但产生光子，见 §4 的 β 分配）：

$$
d = N_{\rm fr}\big(1 - e^{-A\,\Delta t}\big)
$$

**受激 sigma**：见 §3。采用 $1-e^{-K\Delta t}$ 而非显式欧拉 $K\Delta t$，是为了在
$K\Delta t\gg1$ 的刚性情形下仍保证 $d\le N_{\rm fr}$（不超调、粒子数非负）。

## 3. 受激项的半隐式更新

受激发射（上→下，`fr > to`）的瞬时速率系数

$$
K = \sigma\,c\,\frac{n_{\rm ph}}{V}
$$

把 $K$ 在步首冻结为常数，则 $dN_{up}/dt = -K N_{up}$ 在 $\Delta t$ 上的精确解给出转移量

$$
d = N_{up}\big(1 - e^{-K\,\Delta t}\big)
$$

这是**指数积分器（半隐式）**：用步首光子数定 $K$，但对布居做精确指数衰减。相比显式
欧拉 $d = K N_{up}\Delta t$（当 $K\Delta t>1$ 时会抽空甚至反号），此式对任意大的
$K\Delta t$ 都满足 $0\le d\le N_{up}$，大步长下稳定。受激发射每转移一个粒子产生一个
光子，按各模现有光子比例分配（模竞争简化）：

$$
n_i \leftarrow n_i + d\,\frac{n_i}{n_{\rm ph}} \quad(n_{\rm ph}>0),
\qquad \text{否则全部喂入首模}
$$

粒子数与光子数同步增减，保证守恒（§7）。

## 4. 自发辐射耦合因子 β

自发辐射总量 $d$ 中只有比例 $\beta$（`LevelSys.beta`）进入激射腔模，按增益线型权重
$w_i$ 分配到纵模；其余 $(1-\beta)d$ 辐射到模外：

$$
n_i \leftarrow n_i + \beta d\,\frac{w_i}{\sum_j w_j},
\qquad \text{radiated} \mathrel{+}= (1-\beta)d
$$

- $\beta=1$：自发辐射全部喂入腔模（高 β 微腔），ASE 底噪把上能级钳在阈值附近，
  阈值被抹平、无弛豫尖峰（超辐射）；
- $\beta\ll1$（预设取 $10^{-5}$）：仅极小份额进腔，呈现经典阈值与弛豫尖峰。

`radiated` 累计模外自发辐射，**不计入**粒子数守恒（它离开了腔模系统）；腔损耗输出
另计 `leaked`（计入守恒，见 §7）。

## 5. 简并度与受激吸收

受激吸收（下→上，`fr < to`）须用 Einstein 关系修正截面。发射截面 $\sigma_{\rm em}$
与吸收截面满足

$$
\sigma_{\rm abs} = \frac{g_{up}}{g_{lo}}\,\sigma_{\rm em}
$$

代码吸收分支取 `ratio = degs[to]/degs[fr]`（即 $g_{up}/g_{lo}$），速率系数
$K = \frac{g_{up}}{g_{lo}}\,\sigma c\,\frac{n_{\rm ph}}{V}$。转移量另以可用
光子数为上限——每个光子至多激发一个原子：

$$
d = \min\!\Big(N_{lo}\big(1-e^{-K\Delta t}\big),\;n_{\rm ph}\Big)
$$

光子按 $n_i \leftarrow n_i - d\,\frac{n_i}{n_{\rm ph}}$ 精确扣减。此上限修复了"单步把
全部基态原子搬上能级而光子仅钳到 0"的非物理行为（三能级红宝石再吸收的关键）。
自检以 $g_{up}/g_{lo}=2$ 验证吸收速率加倍。

## 6. 阈值反转

小信号增益等于损耗时达到阈值：$\sigma c\,\frac{N_{th}}{V} = \delta$，故阈值反转粒子数

$$
N_{th} = \frac{\delta\,V}{\sigma\,c}
$$

`threshold(fr, to)` 即 `loss * volume / (sigma * C_CGS)`（取该通道的受激发射截面）。
自检把数值结果与解析值 $\frac{10^6\times10^{-3}}{2.8\times10^{-19}\,c}$ 比对
（相对误差 $<10^{-9}$），并验证首个尖峰出现在仿真结束之前。

## 7. 粒子数守恒核算

系统总粒子数（原子 + 腔内光子 + 已腔输出光子）应恒定：

$$
\text{total} = \sum_i N_i + \sum_{\rm channels}\sum_{\rm modes} n_i + \text{leaked}
$$

腔损耗按 $\text{fac}=e^{-\delta\cdot q(t)\,\Delta t}$ 衰减光子，漏出量
$\text{leaked}\mathrel{+}=n_i(1-\text{fac})$ 计入 total；模外自发辐射 `radiated` 不计入。
`total()` 返回上式，`snapshot/reset` 记录并恢复初态。自检确认长时运行后相对偏差
$\sim10^{-9}$。Q 开关 `qswitch(t)` 以损耗倍率调制 $\delta$。

## 8. 多纵模通道

`setPhoton(fr, to, dCavity, fre0, deltFre, widType)` 建立辐射通道：若给定腔长与带宽，
调用本模块的 `long_modes` 展开纵模，存 `{'waves','gains'}`，光子按模存储为列表；否则单模。
自发辐射按 `gains` 线型权重分配（§4），受激项用总光子数但按模比例增减（§3）。
`ensureChannels()` 为所有 A/sigma 跃迁预建单模通道。自检构造多纵模通道验证自发辐射
按线型分配（峰/谷比 ≈ 5）。

## 9. 预设增益介质

`PRESETS` 含 7 个工厂（均 `LevelSys(volume=1e-3, beta=1e-5)`，末尾 `snapshot()`），
每项附 `key/name/build/pump/loss/steps/dt/channel/desc` 元数据，`build_preset(key)`
按 key 构建：

| 预设 | 类型 | 波长 | 上能级寿命 τ | 发射截面 σ (cm²) | 动力学特征 |
|---|---|---|---|---|---|
| Nd:YAG | 四能级 | 1064 nm | 230 µs | 2.8×10⁻¹⁹ | 弛豫尖峰 @≈114 µs |
| Nd:YVO4 | 四能级 | 1064 nm | 98 µs | 1.5×10⁻¹⁸ | σ 大 5 倍，尖峰更早更密 |
| 红宝石 | 三能级 | 694.3 nm | 3 ms | 2.5×10⁻²⁰ | 须泵过半数 + 基态再吸收，巨脉冲 |
| Yb:YAG | 准三能级 | 1030 nm | 0.95 ms | 2.1×10⁻²⁰ | 热布居 5% + 再吸收，延迟后近 CW |
| 钛宝石 | 四能级 | 800 nm | 3.2 µs | 4×10⁻¹⁹ | 高频振荡近 CW |
| CO2 | 分子四能级 | 10.4 µm | — | 1.1×10⁻¹⁸ | N₂ 储库 + 下能级瓶颈，尖峰簇 |
| Er:YAG | 自终止 | 2.94 µm | 200 µs | 1.5×10⁻²⁰ | 下能级亚稳 + 再吸收，单簇脉冲后自熄 |

三/准三能级的再吸收通道（如红宝石 `sigma 0→1`、Yb:YAG `sigma 1→2`）与慢下能级
弛豫（Er:YAG `S 1→0` ≈ 500 s⁻¹）是其区别于四能级的物理关键。各预设峰值光子数由
自检逐一验证（如红宝石 4.8×10¹³、Er:YAG 2.4×10¹¹）。

---

## 10. 程序架构

### 10.1 模块分层与依赖

```
rateEq.py        纯 Python 速率方程核心
   │  C / C_CGS + widening + long_modes
   │  LevelSys 类 + 7 预设工厂 + PRESETS 元数据
   ▼
rateEqGUI.py    tkinter/ttk + matplotlib + numpy 界面
   import rateEq as rq；物理推进委托 LevelSys.oneStep
```

`rateEq.py` 在自身 Core 内维护光速常量与纵模展开，不依赖 gain 工具私有实现，也不把
光学机制放进公共 kits。核心可独立运行自检、被脚本 import。

### 10.2 核心数据结构（LevelSys）

| 属性 | 结构 | 含义 |
|---|---|---|
| `levels` | `[{'index','name','energy','num','deg'}]` | 能级表（能量 cm⁻¹、布居、简并度） |
| `eins` | `[{'from','to','flag','value'}]` | 跃迁表（value 可为 callable 时变泵浦） |
| `channels` | `{(up,lo): {'waves','gains'}}` | 辐射通道（波长 nm / 线型权重） |
| `photons` | `{(up,lo): [每模光子数]}` | 腔内光子（按模） |
| `loss / qswitch` | float / func(t) | 损耗率 / Q 开关倍率 |
| `volume / beta` | float | 模体积 cm³ / 自发辐射耦合因子 |
| `leaked / radiated` | float | 腔输出（计入守恒）/ 模外自发（不计入） |
| `records` | `[{'t','n':tuple,'ph':{key:sum}}]` | 每步快照 |
| `_init` | dict | snapshot 初态（nums + photons） |

通道键统一为 `(max, min)`。`records` 的 `n` 为各能级布居元组、`ph` 为各通道光子总数。

### 10.3 核心方法对照（rateEq.py）

| 方法 | 类别 | 说明 |
|---|---|---|
| `addLevel / setPopulation / removeLevel` | 能级管理 | 增改删；删除自动重编号并同步跃迁/通道 |
| `levelWave` | 展示 | 由能级差算跃迁波长 nm |
| `setTransition / removeTransition / setPump` | 跃迁 | 同 from-to-flag 唯一替换；校验索引/类型/非负 |
| `setPhoton / seedPhotons / ensureChannels` | 通道 | 建通道（可纵模展开）/ 注入种子 / 预建单模 |
| `setLoss / setQSwitch` | 损耗 | 损耗率 / Q 开关函数 |
| `snapshot / reset / populations / total` | 状态 | 初态快照 / 复位 / 布居 / 守恒总量，见 §7 |
| `threshold` | 助手 | 阈值反转 $\delta V/(\sigma c)$，见 §6 |
| `oneStep / run` | 推进 | 单步算符分裂 / 循环，见 §2–5 |
| `preset_* / PRESETS / build_preset / NdYAG` | 预设 | 7 介质工厂 + 元数据，见 §9 |
| `_self_test` | 自检 | 24 项断言，`python rateEq.py` 运行 |

### 10.4 视图结构（rateEqGUI.py）

| 对象 | 职责 |
|---|---|
| `setup_fonts` | Tk 字体；matplotlib 字体链 `Microsoft YaHei → DejaVu Sans → SimSun`（兜底上下标） |
| `PlotPane` | matplotlib 画布 + 工具栏；fig 用 gridspec 1×2（能级图 : 轨迹 = 1 : 2.3） |
| `InfoBox` | 右下角计算输出 |
| `HelpButton` | 跃迁类型、方向与轨迹显示的帮助弹窗 |
| `ask_fields` | 模态对话框，字段类型 `num/int/text/('combo',选项)` |
| `App` | 主控制器：持有 `self.sys` 与分块仿真状态 |

面板自上而下：预设增益介质下拉 + 描述、能级 Treeview（序号/名称/E/布居/简并）+
添加/编辑/删除、跃迁 Treeview（跃迁/类型/参数）+ 添加/编辑/删除、仿真参数
（pump/loss/beta/steps/dt）+ 运行仿真、InfoBox。

### 10.5 数据流：建模 → 仿真 → 完整轨迹

```
预设下拉 / 表格编辑 / 载入
   ▼
apply_preset() / load_system()
   │  rq.build_preset 或逐条重建 LevelSys
   │  填仿真参数 → refresh_trees() → draw_levels()
   ▼
run_sim()
   │  应用 pump/loss/beta → ensureChannels() → reset()
   │  启动分块仿真：after(0, _sim_tick)
   ▼
_sim_tick()  ── 每 tick 计算 ≤0.02 s ──┐
   │  循环 sys.oneStep(dt)             │ 不阻塞 UI
   │  _live_plot()（log10 轨迹实时刷新）│
   │  未完成 → after(20, _sim_tick) ───┘
   ▼ 完成
_finish_sim()
   │  用完整记录重绘轨迹
   │  峰值/阈值/守恒输出到 InfoBox
   ▼
完整时域轨迹（无额外回放动画）
```

- **分块仿真**：`_sim_tick` 用 `time.perf_counter()` 限时 0.02 s 推进 `oneStep`，
  随后 `after(20ms)` 让出控制权，避免长仿真冻结界面；`_live_plot` 以 stride 降采样
  （≤900 点）实时刷新。
- **能级图** `draw_levels`：能级横线 + 名称/能量标注，跃迁按 `FLAG_STYLE` 着色画箭头
  （P 绿实线 / S 灰虚线 / A 蓝实线 / sigma 红粗实线），同能级对的多条跃迁横向偏移避免重叠。
- **轨迹** `_arrays`：时间转 µs，布居与光子取 $\log_{10}(\max(N,1))$，各能级实线、
  各通道光子点划线。
- **编辑失效** `invalidate`：任何能级/跃迁改动后停止仿真、清空轨迹、提示重新运行。

### 10.6 状态持久化与窗口事件

`state()` 序列化预设名、volume、beta、能级表、跃迁表（时变函数值记 0）、仿真参数；
`save/load` 读写 `.rateeq` JSON，`load` 经 `load_system` 重建并把预设切到「空白/自定义」。
关闭窗口时 `_on_close` 先停仿真再销毁。
`after/after_cancel` 转发到 `root`，统一管理定时器令牌。

### 10.7 关键设计取舍

- **半隐式指数更新**换取大步长稳定性与严格守恒（§3、§7），使玩具规模模型可用
  较大 dt 快速演示弛豫尖峰。
- **β 与 radiated/leaked 分离**：物理上区分"进腔模"与"模外辐射"，守恒只核算腔模系统，
  避免双重计数（曾修复把模外自发计入 leaked 导致的守恒偏差）。
- **分块仿真与完整轨迹**：计算阶段实时降采样刷新，完成后直接呈现完整时域轨迹，
  不附加信息量有限的逐帧回放。
- **预设即数据**：`PRESETS` 元数据驱动界面（名称/描述/默认参数/步数），新增介质只需
  加一个工厂函数与一条元数据，无需改界面逻辑。
