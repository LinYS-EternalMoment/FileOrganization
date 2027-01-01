"""资源劫持侦测与移除：映像劫持、文件关联劫持、快捷方式劫持、启动项、hosts 篡改。"""
import os
import time

from . import winutil as W

COMMON_EXT = ["txt", "doc", "docx", "xls", "xlsx", "ppt", "pdf", "jpg", "png", "mp4",
              "mp3", "zip", "rar", "exe", "lnk", "bat", "reg", "html", "chm", "iso"]
BAD_TARGET_EXT = (".vbs", ".js", ".jse", ".bat", ".cmd", ".ps1", ".scr", ".hta", ".wsf")
SUSPICIOUS_DIRS = ("\\temp\\", "\\tmp\\", "\\downloads\\", "\\appdata\\local\\temp",
                   "\\windows\\temp", "\\$recycle.bin")
HOSTS_BAD = ["microsoft.com", "windowsupdate.com", "baidu.com", "qq.com", "taobao.com",
             "alipay.com", "icbc.com.cn", "abchina.com", "cmbchina.com", "12306.cn",
             "apple.com", "google.com"]


def _suspicious_path(path):
    if not path:
        return False
    low = path.lower()
    if any(d in low for d in SUSPICIOUS_DIRS):
        return True
    if low.endswith(BAD_TARGET_EXT):
        return True
    exe = path.strip('"').split('"')[0].split(" -")[0].strip()
    return bool(exe) and not os.path.exists(exe)


def _cmd_exe(command):
    if not command:
        return ""
    if command.startswith('"'):
        return command[1:].split('"')[0]
    return command.split(" ")[0]


