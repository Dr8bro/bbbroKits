"""start — 工具箱统一启动入口：打开 utils/manager/managerGUI.py 管理工作台。

运行：python start.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
MANAGER_DIR = ROOT / 'utils' / 'manager'
if str(MANAGER_DIR) not in sys.path:
    sys.path.insert(0, str(MANAGER_DIR))

from managerGUI import main


if __name__ == '__main__':
    main()
