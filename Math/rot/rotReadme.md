# 三维旋转演示工具

![rot 界面](../../utils/screenshots/rot.png)

*界面截图：地球纹理球体与三维坐标轴：旋转表示转换与三维可视化的联动演示。*

基于 `tkinter + matplotlib + numpy + PIL` 的交互式三维旋转工作台。**转换**：欧拉A /
欧拉B / 轴角 / 四元数 / 4x4 齐次矩阵五表示任选其一为「基准」，「基准与转换」
区域仅保留同一行的基准下拉与「同步」按钮：点「同步」把基准值更新到其余四种。
两组欧拉各带 **12 轴序 × 内旋/外旋** 选择（默认 A=ZYX 内旋、B=ZXZ 内旋，
不同生成方案）。**物体与动画**（保留原功能）：立方体/球体 + PIL 贴图，步进「平移+旋转」
动画（⏮ 逆步 / ▶ 播放 / ⏭ 下一步 / ↺ 重置），实时源点/终点/夹角状态。运行：

```
python rotGUI.py        # 图形界面
python rot.py           # 核心自测（71 项）
```

纯数学核心在 `rot.py`（无 GUI 依赖）；几何体 `Body` 含 PIL 贴图与 matplotlib 绘制，
保留在视图 `rotGUI.py`。界面复用根目录 `uiKit.py`（`PlotPane`/`Transport`/`InfoBox`/
`setup_fonts`/`StepThread`/`async_call`），右侧面板可滚动，与其他工具箱风格一致。

## 1. 统一右手约定 `Rx` / `Ry` / `Rz`

角度制输入（内部 `deg2rad`）。**三者均为标准右手逆时针旋转矩阵**，与 `Rodrigues`、
四元数同约定（旧版 `Rz` 为转置约定，已修正）：

$$
R_x(\theta)=\begin{pmatrix}1&0&0\\0&\cos\theta&-\sin\theta\\0&\sin\theta&\cos\theta\end{pmatrix},\quad
R_y(\theta)=\begin{pmatrix}\cos\theta&0&\sin\theta\\0&1&0\\-\sin\theta&0&\cos\theta\end{pmatrix},\quad
R_z(\theta)=\begin{pmatrix}\cos\theta&-\sin\theta&0\\\sin\theta&\cos\theta&0\\0&0&1\end{pmatrix}
$$

自测：`Rz(90)@x=y`、`Rx(90)@y=z`、`Ry(90)@z=x`，正交 $\det=+1$、360° 回单位阵，
`Rodrigues(z,π/2)==Rz(90)`（同约定）。

## 2. 欧拉角 / Tait-Bryan：`eulerMat` / `mat_to_euler`（12 轴序 × 内外旋）

`EULER_KEYS` 12 种：真欧拉 `zxz xyx yzy zyz xzx yxy`（两轴重复）与 Tait-Bryan
`xyz yzx zxy xzy zyx yxz`（三轴各异）。**角度按序列位置取值**：`ths[i]` 绕 `key[i]`
（位置角，保证真欧拉三个角独立、可表示任意旋转；旧版按轴名取值使真欧拉首=末角、
不能满射，已修正）。设 key=$k_0k_1k_2$：

- 内旋 `ex=False`（绕动轴）顺序右乘：$R=R_{k_0}(ths_0)R_{k_1}(ths_1)R_{k_2}(ths_2)$
- 外旋 `ex=True`（绕固定轴）逆序左乘：$R=R_{k_2}(ths_2)R_{k_1}(ths_1)R_{k_0}(ths_0)$

`mat_to_euler(R, key, ex)` 反解位置角：外旋先化为逆序内旋；内旋用**带符号置换
$P(\det=+1)$ 共轭**到规范序——三轴各异→ZYX（复用 `mat_to_eulerA`）、两轴重复→ZXZ
（复用 `mat_to_eulerB`）——再按被翻转轴的符号还原角度。自测对 12 轴序 × 内外旋
各 12 个随机旋转往返重建。

