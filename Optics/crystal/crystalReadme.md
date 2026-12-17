# 晶体光学与偏振演示工具

![crystal 界面](../../utils/screenshots/crystal.png)

*界面截图：晶体光学演示：折射率椭球三维视图。*

基于 `tkinter + matplotlib + numpy` 的交互式晶体光学演示工具，运行：

```
python crystalGUI.py        # 图形界面
python crystal.py           # 核心自测（26 项）
```

## 1. 折射率椭球与光轴 `optic_axes`

折射率椭球

$$
\frac{x^2}{a^2} + \frac{y^2}{b^2} + \frac{z^2}{c^2} = 1
$$

沿波法线 $\mathbf{k}$ 的截面椭圆两半轴即该方向两个本征偏振的折射率；**截面为圆**的方向
即光轴（两偏振简并、无双折射）。设 $n_{lo}\le n_{mid}\le n_{hi}$：

- 三值相等：各向同性，无光轴（返回 None）；
- 两值相等：单轴，光轴为不等值对应的主轴；
- 三值不等：双轴，两光轴位于 $(n_{lo}, n_{hi})$ 主平面内，方向 $(\pm t, 0, 1)$，

$$
t = \frac{n_{hi}}{n_{lo}}\sqrt{\frac{n_{mid}^2 - n_{lo}^2}{n_{hi}^2 - n_{mid}^2}}
$$

（圆截面条件：截面内两主轴折射率相等，解出该比例。）光轴夹角 $2V = 2\arctan t$，
视图以两方向向量夹角打印。三维演示用 `plot_surface` 画椭球并以箭头标出光轴，
动画参数为视角方位角。

## 2. 任意方向截面 `index_section`

统一处理单轴/双轴：取 $\mathbf{k}$ 的正交基 $(\mathbf{e}_1, \mathbf{e}_2)$
（$\mathbf{e}_1$ 为 x 轴在截面内投影，$\mathbf{k}\parallel x$ 时退化为 y 投影），
椭球矩阵 $M = \mathrm{diag}(1/a^2, 1/b^2, 1/c^2)$ 投影为 $2\times 2$ 实对称阵

$$
B_{ij} = \mathbf{e}_i^{\mathsf T} M\, \mathbf{e}_j, \qquad
B = V\,\mathrm{diag}(w_1, w_2)\,V^{\mathsf T}
$$

本征值 $w$ 的倒平方根即主折射率 $n = 1/\sqrt{w}$（降序 → 快轴/慢轴），
本征向量给出快轴在截面基中的方位角 $\psi$（`np.linalg.eigh`）。沿光轴方向两本征值简并
（自测验证），故该函数无需分支即涵盖所有晶体类型。

## 3. 单轴非常光与离散角

**波法线折射率** `uniaxial_ne`：

$$
\frac{1}{n_e^2(\theta)} = \frac{\cos^2\theta}{n_o^2} + \frac{\sin^2\theta}{n_e^2}
$$

$\theta$ 为 $\mathbf{k}$ 与光轴夹角；$\theta=0$ 时 $n_e=n_o$（简并），$\theta=90°$ 时
$n_e(\theta)=n_e$。

**离散角（walk-off）** `walkoff`：e 光坡印廷矢量 $\mathbf{S}$ 垂直于椭球面（能流方向），
与波法线 $\mathbf{k}$ 不重合。由椭球梯度方向与 $\mathbf{k}$ 的夹角得

$$
\tan\rho = \frac{\big((n_o/n_e)^2 - 1\big)\sin\theta\cos\theta}
{(n_o/n_e)^2\sin^2\theta + \cos^2\theta}
$$

（代码用 `arctan2` 保符号）。$\theta=0, 90°$ 时 $\rho=0$；方解石
（$n_o=1.658, n_e=1.486$）在 $45°$ 处 $\rho\approx 6.2°$；正单轴晶体反号。
视图"单轴与离散角"以双纵轴同画 $n_e(\theta)$ 与 $\rho(\theta)$，动画参数为 $\theta$。

## 4. 琼斯矩阵与波片

理想线偏振片（透光轴 $\hat t=(\cos\theta,\sin\theta)$）：$J = \hat t\hat t^{\mathsf T}$
（`jones_polarizer`）。波片（快轴 $\hat f$、慢轴 $\hat s$、延迟 $\Gamma$）：

$$
J = \hat f\hat f^{\mathsf T} + e^{i\Gamma}\,\hat s\hat s^{\mathsf T}
$$

（`jones_waveplate`，略全局相位）。相位延迟 `retardation`：

$$
\Gamma = \frac{2\pi d\,\Delta n}{\lambda}
$$

- $\Gamma=\pi/2$（QWP）：$45°$ 线偏振 → 圆偏振（自测以斯托克斯验证）；
- $\Gamma=\pi$（HWP）：线偏振方位角旋转 $2\theta$（$\theta$ 为波片快轴角），椭圆率不变。

**马吕斯定律** `malus`：$I = I_0\cos^2\theta$，即偏振片琼斯矩阵作用于线偏振后的模方。

## 5. 偏振椭圆与斯托克斯参量

`stokes`：

$$
S_0 = |E_x|^2+|E_y|^2,\quad S_1 = |E_x|^2-|E_y|^2,\quad
S_2 = 2\,\mathrm{Re}(E_xE_y^*),\quad S_3 = 2\,\mathrm{Im}(E_xE_y^*)
$$

