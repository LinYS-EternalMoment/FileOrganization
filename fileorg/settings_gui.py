"""设置窗口：外观、功能、操作与安全、分类规则、协议。"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import __version__
from . import agreement as AG
from . import common as C

LIGHT_QSS = """
QMainWindow, QWidget { background: #f5f6f8; color: #1f2937; }
QLabel { color: #1f2937; }
QRadioButton, QCheckBox { color: #1f2937; }
QTreeWidget { color: #1f2937; }
QTreeWidget::item { color: #1f2937; }
QTableWidget { color: #1f2937; }
QTextBrowser, QPlainTextEdit { color: #1f2937; }
QLineEdit { background: #ffffff; border: 1px solid #dfe3e8; border-radius: 6px;
            padding: 5px 8px; color: #1f2937; }
QStatusBar { background: #eef1f6; color: #4b5563; }
QLabel#title { font-size: 19px; font-weight: 700; color: #111827; }
QLabel#sub { color: #6b7280; font-size: 12px; }
QFrame#card { background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px; }
QPushButton { background: #ffffff; border: 1px solid #dfe3e8; border-radius: 7px;
              padding: 6px 12px; color: #1f2937; }
QPushButton:hover { background: #f0f4ff; border-color: #b9caf7; }
QPushButton#primary { background: #2f6fed; border: 1px solid #2f6fed; color: white;
                      font-weight: 600; }
QPushButton#primary:hover { background: #2a63d4; }
QPushButton#danger { color: #b91c1c; }
QTreeWidget, QTableWidget, QTextBrowser, QPlainTextEdit {
    background: #ffffff; border: 1px solid #e5e7eb; border-radius: 8px;
    selection-background-color: #dbe7ff; selection-color: #111827; }
QHeaderView::section { background: #f3f5f9; border: none; padding: 6px;
                       border-bottom: 1px solid #e5e7eb; color: #4b5563; }
QTabWidget::pane { border: 1px solid #e5e7eb; border-radius: 8px; background: #ffffff; }
QTabBar::tab { background: #eef1f6; padding: 7px 16px; border-top-left-radius: 8px;
               border-top-right-radius: 8px; margin-right: 2px; color: #4b5563; }
QTabBar::tab:selected { background: #ffffff; color: #1f2937; font-weight: 600; }
QProgressBar { border: none; background: #e5e7eb; border-radius: 4px; height: 8px;
               text-align: center; }
QProgressBar::chunk { background: #2f6fed; border-radius: 4px; }
"""

DARK_QSS = """
QMainWindow, QWidget { background: #0f141c; color: #e5e9f0; }
QLabel { color: #e5e9f0; }
QLabel#title { font-size: 19px; font-weight: 700; color: #f8fafc; }
QLabel#sub { color: #94a3b8; font-size: 12px; }
QRadioButton, QCheckBox { color: #e5e9f0; }
QFrame#card { background: #161d27; border: 1px solid #24303f; border-radius: 10px; }
QPushButton { background: #1b2431; border: 1px solid #2b3a4b; border-radius: 7px;
              padding: 6px 12px; color: #e5e9f0; }
QPushButton:hover { background: #22303f; border-color: #3b597c; }
QPushButton#primary { background: #3b82f6; border: 1px solid #3b82f6; color: #ffffff;
                      font-weight: 600; }
QPushButton#primary:hover { background: #2f6fe0; }
QPushButton#danger { color: #f87171; }
QLineEdit { background: #121a24; border: 1px solid #2b3a4b; border-radius: 6px;
            padding: 5px 8px; color: #e5e9f0; }
QTreeWidget, QTableWidget, QTextBrowser, QPlainTextEdit {
    background: #121a24; color: #e5e9f0; border: 1px solid #24303f; border-radius: 8px;
    selection-background-color: #1d4ed8; selection-color: #ffffff; }
QTreeWidget::item { color: #e5e9f0; }
QHeaderView::section { background: #18222e; border: none; padding: 6px;
                       border-bottom: 1px solid #24303f; color: #94a3b8; }
QTabWidget::pane { border: 1px solid #24303f; border-radius: 8px; background: #121a24; }
QTabBar::tab { background: #18222e; padding: 7px 16px; border-top-left-radius: 8px;
               border-top-right-radius: 8px; margin-right: 2px; color: #94a3b8; }
QTabBar::tab:selected { background: #121a24; color: #f1f5f9; font-weight: 600; }
QStatusBar { background: #121a24; color: #94a3b8; }
QProgressBar { border: none; background: #1e2937; border-radius: 4px; height: 8px;
               text-align: center; color: #cbd5e1; }
QProgressBar::chunk { background: #3b82f6; border-radius: 4px; }
QComboBox, QSpinBox { background: #121a24; border: 1px solid #2b3a4b; border-radius: 6px;
                      padding: 4px 8px; color: #e5e9f0; }
"""


def palette(dark=False):
    p = QPalette()
    if dark:
        pairs = [(QPalette.Window, "#0f141c"), (QPalette.WindowText, "#e5e9f0"),
                 (QPalette.Base, "#121a24"), (QPalette.AlternateBase, "#161f2b"),
                 (QPalette.Text, "#e5e9f0"), (QPalette.Button, "#1b2431"),
                 (QPalette.ButtonText, "#e5e9f0"), (QPalette.ToolTipBase, "#1b2431"),
                 (QPalette.ToolTipText, "#e5e9f0"), (QPalette.Highlight, "#1d4ed8"),
                 (QPalette.HighlightedText, "#ffffff"), (QPalette.PlaceholderText, "#7c8aa0")]
    else:
        pairs = [(QPalette.Window, "#f5f6f8"), (QPalette.WindowText, "#1f2937"),
                 (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, "#f7f9fc"),
                 (QPalette.Text, "#1f2937"), (QPalette.Button, "#ffffff"),
                 (QPalette.ButtonText, "#1f2937"), (QPalette.ToolTipBase, "#ffffff"),
                 (QPalette.ToolTipText, "#1f2937"), (QPalette.Highlight, "#dbe7ff"),
                 (QPalette.HighlightedText, "#111827"), (QPalette.PlaceholderText, "#9ca3af")]
    for role, color in pairs:
        p.setColor(role, QColor(color))
    return p


def qss(dark=False):
    return DARK_QSS if dark else LIGHT_QSS


def is_dark(cfg=None):
    cfg = cfg or C.load_config()
    return cfg.get("ui", {}).get("theme", "light") == "dark"


class SettingsDialog(QDialog):
    def __init__(self, parent, cfg):
        QDialog.__init__(self, parent)
        self.cfg = cfg
        self.setWindowTitle("设置")
        self.resize(660, 540)
        self.setStyleSheet(qss(is_dark(cfg)))
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        tabs = QTabWidget()
        v.addWidget(tabs, 1)
        ui = cfg.setdefault("ui", {})
        safe = cfg.setdefault("safe", {})

        # 外观
        w1 = QWidget()
        f1 = QFormLayout(w1)
        f1.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.theme = QComboBox()
        self.theme.addItems(["浅色", "深色"])
        self.theme.setFixedWidth(180)
        self.theme.setCurrentIndex(1 if ui.get("theme") == "dark" else 0)
        self.font = QSpinBox()
        self.font.setRange(10, 20)
        self.font.setValue(int(ui.get("font_size", 13)))
        self.compact = QCheckBox("紧凑行高（一屏看更多文件）")
        self.compact.setChecked(bool(ui.get("compact")))
        f1.addRow("主题", self.theme)
        f1.addRow("字号", self.font)
        f1.addRow("", self.compact)
        tabs.addTab(w1, "外观")

        # 功能
        w2 = QWidget()
        f2 = QFormLayout(w2)
        f2.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.mode = QComboBox()
        self.mode.addItems(["本地算法（核心）", "AI 智能"])
        self.mode.setCurrentIndex(1 if cfg.get("mode") == "ai" else 0)
        self.junk = QCheckBox("整理时顺便清理垃圾文件")
        self.junk.setChecked(bool(cfg.get("clean_junk_default", True)))
        self.fine = QCheckBox("做细节微调（耗时更长，但更整齐）")
        self.fine.setChecked(bool(cfg.get("fine_default", True)))
        self.maxrw = QSpinBox()
        self.maxrw.setRange(1, 64)
        self.maxrw.setValue(int(cfg.get("max_rewrite_mb", 4)))
        self.maxrw.setSuffix(" MB")
        self.ai_btn = QPushButton("打开 AI 接口设置…")
        self.mode.setFixedWidth(180)
        f2.addRow("默认中枢", self.mode)
        f2.addRow("", self.junk)
        f2.addRow("", self.fine)
        f2.addRow("依赖分析单文件上限", self.maxrw)
        f2.addRow("AI", self.ai_btn)
        tabs.addTab(w2, "功能")

        # 操作 / 安全
        w3 = QWidget()
        f3 = QFormLayout(w3)
        f3.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        self.confirm = QComboBox()
        self.confirm.addItems(["每个危险操作都问", "合并成一次问", "不问（不推荐）"])
        self.confirm.setCurrentIndex({"item": 0, "once": 1, "never": 2}.get(
            ui.get("confirm", "item"), 0))
        self.preview = QCheckBox("没预览过计划就不许执行")
        self.preview.setChecked(bool(ui.get("preview_first", True)))
        self.showdanger = QCheckBox("计划表里高亮危险行")
        self.showdanger.setChecked(bool(ui.get("show_danger", True)))
        self.maxops = QSpinBox()
        self.maxops.setRange(50, 100000)
        self.maxops.setValue(int(safe.get("max_ops", 3000)))
        self.automax = QSpinBox()
        self.automax.setRange(20, 5000)
        self.automax.setValue(int(safe.get("auto_max_moves", 300)))
        self.blocksys = QCheckBox("禁止整理系统盘根 / Windows / Program Files / 用户目录根")
        self.blocksys.setChecked(bool(safe.get("block_system", True)))
        self.confirm.setFixedWidth(200)
        f3.addRow("危险操作确认", self.confirm)
        f3.addRow("", self.preview)
        f3.addRow("", self.showdanger)
        f3.addRow("单次计划最大步数", self.maxops)
        f3.addRow("自动整理单次最多移动", self.automax)
        f3.addRow("", self.blocksys)
        tabs.addTab(w3, "操作与安全")

        # 分类规则
        w4 = QWidget()
        v4 = QVBoxLayout(w4)
        tip = QLabel("分类规则决定每个文件算哪一类、往哪个目录里放。改完保存，下次扫描就按新的来。"
                     "扩展名逗号或空格分隔，不用带点。删光某一行会把那些扩展名归到「其他」。")
        tip.setWordWrap(True)
        tip.setObjectName("sub")
        v4.addWidget(tip)
        self.rules_table = QTableWidget(0, 2)
        self.rules_table.setHorizontalHeaderLabels(["分类目录名", "扩展名"])
        self.rules_table.verticalHeader().setVisible(False)
        hh = self.rules_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        v4.addWidget(self.rules_table, 1)
        rbar = QHBoxLayout()
        b_add = QPushButton("加一行")
        b_del = QPushButton("删除选中")
        b_def = QPushButton("恢复默认")
        for b in (b_add, b_del, b_def):
            rbar.addWidget(b)
        rbar.addStretch(1)
        v4.addLayout(rbar)
        self._fill_rules(cfg.get("rules") or C.default_rules())
        tabs.addTab(w4, "分类规则")

        # 协议
        w5 = QWidget()
        v5 = QVBoxLayout(w5)
        lb = QLabel("《使用协议与免责声明》")
        lb.setStyleSheet("font-weight:700")
        v5.addWidget(lb)
        from PySide6.QtWidgets import QTextBrowser
        tb = QTextBrowser()
        tb.setPlainText(AG.BODY)
        v5.addWidget(tb, 1)
        v5.addWidget(QLabel("版本 %s" % __version__))
        tabs.addTab(w5, "协议")

        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("保存")
        bb.button(QDialogButtonBox.Save).setObjectName("primary")
        bb.button(QDialogButtonBox.Cancel).setText("取消")
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.ai_btn.clicked.connect(self._ai)
        b_add.clicked.connect(self._rule_add)
        b_del.clicked.connect(self._rule_del)
        b_def.clicked.connect(lambda: self._fill_rules(C.default_rules()))

    # ---------- 分类规则 ----------
    def _fill_rules(self, rows):
        t = self.rules_table
        t.setRowCount(0)
        for row in rows or []:
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                continue
            r = t.rowCount()
            t.insertRow(r)
            t.setItem(r, 0, QTableWidgetItem(str(row[0])))
            t.setItem(r, 1, QTableWidgetItem(str(row[1])))

    def _rule_add(self):
        r = self.rules_table.rowCount()
        self.rules_table.insertRow(r)
        self.rules_table.setItem(r, 0, QTableWidgetItem("新分类"))
        self.rules_table.setItem(r, 1, QTableWidgetItem(""))
        self.rules_table.editItem(self.rules_table.item(r, 0))

    def _rule_del(self):
        rows = sorted({i.row() for i in self.rules_table.selectedItems()}, reverse=True)
        for r in rows:
            self.rules_table.removeRow(r)

    def _rules_out(self):
        out = []
        for r in range(self.rules_table.rowCount()):
            a = self.rules_table.item(r, 0)
            b = self.rules_table.item(r, 1)
            name = (a.text() if a else "").strip()
            if not name:
                continue
            out.append([name, (b.text() if b else "").strip()])
        return out

    def _ai(self):
        self.accept()
        p = self.parent()
        if p is not None and hasattr(p, "ai_settings"):
            p.ai_settings()

    def save(self):
        ui = self.cfg.setdefault("ui", {})
        safe = self.cfg.setdefault("safe", {})
        ui["theme"] = "dark" if self.theme.currentIndex() == 1 else "light"
        ui["font_size"] = self.font.value()
        ui["compact"] = self.compact.isChecked()
        ui["confirm"] = ["item", "once", "never"][self.confirm.currentIndex()]
        ui["preview_first"] = self.preview.isChecked()
        ui["show_danger"] = self.showdanger.isChecked()
        safe["max_ops"] = self.maxops.value()
        safe["auto_max_moves"] = self.automax.value()
        safe["block_system"] = self.blocksys.isChecked()
        self.cfg["mode"] = "ai" if self.mode.currentIndex() == 1 else "local"
        self.cfg["clean_junk_default"] = self.junk.isChecked()
        self.cfg["fine_default"] = self.fine.isChecked()
        self.cfg["max_rewrite_mb"] = self.maxrw.value()
        self.cfg["rules"] = self._rules_out()
        C.save_config(self.cfg)
        self.accept()
