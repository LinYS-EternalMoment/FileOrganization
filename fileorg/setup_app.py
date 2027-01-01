"""安装向导：选路径 → 填 API 密钥（可跳过）→ 自定义勾选 → 安装。也负责卸载。"""
import json
import os
import shutil
import sys
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFileDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QSpinBox, QStackedWidget, QTextBrowser,
                               QVBoxLayout, QWidget, QFrame)

from fileorg import __version__, agent, agreement as AG, common as C, deepclean as DC, winutil as W

NAME = "File organization"
UNINST_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\FileOrganization"
APP_KEY = r"Software\FileOrganization"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LAYERS = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
UNITS = [("分钟", 1), ("小时", 60), ("天", 1440)]
TRIGGERS = [("create", "新建文件"), ("modify", "修改（替换）文件"), ("delete", "删除文件")]


def payload_dir():
    base = getattr(sys, "_MEIPASS", "")
    if base:
        p = os.path.join(base, "payload")
        if os.path.isdir(p):
            return p
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "dist")


def default_dir():
    base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    return os.path.join(base, "Programs", NAME)


def _log(path, msg):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
    except OSError:
        pass


# ---------------- 安装 ----------------
class Installer(object):
    def __init__(self, st):
        self.st = st
        self.dir = st["dir"]
        self.exe = os.path.join(self.dir, "FileOrganization.exe")
        self.cli = os.path.join(self.dir, "FileOrganization-cli.exe")
        self.target_dir = st["dir"]
        self.steps = []

    def log(self, msg):
        self.steps.append(msg)

    def copy_files(self):
        src = payload_dir()
        os.makedirs(self.dir, exist_ok=True)
        for name in ("FileOrganization.exe", "FileOrganization-cli.exe"):
            p = os.path.join(src, name)
            if not os.path.exists(p):
                raise RuntimeError("安装包缺少 %s" % name)
            shutil.copy2(p, os.path.join(self.dir, name))
        self.log("程序文件已复制到 %s" % self.dir)
        # 卸载器 = 安装包自己
        me = os.path.abspath(sys.argv[0])
        if me.lower().endswith(".exe"):
            try:
                shutil.copy2(me, os.path.join(self.dir, "uninstall.exe"))
                self.log("卸载程序已就位")
            except OSError:
                pass

    def write_config(self):
        cfg = C.load_config()
        if self.st["api_key"]:
            cfg["ai"]["api_key"] = self.st["api_key"]
        if self.st["api_base"]:
            cfg["ai"]["base_url"] = self.st["api_base"]
        if self.st.get("agreed"):
            cfg["agreement_accepted"] = True
            cfg["agreement_time"] = C.stamp()
        C.save_config(cfg)
        self.log("AI 密钥%s" % ("已写入" if self.st["api_key"] else "先跳过，可在应用里再填"))
        if self.st.get("agreed"):
            self.log("安装时已同意协议（%s）" % C.stamp())

    def write_agent(self):
        cfg = agent.load()
        clean = self.st["clean"]
        tidy = self.st["tidy"]
        cfg["clean"]["on"] = clean["on"]
        cfg["clean"]["minutes"] = clean["minutes"] * clean["unit"]
        cfg["clean"]["items"] = clean["items"]
        cfg["tidy"]["on"] = tidy["on"] or bool(tidy["triggers"])
        cfg["tidy"]["minutes"] = tidy["minutes"] * tidy["unit"] if tidy["on"] else 0
        cfg["tidy"]["triggers"] = tidy["triggers"]
        cfg["tidy"]["roots"] = tidy["roots"]
        agent.save(cfg)
        self.log("自动任务配置已写入")

    def shortcuts(self):
        if self.st["desktop"]:
            ok, _ = W.create_shortcut(os.path.join(W.desktop_dir(), NAME + ".lnk"),
                                      self.exe, "", self.dir, self.exe, "文件整理工具")
            self.log("桌面快捷方式：%s" % ("OK" if ok else "失败"))
        if self.st["startmenu"]:
            ok, _ = W.create_shortcut(os.path.join(W.start_menu_dir(), NAME + ".lnk"),
                                      self.exe, "", self.dir, self.exe, "文件整理工具")
            self.log("开始菜单：%s" % ("OK" if ok else "失败"))

    def registry(self):
        if not self.st["reg"]:
            return
        size_kb = int(sum(os.path.getsize(os.path.join(self.dir, f))
                          for f in os.listdir(self.dir) if f.endswith(".exe")) / 1024)
        try:
            W.reg_set("HKCU", APP_KEY, "InstallDir", self.dir)
            W.reg_set("HKCU", APP_KEY, "Version", __version__)
            W.reg_set("HKCU", UNINST_KEY, "DisplayName", NAME)
            W.reg_set("HKCU", UNINST_KEY, "DisplayVersion", __version__)
            W.reg_set("HKCU", UNINST_KEY, "Publisher", "FileOrganization")
            W.reg_set("HKCU", UNINST_KEY, "InstallLocation", self.dir)
            W.reg_set("HKCU", UNINST_KEY, "DisplayIcon", self.exe)
            W.reg_set("HKCU", UNINST_KEY, "EstimatedSize", size_kb, 4)
            W.reg_set("HKCU", UNINST_KEY, "UninstallString",
                      '"%s" --uninstall' % os.path.join(self.dir, "uninstall.exe"))
            self.log("注册表项已写入（含卸载登记）")
        except OSError as e:
            self.log("注册表写入失败：%s" % e)

    def admin_flag(self):
        try:
            if self.st["admin"]:
                W.reg_set("HKCU", LAYERS, self.exe, "~ RUNASADMIN")
                self.log("已设为每次以管理员身份运行")
            else:
                try:
                    import winreg
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS, 0,
                                        winreg.KEY_SET_VALUE) as k:
                        winreg.DeleteValue(k, self.exe)
                        self.log("已取消管理员运行标记")
                except OSError:
                    pass
        except OSError as e:
            self.log("管理员标记失败：%s" % e)

    def context_menu(self):
        if not self.st["menu"]:
            return
        for base in (r"Software\Classes\*\shell\FileOrganization",
                     r"Software\Classes\Directory\shell\FileOrganization"):
            try:
                W.reg_set("HKCU", base, "", "用 File organization 整理")
                W.reg_set("HKCU", base + r"\command", "", '"%s" "%%1"' % self.exe)
            except OSError as e:
                self.log("右键菜单失败：%s" % e)
                return
        self.log("右键菜单已添加")

    def autostart(self):
        need = self.st["clean"]["on"] or self.st["tidy"]["on"] or \
            bool(self.st["tidy"]["triggers"])
        try:
            import winreg
            if need:
                W.reg_set("HKCU", RUN_KEY, "FileOrganizationAgent",
                          '"%s" --agent' % self.exe)
                self.log("已设置开机启动常驻助手（定时清理/自动整理）")
            else:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                    winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, "FileOrganizationAgent")
        except OSError:
            pass

    def run(self, progress=None):
        steps = [self.copy_files, self.write_config, self.write_agent, self.shortcuts,
                 self.registry, self.admin_flag, self.context_menu, self.autostart]
        for i, fn in enumerate(steps):
            if progress:
                progress(int(i * 100 / len(steps)), fn.__name__)
            try:
                fn()
            except Exception as e:
                self.log("第 %d 步失败：%s" % (i + 1, e))
        if progress:
            progress(100, "done")
        return self.steps


