# 单帧衍射与傅里叶光学工具

![diffraction 界面](../../utils/screenshots/diffraction.png)

*界面截图：单缝衍射：二维衍射强度图与中心剖面曲线双联显示。*

基于 `tkinter + matplotlib + numpy` 的单帧衍射工作台：左侧双联图（衍射强度二维图 +
中心剖面曲线），右侧 300 px 控制面板配置孔径、照明、观察面与算法。核心为
`diffraction.py`（纯 numpy、无 GUI 依赖），视图为 `diffractionGUI.py`
（单帧计算、无动画，仍统一使用 GUI 后缀）。界面沿用 fourierGUI 风格：
Times New Roman / SimSun 字体、ttk vista 主题、matplotlib 工具栏。

运行：

```
python diffractionGUI.py   # 图形界面
python diffraction.py       # 核心自测（17 项）
```

## 1. 孔径与照明

**掩模**：`rect_mask` / `circle_mask` 为二值透过率；`polygon_mask` 用偶奇规则的
向量化射线 casting（逐边判断 $(y_1>y)\neq(y_2>y)$ 且交点在右侧，异或累积），支持三角孔等
任意多边形。

**菲涅尔波带片** `zone_plate_mask`：近轴环带边界 $r_n^2 = n\lambda f$。
振幅型（`'amp'`）奇数带透光、偶数带遮挡；相位型（`'phase'`）偶数带附加 $\pi$ 相移
（透过率 $\pm 1$），全部环带同相贡献 → 焦点更亮（自测对比验证）。

**朗奇光栅** `grating_mask`：周期 `period`、占空比 `duty`。粗网格下二值采样会混叠，
故给定像素步长 `dx` 时按**像素面积平均**抗锯齿：设 $\phi$ 为像素起点相位、
$w = dx/period$，累积透光函数

$$
C(t) = \lfloor t\rfloor\cdot duty + \mathrm{clip}(t-\lfloor t\rfloor,\,0,\,duty),
\qquad T = \frac{C(\phi+w) - C(\phi)}{w}
$$

即一个像素跨过的透光宽度占比，均值严格等于占空比。

**照明**：平面波（$u_0$ = 掩模）；点源球面波乘 $e^{iks}/(i\lambda s)$，
$s=\sqrt{x^2+y^2+z_s^2}$；高斯光束乘 `gaussian_field`
$u = e^{-r^2/w_0^2}$（可选曲率半径 $R$ 的球面相位 $e^{-i\pi r^2/(\lambda R)}$）。

## 2. 基尔霍夫直接积分 `kirchhoff`

不做任何近轴/傅里叶近似，直接离散基尔霍夫-菲涅尔积分：

$$
U(P) = \frac{1}{i\lambda}\iint_{\text{孔}} U(h)\,
\frac{e^{ik(s+r)}}{s\,r}\cdot\frac{1}{2}\Big(\frac{z_s}{s} + \frac{z}{r}\Big)\,dA
$$

$s$、$r$ 为源点到孔点、孔点到屏点的距离，括号内为倾斜因子。实现按屏点分块
（每块 4096 点）做矩阵化求和以控制内存。视图中孔面取 $49^2$ 网格、屏面截为
$\le 121^2$ 以控制耗时，且仅支持点源照明（其它照明自动按点源计算并提示）。

## 3. 自由传播四算法 `fresnel_propagate`

菲涅尔衍射积分

$$
U(x,y) = \frac{e^{ikz}}{i\lambda z}\iint u(\xi,\eta)\,
e^{\frac{ik}{2z}[(x-\xi)^2+(y-\eta)^2]}\,d\xi\,d\eta
$$

展开平方项即得三种 FFT 形式与一种卷积形式。设输入网格 $N$ 点、步长 $dx$，
**采样临界距离**

$$
z_c = \frac{N\,dx^2}{\lambda}
$$

来自单 FFT 的输入/输出步长关系 $dx\cdot dx_o = \lambda z/N$（$z=z_c$ 时 $dx_o=dx$）。

| 方法 | 传递函数/核 | 采样条件 | 输出网格 |
|---|---|---|---|
| `'d'` 双FFT | $H=e^{ikz-i\pi\lambda z(f_x^2+f_y^2)}$ | $z\le z_c$ | 保持 $dx$ |
| `'a'` 角谱 | $H=e^{ikz\sqrt{1-(\lambda f_x)^2-(\lambda f_y)^2}}$ | $z\le z_c$ | 保持 $dx$ |
| `'s'` 单FFT | 输入 chirp × FFT × 输出 chirp | $z\ge z_c$ | $dx_o=\lambda z/(N dx)$ |
| `'t'` 卷积 | 零填充线性卷积 $h=\frac{e^{ikz}}{i\lambda z}e^{ikd^2/2z}dx^2$ | $z\ge 4z_c$ | 保持 $dx$ |

- **双FFT**：频域乘菲涅尔传递函数（传递函数 chirp 在频域采样，$z$ 过大时欠采样）。
- **角谱**：严格亥姆霍兹传播子；$(\lambda f_x)^2+(\lambda f_y)^2>1$ 的倏逝波按
  $e^{-kz\sqrt{(\lambda f_x)^2+(\lambda f_y)^2-1}}$ 衰减，不做传播。
