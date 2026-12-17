# 增益与光放大工具（Gain / GainGUI）

![gain 界面](../../utils/screenshots/gain.png)

*界面截图：增益线型与增益带宽内的纵模分布。*

基于 `tkinter + matplotlib + numpy` 的增益介质与纵模分析工具：左侧绘图窗格显示增益
线型曲线、增益带宽内的纵模分布及空间烧孔饱和后的增益，右侧控制面板设置中心频率、
增益带宽、腔长、线型与是否计入烧孔。

核心算法在纯 Python 模块 `gainCore.py`（光速常量、增益线型与纵模机制均在模块内实现，无第三方依赖），声明配置与界面文案在 `gainDict.py`，交互界面在 `gainGUI.py`。公共 `utils/kits/` 不包含光学机制。

运行：

```
python gainGUI.py        # 图形工作台
python gainCore.py       # 纯 Core 自检（8 项）
python gainDict.py       # 配置自检
```

调整线型选项、默认频率/带宽/腔长或界面文案时修改 `gainDict.py`；新增数学算法时在 `gainCore.py` 实现，再于 Dict 暴露对应选项。依赖方向为 `GUI → Dict → Core`，Core 不依赖界面或配置。

`gainCore.py` 还包含再生放大、脉冲行波放大、振幅调制、二次谐波倍频等光放大函数，
这些目前作为核心库供脚本调用（自检覆盖），界面暂只可视化线型/纵模/烧孔部分。
本文档前半部分介绍各函数的**数学实现与推导**，后半部分（§8）说明**程序架构**。

---

## 1. 增益线型 `widening`

增益介质谱线归一化为面积 1 的线型 $g(\nu)$，$\int g(\nu)\,d\nu = 1$。记中心频率
$\nu_0$、带宽参数 $\Delta\nu$（`deltFre`）、无量纲失谐 $x = \dfrac{2(\nu-\nu_0)}{\Delta\nu}$。

**均匀加宽（Lorentz）**：

$$
g(\nu) = \frac{2}{\pi\,\Delta\nu}\cdot\frac{1}{1 + x^2}
$$

归一化验证：令 $u = x$，$d\nu = \frac{\Delta\nu}{2}\,du$，

$$
\int_{-\infty}^{\infty} \frac{2}{\pi\Delta\nu}\frac{1}{1+u^2}\cdot\frac{\Delta\nu}{2}\,du
= \frac{1}{\pi}\int_{-\infty}^{\infty}\frac{du}{1+u^2} = \frac{1}{\pi}\cdot\pi = 1
$$

峰值 $g(\nu_0)=\frac{2}{\pi\Delta\nu}$；半高时 $1+x^2=2\Rightarrow x=\pm1\Rightarrow
\nu-\nu_0=\pm\frac{\Delta\nu}{2}$，故 $\Delta\nu$ 即半高全宽（FWHM）。洛伦兹尾部
$\sim 1/x^2$ 衰减慢，自检数值积分需取很宽区间（$\pm2000$ 倍带宽）才收敛到 1。

**非均匀加宽（Gauss）**：

$$
g(\nu) = \frac{2}{\Delta\nu}\sqrt{\frac{\ln 2}{\pi}}\;e^{-\ln 2\; x^2}
$$

$x=\pm1$ 时 $e^{-\ln2}=\frac12$，FWHM 同样为 $\Delta\nu$；归一化由
$\int e^{-\ln2\,x^2}dx = \sqrt{\pi/\ln2}$ 保证。

**矩形近似（rect）**：$|\nu-\nu_0|\le\frac{\Delta\nu}{2}$ 时 $g=\frac{1}{\Delta\nu}$，
否则 0；宽 $\Delta\nu$、高 $1/\Delta\nu$，面积为 1。

## 2. 纵模 `long_modes`

腔长 $L$（`dCavity`，单位 m）的纵模谐振频率为

$$
\nu_q = q\,\frac{c}{2L}, \qquad q \in \mathbb{Z}
$$

相邻纵模间隔 $\delta\nu = \frac{c}{2L}$。代码以 THz 为单位：
`spacing = 0.5 * C / dCavity * 1e-12`。取最接近中心频率的模序
$q_0 = \operatorname{round}(\nu_0/\delta\nu)$，向两侧展开，保留满足
$|\nu_q - \nu_0| \le \Delta\nu$ 的模，并逐一调用 `widening` 赋增益值。返回
`(频率列表, 增益列表)`。例如 $L=0.1$ m 时 $\delta\nu = 1.5$ GHz $=0.0015$ THz。

## 3. 空间烧孔 `hole_burning`

驻波腔内第 $q$ 模的光强沿轴呈 $\sin^2$ 分布。模序由频率反推
$q = \operatorname{round}(2L\nu/c)$，空间图案