def uninstall(log=None):
    log = log or (lambda s: None)
    d = W.reg_get("HKCU", APP_KEY, "InstallDir") or default_dir()
    # 1) 撤快捷方式 / 注册表 / 开机启动
    for p in (os.path.join(W.desktop_dir(), NAME + ".lnk"),
              os.path.join(W.start_menu_dir(), NAME + ".lnk")):
        try:
            if os.path.exists(p):
                os.remove(p)
                log("删除快捷方式 %s" % p)
        except OSError:
            pass
    for hive, path in (("HKCU", UNINST_KEY), ("HKCU", APP_KEY),
                       ("HKCU", r"Software\Classes\*\shell\FileOrganization"),
                       ("HKCU", r"Software\Classes\Directory\shell\FileOrganization")):
        try:
            if W.reg_get(hive, path) is not None or W.reg_keys(hive, path):
                W.delete_tree(hive, path)
                log("删除注册表 %s" % path)
        except OSError:
            pass
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, os.path.join(d, "FileOrganization.exe"))
    except OSError:
        pass
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "FileOrganizationAgent")
            log("删除开机启动项")
    except OSError:
        pass
    # 2) 结束常驻助手再删目录
    W.kill_process(["FileOrganization.exe"])
    time.sleep(0.5)
    ok, why = W.delete_force(d)
    log(("程序目录已删除" if ok else "程序目录删除失败：%s" % why))
    return ok


