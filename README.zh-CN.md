# bbbroKits — 交互式科学与工程工具箱

**中文** | [English](README.md)

`bbbroKits` 是一个由 **32 个 Tkinter 交互工具 + 统一管理器** 组成的桌面工具箱：
涵盖算法可视化、函数测试台、数学与物理仿真、光学工作台、媒体处理与通用编解码。
每个工具都由纯逻辑核心（可脱离界面独立自测）、Tk/Matplotlib 界面与独立 Readme 构成。

![manager](utils/screenshots/manager_zh.png)

| 词云（`wordCloud`） | 电子云（`electronCloud`） | 图追踪（`graphTrace`） |
|---|---|---|
| <img src="utils/screenshots/wordCloud.png" width="280"> | <img src="utils/screenshots/electronCloud.png" width="280"> | <img src="utils/screenshots/graphTrace.png" width="280"> |

全部 33 张代表性功能截图见 [utils/screenshots](utils/screenshots/screenshotsReadme.md)。

## 快速开始

```bash
pip install numpy scipy matplotlib pillow pymupdf jieba wordcloud
# 可选：cryptography（codecBox 现代加密）、torch（mandelbrot CUDA）、pyvista（remotePlot 三维）
python start.py
```

`start.py` 打开管理工作台（`utils/manager/managerGUI.py`），可运行自测、启动各 GUI、
预览文档、检查依赖、把工具导出为独立脚本/文件夹或用 PyInstaller 打包为 exe。每个工具
也可以单独启动，例如 `python Algorithm/graphTrace/graphTraceGUI.py`。

## 工具一览

### Algorithm — 算法与迭代可视化

| 工具 | 简介 |
|---|---|
| [graphTrace](Algorithm/graphTrace/graphTraceReadme.md) | 图问题工作台：最短路径、TSP、蚁群与最小生成树，自动适配任务/算法对图类型的要求 |
| [optTrace](Algorithm/optTrace/optTraceReadme.md) | 优化算法动态演示：PSO、差分进化、模拟退火、坐标下降与 SciPy 优化器 |
| [sortTrace](Algorithm/sortTrace/sortTraceReadme.md) | 排序算法逐步动画：冒泡/选择/插入/快速/归并/堆排序与实时比较计数 |

### FuncTest — 函数测试台

| 工具 | 简介 |
|---|---|
| [ImgTest](FuncTest/ImgTest/ImgTestReadme.md) | 图像算法测试台：NumPy/SciPy 滤波、频域、形态学与几何算法，共享资源图片 |
| [LibTest](FuncTest/LibTest/LibTestReadme.md) | 动态库检查台：按签名探查未知模块/类/函数并绘出探测结果 |
| [PlotTest](FuncTest/PlotTest/PlotTestReadme.md) | 函数绘图测试台：曲线、热图、子图、动图、三维曲面与测试代码生成 |
| [TextTest](FuncTest/TextTest/TextTestReadme.md) | 函数文本测试台：参数组合与结构化文本结果报告 |

### Math — 数学演示

| 工具 | 简介 |
|---|---|
| [curveTrace](Math/curveTrace/curveTraceReadme.md) | 参数曲线逐点生成动画与几何构造演示 |
| [distRelations](Math/distRelations/distRelationsReadme.md) | 概率分布推导关系图与 PDF/CDF 对比 |
| [dynSys](Math/dynSys/dynSysReadme.md) | 动力系统工具箱：9 个系统、9 种绘图（动画、相图、庞加莱截面、分岔、李雅普诺夫…） |
| [fourier](Math/fourier/fourierReadme.md) | 级数逼近：Fourier/Taylor/Legendre/Chebyshev 逐项动画 |
| [fractal](Math/fractal/fractalReadme.md) | 23 种分形生成器（Koch、Hilbert、IFS、函数级数…）与逐层细化动画 |
| [mandelbrot](Math/mandelbrot/mandelbrotReadme.md) | Mandelbrot/Julia 探索：点击弹出 Julia 窗口、深度缩放、可选 PyTorch CUDA |
| [rot](Math/rot/rotReadme.md) | 三维旋转工作台：欧拉角/轴角/四元数/4×4 矩阵转换与纹理球体、立方体动画 |
| [scipyDist](Math/scipyDist/scipyDistReadme.md) | SciPy 概率分布：PDF 曲线与采样直方图，多参数对比 |
| [surfaceQuadrics](Math/surfaceQuadrics/surfaceQuadricsReadme.md) | 二次曲面生成：截面、母线/生成曲线与方程读数同步变化 |

### MediaLib — 媒体处理

