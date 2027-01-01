"""附加能力：重复文件、空间占用、批量重命名、垃圾站、整理报告。

都是可以单独用的东西，但都走同一套规矩：不覆盖、留痕迹、能撤销。
"""
import json
import os
import shutil
import time

from . import common as C

SKIP_DIRS = {C.WORK_DIR.lower(), C.TRASH_DIR.lower(), ".git", "$recycle.bin",
             "system volume information", "node_modules", ".venv", "__pycache__"}


def _skip(name):
    return name.lower() in SKIP_DIRS


# ---------------- 1 重复文件 ----------------
def iter_files(root, progress=None):
    """遍历文件，跳过工作目录/垃圾站/版本库这类不该动的地方。"""
    out = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if not _skip(d)]
        for fn in fns:
            p = os.path.join(dp, fn)
            try:
                if os.path.islink(p):
                    continue
                out.append((p, os.path.getsize(p)))
            except OSError:
                continue
        if progress:
            progress(len(out), 0, "列举文件…")
    return out


def find_dups(root, min_size=1, max_size=500 << 20, progress=None):
    """按 (大小, SHA1) 分组；只返回至少两份的组，按可省空间排序。"""
    by_size = {}
    for p, sz in iter_files(root):
        if sz < min_size or sz > max_size:
            continue
        by_size.setdefault(sz, []).append(p)
    cand = [ps for ps in by_size.values() if len(ps) > 1]
    total = sum(len(ps) for ps in cand)
    done = 0
    groups = []
    for ps in cand:
        buckets = {}
        for p in ps:
            h = C.file_hash(p)
            if not h:
                continue
            buckets.setdefault(h, []).append(p)
        for h, paths in buckets.items():
            if len(paths) > 1:
                paths.sort(key=_mtime)
                groups.append({"size": os.path.getsize(paths[0]), "hash": h,
                               "paths": paths})
        done += len(ps)
        if progress:
            progress(done, max(1, total), "比对内容（%d/%d）…" % (done, total))
    groups.sort(key=lambda g: -(g["size"] * (len(g["paths"]) - 1)))
    return groups


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


# ---------------- 2 空间占用 ----------------
def space_map(root, top=40, progress=None):
    """目录/文件两头看：谁最占地方。"""
    sizes = {}
    files = []
    total = 0
    nr = os.path.normcase(root)
    for p, sz in iter_files(root):
        total += sz
        files.append((p, sz))
        d = os.path.dirname(p)
        while True:
            sizes[d] = sizes.get(d, 0) + sz
            if os.path.normcase(d) == nr:
                break
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
        if progress and len(files) % 200 == 0:
            progress(len(files), 0, "统计体积…")
    dirs = sorted(((d, s) for d, s in sizes.items() if os.path.normcase(d) != nr),
                  key=lambda x: -x[1])[:top]
    files.sort(key=lambda x: -x[1])
    return {"total": total,
            "dirs": [(os.path.relpath(d, root), s) for d, s in dirs],
            "files": [(os.path.relpath(p, root), s) for p, s in files[:top]],
            "count": len(files)}


# ---------------- 3 批量重命名 ----------------
def rename_plan(paths, rules):
    """按规则算出新的文件名；撞名/重复一律加 (n)，绝不覆盖。"""
    rules = rules or {}
    out = []
    used = set()
    srcset = set(os.path.normcase(x) for x in paths)
    n = int(rules.get("start", 1) or 1)
    pad = max(1, int(rules.get("pad", 2) or 2))
    sep = rules.get("sep") or "_"
    frm = rules.get("from") or ""
    to = rules.get("to") or ""
    case = rules.get("case") or "keep"
    for p in paths:
        if not os.path.isfile(p):
            continue
        stem, ext = os.path.splitext(os.path.basename(p))
        name = stem
        if rules.get("strip_noise"):
            name = C.clean_stem(name) or name
        if frm:
            name = name.replace(frm, to)
        if rules.get("date"):
            name = time.strftime("%Y%m%d", time.localtime(_mtime(p))) + sep + name
        if case == "lower":
            name = name.lower()
        elif case == "upper":
            name = name.upper()
        if rules.get("number"):
            num = "%0*d" % (pad, n)
            name = (name + sep + num) if name else num
            n += 1
        name = C.safe_name((rules.get("prefix") or "") + name + (rules.get("suffix") or ""),
                           stem)
        if (rules.get("ext_lower") or "").strip():
            ext = ext.lower()
        dst = os.path.join(os.path.dirname(p), name + ext)
        if os.path.normcase(dst) == os.path.normcase(p):
            continue
        key = os.path.normcase(dst)
        # 撞上「批次外的已有文件」或「已经占用的新名字」才加 (2)；
        # 撞上批次内的文件不算——它自己也会被改名挪走。
        if key in used or (os.path.exists(dst) and key not in srcset):
            dst = _free(dst, used)
            key = os.path.normcase(dst)
        used.add(key)
        out.append({"src": p, "dst": dst})
    return out


