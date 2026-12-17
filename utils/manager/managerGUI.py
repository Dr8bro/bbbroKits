"""managerGUI — 统一管理工作台入口（tkinter/ttk，配套同目录 manager.py）。

左侧工具树（按顶层文件夹自动扫描分组，另含「已导出工具」组，双击启动 GUI，
可刷新），右侧上方显示当前工具；操作区分为选中工具与全局操作两栏，
进程管理位于工具按钮下方，包含环境嗅探、自测与 GUI 启动；主题单列，下方实时输出。
代码统计与工具信息均输出到输出框。
界面支持中英文即时切换；语言与主题预设持久化到 Python 配置文件。导出路径
持久化到 utils/manager/managerExports.py，失效自动删除；关闭时按工具树格式重写
managerReadme 第一章。工具信息来自各核心内置的 TOOL_INFO 自诉字典。

按职责拆分：managerTexts（中英文文案）、managerToolTexts（英文工具简介）、
managerSettings（配置/环境缓存/翻译）、managerDialogs（AutoScrollbar 与
ThemeDialog）、managerActions（运行/进程/结构/文档/导出操作混入）、
managerApp（App 界面组装与主逻辑）、managerGUI（本入口）。
运行：python utils/manager/managerGUI.py，或根目录 python start.py
"""
import pathlib
import sys
import tkinter as tk

_HERE = pathlib.Path(__file__).resolve().parent
for _path in (_HERE.parent / 'kits', _HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from managerApp import App


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