def scan(progress=None, deep_shortcuts=True):
    out = []
    if progress:
        progress(0, 6, "检查映像劫持…")

    # 1) 映像劫持 IFEO
    for root in (r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options",
                 r"SOFTWARE\WOW6432Node\Microsoft\Windows NT\CurrentVersion\Image File Execution Options"):
        for name in W.reg_keys("HKLM", root):
            sub = root + "\\" + name
            dbg = W.reg_get("HKLM", sub, "Debugger")
            if dbg:
                out.append({"id": "ifeo:" + name, "kind": "映像劫持(IFEO)",
                            "severity": "高", "target": name,
                            "detail": "调试器被指向：%s" % dbg,
                            "fix": {"type": "delkey", "hive": "HKLM", "path": sub}})

    if progress:
        progress(1, 6, "检查文件关联…")
    # 2) 文件关联被改到可疑程序
    for ext in COMMON_EXT:
        key = r"Software\Classes\." + ext
        progid = W.reg_get("HKCU", key)
        if not progid:
            continue
        cmd_key = r"Software\Classes\%s\shell\open\command" % progid
        cmd = W.reg_get("HKCU", cmd_key)
        if not cmd:
            continue
        exe = _cmd_exe(cmd)
        if _suspicious_path(exe):
            out.append({"id": "assoc:" + ext, "kind": "文件关联劫持",
                        "severity": "高", "target": "." + ext,
                        "detail": "被指向 %s" % (exe or cmd)[:160],
                        "fix": {"type": "delkey", "hive": "HKCU", "path": key}})

    if progress:
        progress(2, 6, "检查启动项…")
    # 3) 启动项可疑
    for hive, path in (("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"),
                       ("HKLM", r"Software\Microsoft\Windows\CurrentVersion\Run")):
        for name, value in W.reg_values(hive, path).items():
            if isinstance(value, str) and _suspicious_path(_cmd_exe(value)):
                out.append({"id": "run:%s:%s" % (hive, name), "kind": "启动项可疑",
                            "severity": "中", "target": name,
                            "detail": value[:160],
                            "fix": {"type": "delvalue", "hive": hive, "path": path,
                                    "name": name}})

    if progress:
        progress(3, 6, "检查浏览器主页…")
    # 4) 主页被改
    page = W.reg_get("HKCU", r"Software\Microsoft\Internet Explorer\Main", "Start Page")
    if page and page.lower() not in ("about:blank", "https://www.bing.com/",
                                    "http://www.bing.com/", "about:newtab"):
        out.append({"id": "home:ie", "kind": "浏览器主页被改",
                    "severity": "低", "target": "IE 起始页", "detail": page,
                    "fix": {"type": "delvalue", "hive": "HKCU",
                            "path": r"Software\Microsoft\Internet Explorer\Main",
                            "name": "Start Page"}})

    if progress:
        progress(4, 6, "检查快捷方式…")
    # 5) 快捷方式劫持
    if deep_shortcuts:
        targets = [W.desktop_dir(), W.start_menu_dir()]
        seen = 0
        for base in targets:
            if not base or not os.path.isdir(base) or seen >= 40:
                continue
            for dirpath, dirnames, filenames in os.walk(base):
                for f in filenames:
                    if not f.lower().endswith(".lnk") or seen >= 40:
                        continue
                    seen += 1
                    lnk = os.path.join(dirpath, f)
                    tgt, args = W.read_shortcut(lnk)
                    if not tgt:
                        continue
                    bad = _suspicious_path(tgt) or ("http://" in (args or "")
                                                   and "chrome" not in tgt.lower()
                                                   and "edge" not in tgt.lower()
                                                   and "firefox" not in tgt.lower())
                    if bad:
                        out.append({"id": "lnk:" + lnk, "kind": "快捷方式劫持",
                                    "severity": "高", "target": f,
                                    "detail": "指向 %s %s" % (tgt, (args or "")[:80]),
                                    "fix": {"type": "lnk", "path": lnk}})

    if progress:
        progress(5, 6, "检查 hosts…")
    # 6) hosts 篡改
    hosts = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                         "System32", "drivers", "etc", "hosts")
    try:
        with open(hosts, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                low = s.lower()
                if any(d in low for d in HOSTS_BAD) and ("127.0.0.1" in low or
                                                        "0.0.0.0" in low):
                    out.append({"id": "hosts:" + s[:60], "kind": "hosts 被篡改",
                                "severity": "中", "target": "hosts 文件",
                                "detail": s[:160],
                                "fix": {"type": "hosts", "line": s, "path": hosts}})
    except OSError:
        pass

    if progress:
        progress(6, 6, "扫描完成")
    return out


def remove(findings, backup_dir=None, progress=None):
    """移除选中的劫持项，注册表先导出备份。"""
    backup_dir = backup_dir or os.path.join(os.environ.get("LOCALAPPDATA",
                                                           os.path.expanduser("~")),
                                            "FileOrganization", "registry_backup",
                                            time.strftime("%Y%m%d-%H%M%S"))
    done, errors, backed = 0, [], 0
    for i, f in enumerate(findings):
        if progress:
            progress(i, len(findings), f.get("kind", ""))
        fix = f.get("fix") or {}
        try:
            if fix.get("type") in ("delkey", "delvalue"):
                if f.get("severity") == "高" and fix.get("hive") == "HKLM" and not W.is_admin():
                    errors.append("%s：需要管理员权限" % f["kind"])
                    continue
                if fix["type"] == "delkey":
                    ok, b = W.reg_delete_key(fix["hive"], fix["path"], backup_dir)
                else:
                    ok, b = W.reg_delete_value(fix["hive"], fix["path"], fix["name"],
                                               backup_dir)
                backed += 1 if b else 0
                if not ok:
                    errors.append("%s：注册表删除失败（可能被占用/需管理员）" % f["kind"])
                    continue
            elif fix.get("type") == "lnk":
                os.remove(fix["path"])
            elif fix.get("type") == "hosts":
                path = fix["path"]
                with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                    lines = fh.readlines()
                with open(path + ".fo.bak", "w", encoding="utf-8") as fh:
                    fh.writelines(lines)
                with open(path, "w", encoding="utf-8") as fh:
                    for line in lines:
                        if line.strip() != fix["line"]:
                            fh.write(line)
            done += 1
        except Exception as e:
            errors.append("%s：%s" % (f.get("kind"), e))
    return {"done": done, "errors": errors, "backup": backup_dir if backed else ""}
