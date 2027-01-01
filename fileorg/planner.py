"""整理计划：粗整理（大结构）+ 细节微调（慢慢抠），并给出前后整洁度。"""
import os
import re
import time
from collections import Counter

from . import common as C
from . import deps as D
from . import score as S

GENERIC = {"img", "image", "photo", "dsc", "pxl", "video", "vid", "doc", "document",
           "file", "new", "untitled", "screenshot", "temp", "tmp", "copy", "final",
           "mp", "mov", "mv", "pic", "picture", "audio", "music", "song", "record"}

LINK_DIR = "引用组"          # 跨类型、互相引用的小工具组放这里，避免打乱分类

STRONG_MAGIC_EXT = {"png", "jpg", "gif", "bmp", "pdf", "wav", "mp3", "flac", "ogg",
                    "mp4", "rar", "7z"}


class Plan(object):
    def __init__(self, root, mode="local"):
        self.root = root
        self.mode = mode
        self.ops = []
        self.before = None
        self.after = None
        self.notes = []
        self.stats = {}
        self.link_units = []

    def add(self, kind, reason, danger=False, **kw):
        op = {"op": kind, "reason": reason, "danger": bool(danger)}
        op.update(kw)
        self.ops.append(op)
        return op

    def moves(self):
        return [(o["src"], o["dst"]) for o in self.ops if o["op"] == "move"]

    def dangerous(self):
        return [o for o in self.ops if o["danger"]]

    def counts(self):
        c = Counter(o["op"] for o in self.ops)
        return dict(c)

    def to_dict(self):
        return {"root": self.root, "mode": self.mode, "ops": self.ops,
                "before": self.before, "after": self.after,
                "notes": self.notes, "stats": self.stats,
                "link_units": self.link_units}

    def summary(self):
        c = self.counts()
        parts = ["计划 %d 步" % len(self.ops)]
        for k, v in sorted(c.items()):
            parts.append("%s %d" % (k, v))
        if self.dangerous():
            parts.append("其中需要你确认的危险操作 %d 个" % len(self.dangerous()))
        lines = ["，".join(parts)]
        if self.before and self.after:
            lines.append(S.report(self.before, self.after))
        for n in self.notes:
            lines.append("· " + n)
        return "\n".join(lines)

    def detail(self, limit=200):
        lines = [self.summary(), ""]
        for o in self.ops[:limit]:
            flag = "[危险]" if o["danger"] else "      "
            if o["op"] == "move":
                lines.append("%s 移动  %s → %s" % (flag, _r(self.root, o["src"]),
                                                 _r(self.root, o["dst"])))
            elif o["op"] == "rename":
                lines.append("%s 改名  %s → %s" % (flag, _r(self.root, o["path"]),
                                                 os.path.basename(o["new"])))
            elif o["op"] == "mkdir":
                lines.append("%s 新建目录 %s" % (flag, _r(self.root, o["path"])))
            elif o["op"] == "rewrite":
                lines.append("%s 改路径 %s（%d 处引用）" % (flag, _r(self.root, o["path"]),
                                                       len(o.get("edits", []))))
            elif o["op"] == "trash":
                for p in o["paths"]:
                    lines.append("%s 清走  %s" % (flag, _r(self.root, p)))
            elif o["op"] == "rmdir":
                lines.append("%s 删空目录 %s" % (flag, _r(self.root, o["path"])))
        if len(self.ops) > limit:
            lines.append("……还有 %d 步未显示" % (len(self.ops) - limit))
        return "\n".join(lines)


def _r(root, p):
    try:
        return os.path.relpath(p, root)
    except ValueError:
        return p


# ---------------- 语义聚类 ----------------
class _UF(object):
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def cluster_items(items, threshold=0.5, max_bucket_size=120):
    """按文件名语义聚类，同类目内相似度超过阈值即合并。"""
    if len(items) < 2:
        return [[it] for it in items]
    uf = _UF(len(items))
    index = {}
    for i, it in enumerate(items):
        for t in it.tokens():
            index.setdefault(t, []).append(i)
    for t, idxs in index.items():
        if len(idxs) < 2 or len(idxs) > max_bucket_size:
            continue
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if items[i].cat != items[j].cat:
                    continue
                if uf.find(i) == uf.find(j):
                    continue
                if C.jaccard(items[i].tokens(), items[j].tokens()) >= threshold:
                    uf.union(i, j)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(uf.find(i), []).append(items[i])
    return list(groups.values())


