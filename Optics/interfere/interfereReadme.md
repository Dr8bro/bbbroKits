# 干涉演示工具（简化算法波动光学）

![interfere 界面](../../utils/screenshots/interfere.png)

*界面截图：杨氏双缝干涉条纹。*

基于 `tkinter + matplotlib + numpy` 的交互式干涉演示工具：左侧绘图窗格显示条纹曲线或
二维干涉图，右侧 300 px 控制面板提供演示类型选择、参数滑条/数值框与动画控制。
核心为 `interfere.py`（纯 numpy、无 GUI 依赖），视图为 `interfereGUI.py`（11 组演示，
动画驱动指定参数在其滑条范围内往返扫描）。界面沿用 fourierGUI 风格：
Times New Roman / SimSun 字体、ttk vista 主题、matplotlib 工具栏、
⏮ ▶ ⏭ ↺ 传输控制 + 进度滑条 + 速度 Spinbox（0 = 计算之间不间隔）。

运行：

```
python interfereGUI.py      # 图形界面
python interfere.py         # 核心自测（24 项）
```

所谓"简化算法"：不做衍射积分，把每束光视为标量相干波，直接按光程差叠加强度。
全部演示共用双光束公式 $I = I_1 + I_2 + 2\sqrt{I_1 I_2}\cos\delta$（`wave_add`），
多缝情形改为等幅相量求和。

## 1. 双光束叠加与可见度

设两束光复振幅 $\sqrt{I_1}e^{i\varphi_1}$、$\sqrt{I_2}e^{i\varphi_2}$，相位差
$\delta = \varphi_2 - \varphi_1$，则

$$
I = \big|\sqrt{I_1}e^{i\varphi_1} + \sqrt{I_2}e^{i\varphi_2}\big|^2
  = I_1 + I_2 + 2\sqrt{I_1 I_2}\cos\delta
$$

对应 `wave_add(I1, I2, delta)`。极大/极小为 $I_{\max/\min} = (\sqrt{I_1}\pm\sqrt{I_2})^2$，
条纹可见度

$$
V = \frac{I_{\max} - I_{\min}}{I_{\max} + I_{\min}}
  = \frac{2\sqrt{I_1 I_2}}{I_1 + I_2}
$$

对应 `visibility`：等强时 $V=1$，一束为零时 $V=0$。视图中杨氏演示的 `I2/I1` 滑条
即用来观察可见度随强度比退化。

## 2. 分波前干涉

### 2.1 杨氏双缝 / 双孔 `young` / `slit_phase`

双孔位于 $(\pm d/2, 0, 0)$，屏上点 $(p_x, p_y, p_z)$ 到两孔的距离为

$$
r_\pm = \sqrt{p_x^2 + p_y^2 + p_z^2 + \tfrac{d^2}{4} \pm p_x d},
\qquad \delta = \frac{2\pi n}{\lambda}(r_+ - r_-)
$$

`slit_phase` 直接用该**精确光程差**（不做抛物线近似），因此大角度处条纹为双曲线型、
间距略有变化；屏倾角 $\theta$ 通过 $p_z \leftarrow p_z + p_x\sin\theta$ 引入。
近轴下回到等距条纹，间距由 `fringe_spacing` 给出：

$$
\Delta x = \frac{z\,\lambda}{n\,d}
$$

`flag='line'` 取 $p_y=0$ 得双缝一维条纹；`'pane'` 取二维网格得双孔干涉图（视图 imshow）。

### 2.2 菲涅尔双镜 `fresnel_mirrors`

两平面镜夹锐角 $\alpha$，点光源到镜交线距离 $a$，两镜像光源间距
$d = 2a\sin\alpha$。故直接等效为杨氏装置：`fresnel_mirrors` 以
`young(2*dSA*sin(alpha), ...)` 实现，视图信息栏同时打印等效间距与条纹间距。

### 2.3 洛埃镜 `lloyd` / `lloyd_region`

直射光与镜面反射光干涉：反射光等效来自镜像源 $(0,-h)$，且反射引入 $\pi$ **半波损失**，
故 $\delta = k(r_2 - r_1) + \pi$。干涉区只存在于反射光束覆盖的屏区：镜近端、远端边缘
反射线在屏上的高度由相似三角形给出

