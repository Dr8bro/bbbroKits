# -*- coding: utf-8 -*-
"""ImgTestView — 矩阵与图像算法测试工具。"""
import pathlib
import sys
import tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent / 'utils' / 'kits'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / 'ImgTestCore'))
from uiKit import apply_theme
from testViewKit import App
import ImgTest


class ImgTestApp(App):
    window_title = 'ImgTest — 图像算法测试台'
    window_geometry = '1420x900'
    window_minsize = (1120, 700)


def main():
    root = tk.Tk()
    apply_theme(root, enabled=ImgTest.TOOL_INFO.get('theme', True) is not False)
    script = sys.argv[1] if len(sys.argv) > 1 else None
    ImgTestApp(root, ImgTest.PROVIDERS, script)
    root.mainloop()


if __name__ == '__main__':
    main()
