"""GUI 入口：双击 exe 打开的就是这个；带参数时也当常驻助手用。"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fileorg import gui


def main():
    argv = sys.argv[1:]
    if "--agent" in argv:
        from fileorg import agent
        agent.run_agent()
        return
    if "--auto-clean" in argv:
        from fileorg import agent
        agent.clean_now()
        return
    if "--auto-tidy" in argv:
        from fileorg import agent
        dirs = [a for a in argv if os.path.isdir(a)]
        agent.tidy_now(dirs or None)
        return
    args = [a for a in argv if not a.startswith("-")]
    root = next((a for a in args if os.path.isdir(a)), None)
    gui.run(root)


if __name__ == "__main__":
    main()
