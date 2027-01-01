"""Shell 模式入口（控制台版）。"""
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _utf8_console():
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    for s in ("stdout", "stderr"):
        try:
            getattr(sys, s).reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


from fileorg import shell_mode


def main():
    _utf8_console()
    args = sys.argv[1:]
    if args and os.path.isdir(args[0]):
        sh = shell_mode.Shell(args[0])
        rest = args[1:]
        if rest:
            return sh.exec_line(" ".join(rest))
        return sh.run()
    return shell_mode.run(args or None)


if __name__ == "__main__":
    sys.exit(main() or 0)
