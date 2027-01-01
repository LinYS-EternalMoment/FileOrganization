"""执行器：按计划落地，全程留痕（可撤销），危险操作需用户点头。"""
import json
import os
import shutil
import time

from . import common as C
from . import deps as D


class Report(object):
    def __init__(self, root):
        self.root = root
        self.done = []
        self.skipped = []
        self.failed = []
        self.journal = ""
        self.backups = 0
        self.started = time.time()
        self.cancelled = False
        self.link_check = None

    @property
    def elapsed(self):
        return time.time() - self.started

    def summary(self):
        lines = ["执行完成：成功 %d 步，跳过 %d 步，失败 %d 步，用时 %.1fs"
                 % (len(self.done), len(self.skipped), len(self.failed), self.elapsed)]
        if self.backups:
            lines.append("改写前已备份 %d 个文件" % self.backups)
        if self.link_check:
            lines.append("引用自检：%d 条引用，正常 %d 条，可疑 %d 条"
                         % (self.link_check["total"], self.link_check["ok"],
                            self.link_check["bad"]))
            for b in self.link_check.get("samples", [])[:5]:
                lines.append("  可疑：%s → %s" % b)
        if self.journal:
            lines.append("撤销记录：%s（用 undo 回滚）" % self.journal)
        for f in self.failed[:8]:
            lines.append("失败：%s" % f)
        return "\n".join(lines)


def _op_paths(op):
    """把一个操作里所有会被改动的绝对路径摊平，用于越界检查。"""
    for k in ("src", "dst", "path", "new"):
        if op.get(k):
            yield op[k]
    for p in op.get("paths") or ():
        yield p