**万向锁**规范回退（回退解仍精确重建，但欧拉角不唯一）：ZYX 在 pitch=±90° 取 yaw=0；
ZXZ 在章动=0/180° 取进动=0。

## 3. 五表示枢纽互转 `to_rt` / `from_rt`

以 $(R,t)$ 为枢纽：`to_rt(kind, vals, ea, eb)`、`from_rt(R, t, ea, eb)`，
`ea/eb=(order, ex)` 为两组欧拉的规格（默认 `DEF_EA=('zyx',False)`、`DEF_EB=('zxz',False)`）。
非矩阵表示只含旋转（$t=0$），位移仅存于 4x4 矩阵（§7）。`KINDS`/`LABELS` 给出五表示。
视图「转换」= `to_rt(基准) → from_rt → 写回其余四组`；矩阵创建已并入转换。

## 4. 轴角 `Rodrigues` / `aa_to_mat` / `mat_to_aa`

$$R=I+\sin\theta\,K+(1-\cos\theta)K^2,\quad K(\hat n)=\begin{pmatrix}0&-n_z&n_y\\n_z&0&-n_x\\-n_y&n_x&0\end{pmatrix}$$

`aa_to_mat(axis,deg)` 零轴→单位阵。`mat_to_aa(R)->[nx,ny,nz,θ度]` 由迹求角、反对称求轴；
**奇异分支**：θ≈0 返回 `[0,0,1,0]`；θ≈180° 由 $(R+I)/2$ 对角最大分量求轴（避免 nan/零轴）。

## 5. 四元数 `q_to_mat` / `mat_to_q`

`q_to_mat([w,x,y,z])` 自动归一、零→单位阵。`mat_to_q` Shepperd 最大分量分支
（trace>0 走 w，否则最大对角元分支），**规范 w≥0**（双覆盖取半支）后归一。

## 6. 向量对旋转 `getRotAxis` / `getRotAngle` / `rotMatByUV`（保留原功能）

$\hat n=(v\times u)/\|v\times u\|$（`crossMatrix(v)@u`），$\theta=\arccos\frac{v\cdot u}{\|v\|\|u\|}$；
`rotMatByUV(v,u)=Rodrigues(getRotAxis, getRotAngle)` 把 v 方向转到 u（保模长）。

## 7. 4x4 齐次 `mat4` / `split4` / `ortho_project` / `invert`

$T=\begin{pmatrix}R&t\\0&1\end{pmatrix}$，$T^{-1}=\begin{pmatrix}R^\top&-R^\top t\\0&1\end{pmatrix}$。
`split4` 拆旋转块（经 `ortho_project` **SVD 投影**到最近 $\det=+1$ 旋转，容忍手输非正交）
与末列位移；`invert(R,t)=(Rᵀ,-Rᵀt)`。反演核心方法保留供调用，但视图不再显示“反演”按钮。

## 8. 球面插值 `q_slerp` / `slerp_rt`

短弧 slerp（dot<0 翻转、近重合退化为线性+归一）；`slerp_rt` 旋转走 slerp、位移线性。
核心保留作插值 utility（视图动画为步进式，见 §10）。

## 9. 自诉字典 `TOOL_INFO`

```python
TOOL_INFO = {'desc': '三维旋转演示：双欧拉(12轴序)/轴角/四元数/4x4 + 物体动画',
             'features': ['五表示选基准互转', '12 轴序内旋/外旋双欧拉方案',
                          '立方体/球体贴图与步进平移旋转动画', '4x4 齐次位移与反演']}
```

## 10. 视图：物体、动画与转换

窗口 1280×800。左 `uiKit.PlotPane` 3D 子图；右**可滚动**面板（Canvas+Scrollbar，
容纳全部分组），分组：