$$
y_0 = \frac{h\, d_{MS}}{z - d_{MS}}, \qquad
y_1 = h\Big(\frac{z}{d_{Mirror}} - 1\Big)
$$

（`lloyd_region`；需 $d_{Mirror} < z - d_{MS}$，否则无干涉区并抛 ValueError）。
屏在 $y_0$ 处与镜面相接，该处光程差为零但含 $\pi$ 相移 → **暗纹**，是半波损失的直接证据。

## 3. 多缝干涉 `n_slit`

$N$ 个等幅缝位于 $s_j = (j - \tfrac{N-1}{2})d$，沿观察方向 $\sin\theta$ 的相量求和

$$
u = \sum_{j=0}^{N-1} e^{i k s_j \sin\theta}, \qquad
I = I_0 |u|^2 = I_0\,\frac{\sin^2(N\varphi/2)}{\sin^2(\varphi/2)},
\quad \varphi = k d \sin\theta
$$

代码按相量直接求和（`np.exp(1j*k*pos*sin_t)` 沿缝轴求和），避免解析式的 $0/0$。
主极大 $\varphi = 2m\pi$ 处 $I = N^2 I_0$；相邻主极大间有 $N-1$ 个零点、$N-2$ 个次极大。
缝宽 $b>0$ 时乘单缝夫琅禾费包络

$$
I \leftarrow I \cdot \operatorname{sinc}^2\!\Big(\frac{b\sin\theta}{\lambda}\Big)
$$

（`np.sinc(x) = \sin(\pi x)/(\pi x)`）。包络零点可造成**缺级**。视图动画参数为缝数 $N$，
可直观看到主极大变锐、次极大增多。

## 4. 等厚干涉

### 4.1 牛顿环 `newton_rings` / `newton_radius`

平凸透镜（曲率半径 $R$）贴平板，空气隙厚度由 $R^2 = (R-t)^2 + r^2$ 略去 $t^2$ 得
$t = r^2/(2R)$。反射光程差 $2nt$ 加半波损失：

$$
\delta = \frac{4\pi n t}{\lambda} + \pi = \frac{2\pi n r^2}{\lambda R} + \pi
$$

中心 $r=0$ 处 $\delta=\pi$ → **暗斑**（透射观察去掉 $\pi$，中心亮）。第 $m$ 级暗环

$$
r_m = \sqrt{m\lambda R / n}
$$

对应 `newton_radius`；视图信息栏打印 $r_2$ 供与图对照。动画参数为 $R$：环半径随
$\sqrt{R}$ 收缩/扩张。

### 4.2 劈尖 `wedge_fringes` / `wedge_spacing`

楔角 $\alpha$ 的空气劈尖厚度 $t = \alpha x$（$x$ 自接触棱边起），
$\delta = 4\pi n\alpha x/\lambda + \pi$（反射），条纹间距

$$
\Delta x = \frac{\lambda}{2 n \alpha}
$$

棱边 $x=0$ 处为暗纹。动画参数为楔角（mrad）。

## 5. 分振幅干涉

### 5.1 迈克尔逊扫描 `michelson_scan` / `coherence_length`

谱线为高斯型（FWHM $\Delta\lambda$）时，复相干度亦为高斯型。相干长度

$$
L_c = \frac{\lambda^2}{\Delta\lambda}
$$

对光程差 $\Delta = 2d$（$d$ 为动镜位移），包络 $|\gamma(\Delta)| =
\exp\!\big(-\pi^2 \Delta^2 / (4\ln 2\, L_c^2)\big)$；代入 $\Delta = 2d$ 得代码形式

$$
\mathrm{env}(d) = \exp\!\Big(-\frac{\pi^2 d^2}{\ln 2\; L_c^2}\Big), \qquad
I(d) = 2I_0\big(1 + \mathrm{env}(d)\cos(4\pi d/\lambda)\big)
$$

（高斯谱的傅里叶变换为高斯：$\exp(-\pi^2\Delta^2 \sigma_\nu^2)$ 形式经 FWHM 换算
$\sigma \to \Delta\lambda/(2\sqrt{2\ln 2}\,c)$ 即得上式。）视图以填充带画包络、
前段叠加可分辨条纹，动画参数为谱宽 $\Delta\lambda$：谱越宽包络越窄。

### 5.2 法布里-珀罗标准具 `fp_etalon` / `fp_finesse`

多光束反射的几何级数求和给出 Airy 透射率

