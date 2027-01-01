"""依赖分析：找出"互相引用"的文件，搬迁时同步改路径，避免工具链崩掉。"""
import os
import re

from . import common as C
from .scan import is_text_file

QUOTED_RE = re.compile(r"""(["'`])([^"'`\r\n]{1,300})\1""")
PATH_EXT_RE = re.compile(r"\.[A-Za-z0-9]{1,6}$")
URL_PREFIX = ("http://", "https://", "data:", "mailto:", "#", "javascript:")
STYLE_RES = "res://"
STYLE_FILE = "file://"


class Ref(object):
    __slots__ = ("src", "raw", "start", "end", "target", "style", "quote")

    def __init__(self, src, raw, start, end, target, style, quote):
        self.src = src
        self.raw = raw
        self.start = start
        self.end = end
        self.target = target
        self.style = style
        self.quote = quote

    def __repr__(self):
        return "Ref(%s -> %s)" % (os.path.basename(self.src), self.raw)


class LinkGraph(object):
    def __init__(self, root):
        self.root = root
        self.refs = []                    # Ref
        self.by_src = {}
        self.by_target = {}
        self.scanned = 0
        self.skipped = []

    def add(self, r):
        self.refs.append(r)
        self.by_src.setdefault(os.path.normcase(r.src), []).append(r)
        if r.target:
            self.by_target.setdefault(os.path.normcase(r.target), []).append(r)

    def targets_of(self, path):
        return self.by_src.get(os.path.normcase(path), [])

    def referrers_of(self, path):
        return self.by_target.get(os.path.normcase(path), [])

    def components(self, allow=None):
        """弱连通分量：同一分量内的文件必须一起动。
        allow(path) 可用来把某些节点排除在分量之外（例如被保护的工程文件）。"""
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for r in self.refs:
            if not r.target:
                continue
            a = os.path.normcase(r.src)
            b = os.path.normcase(r.target)
            if allow and not (allow(a) and allow(b)):
                continue
            union(a, b)
        groups = {}
        for k in list(parent):
            groups.setdefault(find(k), set()).add(k)
        return [g for g in groups.values() if len(g) > 1]

    def linked(self):
        """所有处于引用关系里的文件集合（normcase）。"""
        out = set()
        for g in self.components():
            out |= g
        return out

    def stats(self):
        return {"refs": len(self.refs), "files_scanned": self.scanned,
                "clusters": len(self.components()), "linked": len(self.linked())}


def _looks_like_path(s):
    if not s or len(s) < 3 or "\n" in s:
        return False
    if s.lower().startswith(URL_PREFIX):
        return False
    if s.lower().startswith(STYLE_RES) or s.lower().startswith(STYLE_FILE):
        return True
    if s.startswith("./") or s.startswith("../") or s.startswith(".\\") or s.startswith("..\\"):
        return True
    if "/" in s or "\\" in s:
        return True
    return False


def _resolve(root, src, raw):
    """把引用字符串解析成真实存在的绝对路径；解析不出返回 None。"""
    s = raw.strip()
    style = "rel"
    if s.lower().startswith(STYLE_RES):
        s = s[len(STYLE_RES):]
        style = STYLE_RES
        base = _owner_project(root, src)
    elif s.lower().startswith(STYLE_FILE):
        s = s[len(STYLE_FILE):].lstrip("/")
        style = "abs"
        base = root
    elif re.match(r"^[A-Za-z]:[\\/]", s):
        cand = os.path.normpath(s)
        return (cand if os.path.exists(cand) else None), "abs"
    elif s.startswith("/") or s.startswith("\\"):
        s = s.lstrip("/\\")
        style = "root"
        base = root
    else:
        base = os.path.dirname(src)
    s = s.replace("\\", os.sep).replace("/", os.sep)
    s = s.split("?")[0].split("#")[0]
    if "%20" in s:
        s = s.replace("%20", " ")
    cand = os.path.normpath(os.path.join(base, s))
    if os.path.exists(cand) and C.is_within(root, cand):
        return cand, style
    # 相对路径兜底：相对项目根
    cand2 = os.path.normpath(os.path.join(root, s))
    if style == "rel" and os.path.exists(cand2) and C.is_within(root, cand2):
        return cand2, style
    return None, style


