"""常驻小助手：按时间自动清理/整理，或在文件被创建/修改/删除后触发整理。"""
import json
import os
import time

from . import common as C
from . import deepclean as DC

CONFIG = os.path.join(C.config_dir(), "agent.json")
LOG = os.path.join(C.config_dir(), "agent.log")
POLL = 20          # 秒
QUIET = 300        # 触发后等这么久再整理，避免下到一半就搬

DEFAULT = {
    "clean": {"on": False, "minutes": 0, "items": ["temp_user", "temp_win", "recycle",
                                                   "dns", "thumbnail", "wer", "memory"]},
    "tidy": {"on": False, "minutes": 0, "triggers": [], "roots": [], "mode": "local",
             "danger": False},
}


def load():
    try:
        with open(CONFIG, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    out = {"clean": dict(DEFAULT["clean"]), "tidy": dict(DEFAULT["tidy"])}
    for k in out:
        out[k].update(cfg.get(k, {}))
    return out


def save(cfg):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    return CONFIG


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


def clean_now(items=None):
    cfg = load()["clean"]
    rep = DC.run(items or cfg["items"], dry=False)
    log("自动清理：%d 个文件，释放 %s" % (rep["files"], DC._h(rep["freed"])))
    return rep


def tidy_now(roots=None, mode=None, danger=None):
    from .core import Hub
    cfg = load()["tidy"]
    roots = roots or cfg["roots"]
    cap = int(C.load_config().get("safe", {}).get("auto_max_moves", 300))
    out = []
    for r in roots:
        if not os.path.isdir(r):
            log("跳过不存在的目录 %s" % r)
            continue
        try:
            hub = Hub(r)
            if not hub.res:
                hub.scan()
            if len(hub.make_plan(mode or cfg.get("mode", "local")).ops) > cap:
                log("自动整理跳过 %s：待做步骤超过 %d 步，留给人工看" % (r, cap))
                continue
            res = hub.tidy(mode or cfg.get("mode", "local"),
                           allow_danger=danger if danger is not None else cfg.get("danger", False))
            out.append((r, res))
            log("自动整理 %s：%s" % (r, res["plan"].summary().splitlines()[0]))
        except Exception as e:
            log("自动整理失败 %s：%s" % (r, e))
    return out


def _snap(root):
    snap = {}
    for dp, dns, fns in os.walk(root):
        base = os.path.basename(dp).lower()
        if base in (C.WORK_DIR.lower(), C.TRASH_DIR.lower()):
            dns[:] = []
            continue
        for f in fns:
            p = os.path.join(dp, f)
            try:
                st = os.stat(p)
                snap[p] = (st.st_size, int(st.st_mtime))
            except OSError:
                pass
    return snap


def _diff(old, new):
    created = [p for p in new if p not in old]
    deleted = [p for p in old if p not in new]
    changed = [p for p in new if p in old and new[p] != old[p]]
    return created, changed, deleted


def run_agent():
    """常驻循环；被 setup 装成开机启动项后由系统拉起。"""
    cfg = load()
    clean_next = time.time() + (cfg["clean"]["minutes"] * 60 if cfg["clean"]["on"] and
                                cfg["clean"]["minutes"] else 1e12)
    tidy_next = time.time() + (cfg["tidy"]["minutes"] * 60 if cfg["tidy"]["on"] and
                               cfg["tidy"]["minutes"] else 1e12)
    roots = cfg["tidy"]["roots"]
    snaps = {r: _snap(r) for r in roots if os.path.isdir(r)}
    pending = 0
    log("常驻助手启动：清理=%s，定时整理=%s，条件触发=%s"
        % (cfg["clean"]["on"], cfg["tidy"]["minutes"], cfg["tidy"]["triggers"]))
    while True:
        now = time.time()
        if now >= clean_next:
            try:
                clean_now()
            except Exception as e:
                log("清理出错：%s" % e)
            clean_next = now + max(5, cfg["clean"]["minutes"]) * 60
        if now >= tidy_next:
            try:
                tidy_now()
            except Exception as e:
                log("整理出错：%s" % e)
            tidy_next = now + max(5, cfg["tidy"]["minutes"]) * 60
        if cfg["tidy"]["on"] and cfg["tidy"]["triggers"]:
            for r in list(snaps):
                new = _snap(r)
                created, changed, deleted = _diff(snaps[r], new)
                snaps[r] = new
                hit = ((created and "create" in cfg["tidy"]["triggers"]) or
                       (changed and "modify" in cfg["tidy"]["triggers"]) or
                       (deleted and "delete" in cfg["tidy"]["triggers"]))
                if hit:
                    log("触发整理 %s（新增 %d / 改动 %d / 删除 %d）"
                        % (r, len(created), len(changed), len(deleted)))
                    pending = now + QUIET
        if pending and now >= pending:
            tidy_now()
            pending = 0
        time.sleep(POLL)