def _lcs(strings):
    """所有字符串的最长公共子串（用来发现"同一件事"的名字片段）。"""
    if not strings:
        return ""
    ref = min(strings, key=len)
    if len(strings) == 1:
        return ref
    best = ""
    for i in range(len(ref)):
        for j in range(len(ref), i + len(best), -1):
            frag = ref[i:j]
            if len(frag) <= len(best):
                break
            if all(frag in s for s in strings):
                best = frag
                break
    return best


def topic_of(items):
    cleaned = [C.clean_stem(it.name) for it in items]
    frag = re.sub(r"[\d\s\-_.]+", " ", _lcs(cleaned)).strip()
    frag = re.sub(r"\s{2,}", " ", frag)
    if len(frag) >= 2 and frag.lower() not in GENERIC:
        return C.safe_name(frag, "")
    cnt = Counter()
    for c in cleaned:
        for t in C.tokens(c):
            if len(t) > 1 and t not in GENERIC:
                cnt[t] += 1
    need = max(2, int(len(items) * 0.6))
    for t, n in cnt.most_common():
        if n >= need:
            return C.safe_name(t, "")
    return ""


def _year(path):
    try:
        return time.strftime("%Y", time.localtime(os.path.getmtime(path)))
    except OSError:
        return "未知年份"


