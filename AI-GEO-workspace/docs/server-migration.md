# GEO Radar 服务器迁移手册

目标是把程序、SQLite 数据、定时调度和执行队列放在同一台常开的服务器，个人电脑只用来访问。工程包只提供程序，迁移数据和登录凭据需单独处理。未完成切换前，任务仍由原电脑执行。

使用 Alibaba Cloud Linux 3 或 2 GiB 小内存实例时，先读[阿里云接入说明](aliyun-linux-3.md)。预检和空白预览都可以在导出业务数据前完成。

## 先确定运行方式

| 服务器环境 | 启动参数 | 能运行什么 |
| --- | --- | --- |
| 已登录图形桌面的 Windows 或 Linux，已安装 Microsoft Edge | `run --web` | 原有消费端网页任务、已配置的 API 任务、内容工作室与统计。适合保留现有网页监测方式 |
| 无桌面的 Linux 或 Windows | `run` | 工作台、内容工作室、历史统计、调度与 API 执行。纯网页计划跳过入队，混合计划仍整批入队且其中的网页任务暂停。先停用不适用的混合计划 |
| 先验收数据 | `preview` | 用数据库临时副本查看当前品牌，禁用写请求、调度和派发。切换品牌、保存、生成、发布均不可用。预览不复制截图 |

网页任务需要在服务器上的专用 Edge 逐个平台登录并检查控件。原电脑的登录信息不会迁移。保持服务器桌面会话可用，注销、重启后尚未登录、平台要求验证都可能中断执行。遇到平台验证需要本人操作。服务器无法保证网站永不要求验证。API 和网页分开统计，程序不会把网页计划自动改成 API。多品牌数据都可迁移，调度只运行当前选中的品牌。

## 一、在原电脑生成私有数据副本

可以先演练一次。正式切换时务必重新导出最新副本，使用新目录。先等运行中的任务完成，在顶部暂停队列，保存稿件及表单，检查各平台有无未发送草稿，退出专用页面。正式切换时再关闭原电脑的后台与自动启动。工作目录为原项目根目录，示例数据位于 `runtime`。如设置过 `JUNHE_HOME`，使用实际数据目录。

```powershell
# 仅正式切换时执行，停止原电脑调度并禁用登录自启
.\.venv\Scripts\python.exe .\desktop_service.py --disable-autostart
# 确认原服务已经退出，再导出到一个尚不存在的独立目录
.\.venv\Scripts\python.exe .\server_transfer.py export --home .\runtime --out D:\GEO-private\handoff-01
.\.venv\Scripts\python.exe .\server_transfer.py verify --home D:\GEO-private\handoff-01
```

如需要迁移任务截图，在导出命令末尾添加 `--screenshots`。只拷贝静态程序包与单独生成的私有数据目录。通过已授权的私有连接传输，限制数据目录仅服务账号可读写。私有副本含企业资料、历史回答、文章与平台设置，不要提交到 Git、发到公共网盘或放在网站静态目录。不要复制仍在使用的数据库文件、浏览器资料目录、`.venv` 或 `.env`。

## 二、安装并校验

用专用服务账号解压工程。服务器入口要求 Python 3.11 及以上，建议使用 3.11 或 3.12。把私有目录整体复制到下方 data 所指的位置，确保该目录内直接有 `projects.sqlite3` 和 `workspace.sqlite3`。保留一份未运行过的原始备份。目录必须位于本机持久化磁盘。验收前在服务器重新配置实际需要的模型与密钥，可参考 `.env.example`，只在服务器本地设置。未配置写作模型仍能使用本地提纲与人工写稿。