def _free(path, used):
    base, ext = os.path.splitext(path)
    i = 2
    while True:
        cand = "%s (%d)%s" % (base, i, ext)
        if not os.path.exists(cand) and os.path.normcase(cand) not in used:
            return cand
        i += 1


def apply_renames(root, pairs, log=None):
    """真改名，写进撤销记录（撤回中心能回滚）。"""
    log = log or (lambda s: None)
    ops = []
    for it in pairs:
        src, dst = it["src"], it["dst"]
        if not C.is_within(root, src) or not C.is_within(root, dst):
            log("跳过一个越界项：%s" % src)
            continue
        if not os.path.exists(src):
            continue
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst) and os.path.normcase(dst) != os.path.normcase(src):
                dst = C.unique_path(dst)     # 落地前再确认一次，绝不覆盖
            os.rename(src, dst)
            ops.append({"op": "rename", "path": src, "new": dst})
        except OSError as e:
            log("改名失败 %s：%s" % (os.path.basename(src), e))
    if not ops:
        return {"done": 0, "journal": "", "stamp": ""}
    stamp = _stamp(root)
    jp = _write_journal(root, stamp, ops, "批量重命名")
    return {"done": len(ops), "journal": jp, "stamp": stamp}


# ---------------- 4 垃圾站 ----------------
def trash_batches(root):
    base = os.path.join(root, C.TRASH_DIR)
    if not os.path.isdir(base):
        return []
    out = []
    for name in sorted(os.listdir(base), reverse=True):
        d = os.path.join(base, name)
        if not os.path.isdir(d):
            continue
        files = 0
        size = 0
        for dp, dns, fns in os.walk(d):
            for fn in fns:
                files += 1
                try:
                    size += os.path.getsize(os.path.join(dp, fn))
                except OSError:
                    pass
        out.append({"stamp": name, "path": d, "files": files, "bytes": size,
                    "time": time.strftime("%Y-%m-%d %H:%M", time.localtime(_mtime(d)))})
    return out


def batch_files(root, stamp):
    base = os.path.join(root, C.TRASH_DIR, stamp)
    out = []
    for dp, dns, fns in os.walk(base):
        for fn in fns:
            p = os.path.join(dp, fn)
            out.append({"rel": os.path.relpath(p, base), "size": _size(p),
                        "back": os.path.join(root, os.path.relpath(p, base))})
    out.sort(key=lambda x: -x["size"])
    return out


def restore_batch(root, stamp, rels=None):
    """把垃圾站里的东西放回原位；原位已有同名就变成 (2)，不覆盖。"""
    base = os.path.join(root, C.TRASH_DIR, stamp)
    if not os.path.isdir(base):
        raise RuntimeError("这一批已经不在垃圾站里了")
    want = set(x.replace("/", os.sep) for x in rels) if rels else None
    n = 0
    errs = []
    for dp, dns, fns in os.walk(base):
        for fn in fns:
            p = os.path.join(dp, fn)
            tail = os.path.relpath(p, base)
            if want is not None and tail not in want:
                continue
            dst = os.path.join(root, tail)
            if os.path.exists(dst):
                dst = C.unique_path(dst)
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(p, dst)
                n += 1
            except OSError as e:
                errs.append("%s：%s" % (tail, e))
    _prune(base)
    return {"restored": n, "errors": errs}


def purge_batch(root, stamp):
    """彻底删除一批（不可恢复，调用方必须先问）。"""
    base = os.path.join(root, C.TRASH_DIR, stamp)
    if not os.path.isdir(base):
        raise RuntimeError("这一批已经不存在了")
    if not C.is_within(root, base) or C.TRASH_DIR not in base.split(os.sep):
        raise RuntimeError("拒绝删除：路径不在垃圾站里")
    shutil.rmtree(base, ignore_errors=True)
    return {"purged": not os.path.isdir(base)}


def purge_all(root):
    for b in trash_batches(root):
        purge_batch(root, b["stamp"])
    return True


def _prune(base):
    for dp, dns, fns in os.walk(base, topdown=False):
        try:
            if not os.listdir(dp):
                os.rmdir(dp)
        except OSError:
            pass


def _size(p):
    try:
        return os.path.getsize(p)
    except OSError:
        return 0


def empty_dirs(root):
    out = []
    for dp, dns, fns in os.walk(root, topdown=False):
        if os.path.normcase(dp) == os.path.normcase(root):
            continue
        if _skip(os.path.basename(dp)):
            continue
        try:
            if not os.listdir(dp):
                out.append(os.path.relpath(dp, root))
        except OSError:
            pass
    return out


