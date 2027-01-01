"""整洁度评分：把"整齐"量化成 0-100，用同一把尺子比较整理前后。"""
import math
import os

WEIGHTS = {"purity": 35, "naming": 20, "scatter": 20, "junk": 15, "depth": 5, "dup": 5}


def _entropy(weights):
    total = sum(weights)
    if total <= 0:
        return 0.0
    h = 0.0
    for w in weights:
        if w <= 0:
            continue
        p = w / total
        h -= p * math.log(p, 2)
    k = max(2, len(weights))
    return h / math.log(k, 2)


def purity(files):
    """每个目录里文件类别的纯度，按文件数加权。"""
    buckets = {}
    for rel, cat, size in files:
        d = os.path.dirname(rel)
        buckets.setdefault(d, {}).setdefault(cat, 0)
        buckets[d][cat] += 1
    num = 0.0
    den = 0.0
    for d, cats in buckets.items():
        n = sum(cats.values())
        if n < 2:
            continue
        p = 1.0 - _entropy(list(cats.values()))
        num += p * n
        den += n
    return num / den if den else 1.0


def naming(dirs):
    from .common import is_bad_dir_name
    if not dirs:
        return 1.0
    bad = sum(1 for d in dirs if is_bad_dir_name(os.path.basename(d)))
    return 1.0 - bad / float(len(dirs))


def scatter(files):
    root_files = sum(1 for rel, cat, s in files if os.sep not in rel)
    return min(1.0, root_files / 30.0)


def junk_ratio(files, junk_count):
    if not files:
        return 0.0
    return min(1.0, junk_count / float(len(files) + junk_count))


def depth_quality(dirs):
    if not dirs:
        return 1.0
    good = sum(1 for d in dirs if 1 <= d.count(os.sep) + 1 <= 3)
    return good / float(len(dirs))


def dup_ratio(dup_count, files):
    if not files:
        return 0.0
    return min(1.0, dup_count / float(len(files)))


def evaluate(files, dirs, junk_count=0, dup_count=0):
    parts = {
        "purity": purity(files),
        "naming": naming(dirs),
        "scatter": 1.0 - scatter(files),
        "junk": 1.0 - junk_ratio(files, junk_count),
        "depth": depth_quality(dirs),
        "dup": 1.0 - dup_ratio(dup_count, files),
    }
    total = sum(parts[k] * WEIGHTS[k] for k in WEIGHTS)
    return {"total": round(total, 1),
            "parts": {k: round(parts[k] * 100, 1) for k in WEIGHTS},
            "weights": WEIGHTS}


GRADE = [(90, "很整齐"), (75, "基本整齐"), (60, "有点乱"), (40, "比较乱"), (0, "很乱")]


def grade(total):
    for t, name in GRADE:
        if total >= t:
            return name
    return "很乱"


def report(before, after):
    lines = ["整洁度 %0.1f → %0.1f（%s → %s，%+.1f）"
             % (before["total"], after["total"], grade(before["total"]),
                grade(after["total"]), after["total"] - before["total"])]
    for k in WEIGHTS:
        lines.append("  %-8s %5.1f → %5.1f   权重 %d"
                     % (k, before["parts"][k], after["parts"][k], WEIGHTS[k]))
    return "\n".join(lines)
