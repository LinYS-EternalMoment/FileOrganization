"""File organization - 公共常量与工具函数。"""
import os
import re
import json
import time
import hashlib
import unicodedata


APP_NAME = "FileOrganization"
WORK_DIR = ".fo"           # 工作目录（日志、备份、垃圾站）
TRASH_DIR = "_FO_Trash"

# ---------------- 分类表 ----------------
CATEGORIES = [
    ("图片", "jpg jpeg png gif bmp webp svg ico heic heif tif tiff psd raw cr2 nef arw avif"),
    ("视频", "mp4 mkv avi mov wmv flv webm m4v rmvb ts mpg mpeg 3gp"),
    ("音频", "mp3 wav flac aac m4a ogg wma mid midi amr opus"),
    ("文档", "doc docx pdf txt md rtf odt wps pages tex epub mobi azw3 chm"),
    ("表格", "xls xlsx csv ods numbers tsv"),
    ("演示", "ppt pptx odp key"),
    ("压缩包", "zip rar 7z tar gz bz2 xz iso cab tgz"),
    ("安装包", "exe msi msix appx dmg deb rpm apk ipa appimage"),
    ("代码", "py js jsx ts tsx java c cpp cc cxx h hpp cs rs go rb php lua "
             "html htm css scss less json xml yml yaml toml ini sh bat ps1 "
             "sql vb asm sb3 gd tscn tres glsl hlsl make cmake gradle"),
    ("字体", "ttf otf woff woff2 fon"),
    ("数据", "db sqlite sqlite3 dat bin log bak parquet db3 mdf"),
    ("模型", "obj fbx stl blend glb gltf dae 3ds ma max unitypackage"),
    ("电子书", "azw azw3 epub mobi fb2 djvu"),
    ("快捷方式", "lnk url desktop"),
]

CATS = []
EXT2CAT = {}
for _cat, _exts in CATEGORIES:
    CATS.append(_cat)
    for _e in _exts.split():
        EXT2CAT.setdefault(_e, _cat)

OTHER = "其他"
CATS.append(OTHER)

# 代码/工程类：参与依赖分析
CODE_CATS = {"代码", "数据"}

# ---------------- 文件头识别 ----------------
# zip 家族的容器格式：文件头是 PK，但扩展名本来就是对的，不能当"错扩展名"处理
ZIP_LIKE = {"docx", "xlsx", "pptx", "odt", "ods", "odp", "epub", "jar", "apk",
            "sb3", "vsix", "whl", "nupkg", "xpi", "pk3", "ipa", "aar"}

MAGIC = [
    (b"\x89PNG", "图片", "png"),
    (b"\xff\xd8\xff", "图片", "jpg"),
    (b"GIF8", "图片", "gif"),
    (b"BM", "图片", "bmp"),
    (b"RIFF", "音频", "wav"),
    (b"ID3", "音频", "mp3"),
    (b"fLaC", "音频", "flac"),
    (b"OggS", "音频", "ogg"),
    (b"%PDF", "文档", "pdf"),
    (b"PK\x03\x04", "压缩包", "zip"),
    (b"Rar!\x1a", "压缩包", "rar"),
    (b"7z\xbc\xaf", "压缩包", "7z"),
    (b"MZ", "安装包", "exe"),
    (b"\x7fELF", "安装包", "elf"),
    (b"\xd0\xcf\x11\xe0", "文档", "doc"),
]

# ---------------- 垃圾文件 ----------------
JUNK_EXT = {"tmp", "temp", "crdownload", "part", "partial", "download", "dmp", "swp", "swo"}
JUNK_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db", ".directory"}
JUNK_PREFIX = ("~$", "~wrs", ".~lock.")
JUNK_MIN_SIZE_ZERO = True        # 0 字节文件视为垃圾

# ---------------- 脏目录名 ----------------
BAD_DIR_RE = re.compile(
    r"^(新建文件夹|新建目录|new\s*folder|untitled|未命名|未命名文件夹|无标题|"
    r"temp|tmp|test|新建|杂项|杂物|其他|其它|乱七八糟|备份|backup|bak|"
    r"copy|副本|复制|待整理|待分类|存|stuff|misc|aaa|abc|asdf|qwer|zzz|"
    r"\d{1,2}|[a-z]{1,3})$", re.I)

NOISE_WORDS = [
    "副本", "copy", "最终版", "最终", "final", "fin", "新建", "未命名", "untitled",
    "screenshot", "截图", "屏幕截图", "img", "image", "dsc", "pxl", "video",
    "微信图片", "qq图片", "下载", "download", "temp", "tmp", "备份", "backup",
    "修改版", "改", "v1", "v2", "ok", "完成", "版本", "文档", "文件", "新建文件夹",
]
NOISE_RE = re.compile("|".join(re.escape(w) for w in NOISE_WORDS), re.I)
BRACKET_RE = re.compile(r"[\(（\[【]\s*\d+\s*[\)）\]】]")
TRAIL_NOISE_RE = re.compile(r"(\s*[-_ ]\s*(副本|copy|final|fin|ok|new|新建|备份|bak))+$", re.I)


def normalize_text(s):
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("\u3000", " ")
    return s.strip()


