"""整台电脑深度清理：缓存、日志、残留 + 内存回收。默认只算不动，点确认才真删。"""
import fnmatch
import glob
import os
import time

from . import winutil as W

WIN = os.environ.get("SystemRoot", r"C:\Windows")
LOCAL = os.environ.get("LOCALAPPDATA", "")
ROAM = os.environ.get("APPDATA", "")
USER = os.environ.get("USERPROFILE", "")
PROGRAMDATA = os.environ.get("PROGRAMDATA", r"C:\ProgramData")


def items():
    return [
        {"id": "temp_user", "label": "用户临时文件（%TEMP%）", "on": True, "admin": False},
        {"id": "temp_win", "label": "系统临时文件（Windows\\Temp）", "on": True, "admin": True},
        {"id": "recycle", "label": "清空回收站", "on": True, "admin": False},
        {"id": "dns", "label": "刷新 DNS 缓存", "on": True, "admin": False},
        {"id": "thumbnail", "label": "缩略图 / 图标缓存", "on": True, "admin": False},
        {"id": "wer", "label": "Windows 错误报告缓存", "on": True, "admin": False},
        {"id": "memory", "label": "释放内存（工作集 + 待机内存）", "on": True, "admin": False},
        {"id": "browser", "label": "浏览器缓存（Chrome / Edge）", "on": False, "admin": False},
        {"id": "wu_download", "label": "Windows 更新下载缓存", "on": False, "admin": True},
        {"id": "prefetch", "label": "预读取文件（Prefetch）", "on": False, "admin": True},
        {"id": "logs", "label": "系统日志残留（7 天前）", "on": False, "admin": True},
        {"id": "wechat", "label": "微信缓存", "on": False, "admin": False},
        {"id": "qq", "label": "QQ 缓存", "on": False, "admin": False},
    ]


def _dirs(item_id):
    if item_id == "temp_user":
        return [os.environ.get("TEMP", os.path.join(LOCAL, "Temp"))]
    if item_id == "temp_win":
        return [os.path.join(WIN, "Temp")]
    if item_id == "wu_download":
        return [os.path.join(WIN, "SoftwareDistribution", "Download")]
    if item_id == "prefetch":
        return [os.path.join(WIN, "Prefetch")]
    if item_id == "wer":
        return [os.path.join(LOCAL, "Microsoft", "Windows", "WER"),
                os.path.join(PROGRAMDATA, "Microsoft", "Windows", "WER"),
                os.path.join(LOCAL, "CrashDumps")]
    if item_id == "logs":
        return [os.path.join(WIN, "Logs"), os.path.join(WIN, "Panther"),
                os.path.join(LOCAL, "Temp")]
    if item_id == "browser":
        out = []
        for base in ("Google\\Chrome\\User Data", "Microsoft\\Edge\\User Data"):
            root = os.path.join(LOCAL, base)
            if not os.path.isdir(root):
                continue
            for prof in glob.glob(os.path.join(root, "*")):
                for sub in ("Cache", "Code Cache", "GPUCache", "Service Worker\\CacheStorage"):
                    p = os.path.join(prof, sub)
                    if os.path.isdir(p):
                        out.append(p)
        return out
    if item_id in ("wechat", "qq"):
        names = ("WeChat Files", "xwechat_files") if item_id == "wechat" else ("Tencent Files",)
        out = []
        for n in names:
            root = os.path.join(USER, "Documents", n)
            if not os.path.isdir(root):
                continue
            for acc in glob.glob(os.path.join(root, "*")):
                for sub in ("FileStorage\\Cache", "FileStorage\\Temp", "Cache", "Temp",
                            "cache", "temp"):
                    p = os.path.join(acc, sub)
                    if os.path.isdir(p):
                        out.append(p)
        for pat in (os.path.join(ROAM, "Tencent", "WeChat", "*"),
                    os.path.join(ROAM, "Tencent", "QQ", "*")):
            for p in glob.glob(pat):
                if os.path.isdir(p) and os.path.basename(p).lower() in ("temp", "log", "logs",
                                                                        "crash"):
                    out.append(p)
        return out
    return []


