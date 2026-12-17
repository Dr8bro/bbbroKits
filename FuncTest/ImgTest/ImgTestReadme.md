# ImgTest 图像算法测试台

![ImgTest 界面](../../utils/screenshots/ImgTest.png)

*界面截图：NumPy 图像算法在 lena 灰度图上的计算结果（magma 伪彩显示）。*

`FuncTest/ImgTest/` 复用 `testViewKit` 的参数、计算、绘图与代码生成框架，把
NumPy 与 SciPy 的图像/矩阵算法静态注册为 provider：输入统一是一张图片，输出
按数据类型显示为热图、曲线或文本。

## 运行与自测

```bash
python FuncTest/ImgTest/ImgTestGUI.py
python FuncTest/ImgTest/ImgTest.py                        # IMGTEST_SELFTEST_OK 40
python FuncTest/ImgTest/ImgTestCore/numpyImgTest.py       # NUMPY_IMGTEST_OK 34
python FuncTest/ImgTest/ImgTestCore/scipyImgTest.py       # SCIPY_IMGTEST_OK 17
```

依赖 NumPy、SciPy、Matplotlib 与 Pillow。界面顶部按「脚本 → 主类 → 子类 → 函数」
选择用例，脚本下拉项即 provider 标签（`NumPy 图像算法` / `SciPy 图像算法`）。

## 资源与图片输入

- 所有图片统一放在 `utils/resources/imgs/`，`TOOL_INFO['resource_dirs'] = ['imgs']`
  声明共享资源目录，Manager 导出文件夹时自动带入。
- `numpyImgTest.KNOWN_IMAGES` 列出 9 张内置图（cameraman / house / lena256 /
  lena512 / lenaGray256 / lenaGray512 / mandrill / mandrillGray / earth）；
  `available_images()` 同时扫描 `utils/resources/` 下全部 `.png/.jpg/.jpeg/.bmp/.gif/.tif/.tiff`，
  新增图片直接放入资源目录即可出现在输入下拉。
- 输入默认 `imgs/lenaGray256.tif`；路径一律经
  `resourceKit.resource_path(tool, filename)` 解析，不拼工作区绝对路径。
- `numpyImgTest.py` 自测会校验全部可用图片能被 Pillow 正常打开（`NUMPY_IMGTEST_OK 34`
  = 11 张图片 + 23 个函数）。

## Provider 与算法

`ImgTestCore/imgProviders.py` 注册两个 provider：

| Provider | 主类 → 子类 | 函数 |
|---|---|---|
| `numpyImgTest.py`（NumPy 图像算法） | 逐元素运算 → 基础变换 | absolute / square / sqrt_abs / log1p_abs / clip / mean_axis / std_axis |
| | 逐元素运算 → 颜色通道 | rgb_to_gray / channel |
| | 空间滤波 → 平滑 | box_blur / median_3x3 / resize_nearest / pad_edge |
| | 空间滤波 → 边缘 | sobel_magnitude |
| | 频域变换 → 傅里叶分析 | fft_magnitude / fft_complex |
| | 频域变换 → 频率滤波 | gaussian_lowpass / gaussian_highpass |
| | 矩阵与几何 → 形状与方向 | transpose / rot90 / flip_left_right |
| | 矩阵与几何 → 矩阵运算 | matrix_norm / matrix_rank |
| `scipyImgTest.py`（SciPy 图像算法） | 平滑与滤波 → 平滑滤波 | gaussian_filter / median_filter / uniform_filter / gaussian_laplace |
| | 平滑与滤波 → 梯度与边缘 | sobel / laplace / prewitt |
| | 几何变换 → 缩放旋转 | rotate / zoom |
| | 形态学 → 二值形态学 | binary_dilation / binary_erosion / binary_opening / binary_closing / fill_holes |
| | 形态学 → 距离与标注 | distance_transform_edt / label / center_of_mass |

- 每个函数用 `funcKit.FuncSpec` 声明：图片输入、可调参数（阈值、σ、核大小、角度、
  迭代次数等）与输出类型 `{'kind': 'image', 'labels': ...}`；`label` 返回
  `labels / count` 两个输出。
- 二进制形态学与距离变换系列先按「灰度 > threshold」得到前景掩码；`scipyImgTest`
  复用 `numpyImgTest.available_images()` 与 `gray()` 灰度化。
- `ImgTest.py` 自测用默认参数对全部 40 个函数各执行一次
  `funcKit.compute_frame()`，保证静态注册项全部可调用且无异常。

## 界面与功能

- 右侧参数区按函数签名自动生成；可编辑图片输入、参数取值与输出项勾选。
- 输出按 `kind` 显示：图像结果为带色标的热图，支持颜色图、矩阵标注与布局选项；
  其余二维数组、曲线与标量按通用规则显示。
- F5 异步计算；支持可逆动画、生成独立测试代码与 Manager 导出。
- 界面文字与主题统一由 `uiKit.apply_theme` 处理，绘图窗格提供 Grid / Legend
  开关与 Matplotlib 导航工具。

## 架构

```text
FuncTest/ImgTest/ImgTest.py                     核心与静态注册表（PROVIDERS、TOOL_INFO）
FuncTest/ImgTest/ImgTestGUI.py                  视图入口（ImgTestApp，1420x900）
FuncTest/ImgTest/ImgTestCore/imgProviders.py    provider 注册表
FuncTest/ImgTest/ImgTestCore/numpyImgTest.py    NumPy 图像算法
FuncTest/ImgTest/ImgTestCore/scipyImgTest.py    SciPy ndimage 图像算法
utils/kits/testViewKit.py                       参数、计算、绘图与代码生成层
utils/kits/funcKit.py                           规格、输入生成、组合与调用引擎
utils/kits/funcTestRender.py                    绘图、输出角色与动画混入
utils/kits/uiKit.py                             主题、PlotPane、Transport 与异步工具
utils/kits/resourceKit.py                       资源路径解析
```

Manager 按工具解析顶层静态 import 闭包，`ImgTestCore/` 在平铺与嵌套布局中保持
同名，支持单文件/文件夹导出与 PyInstaller 打包。
