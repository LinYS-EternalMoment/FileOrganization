"""工具箱自测：在临时目录里造样本，跑完 11 个工具的非破坏性路径。"""
import os
import shutil
import sys
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from fileorg import apply as AP, archive as AR, deepclean as DC, hijack as HJ
from fileorg import history as HIS, shred as SH, uninstall as UN
from fileorg import unlink as UL, winutil as W
from fileorg import common as C, extras as EX, score as SC
from fileorg.planner import Plan

T = os.path.join(os.environ.get("TEMP", "."), "fo_smoke")
FAIL = []


def check(name, ok, extra=""):
    print(("  OK   " if ok else "  FAIL ") + name + ("  " + extra if extra else ""))
    if not ok:
        FAIL.append(name)


def build():
    shutil.rmtree(T, ignore_errors=True)
    os.makedirs(os.path.join(T, "assets"))
    os.makedirs(os.path.join(T, "tools"))
    os.makedirs(os.path.join(T, "scripts"))
    with open(os.path.join(T, "assets", "logo.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 200)
    with open(os.path.join(T, "scripts", "data.csv"), "w", encoding="utf-8") as f:
        f.write("a,b\n1,2\n")
    with open(os.path.join(T, "scripts", "main.py"), "w", encoding="utf-8") as f:
        f.write('import os\nDATA = "data.csv"\nprint(DATA)\n')
    with open(os.path.join(T, "tools", "report.gd"), "w", encoding="utf-8") as f:
        f.write('var icon = "../assets/logo.png"\r\nvar csv = "../scripts/data.csv"\r\n')
    # 压缩包
    with zipfile.ZipFile(os.path.join(T, "pack.zip"), "w") as z:
        z.writestr("a.txt", "hello")
        z.writestr("sub/b.txt", "world")
    # 粉碎样本
    with open(os.path.join(T, "secret.txt"), "wb") as f:
        f.write(os.urandom(200 * 1024))


def test_unlink():
    print("[3] 解除工程链引用")
    text, g = UL.report(T)
    check("报告能输出", "跨目录引用" in text)
    plan = UL.build_plan(T, "inline")
    check("生成内部化方案", len(plan.ops) > 0, "%d 步" % len(plan.ops))
    rep = AP.Executor(T).execute(plan, allow_danger=True)
    check("方案执行无失败", not rep.failed, str(rep.failed[:2]))
    txt = open(os.path.join(T, "tools", "report.gd"), encoding="utf-8").read()
    check("引用改成 ./assets", "./assets/logo.png" in txt, txt.replace("\n", " | ")[:90])
    check("资源被复制过来", os.path.exists(os.path.join(T, "tools", "assets", "logo.png")))
    # 撤回
    hi = HIS.entries()
    check("历史已入档", len(hi) > 0, "%d 条" % len(hi))
    rows = HIS.rows(0)
    check("步骤可列出", len(rows) == len(plan.ops), "%d 行" % len(rows))
    back = HIS.undo(T, hi[0]["journal"])
    check("能撤回", back["undone"] > 0, "%d 步" % back["undone"])
    txt2 = open(os.path.join(T, "tools", "report.gd"), encoding="utf-8").read()
    check("内容已还原", "../assets/logo.png" in txt2)


def test_archive():
    print("[7] 解压缩")
    lst = AR.list_archives(T)
    check("扫到压缩包", len(lst) == 1)
    dest = os.path.join(T, "out")
    rep = AR.extract(lst[0]["path"], dest)
    check("解压 2 个文件", rep["files"] == 2, str(rep["files"]))
    check("内容正确", open(os.path.join(dest, "a.txt")).read() == "hello")


def test_shred():
    print("[2] 文件粉碎")
    p = os.path.join(T, "secret.txt")
    size = os.path.getsize(p)
    rep = SH.shred([p], 2)
    check("文件已消失", not os.path.exists(p))
    check("统计正确", rep["files"] == 1 and rep["bytes"] == size)


def test_clean():
    print("[5] 深度清理（只测预演）")
    rows = DC.measure(["temp_user", "thumbnail", "dns"])
    check("能统计出项目", len(rows) == 3, str([r[0] for r in rows]))
    rep = DC.run(["dns", "memory"], dry=True)
    check("预演不删东西", rep["files"] == 0)


def test_hijack():
    print("[1] 劫持扫描（只读）")
    f = HJ.scan(deep_shortcuts=False)
    check("扫描能返回列表", isinstance(f, list), "%d 个可疑" % len(f))


def test_uninstall():
    print("[4] 卸载残留（只读）")
    items = UN.list_installed()
    check("能列出软件", len(items) > 3, "%d 个" % len(items))
    if items:
        res = UN.leftovers(items[0])
        check("能算残留", "registry" in res and "dirs" in res,
              "%d 注册表 / %d 目录" % (len(res["registry"]), len(res["dirs"])))


def test_memory():
    print("[6] 内存读取")
    m = W.memory()
    check("读到内存", m["total"] > 0, "%d%% 已用" % m["load"])


def test_extras():
    print("[8-11] 重复文件 / 空间 / 重命名 / 垃圾站 / 报告 / 规则")
    d = os.path.join(os.environ.get("TEMP", "."), "fo_smoke_x")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "sub"))
    payload = b"same content " * 100
    for rel in ("a.txt", "b.txt", os.path.join("sub", "c.txt")):
        with open(os.path.join(d, rel), "wb") as f:
            f.write(payload)
    with open(os.path.join(d, "only.txt"), "wb") as f:
        f.write(b"unique")

    groups = EX.find_dups(d)
    check("找到重复组", len(groups) == 1 and len(groups[0]["paths"]) == 3,
          "%d 组" % len(groups))
    rep = EX.trash_paths(d, groups[0]["paths"][1:], "自测")
    check("移入垃圾站", len(rep["items"]) == 2, "%d 个" % len(rep["items"]))
    back = EX.restore_batch(d, rep["stamp"])
    check("能放回原位", back["restored"] == 2 and os.path.exists(os.path.join(d, "b.txt")))

    m = EX.space_map(d)
    check("空间统计", m["count"] == 4 and m["total"] > 0 and m["dirs"],
          "%d 个文件 %s" % (m["count"], C.human_size(m["total"])))

    pairs = EX.rename_plan([os.path.join(d, "only.txt")],
                           {"prefix": "2027_", "number": True, "start": 1, "pad": 2})
    okname = bool(pairs) and os.path.basename(pairs[0]["dst"]).startswith("2027_only_01")
    check("算出新名字", okname, os.path.basename(pairs[0]["dst"]) if pairs else "")
    rn = EX.apply_renames(d, pairs)
    check("真改名并留挡", rn["done"] == 1 and os.path.exists(pairs[0]["dst"]) and rn["journal"])

    p = Plan(d, "local")
    p.before = SC.evaluate([("a.txt", "文档", 10)], ["sub"], junk_count=1)
    p.after = SC.evaluate([("文档/a.txt", "文档", 10)], ["文档"], junk_count=0)
    p.add("move", "自测", src=os.path.join(d, "a.txt"),
          dst=os.path.join(d, "文档", "a.txt"))
    md = EX.report_md(p, {"成功步骤": 1}, "1.0.0")
    check("能生成报告", "整理报告" in md and "整洁度" in md and len(md) > 300,
          "%d 字" % len(md))

    C.apply_rules({"rules": [["小说", "txt epub"], ["图片", "png jpg"]]})
    check("自定义分类规则生效", C.cat_of("x.epub") == "小说" and C.cat_of("y.png") == "图片",
          C.cat_of("x.epub"))
    C.apply_rules(None)
    check("恢复默认规则", C.cat_of("x.epub") == "文档" and C.cat_of("y.png") == "图片",
          C.cat_of("x.epub"))
    shutil.rmtree(d, ignore_errors=True)


def main():
    build()
    test_unlink()
    test_archive()
    test_shred()
    test_clean()
    test_hijack()
    test_uninstall()
    test_memory()
    test_extras()
    shutil.rmtree(T, ignore_errors=True)
    print("\n失败 %d 项" % len(FAIL))
    for f in FAIL:
        print("  ×", f)


if __name__ == "__main__":
    main()
