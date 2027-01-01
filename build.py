"""打包脚本：GUI、Shell、安装包三个 exe。用法：python build.py"""
import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(BASE, "dist")
BUILD = os.path.join(BASE, "build")

try:                        # 有些控制台是 GBK/cp1252，中文 print 会直接炸
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def run(args):
    print(">>", " ".join(args))
    subprocess.check_call(args, cwd=BASE)


def main():
    py = sys.executable
    common = [py, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", DIST,
              "--workpath", BUILD, "--specpath", BUILD]

    if "--setup-only" not in sys.argv:
        run(common + ["--onefile", "--windowed", "--name", "FileOrganization",
                      os.path.join(BASE, "run_gui.py")])
        run(common + ["--onefile", "--console", "--name", "FileOrganization-cli",
                      os.path.join(BASE, "run_cli.py")])

    # 安装包把两个 exe 装进自己肚子里，用户只下载 setup 也能装
    payload = os.path.join(DIST, "FileOrganization.exe")
    cli = os.path.join(DIST, "FileOrganization-cli.exe")
    for p in (payload, cli):
        if not os.path.exists(p):
            raise SystemExit("缺少 %s，先跑一次完整打包" % p)
    run(common + ["--onefile", "--windowed", "--name", "FileOrganization-Setup",
                  "--add-data", "%s;payload" % payload,
                  "--add-data", "%s;payload" % cli,
                  os.path.join(BASE, "run_setup.py")])

    print("\n产物：")
    for n in ("FileOrganization.exe", "FileOrganization-cli.exe",
              "FileOrganization-Setup.exe"):
        p = os.path.join(DIST, n)
        if os.path.exists(p):
            print("  %-32s %.1f MB" % (p, os.path.getsize(p) / 1048576.0))


if __name__ == "__main__":
    main()
