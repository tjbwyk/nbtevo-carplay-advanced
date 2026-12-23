# F20 6WA · Apple Maps 与 Google Maps 安装与日常使用

适用于原厂 NBT Evo iDrive 6、6WA、无 HUD 的 BMW F20。目标是在仪表上显示转向箭头、路名和距离。使用 [st1ng 2.0.0-rc.1](https://github.com/st1ng/nbtevo-carplay-advanced/releases/tag/v2.0.0-rc.1) 自带的 Windows 安装器和默认 clusterhud 输出。无需 WSL、OCR、永久 SSH 或第二屏幕。请勿同时运行旧版 Waze 试验。

**只安装一次，默认保留。** 日常使用时只需连接 iPhone，安装、维修时才用电脑与临时 SSH。[#63](https://github.com/st1ng/nbtevo-carplay-advanced/issues/63) 是使用 1.5.3 的相近 F20 案例。版本匹配也不能证明 RC.1 在本车上的效果。[#122](https://github.com/st1ng/nbtevo-carplay-advanced/issues/122) 报告过 FSC 激活丢失，包括 F 系列。RC.1 有启动失败保护。插件卸载不能恢复丢失的激活码，无法保证无损回滚。

**给 Windows 本地 Codex 的安装指令**

> 按 AGENTS.md 安装并保留 RC.1，用 Apple Maps 和 Google Maps。先检查状态、离线自测和准备。在我确认原车功能、同车、停车、稳定供电、已断开 CarPlay 和临时访问后，依次执行 check、无需 E-Sys 的 snapshot 和 plan，允许预检临时上传文件。遇到异常停下。报告备份类型和风险，单独问我是否正式安装。经确认后安装，进入 kept 就停，保留插件和备份。不要重启、自动卸载或自动升级。

## 在 Windows 10/11 上开始

需要本地 Codex、Git 和原生 Python 3.10+，只用标准库。无 E-Sys 的自动备份另需 Windows 自带的 OpenSSH 客户端。先在有网络时准备。没有 Git 时，可以下载[分支 ZIP](https://github.com/tjbwyk/nbtevo-carplay-advanced/archive/refs/heads/lab/6wa-agent.zip) 并解压，进入 lab 下的 turns 文件夹。已有仓库不要覆盖，另建本地目录。

```powershell
git clone --depth 1 --single-branch --branch lab/6wa-agent https://github.com/tjbwyk/nbtevo-carplay-advanced.git bmw-turns
Set-Location .\bmw-turns\lab\turns
.\turns.cmd status
.\turns.cmd selftest
.\turns.cmd demo
.\turns.cmd prepare
```

预期依次为 unprepared、全部测试 OK、SIMULATION、baseline。若已有会话，先按 status 继续原会话。要安装就用文首指令。若只想做兼容性检查，可改用下面这段指令。

> 阅读 AGENTS.md 和 README.md，用中文主持我的 BMW F20 6WA 无 HUD 停车测试。先检查本地状态，完成离线自测、模拟和准备。等我确认车辆状态和 ENET 临时连接后，只执行第一轮 check，报告和 #63 的三项比对，停在那里。不要运行上游 status、预检、安装或重启，不要使用 Waze 分支。

## 工作目录和隐私

`prepare` 首次下载固定发布包并校验 SHA-256。离线时可把原始 [nbtevo-carplay-advanced.zip](https://github.com/st1ng/nbtevo-carplay-advanced/releases/download/v2.0.0-rc.1/nbtevo-carplay-advanced.zip) 放进 `%LOCALAPPDATA%\BMW-6WA-Turns`，不要改包或使用 GitHub 自动生成的 Source code。哈希来自 GitHub Release 资产元数据，程序不独立验证作者签名。

```text
3be915a24421a0f87d3157b3c20f9bdaf0a01fafc2b6ada7f699761a97dee2d5
```

该目录保存 session.json、固定 ZIP、release 目录里的原始 CHECK 报告和 BACKUP、evidence 下的车主导出文件。每次调用安装器前会核对程序、脚本和插件内容。不得将此目录上传、提交或发到聊天。对外只使用 `.\turns.cmd report` 的摘要。使用同一 Windows 账号和同一辆车。不同车辆可能有相同固件，版本比对不能确认车辆身份。

## 逐步执行

在本机 PowerShell 运行 `.\turns.cmd status` 获取当前阶段和一次性编号。用返回的 ticket 替换下表的 T。完整命令前缀是 `.\turns.cmd step T`。每次只执行一项。执行后看 JSON 的 phase、question、fields。退出码 0 代表本次处理完成，仍需检查阶段。退出码 2、review、异常警告或没有预期输出都应停止。编号用于防止误操作，不能鉴别确认人身份。

| 阶段 | 命令后缀 | 谁做什么 |
| --- | --- | --- |
| baseline | `baseline A B C D` | 车主确认原厂导航仪表显示及清除、CarPlay、倒车影像和雷达、用户配置。 |
| check | `check` | 停车、供电稳定，ENET 接到本车，已有本人确认的临时 SSH 会话可用，断开 CarPlay。只运行上游 check，读取 HMI、libconn、mm-ipod 的哈希。预期 build_2403 和三项 issue63 均为 true。仅检查时到此停止。 |
| backup | `snapshot` 或 `snapshot-local` | 不用 E-Sys。只读采集两个原始文件，校验后在本机保存。密码登录由车主在自己的窗口操作。 |
| backup | `backup N` | 另一种选择。车主完成 E-Sys 导出并核对，N 填已接受 FSC 的数量。程序检查目录、文件数、非空和后续变化。 |
| plan | `plan` | 另行确认同车、停车、稳定供电、已断开 CarPlay 和允许临时上传。执行 check、上游 status 和 install --hud --dry-run，确认没有其他插件或残留。 |
| hold | `install-rc1 ACCEPT-FSC-RISK` | 预检已完成。仅在车主明确批准本次写入后执行。成功进入 kept。 |
| kept | 无 | 日常保留插件，重新连接 CarPlay，打开导航并开始路线。可选 test 启动详细验收或 remove 申请卸载。 |
| apple | `apple A B C D` | 停车，结束 BMW 路线，重连 CarPlay。Apple Maps 正式开始导航再取消，逐项核对箭头、距离含单位、路名、取消后清除。 |
| google | `google A B C D` | 换 Google Maps，重复四项核对。 |
| yield | `yield A B C` | 原厂导航优先、结束后清除、重新启动 CarPlay 路线恢复显示。 |
| wake | `wake A B` | 断开电脑和 ENET，等待正常停车休眠。下次启动后停稳，分别确认两个应用的提示，按 Apple、Google 顺序记录。 |
| decision | `keep` 或 `remove` | 由车主决定保留或单独批准卸载。kept 仍可执行 remove，保留不代表已验证回滚。 |
| remove | `remove` | 只卸载可核对到本次安装的插件。需要车主另行批准，断开 CarPlay，保持供电和已核验的临时访问。 |
| verify | `verify` | 卸载并正常重新启动后，确认已恢复临时访问。执行 check 和上游 status，要求插件和启动项已消失、原始驱动可见。 |
| normal | `normal A B C D` | 重做 baseline 四项。采用 E-Sys 导出时再加第五项，核对 FSC 状态。原始快照路径的激活恢复始终标注为未验证。 |

A 到 E 分别填 `pass`、`fail` 或 `unknown`。未观察到的结果写 unknown。只看见起点时不能替转向箭头判定通过。停着无法确认的动态倒计时、环岛方向、特殊字符等留待独立验证。不要在驾驶中操作或依赖试验提示。

## 备份方式一 · 不用 E-Sys

在 backup 阶段使用 Windows OpenSSH 从本人已授权、已核实主机密钥的车机读取 [#122](https://github.com/st1ng/nbtevo-carplay-advanced/issues/122) 指定的两份原始文件。Bavarian 提供的临时访问和 Windows OpenSSH 能否成功登录需要分别确认。请另存 BimmerCode 编码备份和手上已有的原始 FSC 文件。

- 已有可用的非交互登录时，Codex 执行 `.\turns.cmd step T snapshot`。只读取文件，不向车机上传内容。
- 若平常需要输入 SSH 密码，直接由车主在自己电脑的独立 PowerShell 中运行下面两行。窗口位于 lab/turns。密码仅输入本地 OpenSSH 提示框。不要把密码或原始文件发给 Codex。

```powershell
$s = .\turns.cmd status | ConvertFrom-Json
if ($s.phase -eq 'backup') { .\turns.cmd step $s.ticket snapshot-local }
```

一次连接内对每份文件读取两次，对照长度、逐字节比对、保存后读回校验。每轮新建 `%LOCALAPPDATA%\BMW-6WA-Turns\snapshot-*`，保留两个二进制文件与校验清单，不覆盖旧份。预检和写入前会重验。成功显示 `backup_type=raw_pair_only` 和 `phase=plan`。连接失败、主机身份未知、密钥不匹配、输出截断或两次内容不同均不进入预检。不要关闭主机校验。可改用下方 E-Sys 导出。

**原始文件没有经过恢复验证，不包含编码，不等于逐项导出证书。** 不确定能否承担激活丢失风险就停在预检，不要手动写回文件。

## 备份方式二 · E-Sys 导出

请车主在 E-Sys 中读取并自行核对 HU_NBT2 的 GetStatus。按 [#122 的备份说明](https://github.com/st1ng/nbtevo-carplay-advanced/issues/122) 读取已接受的 FSC，包含 CarPlay，保留证书、FA、SVT 和车机编码。不要执行 Store、编码或写入。退出 E-Sys 后再使用本工具。BimmerCode 的编码备份不能代替 FSC 文件。

`prepare` 已在本机创建这五个子目录。将导出的文件平放，不使用子目录或快捷方式。

```powershell
explorer.exe "$env:LOCALAPPDATA\BMW-6WA-Turns\evidence"
```

| 目录 | 内容 |
| --- | --- |
| fsc | 每个已接受项目对应一个原始 .fsc 文件。状态截图单独私存。 |
| certs | 导出的证书 |
| fa | 原始 FA |
| svt | 原始 SVT |
| coding | 原始主机编码 |

文件存在、数量和摘要只能检查导出结构和变更，无法证明证书有效或能还原。不能确认时停下。

## 安装和保留

hold 表示等待车主决定是否立即安装当前 RC.1。接受 #122 风险并明确恢复方案后，在同一辆车、稳定供电、停车、无其他操作且 CarPlay 已断开的条件下，单独批准 `step T install-rc1 ACCEPT-FSC-RISK`。超过 30 分钟先重新确认并运行 plan。该步骤复查备份、固件、空白状态及预检，执行持久的 install --hud 并核对事务备份与安装记录。EXE 以非交互方式运行，不会再弹出确认。本工具没有重启命令。

首次重连先测试默认箭头。正常重启后如有菜单，选择 Media/Radio → CarPlay Advanced Settings → Cluster → Show → Turn-by-turn arrows。保留自动识别。没有菜单也先验证默认箭头，不做编码。不要选择 Map、Native guidance、强制 MOST 或 G 系列 KOMBI。

安装后 kept 表示保留，显示效果仍待车主确认。无需卸载演练。日后如遇问题，在原电脑、原账号下向 Codex 发送“读取 status 和 report，核对本次安装及备份，按 remove 流程协助我卸载，执行前先问我”。没有确认身份和备份前不要卸载。

## 停止、回滚和更新

- `.\turns.cmd status` 与 `report` 仅查本地。上游 EXE 的 status 和 dry-run 都会向车机临时上传文件，两者均不属于首次只读检查。
- 空闲时可用 `.\turns.cmd step T stop` 记录停止。kept 会保留，详细验收中止会转入 remove 等待另行授权。程序不会自动卸载。若观察有误，优先报告仪表异常并结束导航。
- 日后在有互联网时执行 `.\turns.cmd updates`，只查上游最近 30 条公开发布记录，比较正式版本、RC 和 beta，不访问车辆。若 newer 为 true，交给 Codex 审查新版本再升级。没有定时任务或静默安装。保留 RC.1 恢复包与所有备份。
- 失联、备份缺失、启动不稳定或结果不明确时，不重复安装、重启或清除状态。等运行中的事务结束，保留本机目录、供电与备份。review 阶段不会自动修复。用 report 确认未完成部分。
- 只有本轮已关闭，或确认尚未安装且已人工复核前置问题，才能按车主请求运行 `.\turns.cmd new` 归档。未解决的写入会阻止重置。
- 原始测试只覆盖模拟环境。升级需重新审查 [安装脚本](https://github.com/st1ng/nbtevo-carplay-advanced/blob/v2.0.0-rc.1/carplay-advanced.sh)、输出、包哈希和恢复路径，不可仅换 ZIP。
