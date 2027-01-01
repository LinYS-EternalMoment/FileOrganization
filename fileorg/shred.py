"""文件粉碎：多遍覆写后再删除，不留在回收站里。"""
import os
import random

BLOCK = 1024 * 512


def _overwrite(path, passes, progress=None):
    try:
        size = os.path.getsize(path)
    except OSError:
        return False
    try:
        with open(path, "r+b") as f:
            for i in range(passes):
                f.seek(0)
                left = size
                while left > 0:
                    n = min(BLOCK, left)
                    f.write(os.urandom(n) if i % 2 == 0 else b"\x00" * n)
                    left -= n
                f.flush()
                os.fsync(f.fileno())
            f.seek(0)
            f.truncate(0)
        return True
    except OSError:
        return False


def shred(paths, passes=3, progress=None):
    """返回 {'files': n, 'bytes': n, 'failed': [(path, why)]}"""
    done = 0
    freed = 0
    failed = []
    flat = []
    for p in paths:
        if os.path.isdir(p) and not os.path.islink(p):
            for dirpath, dirnames, filenames in os.walk(p):
                for name in filenames:
                    flat.append(os.path.join(dirpath, name))
            flat.append(p)
        elif os.path.exists(p):
            flat.append(p)
    for i, p in enumerate(flat):
        if progress:
            progress(i, len(flat), os.path.basename(p))
        if os.path.isdir(p):
            try:
                os.rmdir(p)
            except OSError:
                pass
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        if _overwrite(p, passes):
            try:
                os.chmod(p, 0o777)
            except OSError:
                pass
            try:
                # 改个随机名再删，减少按名字恢复的可能
                tmp = os.path.join(os.path.dirname(p), "%08x.tmp" % random.getrandbits(32))
                os.rename(p, tmp)
                os.remove(tmp)
                done += 1
                freed += size
            except OSError as e:
                failed.append((p, str(e)))
        else:
            failed.append((p, "覆写失败（可能被占用）"))
    return {"files": done, "bytes": freed, "failed": failed}
