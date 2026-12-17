# 几何光线追迹工作台

![raypath 界面](../../utils/screenshots/raypath.png)

*界面截图：透镜系统的几何光线追迹：光线树在 WorldCanvas 中实时绘制。*

基于 `tkinter + ttk` 的 2D 几何光学工作台：左侧光源与自定义光学表面序列控制面板，
右侧 `tk.Canvas` 世界坐标视图（`WorldCanvas`，y 轴向上）实时绘制光线树。核心为
`raypath.py`（纯 Python 标准库 `math`，无第三方依赖、无 GUI 依赖），视图为
`raypathGUI.py`（单帧追迹、无动画，仍统一使用 GUI 后缀）。界面字体 Microsoft YaHei、
ttk vista 主题；选中表面后出现"标签 + 滑条 + 输入框"参数面板，手动输入新值后
滑条范围重定为设定值 ±50 便于微调。谐振腔 ABCD 分析见 cavity.py / cavityGUI.py。

运行：

```
python raypathGUI.py           # 图形界面
python raypath.py           # 核心自测（4 项）
```

## 1. 几何基元：向量、直线与圆弧

**向量工具**：`dot`（点积）、`norm`（`math.hypot` 模长）、`perp`（逆时针旋转 90°：
$(x,y)\mapsto(-y,x)$）、`unit`（归一化）。全局常量 `EPS=1e-9`、`BIG=1e6`（逃逸线段
长度）、`TAU=2π`。

**直线**统一用归一化隐式 $(a,b,c)$ 表示 $ax+by+c=0$：

- `line_from_points(p, q)`：$(a,b)=(q_y-p_y,\;p_x-q_x)$ 除以 $\sqrt{a^2+b^2}$，
  $c=-(ap_x+bp_y)/r$；两点重合（$r<$ EPS）抛异常。
- `line_from_angle(theta, p)`：$(a,b)=(\sin\theta,-\cos\theta)$，过 $p$。
- `line_direction(abc)` $=(-b,a)$（与 x 轴夹角落在 $[0,\pi)$）；`line_angle` 取其
  `atan2`。

**圆与弧**：弧统一表示为三点 `(A, B, M)`——两端点加弧上中点，约定为**劣弧**。
`circle_from_three` 用外接圆公式（行列式 $d=2[a_x(b_y-c_y)+b_x(c_y-a_y)+c_x(a_y-b_y)]$，
$|d|<$ EPS 即三点共线抛异常）：

$$
u_x = \frac{|p_1|^2(b_y-c_y)+|p_2|^2(c_y-a_y)+|p_3|^2(a_y-b_y)}{d},\qquad
u_y = \frac{|p_1|^2(c_x-b_x)+|p_2|^2(a_x-c_x)+|p_3|^2(b_x-a_x)}{d}
$$

`arc_circle(arc)` 即三点定圆。`arc_span(arc)` 返回 `(center, radius, lo, hi)`：
设三点极角 $\alpha_A,\alpha_B,\alpha_M$，$\Delta_{AB}=(\alpha_B-\alpha_A)\bmod\tau$、
$\Delta_{AM}=(\alpha_M-\alpha_A)\bmod\tau$；若 $\Delta_{AM}\le\Delta_{AB}$ 则劣弧为
A 逆时针到 B，区间 $[\alpha_A,\;\alpha_A+\Delta_{AB}]$，否则为
$[\alpha_A-(\tau-\Delta_{AB}),\;\alpha_A]$。`angle_on_arc` 以
$(\alpha-\mathrm{lo})\bmod\tau \le \mathrm{hi}-\mathrm{lo}+10^{-7}$ 判点是否在弧上。
`tangent_line(point, arc)`：法向 $\hat n=\mathrm{unit}(q-c)$，切线即
$(\hat n_x,\hat n_y,-\hat n\cdot q)$。

## 2. 光线求交 `ray_segment` / `ray_arc` / `ray_edge`

光线参数式 $\mathbf{r}(t)=\mathbf p+t\mathbf d$（$\mathbf d$ 为单位向量）。

**线段** `ray_segment(p, d, seg)`：设线段 $\mathbf a+s\mathbf e$（$\mathbf e=\mathbf b-\mathbf a$，
$s\in[0,1]$），解 $t\mathbf d-s\mathbf e=\mathbf w$（$\mathbf w=\mathbf a-\mathbf p$）。
用二维叉积 $\mathbf u\times\mathbf v=u_xv_y-u_yv_x$ 消元，$\mathrm{den}=\mathbf d\times\mathbf e$：

