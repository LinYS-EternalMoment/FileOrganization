"""GUI 模式（Qt）：快捷命令与集成命令都在顶部，点工具 → 点文件夹 → 生效。"""
import os
import sys
import time

from PySide6.QtCore import Qt, QThread, Signal, QSize, QLockFile
from PySide6.QtGui import QAction, QFont, QIcon, QColor, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                               QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QButtonGroup, QFileDialog, QTreeWidget,
                               QTreeWidgetItem, QTabWidget, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QPlainTextEdit,
                               QProgressBar, QSplitter, QMessageBox, QDialog,
                               QLineEdit, QFormLayout, QDialogButtonBox, QAbstractItemView,
                               QHeaderView, QFrame, QWidget as W)

from . import __version__
from . import agreement as AG
from . import common as C
from . import core as CORE
from . import extras as EX
from . import score as S
from . import settings_gui as SG


# ---------------- 后台任务 ----------------
class Worker(QThread):
    log = Signal(str)
    prog = Signal(int, int, str)
    done = Signal(str)
    fail = Signal(str)
    call = Signal(object)

    def __init__(self, fn):
        QThread.__init__(self)
        self.fn = fn

    def run(self):
        try:
            self.fn()
        except Exception as e:
            self.fail.emit(str(e))
        finally:
            self.done.emit("")


