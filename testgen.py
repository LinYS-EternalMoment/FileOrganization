"""造一个"很乱"的测试目录，用来验收整理算法。用法：python testgen.py <目录>"""
import os
import sys
import time
import zipfile

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\x00" * 80
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 120
PDF = b"%PDF-1.4\n" + b"%" * 60


def w(path, data=b"x", uniq=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = data if isinstance(data, bytes) else data.encode("utf-8")
    if uniq and body.startswith((b"\x89PNG", b"\xff\xd8\xff", b"%PDF", b"PK\x03\x04",
                                 b"\x00\x00\x00\x18ftyp", b"MZ")):
        body = body + b"\x00#" + os.path.basename(path).encode("utf-8")
    with open(path, "wb") as f:
        f.write(body)


def gen(root):
    r = root
    # 根目录散落
    w(os.path.join(r, "IMG_2034.JPG"), JPG)
    w(os.path.join(r, "IMG_2035.JPG"), JPG)
    w(os.path.join(r, "截图 2024-05-01 154121.png"), PNG)
    w(os.path.join(r, "2024春季学期工作计划 副本.docx"),
      b"PK\x03\x04" + b"doc data" * 20)
    w(os.path.join(r, "发票 2023-11.pdf"), PDF)
    w(os.path.join(r, "发票 2023-11 复印件.pdf"), PDF)
    w(os.path.join(r, "作业清单.xlsx"), b"PK\x03\x04" + b"a" * 40)
    w(os.path.join(r, "空文件.txt"), b"")
    w(os.path.join(r, "~$计划.docx"), b"\x00\x00tmp")
    w(os.path.join(r, "download.crdownload"), b"partial")
    w(os.path.join(r, "假的图片.jpg"), PNG)          # 内容其实是 png
    w(os.path.join(r, "readme.txt"), "临时记录：先放这\n")

    # 无意义目录名
    d1 = os.path.join(r, "新建文件夹")
    for i in range(4):
        w(os.path.join(d1, "春游照片%d.png" % i), PNG)
    d2 = os.path.join(r, "123")
    for name in ("期末试卷分析.docx", "期末试卷分析 副本.docx", "期末成绩表.xlsx"):
        w(os.path.join(d2, name), b"PK\x03\x04" + b"z" * 30)
    d3 = os.path.join(r, "temp")
    w(os.path.join(d3, "说明.txt"), "temp 里的说明\n")

    # 一个真工程：内部相对引用，绝对不能被拆散
    proj = os.path.join(r, "webapp")
    w(os.path.join(proj, "package.json"), '{"name":"webapp","version":"1.0.0"}')
    w(os.path.join(proj, "index.html"),
      '<html><script src="./src/main.js"></script>'
      '<img src="assets/logo.png"></html>')
    w(os.path.join(proj, "src", "main.js"),
      "import { util } from './utils.js';\nimport cfg from '../cfg/site.json';\n")
    w(os.path.join(proj, "src", "utils.js"), "export function util(){ return 1; }\n")
    w(os.path.join(proj, "cfg", "site.json"), '{"title":"demo"}')
    w(os.path.join(proj, "assets", "logo.png"), PNG)
    os.makedirs(os.path.join(proj, "node_modules", "left-pad"), exist_ok=True)
    w(os.path.join(proj, "node_modules", "left-pad", "index.js"), "module.exports=1;\n")

    # 一组互相引用的脚本，但不在工程里（会整组搬走并保住相对关系）
    sc = os.path.join(r, "scripts")
    w(os.path.join(sc, "build.py"),
      "import os\nDATA = './data/seed.csv'\nfrom helper import run\n"
      "open('./data/seed.csv')\n")
    w(os.path.join(sc, "helper.py"), "def run():\n    return open('./data/seed.csv')\n")
    w(os.path.join(sc, "data", "seed.csv"), "a,b\n1,2\n")

    # 引用工程外的绝对路径（考验改写）
    w(os.path.join(r, "tools", "report.gd"),
      'const LOGO = "res://webapp/assets/logo.png"\n'
      'const ABS = "%s"\n' % os.path.join(r, "发票 2023-11 复印件.pdf").replace("\\", "/"))

    # 重复文件
    w(os.path.join(r, "视频", "演示.mp4"), b"\x00\x00\x00\x18ftypmp42" + b"v" * 200,
      uniq=False)
    w(os.path.join(r, "视频", "演示 - 副本.mp4"), b"\x00\x00\x00\x18ftypmp42" + b"v" * 200,
      uniq=False)
    return r


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "测试目录")
    os.makedirs(target, exist_ok=True)
    gen(target)
    n = sum(len(f) for _, _, f in os.walk(target))
    print("已生成测试目录：%s（%d 个文件）" % (target, n))