def _files_in(dirs, older_days=0, pattern=None):
    cutoff = time.time() - older_days * 86400
    out = []
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for dirpath, dirnames, filenames in os.walk(d):
            for f in filenames:
                if pattern and not fnmatch.fnmatch(f.lower(), pattern):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if older_days and st.st_mtime > cutoff:
                    continue
                out.append((p, st.st_size))
    return out


def measure(ids):
    """只统计不删。返回 [(id, label, bytes, files)]"""
    out = []
    for it in items():
        if it["id"] not in ids:
            continue
        if it["id"] in ("dns", "recycle", "memory"):
            out.append((it["id"], it["label"], 0, 0))
            continue
        if it["id"] == "thumbnail":
            files = []
            for pat in (os.path.join(LOCAL, "Microsoft", "Windows", "Explorer",
                                     "thumbcache_*.db"),
                        os.path.join(LOCAL, "Microsoft", "Windows", "Explorer",
                                     "iconcache_*.db")):
                for p in glob.glob(pat):
                    try:
                        files.append((p, os.path.getsize(p)))
                    except OSError:
                        pass
            out.append((it["id"], it["label"], sum(s for _, s in files), len(files)))
            continue
        older = 7 if it["id"] == "logs" else 0
        pattern = "*.log" if it["id"] == "logs" else None
        files = _files_in(_dirs(it["id"]), older, pattern)
        out.append((it["id"], it["label"], sum(s for _, s in files), len(files)))
    return out


def run(ids, dry=True, progress=None, log=None):
    log = log or (lambda s: None)
    report = {"freed": 0, "files": 0, "memory": None, "steps": [], "errors": []}
    mem0 = W.memory()
    targets = [it for it in items() if it["id"] in ids]
    total = len(targets)
    for i, it in enumerate(targets):
        if progress:
            progress(i, total, it["label"])
        try:
            if it["id"] == "dns":
                if not dry and W.flush_dns():
                    report["steps"].append("已刷新 DNS 缓存")
                continue
            if it["id"] == "recycle":
                size = 0
                for d in ("$Recycle.Bin",):
                    p = os.path.join(os.environ.get("SystemDrive", "C:") + "\\", d)
                    if os.path.isdir(p):
                        size = W.folder_size(p)[0]
                if not dry:
                    W.empty_recycle_bin()
                report["freed"] += size
                report["steps"].append("%s回收站（%s）" % ("预演" if dry else "已清空",
                                                       _h(size)))
                continue
            if it["id"] == "memory":
                if not dry:
                    n = W.empty_working_sets()
                    purged = W.purge_standby()
                    report["steps"].append("已回收 %d 个进程的工作集%s"
                                           % (n, "，并清空待机内存" if purged else ""))
                continue
            if it["id"] == "thumbnail":
                files = []
                for pat in (os.path.join(LOCAL, "Microsoft", "Windows", "Explorer",
                                         "thumbcache_*.db"),
                            os.path.join(LOCAL, "Microsoft", "Windows", "Explorer",
                                         "iconcache_*.db")):
                    for p in glob.glob(pat):
                        try:
                            files.append((p, os.path.getsize(p)))
                        except OSError:
                            pass
            else:
                older = 7 if it["id"] == "logs" else 0
                pattern = "*.log" if it["id"] == "logs" else None
                files = _files_in(_dirs(it["id"]), older, pattern)
            size = 0
            n = 0
            for p, s in files:
                if dry:
                    size += s
                    n += 1
                    continue
                try:
                    os.remove(p)
                    size += s
                    n += 1
                except OSError:
                    pass
            report["freed"] += size
            report["files"] += n
            report["steps"].append("%s%s：%d 个文件，%s"
                                   % ("预演 " if dry else "已清理 ",
                                      it["label"], n, _h(size)))
            log(report["steps"][-1])
        except Exception as e:
            report["errors"].append("%s：%s" % (it["label"], e))
    if not dry:
        mem1 = W.memory()
        report["memory"] = {"before": mem0, "after": mem1}
    return report


def _h(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return "%.1f %s" % (n, u)
        n /= 1024.0
    return "%.1f PB" % n