| 工具 | 简介 |
|---|---|
| [pdfBox](MediaLib/pdfBox/pdfBoxReadme.md) | 本地 PDF 工作台：预览、拆分合并、旋转、提取文字/图像、元数据、压缩与 AES-256 加密 |
| [wordCloud](MediaLib/wordCloud/wordCloudReadme.md) | 词云工作台：jieba 分词、TF-IDF/TextRank 关键词、图片蒙版/几何形状、明暗着色与预设 |

### Optics — 光学演示

| 工具 | 简介 |
|---|---|
| [cavity](Optics/cavity/cavityReadme.md) | 谐振腔分析：ABCD 矩阵、高斯模、稳定性图与参数扫描 |
| [crystal](Optics/crystal/crystalReadme.md) | 晶体光学与偏振：折射率椭球、波片、锥光干涉、马吕斯定律 |
| [diffraction](Optics/diffraction/diffractionReadme.md) | 单帧衍射：角谱、Fresnel、Fraunhofer、Kirchhoff 传播与透镜傅里叶变换 |
| [foxLi](Optics/foxLi/foxLiReadme.md) | Fox-Li 矩形/圆形腔模迭代 |
| [gain](Optics/gain/gainReadme.md) | 增益介质与纵模：线型、饱和与纵模频率 |
| [interfere](Optics/interfere/interfereReadme.md) | 干涉演示：杨氏、洛埃、牛顿环、迈克尔逊、法布里–珀罗等 11 组 |
| [rateEq](Optics/rateEq/rateEqReadme.md) | 激光速率方程：可编辑能级/跃迁表与时域布居、光子数动力学 |
| [raypath](Optics/raypath/raypathReadme.md) | 二维几何光线追迹：自定义光学表面序列、Snell/Fresnel 定律 |
| [spectrum](Optics/spectrum/spectrumReadme.md) | 波长/颜色与辐射谱：CIE 色度图、黑体辐射、巴耳末谱线、加色混合 |

### Physics — 物理仿真

| 工具 | 简介 |
|---|---|
| [atomic](Physics/atomic/atomicReadme.md) | 元素周期表与原子态：电子组态、微观态枚举求谱项、洪特规则、M1 跃迁、逐级电离 |
| [electronCloud](Physics/electronCloud/electronCloudReadme.md) | 氢样电子云：波函数、概率采样、三维电子云、密度截面与径向概率分布 |
| [gravSim](Physics/gravSim/gravSimReadme.md) | 多体引力仿真：2D/3D 轨道、25 个内置系统、守恒量诊断与精确单步后退 |

### Tools — 通用工具

| 工具 | 简介 |
|---|---|
| [codecBox](Tools/codecBox/codecBoxReadme.md) | 左右格式转换工作台：25 种格式、压缩解压与 AES-GCM/ChaCha20/Fernet/XOR 加解密 |
| [remotePlot](Tools/remotePlot/remotePlotReadme.md) | TCP 远程绘图：按 Client/图窗 ID 接收 JSON 并独立绘图 |

## 目录结构

```text
bbbroKits/
├─ start.py                 # 统一入口 -> utils/manager/managerGUI.py
├─ README.md / README.zh-CN.md
├─ Algorithm/  FuncTest/  Math/  MediaLib/  Optics/  Physics/  Tools/
│  └─ <tool>/               # <tool>GUI.py、核心（<tool>Core.py + <tool>Dict.py 或 <tool>.py）、<tool>Readme.md
└─ utils/
   ├─ manager/              # 管理器核心、界面、设置与中英文文案
   ├─ kits/                 # 共享 UI/计算组件（uiKit、funcKit、testViewKit、resourceKit…）
   ├─ resources/            # imgs/（图片）与 texts/（文本语料），供各工具共享
   └─ screenshots/          # 33 张界面截图与 screenshotsReadme.md 索引
```

- 管理器扫描根目录下除 `utils/` 外的一级文件夹中的 `*GUI.py` 来发现工具；新增一个包含
  `<name>GUI.py`、核心与 Readme 的文件夹后即可出现在管理器中。
- 图片与文本语料统一通过 `resourceKit.resource_path(tool, filename)` 从
  `utils/resources/imgs` 与 `utils/resources/texts` 加载；管理器文件夹导出会按
  `TOOL_INFO['resources']` / `resource_dirs` 声明的资源一并打包。

## 测试

每个工具的核心都可以在命令行独立自测，例如 `python Algorithm/graphTrace/graphTrace.py`；
管理器自测为 `python utils/manager/manager.py`。2026-12-17 全量测试中，32 个工具核心
自测与管理器自测全部通过，并基于真实运行的界面截取了全部截图。完整截图清单见
[utils/screenshots/screenshotsReadme.md](utils/screenshots/screenshotsReadme.md)，
管理器功能详见 [管理器 Readme](utils/manager/managerReadme.md)。