# ---------------- 主流程 ----------------
def make_plan(res, graph, cfg=None, options=None):
    cfg = cfg or C.load_config()
    opt = {"rough": True, "fine": True, "rename_dirs": True, "clean_junk": True,
           "min_cluster": 3, "max_bucket": 30, "need_rewrite": True,
           "mode": "local", "link_groups": True, "organize": True,
           "fix_ext": True, "dedup": True, "tidy_names": True}
    opt.update(options or {})
    root = res.root
    plan = Plan(root, opt.get("mode", "local"))
    root_nc = os.path.normcase(root)

    # ---------- 0. 整理前评分 ----------
    plan.before = S.evaluate([(it.rel, it.cat, it.size) for it in res.items],
                             res.dirs, junk_count=len(res.junk), dup_count=0)

    junk_paths = {os.path.normcase(it.path) for it in res.junk}
    linked = graph.linked()

    # ---------- 1. 垃圾清理同步进行 ----------
    if opt["clean_junk"] and res.junk:
        plan.add("trash",
                 "垃圾文件：临时文件、0 字节文件、系统缩略图缓存",
                 danger=True, paths=[it.path for it in res.junk])

    # ---------- 2. 划定"可自由整理"的文件 ----------
    free = []
    keep_linked = []
    for it in res.items:
        nc = os.path.normcase(it.path)
        if nc in junk_paths:
            continue
        if it.protected:
            continue
        if nc in linked:
            keep_linked.append(it)
            continue
        free.append(it)

    # ---------- 3. 语义聚类 ----------
    clusters = cluster_items(free) if (opt["rough"] and opt["organize"]) else (
        [[it] for it in free] if opt["organize"] else [])
    cat_total = Counter(it.cat for it in free)
    planned_src = set()

    for group in clusters:
        topic = topic_of(group) if len(group) >= opt["min_cluster"] else ""
        for it in group:
            base = os.path.join(root, it.cat)
            if topic:
                dst_dir = os.path.join(base, C.safe_name(topic, it.cat))
            elif cat_total[it.cat] > opt["max_bucket"]:
                dst_dir = os.path.join(base, _year(it.path))
            else:
                dst_dir = base
            dst = os.path.join(dst_dir, it.name)
            if os.path.normcase(os.path.dirname(dst)) == os.path.normcase(it.parent):
                continue
            dst = _free_dst(plan, dst)
            plan.add("move", "按类型归位：%s" % it.cat, src=it.path, dst=dst)
            planned_src.add(os.path.normcase(it.path))

    # ---------- 4. 需要一起搬的"引用组" ----------
    if opt["link_groups"] and opt["organize"] and keep_linked:
        prot_nc = {os.path.normcase(it.path) for it in res.items if it.protected}
        compts = graph.components(lambda p: p not in prot_nc)
        by_nc = {os.path.normcase(it.path): it for it in res.items}
        for comp in compts:
            members = [by_nc[p] for p in comp if p in by_nc]
            if len(members) < 2:
                continue
            if any(m.protected for m in members):
                names = sorted({os.path.basename(m.name) for m in members})[:3]
                plan.notes.append("保留引用组（成员都在工程里，整组不动）：%s 等 %d 个文件"
                                  % ("、".join(names), len(members)))
                continue
            if all(os.path.normcase(m.path) in junk_paths for m in members):
                continue
            base = os.path.commonpath([m.parent for m in members])
            group_name = C.clean_stem(os.path.basename(base)) if base != root else ""
            if not group_name or C.is_bad_dir_name(group_name):
                group_name = topic_of(members)
            if not group_name or group_name == LINK_DIR:
                group_name = "组合%d" % (len(plan.link_units) + 1)
            group_name = C.safe_name(group_name, "组合")
            cnt = Counter(m.cat for m in members)
            top, num = cnt.most_common(1)[0]
            if num / float(len(members)) >= 0.6:
                unit_dir = os.path.join(root, top, group_name)
            else:
                unit_dir = os.path.join(root, LINK_DIR, group_name)
            moved = 0
            for m in members:
                if os.path.normcase(m.path) in planned_src:
                    continue
                tail = os.path.relpath(m.path, base)
                dst = os.path.join(unit_dir, tail)
                if os.path.normcase(os.path.dirname(dst)) == os.path.normcase(m.parent):
                    continue
                if os.path.exists(dst) or _has_clash(plan, dst):
                    dst = _free_dst(plan, dst)
                plan.add("move", "引用组整体搬迁（保持组内相对路径不变）",
                         src=m.path, dst=dst, unit=group_name)
                planned_src.add(os.path.normcase(m.path))
                moved += 1
            if moved:
                plan.link_units.append({"name": group_name,
                                        "members": [m.rel for m in members],
                                        "moved": moved})

    # ---------- 5. 脏名字目录改名 ----------
    if opt["rename_dirs"]:
        for d in sorted(res.dirs, key=lambda x: -x.count(os.sep)):
            absd = os.path.join(root, d)
            name = os.path.basename(d)
            if not C.is_bad_dir_name(name):
                continue
            if _inside_project(res.projects, absd):
                continue
            inside = [it for it in res.items if C.is_within(absd, it.path)]
            left = [it for it in inside
                    if os.path.normcase(it.path) not in planned_src]
            if not left:
                continue          # 里面文件都搬走了，留着空壳等 rmdir 处理
            cat = Counter(it.cat for it in inside).most_common(1)[0][0]
            topic = topic_of(inside)
            newname = C.safe_name((cat + "_" + topic) if topic else cat, cat)
            if newname.lower() == name.lower():
                continue
            new_abs = _free_dst(plan, os.path.join(os.path.dirname(absd), newname))
            plan.add("rename", "目录名不具含义，按内容重命名", danger=True,
                     path=absd, new=new_abs)

    # ---------- 6. 引用路径同步改写 ----------
    if opt["need_rewrite"]:
        moves = plan.moves() + [(o["path"], o["new"]) for o in plan.ops if o["op"] == "rename"]
        edits = D.rewrite_edits(graph, moves, root) if moves else {}
        for src, eds in edits.items():
            final = _sim_path(src, plan.ops, root)
            plan.add("rewrite", "被引用的文件位置变了，同步改写引用路径", danger=True,
                     path=final, edits=[{"old": None, "start": s, "end": e, "new": n}
                                        for s, e, n in sorted(eds)],
                     origin=src)
        if edits:
            plan.notes.append("有 %d 个文件需要改写引用路径（会自动备份，可撤销）" % len(edits))

    # ---------- 7. 细节微调 ----------
    if opt["fine"]:
        _fine_tune(plan, res, opt, junk_paths, linked, planned_src)

    # ---------- 8. 空目录 ----------
    gone_nc = set(junk_paths) | planned_src
    will_empty = set(os.path.normcase(e) for e in res.empties)
    for d in sorted(res.dirs, key=lambda x: -x.count(os.sep)):
        absd = os.path.join(root, d)
        nc = os.path.normcase(absd)
        if nc in will_empty:
            if absd not in [o.get("path") for o in plan.ops if o["op"] == "rmdir"]:
                plan.add("rmdir", "空目录", danger=True, path=absd)
            continue
        kids = [c for c in res.dirs if os.path.dirname(c) == d]
        files_here = [it for it in res.items if os.path.normcase(it.parent) == nc]
        left = [it for it in files_here if os.path.normcase(it.path) not in gone_nc]
        kids_left = [c for c in kids
                     if os.path.normcase(os.path.join(root, c)) not in will_empty]
        if not left and not kids_left:
            will_empty.add(nc)
            plan.add("rmdir", "整理后变成空目录", danger=True, path=absd)

    # ---------- 9. 整理后评分 ----------
    files_after, dirs_after, junk_left = _simulate(plan, res)
    plan.after = S.evaluate(files_after, dirs_after,
                            junk_count=0 if opt["clean_junk"] else len(res.junk),
                            dup_count=0)
    plan.stats = {"files": len(res.items), "moved": plan.counts().get("move", 0),
                  "junk": len(res.junk), "links": graph.stats(),
                  "projects": len(res.projects)}
    if len(plan.ops) > 3000:
        plan.notes.append("操作数较大（%d 步），建议先用 --dry 预览" % len(plan.ops))
    return plan