| 分区 | 控件 |
|---|---|
| 基准与转换 | 同一行：基准下拉(五表示) + 同步按钮 |
| 欧拉A / 欧拉B | 各：轴序下拉(12) + 内/外旋下拉 + 序列提示(z→y→x) + 角1/2/3 位置角 |
| 轴角 / 四元数 | 4 输入框 |
| 4x4 齐次矩阵 | 4×4 网格（末行 0001 禁用，末列位移） |
| 物体参数 | 贴图路径+浏览(filedialog)、形状 cube/sphere+生成、初始源点/终点、边长/偏移/轴长。默认经 `resourceKit.resource_path('imgs','earth.png')` 载入 `utils/resources/imgs/earth.png` 并选中 sphere |
| 运动 | 平移 dx/dy/dz（每步叠加） |
| 物体状态 | 实时源点/实时终点/实时夹角（只读，每步刷新；夹角=物体三轴与世界三轴夹角） |
| 显示 | axis/网格/转轴/参考系 复选 + 坐标范围 axL/axR |
| 动画控制 | `uiKit.Transport`：第一行 ⏮ ▶ ⏭ ↺、速度与 fps；第二行进度滑条与左右步数端点（无硬帽）；忙时禁用计算控件但保留复位 |
| 计算输出 | `uiKit.InfoBox`：基准/步数 k/目标 θ+轴/目标位移 t |

**Body**（保留原几何）：`p0` 旋转中心、坐标架 `x/y/z`、向量 `v`、`traces`；
`orientation` 保存物体局部到世界的刚体姿态，球体贴图与坐标架共用该矩阵。
立方体 `np.indices((2,2,2))*cd-offset+p0`，无贴图球体使用 64×33 参数网格；
`moveWith(r,R)` 基于旧 `p0` 一次性计算并提交坐标架、向量和全部纹理顶点，再执行
`p0+=r`、`orientation=R@orientation` 并追加 trace，避免几何与贴图看到不同变换帧。
PIL 用于保留原始宽高比的贴图预处理（最长边上限 2048）。
贴图资源遵循工作区约定：图片统一放在 `utils/resources/imgs/`，视图只调用
`resourceKit.resource_path('imgs', 'earth.png')`，不拼绝对路径；`TOOL_INFO.resources`
声明 `['imgs/earth.png']`，Manager 文件夹导出复制为 `resources/imgs/earth.png`，
单文件/exe 导出 Base64 内嵌后由 `resourceKit` 还原到临时缓存。
绘制改为**增量场景**：`_build_scene` 一次性建好坐标架/向量/转轴线元与无贴图形状
`Poly3DCollection`，每帧 `_update_scene` 只写顶点（`col._vec` 原位更新，避免重建 Path）
与线元数据后 `draw_idle`；不再 `fig.clear` / `voxels` / `plot_surface`。有贴图球体使用
**320×320 球面纹理映射**：按当前相机和物体朝向对球面法线采样原始贴图，双线性插值后
显示为透明背景 sprite；不再把球体抽稀成 25×25 的马赛克网格。有贴图立方体使用六个
**高分辨率屏幕空间贴图面**：源图居中裁成正方形并以 LANCZOS 缩至最长边 1024。
每面先将当前 3D 顶点投影到显示像素，再求单应矩阵用 PIL 做精确透视 warp；
旧仿射方案只能对齐四边形三个角，第四角会随视角/平移漂移。贴图使用
`IdentityTransform` 和正式视图范围，避免把投影坐标再次送入 `transData`，并按深度
排序绘制。球体贴图与立方体贴图都随物体旋转、平移和相机视角更新。原始图片保留
宽高比且最长边上限 2048。无贴图球体保留 64×33 网格。单 3D axes 的 figure 设 `layout_engine='none'` 省去每帧
tight_layout 开销。