$$
t = \frac{\mathbf w\times\mathbf e}{\mathrm{den}}
  = \frac{e_y w_x - e_x w_y}{\mathrm{den}},\qquad
s = \frac{\mathbf d\times\mathbf w}{\mathrm{den}}
  = \frac{d_y w_x - d_x w_y}{\mathrm{den}}
$$

$|\mathrm{den}|<$ EPS（平行）返回 None；接受条件 $t>10^{-7}$（避免自交）且
$-10^{-9}\le s\le 1+10^{-9}$。

**圆弧** `ray_arc(p, d, arc)`：代入圆方程 $|\mathbf p+t\mathbf d-\mathbf c|^2=r^2$，
因 $|\mathbf d|=1$ 得首一二次方程

$$
t^2 + 2bt + c_0 = 0,\qquad
b = (\mathbf p-\mathbf c)\cdot\mathbf d,\quad
c_0 = |\mathbf p-\mathbf c|^2 - r^2,\qquad
t = -b \pm \sqrt{b^2-c_0}
$$

判别式 $b^2-c_0<0$ 无交；否则按 $t$ 从小到大（$-b-\sqrt{\cdot}$ 优先）取第一个
$t>10^{-7}$ 且交点通过 `angle_on_arc` 的根——即**劣弧上的最近交点**。

`ray_edge(p, d, edge)` 按 `edge['kind']`（`'seg'`/`'arc'`）分派，返回 `(t, q)`，
$q=\mathbf p+t\mathbf d$。`edge_normal(edge, q, d)` 给交点法线：线段取
$\mathrm{unit}(\mathrm{perp}(\mathbf e))$，圆弧取径向 $\mathrm{unit}(q-\mathbf c)$；
若 $\hat n\cdot\mathbf d>0$ 则翻转，保证法线**迎向入射光**（$\hat n\cdot\mathbf d<0$）。

## 3. 反射、折射与 Fresnel `reflect` / `refract` / `fresnel_R` / `interface_hit`

以下均要求 $\hat n$ 迎向入射光，记 $c_1=-\mathbf d\cdot\hat n=\cos\theta_1>0$。

**反射** `reflect(d, n)`：

$$
\mathbf d' = \mathbf d - 2(\mathbf d\cdot\hat n)\hat n = \mathbf d + 2c_1\hat n
$$

**折射** `refract(d, n, n1, n2)`：矢量形式 Snell。设 $\eta=n_1/n_2$，切向分量按
$\eta$ 缩放、法向分量由归一化补足：

$$
\sin^2\theta_2 = \eta^2(1-c_1^2),\qquad
c_2 = \sqrt{1-\sin^2\theta_2},\qquad
\mathbf t = \mathrm{unit}\big(\eta\,\mathbf d + (\eta c_1 - c_2)\hat n\big)
$$

$\sin^2\theta_2>1$ 即**全反射**，返回 None（等价于 $\theta_1$ 超过临界角
$\arcsin(n_2/n_1)$）。

**Fresnel 反射率** `fresnel_R(c1, c2, n1, n2)`：s、p 两偏振振幅反射系数

$$
r_s = \frac{n_1c_1-n_2c_2}{n_1c_1+n_2c_2},\qquad
r_p = \frac{n_1c_2-n_2c_1}{n_1c_2+n_2c_1},\qquad
R = \tfrac{1}{2}(r_s^2+r_p^2)
$$

即非偏振光功率反射率。`interface_hit(edge, p, d, n1, n2)` 打包单界面一次作用：
求交 → 法线 → 反射/折射方向 → 返回
`dict(point, normal, refl, refr, R, tir)`；全反射时 `refr=None`、`R=1.0`、`tir=True`。

## 4. 元件与光线树追迹 `Element`

`Element(edges, n=1.5)`：一个元件由若干边（线段/圆弧 dict）组成，边可带
`mirror=True`（全反镜）或 `n_side`/`n_left`（表面右侧/左侧介质折射率，按几何法线
定向，用于自定义多表面系统）。`move(offset)` 平移所有边的点；`hit(p, d)` 遍历各边
取最近交点 `(t, q, edge)`。

