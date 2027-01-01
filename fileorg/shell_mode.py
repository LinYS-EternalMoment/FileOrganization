"""Shell 模式：终端里整理。除了常规命令，还有本工具自己的快捷命令和集成命令。"""
import os
import time

from . import common as C
from . import core as CORE
from . import deps as D
from . import planner as PL
from . import scan as SC
from . import score as S

HELP = """File organization · Shell 模式

常规命令
  cd <目录>            切换整理的根目录
  tree [层数]          看目录结构
  scan                 扫描当前目录，给出整体情况
  score                只看整洁度评分（不动文件）
  plan                 生成整理计划（只预览）
  apply [-y]           执行计划（-y 表示连危险操作一起做）
  run [-y] [--dry]     一步到位：扫描+计划+执行
  undo                 撤销上一次执行
  clean [--dry]        清理垃圾文件（进垃圾站，不直接删）
  deps [文件]          看引用关系
  find <关键词>        按名字找文件
  dup                  查找内容重复的文件
  mode [local|ai|manual]  查看/切换中枢
  ai set <网址> <密钥> <模型>
  ai show / ai off
  help / exit

快捷命令（对应单一动作，对当前目录或指定目录生效）
  !mv <目标文件夹> <关键词>     把名字含关键词的文件移过去
  !cat <类型>                   把某类文件归到同名目录（图片/文档/视频…）
  !fixext                       修正与内容不符的扩展名
  !rename                       只重命名没意义的目录
  !dedup                        重复文件移入垃圾站
  !junk                         只清垃圾

集成命令（整套算法）
  :tidy      本地算法的全量智能整理
  :safe      只做无风险部分（跳过一切危险操作）
  :dev       开发目录模式：不拆工程，只清垃圾、修引用、整散落文件
  :media     媒体模式：图片视频按类型+年份归档
  :docs      文档模式：按类型+主题归档
  :audit     体检模式：只出报告和评分，一个文件都不动
  :full      全流程：整理 + 清垃圾 + 引用自检
"""

QUICK = {
    "!mv": "把名字含关键词的文件移到指定文件夹",
    "!cat": "把某一类文件归到同名目录",
    "!fixext": "修正扩展名与内容不符的文件",
    "!rename": "重命名没意义的目录",
    "!dedup": "重复文件移入垃圾站",
    "!junk": "只清理垃圾文件",
}

INTEGRATED = {
    ":tidy": "本地算法全量智能整理",
    ":safe": "只做安全操作",
    ":dev": "开发目录模式（保护工程）",
    ":media": "媒体归档模式",
    ":docs": "文档归档模式",
    ":audit": "只体检不改动",
    ":full": "整理+清理+自检",
}


def tokenize(line):
    out, buf, q = [], [], None
    for ch in line:
        if q:
            if ch == q:
                out.append("".join(buf))
                buf, q = [], None
            else:
                buf.append(ch)
        elif ch in "\"'":
            q = ch
        elif ch.isspace():
            if buf:
                out.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        out.append("".join(buf))
    return out


