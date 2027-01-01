"""中枢：不管是 AI 还是本地算法，最终都从这里下发指令。"""
import os
import time

from . import ai as AI
from . import apply as AP
from . import common as C
from . import deps as D
from . import scan as SC
from . import score as S


class Hub(object):
    def __init__(self, root=None, cfg=None, log=None, progress=None):
        self.cfg = cfg or C.load_config()
        self.root = os.path.abspath(root) if root else ""
        self.log = log or (lambda s: None)
        self.progress = progress or (lambda i, n, msg: None)
        self.res = None
        self.graph = None
        self.plan = None
        self.mode = self.cfg.get("mode", "local")

    # ---------- 扫描 ----------
    def scan(self, root=None):
        if root:
            self.root = os.path.abspath(root)
        if not self.root or not os.path.isdir(self.root):
            raise RuntimeError("目录不存在：%s" % self.root)
        self.progress(0, 3, "扫描目录…")
        self.res = SC.scan(self.root)
        self.progress(1, 3, "分析文件类型…")
        self.graph = D.build(self.root, self.res.items, self.cfg, self.progress)
        self.progress(3, 3, "扫描完成")
        self.log(self.res.summary())
        self.log("依赖：%s" % self.graph.stats())
        self.cfg["last_dir"] = self.root
        C.save_config(self.cfg)
        return self.res

    # ---------- 生成计划 ----------
    def make_plan(self, mode=None, options=None):
        if not self.res:
            self.scan()
        mode = mode or self.mode
        opts = {"mode": mode}
        opts.update(options or {})
        self.progress(0, 2, "生成整理计划（%s）…"
                      % ("AI 中枢" if mode == "ai" else "本地算法"))
        if mode == "ai":
            ai = self.cfg.get("ai", {})
            if not (ai.get("api_key") and ai.get("base_url")):
                self.log("还没配 AI 密钥，这次先用本地算法；配好后可选 AI")
                mode = "local"
                opts["mode"] = "local"
        if mode == "ai":
            self.plan = AI.make_plan(self.res, self.graph, self.cfg, opts)
        else:
            from .planner import make_plan
            self.plan = make_plan(self.res, self.graph, self.cfg, opts)
        self.progress(2, 2, "计划就绪")
        self.log(self.plan.summary())
        return self.plan

    # ---------- 执行 ----------
    def apply(self, allow_danger=True, dry=False, plan=None):
        plan = plan or self.plan
        if not plan:
            raise RuntimeError("还没有计划")
        ex = AP.Executor(self.root, self.log, self.progress)
        rep = ex.execute(plan, allow_danger=allow_danger, dry=dry)
        self.log(rep.summary())
        return rep

    # ---------- 一体化 ----------
    def tidy(self, mode=None, allow_danger=True, dry=False, options=None):
        t0 = time.time()
        self.scan()
        before = S.evaluate([(it.rel, it.cat, it.size) for it in self.res.items],
                            self.res.dirs, junk_count=len(self.res.junk))
        plan = self.make_plan(mode, options)
        rep = self.apply(allow_danger=allow_danger, dry=dry, plan=plan)
        after = None
        if not dry and rep.done:
            try:
                res2 = SC.scan(self.root)
                after = S.evaluate([(it.rel, it.cat, it.size) for it in res2.items],
                                   res2.dirs, junk_count=len(res2.junk))
            except Exception as e:
                self.log("复评失败：%s" % e)
        return {"plan": plan, "report": rep, "before": before, "after": after,
                "elapsed": time.time() - t0}

    def clean_junk(self, dry=False, allow_danger=True):
        plan, rep = AP.clean(self.root, dry=dry, log=self.log)
        return plan, rep

    def undo(self, journal=None):
        return AP.undo(self.root, journal)

    # ---------- 描述 ----------
    def describe(self, path=None):
        if not self.graph:
            self.scan()
        if path:
            return D.describe(self.graph, os.path.abspath(path))
        st = self.graph.stats()
        return ("引用自检：%d 个文本文件里有 %d 条有效路径引用，"
                "%d 组文件互相关联。" % (st["files_scanned"], st["refs"], st["clusters"]))
