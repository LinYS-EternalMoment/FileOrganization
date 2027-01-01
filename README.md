# File organization

Windows 上的文件整理工具。**本地算法是核心**，AI 只是可选加成：扫描 → 粗整理 → 细节微调 → 前后整洁度对比；搬文件时自动识别工程引用并改写路径；整理的同时顺手清垃圾；所有改动都能撤回。

官网（项目介绍与下载）：**https://linys-eternalmoment.github.io/FileOrganization/**

## 下载

| 方式 | 文件 | 说明 |
| --- | --- | --- |
| 安装包（推荐） | [FileOrganization-Setup.exe](https://github.com/LinYS-EternalMoment/FileOrganization/releases/latest/download/FileOrganization-Setup.exe) | 引导式安装，可选快捷方式、右键菜单、定时清理、自动整理 |
| 免安装 | [FileOrganization.exe](https://github.com/LinYS-EternalMoment/FileOrganization/releases/latest/download/FileOrganization.exe) | 单文件，双击即用 |
| 命令行 | [FileOrganization-cli.exe](https://github.com/LinYS-EternalMoment/FileOrganization/releases/latest/download/FileOrganization-cli.exe) | 脚本里用，或不想开界面时用 |

全部版本：[Releases](https://github.com/LinYS-EternalMoment/FileOrganization/releases)

## 免责声明（务必读完）

> **本软件按“现状”提供，不附带任何担保。使用者自担全部风险。**
>
> 1. 因使用本软件造成的**文件误删**、文件被移动或改名后找不到、扩展名被修正、重复文件被清理、内容被改写、垃圾站被清空等损失，由使用者自行承担。
> 2. **AI 智能整理**依赖第三方大模型接口，其返回的计划可能存在**误判**、归类不当、遗漏或越界建议。本软件虽做了安全检查与工程保护，但**不对 AI 判断的正确性作任何保证**，由此产生的后果由使用者承担。
> 3. 解除工程链引用、改写相对/绝对路径、删除 junction 与快捷方式等操作，**可能损毁第三方工程的编译、运行或工具链引用关系**（俗称工程链损毁）。本软件会尽量识别并保护工程目录、备份被改写文件、提供撤销，但**无法保证**对所有语言、框架、构建系统与私有格式都正确识别。由此造成的编译失败、资源丢失、版本库冲突等损失，由使用者自行承担。
> 4. 深度清理、注册表残余删除、强制卸载可能影响已安装软件、系统组件或驱动；**文件粉碎后的数据不可恢复**。
> 5. 因本软件缺陷、误操作、断电、磁盘故障、杀毒软件拦截、权限不足或第三方接口异常导致的**任何直接或间接损失**（含数据丢失、业务中断、利润损失、法律责任），**作者与贡献者不承担任何责任**。

完整条款见 [AGREEMENT.md](AGREEMENT.md)。安装向导第一步和程序「设置 → 协议」里是同一份文本，安装时必须勾选同意才能继续。

## 三种中枢

| 中枢 | 谁在指挥 | 行为 |
| --- | --- | --- |
| 本地算法（默认，核心） | 自带规则引擎 | 不联网，秒级出计划；工程保护、引用改写、垃圾清理、目录改名全在这条线上 |
| AI 智能 | 用户填的 API 地址 / 密钥 / 模型 | AI 给建议，本地做安全检查后执行；没配密钥时**自动退回本地算法**并提示 |
| 用户自己 | Shell 模式或 GUI 模式 | 自己敲命令或点按钮，逐条控制 |

## 整理算法

```
扫描 → 现状评估（整洁度基线）
     → 第一轮粗整理：建目录骨架、散落文件归位、乱名目录按内容改名
     → 第二轮细节微调：引用组并拢、小文件并组、同类聚拢、扩展名修正
     → 执行（危险操作先确认）+ 引用自检
     → 整理后整洁度，与基线对比
```

- **工程识别**：按特征文件（`package.json`、`.git`、`*.sln`、`Cargo.toml`、`project.godot`、`CMakeLists.txt` 等）判定工程根，整体保护不拆散。
- **引用改写**：扫描 `import` / `require` / `from` / `<img src>` / 相对路径字符串，搬迁后按字节偏移改写，改写前备份，改完自检引用是否指得到。
- **目录改名**：`新建文件夹`、`temp`、`123` 这类名字按内部文件的主要类型与主题重命名，例如 `新建文件夹` → `图片-截图`。
- **整洁度评分**：纯净度 35 / 命名 20 / 分散度 20 / 垃圾 15 / 层级 5 / 重复 5，加权 0–100 分。
- **垃圾只进垃圾站**：清理不真删，移进 `_FO_Trash\<时间戳>`，可用撤回中心复原。

## 工具箱

| 工具 | 作用 |
| --- | --- |
| 资源劫持侦测移除 | 查快捷方式 / 注册表 / 启动项里被改写的指向，列可疑项后逐条清理 |
| 文件粉碎 | 多轮覆写后删除，不可恢复 |
| 解除工程链引用与绑定 | 解开相对引用、junction、快捷方式，方便整体搬迁或归档 |
| 强制卸载与注册表残余 | 列残留目录、注册表项、服务项，默认先备份再删 |
| 整台电脑深度清理 | 13 项：临时文件、回收站、缩略图缓存、错误报告、DNS 缓存、内存工作集、浏览器缓存、Windows 更新缓存、预读、日志、微信 / QQ 缓存（默认不勾） |
| 撤回文件操作 | 撤回删除、移动、改名、改写，支持跳过某一步、按关键词查找历史 |
| 解压缩 | 常见压缩包解到目标目录，有 7-Zip 优先用它 |

## 安装向导

1. **协议**：全文 + 勾选同意（不勾选不能下一步）
2. **安装位置**：默认用户目录，装 `Program Files` 需管理员权限
3. **API 密钥**：可跳过，装完在应用里「AI 设置」再填
4. **自定义**：桌面快捷方式 / 开始菜单 / 注册表项 / 每次以管理员身份运行 / 右键菜单 /
   每隔一段时间自动清理（间隔可填可选，带单位，微信 QQ 缓存默认不勾）/
   每隔一段时间或触发某个条件自动整理（条件只能点选：新建、修改、删除、重命名文件）
5. **安装** → 完成页可直接启动

## 自动任务

勾了定时清理或自动整理后，安装程序会把常驻小助手登记到 `HKCU\...\Run`（`FileOrganization.exe --agent`），它每 20 秒看一次目录快照，到点或命中触发条件就干活，触发后先安静 5 分钟再动，避免刚下到一半的文件被搬走。自动整理受「单次最多移动」上限约束，超过就跳过并记日志。

## Shell 模式

程序内的 Shell 模式在原生命令之外加了一批快捷命令：

| 命令 | 作用 |
| --- | --- |
| `scan [目录]` | 扫描并打印现状与整洁度 |
| `plan [目录]` | 生成整理计划表 |
| `apply [-y]` | 执行计划（`-y` 表示危险操作也执行） |
| `score [目录]` | 只算整洁度 |
| `undo` | 撤回上一次整理 |
| `clean [目录]` | 清垃圾（默认预演） |
| `tree [目录]` | 打印目录结构 |
| `cd` / `ls` / `help` | 常规操作 |

## 设置

程序顶栏「设置」分四页：

- **外观**：浅色 / 深色主题、字号 10–20、紧凑行高
- **功能**：默认中枢（本地 / AI）、整理时是否顺手清垃圾、是否做细节微调、依赖分析单文件上限
- **操作与安全**：危险操作确认级别（每个都问 / 合并问一次 / 不问）、没预览过计划不许执行、计划表高亮危险行、单次计划最大步数、自动整理单次最多移动、禁止整理系统盘根与 Program Files 这类位置
- **协议**：全文随时可读

## 安全机制

- 危险操作统一标红，按确认级别弹窗；默认要求先看过计划
- 改写文件前备份到 `.fo\backups\<时间戳>`，可在撤回中心恢复
- 每一步写入 journal，撤回按步骤回滚，也能只回滚选中几步
- 所有操作路径必须在整理根目录之内，越界直接拦下
- 系统路径（盘根、`C:\Windows`、`Program Files`、用户目录根）默认拒绝整体整理
- 单实例锁：不会开两个窗口互相打架
- 崩溃写日志：`%APPDATA%\FileOrganization\last_error.log`

## 运行期目录

```
<整理根>\.fo\             journal、backups、last.json
<整理根>\_FO_Trash\       垃圾站（按时间戳分目录）
%APPDATA%\FileOrganization\  config.json、agent.json、agent.log、history.json
```

## 开发与构建

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python run_gui.py          # 开发模式跑界面
.venv\Scripts\python build.py            # 打三个 exe 到 dist\
.venv\Scripts\python build.py --setup-only
.venv\Scripts\python smoke.py            # 工具箱自测
```

`testgen.py <目录>` 造一个乱目录，`run_cli.py <目录> apply -y` 跑整理，`run_cli.py <目录> undo` 回滚。

## 目录结构

```
fileorg\            核心包（扫描、依赖、计划、执行、评分、工具箱、安装向导、常驻助手）
  common.py         常量、配置、路径判断
  scan.py           扫描与分类
  deps.py           引用图与工程识别
  planner.py        整理计划（粗整理 + 细节微调）
  apply.py          执行器、journal、撤回
  score.py          整洁度评分
  ai.py             AI 中枢
  gui.py            主界面
  settings_gui.py   设置
  toolbox_gui.py    工具箱
  setup_app.py      安装向导
  agent.py          常驻自动任务
site\               官网静态页（GitHub Pages）
doc\整理算法.md      算法说明
```

## 已知限制

- 只做 Windows；不做跨盘搬迁
- 引用改写覆盖常见语言与前端资源写法，私有格式、二进制工程文件里的引用无法改写（会被识别为工程整体保护）
- AI 中枢需要兼容 OpenAI Chat Completions 的接口，返回内容按 JSON 计划解析，失败即回退本地算法

## 许可

MIT，见 [LICENSE](LICENSE)。使用即表示已阅读并同意 [AGREEMENT.md](AGREEMENT.md) 中的免责条款。
