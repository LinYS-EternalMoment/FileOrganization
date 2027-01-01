"""解压缩：zip / tar / gz / bz2 / xz 自带支持，7z / rar 走本机 7-Zip。"""
import os
import shutil
import tarfile
import zipfile

from . import common as C
from . import winutil as W

EXTS = {".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".tar.gz",
        ".tar.bz2", ".tar.xz"}
NAME_EXTS = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".zip", ".7z", ".rar",
             ".tar", ".gz", ".bz2", ".xz")


def is_archive(name):
    low = name.lower()
    return any(low.endswith(e) for e in NAME_EXTS)


def list_archives(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        if os.path.basename(dirpath).lower() in (C.WORK_DIR.lower(), C.TRASH_DIR.lower()):
            dirnames[:] = []
            continue
        for f in filenames:
            if is_archive(f):
                p = os.path.join(dirpath, f)
                try:
                    out.append({"path": p, "size": os.path.getsize(p),
                                "name": f})
                except OSError:
                    pass
    return sorted(out, key=lambda x: x["name"].lower())


def default_dest(path):
    base = path
    for e in NAME_EXTS:
        if base.lower().endswith(e):
            base = base[:-len(e)]
            break
    return base


def _safe_target(dest_root, member):
    target = os.path.normpath(os.path.join(dest_root, member))
    if not C.is_within(dest_root, target):
        return None
    return target


def extract(path, dest=None, overwrite=False, progress=None, seven_zip=None):
    dest = dest or default_dest(path)
    os.makedirs(dest, exist_ok=True)
    low = path.lower()
    files = 0
    try:
        if low.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                infos = z.infolist()
                for i, info in enumerate(infos):
                    if progress:
                        progress(i, len(infos), info.filename)
                    tgt = _safe_target(dest, info.filename)
                    if not tgt:
                        continue
                    if os.path.exists(tgt) and not overwrite:
                        continue
                    z.extract(info, dest)
                    files += 1
        elif any(low.endswith(e) for e in (".tar", ".tar.gz", ".tgz", ".tar.bz2",
                                          ".tar.xz", ".gz", ".bz2", ".xz")):
            mode = "r:*"
            with tarfile.open(path, mode) as t:
                members = t.getmembers()
                for i, m in enumerate(members):
                    if progress:
                        progress(i, len(members), m.name)
                    if not m.isfile():
                        continue
                    tgt = _safe_target(dest, m.name)
                    if not tgt:
                        continue
                    if os.path.exists(tgt) and not overwrite:
                        continue
                    t.extract(m, dest, set_attrs=False)
                    files += 1
        else:
            seven = seven_zip or W.which_7z()
            if not seven:
                raise RuntimeError("解压 %s 需要 7-Zip（装一个 7-Zip 或先用系统解压）"
                                   % os.path.basename(path))
            args = [seven, "x", path, "-o" + dest, "-y"]
            if overwrite:
                args.append("-aoa")
            code, out = W.run(args, timeout=1800)
            if code != 0:
                raise RuntimeError("7z 失败：%s" % out[-300:])
            for _, _, fs in os.walk(dest):
                files += len(fs)
    except (zipfile.BadZipFile, tarfile.TarError) as e:
        raise RuntimeError("压缩包损坏：%s" % e)
    return {"dest": dest, "files": files}
