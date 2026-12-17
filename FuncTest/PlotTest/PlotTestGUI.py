# -*- coding: utf-8 -*-
"""PlotTestView — 普通函数绘图测试工具。"""
import pathlib
import sys
import tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'PlotTestCore'))
from uiKit import apply_theme
from testViewKit import App
import PlotTest


class PlotTestApp(App):
    window_title = 'PlotTest — 函数绘图测试台'
    window_geometry = '1360x880'
    window_minsize = (1080, 680)


def main():
    root = tk.Tk()
    apply_theme(root, enabled=PlotTest.TOOL_INFO.get('theme', True) is not False)
    script = sys.argv[1] if len(sys.argv) > 1 else None
    PlotTestApp(root, PlotTest.PROVIDERS, script)
    root.mainloop()


if __name__ == '__main__':
    main()
