"""强制删除软件与注册表残余：先列出"要删什么"，再动手。"""
import os
import re

from . import winutil as W

UNINSTALL_ROOTS = [
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
]
SOFTWARE_ROOTS = [("HKLM", r"SOFTWARE"), ("HKLM", r"SOFTWARE\WOW6432Node"),
                  ("HKCU", r"Software")]
SERVICES = r"SYSTEM\CurrentControlSet\Services"
DATA_DIRS = [
    lambda n: os.path.join(os.environ.get("APPDATA", ""), n),
    lambda n: os.path.join(os.environ.get("LOCALAPPDATA", ""), n),
    lambda n: os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", n),
    lambda n: os.path.join(os.environ.get("PROGRAMDATA", ""), n),
    lambda n: os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), n),
    lambda n: os.path.join(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), n),
]


def list_installed():
    out = []
    for hive, path in UNINSTALL_ROOTS:
        for name in W.reg_keys(hive, path):
            sub = path + "\\" + name
            disp = W.reg_get(hive, sub, "DisplayName")
            if not disp:
                continue
            out.append({
                "name": str(disp).strip(),
                "version": str(W.reg_get(hive, sub, "DisplayVersion") or ""),
                "publisher": str(W.reg_get(hive, sub, "Publisher") or ""),
                "location": str(W.reg_get(hive, sub, "InstallLocation") or ""),
                "uninstall": str(W.reg_get(hive, sub, "UninstallString") or ""),
                "size": W.reg_get(hive, sub, "EstimatedSize") or 0,
                "hive": hive, "key": sub})
    out.sort(key=lambda x: x["name"].lower())
    return out


def _match(name, kw):
    return kw and kw.lower() in name.lower()


def leftovers(entry, keywords=None):
    """给出这个名字在注册表/磁盘/服务/计划任务里留下的东西。"""
    kw = [entry["name"].lower()]
    for k in (keywords or []):
        if k and k.lower() not in kw:
            kw.append(k.lower())
    short = re.sub(r"(?i)\b(setup|installer|安装程序|版本|\d+(\.\d+)*)\b", " ",
                   entry["name"]).strip()
    if short and short.lower() not in kw:
        kw.append(short.lower())

    reg = []
    for name in list(kw):
        for hive, root in SOFTWARE_ROOTS:
            for sub in W.reg_keys(hive, root):
                if name == sub.lower() or name in sub.lower():
                    reg.append({"hive": hive, "path": root + "\\" + sub,
                                "label": root + "\\" + sub})
    # 卸载项本身
    reg.append({"hive": entry["hive"], "path": entry["key"], "label": "卸载登记项"})

    dirs = []
    loc = entry.get("location", "").strip('"')
    if loc and os.path.isdir(loc):
        dirs.append(loc)
    for name in kw[:2]:
        for make in DATA_DIRS:
            p = make(entry["name"].strip())
            if os.path.isdir(p) and p not in dirs:
                dirs.append(p)
            p2 = make(name)
            if os.path.isdir(p2) and p2 not in dirs:
                dirs.append(p2)

    procs = []
    for d in dirs:
        try:
            for f in os.listdir(d):
                if f.lower().endswith(".exe") and "unins" not in f.lower():
                    procs.append(f)
        except OSError:
            pass

    tasks, services = [], []
    _, out = W.run(["schtasks", "/Query", "/FO", "CSV", "/NH"], timeout=90)
    for line in out.splitlines():
        cells = [c.strip('"') for c in line.split('","')]
        if cells and any(k in cells[0].lower() for k in kw):
            tasks.append(cells[0])
    for name in W.reg_keys("HKLM", SERVICES):
        sub = SERVICES + "\\" + name
        img = str(W.reg_get("HKLM", sub, "ImagePath") or "")
        disp = str(W.reg_get("HKLM", sub, "DisplayName") or name)
        if any(k in img.lower() or k in disp.lower() for k in kw):
            services.append({"name": name, "image": img, "display": disp})

    return {"keywords": kw, "registry": reg, "dirs": dirs, "processes": procs,
            "tasks": tasks, "services": services}


def sizes(res):
    out = {}
    for d in res["dirs"]:
        out[d] = W.folder_size(d)[0]
    return out


def remove(res, progress=None, backup_root=None):
    """真删：结束进程 → 删目录 → 导出并删注册表 → 删计划任务/服务。"""
    kb = sc = tasks = regs = 0
    errors = []
    freed = 0
    steps = []
    for i, p in enumerate(res["processes"]):
        if progress:
            progress(i, 6, "结束进程 %s" % p)
        for x in W.kill_process([p]):
            steps.append("结束进程 %s" % x)
    total = len(res["dirs"])
    for i, d in enumerate(res["dirs"]):
        if progress:
            progress(i, total, "删除 %s" % d)
        size = W.folder_size(d)[0]
        ok, why = W.delete_force(d)
        if ok:
            kb += 1
            freed += size
            steps.append("删除目录 %s（%s）" % (d, W.human(size) if hasattr(W, "human") else size))
        else:
            errors.append("删除失败 %s：%s" % (d, why))
    for r in res["registry"]:
        ok, backed = W.reg_delete_key(r["hive"], r["path"], backup_root)
        if ok:
            regs += 1
            steps.append("删除注册表 %s\\%s" % (r["hive"], r["path"]))
        else:
            errors.append("注册表删除失败（需管理员或正在使用）：%s" % r["path"])
    for t in res["tasks"]:
        code, _ = W.run(["schtasks", "/Delete", "/TN", t, "/F"])
        if code == 0:
            tasks += 1
            steps.append("删除计划任务 %s" % t)
    for s in res["services"]:
        code, _ = W.run(["sc", "delete", s["name"]])
        if code == 0:
            sc += 1
            steps.append("删除服务 %s" % s["name"])
    return {"dirs": kb, "registry": regs, "tasks": tasks, "services": sc,
            "freed": freed, "errors": errors, "steps": steps}
