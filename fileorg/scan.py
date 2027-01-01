"""扫描阶段：把一个目录的"整体样子"摸清楚。"""
import os
import time

from . import common as C

# 工程根标志文件 / 目录：命中即视为不可拆分的整体
PROJECT_FILES = {
    "package.json", "requirements.txt", "pyproject.toml", "setup.py", "pom.xml",
    "build.gradle", "build.gradle.kts", "settings.gradle", "cargo.toml", "go.mod",
    "composer.json", "gemfile", "tsconfig.json", "deno.json", "cmakelists.txt",
    "makefile", "project.godot", "index.html", ".gitignore", "manifest.json",
    "pubspec.yaml", "package.swift", "mix.exs", "build.zig",
}
PROJECT_DIRS = {"node_modules", ".git", ".svn", ".hg", "venv", ".venv", "env",
                "__pycache__", "bin", "obj", "target", "dist", "build", ".idea", ".vscode"}
PROJECT_EXT = {".sln", ".csproj", ".vcxproj", ".uproject", ".xcodeproj", ".gdextension"}

TEXT_EXT = {"txt", "md", "json", "xml", "yml", "yaml", "toml", "ini", "csv", "log",
            "py", "js", "jsx", "ts", "tsx", "java", "c", "h", "cpp", "cc", "hpp",
            "cs", "rs", "go", "rb", "php", "lua", "html", "htm", "css", "scss",
            "less", "sh", "bat", "ps1", "sql", "gd", "tscn", "tres", "glsl", "hlsl",
            "sb3", "cfg", "conf", "env", "gradle", "cmake", "make", "pro", "pri"}

SKIP_NAMES = {C.WORK_DIR.lower(), C.TRASH_DIR.lower(), "$recycle.bin",
              "system volume information", "config.msi"}


class Item(object):
    __slots__ = ("path", "rel", "name", "ext", "size", "mtime", "cat", "depth",
                 "parent", "protected", "protect_why", "tok")

    def __init__(self, root, path, st):
        self.path = path
        self.rel = C.rel(root, path)
        self.name = os.path.basename(path)
        self.ext = os.path.splitext(self.name)[1].lower().lstrip(".")
        self.size = st.st_size
        self.mtime = st.st_mtime
        self.cat = C.cat_of(path)
        self.depth = self.rel.count(os.sep)
        self.parent = os.path.dirname(path)
        self.protected = False
        self.protect_why = ""
        self.tok = None

    def tokens(self):
        if self.tok is None:
            self.tok = C.tokens(self.name)
        return self.tok

    def as_dict(self):
        return {"path": self.path, "rel": self.rel, "name": self.name,
                "cat": self.cat, "size": self.size,
                "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(self.mtime)),
                "protected": self.protected, "why": self.protect_why}


class ScanResult(object):
    def __init__(self, root):
        self.root = root
        self.items = []          # Item
        self.dirs = []           # 相对路径
        self.empties = []        # 空目录
        self.projects = []       # 项目根（绝对路径）
        self.skipped = []
        self.total_size = 0
        self.started = time.time()
        self.elapsed = 0.0
        self.junk = []           # 明确的垃圾文件

    @property
    def files(self):
        return self.items

    def by_rel(self):
        return {it.rel: it for it in self.items}

    def cat_count(self):
        d = {}
        for it in self.items:
            d[it.cat] = d.get(it.cat, 0) + 1
        return d

    def dir_files(self):
        """目录 -> 文件数"""
        d = {}
        for it in self.items:
            k = os.path.dirname(it.rel)
            d[k] = d.get(k, 0) + 1
        return d

    def summary(self):
        cc = self.cat_count()
        lines = ["项目根：%s" % self.root,
                 "文件 %d 个，目录 %d 个，体积 %s，用时 %.2fs"
                 % (len(self.items), len(self.dirs), C.human_size(self.total_size), self.elapsed),
                 "识别到工程目录 %d 个（整体保护，不拆开）" % len(self.projects)]
        lines.append("分类分布：" + "  ".join("%s %d" % (k, v)
                                          for k, v in sorted(cc.items(), key=lambda x: -x[1])))
        root_files = [it for it in self.items if it.depth == 0]
        lines.append("根目录散落文件 %d 个" % len(root_files))
        if self.junk:
            lines.append("疑似垃圾 %d 个" % len(self.junk))
        if self.skipped:
            lines.append("跳过（无权限/系统）%d 项" % len(self.skipped))
        return "\n".join(lines)


