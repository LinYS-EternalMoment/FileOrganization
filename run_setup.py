"""安装向导入口：dist\\FileOrganization-Setup.exe。加 --uninstall 即为卸载。"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fileorg import setup_app


def main():
    sys.exit(setup_app.main())


if __name__ == "__main__":
    main()
