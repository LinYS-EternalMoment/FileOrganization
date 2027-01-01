"""解除工程链引用与绑定：把"一个动别的全崩"的关系拆开，或直接把引用改成绝对路径。"""
import os
import re

from . import common as C
from . import deps as D
from . import winutil as W
from .planner import Plan
from .scan import scan, is_text_file

MODE_INLINE = "inline"      # 把引用到的外部资源复制到引用方旁边，再改指向本地副本
MODE_ABS = "abs"            # 相对引用改绝对路径，文件可以随便搬
MODE_LINKS = "links"        # 清理 junction / 符号链接 / 指向外部的快捷方式
ASSET_DIR = "assets"


def _build(root, progress=None):
    res = scan(root)
    graph = D.build(root, res.items, progress=progress)
    return res, graph


def report(root, progress=None):
    res, g = _build(root, progress)
    lines = ["扫描文本文件 %d 个，识别路径引用 %d 条" % (g.scanned, len(g.refs))]
    external = [r for r in g.refs if os.path.dirname(r.src) != os.path.dirname(r.target)]
    lines.append("跨目录引用 %d 条（这类引用一搬就断）" % len(external))
    comps = g.components()
    lines.append("互相牵连的文件组 %d 个，涉及文件 %d 个" % (len(comps), len(g.linked())))
    for c in comps[:8]:
        sample = sorted(os.path.relpath(p, root) for p in list(c)[:3])
        lines.append("  · %d 个文件：%s..." % (len(c), "、".join(sample)))
    # 断了的目标：像路径但解析不到
    missing = []
    cand = [it for it in res.items if is_text_file(it.path) and it.size < 4 * 1024 * 1024]
    for it in cand[:400]:
        try:
            with open(it.path, "rb") as f:
                text = f.read().decode("utf-8", "surrogateescape")
        except OSError:
            continue
        for m in D.QUOTED_RE.finditer(text):
            raw = m.group(2)
            if not D._looks_like_path(raw) or re.search(r"\s", raw):
                continue
            tgt, _ = D._resolve(root, it.path, raw)
            if not tgt:
                missing.append((os.path.relpath(it.path, root), raw))
    if missing:
        lines.append("疑似已断的引用 %d 条：" % len(missing))
        for s, r in missing[:10]:
            lines.append("  ! %s → %s" % (s, r))
    links = find_links(root)
    if links:
        lines.append("发现 junction/符号链接/外指快捷方式 %d 个：" % len(links))
        for l in links[:10]:
            lines.append("  ~ %s → %s" % (l["rel"], l["target"]))
    if not external and not missing and not links:
        lines.append("这个目录很干净：没有跨目录引用，也没有链接绑定。")
    return "\n".join(lines), g


def find_links(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        if os.path.basename(dirpath).lower() in (C.WORK_DIR.lower(), C.TRASH_DIR.lower()):
            dirnames[:] = []
            continue
        for d in list(dirnames):
            p = os.path.join(dirpath, d)
            if W.is_reparse(p):
                try:
                    tgt = os.path.realpath(p)
                except OSError:
                    tgt = "?"
                out.append({"path": p, "rel": os.path.relpath(p, root), "target": tgt,
                            "kind": "junction"})
                dirnames.remove(d)
        for f in filenames:
            if not f.lower().endswith(".lnk"):
                continue
            p = os.path.join(dirpath, f)
            tgt, args = W.read_shortcut(p)
            if tgt and not C.is_within(root, os.path.normpath(tgt)):
                out.append({"path": p, "rel": os.path.relpath(p, root), "target": tgt,
                            "kind": "快捷方式"})
    return out


def _asset_name(src_dir, target, taken):
    name = os.path.basename(target)
    dst = os.path.join(src_dir, ASSET_DIR, name)
    if not os.path.exists(dst) and name not in taken:
        taken.add(name)
        return dst
    stem, ext = os.path.splitext(name)
    i = 2
    while True:
        cand = os.path.join(src_dir, ASSET_DIR, "%s_%d%s" % (stem, i, ext))
        if not os.path.exists(cand) and os.path.basename(cand) not in taken:
            taken.add(os.path.basename(cand))
            return cand
        i += 1


def build_plan(root, mode=MODE_INLINE, progress=None):
    root = os.path.abspath(root)
    plan = Plan(root, "unlink")
    res = scan(root)
    if mode == MODE_LINKS:
        for l in find_links(root):
            plan.add("rmlink", "%s 绑定 → %s" % (l["kind"], l["target"]), danger=True,
                     path=l["path"])
        plan.notes.append("只删链接本身，链接指向的真实文件不动")
        return plan

    g = D.build(root, res.items, progress=progress)
    if mode == MODE_ABS:
        by_file = {}
        for r in g.refs:
            if r.style != "rel":
                continue
            if os.path.normcase(r.target) == os.path.normcase(r.src):
                continue
            raw = r.target
            if "\\" in r.raw:
                raw = raw.replace("/", "\\")
            else:
                raw = raw.replace("\\", "/")
            if raw == r.raw:
                continue
            by_file.setdefault(r.src, []).append({"start": r.start, "end": r.end, "new": raw})
        for src, edits in by_file.items():
            edits.sort(key=lambda e: -e["start"])
            plan.add("rewrite", "相对引用改绝对（%d 处）" % len(edits), danger=True,
                     path=src, edits=edits)
        plan.notes.append("改完后这些文件单独搬到哪儿都还能找到原资源")
        return plan

    # inline：外部资源就地复制 + 改指向副本
    copied = {}
    taken = {}
    by_file = {}
    for r in g.refs:
        src_dir = os.path.dirname(r.src)
        if C.is_within(src_dir, r.target):
            continue                     # 已经在引用方自己的目录里，不用管
        key = (os.path.normcase(src_dir), os.path.normcase(r.target))
        if key not in copied:
            dst = _asset_name(src_dir, r.target, taken.setdefault(os.path.normcase(src_dir), set()))
            copied[key] = dst
            plan.add("copy", "复制资源 %s" % os.path.basename(r.target), danger=False,
                     src=r.target, dst=dst)
        dst = copied[key]
        raw = "./%s/%s" % (ASSET_DIR, os.path.basename(dst))
        if "\\" in r.raw:
            raw = raw.replace("/", "\\")
        by_file.setdefault(r.src, []).append({"start": r.start, "end": r.end, "new": raw})
    for src, edits in by_file.items():
        edits.sort(key=lambda e: -e["start"])
        plan.add("rewrite", "引用指向本地副本（%d 处）" % len(edits), danger=True,
                 path=src, edits=edits)
    plan.notes.append("复制的是资源副本，原文件保留；确认没问题后你可以自己删原工程")
    return plan