# ---------------- 公共：撤销记录 ----------------
def _stamp(root):
    base = time.strftime("%Y%m%d-%H%M%S")
    jd = os.path.join(root, C.WORK_DIR, "journal")
    os.makedirs(jd, exist_ok=True)
    stamp = base
    i = 2
    while os.path.exists(os.path.join(jd, "%s.json" % stamp)):
        stamp = "%s-%d" % (base, i)
        i += 1
    return stamp


def _write_journal(root, stamp, ops, reason):
    jd = os.path.join(root, C.WORK_DIR, "journal")
    os.makedirs(jd, exist_ok=True)
    jp = os.path.join(jd, "%s.json" % stamp)
    data = {"root": root, "stamp": stamp, "mode": "extras", "reason": reason, "ops": ops}
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    try:
        with open(os.path.join(root, C.WORK_DIR, "last.json"), "w", encoding="utf-8") as f:
            json.dump({"journal": jp, "stamp": stamp}, f, ensure_ascii=False)
    except OSError:
        pass
    try:
        from . import history as H
        H.add(root, jp, len(ops), 0, 0, "extras")
    except Exception:
        pass
    return jp


def trash_paths(root, paths, reason="移入垃圾站"):
    """把一批文件/目录挪进垃圾站，留撤销记录。"""
    stamp = _stamp(root)
    base = os.path.join(root, C.TRASH_DIR, stamp)
    items = []
    for p in paths:
        if not os.path.exists(p) or not C.is_within(root, p):
            continue
        tail = os.path.relpath(p, root)
        dst = C.unique_path(os.path.join(base, tail))
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(p, dst)
            items.append({"src": p, "dst": dst})
        except OSError:
            continue
    if not items:
        return {"stamp": stamp, "items": [], "journal": ""}
    jp = _write_journal(root, stamp, [{"op": "trash", "items": items}], reason)
    return {"stamp": stamp, "items": items, "journal": jp}


# ---------------- 5 报告 ----------------
def report_md(plan, extra=None, app_version=""):
    """把一次整理写成 Markdown 报告：能存档、能贴给人看。"""
    root = plan.root
    t = time.strftime("%Y-%m-%d %H:%M")
    lines = ["# File organization 整理报告", ""]
    lines.append("- 时间：%s" % t)
    lines.append("- 目录：`%s`" % root)
    lines.append("- 中枢：%s" % ("AI 智能" if plan.mode == "ai" else "本地算法"))
    lines.append("- 计划步数：%d" % len(plan.ops))
    if app_version:
        lines.append("- 版本：%s" % app_version)
    lines.append("")
    if plan.before and plan.after:
        b, a = plan.before, plan.after
        lines.append("## 整洁度 %.1f → %.1f（%+.1f）" % (b["total"], a["total"],
                                                    a["total"] - b["total"]))
        lines.append("")
        lines.append("| 指标 | 整理前 | 整理后 | 权重 |")
        lines.append("|---|---|---|---|")
        from . import score as S
        names = {"purity": "纯净度", "naming": "命名", "scatter": "分散度",
                 "junk": "垃圾", "depth": "层级", "dup": "重复"}
        for k in S.WEIGHTS:
            lines.append("| %s | %.1f | %.1f | %d |"
                         % (names.get(k, k), b["parts"][k], a["parts"][k], S.WEIGHTS[k]))
        lines.append("")
    c = plan.counts()
    if c:
        lines.append("## 操作统计")
        lines.append("")
        kn = {"move": "移动", "rename": "改名", "mkdir": "新建目录",
              "rewrite": "改写引用路径", "trash": "清走文件", "rmdir": "删除空目录"}
        for k, v in sorted(c.items(), key=lambda x: -x[1]):
            lines.append("- %s：%d" % (kn.get(k, k), v))
        lines.append("")
    if extra:
        lines.append("## 这次的实际结果")
        lines.append("")
        for k, v in extra.items():
            lines.append("- %s：%s" % (k, v))
        lines.append("")
    if plan.link_units:
        lines.append("## 整体搬迁的引用组")
        lines.append("")
        for u in plan.link_units:
            lines.append("- %s（%d 个文件）" % (u["name"], u.get("moved", 0)))
        lines.append("")
    if plan.notes:
        lines.append("## 备注")
        lines.append("")
        for n in plan.notes:
            lines.append("- %s" % n)
        lines.append("")
    lines.append("## 操作明细")
    lines.append("")
    lines.append("```")
    lines.append(plan.detail(limit=200))
    lines.append("```")
    lines.append("")
    lines.append("> 本报告由 File organization 生成。文件误删、AI 误判、工程链损毁等结果"
                 "由使用者自行承担；重要数据请先备份。")
    return "\n".join(lines)