def _has_clash(plan, path, kind="move"):
    nc = os.path.normcase(path)
    for o in plan.ops:
        tgt = o.get("dst") if o["op"] == "move" else (o.get("new") if o["op"] == "rename" else None)
        if tgt and os.path.normcase(tgt) == nc:
            return True
    return False


def _free_dst(plan, path):
    """避开文件系统冲突和本次计划内的重名，永不覆盖。"""
    cand = path
    base, ext = os.path.splitext(path)
    i = 2
    while os.path.exists(cand) or _has_clash(plan, cand):
        cand = "%s (%d)%s" % (base, i, ext)
        i += 1
    return cand


def _inside_project(projects, path):
    return any(C.is_within(p, path) for p in projects)


def _sim_path(rel_or_abs, ops, root):
    """把一个原始绝对路径按已生成的 ops 走一遍，得到执行后的位置。"""
    try:
        p = os.path.relpath(rel_or_abs, root) if os.path.isabs(rel_or_abs) else rel_or_abs
    except ValueError:
        return rel_or_abs
    for o in ops:
        if o["op"] == "move":
            s = os.path.relpath(o["src"], root)
            d = os.path.relpath(o["dst"], root)
            if p == s:
                p = d
            elif p.startswith(s + os.sep):
                p = d + p[len(s):]
        elif o["op"] == "rename":
            s = os.path.relpath(o["path"], root)
            d = os.path.relpath(o["new"], root)
            if p == s:
                p = d
            elif p.startswith(s + os.sep):
                p = d + p[len(s):]
    return os.path.join(root, p)