完全偏振光满足 $S_0^2 = S_1^2+S_2^2+S_3^2$。`ellipse_params` 给出椭圆方位角与椭圆率角：

$$
\psi = \tfrac{1}{2}\mathrm{atan2}(S_2, S_1), \qquad
\chi = \tfrac{1}{2}\arcsin(S_3/S_0)
$$

约定 $\chi>0$ 为左旋、$|\chi|=45°$ 为圆偏振。`ellipse_curve` 画一个光学周期内的轨迹
$\big(\mathrm{Re}(E_xe^{-it}), \mathrm{Re}(E_ye^{-it})\big)$。视图"波片偏振椭圆"叠加
入射偏振方向（虚线）与快轴（点线），信息栏打印 $\psi$（归一到 $0–180°$）、$\chi$ 与旋向
（$|\chi|<0.5°$ 视为线偏振不标旋向）；动画参数为波片角。

## 6. 锥光干涉 `conoscopic_factors` / `conoscopic`

会聚光锥内每个波法线方向 $\mathbf{k}$（$\sin\theta\le$ `sinMax` 的方阵）经历不同双折射。
正交偏振片间透射强度

$$
I(\mathbf{k}) = \sin^2(2\psi')\;\sin^2\!\Big(\frac{\pi d\,\Delta n(\mathbf{k})}{\lambda}\Big)
$$

$\psi'$ 为该方向截面快轴相对起偏器的夹角，$\Delta n = n_{slow}-n_{fast}$ 由
`index_section` 逐方向求得。$\psi'=0$ 的方向（快轴平行起偏/检偏器）消光 → 单轴晶体的
**黑十字**（isogyres）；$\Delta n$ 等值线 → 等色环（isochromates）；双轴晶体十字分裂为
双曲线状消光带。几何部分 $(K_X, K_Y, A=\sin^2 2\psi', \Delta n)$ 与厚度无关，
`conoscopic_factors` 将其缓存，视图厚度动画只重算 $\sin^2$ 因子（毫秒级）。
动画参数为晶片厚度 $d$。

## 7. 双折射分束 `birefringent_split`

光轴垂直晶体表面、入射面含光轴的经典配置：

- o 光：普通斯涅尔 $n_o\sin\theta_o = \sin\theta_i$；
- e 光**波法线**：解 $n_e(\theta)\sin\theta = \sin\theta_i$（$n_e$ 依赖 $\theta$，
  单调故 80 次二分求根）；
- e 光**光线**（能流）：$\tan\theta_S = (n_o/n_e)^2\tan\theta_e$，
  且 $\theta_S - \theta_e = \rho(\theta_e)$（与 §3 离散角自洽，自测验证）。

视图画界面/法线/入射线与 o、e 波法线（虚线）、e 光线（箭头），动画参数为入射角；
信息栏打印三个角度与离散角。

## 8. 视图与动画

| 演示 | 动画参数 | 显示 |
|---|---|---|
| 折射率椭球 | 视角方位角 | 3D 椭球 + 光轴箭头 |
| 单轴与离散角 | θ | $n_e(\theta)$ 与 $\rho(\theta)$ 双轴曲线 |
| 波片偏振椭圆 | 波片角 | 椭圆轨迹 + 入射/快轴参考线 |
| 锥光干涉 | 厚度 d | 二维强度图（几何因子缓存） |
| 双折射分束 | 入射角 | 光路几何图 |
| 马吕斯定律 | 检偏角 | $\cos^2$ 曲线 + 当前点 |

椭球演示按 $n_x,n_y,n_z$ 关系自动分类（各向同性/单轴±/双轴并打印 2V）；锥光演示可调
起偏角与锥孔径。动画为指定参数在滑条范围内往返扫描（进度 0–1000、每帧 8 单位），
⏮/⏭ 单步、↺ 复位、空格播放/暂停、速度 Spinbox 调帧率（0 = 计算之间不间隔）；拖动进度条直接定位参数。
菜单"文件"保存/载入参数（`.crystal`，JSON）。

## 9. 代码结构对照

| 函数 | 内容 | 章节 |
|---|---|---|
| `optic_axes` | 圆截面法线（光轴）与晶体分类 | §1 |
| `index_section` | 任意方向截面本征折射率/快轴 | §2 |
| `uniaxial_ne` / `walkoff` | 非常光折射率与离散角 | §3 |
| `retardation` | 相位延迟 | §4 |
| `jones_polarizer` / `jones_waveplate` / `jones_rotator` | 琼斯矩阵 | §4 |
| `malus` | 马吕斯定律 | §4 |
| `stokes` / `ellipse_params` / `ellipse_curve` | 偏振态描述与轨迹 | §5 |
| `conoscopic_factors` / `conoscopic` | 锥光几何因子（可缓存）与强度 | §6 |
| `birefringent_split` | o/e 折射与光线分离 | §7 |

自测（`python crystal.py`，26 项）覆盖：双轴圆截面简并、单轴/各向同性光轴、截面折射率、
沿光轴简并、$n_e$ 端点值、离散角零点/方解石数值/正单轴反号、QWP 延迟、马吕斯、
QWP 线变圆、HWP 旋转 $2\theta$、斯托克斯归一、圆偏振轨迹、锥光中心暗/黑十字/对称/
双轴非平凡、分束正常入射/o 光斯涅尔/e 波法线方程/e 光线偏离自洽。