$$
p_q(z) = \sin^2\!\Big(\frac{\pi q z}{L}\Big), \qquad z\in[0,L]
$$

总光强为各模按小信号增益加权叠加 $I(z) = \sum_q g_q\,p_q(z)$。增益饱和使各模增益下降，
饱和增益取驻波图案被总光强饱和后的空间平均：

$$
g_q^{\rm sat} = g_q\;\Big\langle \frac{p_q(z)}{1 + I(z)/I_{\rm sat}} \Big\rangle_z
$$

代码在 `nGrid` 个均匀 $z$ 点上离散求平均（`iSat` 为归一化饱和光强）。返回
`(z 网格, 总光强分布, 各模饱和增益)`。由于分母 $\ge 1$，必有 $g_q^{\rm sat}\le g_q$；
不同模的波腹/波节错开，使增益曲线在烧孔后出现凹陷（自检确认峰值模增益下降）。

## 4. 再生放大 F-P 增益谱 `fp_gain`

法布里–珀罗腔（镜反射率 $r_1,r_2$，单程增益 $G_s$）的透射增益谱为 Airy 型：

$$
G(\lambda) = \frac{(1-r_1)(1-r_2)\,G_s}
{(1-p)^2 + 4p\,\sin^2\!\big(2\pi d_{\rm FP}(1-\lambda_{\rm FP}/\lambda)\big)},
\qquad p = \sqrt{r_1 r_2 G_s}
$$

其中 $p$ 为往返幅度因子，相位项 $\sin^2(\cdot)$ 描述失谐。共振（相位项 $=0$）且无源
（$G_s=1$）时，$p=\sqrt{r_1 r_2}$，代入 $r_1=r_2=0.9$ 得
$G=\frac{0.01}{(1-0.9)^2}=1$（自检：无源腔共振透射率为 1）。

## 5. 脉冲行波放大 `amplifier`

Frantz–Nodvik 型离散模型描述短脉冲在反转介质中的行波放大（cgs 单位：$\sigma$ cm²、
长度 cm、反转密度 $N$ cm⁻³、光子通量密度 $I$）。沿传播方向 $z$ 与时间 $t$ 的耦合方程

$$
\frac{\partial I}{\partial z} = \sigma N I, \qquad
\frac{\partial N}{\partial t} = -2\,\sigma N\,\Phi
$$

（$\Phi$ 为局部光子通量，因子 2 对应受激发射消耗反转的化学计量）。代码把介质分成
`nGrid` 段、时间分成 `steps` 步，逐时空网格显式推进：

$$
I_{j+1} = I_j\,e^{\min(\sigma N_j \Delta z,\;50)}, \qquad
\Phi = \tfrac12(I_j + I_{j+1}), \qquad
N_j \leftarrow \max\!\big(0,\;N_j - 2\sigma N_j \Phi\,\Delta t\big)
$$

增益指数封顶 50 防溢出；$N$ 钳非负。缺省输入为高斯脉冲。返回 `(输出序列, 末态反转
密度分布)`。脉冲前沿放大、后沿因反转耗尽而增益下降，输出脉冲较输入前移/畸变——
自检确认输出非负、反转被耗尽（`min(N)≥0`）。

## 6. 振幅调制 `optic_am`

载波 $(A, \omega, \phi)$ 经调制深度 $m_a$、调制频率 $\omega_m$ 的振幅调制：

$$
A\big[1 + m_a\cos(\omega_m t)\big]\cos(\omega t + \phi)
= A\cos(\omega t+\phi)
+ \frac{A m_a}{2}\Big[\cos((\omega+\omega_m)t+\phi) + \cos((\omega-\omega_m)t+\phi)\Big]
$$

故输出三个分量（`optic_am` 返回 `[载波, 上边带, 下边带]`）：

$$
(A, \omega, \phi), \quad \Big(\tfrac{A m_a}{2}, \omega+\omega_m, \phi\Big),
\quad \Big(\tfrac{A m_a}{2}, \omega-\omega_m, \phi\Big)
$$

两边带间隔 $2\omega_m$（自检以此校验）。

## 7. 二次谐波倍频 `coupled_shg`

三波耦合波方程（归一化单位，$a_3$ 为倍频光，$\Delta k$ 为相位失配）：

$$
\frac{da_1}{dz} = i\kappa\,a_3 a_2^*\,e^{-i\Delta k z}, \quad
\frac{da_2}{dz} = i\kappa\,a_3 a_1^*\,e^{-i\Delta k z}, \quad
\frac{da_3}{dz} = i\kappa\,a_1 a_2\,e^{+i\Delta k z}
$$