class Executor(object):
    def __init__(self, root, log=None, progress=None):
        self.root = os.path.abspath(root)
        self.log = log or (lambda s: None)
        self.progress = progress or (lambda i, n, msg: None)
        self.stamp = time.strftime("%Y%m%d-%H%M%S")

    # ---------- 内部 ----------
    def _work(self, *parts):
        d = os.path.join(self.root, C.WORK_DIR, *parts)
        os.makedirs(d, exist_ok=True)
        return d

    def _journal_path(self):
        return os.path.join(self._work("journal"), "%s.json" % self.stamp)

    def _backup(self, path, content):
        bdir = self._work("backups", self.stamp)
        name = "%d_%s" % (len(os.listdir(bdir)) + 1, os.path.basename(path))
        dst = os.path.join(bdir, name)
        with open(dst, "wb") as f:
            f.write(content)
        return dst

    def _check_inside(self, path):
        if not C.is_within(self.root, path):
            raise RuntimeError("目标不在整理范围内：%s" % path)

    # ---------- 执行 ----------
    def execute(self, plan, allow_danger=False, dry=False, only_safe=False):
        """dry=True 只演练不落盘；allow_danger=False 时跳过危险操作。"""
        rep = Report(self.root)
        journal = {"root": self.root, "stamp": self.stamp, "ops": [], "before": plan.before,
                   "after": plan.after, "mode": plan.mode}
        ops = plan.ops
        total = len(ops)
        limit = int(C.load_config().get("safe", {}).get("max_ops", 3000))
        if total > limit:
            raise RuntimeError("计划有 %d 步，超过安全上限 %d 步；请拆小目录或调高上限"
                               % (total, limit))
        for i, op in enumerate(ops):
            if rep.cancelled:
                break
            kind = op["op"]
            self.progress(i, total, self._label(op))
            if op.get("danger") and not allow_danger:
                rep.skipped.append((kind, op, "危险操作，未获确认"))
                continue
            outside = [p for p in _op_paths(op) if not C.is_within(self.root, p)]
            if outside:
                rep.failed.append("%s %s：路径不在整理目录内" % (kind, outside[0]))
                self.log("[拦下] %s 越界：%s" % (kind, outside[0]))
                continue
            try:
                rec = self._run_op(op, dry)
            except Exception as e:      # 单步失败不影响其它步骤
                rep.failed.append("%s %s：%s" % (kind, self._label(op), e))
                self.log("[失败] %s %s" % (kind, e))
                continue
            if rec:
                journal["ops"].append(rec)
            rep.done.append((kind, op))
        # 引用自检
        try:
            rep.link_check = self._verify_links(plan, dry)
        except Exception as e:
            self.log("自检跳过：%s" % e)
        if not dry:
            jp = self._journal_path()
            try:
                with open(jp, "w", encoding="utf-8") as f:
                    json.dump(journal, f, ensure_ascii=False, indent=1)
                rep.journal = jp
                with open(os.path.join(self.root, C.WORK_DIR, "last.json"), "w",
                          encoding="utf-8") as f:
                    json.dump({"journal": jp, "stamp": self.stamp}, f, ensure_ascii=False)
            except OSError as e:
                self.log("写日志失败：%s" % e)
            if rep.journal:
                try:
                    from . import history as H
                    H.add(self.root, rep.journal, len(rep.done), len(rep.skipped),
                          len(rep.failed), plan.mode)
                except Exception as e:
                    self.log("历史记录未写入：%s" % e)
        rep.backups = sum(1 for r in journal["ops"] if r.get("op") == "rewrite")
        return rep

    def _label(self, op):
        for k in ("src", "path"):
            if op.get(k):
                try:
                    return os.path.relpath(op[k], self.root)
                except ValueError:
                    return op[k]
        if op.get("paths"):
            return "垃圾清理 %d 项" % len(op["paths"])
        return op["op"]

    def _run_op(self, op, dry):
        kind = op["op"]
        if kind == "mkdir":
            self._check_inside(op["path"])
            if not dry:
                os.makedirs(op["path"], exist_ok=True)
            return {"op": kind, "path": op["path"]}
        if kind == "move":
            src, dst = op["src"], op["dst"]
            self._check_inside(dst)
            if dry:
                return None
            if not os.path.exists(src):
                raise RuntimeError("源文件已不存在")
            if os.path.normcase(src) == os.path.normcase(dst):
                return None
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                dst = C.unique_path(dst)
            self._move(src, dst)
            return {"op": kind, "src": src, "dst": dst}
        if kind == "rename":
            path, new = op["path"], op["new"]
            self._check_inside(new)
            if dry:
                return None
            if not os.path.exists(path):
                raise RuntimeError("路径已不存在")
            if os.path.exists(new) and os.path.normcase(new) != os.path.normcase(path):
                new = C.unique_path(new)
            self._move(path, new)
            return {"op": kind, "path": path, "new": new}
        if kind == "rewrite":
            return self._rewrite(op, dry)
        if kind == "copy":
            dst = op["dst"]
            self._check_inside(dst)
            if dry:
                return None
            if not os.path.exists(op["src"]):
                raise RuntimeError("资源已不存在")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                dst = C.unique_path(dst)
            shutil.copy2(op["src"], dst)
            return {"op": kind, "src": op["src"], "dst": dst}
        if kind == "rmlink":
            p = op["path"]
            self._check_inside(p)
            if dry or not os.path.exists(p):
                return None
            if os.path.isdir(p) and not os.path.islink(p):
                os.rmdir(p)              # junction 用 rmdir 只删链接
            else:
                os.remove(p)
            return {"op": kind, "path": p}
        if kind == "trash":
            return self._trash(op, dry)
        if kind == "rmdir":
            if dry:
                return None
            p = op["path"]
            if os.path.isdir(p) and not os.listdir(p):
                os.rmdir(p)
                return {"op": kind, "path": p}
            return None
        raise RuntimeError("未知操作 %s" % kind)

    def _move(self, src, dst):
        parent = os.path.dirname(dst)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        shutil.move(src, dst)

    def _rewrite(self, op, dry):
        path = op["path"]
        self._check_inside(path)
        if not os.path.isfile(path):
            raise RuntimeError("待改写的文件不存在")
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8", errors="surrogateescape")
        eds = sorted(op["edits"], key=lambda e: -e["start"])
        for e in eds:
            text = text[:e["start"]] + e["new"] + text[e["end"]:]
        out = text.encode("utf-8", errors="surrogateescape")
        if out == raw:
            return None
        if dry:
            return None
        if C.load_config().get("safe", {}).get("backup_rewrite", True):
            backup = self._backup(path, raw)
        else:
            backup = ""
        with open(path, "wb") as f:
            f.write(out)
        return {"op": "rewrite", "path": path, "backup": backup,
                "edits": [{"start": e["start"], "end": e["end"], "new": e["new"]}
                          for e in eds]}

    def _trash(self, op, dry):
        base = os.path.join(self.root, C.TRASH_DIR, self.stamp)
        moved = []
        for p in op["paths"]:
            self._check_inside(p)
            if dry or not os.path.exists(p):
                continue
            tail = os.path.relpath(p, self.root)
            dst = C.unique_path(os.path.join(base, tail))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            self._move(p, dst)
            moved.append({"src": p, "dst": dst})
        if not moved:
            return None
        return {"op": "trash", "items": moved}

    def _verify_links(self, plan, dry):
        """按改写记录检查引用是否都还指得到。"""
        total = ok = 0
        bad = []
        for op in plan.ops:
            if op["op"] != "rewrite":
                continue
            for e in op.get("edits", []):
                raw = e.get("new")
                if not raw:
                    continue
                total += 1
                tgt, _ = D._resolve(self.root, op["path"], raw)
                if tgt and (dry or os.path.exists(tgt)):
                    ok += 1
                else:
                    bad.append((os.path.basename(op["path"]), raw))
        return {"total": total, "ok": ok, "bad": len(bad), "samples": bad}