# ---------------- 更多（清理内容） ----------------
class MoreDialog(QDialog):
    def __init__(self, parent, selected):
        QDialog.__init__(self, parent)
        self.setWindowTitle("自动清理要删什么")
        self.resize(560, 420)
        self.setStyleSheet(STYLE)
        v = QVBoxLayout(self)
        tip = QLabel("只清没用的：缓存、临时文件、日志残留。微信/QQ 缓存默认不勾，勾了会删聊天里的图片视频缓存。")
        tip.setWordWrap(True)
        v.addWidget(tip)
        grid = QGridLayout()
        self.boxes = {}
        for i, it in enumerate(DC.items()):
            cb = QCheckBox(it["label"])
            cb.setChecked(it["id"] in selected)
            if it["id"] in ("wechat", "qq"):
                cb.setToolTip("会删掉聊天记录里的图片/视频缓存，需要重新加载；聊天文字不受影响")
            self.boxes[it["id"]] = cb
            grid.addWidget(cb, i // 2, i % 2)
        v.addLayout(grid)
        row = QHBoxLayout()
        all_b = QPushButton("全选")
        none_b = QPushButton("全不选")
        ok = QPushButton("确定")
        ok.setObjectName("primary")
        all_b.clicked.connect(lambda: [b.setChecked(True) for b in self.boxes.values()])
        none_b.clicked.connect(lambda: [b.setChecked(False) for b in self.boxes.values()])
        ok.clicked.connect(self.accept)
        for b in (all_b, none_b, None, ok):
            if b is None:
                row.addStretch(1)
            else:
                row.addWidget(b)
        v.addLayout(row)

    def picked(self):
        return [k for k, b in self.boxes.items() if b.isChecked()]


# ---------------- 向导 ----------------
class Wizard(QDialog):
    def __init__(self):
        QDialog.__init__(self)
        self.setWindowTitle("%s %s 安装向导" % (NAME, __version__))
        self.resize(760, 560)
        self.setStyleSheet(STYLE)
        self.st = {"dir": default_dir(), "api_key": "", "api_base": "",
                   "desktop": True, "startmenu": True, "reg": True, "admin": False,
                   "menu": True,
                   "clean": {"on": False, "minutes": 60, "unit": 1,
                             "items": ["temp_user", "temp_win", "recycle", "dns",
                                       "thumbnail", "wer", "memory"]},
                   "tidy": {"on": False, "minutes": 30, "unit": 1, "triggers": [],
                            "roots": []}}
        self.installer = None
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 12)
        head = QLabel("%s  %s" % (NAME, __version__))
        head.setObjectName("big")
        v.addWidget(head)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._p_welcome())
        self.stack.addWidget(self._p_agree())
        self.stack.addWidget(self._p_dir())
        self.stack.addWidget(self._p_key())
        self.stack.addWidget(self._p_custom())
        self.stack.addWidget(self._p_install())
        self.stack.addWidget(self._p_done())
        v.addWidget(self.stack, 1)

        bar = QHBoxLayout()
        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        bar.addWidget(self.hint, 1)
        self.b_back = QPushButton("上一步")
        self.b_next = QPushButton("下一步")
        self.b_next.setObjectName("primary")
        bar.addWidget(self.b_back)
        bar.addWidget(self.b_next)
        v.addLayout(bar)
        self.b_back.clicked.connect(self.back)
        self.b_next.clicked.connect(self.next)
        self._sync()

    # ---------- 页 ----------
    def _p_welcome(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>装好就能用的文件整理工具</h3>"))
        t = QLabel(
            "· 三种中枢：本地算法 / AI 智能 / 自己动手（Shell + GUI）\n"
            "· 自动识别工程目录与被引用文件，搬迁时同步改写路径，不把项目搞散\n"
            "· 粗略整理 + 细节微调，前后各给一次整洁度评分\n"
            "· 工具箱：劫持侦测、文件粉碎、拆引用链、强制卸载残余、深度清理、撤回中心、解压\n"
            "· 可选：定时自动清理内存、定时/触发自动整理\n\n"
            "接下来四步：读协议并同意 → 选安装位置 → 填 API 密钥（可跳过）→ 勾选要装的东西。")
        t.setWordWrap(True)
        v.addWidget(t)
        v.addStretch(1)
        return w

    def _p_agree(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>先看协议（必须同意才能继续）</h3>"))
        tb = QTextBrowser()
        tb.setPlainText("%s\n\n%s" % (AG.TITLE, AG.BODY))
        v.addWidget(tb, 1)
        self.cb_agree = QCheckBox("我已阅读并同意上述协议，了解整理 / 清理 / 卸载等操作的风险由我自己承担")
        self.cb_agree.toggled.connect(self._sync)
        v.addWidget(self.cb_agree)
        return w

    def _p_dir(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>装到哪里？</h3>"))
        row = QHBoxLayout()
        self.ed_dir = QLineEdit(self.st["dir"])
        b = QPushButton("浏览…")
        b.clicked.connect(self._pick_dir)
        row.addWidget(self.ed_dir, 1)
        row.addWidget(b)
        v.addLayout(row)
        tip = QLabel("建议装在用户目录下（不需要管理员权限）。装到 Program Files 需要管理员权限。")
        tip.setWordWrap(True)
        tip.setObjectName("hint")
        v.addWidget(tip)
        self.lb_space = QLabel("")
        self.lb_space.setObjectName("hint")
        v.addWidget(self.lb_space)
        v.addStretch(1)
        self.ed_dir.textChanged.connect(self._space_hint)
        self._space_hint()
        return w

    def _p_key(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>现在填 AI 密钥吗？（可以跳过）</h3>"))
        tip = QLabel("填了就能用「AI 智能整理」；不填也没关系，本地算法照常跑，"
                     "装完在应用里点「AI 设置」随时补上。")
        tip.setWordWrap(True)
        tip.setObjectName("hint")
        v.addWidget(tip)
        form = QGridLayout()
        form.addWidget(QLabel("API 密钥"), 0, 0)
        self.ed_key = QLineEdit()
        self.ed_key.setPlaceholderText("sk-…（留空即跳过）")
        self.ed_key.setEchoMode(QLineEdit.Password)
        form.addWidget(self.ed_key, 0, 1)
        form.addWidget(QLabel("接口地址"), 1, 0)
        self.ed_base = QLineEdit("https://api.openai.com/v1")
        form.addWidget(self.ed_base, 1, 1)
        v.addLayout(form)
        self.cb_show = QCheckBox("显示密钥")
        self.cb_show.toggled.connect(lambda on: self.ed_key.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        v.addWidget(self.cb_show)
        v.addStretch(1)
        return w

    def _p_custom(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>自定义安装</h3>"))
        self.cb_desktop = QCheckBox("创建桌面快捷方式")
        self.cb_desktop.setChecked(True)
        self.cb_menu = QCheckBox("创建开始菜单项")
        self.cb_menu.setChecked(True)
        self.cb_reg = QCheckBox("创建注册表项（含「程序和功能」里的卸载入口）")
        self.cb_reg.setChecked(True)
        self.cb_admin = QCheckBox("每次运行都以管理员身份运行（会弹 UAC）")
        self.cb_ctx = QCheckBox("添加右键菜单（文件/文件夹右键 → 用 File organization 整理）")
        self.cb_ctx.setChecked(True)
        for cb in (self.cb_desktop, self.cb_menu, self.cb_reg, self.cb_admin, self.cb_ctx):
            v.addWidget(cb)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        v.addWidget(line)

        # 定时清理
        r1 = QHBoxLayout()
        self.cb_clean = QCheckBox("每隔")
        self.cb_clean.setChecked(False)
        self.iv_clean = self._interval(6)
        self.cb_unit1 = QComboBox()
        for u, _ in UNITS:
            self.cb_unit1.addItem(u)
        self.b_more = QPushButton("更多（选要删的内容）")
        r1.addWidget(self.cb_clean)
        r1.addWidget(self.iv_clean)
        r1.addWidget(self.cb_unit1)
        r1.addWidget(QLabel("自动清理缓存与内存"))
        r1.addWidget(self.b_more)
        r1.addStretch(1)
        v.addLayout(r1)
        self.b_more.clicked.connect(self._more)

        # 自动整理
        r2 = QHBoxLayout()
        self.cb_tidy = QCheckBox("每隔")
        self.iv_tidy = self._interval(1)
        self.cb_unit2 = QComboBox()
        for u, _ in UNITS:
            self.cb_unit2.addItem(u)
        r2.addWidget(self.cb_tidy)
        r2.addWidget(self.iv_tidy)
        r2.addWidget(self.cb_unit2)
        r2.addWidget(QLabel("自动整理文件"))
        r2.addStretch(1)
        v.addLayout(r2)

        r3 = QHBoxLayout()
        r3.addWidget(QLabel("或者在这些动作发生后整理："))
        self.trig = {}
        for key, text in TRIGGERS:
            cb = QCheckBox(text)
            self.trig[key] = cb
            r3.addWidget(cb)
        r3.addStretch(1)
        v.addLayout(r3)

        r4 = QHBoxLayout()
        self.lb_roots = QLabel("还没选要整理的目录")
        self.lb_roots.setObjectName("hint")
        b_add = QPushButton("添加目录")
        b_add.clicked.connect(self._add_root)
        r4.addWidget(self.lb_roots, 1)
        r4.addWidget(b_add)
        v.addLayout(r4)
        v.addStretch(1)
        return w

    def _p_install(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>正在安装…</h3>"))
        self.pb = QProgressBar()
        v.addWidget(self.pb)
        self.install_log = QPlainTextEdit()
        self.install_log.setReadOnly(True)
        v.addWidget(self.install_log, 1)
        return w

    def _p_done(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("<h3>装好了</h3>"))
        self.lb_done = QLabel("")
        self.lb_done.setWordWrap(True)
        v.addWidget(self.lb_done)
        self.cb_run = QCheckBox("立即启动 File organization")
        self.cb_run.setChecked(True)
        v.addWidget(self.cb_run)
        v.addStretch(1)
        return w

    # ---------- 逻辑 ----------
    def _space_hint(self):
        d = self.ed_dir.text().strip()
        try:
            drive = os.path.splitdrive(d)[0] + "\\"
            free = shutil.disk_usage(drive).free if os.path.exists(drive) else 0
            self.lb_space.setText("目标位置：%s   可用空间 %s" % (d, C.human_size(free)))
        except OSError:
            self.lb_space.setText("")

    def _num(self, combo):
        try:
            v = int(str(combo.currentText()).strip())
        except ValueError:
            v = 1
        return max(1, v)

    def _interval(self, val):
        cb = QComboBox()
        cb.setEditable(True)
        for v in (15, 30, 60, 120, 360, 720, 1440):
            cb.addItem(str(v))
        cb.setCurrentText(str(val))
        cb.setFixedWidth(104)
        return cb

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择安装目录", self.ed_dir.text())
        if d:
            self.ed_dir.setText(os.path.join(d, NAME))

    def _more(self):
        dlg = MoreDialog(self, self.st["clean"]["items"])
        if dlg.exec() == QDialog.Accepted:
            self.st["clean"]["items"] = dlg.picked()
            self.b_more.setText("更多（已选 %d 项）" % len(self.st["clean"]["items"]))

    def _add_root(self):
        d = QFileDialog.getExistingDirectory(self, "选择要自动整理的目录")
        if d and d not in self.st["tidy"]["roots"]:
            self.st["tidy"]["roots"].append(d)
            self.lb_roots.setText("自动整理目录：" + "、".join(self.st["tidy"]["roots"]))

    def collect(self):
        self.st["dir"] = self.ed_dir.text().strip()
        self.st["api_key"] = self.ed_key.text().strip()
        self.st["api_base"] = self.ed_base.text().strip()
        self.st["desktop"] = self.cb_desktop.isChecked()
        self.st["startmenu"] = self.cb_menu.isChecked()
        self.st["reg"] = self.cb_reg.isChecked()
        self.st["admin"] = self.cb_admin.isChecked()
        self.st["menu"] = self.cb_ctx.isChecked()
        self.st["clean"]["on"] = self.cb_clean.isChecked()
        self.st["clean"]["minutes"] = self._num(self.iv_clean)
        self.st["clean"]["unit"] = UNITS[self.cb_unit1.currentIndex()][1]
        self.st["tidy"]["on"] = self.cb_tidy.isChecked()
        self.st["tidy"]["minutes"] = self._num(self.iv_tidy)
        self.st["tidy"]["unit"] = UNITS[self.cb_unit2.currentIndex()][1]
        self.st["tidy"]["triggers"] = [k for k, cb in self.trig.items() if cb.isChecked()]

    def _sync(self):
        i = self.stack.currentIndex()
        self.b_back.setEnabled(0 < i < 5)
        text = {4: "开始安装", 5: "安装中…", 6: "完成"}.get(i, "下一步")
        self.b_next.setText(text)
        self.b_next.setEnabled(i != 5)
        if i == 1 and not self.cb_agree.isChecked():
            self.b_next.setEnabled(False)
            self.hint.setText("勾选「我已阅读并同意」后才能继续")
        else:
            self.hint.setText("第 %d / 4 步" % max(1, i) if 1 < i < 5 else "")

    def back(self):
        i = self.stack.currentIndex()
        if i > 0:
            self.stack.setCurrentIndex(i - 1)
            self._sync()

    def next(self):
        i = self.stack.currentIndex()
        if i == 1:
            if not self.cb_agree.isChecked():
                QMessageBox.warning(self, "需要同意协议", "请先勾选同意，再继续安装。")
                return
        if i == 2:
            d = self.ed_dir.text().strip()
            if not d:
                QMessageBox.warning(self, "路径", "请选择安装目录")
                return
            if os.path.exists(d) and os.listdir(d) and \
                    not os.path.exists(os.path.join(d, "FileOrganization.exe")):
                if QMessageBox.question(self, "目录非空",
                                        "目标目录里已有别的东西，继续装进去？"
                                        ) != QMessageBox.Yes:
                    return
        if i == 3:
            self.collect()
            self.stack.setCurrentIndex(4)
            self._sync()
            return
        if i == 4:
            self.collect()
            if self.st["tidy"]["on"] and not self.st["tidy"]["roots"]:
                QMessageBox.warning(self, "缺目录", "勾了定时自动整理，请先「添加目录」")
                return
            if self.cb_clean.isChecked() and not self.st["clean"]["items"]:
                QMessageBox.warning(self, "缺内容", "定时清理没选要删的内容，点「更多」选一下")
                return
            self.start_install()
            return
        if i == 6:
            self.close()
            if self.cb_run.isChecked():
                exe = os.path.join(self.st["dir"], "FileOrganization.exe")
                if os.path.exists(exe):
                    os.startfile(exe)
            return
        self.stack.setCurrentIndex(i + 1)
        self._sync()

    def start_install(self):
        self.stack.setCurrentIndex(5)
        self._sync()
        self.st["agreed"] = True
        self.installer = Installer(self.st)
        self.install_log.appendPlainText("开始安装到 %s" % self.st["dir"])
        steps = self.installer.run(progress=self._prog)
        for s in steps:
            self.install_log.appendPlainText(s)
        self.lb_done.setText("程序目录：%s\n\n下一步：打开应用 → 选一个文件夹 → 「生成计划」→ 看完再点「执行」。"
                             % self.st["dir"])
        self.stack.setCurrentIndex(6)
        self._sync()

    def _prog(self, v, msg):
        self.pb.setValue(v)
        QApplication.processEvents()


STYLE = """
QWidget { background: #f6f7f9; color: #1f2937; font-size: 13px; }
QLabel#big { font-size: 20px; font-weight: 700; color: #111827; }
QLabel#hint { color: #6b7280; }
QPushButton { background: #ffffff; border: 1px solid #dfe3e8; border-radius: 7px;
              padding: 7px 16px; }
QPushButton:hover { background: #eef4ff; border-color: #b9caf7; }
QPushButton#primary { background: #2f6fed; border: 1px solid #2f6fed; color: #fff;
                      font-weight: 600; }
QPushButton:disabled { color: #9ca3af; }
QLineEdit, QSpinBox, QComboBox { background: #fff; border: 1px solid #dfe3e8;
                                 border-radius: 6px; padding: 5px 8px; min-height: 20px;
                                 color: #1f2937; }
QSpinBox { max-width: 96px; }
QComboBox { min-width: 86px; }
QComboBox::drop-down { border: none; width: 18px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #c3cad6;
                       border-radius: 4px; background: #fff; }
QCheckBox::indicator:checked { background: #2f6fed; border-color: #2f6fed; }
QPlainTextEdit { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; }
QProgressBar { border: none; background: #e5e7eb; border-radius: 5px; height: 10px;
               text-align: center; }
QProgressBar::chunk { background: #2f6fed; border-radius: 5px; }
QCheckBox { padding: 3px 0; }
"""


def run_setup():
    app = QApplication(sys.argv)
    w = Wizard()
    w.show()
    return app.exec()


def main():
    if "--shot" in sys.argv:
        app = QApplication(sys.argv[:1])
        w = Wizard()
        w.show()
        for _ in range(40):
            app.processEvents()
            time.sleep(0.05)
        out = sys.argv[sys.argv.index("--shot") + 1]
        w.grab().save(out)
        return 0
    if "--uninstall" in sys.argv:
        app = QApplication(sys.argv)
        if QMessageBox.question(None, "卸载",
                                "卸载 File organization？配置和密钥会保留在 AppData。"
                                ) == QMessageBox.Yes:
            logs = []
            uninstall(logs.append)
            QMessageBox.information(None, "完成", "\n".join(logs[-6:]) or "已卸载")
        return 0
    return run_setup()


if __name__ == "__main__":
    sys.exit(main())