`trace(origin, direction, n_env=1.0, max_depth=8, min_I=0.01, max_segs=400)`
递归追迹一棵光线树，返回 `(segments, hits)`；每段为
`{'p0', 'p1', 'I', 'depth'}`（光强与交互深度）。内部 `propagate` 逻辑：

1. **截止**：`depth > max_depth` 或 `I < min_I` 或段数达 `max_segs` 时，沿当前方向
   画长 `BIG=1e6` 的逃逸段并停止；无交点同样画逃逸段。
2. **全反镜**（`edge['mirror']`）：只反射，光强不衰减，`depth+1` 继续。
3. **自定义表面**（边带 `n_side`）：几何法线 $\mathbf g$（线段取 perp、弧取径向）
   强制指向右行方向（$g_x>0$，或 $|g_x|<10^{-9}$ 时 $g_y>0$）；
   $\mathbf d\cdot\mathbf g>0$（向右穿过）则下一介质为 `n_side`，否则为
   `n_left`（缺省 1.0）。
4. **普通元件表面**：按 `inside` 标志取 $n_{next}=n_{env}$（在元件内→出射到环境）
   或 `self.n`（环境→进入元件）；折射分支翻转 `inside`。
5. **分束**：折射方向存在时按 Fresnel 分配光强，递归两条分支

$$
I_{refl} = I\cdot R,\qquad I_{refr} = I\cdot(1-R)
$$

   全反射（`refract` 返回 None）则只走反射分支、光强不变。

初始调用 `propagate(origin, unit(direction), n_env, False, 0, 1.0)`：入射光强归一 1、
深度 0、位于环境介质。

## 5. 元件构造器与光源

**透镜** `lens(f, D, n=1.5, thick=None, pos=(0,0))`：对称双凸/双凹厚透镜。由磨镜者
公式 $\frac{1}{f}=(n-1)\big(\frac{1}{R_1}-\frac{1}{R_2}\big)$，取 $R_1=R,\;R_2=-R$ 得

$$
R = 2(n-1)f
$$

$f>0$ 会聚（双凸）、$f<0$ 发散（双凹）；$|f|<$ EPS 抛异常。中心厚缺省
`thick = max(0.15·D, 0.12·|R|)`；半口径取 `min(D, 1.8·|R|)/2`。两面由
`_arc_surface(cx, R, vx, D, right_cap)` 生成：圆心 $(c_x,0)$、半径 $|R|$、顶点
$(v_x,0)$，端点横坐标 $x=c_x\mp\sqrt{R^2-(D/2)^2}$（左帽取 $-$、右帽取 $+$），
三点弧 `((x, D/2), (x, -D/2), (vx, 0))`；若 $D/2\ge|R|$ 则口径自动缩到 $0.9|R|$。
左面 `right_cap=(R<0)`、右面 `right_cap=(R>0)`，保证凸面朝向正确。

**平面镜** `mirror(length=200, pos=(0,0), theta=math.pi/2)`：单条 `mirror=True`
线段，`theta` 为镜面**法线**与 x 轴夹角，镜面方向取 $\theta+\pi/2$，两端点
$pos\pm\frac{length}{2}\hat d$。

**多边形** `polygon(points, n=1.5, mirror_edges=False)`：顶点序列首尾相连成边
（如棱镜）；`regular_polygon(num, r, n=1.5, pos=(0,0))` 生成外接圆半径 $r$ 的正
`num` 边形，顶点角 $i\tau/num$。

**光源**（均返回 `[(pos, direction), ...]`，方向为单位向量）：

- `single_source(pos, theta)`：单光线 $(\cos\theta,\sin\theta)$。
- `fan_source(pos, theta0, theta1, count)`：扇形，角度等分
  $\theta_i=\theta_0+i\frac{\theta_1-\theta_0}{count-1}$；`count=1` 取中角，
  `count<1` 返回空。
- `parallel_source(pos, theta, aperture, count)`：平行光束，沿 $\mathrm{perp}(\mathbf d)$
  展开，偏移 $o_i=-\frac{aperture}{2}+i\frac{aperture}{count-1}$；`count=1` 偏移 0。

## 6. 视图与交互 `raypathGUI.py`