代码用四阶 Runge–Kutta 沿 $z$ 积分（`nGrid` 步），相位因子
$e^{i\Delta k z}=(\cos\Delta k z,\sin\Delta k z)$。返回 `(z 列表, |a_1|^2, |a_2|^2, |a_3|^2)`。

**相位匹配解析解**：$\Delta k=0$、等功率输入 $a_1=a_2=1,\ a_3=0$ 时，转换效率

$$
|a_3(z)|^2 = \tanh^2(\kappa z)
$$

且 Manley–Rowe 守恒 $|a_1|^2 + |a_3|^2 = 1$。自检以长度 3、$\kappa=1$ 验证
$|a_3|^2=\tanh^2(3)\approx0.9901$ 与守恒（误差 $<10^{-4}$）。$\Delta k\ne0$ 时转换
效率随 $z$ 振荡（相干长度限制），可对比相位匹配的重要性。

---

## 8. 程序架构

### 8.1 模块分层

```
gainCore.py      纯 Python 核心
   │  C / C_CGS + widening + long_modes
   │  烧孔/放大/调制/倍频
   ▼
gainDict.py      TOOL_INFO、线型选项、默认值与界面文案
   │
   ▼
gainGUI.py       tkinter/ttk + matplotlib + numpy 界面
                  import gainCore as gn、gainDict as cfg
```

`rateEq.py` 在自身核心内实现 `C / C_CGS / long_modes`，不依赖 gain 工具。核心可独立运行
自检、被脚本 import；视图不重复实现公式。

### 8.2 核心结构对照（gainCore.py）

| 函数 | 类别 | 说明 |
|---|---|---|
| `widening` | 线型 | Lorentz/Gauss/rect 归一化线型，见 §1 |
| `long_modes` | 纵模 | 带宽内按 $c/2L$ 取模并赋增益，见 §2 |
| `hole_burning` | 烧孔 | 驻波饱和的空间平均增益，见 §3 |
| `fp_gain` | 放大 | F-P 再生增益谱（Airy），见 §4 |
| `amplifier` | 放大 | Frantz–Nodvik 离散行波放大，见 §5 |
| `optic_am` | 调制 | AM 载波 + 上下边带，见 §6 |
| `coupled_shg` | 倍频 | SHG 耦合波 RK4，见 §7 |
| `C / C_CGS` | 常量 | 光速（m/s 与 cm/s），由 gainCore 自身定义 |
| `_self_test` | 自检 | 8 项断言，`python gainCore.py` 运行 |

界面当前只用到 `widening / long_modes / hole_burning / C`；其余四个函数为核心库
能力，供外部脚本调用并由自检保证正确性。

### 8.3 视图结构（gainGUI.py）

| 对象 | 职责 |
|---|---|
| `setup_fonts` | 统一 Tk 字体；matplotlib 字体链 `Times New Roman → DejaVu Sans → SimSun` |
| `PlotPane` | 左侧 matplotlib 画布 + 导航工具栏 |
| `InfoBox` | 右下角只读计算输出 |
| `App` | 主控制器：面板控件 + `update()` 绘图 |

面板为单一「增益介质」框：中心频率/增益带宽/腔长三个输入（回车即更新）、线型下拉
（Lorentz/Gauss/rect）、「计入空间烧孔」复选框、「更新」按钮；底部 InfoBox。

### 8.4 数据流

```
输入框回车 / 线型下拉 / 烧孔复选 / 更新按钮
   ▼
App.update()
   │  读取 fre0, deltFre, dCavity, 线型 kind
   │  gn.long_modes(...) → (fres, gains)
   │  若计入烧孔：gn.hole_burning(...) → sat
   │  在 [fre0±deltFre] 网格上 gn.widening(...) 画连续线型
   │  ax.vlines 画纵模（红）与饱和后（橙）
   ▼
canvas.draw_idle()  +  InfoBox（纵模数/模间隔/峰值增益/饱和比例）
```

`_num` 对非法输入回退默认值，带宽/腔长取 `max(...,1e-6)` 防零除。模间隔以 GHz 显示
（`spacing*1000`）。

### 8.5 状态持久化

`state()` 序列化三个输入值、线型标签、烧孔标志；`save/load` 经 `filedialog` 读写
`.gain` JSON，`load` 恢复控件后调用 `update()` 重绘。

### 8.6 关键设计取舍

- **线型与纵模分离**：连续线型曲线（密网格 `widening`）与离散纵模（`long_modes`）
  分别绘制，直观对比"增益包络"与"实际起振模"。
- **烧孔可选**：默认关闭以加快重绘；开启时叠加饱和增益竖线，InfoBox 给出峰值模
  饱和百分比。
- **核心函数无 GUI 耦合**：放大/调制/倍频保持纯函数签名，便于后续扩展独立页签或
  被其他程序复用，而不影响现有界面。