class Shell(object):
    def __init__(self, root=None, out=print):
        self.out = out
        self.hub = CORE.Hub(root or self._default_root(), log=self.out)
        self.quit = False

    def _default_root(self):
        cfg = C.load_config()
        d = cfg.get("last_dir")
        if d and os.path.isdir(d):
            return d
        return os.path.expanduser("~")

    # ---------- 入口 ----------
    def run(self, args=None):
        if args:
            return self.exec_line(" ".join(args))
        self.out("File organization %s · Shell 模式（help 看命令）" % VERSION)
        self.out("当前目录：%s" % self.hub.root)
        while not self.quit:
            try:
                line = input("fo> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line:
                self.exec_line(line)
        return 0

    def exec_line(self, line):
        parts = tokenize(line)
        if not parts:
            return 0
        cmd, args = parts[0], parts[1:]
        try:
            return self.dispatch(cmd, args)
        except Exception as e:
            self.out("出错：%s" % e)
            return 1

    def dispatch(self, cmd, args):
        low = cmd.lower()
        if low in ("help", "?", "h"):
            self.out(HELP)
        elif low in ("exit", "quit", "q"):
            self.quit = True
        elif low == "cd":
            self.cd(args)
        elif low == "tree":
            self.tree(args)
        elif low == "scan":
            self.scan()
        elif low == "score":
            self.score()
        elif low == "plan":
            self.plan()
        elif low == "apply":
            self.apply(args)
        elif low == "run":
            self.run_tidy(args)
        elif low == "undo":
            self.undo()
        elif low == "clean":
            self.clean(args)
        elif low == "deps":
            self.deps(args)
        elif low == "find":
            self.find(args)
        elif low == "dup":
            self.dup()
        elif low == "mode":
            self.mode(args)
        elif low == "ai":
            self.ai(args)
        elif low in QUICK:
            self.quick(low, args)
        elif low in INTEGRATED:
            self.integrated(low, args)
        else:
            self.out("不认识的命令：%s（help 看命令）" % cmd)
            return 1
        return 0

    # ---------- 常规 ----------
    def cd(self, args):
        if not args:
            self.out(self.hub.root)
            return
        p = os.path.abspath(os.path.expanduser(args[0]))
        if not os.path.isdir(p):
            self.out("目录不存在：%s" % p)
            return
        self.hub = CORE.Hub(p, log=self.out)
        self.out("当前目录：%s" % p)

    def tree(self, args):
        depth = int(args[0]) if args and args[0].isdigit() else 2
        root = self.hub.root
        for dirpath, dirnames, filenames in os.walk(root):
            rel = os.path.relpath(dirpath, root)
            lvl = 0 if rel == "." else rel.count(os.sep) + 1
            if lvl > depth:
                dirnames[:] = []
                continue
            if any(x in dirpath for x in (C.WORK_DIR, C.TRASH_DIR)):
                dirnames[:] = []
                continue
            mark = "/" if rel != "." else ""
            self.out("  " * lvl + (os.path.basename(dirpath) if rel != "." else root) + mark)
            for f in sorted(filenames)[:12]:
                self.out("  " * (lvl + 1) + f)
            if len(filenames) > 12:
                self.out("  " * (lvl + 1) + "…共 %d 个文件" % len(filenames))

    def scan(self):
        res = self.hub.scan()
        self.out(res.summary())
        self.out(self.hub.describe())
        self.out("整理前整洁度：%0.1f（%s）" % (
            S.evaluate([(i.rel, i.cat, i.size) for i in res.items], res.dirs,
                       junk_count=len(res.junk))["total"], "见 score"))

    def score(self):
        res = self.hub.res or self.hub.scan()
        ev = S.evaluate([(i.rel, i.cat, i.size) for i in res.items], res.dirs,
                        junk_count=len(res.junk))
        self.out("整洁度 %0.1f / 100（%s）" % (ev["total"], S.grade(ev["total"])))
        for k in S.WEIGHTS:
            self.out("  %-8s %5.1f  权重 %d" % (k, ev["parts"][k], S.WEIGHTS[k]))

    def plan(self):
        p = self.hub.make_plan()
        self.out(p.detail(120))

    def apply(self, args):
        yes = "-y" in args or "--yes" in args
        if not self.hub.plan:
            self.hub.make_plan()
            self.out(self.hub.plan.summary())
        dg = self.hub.plan.dangerous()
        if dg and not yes:
            self.out("有 %d 个危险操作，需要确认：" % len(dg))
            for o in dg[:10]:
                self.out("  · %s %s" % (o["op"], o.get("reason", "")))
            self.out("确认执行请输入 apply -y（不确认时只做安全部分）")
            rep = self.hub.apply(allow_danger=False)
        else:
            rep = self.hub.apply(allow_danger=True)
        self.out(rep.summary())

    def run_tidy(self, args):
        dry = "--dry" in args
        yes = "-y" in args or "--yes" in args
        r = self.hub.tidy(allow_danger=(yes and not dry) or dry, dry=dry)
        self.out(r["plan"].detail(60) if dry else r["plan"].summary())
        self.out(r["report"].summary())
        if r["after"]:
            self.out(S.report(r["before"], r["after"]))

    def undo(self):
        r = self.hub.undo()
        self.out("已回滚 %d 步，清掉空目录 %d 个%s"
                 % (r["undone"], r.get("pruned", 0),
                    ("，失败 %d" % len(r["errors"])) if r["errors"] else ""))

    def clean(self, args):
        dry = "--dry" in args
        plan, rep = self.hub.clean_junk(dry=dry, allow_danger=not dry)
        self.out(plan.summary())
        self.out(rep.summary())

    def deps(self, args):
        if not self.hub.graph:
            self.hub.scan()
        if args:
            p = args[0]
            if not os.path.isabs(p):
                p = os.path.join(self.hub.root, p)
            self.out(self.hub.describe(p))
        else:
            self.out(self.hub.describe())

    def find(self, args):
        if not args:
            self.out("用法：find 关键词")
            return
        kw = args[0].lower()
        res = self.hub.res or self.hub.scan()
        hits = [i for i in res.items if kw in i.name.lower()]
        for i in hits[:80]:
            self.out("  %s  [%s]" % (i.rel, i.cat))
        self.out("共 %d 个匹配" % len(hits))

    def dup(self):
        res = self.hub.res or self.hub.scan()
        seen, dups = {}, []
        for it in res.items:
            if it.size == 0 or it.size > 200 * 1024 * 1024:
                continue
            h = C.file_hash(it.path)
            if not h:
                continue
            key = (it.size, h)
            if key in seen:
                dups.append((seen[key], it))
            else:
                seen[key] = it
        for a, b in dups[:50]:
            self.out("  重复：%s  ==  %s" % (a.rel, b.rel))
        self.out("重复文件 %d 组" % len(dups))

    def mode(self, args):
        if args:
            m = args[0].lower()
            if m in ("local", "ai", "manual"):
                self.hub.mode = m
                self.hub.cfg["mode"] = m
                C.save_config(self.hub.cfg)
                self.out("中枢：%s" % m)
                return
        self.out("中枢：%s" % self.hub.mode)

    def ai(self, args):
        ai = self.hub.cfg.setdefault("ai", {})
        if not args or args[0] == "show":
            self.out("网址：%s\n密钥：%s\n模型：%s" %
                     (ai.get("base_url"), "已设置" if ai.get("api_key") else "未设置",
                      ai.get("model")))
            return
        if args[0] == "off":
            ai["api_key"] = ""
            C.save_config(self.hub.cfg)
            self.out("已清空密钥")
            return
        if args[0] == "set":
            if len(args) >= 2:
                ai["base_url"] = args[1]
            if len(args) >= 3:
                ai["api_key"] = args[2]
            if len(args) >= 4:
                ai["model"] = args[3]
            C.save_config(self.hub.cfg)
            self.out("AI 配置已保存")
            return
        self.out("用法：ai set <网址> <密钥> <模型> / ai show / ai off")

    # ---------- 快捷命令 ----------
    QUICK_OPTS = {
        "!junk": {"clean_junk": True, "organize": False, "rename_dirs": False,
                  "fix_ext": False, "dedup": False, "tidy_names": False,
                  "link_groups": False, "fine": False},
        "!rename": {"clean_junk": False, "organize": False, "fix_ext": False,
                    "dedup": False, "tidy_names": False},
        "!fixext": {"clean_junk": False, "organize": False, "rename_dirs": False,
                    "dedup": False, "tidy_names": False},
        "!dedup": {"clean_junk": False, "organize": False, "rename_dirs": False,
                   "fix_ext": False, "tidy_names": False},
    }

    def quick(self, cmd, args):
        res = self.hub.res or self.hub.scan()
        if not self.hub.graph:
            self.hub.graph = D.build(self.hub.root, res.items, self.hub.cfg)
        if cmd == "!mv":
            if len(args) < 2:
                self.out("用法：!mv <目标文件夹> <关键词>")
                return
            plan = PL.quick_plan(res, "mv", {"dest": args[0], "kw": args[1]},
                                 self.hub.graph)
        elif cmd == "!cat":
            plan = PL.quick_plan(res, "cat", {"cat": args[0] if args else ""},
                                 self.hub.graph)
        else:
            plan = self.hub.make_plan("local", self.QUICK_OPTS[cmd])
        self.confirm_and_run(plan)

    def confirm_and_run(self, plan):
        dg = plan.dangerous()
        if dg:
            self.out("有 %d 个危险操作；输入 y 执行全部，其它键只做安全部分。" % len(dg))
            try:
                ans = input("确认？(y/N) ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                ans = ""
            rep = self.hub.apply(allow_danger=(ans == "y"), plan=plan)
        else:
            rep = self.hub.apply(allow_danger=False, plan=plan)
        self.out(rep.summary())

    # ---------- 集成命令 ----------
    def integrated(self, cmd, args):
        yes = "-y" in args
        dry = "--dry" in args
        options = {"mode": "local"}
        if cmd == ":safe":
            options.update({"need_rewrite": True})
            r = self.hub.tidy(allow_danger=False, dry=dry, options=options)
        elif cmd == ":dev":
            options.update({"clean_junk": True, "rename_dirs": False,
                            "min_cluster": 6, "max_bucket": 25})
            r = self.hub.tidy(allow_danger=yes, dry=dry, options=options)
        elif cmd == ":media":
            options.update({"clean_junk": False, "rename_dirs": True,
                            "min_cluster": 4, "max_bucket": 20, "fine": False})
            r = self.hub.tidy(allow_danger=yes, dry=dry, options=options)
        elif cmd == ":docs":
            options.update({"clean_junk": False, "rename_dirs": True,
                            "min_cluster": 3, "max_bucket": 25})
            r = self.hub.tidy(allow_danger=yes, dry=dry, options=options)
        elif cmd == ":audit":
            p = self.hub.make_plan("local", {"clean_junk": True})
            self.out(p.summary())
            self.out("体检完成，未改动任何文件。")
            return
        elif cmd == ":full":
            r = self.hub.tidy(allow_danger=True, dry=dry)
            plan, rep = self.hub.clean_junk(dry=dry, allow_danger=not dry)
            self.out(rep.summary())
        else:
            options.update({"clean_junk": True})
            r = self.hub.tidy(allow_danger=True, dry=dry, options=options)
        self.out(r["report"].summary())
        if r["after"]:
            self.out(S.report(r["before"], r["after"]))


VERSION = "1.0.0"


def run(args=None):
    return Shell().run(args)