def clean_stem(name):
    """去掉文件名里的噪音修饰词，保留主干。"""
    stem, ext = os.path.splitext(normalize_text(name))
    s = BRACKET_RE.sub("", stem)
    s = TRAIL_NOISE_RE.sub("", s)
    s = NOISE_RE.sub(" ", s)
    s = re.sub(r"[_\-.]+", " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -_")
    s = re.sub(r"^[\d\s\-_.]+", "", s)          # 去掉开头的日期/序号
    return s.strip() or stem.strip() or "未命名"


def tokens(name):
    """语义 token：拉丁词 + 中文二元组。"""
    stem = clean_stem(name).lower()
    out = set()
    for w in re.findall(r"[a-z][a-z0-9]{1,}", stem):
        out.add(w)
    for run in re.findall(r"[\u4e00-\u9fff]+", stem):
        if len(run) == 1:
            out.add(run)
        for i in range(len(run) - 1):
            out.add(run[i:i + 2])
        if len(run) >= 4:
            out.add(run[:2])
            out.add(run[-2:])
    return out


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def cat_of(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return EXT2CAT.get(ext, OTHER)


def is_junk_name(name):
    low = normalize_text(name).lower()
    if low in JUNK_NAMES:
        return True
    if low.startswith(JUNK_PREFIX):
        return True
    ext = os.path.splitext(low)[1].lstrip(".")
    return ext in JUNK_EXT


def is_bad_dir_name(name):
    n = normalize_text(name)
    return bool(BAD_DIR_RE.match(n)) or len(n.strip(". _-")) == 0


def sniff(path):
    """读文件头，返回 (分类, 扩展名) 猜测。"""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None, None
    for sig, cat, ext in MAGIC:
        if head.startswith(sig):
            return cat, ext
    if len(head) >= 12 and head[4:8] == b"ftyp":
        return "视频", "mp4"
    return None, None


# ---------------- 路径工具 ----------------
def is_within(root, path):
    try:
        root = os.path.normcase(os.path.abspath(root))
        path = os.path.normcase(os.path.abspath(path))
        return path == root or path.startswith(root + os.sep)
    except (ValueError, TypeError):
        return False


def rel(root, path):
    return os.path.relpath(path, root)


def unique_path(path):
    """若目标已存在，追加 (2)(3)...，绝不覆盖。"""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 2
    while True:
        cand = "%s (%d)%s" % (base, i, ext)
        if not os.path.exists(cand):
            return cand
        i += 1


def safe_name(name, fallback="未命名"):
    n = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", normalize_text(name))
    n = re.sub(r"\s{2,}", " ", n).strip(" .")
    if not n or n in (".", ".."):
        return fallback
    return n[:80]


def file_hash(path, limit=1 << 20):
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(limit)
                if not chunk:
                    break
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return "%.0f %s" % (n, unit) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024.0


# ---------------- 配置 ----------------
def config_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(config_dir(), "config.json")


DEFAULT_CONFIG = {
    "ai": {"base_url": "https://api.openai.com/v1", "api_key": "", "model": "gpt-4o-mini"},
    "mode": "local",
    "last_dir": "",
    "max_rewrite_mb": 4,
    "protect_projects": True,
    "rules": [],
    "ui": {"theme": "light", "font_size": 13, "compact": False, "confirm": "item",
           "preview_first": True, "show_danger": True},
    "safe": {"max_ops": 3000, "block_system": True, "backup_rewrite": True,
             "auto_max_moves": 300},
}


def stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def default_rules():
    """把内置分类表抄成可编辑的形式，给设置页当初始值。"""
    return [[cat, exts] for cat, exts in CATEGORIES]


def apply_rules(cfg=None):
    """按配置里的自定义分类规则重建扩展名映射；没配就退回内置表。

    改的是模块级的 CATS / EXT2CAT，所以所有用 cat_of() 的地方一起生效。
    """
    global CATS, EXT2CAT
    rows = []
    if isinstance(cfg, dict):
        rows = cfg.get("rules") or []
    if not rows:
        rows = default_rules()
    cats = []
    mapping = {}
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        name = str(row[0]).strip()
        if not name or name in cats:
            continue
        cats.append(name)
        for e in str(row[1]).replace(",", " ").replace("，", " ").split():
            key = e.lower().lstrip(".")
            if key.isalnum() or "-" in key:
                mapping.setdefault(key, name)
    if OTHER not in cats:
        cats.append(OTHER)
    if not mapping:
        return CATS
    CATS = cats
    EXT2CAT = mapping
    return CATS


def is_system_path(path):
    """系统盘根、Windows、Program Files、用户目录根这类地方不让整体整理。"""
    p = os.path.normcase(os.path.abspath(path))
    drive = os.path.splitdrive(p)[0]
    if not p or p == os.path.normcase(drive + os.sep):
        return True
    bad = [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), ""),
           os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), ""),
           os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), ""),
           os.path.join(os.environ.get("USERPROFILE", ""), ""),
           os.path.join(os.environ.get("APPDATA", ""), ""),
           os.path.join(os.environ.get("LOCALAPPDATA", ""), "")]
    for b in bad:
        if not b:
            continue
        nb = os.path.normcase(b.rstrip("\\/"))
        if p == nb:
            return True
    if p.count(os.sep) <= 2 and p.endswith(os.sep) is False and p[1:3] == ":":
        return False
    return False


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        for k, v in data.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    except (OSError, ValueError):
        pass
    apply_rules(cfg)
    return cfg


def save_config(cfg):
    apply_rules(cfg)
    try:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except OSError:
        return False
