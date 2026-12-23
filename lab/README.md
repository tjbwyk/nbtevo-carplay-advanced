# BMW F20 · 6WA 停车验证

**Apple Maps 和 Google Maps 请进入 [turns](turns/README.md)。** 在 Windows 上用 Codex 打开该目录，运行 `turns.cmd`。可选只读检查，或备份预检后确认安装并保留。上游 RC.1 的 FSC 风险见 [#122](https://github.com/st1ng/nbtevo-carplay-advanced/issues/122)。两套流程的安装包、备份和状态不可混用。

## 旧版 Waze 试验

这套独立的本地测试工具，面向原厂 NBT Evo iDrive 6、6WA、无 HUD 的 F20。它只调度[固定版本 f45bbab](https://github.com/tjbwyk/nbtevo-carplay-advanced/tree/f45bbabcef7eaad65cad4d094e7d52f538b9979c)的试验入口。软件和车机端脚本保留原样。独立 Git bundle 提供单独的根提交。GitHub 上的 lab/6wa-agent 分支只在 lab 子目录发布测试工具，不要将该分支合入产品分支。

**只在停车、稳定供电且拥有已核验的车机访问权限时进行。** 首次使用前阅读[原版试验与回滚说明](https://github.com/tjbwyk/nbtevo-carplay-advanced/blob/f45bbabcef7eaad65cad4d094e7d52f538b9979c/docs/WAZE_6WA.md)。旧试验必须先在其原目录回滚并核验。不要覆盖已有插件。禁止行驶测试或故意触发警告。持续的绘图活动会让导航让位，但不会发送新绘图命令的警告仍可能被覆盖。

## 快速开始

在 Windows 10/11 上使用本地 Codex。请安装 [WSL Ubuntu](https://learn.microsoft.com/windows/wsl/install)，将其设为默认发行版，使用 Python 3.9 以上、OpenSSH 客户端、coreutils、diffutils。无需 pip、管理员运行、Docker 或 GitHub Actions。首次准备可以联网，车辆操作时只需要本地 ENET 通路。不要在车上切换网络、用户或发行版。

```powershell
Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/tjbwyk/nbtevo-carplay-advanced/refs/heads/lab/6wa-agent/lab/bmw-6wa-lab.bundle' -OutFile bmw-6wa-lab.bundle
git clone bmw-6wa-lab.bundle bmw-6wa-lab
cd bmw-6wa-lab
wsl -l -v
.\lab.cmd selftest
.\lab.cmd prepare
.\lab.cmd demo
```

也可以下载[测试分支 ZIP](https://github.com/tjbwyk/nbtevo-carplay-advanced/archive/refs/heads/lab/6wa-agent.zip) 并解压，直接进入含 lab.cmd 的 lab 子目录。不要在上层产品目录操作。用本地 Codex 打开这个目录，让它读 [AGENTS.md](AGENTS.md)。向它发送下面这段话即可。

> 按 AGENTS.md 主持我的 F20 6WA 停车测试。先做本地检查和模拟演练。实车每一步先等我确认，自动执行已确认的命令。你负责判断程序结果，我负责观察仪表。遇到异常先停，保留备份，最后给我脱敏报告。

| 命令 | 操作和判据 |
| --- | --- |
| `selftest` | 运行离线流程测试，无需下载或连接车机。 |
| `prepare` | 只准备本地程序。首次从 GitHub 下载并逐文件校验 111 个文件。也可将[原版 ZIP](https://github.com/tjbwyk/nbtevo-carplay-advanced/archive/f45bbabcef7eaad65cad4d094e7d52f538b9979c.zip)原样放在本目录并改名为 `build.zip`。输出 Local package verified。 |
| `demo` | 使用已验证包内的临时模拟文件系统、模拟 SSH、假识别程序和预设观察结果。运行两轮安装、回滚、核验。期望 SIMULATION、done、passed 为 true。不会连接车辆或改动实车记录。 |
| `status` | 显示当前阶段、一次性步骤编号、上次结果和下一条问题。无车辆访问。中断后首次运行会把未完成操作记为中断。 |
| `step TICKET PHASE` | 仅在车主明确同意后执行当前阶段。把两个占位符替换为 status 返回的值。观察阶段另附下表参数。 |
| `report` | 输出已记录的步骤与人工核验结果，不含路线、主机名、VIN、原始日志或备份。 |
| `new` | 车主要求新一轮时归档已结束记录，保留所有备份。不得用它跳过待处理的回滚。 |

如果从 WSL 内操作，用 `python3 -I -B ./lab.py` 代替 `.\lab.cmd`。使用同一台电脑、同一个 WSL 用户和同一辆车。运行中的命令应等待结束，不要并发运行或重复点击。

## 实车交互

连接 ENET 后，必须由你核对本车身份和已授权的 WSL SSH 主机密钥。程序启用严格主机密钥检查。非交互会话需要现有免交互授权。只有交互终端才可能在本地提示输入凭据。需要本人操作时，在单独的本地交互终端执行 Agent 给出的同一步命令，结束后让它读取 status。不要把密码或密钥发给 Agent。没有授权或连接不稳定就停在检查阶段。

| 阶段 | 你负责 | 测试助手负责 |
| --- | --- | --- |
| begin | 同车、停车、稳定供电、原厂导航可显示并清除，断开 CarPlay | 只读检查 iDrive 6、NBT Evo 和CarPlay 驱动文件，提示未知版本 |
| plan | 确认 6WA、无其他插件，审阅并接受兼容性提示 | 临时上传预检，检查返回码和明确成功标志。MOST 由原脚本指定，无法证明真实仪表型号 |
| rehearse | 允许一次完整回滚演练，全程保持断开 | 安装、立即回滚、独立 verify。任何不明确的结果都会停止自动推进 |
| stock | 复查正常 CarPlay 和 BMW 导航后断开 | 记录一个 pass、fail 或 unknown，仅 pass 可以继续 |
| install | 再次确认同车、停车、供电和断开状态 | 重新预检、安装并检查备份和成功标志 |
| apple | 连接 CarPlay，启动并结束 Apple Maps，确认箭头出现并清除 | 附一个结果。失败或不确定时只允许走移除流程 |
| test | Waze 公制、转向卡可见。先试全屏。看到箭头后比对并在 90 秒内取消路线 | 短时开启识别，等进程结束。状态文件只能证明写入 |
| observe | 依次确认方向、距离及单位、路名、取消后清除 | 四项分别附 pass、fail 或 unknown，随后进入移除流程 |
| remove | 等测试结束，断开 CarPlay，确认可以卸载 | 原脚本回滚，再单独运行 verify，两次都检查返回码和 ROLLBACK VERIFIED |
| normal | 重连并确认原厂 CarPlay、BMW 导航和清除都正常 | 附一个结果。生成报告，任何未确认项均不能通过 |

`step TICKET stop` 只记录中止。有活动安装时会保留移除步骤，不会自动卸载。步骤编号防止误操作或重放。它不能验证回答者身份，人工确认依靠你与本地 Agent 的交互。需要更强隔离时，自己执行每个经确认的 step。

## 异常与回滚

原项目使用本次启动有效的运行时链接，会向车机磁盘写入试验文件、配置和备份。**90 秒结束或车机重启都不代表卸载成功。** 确认断开 CarPlay 后再回滚。脚本只能核实指定文件与链接，不能保证恢复失联的车机，也不能证明正在运行的进程和实体仪表正常。

1. 连接中断时保留供电和全部备份。不要中断仍在进行的事务。等待前台命令和计时结束，再运行 status。不要直接重装。
2. inspect 只允许经确认的只读核验。recover 需要人工独立确认试验标志、备份、连接和事务状态，不能仅凭一个错误码授权。无法确认或遇到 review 时停止，必要时请专业人员介入。
3. 控制器本身无法运行时，可在同一 WSL 用户下找到 `~/.local/state/bmw-6wa-agent/payload/`。这里是原版工作目录，含 BACKUP。仅按原版文档处理。不要使用另一份新解压的程序回滚。
4. 保留 `~/.local/state/bmw-6wa-agent/`。工作目录、状态和备份均在 Git 仓库之外，目录权限 0700。不要将它们发到 GitHub、云盘或聊天。不要删除锁、修改状态或手动覆盖车机文件。

## 维护方式

产品代码只在 feature/waze-6wa 维护。维护独立仓库时将测试工具提交到本地独立历史。用 git bundle create bmw-6wa-lab.bundle HEAD refs/heads/lab/6wa-agent 生成快照，在 lab/6wa-agent 发布分支的 lab 子目录同步源码和 bundle。bundle 只用于克隆，不能作为远程推送目标。以后升级时先结束旧试验并核验，审查目标提交、原版命令契约及输出，再更新 build.json 的提交和完整 SHA-256 清单，用新的隔离环境重新运行离线测试。不要让 Agent 自动追踪分支最新版本。若将来迁移到独立私有仓库，直接推送这条独立历史即可。
