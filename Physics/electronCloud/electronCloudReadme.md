# electronCloud — 氢样电子云绘制

![electronCloud 界面](../../utils/screenshots/electronCloud.png)

*界面截图：2pz 氢样电子云：6000 个可见采样点、密度截面与径向概率分布。*

基于 SciPy 的氢样轨道波函数、概率采样、三维电子云、密度截面与径向概率演示。支持固定种子复现、逐批动画、反向播放、截面切换、相位着色及自动/手动显示范围。

## 三层结构

- `electronCloudCore.py`：波函数、密度、逆 CDF 采样、帧模型与自检。
- `electronCloudDict.py`：17 个轨道预设、量子数范围、采样/显示默认值、界面文案与预设归一化检查。
- `electronCloudGUI.py`：Tk/Matplotlib 交互与绘图。

依赖方向为 `GUI → Dict → Core`。Core 不导入 Dict 或 GUI；Dict 只保存声明数据，并通过 Core 的公开函数校验预设。

## 运行

```bash
D:/anaconda3/python.exe Physics/electronCloud/electronCloudCore.py
D:/anaconda3/python.exe Physics/electronCloud/electronCloudDict.py
D:/anaconda3/python.exe Physics/electronCloud/electronCloudGUI.py
```

需安装 NumPy 与 SciPy；启动 GUI 另需 Matplotlib 和 Tk。

## 扩展方式

修改轨道下拉项时编辑 `electronCloudDict.py` 的 `ORBITAL_PRESETS`，元组为 `(n, l, m, label)`；新增任意量子数轨道无需改预设，可直接在界面输入。修改采样点数、每帧新增、随机种子、显示开关、截面与提示文案时编辑 Dict。新增采样算法或密度模型时在 Core 实现，再由 GUI 或 Dict 接入。

## 兼容性

纯计算导入 `electronCloudCore`，轨道预设与界面配置从 `electronCloudDict` 读取；两者职责分离，Core 不加载界面配置。
