# GEO Radar 2.2.1 ｜ 阿里云接入说明

适用目标为 Alibaba Cloud Linux 3.2104 LTS、x86_64、2 核、2 GiB 内存的 ECS。先完成第 1 步即可。此时原电脑继续按原设置运行，暂时不用传业务数据、安装面板、换系统或调整公网端口。

## 1. 先做只读检查

1. 在阿里云 ECS 实例详情选择「远程连接」，通过已授权的 Workbench SSH 会话登录。打开左侧「文件管理」，把桌面上的 `ecs_check.py` 上传到当前终端所在目录。工程包里的 `deploy/ecs_check.py` 是同一个文件。可用 `pwd` 确认当前目录，保持路径私密。
2. 在服务器终端用普通账号执行下方命令。预检支持 Python 3.6 及以上，无需安装项目。若显示找不到文件，先核对上传目录。若找不到 python3，记录提示即可。

```bash
python3 -IBS ecs_check.py
```

只需保留从「GEO Radar · 服务器只读预检」开始的输出。脚本只读取系统资源和环境信息，检查 Python 模块，并在内存里验证 SQLite 的 JSON 查询。它不联网、不安装软件、不打开业务库，输出不含账号、IP、密钥或目录名。请勿发送终端登录记录、密码、验证码或私钥。

