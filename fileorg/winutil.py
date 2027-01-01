"""Windows 底层小工具：注册表、快捷方式、内存、权限、进程。"""
import ctypes
import glob
import os
import shutil
import subprocess
import winreg

APP_DIR_NAME = "FileOrganization"
HK = {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER,
      "HKCR": winreg.HKEY_CLASSES_ROOT, "HKU": winreg.HKEY_USERS}


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def run(args, timeout=120, cwd=None):
    """跑一个命令，返回 (code, 输出文本)。"""
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, cwd=cwd,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        out = p.stdout.decode("mbcs", "ignore") + p.stderr.decode("mbcs", "ignore")
        return p.returncode, out
    except Exception as e:
        return -1, str(e)


def powershell(script, timeout=120):
    return run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout)


# ---------------- 注册表 ----------------
def reg_get(hive, path, name=None, view=0):
    try:
        with winreg.OpenKey(HK[hive], path, 0, winreg.KEY_READ | view) as k:
            if name is None:
                return winreg.QueryValueEx(k, "")[0]
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def reg_set(hive, path, name, value, kind=winreg.REG_SZ):
    with winreg.CreateKeyEx(HK[hive], path, 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def reg_keys(hive, path):
    out = []
    try:
        with winreg.OpenKey(HK[hive], path, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def reg_values(hive, path):
    out = {}
    try:
        with winreg.OpenKey(HK[hive], path, 0, winreg.KEY_READ) as k:
            i = 0
            while True:
                try:
                    n, v, t = winreg.EnumValue(k, i)
                    out[n] = v
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def reg_export(hive, path, filepath):
    """导出注册表分支做备份。"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    code, out = run(["reg", "export", "%s\\%s" % (hive, path), filepath, "/y"])
    return code == 0


def reg_delete_key(hive, path, backup_dir=None):
    backed = False
    if backup_dir:
        name = path.replace("\\", "_").strip("_")[:80] + ".reg"
        backed = reg_export(hive, path, os.path.join(backup_dir, name))
    try:
        delete_tree(hive, path)
        return True, backed
    except OSError as e:
        return False, backed


def _subkeys(hive, path):
    return [p for p in reg_keys(hive, path)]


def delete_tree(hive, path):
    """递归删除注册表树（先删子树）。"""
    for sub in _subkeys(hive, path):
        delete_tree(hive, path + "\\" + sub)
    winreg.DeleteKey(HK[hive], path)


def reg_delete_value(hive, path, name, backup_dir=None):
    backed = False
    if backup_dir:
        name_f = path.replace("\\", "_")[:70] + ".reg"
        backed = reg_export(hive, path, os.path.join(backup_dir, name_f))
    try:
        with winreg.OpenKey(HK[hive], path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
        return True, backed
    except OSError:
        return False, backed


# ---------------- 快捷方式 ----------------
def create_shortcut(lnk_path, target, args="", workdir=None, icon=None, desc=""):
    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
        "$s.TargetPath='%s';$s.Arguments='%s';$s.WorkingDirectory='%s';"
        "$s.IconLocation='%s';$s.Description='%s';$s.Save()"
        % (lnk_path.replace("'", "''"), target.replace("'", "''"),
           args.replace("'", "''"), (workdir or os.path.dirname(target)).replace("'", "''"),
           (icon or target).replace("'", "''"), desc.replace("'", "''")))
    code, out = powershell(script)
    return code == 0, out


def read_shortcut(lnk_path):
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
              "Write-Output ($s.TargetPath + '|' + $s.Arguments)"
              % lnk_path.replace("'", "''"))
    code, out = powershell(script)
    if code != 0 or "|" not in out:
        return None, None
    t, a = out.strip().split("|", 1)
    return t, a


def start_menu_dir():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                        "Start Menu", "Programs")


def desktop_dir():
    p = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
    if os.path.isdir(p):
        return p
    return os.path.join(os.environ.get("OneDrive", ""), "Desktop")


# ---------------- 文件 ----------------
def folder_size(path, limit=400000):
    total = 0
    n = 0
    for dirpath, dirnames, filenames in os.walk(path):
        for f in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
                n += 1
            except OSError:
                pass
        if n > limit:
            break
    return total, n


def delete_force(path):
    """强删：先清只读属性，再删目录/文件。"""
    if not os.path.exists(path):
        return True, "不存在"
    try:
        if os.path.isdir(path):
            for dirpath, dirnames, filenames in os.walk(path):
                for name in filenames:
                    p = os.path.join(dirpath, name)
                    try:
                        os.chmod(p, 0o777)
                    except OSError:
                        pass
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.chmod(path, 0o777)
            os.remove(path)
        return (not os.path.exists(path)), ""
    except Exception as e:
        return False, str(e)


def is_reparse(path):
    try:
        return bool(os.path.islink(path)) or bool(
            os.stat(path, follow_symlinks=False).st_file_attributes & 0x400)
    except OSError:
        return False


def find_local_appdata(*parts):
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), *parts)


def find_roaming(*parts):
    return os.path.join(os.environ.get("APPDATA", ""), *parts)


# ---------------- 内存 ----------------
class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def memory():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return {"total": m.ullTotalPhys, "free": m.ullAvailPhys, "load": m.dwMemoryLoad}


def empty_working_sets(skip_self=True):
    """把各进程的工作集腾出来（不动别人数据，只是让系统回收内存页）。"""
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_QUERY_INFORMATION = 0x0400
    count = 0
    own = os.getpid()
    try:
        arr = (ctypes.c_ulong * 4096)()
        need = ctypes.c_ulong(0)
        ctypes.windll.psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr),
                                          ctypes.byref(need))
        n = need.value // ctypes.sizeof(ctypes.c_ulong)
        for i in range(n):
            pid = arr[i]
            if not pid or (skip_self and pid == own):
                continue
            h = ctypes.windll.kernel32.OpenProcess(
                PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, pid)
            if h:
                try:
                    if ctypes.windll.psapi.EmptyWorkingSet(h):
                        count += 1
                finally:
                    ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        pass
    return count


def purge_standby():
    """清空 standby 内存列表（需管理员）。返回 True 表示成功。"""
    SystemMemoryListInformation = 0x50
    MemoryPurgeStandbyList = 4
    try:
        val = ctypes.c_int(MemoryPurgeStandbyList)
        size = ctypes.c_ulong(ctypes.sizeof(val))
        status = ctypes.windll.ntdll.NtSetSystemInformation(
            SystemMemoryListInformation, ctypes.byref(val), size)
        return status == 0
    except Exception:
        return False


def flush_dns():
    return run(["ipconfig", "/flushdns"])[0] == 0


def empty_recycle_bin():
    try:
        flags = 0x1 | 0x2 | 0x4          # 不弹确认、不显示进度、不显示提示
        return ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags) == 0
    except Exception:
        return False


def kill_process(names):
    killed = []
    for n in names:
        code, _ = run(["taskkill", "/F", "/IM", n])
        if code == 0:
            killed.append(n)
    return killed


def which_7z():
    for p in (r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if os.path.exists(p):
            return p
    return shutil.which("7z")


def glob_dirs(*patterns):
    out = []
    for p in patterns:
        out.extend(glob.glob(p))
    return [d for d in out if os.path.isdir(d)]
