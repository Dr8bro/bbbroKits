"""kits — 各视图共享的基础组件包。

- uiKit.py：Tk/matplotlib 通用 UI 组件（PlotPane、Transport、InfoBox、
  PanelMixin、StepThread、async_call、字体/配色/colormap 助手等）。
- colorKit.py：与领域无关的分段颜色插值。

- funcKit.py：numpy「核函数」测试引擎（函数自省、输入生成、组合方案 Plan、
  计算帧 compute_frame）。

- resourceKit.py：按 utils/resources/<tool>/ 规则统一定位贴图/数据资源。

视图与 manager 用扁平名导入（from uiKit import …、import funcKit as fk），
启动前把 ROOT/utils/kits 加入 sys.path / PYTHONPATH 即可命中本包内模块。
"""