class App(QMainWindow):
    def __init__(self, root=None):
        QMainWindow.__init__(self)
        self.cfg = C.load_config()
        self.hub = CORE.Hub(root or self._init_root(), cfg=self.cfg)
        self.hub.log = self.log
        self.hub.progress = self.progress
        self.worker = None
        self.plan = None
        self.last_result = {}
        self.setWindowTitle("File organization %s" % __version__)
        self.resize(1240, 800)
        self.setAcceptDrops(True)
        self.apply_style()
        self._build()
        if self.hub.root and os.path.isdir(self.hub.root):
            self.scan_async()
        if not AG.accepted():
            self.log("提示：" + AG.SHORT)
            self.log("完整条款在「设置 → 协议」或「关于」里，点「我已阅读，全部接受」即记录同意。")

    # ---------- 样式 ----------
    def apply_style(self):
        ui = self.cfg.get("ui", {})
        dark = ui.get("theme") == "dark"
        app = QApplication.instance()
        if app:
            app.setPalette(SG.palette(dark))
            f = app.font()
            f.setPointSize(int(ui.get("font_size", 13)))
            app.setFont(f)
        self.setStyleSheet(SG.qss(dark))
        rh = 22 if ui.get("compact") else 28
        if hasattr(self, "tree"):
            self.tree.setStyleSheet("QTreeWidget::item{height:%dpx}" % rh)

    # ---------- 界面 ----------
    def _init_root(self):
        d = self.cfg.get("last_dir")
        if d and os.path.isdir(d):
            return d
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
        return desk if os.path.isdir(desk) else os.path.expanduser("~")

    def _build(self):
        central = W()
        self.setCentralWidget(central)
        lay = QVBoxLayout(central)
        lay.setContentsMargins(14, 12, 14, 8)
        lay.setSpacing(8)

        # 标题栏
        head = QHBoxLayout()
        t = QLabel("File organization")
        t.setObjectName("title")
        head.addWidget(t)
        head.addSpacing(12)
        self.mode_local = QRadioButton("本地算法")
        self.mode_ai = QRadioButton("AI 智能")
        grp = QButtonGroup(self)
        grp.addButton(self.mode_local)
        grp.addButton(self.mode_ai)
        (self.mode_ai if self.cfg.get("mode") == "ai" else self.mode_local).setChecked(True)
        head.addWidget(QLabel("中枢："))
        head.addWidget(self.mode_local)
        head.addWidget(self.mode_ai)
        self.mode_local.toggled.connect(self._mode_changed)
        head.addStretch(1)
        b_tool = QPushButton("工具箱")
        b_tool.clicked.connect(self.toolbox)
        head.addWidget(b_tool)
        b_set = QPushButton("设置")
        b_set.clicked.connect(self.settings)
        head.addWidget(b_set)
        b_aicfg = QPushButton("AI 设置")
        b_aicfg.clicked.connect(self.ai_settings)
        head.addWidget(b_aicfg)
        b_about = QPushButton("关于")
        b_about.clicked.connect(self.about)
        head.addWidget(b_about)
        lay.addLayout(head)

        sub = QLabel("扫描 → 粗整理 → 细节微调 → 前后整洁度；自动识别工程与被引用文件，搬迁时同步改路径")
        sub.setObjectName("sub")
        lay.addWidget(sub)

        self.stat_line = QLabel("把文件夹拖到窗口里也能开始")
        self.stat_line.setObjectName("sub")
        lay.addWidget(self.stat_line)

        # 集成命令
        r1 = QHBoxLayout()
        r1.addWidget(self._tag("集成命令"))
        for text, cmd in [("一键整理", ":tidy"), ("安全整理", ":safe"), ("开发目录", ":dev"),
                          ("媒体归档", ":media"), ("文档归档", ":docs"),
                          ("体检评分", ":audit"), ("全流程", ":full")]:
            b = QPushButton(text)
            if cmd in (":tidy", ":full"):
                b.setObjectName("primary")
            b.clicked.connect(lambda _=False, c=cmd: self.integrated(c))
            r1.addWidget(b)
        r1.addStretch(1)
        lay.addLayout(r1)

        # 快捷命令
        r2 = QHBoxLayout()
        r2.addWidget(self._tag("快捷命令"))
        for text, cmd in [("按类型归类", "!cat"), ("移动匹配文件", "!mv"),
                          ("重命名乱名目录", "!rename"), ("修正扩展名", "!fixext"),
                          ("查重复文件", "!dedup"), ("只清垃圾", "!junk")]:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, c=cmd: self.quick(c))
            r2.addWidget(b)
        r2.addSpacing(10)
        b_pick = QPushButton("选择文件夹")
        b_pick.clicked.connect(self.choose_root)
        r2.addWidget(b_pick)
        b_scan = QPushButton("扫描")
        b_scan.clicked.connect(self.scan_async)
        r2.addWidget(b_scan)
        b_plan = QPushButton("生成计划")
        b_plan.clicked.connect(lambda: self.plan_async())
        r2.addWidget(b_plan)
        b_run = QPushButton("执行")
        b_run.setObjectName("primary")
        b_run.clicked.connect(self.apply_click)
        r2.addWidget(b_run)
        b_undo = QPushButton("撤销上次")
        b_undo.clicked.connect(self.undo_click)
        r2.addWidget(b_undo)
        b_rep = QPushButton("导出报告")
        b_rep.clicked.connect(self.export_report)
        r2.addWidget(b_rep)
        r2.addStretch(1)
        lay.addLayout(r2)

        # 主体
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split, 1)

        left = QFrame()
        left.setObjectName("card")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(6, 6, 6, 6)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["名称", "类型", "大小", "状态"])
        self.tree.setColumnWidth(0, 320)
        self.tree.setColumnWidth(1, 78)
        self.tree.setColumnWidth(2, 78)
        self.tree.header().setStretchLastSection(True)
        self.tree.setAlternatingRowColors(False)
        self.tree.itemDoubleClicked.connect(self.open_item)
        self.tree.setRootIsDecorated(True)
        lv.addWidget(self.tree)
        split.addWidget(left)

        right = QTabWidget()
        self.tabs = right
        self.tab_plan = QTableWidget(0, 4)
        self.tab_plan.setHorizontalHeaderLabels(["操作", "对象 → 去向", "理由", "风险"])
        self.tab_plan.verticalHeader().setVisible(False)
        self.tab_plan.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab_plan.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.tab_plan.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Interactive)
        hh.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.tab_plan.setColumnWidth(2, 200)
        right.addTab(self.tab_plan, "整理计划")

        self.tab_score = QTextBrowser()
        right.addTab(self.tab_score, "评分")

        self.tab_log = QPlainTextEdit()
        self.tab_log.setReadOnly(True)
        right.addTab(self.tab_log, "日志")
        split.addWidget(right)
        split.setSizes([620, 620])

        # 状态栏
        bar = self.statusBar()
        self.pb = QProgressBar()
        self.pb.setFixedWidth(220)
        self.pb.setValue(0)
        bar.addWidget(self.pb)
        self.status = QLabel("就绪")
        bar.addWidget(self.status, 1)

    def _tag(self, text):
        lb = QLabel(text)
        lb.setObjectName("sub")
        lb.setFixedWidth(60)
        return lb

    # ---------- 基础 ----------
    def log(self, msg):
        self._on_log(msg)

    def progress(self, i, n, msg):
        self._on_prog(i, n, msg)

    def _mode_changed(self):
        self.cfg["mode"] = "ai" if self.mode_ai.isChecked() else "local"
        self.hub.mode = self.cfg["mode"]
        C.save_config(self.cfg)
        self.log("中枢切换为：%s" % ("AI 智能" if self.cfg["mode"] == "ai" else "本地算法"))

    def set_busy(self, busy):
        self.setEnabled(not busy)
        if not busy:
            self.setEnabled(True)

    def run_job(self, fn, label="完成"):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "稍等", "上一个任务还在跑")
            return
        self.worker = Worker(fn)
        self.worker.log.connect(self._on_log)
        self.worker.prog.connect(self._on_prog)
        self.worker.done.connect(lambda _: self.status.setText(label))
        self.worker.done.connect(lambda _: self.pb.setValue(100))
        self.worker.fail.connect(self._on_fail)
        self.worker.call.connect(self._on_call)
        self.hub.log = self.worker.log.emit
        self.hub.progress = self.worker.prog.emit
        self.pb.setValue(0)
        self.status.setText(label + "…")
        self.worker.start()

    def _on_log(self, m):
        self.tab_log.appendPlainText(str(m))

    def _on_prog(self, i, n, msg):
        self.pb.setValue(int(100.0 * i / max(1, n)))
        self.status.setText(str(msg)[:90])

    def _on_fail(self, msg):
        self.tab_log.appendPlainText("出错：%s" % msg)
        QMessageBox.critical(self, "出错", msg)

    def _on_call(self, fn):
        try:
            fn()
        except Exception as e:
            self.tab_log.appendPlainText("界面更新失败：%s" % e)

    # ---------- 扫描 ----------
    def _guard_root(self, d):
        """系统目录不给整体整理：路径判断在 common 里，风格是"拒绝 + 说清楚"。"""
        if self.cfg.get("safe", {}).get("block_system", True) and C.is_system_path(d):
            QMessageBox.warning(self, "这个位置不建议整理",
                                "「%s」是系统盘根 / Windows / Program Files / 用户目录这类位置，\n"
                                "整体整理风险太高，已被拦下。请选它下面的具体文件夹。" % d)
            return False
        return True

    def choose_root(self):
        d = QFileDialog.getExistingDirectory(self, "选择要整理的文件夹", self.hub.root)
        if d and self._guard_root(d):
            self.hub = CORE.Hub(os.path.abspath(d), cfg=self.cfg)
            self.hub.mode = self.cfg.get("mode", "local")
            self.status.setText(d)
            self.scan_async()

    def scan_async(self):
        hub = self.hub
        if not self._guard_root(hub.root):
            return
        self.plan_viewed = False

        def job():
            res = hub.scan()
            core = hub.describe()
            ev = S.evaluate([(i.rel, i.cat, i.size) for i in res.items], res.dirs,
                            junk_count=len(res.junk))
            self.worker.log.emit(res.summary())
            self.worker.log.emit(core)
            self.worker.call.emit(lambda: self.fill_tree(res))
            self.worker.call.emit(lambda: self.show_stats(res))
            self.worker.call.emit(lambda: self.show_score(ev, None))

        self.run_job(job, "扫描完成")

    def show_stats(self, res):
        total = sum(i.size for i in res.items)
        linked = 0
        try:
            linked = len(self.hub.graph.linked()) if self.hub.graph else 0
        except Exception:
            linked = 0
        dup = sum(1 for it in res.items if it.cat == C.OTHER)
        self.stat_line.setText("文件 %d · 目录 %d · 合计 %s · 垃圾 %d · 工程 %d · 参与引用 %d"
                               % (len(res.items), len(res.dirs), C.human_size(total),
                                  len(res.junk), len(res.projects), linked))
        if dup:
            self.stat_line.setText(self.stat_line.text() + " · 未分类 %d" % dup)

    def fill_tree(self, res):
        self.tree.clear()
        nodes = {res.root: self.tree.invisibleRootItem()}
        for d in sorted(res.dirs):
            parent_rel = os.path.dirname(d)
            parent_abs = os.path.join(res.root, parent_rel) if parent_rel else res.root
            p = nodes.get(parent_abs, self.tree.invisibleRootItem())
            it = QTreeWidgetItem([os.path.basename(d) + "/", "", "", "目录"])
            it.setData(0, Qt.UserRole, os.path.join(res.root, d))
            it.setData(0, Qt.UserRole + 1, True)
            p.addChild(it)
            nodes[os.path.join(res.root, d)] = it
        for f in res.items:
            p = nodes.get(f.parent, self.tree.invisibleRootItem())
            state = "工程保护" if f.protected else (
                "参与引用" if self._linked(f.path) else "")
            it = QTreeWidgetItem([f.name, f.cat, C.human_size(f.size), state])
            it.setData(0, Qt.UserRole, f.path)
            it.setToolTip(0, f.rel)
            p.addChild(it)
        self.tree.expandToDepth(0)

    def _linked(self, path):
        try:
            return bool(self.hub.graph and self.hub.graph.referrers_of(path))
        except Exception:
            return False

    def show_score(self, before, after):
        lines = ["<h3>整理前整洁度 %.1f / 100 &nbsp;&nbsp;%s</h3>"
                 % (before["total"], S.grade(before["total"]))]
        lines.append("<table cellspacing=0 cellpadding=6 width=560>")
        rows = [("指标", "整理前", "整理后", "权重")]
        for k in S.WEIGHTS:
            rows.append((k, "%.1f" % before["parts"][k],
                         "%.1f" % after["parts"][k] if after else "—", str(S.WEIGHTS[k])))
        for i, r in enumerate(rows):
            style = "background:#f3f5f9;font-weight:600" if i == 0 else ""
            lines.append("<tr style='%s'>" % style)
            for j, cell in enumerate(r):
                lines.append("<td width=%d>%s</td>" % (110 if j else 120, cell))
            lines.append("</tr>")
        lines.append("</table>")
        if after:
            delta = after["total"] - before["total"]
            color = "#0f9d58" if delta >= 0 else "#b91c1c"
            lines.append("<p style='font-size:15px'>整理后整洁度 <b>%.1f</b> / 100 &nbsp;%s"
                         " &nbsp;&nbsp;<span style='color:%s'>%+.1f</span></p>"
                         % (after["total"], S.grade(after["total"]), color, delta))
        self.tab_score.setHtml("".join(lines))

    # ---------- 计划 ----------
    def plan_async(self, mode=None, options=None, root=None):
        self.plan_viewed = False
        mode = mode or self.cfg.get("mode", "local")
        target = root or self.hub.root
        hub = self.hub
        if os.path.normcase(target) != os.path.normcase(hub.root):
            hub = CORE.Hub(target, cfg=self.cfg)
            self.hub = hub

        def job():
            if not hub.res:
                hub.scan()
            plan = hub.make_plan(mode, options)
            self.plan = plan
            self.worker.call.emit(lambda: self.fill_plan(plan))

        what = "AI 智能" if mode == "ai" else "本地算法"
        self.run_job(job, "%s计划就绪" % what)

    def fill_plan(self, plan):
        self.plan_viewed = True
        self.tab_plan.setRowCount(0)
        rows = plan.ops[:4000]
        self.tab_plan.setRowCount(len(rows))
        for i, o in enumerate(rows):
            kind = o["op"]
            if kind == "move":
                what = "%s  →  %s" % (_r(plan.root, o["src"]), _r(plan.root, o["dst"]))
            elif kind == "rename":
                what = "%s  →  %s" % (_r(plan.root, o["path"]), os.path.basename(o["new"]))
            elif kind == "rewrite":
                what = "%s（%d 处引用）" % (_r(plan.root, o["path"]), len(o.get("edits", [])))
            elif kind == "trash":
                what = "%d 个文件移入垃圾站" % len(o["paths"])
            else:
                what = _r(plan.root, o.get("path", ""))
            cells = [_KIND.get(kind, kind), what, o.get("reason", ""),
                     "危险" if o["danger"] else "安全"]
            for j, c in enumerate(cells):
                item = QTableWidgetItem(c)
                if j == 3 and o["danger"]:
                    item.setForeground(QColor("#b91c1c"))
                self.tab_plan.setItem(i, j, item)
        if plan.after:
            self.show_score(plan.before, plan.after)
        self.tab_plan.resizeRowsToContents()
        self.log(plan.summary())

    def apply_click(self):
        plan = self.plan or self.hub.plan
        if not plan:
            QMessageBox.information(self, "提示", "先点“生成计划”")
            return
        safe = self.cfg.get("safe", {})
        ui = self.cfg.get("ui", {})
        if not AG.accepted():
            if QMessageBox.question(self, "使用协议",
                                    AG.SHORT + "\n\n继续即表示我已阅读并同意「设置 → 协议」里的全部条款"
                                    ) != QMessageBox.Yes:
                return
            AG.accept()
        limit = int(safe.get("max_ops", 3000))
        if len(plan.ops) > limit:
            QMessageBox.warning(self, "步数太多",
                                "这次计划有 %d 步，超过安全上限 %d 步。\n"
                                "换个更具体的子目录，或到「设置 → 操作与安全」里调高上限。"
                                % (len(plan.ops), limit))
            return
        if ui.get("preview_first", True) and not getattr(self, "plan_viewed", False):
            if QMessageBox.question(self, "先看一眼计划",
                                    "这批操作还没在「整理计划」页里看过，直接执行？"
                                    ) != QMessageBox.Yes:
                return
        allow = True
        dg = plan.dangerous()
        mode = ui.get("confirm", "item")
        if dg and mode == "never":
            allow = True
        elif dg and mode == "once":
            if QMessageBox.question(self, "确认",
                                    "有 %d 个改动文件内容 / 改名 / 清走文件的操作，全部执行？"
                                    % len(dg)) != QMessageBox.Yes:
                return
        elif dg:
            preview = "\n".join("· %s：%s" % (o["op"], o.get("reason", "")) for o in dg[:10])
            more = "\n……共 %d 个" % len(dg) if len(dg) > 10 else ""
            box = QMessageBox(self)
            box.setWindowTitle("确认危险操作")
            box.setText("以下 %d 个操作有风险（会改内容 / 改名 / 清走文件）：\n\n%s%s\n\n"
                        "是 = 全部执行；否 = 只执行安全部分" % (len(dg), preview, more))
            b_all = box.addButton("全部执行", QMessageBox.YesRole)
            box.addButton("只做安全部分", QMessageBox.NoRole)
            box.addButton("取消", QMessageBox.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked is None or clicked.text() == "取消":
                return
            allow = (clicked is b_all)
        hub = self.hub

        def job():
            rep = hub.apply(allow_danger=allow, plan=plan)
            self.worker.log.emit(rep.summary())
            self.last_result = {"成功步骤": len(rep.done), "跳过": len(rep.skipped),
                                "失败": len(rep.failed), "用时": "%.1fs" % rep.elapsed,
                                "改写前备份": rep.backups}
            if rep.link_check:
                self.last_result["引用自检"] = ("%d 条，正常 %d，可疑 %d"
                                          % (rep.link_check["total"], rep.link_check["ok"],
                                             rep.link_check["bad"]))
            if rep.done:
                res2 = hub.scan()
                after = S.evaluate([(i.rel, i.cat, i.size) for i in res2.items],
                                   res2.dirs, junk_count=len(res2.junk))
                self.worker.call.emit(lambda: self.fill_tree(res2))
                self.worker.call.emit(lambda: self.show_stats(res2))
                self.worker.call.emit(lambda: self.show_score(plan.before, after))

        self.run_job(job, "执行完成")

    def undo_click(self):
        hub = self.hub

        def job():
            r = hub.undo()
            self.worker.log.emit("已回滚 %d 步，清掉空目录 %d 个"
                                 % (r["undone"], r.get("pruned", 0)))
            hub.scan()
            self.worker.call.emit(lambda: self.fill_tree(hub.res))

        self.run_job(job, "撤销完成")

    # ---------- 快捷 / 集成 ----------
    def target_dir(self):
        it = self.tree.currentItem()
        while it is not None:
            path = it.data(0, Qt.UserRole)
            if path and os.path.isdir(path):
                return path
            it = it.parent()
        return self.hub.root

    QUICK_OPTS = {
        "!cat": {"clean_junk": False, "rename_dirs": False, "fine": False},
        "!junk": {"clean_junk": True, "organize": False, "rename_dirs": False,
                  "fix_ext": False, "dedup": False, "tidy_names": False,
                  "link_groups": False, "fine": False},
        "!rename": {"clean_junk": False, "organize": False, "fix_ext": False,
                    "dedup": False, "tidy_names": False},
        "!fixext": {"clean_junk": False, "organize": False, "rename_dirs": False,
                    "dedup": False, "tidy_names": False},
        "!dedup": {"clean_junk": False, "organize": False, "rename_dirs": False,
                   "fix_ext": False, "tidy_names": False},
    }

    def quick(self, cmd):
        target = self.target_dir()
        args = {}
        if cmd == "!mv":
            kw, ok = _ask(self, "移动匹配文件", "文件名包含：")
            if not ok or not kw:
                return
            dest, ok = _ask(self, "移动到", "目标文件夹名：", "收进来的文件")
            if not ok:
                return
            args = {"kw": kw, "dest": dest or "收进来的文件"}
        self.log("对 %s 执行 %s" % (target, cmd))
        cfg = self.cfg

        def job():
            from .planner import quick_plan
            hub = CORE.Hub(target, cfg=cfg)
            hub.log = self.worker.log.emit
            hub.progress = self.worker.prog.emit
            res = hub.scan()
            if cmd in ("!mv", "!cat"):
                plan = quick_plan(res, "mv" if cmd == "!mv" else "cat", args, hub.graph)
            else:
                plan = hub.make_plan("local", self.QUICK_OPTS[cmd])
            hub.plan = plan
            self.hub = hub
            self.plan = plan
            self.worker.call.emit(lambda: self.fill_tree(res))
            self.worker.call.emit(lambda: self.fill_plan(plan))

        self.run_job(job, "快捷命令就绪")

    def integrated(self, cmd):
        target = self.target_dir()
        opts = {
            ":tidy": {"clean_junk": True},
            ":safe": {"clean_junk": True},
            ":dev": {"clean_junk": True, "rename_dirs": False, "min_cluster": 6,
                     "max_bucket": 25},
            ":media": {"clean_junk": False, "rename_dirs": True, "min_cluster": 4,
                       "max_bucket": 20, "fine": False},
            ":docs": {"clean_junk": False, "rename_dirs": True, "min_cluster": 3},
            ":audit": {"clean_junk": True},
            ":full": {"clean_junk": True},
        }.get(cmd, {})
        self.log("对 %s 执行 %s" % (target, cmd))
        mode = self.cfg.get("mode", "local") if cmd == ":tidy" else "local"
        self.plan_async(mode=mode, options=opts, root=target)

    # ---------- 其它 ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p and os.path.isdir(p):
                if not self._guard_root(p):
                    return
                self.hub = CORE.Hub(os.path.abspath(p), cfg=self.cfg)
                self.hub.mode = self.cfg.get("mode", "local")
                self.status.setText(p)
                self.log("拖进来的目录：%s" % p)
                self.scan_async()
                return

    def export_report(self):
        plan = self.plan or self.hub.plan
        if not plan:
            QMessageBox.information(self, "提示", "先「生成计划」，或先跑一次整理")
            return
        d = plan.root if os.path.isdir(plan.root) else os.path.expanduser("~")
        default = os.path.join(d, "整理报告_%s.md" % time.strftime("%Y%m%d-%H%M%S"))
        path = QFileDialog.getSaveFileName(self, "保存整理报告", default,
                                           "Markdown (*.md)")[0]
        if not path:
            return
        text = EX.report_md(plan, self.last_result, __version__)
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            QMessageBox.warning(self, "保存失败", str(e))
            return
        self.log("报告已保存：%s" % path)
        QMessageBox.information(self, "报告已保存", path)

    def open_item(self, item, col):
        path = item.data(0, Qt.UserRole)
        if not path:
            return
        target = path if os.path.isdir(path) else os.path.dirname(path)
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def settings(self):
        dlg = SG.SettingsDialog(self, self.cfg)
        if dlg.exec() == QDialog.Accepted:
            self.cfg = C.load_config()
            self.hub.cfg = self.cfg
            self.apply_style()
            (self.mode_ai if self.cfg.get("mode") == "ai" else self.mode_local).setChecked(True)
            self.log("设置已保存（分类规则也一起生效）")
            self.scan_async()

    def toolbox(self):
        from .toolbox_gui import Toolbox
        dlg = Toolbox(self, self.hub.root or "")
        dlg.exec()

    def ai_settings(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("AI 智能整理设置")
        dlg.resize(560, 240)
        form = QFormLayout(dlg)
        ai = self.cfg.setdefault("ai", {})
        e_url = QLineEdit(ai.get("base_url", ""))
        e_url.setPlaceholderText("https://api.openai.com/v1")
        e_key = QLineEdit(ai.get("api_key", ""))
        e_key.setEchoMode(QLineEdit.Password)
        e_model = QLineEdit(ai.get("model", ""))
        e_model.setPlaceholderText("gpt-4o-mini / qwen-plus / deepseek-chat")
        form.addRow("API 网址", e_url)
        form.addRow("API 密钥", e_key)
        form.addRow("模型名", e_model)
        tip = QLabel("密钥只存在本机配置文件；AI 给出的计划同样要过安全检查，动不了工程文件。")
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        form.addRow(tip)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btn_test = QPushButton("测试连接")
        bb.addButton(btn_test, QDialogButtonBox.ActionRole)
        form.addRow(bb)

        def save():
            ai["base_url"] = e_url.text().strip()
            ai["api_key"] = e_key.text().strip()
            ai["model"] = e_model.text().strip()
            C.save_config(self.cfg)
            self.log("AI 配置已保存")
            dlg.accept()

        def test():
            ai["base_url"] = e_url.text().strip()
            ai["api_key"] = e_key.text().strip()
            ai["model"] = e_model.text().strip()
            C.save_config(self.cfg)
            cfg = self.cfg

            def job():
                from . import ai as AIMOD
                out = AIMOD.ask(cfg, "只回复两个字：可用", "连通性测试")
                self.worker.log.emit("AI 测试成功：%s" % str(out)[:80])
                self.worker.call.emit(lambda: QMessageBox.information(self, "成功", "接口可用"))

            self.run_job(job, "测试结束")

        bb.accepted.connect(save)
        bb.rejected.connect(dlg.reject)
        btn_test.clicked.connect(test)
        dlg.exec()

    def about(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("关于 File organization")
        v = QVBoxLayout(dlg)
        v.setContentsMargins(18, 16, 18, 12)
        head = QLabel("File organization %s" % __version__)
        head.setObjectName("title")
        v.addWidget(head)
        v.addWidget(QLabel("三个中枢：本地算法 / AI 智能 / 你自己（Shell + GUI）\n"
                           "· 扫描 → 粗整理 → 细节微调 → 前后整洁度评分\n"
                           "· 识别软件工程与被引用文件，搬迁时同步改写路径并自检\n"
                           "· 危险操作一律先问你；所有改动可撤销"))
        v.addWidget(QLabel("免责声明"))
        tb = QTextBrowser()
        tb.setMaximumHeight(190)
        tb.setPlainText(AG.SHORT)
        v.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        b_ok = QPushButton("我已阅读，全部接受")
        b_ok.setObjectName("primary")
        bb.addButton(b_ok, QDialogButtonBox.ActionRole)
        v.addWidget(bb)

        def accept():
            AG.accept()
            self.log("已记录协议同意")
            dlg.accept()

        bb.rejected.connect(dlg.reject)
        b_ok.clicked.connect(accept)
        dlg.exec()


_KIND = {"move": "移动", "rename": "改名", "mkdir": "新建", "rewrite": "改路径",
         "trash": "清理", "rmdir": "删空目录"}


def _r(root, p):
    try:
        return os.path.relpath(p, root)
    except Exception:
        return p


def _ask(parent, title, prompt, default=""):
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    v = QVBoxLayout(dlg)
    v.addWidget(QLabel(prompt))
    e = QLineEdit(default)
    v.addWidget(e)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    v.addWidget(bb)
    ok = dlg.exec() == QDialog.Accepted
    return e.text().strip(), ok


def _crash_hook(exe_type, value, tb):
    """崩溃别静悄悄消失：写日志，能弹框就弹框。"""
    import traceback
    text = "".join(traceback.format_exception(exe_type, value, tb))
    path = os.path.join(os.path.dirname(C.config_dir()), "last_error.log")
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n===== %s =====\n%s" % (C.stamp(), text))
    except Exception:
        pass
    try:
        QMessageBox.critical(None, "程序出错了",
                             "已记录到：%s\n\n%s" % (path, text[-1200:]))
    except Exception:
        pass


def run(root=None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setPalette(SG.palette(SG.is_dark()))
    app.setApplicationName("File organization")
    sys.excepthook = _crash_hook
    lock = QLockFile(os.path.join(C.config_dir(), "app.lock"))
    lock.setStaleLockTime(20000)
    if not lock.tryLock(100):
        QMessageBox.information(None, "已经在运行",
                                "File organization 已经开着一个了，切到那个窗口吧。")
        return 0
    win = App(root)
    win._lock = lock
    win.show()
    if "--shot" in sys.argv and sys.argv.index("--shot") + 1 < len(sys.argv):
        shot = sys.argv[sys.argv.index("--shot") + 1]
        import time
        for _ in range(60):
            app.processEvents()
            time.sleep(0.1)
        win.grab().save(shot)
        return 0
    return app.exec()


def _light_palette():
    return SG.palette(False)
