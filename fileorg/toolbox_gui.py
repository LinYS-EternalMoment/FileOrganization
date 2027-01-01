"""工具箱：资源劫持、粉碎、拆引用链、强制卸载、深度清理、撤回中心、解压缩、
重复文件、空间分析、批量重命名、垃圾站。"""
import os
import time

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QRadioButton, QSpinBox,
                               QStackedWidget, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget, QFrame, QButtonGroup, QHeaderView)

from . import apply as AP
from . import archive as AR
from . import common as C
from . import deepclean as DC
from . import extras as EX
from . import hijack as HJ
from . import history as HIS
from . import shred as SH
from . import uninstall as UN
from . import unlink as UL
from . import winutil as W

TOOLS = ["资源劫持侦测移除", "文件粉碎", "解除工程链引用与绑定", "强制删除软件与注册表残余",
         "整台电脑深度清理", "撤回文件操作", "解压缩", "重复文件清理", "空间占用分析",
         "批量重命名", "垃圾站"]


class Bg(QThread):
    sig = Signal(object)
    err = Signal(str)

    def __init__(self, fn):
        QThread.__init__(self)
        self.fn = fn

    def run(self):
        try:
            self.sig.emit(self.fn())
        except Exception as e:
            self.err.emit(str(e))


def _log_box(h=110):
    t = QPlainTextEdit()
    t.setReadOnly(True)
    t.setFixedHeight(h)
    return t


def _row(*widgets):
    lay = QHBoxLayout()
    for w in widgets:
        if isinstance(w, str):
            lay.addWidget(QLabel(w))
        elif w is None:
            lay.addStretch(1)
        else:
            lay.addWidget(w)
    return lay