[阿里云 Workbench 文件管理说明](https://help.aliyun.com/zh/ecs/user-guide/use-workbench-to-upload-a-file-to-a-linux-instance)中说明了 SSH 文件上传方式。通过会话管理连接时，文件管理可能不可用，可使用已有的授权 SSH 连接。无需为预检放宽安全组。

## 2. 看报告决定下一步

| 预检结果 | 接下来的操作 |
| --- | --- |
| 有兼容的 Python，venv、ensurepip 和 SQLite 全通过 | 先验证空白项目启动 |
| 缺少可用 Python 3.11 或以上版本 | 由管理员按[阿里云 Python 安装说明](https://help.aliyun.com/zh/alinux/support/install-a-newer-python-3-on-alibaba-cloud-linux-3)准备独立的 Python 3.11，保留系统解释器。标准版可用 `sudo yum install python3.11`，完成后再预检 |
| SQLite 检查未通过 | 检查该 Python 链接的 SQLite，要求 3.24 及以上并支持 JSON 函数。先解决依赖再迁数据 |
| 图形显示变量或 Edge 未检测到 | 仍可试运行工作台。SSH 会话可能看不到已有桌面，网页任务须在实际图形会话里再检查 |
| 可用内存很少，或磁盘不足以保存工程、数据、临时副本与回退备份 | 暂停迁移，先核对已有服务和峰值占用。不要直接终止其他业务进程 |

控制台曾提示内存风险和待修复漏洞。迁入品牌资料、账号登录和密钥前，按实例核对[安全中心漏洞记录](https://help.aliyun.com/zh/security-center/user-guide/view-and-handle-vulnerabilities)与备份状态。单次空闲读数无法证明浏览器运行时有足够内存。

## 3. 用空白项目验证工作台

在新目录解压工程，以普通账号进入包含 `geo_server.py` 的 `GEO-Radar` 目录。下面使用 Python 3.11，若预检通过的是 3.12，可替换第一行的命令名。安装依赖需要访问软件源。

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-server.txt
.venv/bin/python geo_server.py preview --demo
```

预览使用临时品牌「预览品牌」。无法写入，不调度、不发送，不需要真实密钥。保持终端运行，在服务器的另一个终端执行以下命令。

```bash
curl -fsS http://127.0.0.1:8020/api/health
```

检查 `version` 为 `2.2.1`、`server_mode` 为 `preview`，`queue` 中的 `worker_alive` 和 `scheduler_alive` 均为 `false`。如端口被占用，预览命令可追加 `--port 8021`，并相应修改检查地址和隧道目标端口。

已有 SSH 登录权限时，可在个人电脑的 PowerShell 执行下方命令，把 `user@server` 换成已有 SSH 账号和主机。

```powershell
ssh -N -L 127.0.0.1:18020:127.0.0.1:8020 user@server
```

保留隧道，在个人电脑打开 [服务器预览](http://127.0.0.1:18020/#operations)。本机原工作台使用 8020，预览入口使用 18020。服务只监听回环地址，请保持 8020 不对公网开放。测试后分别用 Ctrl+C 结束预览和隧道。

## 4. 用私有副本验收，最后再切换

按完整包内 `docs/server-migration.md` 的步骤导出、传输和核验私有数据。保留原始备份，单独存放数据目录，绝不把运行中的数据库连同浏览器目录打包。下例假设数据目录是 `/var/lib/geo-radar/data`。

```bash
.venv/bin/python server_transfer.py verify --home /var/lib/geo-radar/data
.venv/bin/python geo_server.py check --home /var/lib/geo-radar/data --low-memory
.venv/bin/python geo_server.py preview --home /var/lib/geo-radar/data
```

核对品牌、历史任务、文章、计划数量及 `active_web_questions` 和 `active_api_questions`。预览结束后按 Ctrl+C。正式切换前，原电脑应等当前任务结束，暂停队列，停用本机后台和自启，再导出并核对最新副本。任何时候只保持一个正式执行端。

### 仅工作台和 API 执行

```bash
.venv/bin/python geo_server.py run --home /var/lib/geo-radar/data --low-memory
```

正式运行有调度器。仅 API 模式跳过纯网页计划，不标记当天已执行，也不扣这批题的额度。切回网页模式时，若计划当天已到点仍可能补跑。混合计划仍整批入队，其中网页任务暂缓派发，建议先停用不适用的混合计划。现有网页任务不会自动变为 API 任务。

前台命令用于验收。关机后持续运行需在服务器配置常驻服务。`deploy/geo-radar.service` 是仅 API 的 systemd 示例，要求服务账号 `georadar`、工程目录 `/opt/geo-radar` 和可写的数据目录。按迁移手册核对路径和权限后再启用。

### 保留网页监测

[Playwright 的 Linux 支持列表](https://playwright.dev/python/docs/intro)未列出 Alibaba Cloud Linux 3。需要在服务器的持久图形会话内完成 Edge 兼容性与内存实测，不能仅凭环境变量和预检结果判定可用。不要与 API 服务同时启动。

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python geo_server.py check --home /var/lib/geo-radar/data --low-memory --web
```

确认桌面可用、原执行端已停并且迁移副本仍在暂停状态，方可在该图形会话内启动。

```bash
.venv/bin/python geo_server.py run --home /var/lib/geo-radar/data --low-memory --web
```

- 逐个平台登录、检查控件并保存配置。手动打开的专用窗口由本人确认无草稿后关闭。先验证单个平台，再考虑恢复完整计划。
- 低内存模式一次执行一个任务，优先处理同一平台。自动打开的专用窗口在回答已确认、没有待办或草稿等条件满足后才会尝试释放。遇到验证、未确认回答或其他异常会保留现场，需本人处理。
- 默认检测到可用内存低于 320 MiB 时暂缓派发，回升到 384 MiB 后恢复。可用 `--reserve-mib` 调整起始阈值，恢复线高 64 MiB。读不到有效内存数据时不能据此防止内存耗尽。串行执行不能保证 2 GiB 足够。
- 在服务器配置桌面会话自启，确认关闭个人电脑后服务器桌面仍在，验证一次定时入队、回答采集和保存，再决定长期运行方式。平台验证、桌面注销或服务器重启后未登录都可能需要人工介入。
- 回退时先暂停并停止服务器端。若已产生新记录，先备份并导出最新数据，校验后再恢复原电脑，防止重复执行和历史丢失。

配置图形会话和双窗口时，请继续阅读[云端桌面与本地入口](cloud-desktop.md)。