- **单FFT**：把积分写成"输入 chirp 的傅里叶变换 × 输出 chirp"，一次 FFT；
  输出窗口由采样关系决定（$z$ 越大窗口越大），适合远场。
- **卷积**：脉冲响应 $h$ 在零填充网格（pad $=3N-2$）上做**线性**卷积，避免循环卷积
  卷绕；$h$ 的 chirp 在空域直接采样，边缘相位梯度要求更严，故取 $z\ge 4z_c$（含裕量）。

`'d'`/`'a'` 为酉变换、能量守恒；`'t'` 在场被窗口包含时亦守恒（自测验证）。
自测还把 `'t'` 与解析高斯光束传播（$w(z)=w_0\sqrt{1+(z/z_R)^2}$、Gouy 相位、
波前曲率）逐点对比到 $10^{-6}$ 相对误差。视图在所选算法不满足采样条件时**自动切换**
（$z\ge z_c$ 切单FFT，否则切双FFT）并在信息栏说明；信息栏常驻 $z_c$ 与各算法条件。

## 4. 傅里叶光学

**薄透镜相位** `lens_phase`：$t_L = e^{-\frac{ik}{2f}r^2}$（球面 `'c'`；柱面 `'x'/'y'`
只含对应坐标平方）。

**透镜后焦面** `fraunhofer_lens`：透镜相位恰好抵消菲涅尔积分的输入 chirp，故焦面场
为入射场的**缩放傅里叶变换**（单 FFT、$z=f$）：

$$
U_f(x,y) \propto \mathcal{F}\{u\}\Big(\frac{x}{\lambda f}, \frac{y}{\lambda f}\Big),
\qquad dx_o = \frac{\lambda f}{N\,dx}
$$

即夫琅禾费图样无需远场条件。视图"透镜焦面"观察固定用此路径（算法选择禁用）。

**序列系统** `FourierSystem`：`add(z, mask, f, flag)` 依次追加"传播 z → 乘掩模 →
乘透镜相位"，`run(u, dWave, method)` 串联执行，支持掩模+透镜+传播的任意组合。

## 5. 解析图样与度量

- `single_slit_pattern`：单缝夫琅禾费 $I=\operatorname{sinc}^2(bx/(\lambda z))$，中心归一 1。
- `airy_radius`：圆孔艾里斑第一暗环 $r = 1.22\lambda f/D$。
- `fresnel_number`：$N_F = a^2/(\lambda L)$，近场/远场判据（视图信息栏常驻）。

## 6. 视图配置与算法基准

**孔径**（9 种）：单缝、双缝、光栅、矩孔、圆孔、泊松亮斑（圆屏互补）、不透明条
（单缝互补）、波带片（振幅/相位型可选）、三角孔。特征宽/孔高/缝距/缝数/周期/占空比
等滑条按孔径动态出现；光栅默认切到透镜焦面以看分立衍射级。

**照明**（3 种）：平面波 / 点源球面波（源孔距滑条）/ 高斯光束（腰斑滑条）。
**观察**（2 种）：自由传播（传播距滑条）/ 透镜焦面（焦距滑条）。

**算法耗时对比**按钮：五种算法（双FFT/单FFT/卷积/角谱/基尔霍夫）逐个在**后台线程**
计算同一配置的单帧耗时，不阻塞 UI；欠采样者标"欠采样跳过"，失败者标"失败"；
完成后信息栏列出各算法 ms 与相对最快者的倍数。

信息栏另给出：输出窗口/网格/步长、菲涅尔数、采样临界距与条件、孔径特有解析量
（艾里斑半径、泊松亮斑中心强度、光栅一级位置、波带片环带公式）、本次计算耗时。
二维图配色可选波长色/灰度/伪彩。菜单"文件"保存/载入参数（`.diffraction`，JSON）。

## 7. 代码结构对照

| 函数/类 | 内容 | 章节 |
|---|---|---|
| `axes` / `grid` / `*_mask` | 网格与孔径掩模 | §1 |
| `zone_plate_mask` / `grating_mask` | 波带片、抗锯齿光栅 | §1 |
| `gaussian_field` | 高斯光束复振幅 | §1 |
| `kirchhoff` | 基尔霍夫直接积分（分块） | §2 |
| `fresnel_propagate` | 四种传播算法与采样条件 | §3 |
| `lens_phase` / `fraunhofer_lens` | 薄透镜与焦面傅里叶变换 | §4 |
| `FourierSystem` | 掩模/透镜/传播序列 | §4 |
| `single_slit_pattern` / `airy_radius` / `fresnel_number` | 解析图样与度量 | §5 |

自测（`python diffraction.py`，17 项）覆盖：三 FFT 算法能量守恒、卷积法对解析高斯光束、
单/双 FFT 一致性、基尔霍夫对称性、透镜会聚、波带片聚焦与相位型增益、光栅占空比与方向、
透镜傅里叶单缝零点、解析单缝图样、艾里斑半径、多边形掩模。