**Windows** 在解压后的工程根目录运行

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server_transfer.py verify --home D:\GEO\data
.\deploy\Start-GeoServer.ps1 -DataDirectory D:\GEO\data -Mode check
.\deploy\Start-GeoServer.ps1 -DataDirectory D:\GEO\data -Mode preview
```

**Linux** 示例工程目录为 `/opt/geo-radar`，已将数据交给服务账号 `georadar` 管理

```bash
cd /opt/geo-radar
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server_transfer.py verify --home /var/lib/geo-radar/data
.venv/bin/python geo_server.py check --home /var/lib/geo-radar/data
.venv/bin/python geo_server.py preview --home /var/lib/geo-radar/data
```

校验文件摘要应在首次正式启动前完成。正式运行会写数据库，之后不能再用旧清单验证新记录。核对项目数、任务数、文章数、启用计划数和暂停项目数。清单文件为 `transfer-manifest.json`。`active_web_questions`、`active_api_questions` 分别表示当前品牌已启用计划的网页和 API 题量，`active_web_platforms` 列出需要桌面登录的平台。实际入队量仍受每日额度和新题去重影响。默认迁移副本已暂停每个品牌的总队列与网页派发。准备使用网页时，在服务器交互桌面下给 check 加上 `--web` 或 `-Web`，通过环境检查后还需要实际检查平台窗口。

## 三、访问和切换

服务只监听 `127.0.0.1:8020`。可在服务器远程桌面内打开 [运营页](http://127.0.0.1:8020/#operations)。如果已有 SSH 访问，可在自己电脑上用下列命令建立隧道，替换账号与主机名。

```bash
ssh -N -L 127.0.0.1:18020:127.0.0.1:8020 user@server
```

然后在自己电脑打开 [服务器工作台](http://127.0.0.1:18020/#operations)。不要直接开放 8020 端口。关闭隧道后服务器进程仍可独立工作，前提是已使用常驻服务或保持服务器桌面任务运行。

预览通过后用 Ctrl+C 关闭预览。在**原电脑后台已停止**、服务器端已核对环境和私有数据后，选择下列一种方式启动，避免启动多个进程。请勿在服务器上运行桌面版 `start.bat`。

- Windows 网页模式，在服务器已登录的桌面执行 `.\deploy\Start-GeoServer.ps1 -Mode run -DataDirectory D:\GEO\data -Web`。可在任务计划程序中配置该用户登录时运行，选“只在用户登录时运行”，操作为 `powershell.exe`，参数为 `-NoProfile -File "D:\GEO\app\deploy\Start-GeoServer.ps1" -Mode run -DataDirectory "D:\GEO\data" -Web`。将工程路径替换为实际位置，关闭运行时长限制，已有实例时不要再启动。
- Linux 网页模式，在已登录的持久图形桌面执行 `.venv/bin/python geo_server.py run --home /var/lib/geo-radar/data --web`。确认桌面和 Edge 正常后，再按实际桌面环境配置会话自启。
- Linux API 模式，示例单元已设置 `--low-memory`，仅运行 API 执行器。确认服务账号、权限和路径后，由管理员安装。下面的命令只在目标服务器执行。Windows API 模式可去掉 `-Web`，按服务器开机任务运行。

```bash
sudo install -m 0644 deploy/geo-radar.service /etc/systemd/system/geo-radar.service
sudo systemctl daemon-reload
sudo systemctl enable --now geo-radar
sudo systemctl status geo-radar
```

工作台检查清单

1. 核对顶部服务模式和当前品牌。查看 `/api/health`，正式模式的 `worker_alive`、`scheduler_alive` 均应为 true。单机进程锁只能拦截使用同一数据目录的第二个执行器。
2. 核对计划时间、最近入队日期、历史任务和剩余额度。检查待执行列表，已发送或不确定的记录不要重复发送。项目仍按北京时间调度。
3. 网页模式逐个平台重新登录，检查输入框、发送方式和新对话。在「平台」恢复网页任务，再在顶部继续队列。API 模式先检查 API 配置与计划使用的渠道，再继续队列。
4. 迁移后观察一次实际定时入队与完成状态。保持原电脑的后台关闭，只用浏览器访问服务器。内容工作室的排期仍为提醒，发布需要审核与登记。

## 故障及回退

- 找不到数据目录或校验失败时停止切换，重新传送完整备份。启动入口不会悄悄创建新品牌。
- 仅预览失败或服务尚未产生新记录时，关闭服务器进程，确认只剩原电脑一份执行器，在原电脑运行 `start.bat`，按原状态恢复队列。
- 服务器已产生记录时，先暂停并等任务结束，再停止服务器、备份并导出最新数据。在独立目录核验后再切回。不要拿旧库覆盖新库，也不要同时恢复两边的队列。