class Toolbox(QDialog):
    def __init__(self, parent=None, root=""):
        QDialog.__init__(self, parent)
        self.setWindowTitle("工具箱")
        self.resize(1080, 720)
        self.root = root if root and os.path.isdir(root) else os.path.expanduser("~")
        self.bg = None
        self.setStyleSheet(parent.styleSheet() if parent else "")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        self.list = QListWidget()
        self.list.setFixedWidth(240)
        for i, name in enumerate(TOOLS):
            it = QListWidgetItem("%d. %s" % (i + 1, name))
            self.list.addItem(it)
        lay.addWidget(self.list)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._page_hijack())
        self.pages.addWidget(self._page_shred())
        self.pages.addWidget(self._page_unlink())
        self.pages.addWidget(self._page_uninstall())
        self.pages.addWidget(self._page_clean())
        self.pages.addWidget(self._page_history())
        self.pages.addWidget(self._page_archive())
        self.pages.addWidget(self._page_dups())
        self.pages.addWidget(self._page_space())
        self.pages.addWidget(self._page_rename())
        self.pages.addWidget(self._page_trash())
        lay.addWidget(self.pages, 1)
        self.list.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.list.setCurrentRow(0)

    # ---------- 通用 ----------
    def run_bg(self, fn, on_done, log=None, label="处理中…"):
        if self.bg and self.bg.isRunning():
            QMessageBox.information(self, "等一下", "上一个任务还在跑")
            return
        if log:
            log.appendPlainText(label)
        self.bg = Bg(fn)
        self.bg.sig.connect(on_done)
        if log:
            self.bg.err.connect(lambda s: log.appendPlainText("出错：%s" % s))
        self.bg.start()

    def _card(self, title, desc):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 4, 4, 4)
        t = QLabel(title)
        t.setStyleSheet("font-size:16px;font-weight:700")
        v.addWidget(t)
        d = QLabel(desc)
        d.setWordWrap(True)
        d.setStyleSheet("color:#6b7280")
        v.addWidget(d)
        return w, v

    # ---------- 1 资源劫持 ----------
    def _page_hijack(self):
        w, v = self._card("资源劫持侦测移除",
                          "检查映像劫持（IFEO）、文件关联被改、启动项、桌面/开始菜单快捷方式、"
                          "hosts 篡改、浏览器起始页。移除注册表项前会先导出备份。")
        bar = QHBoxLayout()
        b_scan = QPushButton("开始侦测")
        b_scan.setObjectName("primary")
        b_all = QPushButton("全选")
        b_none = QPushButton("全不选")
        b_del = QPushButton("移除选中")
        b_del.setObjectName("danger")
        for b in (b_scan, b_all, b_none, b_del):
            bar.addWidget(b)
        bar.addStretch(1)
        v.addLayout(bar)

        self.hj_table = QTableWidget(0, 4)
        self.hj_table.setHorizontalHeaderLabels(["移除", "类型", "严重度", "对象 / 详情"])
        self.hj_table.verticalHeader().setVisible(False)
        self.hj_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        h = self.hj_table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        v.addWidget(self.hj_table, 1)
        self.hj_log = _log_box()
        v.addWidget(self.hj_log)
        self.hj_findings = []

        def scan():
            self.hj_log.appendPlainText("开始侦测…")
            self.run_bg(lambda: HJ.scan(), self._hj_done, self.hj_log, "扫描劫持项…")

        b_scan.clicked.connect(scan)
        b_all.clicked.connect(lambda: self._hj_check(True))
        b_none.clicked.connect(lambda: self._hj_check(False))
        b_del.clicked.connect(self._hj_remove)
        return w

    def _hj_check(self, on):
        for r in range(self.hj_table.rowCount()):
            it = self.hj_table.item(r, 0)
            if it:
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _hj_done(self, findings):
        self.hj_findings = findings
        t = self.hj_table
        t.setRowCount(0)
        for f in findings:
            r = t.rowCount()
            t.insertRow(r)
            it = QTableWidgetItem("")
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked)
            t.setItem(r, 0, it)
            t.setItem(r, 1, QTableWidgetItem(f["kind"]))
            t.setItem(r, 2, QTableWidgetItem(f.get("severity", "")))
            t.setItem(r, 3, QTableWidgetItem("%s   %s" % (f.get("target", ""),
                                                         f.get("detail", ""))))
        if findings:
            self.hj_log.appendPlainText("发现 %d 个可疑项" % len(findings))
        else:
            self.hj_log.appendPlainText("没发现劫持迹象，干净。")

    def _hj_remove(self):
        sel = []
        for r in range(self.hj_table.rowCount()):
            it = self.hj_table.item(r, 0)
            if it and it.checkState() == Qt.Checked and r < len(self.hj_findings):
                sel.append(self.hj_findings[r])
        if not sel:
            QMessageBox.information(self, "没选", "先勾选要移除的项")
            return
        if QMessageBox.question(self, "确认移除",
                                "将移除 %d 项，注册表会先备份到 AppData。继续？" % len(sel)
                                ) != QMessageBox.Yes:
            return
        rep = HJ.remove(sel)
        self.hj_log.appendPlainText("移除 %d 项，失败 %d 项" % (rep["done"], len(rep["errors"])))
        if rep["backup"]:
            self.hj_log.appendPlainText("注册表备份：%s" % rep["backup"])
        for e in rep["errors"]:
            self.hj_log.appendPlainText("  ! " + e)

    # ---------- 2 粉碎 ----------
    def _page_shred(self):
        w, v = self._card("文件粉碎",
                          "多遍覆写后再删除，不进回收站、不留内容。覆写不可恢复，动手前请确认清单。")
        bar = QHBoxLayout()
        b_file = QPushButton("添加文件")
        b_dir = QPushButton("添加文件夹")
        b_clear = QPushButton("清空")
        for b in (b_file, b_dir, b_clear):
            bar.addWidget(b)
        bar.addWidget(QLabel("覆写遍数"))
        self.sh_passes = QSpinBox()
        self.sh_passes.setRange(1, 7)
        self.sh_passes.setValue(3)
        bar.addWidget(self.sh_passes)
        b_go = QPushButton("开始粉碎")
        b_go.setObjectName("danger")
        bar.addWidget(b_go)
        bar.addStretch(1)
        v.addLayout(bar)
        self.sh_list = QListWidget()
        v.addWidget(self.sh_list, 1)
        self.sh_log = _log_box()
        v.addWidget(self.sh_log)

        b_file.clicked.connect(self._sh_add_files)
        b_dir.clicked.connect(self._sh_add_dir)
        b_clear.clicked.connect(self.sh_list.clear)
        b_go.clicked.connect(self._sh_go)
        return w

    def _sh_add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        for f in fs:
            self.sh_list.addItem(f)

    def _sh_add_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self.sh_list.addItem(d)

    def _sh_go(self):
        paths = [self.sh_list.item(i).text() for i in range(self.sh_list.count())]
        if not paths:
            QMessageBox.information(self, "空", "先添加要粉碎的文件或文件夹")
            return
        if QMessageBox.question(self, "不可恢复",
                                "将覆写 %d 遍后彻底删除 %d 个项目，无法恢复。继续？"
                                % (self.sh_passes.value(), len(paths))) != QMessageBox.Yes:
            return
        self.sh_log.appendPlainText("开始粉碎…")
        rep = SH.shred(paths, self.sh_passes.value())
        self.sh_log.appendPlainText("完成 %d 个文件，释放 %s，失败 %d 个"
                                    % (rep["files"], C.human_size(rep["bytes"]),
                                       len(rep["failed"])))
        for p, why in rep["failed"][:10]:
            self.sh_log.appendPlainText("  ! %s：%s" % (p, why))
        self.sh_list.clear()

    # ---------- 3 解除引用 ----------
    def _page_unlink(self):
        w, v = self._card("解除工程链引用与绑定",
                          "先看清这个目录里谁引用谁，再把链条拆开：把外部资源复制到引用方旁边（内部化），"
                          "或把相对引用改成绝对路径，或清掉 junction / 符号链接 / 外指快捷方式。")
        r1 = QHBoxLayout()
        self.ul_dir = QLineEdit(self.root)
        b_browse = QPushButton("浏览")
        b_rep = QPushButton("检查引用链")
        b_rep.setObjectName("primary")
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.ul_dir, 1)
        for b in (b_browse, b_rep):
            r1.addWidget(b)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        grp = QButtonGroup(self)
        self.ul_mode = {}
        for key, text in (("inline", "内部化：复制外部资源到引用方旁边"),
                          ("abs", "绝对化：相对引用改绝对路径"),
                          ("links", "清链接：删 junction / 符号链接 / 外指快捷方式")):
            rb = QRadioButton(text)
            grp.addButton(rb)
            self.ul_mode[key] = rb
            r2.addWidget(rb)
        self.ul_mode["inline"].setChecked(True)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        b_plan = QPushButton("生成方案")
        b_run = QPushButton("执行")
        b_run.setObjectName("danger")
        r3.addWidget(b_plan)
        r3.addWidget(b_run)
        r3.addStretch(1)
        v.addLayout(r3)
        self.ul_log = _log_box(180)
        v.addWidget(self.ul_log, 1)
        self.ul_plan = None

        b_browse.clicked.connect(lambda: self._pick_into(self.ul_dir))
        b_rep.clicked.connect(self._ul_report)
        b_plan.clicked.connect(self._ul_plan)
        b_run.clicked.connect(self._ul_run)
        return w

    def _pick_into(self, line):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹", line.text() or self.root)
        if d:
            line.setText(d)

    def _ul_mode_key(self):
        for k, rb in self.ul_mode.items():
            if rb.isChecked():
                return k
        return "inline"

    def _ul_report(self):
        d = self.ul_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在：%s" % d)
            return
        self.ul_log.appendPlainText("— 检查 %s —" % d)
        self.run_bg(lambda: UL.report(d)[0], lambda text: self.ul_log.appendPlainText(text),
                    self.ul_log, "分析引用链…")

    def _ul_plan(self):
        d = self.ul_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在：%s" % d)
            return
        mode = self._ul_mode_key()
        self.run_bg(lambda: UL.build_plan(d, mode), self._ul_plan_done, self.ul_log,
                    "生成方案…")

    def _ul_plan_done(self, plan):
        self.ul_plan = plan
        self.ul_log.appendPlainText("— 方案：%s —" % plan.summary().splitlines()[0])
        for op in plan.ops[:40]:
            kind = op["op"]
            if kind == "copy":
                self.ul_log.appendPlainText("复制 %s → %s"
                                            % (os.path.basename(op["src"]),
                                               os.path.relpath(op["dst"], plan.root)))
            elif kind == "rewrite":
                self.ul_log.appendPlainText("改写 %s（%d 处）"
                                            % (os.path.relpath(op["path"], plan.root),
                                               len(op["edits"])))
            elif kind == "rmlink":
                self.ul_log.appendPlainText("删链接 %s" % os.path.relpath(op["path"],
                                                                        plan.root))
        if len(plan.ops) > 40:
            self.ul_log.appendPlainText("… 共 %d 步" % len(plan.ops))

    def _ul_run(self):
        if not self.ul_plan:
            QMessageBox.information(self, "先生成方案", "点「生成方案」看完再执行")
            return
        if QMessageBox.question(self, "确认",
                                "会改写文件内容和删除链接（有备份，可撤回）。继续？"
                                ) != QMessageBox.Yes:
            return
        plan = self.ul_plan
        rep = AP.Executor(plan.root).execute(plan, allow_danger=True)
        self.ul_log.appendPlainText(rep.summary())
        self.ul_plan = None

    # ---------- 4 强制卸载 ----------
    def _page_uninstall(self):
        w, v = self._card("强制删除软件与注册表残余",
                          "列出已安装软件 → 看它到底在注册表、磁盘、服务、计划任务里留了什么 → "
                          "整体清掉。注册表会先备份，删错了可以导入还原。")
        r1 = QHBoxLayout()
        self.un_filter = QLineEdit()
        self.un_filter.setPlaceholderText("按名字过滤…")
        b_ref = QPushButton("刷新列表")
        b_ref.setObjectName("primary")
        r1.addWidget(self.un_filter, 1)
        r1.addWidget(b_ref)
        v.addLayout(r1)

        self.un_table = QTableWidget(0, 4)
        self.un_table.setHorizontalHeaderLabels(["名称", "版本", "发行商", "位置"])
        self.un_table.verticalHeader().setVisible(False)
        self.un_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.un_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.un_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        v.addWidget(self.un_table, 1)

        r2 = QHBoxLayout()
        b_left = QPushButton("查看残余")
        b_del = QPushButton("强制删除")
        b_del.setObjectName("danger")
        r2.addWidget(b_left)
        r2.addWidget(b_del)
        r2.addStretch(1)
        v.addLayout(r2)
        self.un_log = _log_box(160)
        v.addWidget(self.un_log)
        self.un_list = []

        b_ref.clicked.connect(self._un_load)
        self.un_filter.textChanged.connect(self._un_fill)
        b_left.clicked.connect(self._un_left)
        b_del.clicked.connect(self._un_del)
        return w

    def _un_load(self):
        self.run_bg(UN.list_installed, self._un_set, self.un_log, "读取已安装软件…")

    def _un_set(self, items):
        self.un_list = items
        self._un_fill()
        self.un_log.appendPlainText("共 %d 个已登记软件" % len(items))

    def _un_fill(self):
        kw = self.un_filter.text().strip().lower()
        rows = [x for x in self.un_list if not kw or kw in x["name"].lower()]
        self.un_table.setRowCount(0)
        for x in rows:
            r = self.un_table.rowCount()
            self.un_table.insertRow(r)
            self.un_table.setItem(r, 0, QTableWidgetItem(x["name"]))
            self.un_table.setItem(r, 1, QTableWidgetItem(x["version"]))
            self.un_table.setItem(r, 2, QTableWidgetItem(x["publisher"]))
            self.un_table.setItem(r, 3, QTableWidgetItem(x["location"]))
            self.un_table.item(r, 0).setData(Qt.UserRole, x)

    def _un_pick(self):
        r = self.un_table.currentRow()
        if r < 0:
            return None
        it = self.un_table.item(r, 0)
        return it.data(Qt.UserRole) if it else None

    def _un_left(self):
        entry = self._un_pick()
        if not entry:
            QMessageBox.information(self, "先选一行", "在上表选一个软件")
            return
        self.run_bg(lambda: UN.leftovers(entry), self._un_show_left, self.un_log,
                    "查找 %s 的残留…" % entry["name"])

    def _un_show_left(self, res):
        self.un_res = res
        lines = ["关键字：%s" % "、".join(res["keywords"]),
                 "注册表项 %d 个：" % len(res["registry"])]
        for r in res["registry"][:20]:
            lines.append("  %s\\%s" % (r["hive"], r["path"]))
        lines.append("目录 %d 个：" % len(res["dirs"]))
        for d in res["dirs"][:20]:
            lines.append("  %s（%s）" % (d, C.human_size(self._dir_size(d))))
        if res["processes"]:
            lines.append("进程：" + "、".join(res["processes"][:10]))
        if res["tasks"]:
            lines.append("计划任务：" + "、".join(res["tasks"][:10]))
        if res["services"]:
            lines.append("服务：" + "、".join(s["name"] for s in res["services"][:10]))
        self.un_log.appendPlainText("\n".join(lines))

    def _dir_size(self, d):
        try:
            return sum(os.path.getsize(os.path.join(dp, f))
                       for dp, _, fs in os.walk(d) for f in fs)
        except OSError:
            return 0

    def _un_del(self):
        res = getattr(self, "un_res", None)
        if not res:
            QMessageBox.information(self, "先看残余", "先点「查看残余」确认要删什么")
            return
        name = res["keywords"][0]
        if QMessageBox.question(self, "最后确认",
                                "将删除 %d 个目录、%d 个注册表项，不可撤销（注册表有备份）。"
                                "确认清理「%s」？" % (len(res["dirs"]), len(res["registry"]),
                                                    name)) != QMessageBox.Yes:
            return
        rep = UN.remove(res, backup_root=os.path.join(C.config_dir(), "registry_backup",
                                                      "uninstall"))
        self.un_log.appendPlainText("删目录 %d，注册表 %d，任务 %d，服务 %d，释放 %s"
                                    % (rep["dirs"], rep["registry"], rep["tasks"],
                                       rep["services"], C.human_size(rep["freed"])))
        for e in rep["errors"][:10]:
            self.un_log.appendPlainText("  ! " + e)
        self.un_res = None

    # ---------- 5 深度清理 ----------
    def _page_clean(self):
        w, v = self._card("整台电脑深度清理",
                          "清缓存、日志、残留，顺便把内存收回来。默认只算不动，看清楚再点清理。"
                          "标注「需管理员」的项在普通权限下会失败。")
        box = QWidget()
        box.setMaximumHeight(150)
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        self.cl_boxes = {}
        for i, it in enumerate(DC.items()):
            cb = QCheckBox(it["label"] + ("（需管理员）" if it["admin"] else ""))
            cb.setChecked(it["on"])
            self.cl_boxes[it["id"]] = cb
            grid.addWidget(cb, i // 3, i % 3)
        v.addWidget(box)
        bar = QHBoxLayout()
        b_pre = QPushButton("预演（只算不删）")
        b_pre.setObjectName("primary")
        b_go = QPushButton("开始清理")
        b_go.setObjectName("danger")
        bar.addWidget(b_pre)
        bar.addWidget(b_go)
        self.cl_mem = QLabel("")
        bar.addWidget(self.cl_mem)
        bar.addStretch(1)
        v.addLayout(bar)
        self.cl_table = QTableWidget(0, 3)
        self.cl_table.setHorizontalHeaderLabels(["项目", "大小", "文件数"])
        self.cl_table.verticalHeader().setVisible(False)
        hh = self.cl_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.cl_table.setMinimumHeight(150)
        v.addWidget(self.cl_table, 1)
        self.cl_log = _log_box()
        v.addWidget(self.cl_log)

        b_pre.clicked.connect(self._cl_measure)
        b_go.clicked.connect(self._cl_run)
        self._cl_mem_show()
        return w

    def _cl_ids(self):
        return [k for k, cb in self.cl_boxes.items() if cb.isChecked()]

    def _cl_mem_show(self):
        m = W.memory()
        self.cl_mem.setText("内存：已用 %d%%，空闲 %s / 共 %s"
                            % (m["load"], C.human_size(m["free"]), C.human_size(m["total"])))

    def _cl_measure(self):
        ids = self._cl_ids()
        self.run_bg(lambda: DC.measure(ids), self._cl_show, self.cl_log, "统计可清理内容…")

    def _cl_show(self, rows):
        t = self.cl_table
        t.setRowCount(0)
        total = 0
        for i, (_, label, size, n) in enumerate(rows):
            t.insertRow(i)
            t.setItem(i, 0, QTableWidgetItem(label))
            t.setItem(i, 1, QTableWidgetItem(C.human_size(size) if size else "—"))
            t.setItem(i, 2, QTableWidgetItem(str(n) if n else "—"))
            total += size
        self.cl_log.appendPlainText("预计可释放 %s" % C.human_size(total))

    def _cl_run(self):
        ids = self._cl_ids()
        if not ids:
            QMessageBox.information(self, "没选", "至少勾一项")
            return
        if QMessageBox.question(self, "确认清理",
                                "会删除上面这些缓存与日志（有用的文件不在清单里）。继续？"
                                ) != QMessageBox.Yes:
            return
        rep = DC.run(ids, dry=False)
        self.cl_log.appendPlainText("清理完成：%d 个文件，释放 %s"
                                    % (rep["files"], C.human_size(rep["freed"])))
        for s in rep["steps"]:
            self.cl_log.appendPlainText("  " + s)
        for e in rep["errors"][:8]:
            self.cl_log.appendPlainText("  ! " + e)
        if rep["memory"]:
            m0, m1 = rep["memory"]["before"], rep["memory"]["after"]
            self.cl_log.appendPlainText("内存空闲：%s → %s"
                                        % (C.human_size(m0["free"]), C.human_size(m1["free"])))
        self._cl_mem_show()

    # ---------- 6 撤回中心 ----------
    def _page_history(self):
        w, v = self._card("撤回文件操作",
                          "每一次整理都留了档：移动、改名、清理、改写内容、删空目录都能单独撤回，"
                          "也能整批撤回；「跳过」把某步标记为不撤，「查找」按文件名翻旧账。")
        r1 = QHBoxLayout()
        self.hi_combo = QComboBox()
        self.hi_combo.setMinimumWidth(420)
        b_reload = QPushButton("刷新")
        b_all = QPushButton("整批撤回")
        b_sel = QPushButton("撤回选中")
        b_sel.setObjectName("primary")
        b_skip = QPushButton("跳过选中")
        for x in (self.hi_combo, b_reload, b_all, b_sel, b_skip):
            r1.addWidget(x)
        r1.addStretch(1)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        self.hi_search = QLineEdit()
        self.hi_search.setPlaceholderText("查找：文件名 / 目录关键词")
        b_find = QPushButton("查找")
        r2.addWidget(self.hi_search, 1)
        r2.addWidget(b_find)
        v.addLayout(r2)

        self.hi_table = QTableWidget(0, 4)
        self.hi_table.setHorizontalHeaderLabels(["撤回", "步骤", "内容", "状态"])
        self.hi_table.verticalHeader().setVisible(False)
        self.hi_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.hi_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.hi_table.setColumnWidth(1, 84)
        v.addWidget(self.hi_table, 1)
        self.hi_log = _log_box()
        v.addWidget(self.hi_log)
        self.hi_rows = []

        b_reload.clicked.connect(self._hi_reload)
        self.hi_combo.currentIndexChanged.connect(lambda _: self._hi_fill())
        b_find.clicked.connect(self._hi_find)
        b_sel.clicked.connect(lambda: self._hi_undo(False))
        b_all.clicked.connect(lambda: self._hi_undo(True))
        b_skip.clicked.connect(self._hi_skip)
        self._hi_reload()
        return w

    def _hi_reload(self):
        self.hi_entries = HIS.entries()
        self.hi_combo.clear()
        for e in self.hi_entries:
            self.hi_combo.addItem("%s  %s（%d 步）" % (e["stamp"], e["root"], e["done"]))
        if self.hi_entries:
            self.hi_combo.setCurrentIndex(0)
            self._hi_fill()
        else:
            self.hi_log.appendPlainText("还没有历史记录")

    def _hi_fill(self, rows=None, extra=None):
        if rows is None:
            i = self.hi_combo.currentIndex()
            rows = HIS.rows(i) if i >= 0 else []
            self.hi_rows = rows
        t = self.hi_table
        t.setRowCount(0)
        for r in rows:
            k = t.rowCount()
            t.insertRow(k)
            it = QTableWidgetItem("")
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Unchecked if r.get("skip") else Qt.Checked)
            it.setData(Qt.UserRole, r)
            t.setItem(k, 0, it)
            t.setItem(k, 1, QTableWidgetItem("第 %d 步" % (r["index"] + 1)))
            t.setItem(k, 2, QTableWidgetItem(r["what"]))
            t.setItem(k, 3, QTableWidgetItem("已跳过" if r.get("skip") else ""))

    def _hi_find(self):
        kw = self.hi_search.text().strip()
        if not kw:
            self._hi_fill()
            return
        rows = HIS.search(kw)
        if not rows:
            self.hi_log.appendPlainText("没找到「%s」相关记录" % kw)
            return
        self.hi_log.appendPlainText("找到 %d 条与「%s」相关的操作" % (len(rows), kw))
        self._hi_fill(rows)

    def _hi_pick(self):
        out = []
        for r in range(self.hi_table.rowCount()):
            it = self.hi_table.item(r, 0)
            if it and it.checkState() == Qt.Checked:
                out.append(it.data(Qt.UserRole))
        return out

    def _hi_undo(self, whole):
        i = self.hi_combo.currentIndex()
        if i < 0:
            return
        e = self.hi_entries[i]
        if whole:
            if QMessageBox.question(self, "整批撤回",
                                    "把这批 %d 步全部倒回去？" % e["done"]
                                    ) != QMessageBox.Yes:
                return
            rep = HIS.undo(e["root"], e["journal"])
        else:
            rows = self._hi_pick()
            if not rows:
                QMessageBox.information(self, "没选", "先勾选要撤回的步骤")
                return
            rep = HIS.undo(e["root"], e["journal"], [r["index"] for r in rows])
        self.hi_log.appendPlainText("撤回 %d / %d 步，清掉空目录 %d 个"
                                    % (rep["undone"], rep["total"], rep["pruned"]))
        for x in rep["errors"][:8]:
            self.hi_log.appendPlainText("  ! " + x)
        self._hi_reload()

    def _hi_skip(self):
        i = self.hi_combo.currentIndex()
        rows = self._hi_pick()
        if i < 0 or not rows:
            return
        HIS.mark_ignored(i, [r["index"] for r in rows])
        self.hi_log.appendPlainText("已标记跳过 %d 步（这些步骤不会被整批撤回）" % len(rows))
        self._hi_fill()

    # ---------- 7 解压 ----------
    def _page_archive(self):
        w, v = self._card("解压缩",
                          "扫描目录里的压缩包，批量解到同名文件夹；zip/tar/gz 自带支持，"
                          "7z/rar 需要本机有 7-Zip。会挡住越界路径（zip 炸弹那种写法）。")
        r1 = QHBoxLayout()
        self.ar_dir = QLineEdit(self.root)
        b_br = QPushButton("浏览")
        b_scan = QPushButton("扫描压缩包")
        b_scan.setObjectName("primary")
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.ar_dir, 1)
        for b in (b_br, b_scan):
            r1.addWidget(b)
        v.addLayout(r1)
        r2 = QHBoxLayout()
        self.ar_dest = QLineEdit()
        self.ar_dest.setPlaceholderText("留空 = 解到压缩包旁边的同名文件夹")
        b_dest = QPushButton("选择目标")
        self.ar_ov = QCheckBox("覆盖已有文件")
        r2.addWidget(QLabel("目标"))
        r2.addWidget(self.ar_dest, 1)
        r2.addWidget(b_dest)
        r2.addWidget(self.ar_ov)
        v.addLayout(r2)

        self.ar_table = QTableWidget(0, 3)
        self.ar_table.setHorizontalHeaderLabels(["压缩包", "大小", "位置"])
        self.ar_table.verticalHeader().setVisible(False)
        self.ar_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.ar_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.ar_table, 1)
        r3 = QHBoxLayout()
        b_one = QPushButton("解压选中")
        b_one.setObjectName("primary")
        b_all = QPushButton("全部解压")
        r3.addWidget(b_one)
        r3.addWidget(b_all)
        r3.addStretch(1)
        v.addLayout(r3)
        self.ar_log = _log_box()
        v.addWidget(self.ar_log)
        self.ar_list = []

        b_br.clicked.connect(lambda: self._pick_into(self.ar_dir))
        b_dest.clicked.connect(lambda: self._pick_into(self.ar_dest))
        b_scan.clicked.connect(self._ar_scan)
        b_one.clicked.connect(lambda: self._ar_go(False))
        b_all.clicked.connect(lambda: self._ar_go(True))
        return w

    def _ar_scan(self):
        d = self.ar_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在")
            return
        self.ar_list = AR.list_archives(d)
        t = self.ar_table
        t.setRowCount(0)
        for a in self.ar_list:
            r = t.rowCount()
            t.insertRow(r)
            t.setItem(r, 0, QTableWidgetItem(a["name"]))
            t.setItem(r, 1, QTableWidgetItem(C.human_size(a["size"])))
            t.setItem(r, 2, QTableWidgetItem(os.path.dirname(a["path"])))
        self.ar_log.appendPlainText("找到 %d 个压缩包" % len(self.ar_list))

    def _ar_go(self, all_of):
        if not self.ar_list:
            QMessageBox.information(self, "先扫描", "点「扫描压缩包」")
            return
        if all_of:
            sel = self.ar_list
        else:
            r = self.ar_table.currentRow()
            if r < 0:
                QMessageBox.information(self, "先选一个", "在列表里选一个压缩包")
                return
            sel = [self.ar_list[r]]
        dest_root = self.ar_dest.text().strip() or ""
        for a in sel:
            dest = os.path.join(dest_root, os.path.basename(AR.default_dest(a["path"]))
                                if dest_root else AR.default_dest(a["path"]))
            try:
                rep = AR.extract(a["path"], dest, overwrite=self.ar_ov.isChecked())
                self.ar_log.appendPlainText("%s → %s（%d 个文件）"
                                            % (a["name"], rep["dest"], rep["files"]))
            except Exception as e:
                self.ar_log.appendPlainText("%s 失败：%s" % (a["name"], e))

    # ---------- 8 重复文件 ----------
    def _page_dups(self):
        w, v = self._card("重复文件清理",
                          "按「大小 + 内容指纹」比对，同一份只留一份：默认留最早的那份，"
                          "其余勾上就移进 _FO_Trash——能放回来，也能在撤回中心回滚。")
        r1 = QHBoxLayout()
        self.du_dir = QLineEdit(self.root)
        b_br = QPushButton("浏览")
        b_scan = QPushButton("开始比对")
        b_scan.setObjectName("primary")
        self.du_min = QSpinBox()
        self.du_min.setRange(0, 102400)
        self.du_min.setValue(1)
        self.du_min.setSuffix(" KB 起算")
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.du_dir, 1)
        r1.addWidget(b_br)
        r1.addWidget(self.du_min)
        r1.addWidget(b_scan)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        b_all = QPushButton("勾上所有副本")
        b_none = QPushButton("全不勾")
        b_go = QPushButton("移入垃圾站")
        b_go.setObjectName("danger")
        b_exp = QPushButton("导出清单")
        self.du_info = QLabel("还没比对")
        self.du_info.setObjectName("sub")
        for x in (b_all, b_none, b_go, b_exp):
            r2.addWidget(x)
        r2.addWidget(self.du_info)
        r2.addStretch(1)
        v.addLayout(r2)

        self.du_table = QTableWidget(0, 5)
        self.du_table.setHorizontalHeaderLabels(["选择", "组", "大小", "修改时间", "路径"])
        self.du_table.verticalHeader().setVisible(False)
        self.du_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.du_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.du_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        v.addWidget(self.du_table, 1)
        self.du_log = _log_box(90)
        v.addWidget(self.du_log)
        self.du_groups = []

        b_br.clicked.connect(lambda: self._pick_into(self.du_dir))
        b_scan.clicked.connect(self._du_scan)
        b_all.clicked.connect(lambda: self._du_check_all(True))
        b_none.clicked.connect(lambda: self._du_check_all(False))
        b_go.clicked.connect(self._du_go)
        b_exp.clicked.connect(self._du_export)
        return w

    def _du_scan(self):
        d = self.du_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在")
            return
        kb = int(self.du_min.value() or 0) * 1024
        self.du_info.setText("比对中…")
        self.run_bg(lambda: EX.find_dups(d, min_size=max(1, kb)),
                    lambda gs: self._du_fill(gs, d), self.du_log, "比对内容指纹…")

    def _du_fill(self, groups, root):
        self.du_groups = groups
        t = self.du_table
        t.setRowCount(0)
        for gi, g in enumerate(groups):
            for k, p in enumerate(g["paths"]):
                r = t.rowCount()
                t.insertRow(r)
                it = _ck("", k > 0)
                it.setData(Qt.UserRole, p)
                t.setItem(r, 0, it)
                t.setItem(r, 1, QTableWidgetItem(str(gi + 1)))
                t.setItem(r, 2, QTableWidgetItem(C.human_size(g["size"])))
                t.setItem(r, 3, QTableWidgetItem(_ts(EX._mtime(p))))
                t.setItem(r, 4, QTableWidgetItem(os.path.relpath(p, root)))
        waste = sum(g["size"] * (len(g["paths"]) - 1) for g in groups)
        self.du_info.setText("%d 组重复，可省 %s" % (len(groups), C.human_size(waste)))
        self.du_log.appendPlainText("比对完成：%d 组重复" % len(groups))

    def _du_check_all(self, on):
        for r in range(self.du_table.rowCount()):
            it = self.du_table.item(r, 0)
            if it is not None:
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _du_selected(self):
        out = []
        for r in range(self.du_table.rowCount()):
            it = self.du_table.item(r, 0)
            if it is not None and it.checkState() == Qt.Checked:
                p = it.data(Qt.UserRole)
                if p:
                    out.append(p)
        return out

    def _du_go(self):
        paths = self._du_selected()
        if not paths:
            QMessageBox.information(self, "没勾", "先勾上要清的副本")
            return
        size = sum(os.path.getsize(p) for p in paths if os.path.exists(p))
        if QMessageBox.question(self, "确认",
                                "把 %d 个副本（%s）移进垃圾站？\n组内保留的那份不动。"
                                % (len(paths), C.human_size(size))) != QMessageBox.Yes:
            return
        root = self.du_dir.text().strip()
        rep = EX.trash_paths(root, paths, "重复文件清理")
        self.du_log.appendPlainText("已清走 %d 个副本 → _FO_Trash\\%s"
                                    % (len(rep["items"]), rep["stamp"]))
        for p in paths:
            if os.path.exists(p):
                self.du_log.appendPlainText("  ! 没搬走：%s" % os.path.basename(p))
        self._du_scan()

    def _du_export(self):
        if not self.du_groups:
            QMessageBox.information(self, "先比对", "点「开始比对」")
            return
        root = self.du_dir.text().strip()
        path = os.path.join(root, "重复文件清单_%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
        lines = ["# 重复文件清单 %s" % _ts(time.time()), "# 目录：%s" % root, ""]
        for i, g in enumerate(self.du_groups):
            lines.append("第 %d 组：%s" % (i + 1, C.human_size(g["size"])))
            for p in g["paths"]:
                lines.append("    " + os.path.relpath(p, root))
            lines.append("")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            self.du_log.appendPlainText("清单已存：%s" % path)
        except OSError as e:
            self.du_log.appendPlainText("存清单失败：%s" % e)

    # ---------- 9 空间占用 ----------
    def _page_space(self):
        w, v = self._card("空间占用分析",
                          "先看是哪个目录胖，再看是哪个文件胖。双击一行直接打开它在哪。"
                          "不会动任何文件，纯统计。")
        r1 = QHBoxLayout()
        self.sp_dir = QLineEdit(self.root)
        b_br = QPushButton("浏览")
        b_scan = QPushButton("统计")
        b_scan.setObjectName("primary")
        self.sp_top = QSpinBox()
        self.sp_top.setRange(10, 500)
        self.sp_top.setValue(40)
        self.sp_top.setSuffix(" 条")
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.sp_dir, 1)
        r1.addWidget(b_br)
        r1.addWidget(self.sp_top)
        r1.addWidget(b_scan)
        v.addLayout(r1)

        r2 = QHBoxLayout()
        self.sp_rdir = QRadioButton("看目录")
        self.sp_rfile = QRadioButton("看文件")
        self.sp_rdir.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.sp_rdir)
        grp.addButton(self.sp_rfile)
        self.sp_info = QLabel("还没统计")
        self.sp_info.setObjectName("sub")
        r2.addWidget(self.sp_rdir)
        r2.addWidget(self.sp_rfile)
        r2.addWidget(self.sp_info)
        r2.addStretch(1)
        v.addLayout(r2)

        self.sp_table = QTableWidget(0, 3)
        self.sp_table.setHorizontalHeaderLabels(["路径", "大小", "占比"])
        self.sp_table.verticalHeader().setVisible(False)
        self.sp_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.sp_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.sp_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        self.sp_table.setColumnWidth(2, 176)
        v.addWidget(self.sp_table, 1)
        self.sp_log = _log_box(80)
        v.addWidget(self.sp_log)
        self.sp_map = None

        b_br.clicked.connect(lambda: self._pick_into(self.sp_dir))
        b_scan.clicked.connect(self._sp_scan)
        self.sp_rdir.toggled.connect(lambda _: self._sp_render())
        self.sp_table.itemDoubleClicked.connect(self._sp_open)
        return w

    def _sp_scan(self):
        d = self.sp_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在")
            return
        top = int(self.sp_top.value())
        self.run_bg(lambda: EX.space_map(d, top=top),
                    lambda m: self._sp_fill(m, d), self.sp_log, "统计体积…")

    def _sp_fill(self, m, root):
        self.sp_map = m
        self.sp_root = root
        self.sp_info.setText("共 %d 个文件，合计 %s" % (m["count"], C.human_size(m["total"])))
        self._sp_render()

    def _sp_render(self):
        if not self.sp_map:
            return
        total = max(1, self.sp_map["total"])
        rows = self.sp_map["dirs"] if self.sp_rdir.isChecked() else self.sp_map["files"]
        t = self.sp_table
        t.setRowCount(0)
        for rel, size in rows:
            r = t.rowCount()
            t.insertRow(r)
            ratio = size / float(total)
            t.setItem(r, 0, QTableWidgetItem(rel or "（根目录）"))
            t.setItem(r, 1, QTableWidgetItem(C.human_size(size)))
            t.setItem(r, 2, QTableWidgetItem("%.1f%% %s" % (ratio * 100,
                                                            "▇" * max(1, int(ratio * 10)))))
        self.sp_log.appendPlainText("列出 %d 条，双击打开位置" % len(rows))

    def _sp_open(self, item, col):
        rel = self.sp_table.item(item.row(), 0).text()
        base = getattr(self, "sp_root", self.sp_dir.text().strip())
        p = base if rel == "（根目录）" else os.path.join(base, rel)
        target = p if os.path.isdir(p) else os.path.dirname(p)
        if os.path.isdir(target):
            os.startfile(target)

    # ---------- 10 批量重命名 ----------
    def _page_rename(self):
        w, v = self._card("批量重命名",
                          "规则一条条叠：清噪音 → 查找替换 → 日期前缀 → 大小写 → 前后缀 → 编号。"
                          "先预览新旧对照，确认后才改；改完能在撤回中心整批回滚。")
        r1 = QHBoxLayout()
        self.rn_dir = QLineEdit(self.root)
        b_br = QPushButton("浏览")
        self.rn_filter = QLineEdit()
        self.rn_filter.setPlaceholderText("只处理这些扩展名，如 jpg,png（留空=全部）")
        b_list = QPushButton("列出文件")
        b_list.setObjectName("primary")
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.rn_dir, 1)
        r1.addWidget(b_br)
        r1.addWidget(self.rn_filter, 1)
        r1.addWidget(b_list)
        v.addLayout(r1)

        box = QWidget()
        g = QGridLayout(box)
        g.setContentsMargins(0, 0, 0, 0)
        self.rn_pre = QLineEdit()
        self.rn_pre.setPlaceholderText("加在最前面")
        self.rn_suf = QLineEdit()
        self.rn_suf.setPlaceholderText("加在最后（扩展名前）")
        self.rn_frm = QLineEdit()
        self.rn_frm.setPlaceholderText("要替换掉的文字")
        self.rn_to = QLineEdit()
        self.rn_to.setPlaceholderText("换成什么")
        g.addWidget(QLabel("前缀"), 0, 0)
        g.addWidget(self.rn_pre, 0, 1)
        g.addWidget(QLabel("后缀"), 0, 2)
        g.addWidget(self.rn_suf, 0, 3)
        g.addWidget(QLabel("查找"), 0, 4)
        g.addWidget(self.rn_frm, 0, 5)
        g.addWidget(QLabel("替换"), 0, 6)
        g.addWidget(self.rn_to, 0, 7)

        self.rn_num = QCheckBox("加编号")
        self.rn_start = QSpinBox()
        self.rn_start.setRange(1, 9999)
        self.rn_pad = QSpinBox()
        self.rn_pad.setRange(1, 6)
        self.rn_pad.setValue(2)
        self.rn_sep = QLineEdit("_")
        self.rn_sep.setFixedWidth(42)
        self.rn_date = QCheckBox("日期前缀")
        self.rn_case = QComboBox()
        self.rn_case.addItems(["保持原样", "全小写", "全大写"])
        self.rn_noise = QCheckBox("清噪音词")
        self.rn_noise.setChecked(True)
        self.rn_extlow = QCheckBox("扩展名小写")
        row2 = QHBoxLayout()
        for x in (self.rn_num, self.rn_start, QLabel("位"), self.rn_pad,
                  QLabel("分隔符"), self.rn_sep, self.rn_date, self.rn_case,
                  self.rn_noise, self.rn_extlow):
            row2.addWidget(x)
        row2.addStretch(1)
        v.addWidget(box)
        v.addLayout(row2)

        self.rn_table = QTableWidget(0, 3)
        self.rn_table.setHorizontalHeaderLabels(["选择", "原来是", "改成"])
        self.rn_table.verticalHeader().setVisible(False)
        self.rn_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rn_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.rn_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.rn_table, 1)

        r3 = QHBoxLayout()
        b_prev = QPushButton("预览")
        b_prev.setObjectName("primary")
        b_go = QPushButton("按预览改名")
        b_go.setObjectName("danger")
        b_none = QPushButton("全不勾")
        self.rn_info = QLabel("")
        self.rn_info.setObjectName("sub")
        for x in (b_prev, b_go, b_none):
            r3.addWidget(x)
        r3.addWidget(self.rn_info)
        r3.addStretch(1)
        v.addLayout(r3)
        self.rn_log = _log_box(80)
        v.addWidget(self.rn_log)
        self.rn_files = []
        self.rn_pairs = []

        b_br.clicked.connect(lambda: self._pick_into(self.rn_dir))
        b_list.clicked.connect(self._rn_list)
        b_prev.clicked.connect(self._rn_preview)
        b_go.clicked.connect(self._rn_go)
        b_none.clicked.connect(lambda: self._rn_check_all(False))
        return w

    def _rn_rules(self):
        return {"prefix": self.rn_pre.text(), "suffix": self.rn_suf.text(),
                "from": self.rn_frm.text(), "to": self.rn_to.text(),
                "number": self.rn_num.isChecked(), "start": self.rn_start.value(),
                "pad": self.rn_pad.value(), "sep": self.rn_sep.text() or "_",
                "date": self.rn_date.isChecked(),
                "case": ["keep", "lower", "upper"][self.rn_case.currentIndex()],
                "strip_noise": self.rn_noise.isChecked(),
                "ext_lower": "1" if self.rn_extlow.isChecked() else ""}

    def _rn_list(self):
        d = self.rn_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在")
            return
        exts = [e.strip().lower().lstrip(".")
                for e in self.rn_filter.text().replace("，", ",").split(",") if e.strip()]
        files = []
        for p, sz in EX.iter_files(d):
            if exts and os.path.splitext(p)[1].lower().lstrip(".") not in exts:
                continue
            files.append(p)
        self.rn_files = files[:2000]
        self.rn_table.setRowCount(0)
        self.rn_info.setText("收集到 %d 个文件" % len(self.rn_files))
        self.rn_log.appendPlainText("收集到 %d 个文件" % len(files))
        if len(files) > 2000:
            self.rn_log.appendPlainText("提示：这个目录文件太多，只取前 2000，建议先筛扩展名")

    def _rn_check_all(self, on):
        for r in range(self.rn_table.rowCount()):
            it = self.rn_table.item(r, 0)
            if it is not None:
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _rn_preview(self):
        if not self.rn_files:
            self._rn_list()
        pairs = EX.rename_plan(self.rn_files, self._rn_rules())
        self.rn_pairs = pairs
        t = self.rn_table
        t.setRowCount(0)
        for pr in pairs:
            r = t.rowCount()
            t.insertRow(r)
            it = _ck("", True)
            it.setData(Qt.UserRole, pr)
            t.setItem(r, 0, it)
            t.setItem(r, 1, QTableWidgetItem(os.path.basename(pr["src"])))
            t.setItem(r, 2, QTableWidgetItem(os.path.basename(pr["dst"])))
        self.rn_info.setText("会改 %d 个名字" % len(pairs))
        self.rn_log.appendPlainText("预览：%d 个文件要改名" % len(pairs))
        if not pairs:
            self.rn_log.appendPlainText("规则没产生变化，换个条件再试")

    def _rn_go(self):
        rows = []
        for r in range(self.rn_table.rowCount()):
            it = self.rn_table.item(r, 0)
            if it is not None and it.checkState() == Qt.Checked:
                pr = it.data(Qt.UserRole)
                if pr:
                    rows.append(pr)
        if not rows:
            QMessageBox.information(self, "先预览", "点「预览」后勾上要改的")
            return
        d = self.rn_dir.text().strip()
        if QMessageBox.question(self, "确认改名",
                                "按预览改 %d 个文件名？重名会自动加 (2)，不会覆盖。"
                                % len(rows)) != QMessageBox.Yes:
            return
        rep = EX.apply_renames(d, rows, self.rn_log.appendPlainText)
        self.rn_log.appendPlainText("改了 %d 个，撤销记录：%s" % (rep["done"], rep["journal"]))
        self.rn_table.setRowCount(0)
        self._rn_list()

    # ---------- 11 垃圾站 ----------
    def _page_trash(self):
        w, v = self._card("垃圾站",
                          "整理时清走的东西都存在目录下的 _FO_Trash 里，没真删。"
                          "可以放回原位（原位有同名会自动改成 (2)），也可以确认后彻底删掉。")
        r1 = QHBoxLayout()
        self.tr_dir = QLineEdit(self.root)
        b_br = QPushButton("浏览")
        b_re = QPushButton("刷新")
        b_re.setObjectName("primary")
        self.tr_combo = QComboBox()
        self.tr_combo.setMinimumWidth(320)
        r1.addWidget(QLabel("目录"))
        r1.addWidget(self.tr_dir, 1)
        for x in (b_br, b_re, self.tr_combo):
            r1.addWidget(x)
        v.addLayout(r1)

        self.tr_info = QLabel("还没刷新")
        self.tr_info.setObjectName("sub")
        v.addWidget(self.tr_info)

        self.tr_table = QTableWidget(0, 4)
        self.tr_table.setHorizontalHeaderLabels(["选择", "文件", "大小", "放回位置"])
        self.tr_table.verticalHeader().setVisible(False)
        self.tr_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.tr_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        v.addWidget(self.tr_table, 1)

        r2 = QHBoxLayout()
        b_back = QPushButton("恢复选中")
        b_back.setObjectName("primary")
        b_all = QPushButton("整批恢复")
        b_del = QPushButton("彻底删除本批")
        b_del.setObjectName("danger")
        b_clear = QPushButton("清空垃圾站")
        b_clear.setObjectName("danger")
        for x in (b_back, b_all, b_del, b_clear):
            r2.addWidget(x)
        r2.addStretch(1)
        v.addLayout(r2)
        self.tr_log = _log_box(80)
        v.addWidget(self.tr_log)
        self.tr_batches = []

        b_br.clicked.connect(lambda: self._pick_into(self.tr_dir))
        b_re.clicked.connect(self._tr_load)
        self.tr_combo.currentIndexChanged.connect(lambda _: self._tr_show())
        b_back.clicked.connect(lambda: self._tr_restore(False))
        b_all.clicked.connect(lambda: self._tr_restore(True))
        b_del.clicked.connect(self._tr_purge)
        b_clear.clicked.connect(self._tr_clear)
        return w

    def _tr_load(self):
        d = self.tr_dir.text().strip()
        if not os.path.isdir(d):
            QMessageBox.warning(self, "路径不对", "目录不存在")
            return
        self.tr_batches = EX.trash_batches(d)
        self.tr_combo.blockSignals(True)
        self.tr_combo.clear()
        for b in self.tr_batches:
            self.tr_combo.addItem("%s ｜ %d 个文件 ｜ %s"
                                  % (b["stamp"], b["files"], C.human_size(b["bytes"])))
        self.tr_combo.blockSignals(False)
        if not self.tr_batches:
            self.tr_table.setRowCount(0)
            self.tr_info.setText("这个目录没有垃圾站批次")
            return
        self.tr_combo.setCurrentIndex(0)
        self._tr_show()

    def _tr_show(self):
        i = self.tr_combo.currentIndex()
        t = self.tr_table
        t.setRowCount(0)
        if i < 0 or i >= len(self.tr_batches):
            return
        b = self.tr_batches[i]
        root = self.tr_dir.text().strip()
        rows = EX.batch_files(root, b["stamp"])
        for it in rows:
            r = t.rowCount()
            t.insertRow(r)
            ck = _ck("", False)
            ck.setData(Qt.UserRole, it["rel"])
            t.setItem(r, 0, ck)
            t.setItem(r, 1, QTableWidgetItem(it["rel"]))
            t.setItem(r, 2, QTableWidgetItem(C.human_size(it["size"])))
            t.setItem(r, 3, QTableWidgetItem(it["back"]))
        self.tr_info.setText("批次 %s ｜ %d 个文件 ｜ %s ｜ %s"
                             % (b["stamp"], b["files"], C.human_size(b["bytes"]), b["time"]))

    def _tr_restore(self, whole):
        i = self.tr_combo.currentIndex()
        if i < 0:
            QMessageBox.information(self, "先刷新", "点「刷新」")
            return
        root = self.tr_dir.text().strip()
        b = self.tr_batches[i]
        rels = None
        if not whole:
            rels = []
            for r in range(self.tr_table.rowCount()):
                it = self.tr_table.item(r, 0)
                if it is not None and it.checkState() == Qt.Checked:
                    rels.append(it.data(Qt.UserRole))
            if not rels:
                QMessageBox.information(self, "没勾", "先勾上要放回的")
                return
        rep = EX.restore_batch(root, b["stamp"], rels)
        self.tr_log.appendPlainText("放回 %d 个文件" % rep["restored"])
        for e in rep["errors"][:6]:
            self.tr_log.appendPlainText("  ! " + e)
        self._tr_load()

    def _tr_purge(self):
        i = self.tr_combo.currentIndex()
        if i < 0:
            return
        b = self.tr_batches[i]
        if QMessageBox.question(self, "彻底删除",
                                "批次 %s 里的 %d 个文件会被永久删除，无法恢复。确定？"
                                % (b["stamp"], b["files"])) != QMessageBox.Yes:
            return
        EX.purge_batch(self.tr_dir.text().strip(), b["stamp"])
        self.tr_log.appendPlainText("已彻底删除批次 %s" % b["stamp"])
        self._tr_load()

    def _tr_clear(self):
        if not self.tr_batches:
            QMessageBox.information(self, "空的", "没有批次可清")
            return
        n = sum(b["files"] for b in self.tr_batches)
        if QMessageBox.question(self, "清空垃圾站",
                                "所有 %d 批、共 %d 个文件会永久删除，无法恢复。确定？"
                                % (len(self.tr_batches), n)) != QMessageBox.Yes:
            return
        EX.purge_all(self.tr_dir.text().strip())
        self.tr_log.appendPlainText("垃圾站已清空")
        self._tr_load()


def _ck(text, checked=True):
    it = QTableWidgetItem(text)
    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
    it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
    return it


def _ts(t):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    except (ValueError, OSError):
        return ""