def _owner_project(root, src):
    p = os.path.dirname(src)
    while C.is_within(root, p) and os.path.normcase(p) != os.path.normcase(root):
        for marker in ("project.godot", "package.json", "pyproject.toml", ".git"):
            if os.path.exists(os.path.join(p, marker)):
                return p
        p = os.path.dirname(p)
    return root


def build(root, items, cfg=None, progress=None):
    """扫描文本类文件里的路径引用，构建依赖图。"""
    cfg = cfg or {}
    limit = int(cfg.get("max_rewrite_mb", 4)) * 1024 * 1024
    g = LinkGraph(root)
    cand = [it for it in items if it.size <= limit and is_text_file(it.path)]
    for i, it in enumerate(cand):
        if progress and i % 40 == 0:
            progress(i, len(cand), "分析依赖：%s" % it.name)
        try:
            with open(it.path, "rb") as f:
                text = f.read().decode("utf-8", "surrogateescape")
        except OSError as e:
            g.skipped.append((it.path, str(e)))
            continue
        g.scanned += 1
        if "\x00" in text:
            continue
        for m in QUOTED_RE.finditer(text):
            raw = m.group(2)
            if not _looks_like_path(raw):
                continue
            target, style = _resolve(root, it.path, raw)
            if not target:
                continue
            if os.path.normcase(target) == os.path.normcase(it.path):
                continue
            g.add(Ref(it.path, raw, m.start(2), m.end(2), target,
                      style, m.group(1)))
    return g


def moved_target(path, moves):
    """若 path 在被移动的目录/文件之下，返回移动后的新路径。"""
    for old, new in moves:
        if os.path.normcase(old) == os.path.normcase(path):
            return new
        if C.is_within(old, path):
            tail = os.path.relpath(path, old)
            return os.path.normpath(os.path.join(new, tail))
    return None


def _new_raw(ref, new_target, root, new_src=None):
    src = new_src or ref.src
    src_dir = os.path.dirname(src)
    if ref.style == STYLE_RES:
        base = _owner_project(root, src)
        try:
            p = os.path.relpath(new_target, base)
        except ValueError:
            return None
        if p.startswith(".."):
            return None
        return STYLE_RES + p.replace(os.sep, "/")
    if ref.style == "abs":
        p = new_target.replace(os.sep, "/")
        return STYLE_FILE + p if ref.raw.lower().startswith(STYLE_FILE) else p
    if ref.style == "root":
        p = os.path.relpath(new_target, root).replace(os.sep, "/")
        return "/" + p
    try:
        p = os.path.relpath(new_target, src_dir)
    except ValueError:
        return None
    if "\\" in ref.raw:
        p = p.replace("/", "\\")
    else:
        p = p.replace(os.sep, "/")
    if ref.raw.startswith("./") and not p.startswith("."):
        p = "./" + p
    return p


def rewrite_edits(graph, moves, root):
    """返回 {文件: [(start, end, 新字符串)]}，供执行器批量改写。"""
    edits = {}
    for r in graph.refs:
        if not r.target:
            continue
        new_src = moved_target(r.src, moves) or r.src
        nt = moved_target(r.target, moves) or r.target
        if os.path.normcase(new_src) == os.path.normcase(r.src) and \
                os.path.normcase(nt) == os.path.normcase(r.target):
            continue
        new_raw = _new_raw(r, nt, root, new_src)
        if not new_raw or new_raw == r.raw:
            continue
        edits.setdefault(r.src, []).append((r.start, r.end, new_raw))
    return edits


def describe(graph, path):
    out = []
    rs = graph.targets_of(path)
    if rs:
        out.append("「%s」引用了 %d 个对象：" % (os.path.basename(path), len({r.target for r in rs})))
        for r in rs[:40]:
            out.append("  → %s   (写法：%s)" % (r.raw, r.style))
    rr = graph.referrers_of(path)
    if rr:
        out.append("「%s」被 %d 处引用：" % (os.path.basename(path), len(rr)))
        for r in rr[:40]:
            out.append("  ← %s   (写法：%s)" % (r.src, r.raw))
    if not out:
        out.append("「%s」没有检测到引用关系。" % os.path.basename(path))
    return "\n".join(out)