def scan(root, max_files=200000, follow_links=False):
    root = os.path.abspath(root)
    res = ScanResult(root)
    t0 = time.time()
    stack = [(root, 0)]
    seen_dirs = set()
    while stack:
        cur, depth = stack.pop()
        try:
            entries = list(os.scandir(cur))
        except OSError as e:
            res.skipped.append((cur, str(e)))
            continue
        seen_dirs.add(os.path.normcase(cur))
        has_child = False
        for e in entries:
            low = e.name.lower()
            if low in SKIP_NAMES:
                continue
            try:
                if e.is_symlink() and not follow_links:
                    continue
                if e.is_dir(follow_symlinks=False):
                    has_child = True
                    stack.append((e.path, depth + 1))
                    continue
                st = e.stat(follow_symlinks=False)
            except OSError as ex:
                res.skipped.append((e.path, str(ex)))
                continue
            if len(res.items) >= max_files:
                res.skipped.append((e.path, "超过文件数上限"))
                continue
            has_child = True
            it = Item(root, e.path, st)
            res.items.append(it)
            res.total_size += it.size
        if not has_child and cur != root:
            res.empties.append(cur)
    # 目录列表（含空目录）
    dirs = set()
    for it in res.items:
        p = os.path.dirname(it.path)
        while p and os.path.normcase(p) != os.path.normcase(root):
            dirs.add(os.path.relpath(p, root))
            p = os.path.dirname(p)
    for e in res.empties:
        dirs.add(os.path.relpath(e, root))
    res.dirs = sorted(dirs)
    res.junk = [it for it in res.items if _is_junk(it)]
    mark_projects(res)
    res.elapsed = time.time() - t0
    return res


def _is_junk(it):
    if it.name.startswith("."):
        return False
    if it.size == 0 and C.JUNK_MIN_SIZE_ZERO:
        return True
    return C.is_junk_name(it.name)


def mark_projects(res):
    """找出工程根，并把里面的文件标记为受保护。"""
    found = []
    roots = [res.root] + [os.path.join(res.root, d) for d in res.dirs]
    for d in roots:
        try:
            names = {n.lower() for n in os.listdir(d)}
        except OSError:
            continue
        hit = False
        if names & PROJECT_FILES:
            hit = True
        if names & PROJECT_DIRS and (names & {"package.json", "pyproject.toml", "go.mod",
                                              "cargo.toml", "pom.xml", "project.godot"}) == set():
            # 只有 node_modules 之类而没有工程描述文件，仍视作可能的工程（保守保护）
            hit = True
        for n in names:
            if os.path.splitext(n)[1] in PROJECT_EXT:
                hit = True
                break
        if hit and d != res.root:
            found.append(d)
    # 去掉被另一个工程根包含的（保留最外层）
    found.sort(key=len)
    outermost = []
    for d in found:
        if not any(C.is_within(o, d) for o in outermost):
            outermost.append(d)
    res.projects = outermost
    for it in res.items:
        for pj in outermost:
            if C.is_within(pj, it.path):
                it.protected = True
                it.protect_why = "工程成员（%s）" % os.path.basename(pj)
                break


def is_text_file(path, max_mb=8):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in TEXT_EXT:
        return True
    try:
        if os.path.getsize(path) > max_mb * 1024 * 1024:
            return False
        with open(path, "rb") as f:
            chunk = f.read(4096)
    except OSError:
        return False
    if b"\x00" in chunk:
        return False
    try:
        chunk.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return ext not in ("exe", "dll", "bin")
