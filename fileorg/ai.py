"""AI 中枢：用任意 OpenAI 兼容接口充当"大脑"，产出同样格式的计划，
再交给同一个安全执行器落地——所以 AI 再离谱也动不了工程文件。"""
import json
import os
import urllib.error
import urllib.request
from collections import Counter

from . import common as C
from . import score as S
from .planner import Plan, _simulate, _free_dst, _has_clash, topic_of

SYSTEM = ("你是一个文件整理规划器。只输出 JSON，不要解释。"
          "你可以移动、重命名、清理文件，但绝不能拆分软件工程目录。")

PROMPT = """这是一台电脑上的目录结构，请给出整理方案。

%(tree)s

要求：
1. 按用途归类，中文目录名（图片/文档/视频/音频/安装包/压缩包/代码/表格/演示/其他，可自定义更具体的子目录名）。
2. 属于同一个软件工程、被其他文件引用的文件，不要单独移动。
3. 名字毫无意义的目录（新建文件夹、temp、123 等）请按内容重命名。
4. 临时文件、0 字节文件、明显重复的可以先不处理（由程序自己判断）。
5. 路径一律用相对根目录的写法，不要写盘符。

输出格式（严格 JSON）：
{"moves":[{"src":"a/b.txt","dst":"文档/b.txt","why":"说明"}],
 "renames":[{"path":"新建文件夹","new_name":"2024发票","why":"说明"}],
 "trash":["x.tmp"],
 "summary":"一句话总结"}
"""


def _tree_text(res, graph, limit_dirs=120, limit_files=60):
    lines = ["根目录：%s（%d 个文件，%s）"
             % (os.path.basename(res.root), len(res.items), C.human_size(res.total_size))]
    if res.projects:
        lines.append("工程目录（严禁拆开）：" + "、".join(
            os.path.relpath(p, res.root) for p in res.projects[:10]))
    st = graph.stats()
    lines.append("已检测到 %d 组文件互相引用（共 %d 条引用）" % (st["clusters"], st["refs"]))
    root_files = [it for it in res.items if it.depth == 0]
    lines.append("根目录散落文件 %d 个：" % len(root_files))
    for it in root_files[:limit_files]:
        lines.append("  %s (%s)" % (it.name, C.human_size(it.size)))
    df = res.dir_files()
    lines.append("目录（深度≤3）：")
    shown = 0
    for d in res.dirs:
        if shown >= limit_dirs:
            lines.append("  ……还有 %d 个目录" % (len(res.dirs) - shown))
            break
        if d.count(os.sep) + 1 > 3:
            continue
        items = [it for it in res.items if os.path.dirname(it.rel) == d]
        if not items:
            continue
        cc = Counter(it.cat for it in items)
        sample = "、".join(it.name for it in items[:4])
        lines.append("  %s/  %d 个文件 [%s] 例：%s"
                     % (d, len(items),
                        " ".join("%s%d" % (k, v) for k, v in cc.most_common(4)), sample))
        shown += 1
    return "\n".join(lines)