$$
T = \frac{1}{1 + F\sin^2(\delta/2)}, \qquad
F = \frac{4R}{(1-R)^2}, \qquad
\delta = \frac{4\pi n d\cos\theta_t}{\lambda}
$$

$\theta_t$ 为腔内折射角（$\sin\theta_t = \sin\theta/n$），故透射峰随外入射角移动 ——
**等倾干涉**。峰值 $T=1$、谷值 $T=1/(1+F)$；精细度（自由谱程/半高宽）

$$
\mathcal{F} = \frac{\pi\sqrt{R}}{1-R}
$$

动画参数为反射率 $R$：$R\to 1$ 时峰急剧变锐。

## 6. 时域叠加

**拍频** `superpose_time`：$y = A_1\cos 2\pi f_1 t + A_2\cos 2\pi f_2 t$，合成振幅包络

$$
\mathrm{env}(t) = \sqrt{A_1^2 + A_2^2 + 2A_1A_2\cos\big(2\pi (f_1-f_2)t\big)}
$$

拍周期 $1/|f_1-f_2|$；视图以红色虚线画 $\pm\mathrm{env}$，动画参数为 $f_2$。

**驻波** `standing_wave`：等幅反向行波叠加
$y = 2A\sin(kx)\cos(2\pi f t)$，波节 $x = m\lambda/2$ 固定不动（视图红点标出），
振幅整体按 $\cos(2\pi f t)$ 振荡；动画参数为时刻 $t$。

## 7. 视图与动画

| 演示 | 动画参数 | 显示 |
|---|---|---|
| 杨氏双缝 | 波长 | 曲线 |
| 杨氏双孔 | 波长 | 二维图 |
| 菲涅尔双镜 | 锐角 α | 曲线 |
| 洛埃镜 | 波长 | 二维图 |
| N缝光栅 | 缝数 N | 曲线 |
| 牛顿环 | 曲率半径 R | 二维图（反射/透射可选） |
| 劈尖 | 楔角 α | 曲线 |
| 迈克尔逊 | 谱宽 Δλ | 包络 + 条纹 |
| FP标准具 | 反射率 R | 透射率曲线 |
| 拍频 | f2 | 波形 + 包络 |
| 驻波 | 时刻 t | 波形 + 波节 |

动画把指定参数在其滑条范围内做**往返扫描**：进度条归一为 0–1000，每帧推进 8 个单位，
到端点反向；⏮/⏭ 单步 ±10，↺ 恢复该参数默认值，▶/⏸ 与空格键切换播放，速度 Spinbox 控制帧率（0 = 无间隔）。
拖动进度条即直接定位参数值。二维干涉图配色可选"波长色"（黑→该波长单色，
由本工具 Core 的 `wavelength_rgb` 提供基色）、灰度、伪彩。信息栏实时给出条纹间距、可见度、
相干长度、精细度等解析量。菜单"文件"可保存/载入参数（`.interfere`，JSON）。

## 8. 代码结构对照

| 函数 | 内容 | 章节 |
|---|---|---|
| `wave_add` / `visibility` | 双光束强度与可见度 | §1 |
| `slit_phase` / `fringe_spacing` | 精确光程差、近轴条纹间距 | §2.1 |
| `young` / `fresnel_mirrors` | 双缝/双孔、双镜等效 | §2.1–2.2 |
| `lloyd` / `lloyd_region` | 洛埃镜与干涉区边界 | §2.3 |
| `n_slit` | 多缝相量求和 + 单缝包络 | §3 |
| `newton_rings` / `newton_radius` | 牛顿环与暗环半径 | §4.1 |
| `wedge_fringes` / `wedge_spacing` | 劈尖条纹与间距 | §4.2 |
| `coherence_length` / `michelson_scan` | 相干长度与高斯包络扫描 | §5.1 |
| `fp_etalon` / `fp_finesse` | Airy 透射与精细度 | §5.2 |
| `superpose_time` / `standing_wave` | 拍频与驻波 | §6 |

自测（`python interfere.py`，24 项）覆盖：极值与可见度、杨氏间距、双镜等效、
洛埃干涉区与半波损失、N=2 解析式对照、5 缝主极大/零点/包络、牛顿环暗环半径与
透射互补、劈尖间距、相干包络衰减、FP 峰谷透射、拍频包络周期、驻波波节。
