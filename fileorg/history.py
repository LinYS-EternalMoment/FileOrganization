"""操作历史中心：撤回 / 替换 / 跳过 / 查找，一次执行里的任意一步都能单独回滚。"""
import json
import os
import shutil
import time

from . import common as C

MAX_ENTRIES = 300


def _path():
    return os.path.join(C.config_dir(), "history.json")


def _load():
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"entries": []}


def _save(data):
    try:
        with open(_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        return True
    except OSError:
        return False


def add(root, journal_path, done=0, skipped=0, failed=0, mode="local"):
    data = _load()
    entry = {"stamp": time.strftime("%Y-%m-%d %H:%M:%S"), "root": root,
             "journal": journal_path, "done": done, "skipped": skipped,
             "failed": failed, "mode": mode, "ignored": []}
    data["entries"].insert(0, entry)
    data["entries"] = data["entries"][:MAX_ENTRIES]
    _save(data)
    return entry


def entries():
    return _load()["entries"]


def mark_ignored(entry_index, op_indices):
    data = _load()
    try:
        e = data["entries"][entry_index]
    except IndexError:
        return False
    e["ignored"] = sorted(set(e.get("ignored", [])) | set(op_indices))
    return _save(data)


def read_journal(journal_path):
    try:
        with open(journal_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"ops": []}


def rows(entry_index):
    """把一批操作摊平成界面用的行。"""
    data = _load()
    if entry_index >= len(data["entries"]):
        return []
    e = data["entries"][entry_index]
    j = read_journal(e["journal"])
    ignored = set(e.get("ignored", []))
    root = e.get("root") or ""
    out = []
    for i, rec in enumerate(j.get("ops", [])):
        kind = rec.get("op")
        if kind in ("move", "rename"):
            src = rec.get("src") or rec.get("path") or ""
            dst = rec.get("dst") or rec.get("new") or ""
            same = os.path.basename(src) == os.path.basename(dst)
            if same:
                try:
                    what = "挪到 %s\\" % os.path.relpath(os.path.dirname(dst), root)
                except ValueError:
                    what = "挪到 %s" % os.path.dirname(dst)
            else:
                what = "%s → %s" % (os.path.basename(src), os.path.basename(dst))
        elif kind == "trash":
            items = rec.get("items", [])
            head = os.path.basename(items[0]["src"]) if items else ""
            what = "清理 %d 个文件（%s 等）" % (len(items), head)
        elif kind == "rewrite":
            what = "改写 %s（%d 处引用）" % (os.path.basename(rec.get("path", "")),
                                          len(rec.get("edits", [])))
        elif kind == "rmdir":
            what = "删除空目录 %s" % os.path.basename(rec.get("path", ""))
        elif kind == "copy":
            what = "复制到 %s" % os.path.basename(rec.get("dst", ""))
        else:
            what = kind or "?"
        out.append({"index": i, "kind": kind, "what": what,
                    "skip": i in ignored, "entry": entry_index})
    return out


def _one(root, rec):
    kind = rec.get("op")
    if kind in ("move", "rename"):
        src = rec.get("src") or rec.get("path")
        dst = rec.get("dst") or rec.get("new")
        if dst and src and os.path.exists(dst) and not os.path.exists(src):
            os.makedirs(os.path.dirname(src), exist_ok=True)
            shutil.move(dst, src)
            return True
    elif kind == "trash":
        ok = False
        for it in rec.get("items", []):
            if os.path.exists(it["dst"]) and not os.path.exists(it["src"]):
                os.makedirs(os.path.dirname(it["src"]), exist_ok=True)
                shutil.move(it["dst"], it["src"])
                ok = True
        return ok
    elif kind == "rewrite":
        if os.path.exists(rec.get("backup", "")):
            shutil.copy2(rec["backup"], rec["path"])
            return True
    elif kind == "rmdir":
        if not os.path.exists(rec.get("path", "")):
            os.makedirs(rec["path"], exist_ok=True)
            return True
    elif kind == "copy":
        dst = rec.get("dst")
        if dst and os.path.exists(dst):
            os.remove(dst)
            return True
    return False


def undo(root, journal_path, indices=None):
    """indices=None 表示整批回滚；否则只回滚选中的步骤（内部仍倒序执行）。"""
    j = read_journal(journal_path)
    ops = j.get("ops", [])
    sel = list(range(len(ops))) if indices is None else [i for i in indices
                                                         if 0 <= i < len(ops)]
    done = 0
    errs = []
    for i in sorted(sel, reverse=True):
        try:
            if _one(root, ops[i]):
                done += 1
        except Exception as e:
            errs.append("第 %d 步：%s" % (i + 1, e))
    pruned = 0
    try:
        from . import apply as AP
        pruned = AP._prune_empty(root)
    except Exception:
        pass
    return {"undone": done, "errors": errs, "pruned": pruned, "total": len(sel)}


def search(keyword):
    """在所有历史里按文件名/路径查找。"""
    kw = (keyword or "").lower()
    out = []
    data = _load()
    for ei, e in enumerate(data["entries"]):
        for r in rows(ei):
            if not kw or kw in r["what"].lower() or kw in e["root"].lower():
                r = dict(r)
                r["time"] = e["stamp"]
                r["root"] = e["root"]
                out.append(r)
    return out
