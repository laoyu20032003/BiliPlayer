"""PyInstaller 打包入口：用绝对导入加载 bilimgr.app（避免相对导入报错）。"""

from bilimgr.app import main

if __name__ == "__main__":
    raise SystemExit(main())