def _fine_tune(plan, res, opt, junk_paths, linked, planned_src):
    root = res.root
    # (a) 扩展名与内容不符
    if opt.get("fix_ext", True):
        for it in res.items:
            nc = os.path.normcase(it.path)
            if nc in junk_paths or it.protected or nc in linked:
                continue
            if it.cat not in ("其他", "图片", "视频", "文档", "音频", "压缩包"):
                continue
            cat, ext = C.sniff(it.path)
            if not cat or not ext or ext not in STRONG_MAGIC_EXT:
                continue
            if ext == it.ext:
                continue
            if (it.ext, ext) in (("jpg", "jpeg"), ("jpeg", "jpg"), ("tif", "tiff"),
                                 ("tiff", "tif"), ("htm", "html"), ("html", "htm")):
                continue
            if it.ext in C.ZIP_LIKE:
                continue
            new_name = os.path.splitext(it.name)[0] + "." + ext
            if new_name == it.name:
                continue
            old_abs = _sim_path(it.path, plan.ops, root)
            plan.add("rename", "文件内容与扩展名不符（实际是 %s）" % ext, danger=True,
                     path=old_abs,
                     new=_free_dst(plan, os.path.join(os.path.dirname(old_abs), new_name)))

    # (b) 重复文件 -> 垃圾站
    seen = {}
    dups = []
    if opt.get("dedup", True):
        for it in res.items:
            nc = os.path.normcase(it.path)
            if nc in junk_paths or it.protected or nc in linked:
                continue
            if it.size == 0 or it.size > 200 * 1024 * 1024:
                continue
            key = (it.size, C.file_hash(it.path))
            if not key[1]:
                continue
            if key in seen:
                keep = seen[key]
                if keep.mtime <= it.mtime:
                    dups.append(it.path)
                else:
                    dups.append(keep.path)
                    seen[key] = it
            else:
                seen[key] = it
    if dups:
        plan.add("trash", "内容完全重复的文件（保留最早的一份）", danger=True,
                 paths=[_sim_path(p, plan.ops, root) for p in dups])
        plan.notes.append("发现 %d 个重复文件，会移到垃圾站而不是直接删除" % len(dups))

    # (c) 文件名清理
    if opt.get("tidy_names", True):
        pat = re.compile(r"(\s*[-－—]?\s*副本|\(\d+\)|（\d+）|\s{2,}|^\s+|\s+$)")
        trashed = set()
        for o in plan.ops:
            if o["op"] == "trash":
                trashed |= {os.path.normcase(p) for p in o["paths"]}
        for it in res.items:
            nc = os.path.normcase(it.path)
            if nc in junk_paths or it.protected or nc in linked:
                continue
            stem, ext = os.path.splitext(it.name)
            if not pat.search(it.name):
                continue
            old_abs = _sim_path(it.path, plan.ops, root)
            if os.path.normcase(old_abs) in trashed:
                continue
            new_stem = re.sub(r"(\s*[-－—]?\s*副本|\(\d+\)|（\d+）)", "", stem)
            new_stem = re.sub(r"\s{2,}", " ", new_stem).strip()
            if not new_stem or new_stem == stem:
                continue
            new_name = new_stem + ext
            tgt = os.path.join(os.path.dirname(old_abs), new_name)
            if os.path.exists(tgt) or _has_clash(plan, tgt):
                continue          # 撞名就保留原名，别弄成 (2)
            plan.add("rename", "文件名含冗余后缀", danger=False, path=old_abs, new=tgt)


def _simulate(plan, res):
    """按计划推演最终的 (rel, cat, size) 列表和目录集合。"""
    root = res.root
    files = []
    gone = set()
    for o in plan.ops:
        if o["op"] == "trash":
            gone |= {os.path.normcase(p) for p in o["paths"]}
        elif o["op"] == "rmdir":
            gone.add(os.path.normcase(o["path"]))
    for it in res.items:
        final = _sim_path(it.path, plan.ops, root)
        if os.path.normcase(final) in gone:
            continue
        files.append((os.path.relpath(final, root), C.cat_of(final), it.size))
    dirs = set()
    for rel, cat, size in files:
        d = os.path.dirname(rel)
        while d and d != ".":
            dirs.add(d)
            d = os.path.dirname(d)
    return files, sorted(dirs), 0


def quick_plan(res, kind, args=None, graph=None):
    """快捷命令：只针对一个动作生成小计划（!mv / !cat）。"""
    root = res.root
    args = args or {}
    plan = Plan(root, "quick")
    plan.before = S.evaluate([(it.rel, it.cat, it.size) for it in res.items],
                             res.dirs, junk_count=0)
    linked = graph.linked() if graph else set()
    if kind == "mv":
        dest = C.safe_name(args.get("dest") or "收进来的文件")
        kw = (args.get("kw") or "").lower()
        for it in res.items:
            if it.protected or os.path.normcase(it.path) in linked:
                continue
            if kw and kw not in it.name.lower():
                continue
            dst = _free_dst(plan, os.path.join(root, dest, it.name))
            if os.path.normcase(os.path.dirname(dst)) == os.path.normcase(it.parent):
                continue
            plan.add("move", "快捷移动：名字含“%s”" % kw, src=it.path, dst=dst)
    elif kind == "cat":
        cat = args.get("cat") or ""
        for it in res.items:
            if it.protected or os.path.normcase(it.path) in linked:
                continue
            if it.cat == C.OTHER or (cat and it.cat != cat):
                continue
            dst = _free_dst(plan, os.path.join(root, it.cat, it.name))
            if os.path.normcase(os.path.dirname(dst)) == os.path.normcase(it.parent):
                continue
            plan.add("move", "快捷归类：%s" % it.cat, src=it.path, dst=dst)
    files_after, dirs_after, _ = _simulate(plan, res)
    plan.after = S.evaluate(files_after, dirs_after, junk_count=0)
    return plan