**世界视图** `WorldCanvas(tk.Canvas)`：默认世界窗口 $x\in[-50,1050]$、
$y\in[-300,300]$（`set_world(-50, 1050, 300)`），y 向上；`sx` 线性映射、
`sy = ph/2 - y·(ph/2-8)/wy`（上下留 8 px）。`wline` 先经 `clip_seg`
（Liang-Barsky 参数裁剪，完全在窗外返回 None）再画；`warc` 把弧按 `arc_span`
离散为 49 点折线；`wdot` 画圆点标记；`waxis` 画灰色光轴 $y=0$。窗口
`<Configure>` 触发重绘。

**光源面板**（LabelFrame"光源"）：单选 单光线/扇形/平行光（缺省平行光）；滑条
（`add_slider`：ttk.Scale + 数值标签，按分辨率取整显示）x∈[0,300] 缺省 60、
y∈[-200,200] 缺省 0、角度°∈[-45,45] 缺省 0、光线数∈[1,15] 缺省 7、
n环境∈[1.0,2.0] 缺省 1.0（步长 0.05）。扇形固定张角 ±12°，平行光固定口径 90。

**表面序列**（LabelFrame"光学表面"）：`ttk.Treeview` 两列（类型/参数，高 6 行、
单选、带滚动条），参数文本由 `surface_text` 生成；双击行打开编辑对话框。按钮
2 列网格：加平面 / 加球面 / 加反射镜 / 加透镜 / 编辑 / 删除 / 上移 / 下移，
另有"单界面示例"（x=450、θ=90°、H=240、n=1.5 的平面 + 单光线 20° 入射）与
"清空"。启动预设 `preset_lens`：`lens_surfaces(500, 150, 160, 1.5, 10)` 双球面
透镜 + 平行光 7 条。上移/下移交换相邻表面顺序（追迹按几何最近交点，与列表顺序
无关，排序仅影响编辑组织）。

**表面参数化** `surface_edge(s)`：

- 平面/反射镜：倾角 θ（表面与 x 轴夹角）、口径 H，线段**自上而下**取点使原始
  法线 $(\sin\theta,-\cos\theta)$ 指向表面右侧；带 `n_side=s['n']`（缺省 1.5）、
  `n_left`（缺省 1.0），反射镜 `mirror=True`。
- 球面：顶点 x、曲率半径 R、口径 D，要求 $|R|>D/2+1$；矢高

$$
\mathrm{sag} = \mathrm{bulge}\cdot\Big(|R|-\sqrt{R^2-(D/2)^2}\Big)
$$

  弧三点 `((x, D/2), (x, -D/2), (x-sag, 0))`；`bulge` 缺省 R>0 取 +1（弧顶左凸）、
  R<0 取 -1（右凸）。`n_side` 缺省 1.0。

`lens_surfaces(x, f, D, n, t)` 把透镜拆成前后两球面：$R=2(n-1)f$，要求
$|f|\ge10$ 且 $|R|>D/2+1$；前表面 `n=n, n_left=1.0`，后表面位于 $x+t$、
`R→-R`、`n=1.0, n_left=n`、`bulge` 反号（双凸时后面右凸）。

**选中滑条面板** `ParamRow`：选中表面后出现"选中表面参数"LabelFrame，按
`SURF_PARAMS` 逐参数建行（标签 + ttk.Scale + 输入框）：

| 类型 | 参数（缺省值，默认范围，分辨率） |
|---|---|
| 平面 | x(450, 0–1000, 1)、θ°(90, 0–180, 1)、H(240, 10–400, 1)、n右(1.5, 1.0–2.5, 0.05) |
| 反射镜 | x、θ°、H 同上（无 n） |
| 球面 | x(500, 0–1000, 1)、R(300, -600–600, 1)、D(160, 20–400, 1)、n左(1.0, 1.0–2.5, 0.05)、n右(1.0, 同前) |

拖动滑条按分辨率取整并同步输入框、即时重绘；输入框**回车或失焦**提交新值后，
滑条范围重定为**设定值 ±50**（`scale.configure(from_=v-50, to=v+50)`）再微调。
经"编辑"对话框修改后重建面板同样以当前值 ±50 定心（`_centered_for`）；
列表刷新则恢复默认范围。非法参数（`surface_edge` 抛 ValueError）的表面跳过绘制。