def ask(cfg, system, user, timeout=180):
    ai = cfg.get("ai", {})
    key = (ai.get("api_key") or "").strip()
    base = (ai.get("base_url") or "").strip().rstrip("/")
    model = (ai.get("model") or "").strip()
    if not key or not base or not model:
        raise RuntimeError("还没配置 AI：需要 API 网址、密钥和模型名")
    url = base + "/chat/completions"
    body = json.dumps({
        "model": model,
        "temperature": 0.2,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer " + key,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:300]
        raise RuntimeError("AI 接口返回 %s：%s" % (e.code, msg))
    except Exception as e:
        raise RuntimeError("连不上 AI 接口：%s" % e)
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("AI 返回格式不对：%s" % str(data)[:200])


def _json_of(text):
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("```")[1] if "```" in t[3:] else t[3:]
        if t.lower().startswith("json"):
            t = t[4:]
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        raise RuntimeError("AI 没有给出 JSON")
    return json.loads(t[i:j + 1])


def make_plan(res, graph, cfg, opt=None):
    opt = opt or {}
    user = PROMPT % {"tree": _tree_text(res, graph)}
    raw = ask(cfg, SYSTEM, user)
    data = _json_of(raw)
    plan = Plan(res.root, "ai")
    plan.before = S.evaluate([(it.rel, it.cat, it.size) for it in res.items], res.dirs,
                             junk_count=len(res.junk))
    by_rel = res.by_rel()
    linked = graph.linked()
    junk_nc = {os.path.normcase(it.path) for it in res.junk}

    def safe_rel(p):
        p = (p or "").strip().replace("/", os.sep).replace("\\", os.sep)
        p = p.lstrip(os.sep)
        abs_p = os.path.normpath(os.path.join(res.root, p))
        if not C.is_within(res.root, abs_p) or abs_p == res.root:
            return None
        return abs_p

    n_moves = n_skip = 0
    for mv in data.get("moves", [])[:2000]:
        src = safe_rel(mv.get("src"))
        dst = safe_rel(mv.get("dst"))
        if not src or not dst:
            n_skip += 1
            continue
        it = by_rel.get(os.path.relpath(src, res.root))
        if not it:
            n_skip += 1
            continue
        if it.protected:
            plan.notes.append("AI 想动工程文件 %s，已拒绝" % it.rel)
            n_skip += 1
            continue
        if os.path.normcase(it.path) in junk_nc:
            n_skip += 1
            continue
        if os.path.splitext(dst)[1] == "":
            dst = dst + os.path.splitext(it.name)[1]
        if os.path.normcase(os.path.dirname(dst)) == os.path.normcase(it.parent):
            continue
        dst = _free_dst(plan, dst)
        danger = bool(graph.referrers_of(it.path))
        plan.add("move", mv.get("why") or "AI 归类", danger=danger, src=it.path, dst=dst)
        n_moves += 1

    moved_roots = []
    for rn in data.get("renames", [])[:200]:
        p = safe_rel(rn.get("path"))
        name = C.safe_name(rn.get("new_name") or "", "")
        if not p or not name or not os.path.isdir(p):
            n_skip += 1
            continue
        if any(C.is_within(pj, p) for pj in res.projects):
            plan.notes.append("AI 想改工程目录名，已拒绝：%s" % os.path.basename(p))
            continue
        new_abs = _free_dst(plan, os.path.join(os.path.dirname(p), name))
        plan.add("rename", rn.get("why") or "AI 重命名", danger=True, path=p, new=new_abs)
        moved_roots.append((p, new_abs))

    trash = []
    for t in data.get("trash", [])[:500]:
        p = safe_rel(t)
        if p and os.path.normcase(p) in junk_nc:
            trash.append(p)
    if trash:
        plan.add("trash", "AI 判定为垃圾", danger=True, paths=trash)

    # AI 动过的目录/文件，若被别处引用，照样补上路径改写
    from . import deps as D
    moves = plan.moves() + moved_roots
    if moves:
        edits = D.rewrite_edits(graph, moves, res.root)
        for src, eds in edits.items():
            from .planner import _sim_path
            final = _sim_path(src, plan.ops, res.root)
            plan.add("rewrite", "AI 整理了被引用的文件，同步改写路径", danger=True,
                     path=final, edits=[{"start": s, "end": e, "new": n}
                                        for s, e, n in sorted(eds)])
    for e in res.empties:
        plan.add("rmdir", "空目录", danger=True, path=e)
    files_after, dirs_after, _ = _simulate(plan, res)
    plan.after = S.evaluate(files_after, dirs_after, junk_count=0)
    plan.stats = {"files": len(res.items), "moved": n_moves, "skipped": n_skip,
                  "ai_summary": data.get("summary", "")}
    if data.get("summary"):
        plan.notes.append("AI 说：" + str(data["summary"])[:200])
    return plan