# ---------------- 撤销 ----------------
def undo(root, journal=None):
    root = os.path.abspath(root)
    if not journal:
        last = os.path.join(root, C.WORK_DIR, "last.json")
        if not os.path.exists(last):
            raise RuntimeError("没有可撤销的记录")
        with open(last, "r", encoding="utf-8") as f:
            journal = json.load(f)["journal"]
    with open(journal, "r", encoding="utf-8") as f:
        data = json.load(f)
    done = 0
    errs = []
    for rec in reversed(data.get("ops", [])):
        kind = rec["op"]
        try:
            if kind == "move" or kind == "rename":
                src = rec.get("src") or rec.get("path")
                dst = rec.get("dst") or rec.get("new")
                if os.path.exists(dst) and not os.path.exists(src):
                    os.makedirs(os.path.dirname(src), exist_ok=True)
                    shutil.move(dst, src)
                    done += 1
            elif kind == "trash":
                for it in rec["items"]:
                    if os.path.exists(it["dst"]) and not os.path.exists(it["src"]):
                        os.makedirs(os.path.dirname(it["src"]), exist_ok=True)
                        shutil.move(it["dst"], it["src"])
                        done += 1
            elif kind == "rewrite":
                if os.path.exists(rec["backup"]):
                    shutil.copy2(rec["backup"], rec["path"])
                    done += 1
            elif kind == "rmdir":
                if os.path.isdir(rec["path"]):
                    pass
                elif not os.path.exists(rec["path"]):
                    os.makedirs(rec["path"], exist_ok=True)
                    done += 1
        except Exception as e:
            errs.append("%s：%s" % (kind, e))
    pruned = _prune_empty(root)
    return {"undone": done, "errors": errs, "journal": journal, "pruned": pruned}


def _prune_empty(root):
    """回滚后清掉因此产生的空目录。"""
    n = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        if os.path.normcase(dirpath) == os.path.normcase(root):
            continue
        base = os.path.basename(dirpath).lower()
        if base in (C.WORK_DIR.lower(), C.TRASH_DIR.lower()):
            continue
        if C.WORK_DIR.lower() in dirpath.lower().replace("\\", "/").split("/"):
            continue
        try:
            if not os.listdir(dirpath):
                os.rmdir(dirpath)
                n += 1
        except OSError:
            pass
    return n


# ---------------- 垃圾清理（独立入口） ----------------
def clean(root, include_old_trash_days=30, dry=True, log=None):
    """扫描并清理垃圾，返回 (ops, report)。真实删除仍走垃圾站。"""
    from .scan import scan
    from .planner import Plan
    log = log or (lambda s: None)
    res = scan(root)
    plan = Plan(root, "clean")
    if res.junk:
        plan.add("trash", "垃圾文件", danger=True, paths=[it.path for it in res.junk])
    for e in res.empties:
        plan.add("rmdir", "空目录", danger=True, path=e)
    if include_old_trash_days:
        tdir = os.path.join(root, C.TRASH_DIR)
        if os.path.isdir(tdir):
            cutoff = time.time() - include_old_trash_days * 86400
            for name in os.listdir(tdir):
                p = os.path.join(tdir, name)
                try:
                    if os.path.getmtime(p) < cutoff:
                        log("垃圾站超过 %d 天：%s" % (include_old_trash_days, name))
                except OSError:
                    pass
    rep = Executor(root, log).execute(plan, allow_danger=not dry, dry=dry)
    return plan, rep