**对话框**：`SurfaceDialog`（新增/编辑平面、反射镜、球面；模态 `grab_set`，
首字段回车即确定；校验数字、球面 $|R|>D/2+1$、口径 $H>0$；球面附提示
"R>0 凸向入射光；n 为表面右侧介质"）；`LensDialog`（插入透镜，字段
x=500、f=150、D=160、n=1.5、t=10，经 `lens_surfaces` 校验后一次追加两个球面）。

**绘制与配色**：表面绿色（`#2E7D32`，宽 3），反射镜深灰（`#37474F`，宽 4）；
光线按深度着色——红=入射/0 次作用、橙=1 次作用、蓝=≥2 次；光强 $I>0.15$ 线宽 2
否则 1（线宽随光强衰减）；交点紫色圆点（r=3）、光源红色圆点（r=5）。
**单界面分析**：恰有一个非反射表面且有交点时，调用 `interface_hit` 在首交点画
±60 长灰色虚线法线，信息栏给出 θ1、θ2 与 Fresnel R（百分比），全反射则标注。
信息栏（`tk.Text`，高 5 行、只读）常驻表面数/光线段数/交点数、配色图例与提示
"球面 n 为其右侧介质；透镜后表面 n=1 表示回到空气"。无表面时只画红色入射光线。

**主窗口** `App`：标题"RayPath — 2D 几何光学工作台"，1180×780（最小 960×620），
vista 主题、全局 Microsoft YaHei 9 号（Treeview 行高 22）。菜单"文件"保存/载入
参数（`.rpath`，JSON：光源滑条值、光源模式、表面列表）与退出。

## 7. 代码结构对照

| 函数/类 | 位置 | 内容 | 章节 |
|---|---|---|---|
| `dot` / `norm` / `perp` / `unit` | raypath.py | 二维向量工具 | §1 |
| `line_from_points` / `line_from_angle` / `line_direction` / `line_angle` | raypath.py | 归一化直线表示 | §1 |
| `circle_from_three` / `arc_circle` / `arc_span` / `angle_on_arc` / `tangent_line` | raypath.py | 三点定圆、劣弧角区间、切线 | §1 |
| `ray_segment` / `ray_arc` / `ray_edge` / `edge_normal` | raypath.py | 线段/弧求交与迎面法线 | §2 |
| `reflect` / `refract` / `fresnel_R` / `interface_hit` | raypath.py | 反射、矢量 Snell（含全反射）、Fresnel | §3 |
| `Element`（`move` / `hit` / `trace`） | raypath.py | 元件与光线树递归追迹、n_side/n_left | §4 |
| `_arc_surface` / `lens` / `mirror` / `polygon` / `regular_polygon` | raypath.py | 元件构造器 | §5 |
| `single_source` / `fan_source` / `parallel_source` | raypath.py | 光源 | §5 |
| `clip_seg` / `WorldCanvas` | raypathGUI.py | Liang-Barsky 裁剪、世界坐标画布 | §6 |
| `surface_edge` / `lens_surfaces` / `surface_text` / `SURF_PARAMS` | raypathGUI.py | 表面参数化与滑条配置 | §6 |
| `ParamRow` / `SurfaceDialog` / `LensDialog` | raypathGUI.py | ±50 定心滑条行、参数对话框 | §6 |
| `OpticsTab` / `App` | raypathGUI.py | 面板布局、追迹绘制、菜单存取 | §6 |

## 8. 自测覆盖清单

`python raypath.py` 运行 `_self_test`，共 **4 项**（实测全部 OK）：

1. **折射角**：竖直平面界面，空气→玻璃（1.0→1.5）入射 30°，`interface_hit`
   折射方向与法线夹角对 $\arcsin(\sin30°/1.5)=19.4712°$，容差 $10^{-6}$。
2. **全反射判定**：玻璃→空气（1.5→1.0）入射 60°（超过临界角 ≈41.8°），
   `tir=True`。
3. **厚透镜会聚**：`lens(100, 40, 1.5, thick=5)`，`parallel_source((-200,0), 0,
   20, 5)` 五条平行光逐条 `trace`，取末段（主透射链）与光轴交点，全部落在
   $102\pm8$（厚透镜焦点略大于 f=100；实测 102.5–103.8）。
4. **自定义 n_side 表面**：带 `n_side=1.5` 的独立平面，正入射不偏折
   （$|dy/dx|<10^{-9}$）且 30° 斜入射出射角 19.4712°±0.01°。