**转换交互**：输入框 Return/FocusOut 仅当该组为基准时 `convert()`；切换基准/轴序/内外旋
立即同步。`convert` 读基准→`to_rt`(带 ea/eb)→非矩阵基准位移取矩阵末列→`from_rt`→写回其余。
`invert`/`split_euler` 核心方法保留供调用，但不再显示“反演/拆解”按钮。非法输入回退
上次良值不崩溃。

**步进动画**（保留原语义，计算与 UI 线程分离）：`move_step` 先刷新 R（读基准），
`body.moveWith(dx,R)`；⏮ 用 `inv(R)`、`-dx` 逆步；▶ 由 `uiKit.StepThread` 驱动——
工作线程按更新频率执行 `moveWith` 并把结果入队（频率为单个 Spinbox，**0 = 计算
之间不间隔**；`on_busy=tr.set_busy` 在忙时禁用播放、步进、滑条、端点和速度，
复位仍可中断），UI 线程 pump 取最新结果应用
（`set_progress` + `_update_scene`），到窗口末端自动停；⏭ 单步；↺ 重置（重生成
Body、k=左端点）。拖进度滑条 `_on_prog` 先 `tr.set_busy(True)`，经 `uiKit.async_call`
在工作线程重生成 Body 并
replay 到目标步数（代际号防过期结果），回 UI 线程应用并清除忙标志；`ttk.Scale.set()`
也会触发 command，故 `_on_prog` 用等值保护和范围守卫防回环。Transport 左右端点
经 `on_range` → `_on_steps_range` 定义实际回放子区间，无硬帽；当前 k 超出区间时
异步 seek 到夹取后的位置。每步刷新物体状态与 InfoBox。

## 11. 代码结构对照

| 位置 | 函数/类 | 内容 | 章节 |
|---|---|---|---|
| rot.py | `Rx/Ry/Rz`、`norm/crossMatrix` | 标准右手基本矩阵、叉乘 | §1 |
| rot.py | `eulerMat`/`mat_to_euler`/`EULER_KEYS` | 12 轴序×内外旋合成/共轭反解 | §2 |
| rot.py | `to_rt`/`from_rt`/`KINDS/LABELS` | 五表示枢纽（ea/eb 规格） | §3 |
| rot.py | `Rodrigues`/`aa_to_mat`/`mat_to_aa` | 轴角（0/180 分支） | §4 |
| rot.py | `q_to_mat`/`mat_to_q` | 四元数（Shepperd，w≥0） | §5 |
| rot.py | `getRotAxis/getRotAngle/rotMatByUV` | v→u 旋转 | §6 |
| rot.py | `mat4/split4/ortho_project/invert` | 4x4+SVD+反演 | §7 |
| rot.py | `q_slerp/slerp_rt` | 球面插值 | §8 |
| rotGUI.py | `Body` | 几何+PIL 贴图+matplotlib 绘制+moveWith | §10 |
| rotGUI.py | `RotApp` | 可滚动面板、基准同步、步进动画、状态 | §10 |

自测（`python rot.py`，71 项）：右手+正交 360°（5）、eulerMat 12 轴序内外旋乘积（12）、
mat_to_euler 12×2 往返（24）、默认欧拉/同约定（3）、万向锁回退（4）、v→u（3）、
轴角奇异+往返（4）、四元数分支/w≥0/往返（4）、五表示枢纽往返（5）、
4x4/SVD/反演/末行（5）、slerp 中点/端点（2）。

真实 Tk 可见像素回归：生成正方形双色纹理，分别在初始视图、刚体平移、
手动旋转视角、大倾角视角和窗口缩放后，从 `FigureCanvasTkAgg` 的可见 RGBA
像素中采样当前最前方贴图面的中心与象限；五组颜色均精确对应纹理 UV。球体另校验
物体旋转后纹理数据变化，手动改变相机后纹理仍可见于物体中心。另校验矩形贴图居中
裁成正方形、`moveWith` 后 `orientation == R @ orientation_old`、全部顶点等于同一
刚体变换、逆步可恢复，以及加载贴图前后物体位置/顶点不变。
