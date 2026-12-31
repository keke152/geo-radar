# GEO Radar · 品牌雷达

**GEO 运营 · 品牌内容创作与分发 · AI 提问监测**

![GEO Radar 品牌雷达](AI-GEO-workspace/docs/images/showcase/cover.png)

![Python 3.10–3.13](https://img.shields.io/badge/Python-3.10%E2%80%933.13-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![Playwright](https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white) ![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0B6477)

面向生成式搜索的多平台品牌可见度观察工作台。围绕一个业务主题，为豆包、DeepSeek、Kimi、千问、腾讯元宝和知乎直答分别规划问题，保存实际提示词、回答、截图与来源，让每一次观察都有可回看的依据。

[界面预览](#界面预览) · [核心能力](#核心能力) · [快速开始](#快速开始) · [完整使用说明](AI-GEO-workspace/README.md) · [架构与指标](AI-GEO-workspace/docs/architecture.md)

## 2.4.1 · 修正品牌核查计划的出题数量

历史项目可能同时把品牌填在「品牌别名」和「企业简称」里。每日计划现在沿用提及统计的名称规则，保留品牌问题，继续排除直接给出公司名称的主体核查题。项目设置、已入队的任务与去重历史保持原样，不自动补跑已调度的批次。可在「计划」中点「预览下次新题」查看预计题量。

## 2.4.0 · 从监测回答到写作简报

左侧「品牌与内容」把选题、查来源和写稿放在一起。「AI 提问监测」保留任务、统计、关键词、记录和计划。「工作区」可以管理资料、平台和设置。

1. **找值得补写的问题。** 打开「GEO 运营 → 选题机会」，按时段、平台和问法筛选。选择「提品牌，未提企业」或「提品牌，缺企业全称」，再点「主体与授权」查看原回答。配置竞品后，还能筛出提到竞品却没提本品牌的回答。
2. **核实来源。** 「来源分析」列出回答正文里的域名、平台分布和对应原问题。每条回答的同一域名只算一次，排除问题自带的相同网址。占比以筛选后含链接的回答为分母，一条回答可涉及多个域名。网址出现不能证明平台引用、推荐或收录。
3. **生成简报。** 每个主题或域名会优先从不同平台预选最多三个尚未关联稿件的问题。可改选一至五题，展开已选问题指定主问句。点「生成写作简报」后，核对结构、资料要求和目标平台，再创建本地稿件。切换分组或筛选会重新预选。
4. **写稿与复查。** 「内容工作室」也可以直接输入读者问题，或使用九种模板。选题清单只填空白稿，主稿可以追加未覆盖的问题和带出处、在有效期内的事实。正文检查仅匹配文字。发布后登记原文网址，在「发布复盘」查看相关回答。

企业简称与品牌名称或别名完全重名时，只按品牌统计。企业全称单独匹配，原设置与历史回答保持不变。选题按问题中的关键词归类，回答数只代表本项目的观测量。自然发现排除指名与指定来源的核查问题，运营页还会排除点名已配置竞品的问题。

下面三张截图使用虚构的咖啡器具项目。生成简报不请求模型，也不会自动发问或发布文章。

![GEO 运营与选题机会](AI-GEO-workspace/docs/images/geo-operations.png)

<details>
<summary>查看来源分析与内容工作室</summary>

![来源分析与平台分布](AI-GEO-workspace/docs/images/geo-sources.png)

![内容工作室与写作模板](AI-GEO-workspace/docs/images/studio-templates.png)

</details>

## 2.3.0 · 对比品牌、企业和竞品的提及率

在「统计」选好时段、平台、通道和统计范围，再打开「提及对比」。只读取当前项目中已核对的回答。今天与昨天比较到同一时刻，近 7 天与此前 7 天对比，选择某个小时则对比前一天的同一时段。变化以百分点表示，缺少样本时显示「—」。

- **查看提及差距**。分别统计品牌、企业（含别名）和企业全称。表格的分母是本期或上期计入的全部回答。「回看问题」另列提到品牌的回答中，有多少条同时提到企业。
- **添加竞品**。每行写一个品牌，别名用竖线分隔，如 `南栀 | 南栀器具`。每个项目最多保存 5 个竞品。用当前名称和别名重新分析两期数据，同一条回答中同一对象只计一次。多个竞品可同时命中，各项占比无需相加。
- **从问题到文章**。选「提到品牌，未提企业」或「提到竞品，未提本品牌」，展开原回答核对，再点「转为选题」。内容工作室会带入主问句和可编辑的写作简报。创建和发布仍需另行操作。
- **单独看自然发现**。对比时会额外排除问题或提示词中指名本项目和已设置竞品的样本。网页样本缺少自然发现时，可从提示进入任务草稿，检查主题与平台后再生成问题。不会自动发送，也不会覆盖已有草稿。

「复制对比简报」仅包含筛选范围和汇总数据。不同时间段的问题、平台和样本量可能不同，名称出现不表示推荐，也不能单凭差值判断某篇文章的效果。

![提及对比与问题回看，使用离线演示数据](AI-GEO-workspace/docs/images/visibility-compare.png)

## 2.2.4 · 从工作日报回看问题

打开「统计 → 工作日报」，展开「品牌与企业同时提及」。只有同一条已核对回答中同时出现品牌和企业名称，才计入这里的条数。占比以当日全部已核对样本为分母。

- 回答条数按样本统计。问题清单跨平台去重，保留每个问题最近的一条命中记录，最多展示 5 个问题。
- 可查看原回答、企业全称与简称的命中情况，以及提示词是否包含企业名称。提示词未写企业名也可能受到对话上下文影响，不能据此判断自然推荐率。
- 「复制问题」仅复制日期、平台和问题。「复制日报」仍为三点简报，二者均不带出原回答或私人备注。

![工作日报中的问题清单，使用离线演示数据](AI-GEO-workspace/docs/images/daily-report.png)

## 2.2.3 · 北京时间自动切日

工作日报和关键词按日查看默认显示今天。页面跨过零点或电脑唤醒后会自动更新。手动选定历史日期后，可点「回到今天」。重新打开日报或再次进入关键词按日视图，也会回到今天。未保存的日报补充内容仍按日期暂存在当前标签页。

## 2.2.2 · 平台连接与每日新题

- 连接向导按选定的快捷键或按钮发送。选用 Enter 或 Ctrl + Enter 时，输入框为空导致按钮隐藏也能保存。
- 平台页显示排队条数、上次检测时间和暂停原因。先保留草稿，核对原会话并确认输入框为空，再点「检查并继续」。这只解除当前平台的阻塞，网页发送和总队列保留原设置。
- 程序已填入问题但发送前遇到验证或控件异常时，任务留在「需处理」。先查看任务详情和原对话，确认没有手动发送后才重新排队。
- 指定品牌的「渠道证据检查」每日新题增加了品牌运营、商品标识和售后责任等角度，沿用主题、平台和条数。提问不预填企业名称，品牌定向问题与自然发现分开统计。

## 2.2.1 · 云端工作台与内容工作室

从「GEO 运营」查看品牌在回答中的出现情况，打开原问题生成写作简报。在「内容工作室」核对品牌事实、写稿、审核、登记发布并安排复测。提问监测与文章创作分别保存。

每日计划可以按原主题、平台和题量生成新问题，也可以复用固定题目。计划清单分别展示入队、实际发送、完成与待处理数量。切换到云端后，只保留一端调度。

- [服务器迁移与回退](AI-GEO-workspace/docs/server-migration.md)
- [阿里云 Linux 3 接入](AI-GEO-workspace/docs/aliyun-linux-3.md)
- [云端浏览器、Windows 入口与双窗口配置](AI-GEO-workspace/docs/cloud-desktop.md)

## 界面预览

以下均是项目真实页面，使用隔离的演示企业、演示记录与统计占位内容。图中的回答与数字用于展示界面，不代表真实平台结果或品牌效果。[截图生成说明](AI-GEO-workspace/docs/images/showcase/README.md)

### 01 / 工作区：每条任务，都有明确状态

![任务工作区](AI-GEO-workspace/docs/images/showcase/workspace.png)

任务按进行中、需处理和已完成分组，支持按平台、创建时间或关键词筛选。上方概况随筛选更新。

### 02 / 问题规划：一个主题，拆成不同问题

![分平台问题规划](AI-GEO-workspace/docs/images/showcase/planner.png)

六个平台独立维护问题卡片，可逐条修改、移除并预览完整提示词。每批最多 30 条，每个平台最多 5 条，确认创建后才提交执行任务。

### 03 / 可见度观察：分清品牌、企业与链接

![GEO Radar 可视化看板（隔离演示数据）](AI-GEO-workspace/docs/images/showcase/insights.png)

看板随时间、平台、通道与统计口径更新。趋势图支持悬停预览、单日分时查看与时段筛选。平台对比的数值可回查提示词，工作日报可复制当天三点简报。

### 04 / 记录与导出：保留完整观察链路

![回答记录与导出](AI-GEO-workspace/docs/images/showcase/records.png)

记录页提供「今天」「昨天」「近 7 天」和自选起止时间。打开任务详情即可复制提示词或回答，Excel 与 CSV 导出使用当前筛选条件。清理后的记录可在回收站恢复。

<details>
<summary>查看任务详情</summary>

![任务详情中的原问题、提示词和平台回答](AI-GEO-workspace/docs/images/showcase/task-detail.png)

</details>

### 每日计划与关键词

![每日计划清单](AI-GEO-workspace/docs/images/showcase/schedule.png)

计划清单显示最近入队、下次调度和暂停等状态，时间采用北京时间。计划可保存每个平台最多 30 条问题。

![关键词提及汇总](AI-GEO-workspace/docs/images/showcase/keywords.png)

按时间和平台查看监测词的命中回答数、占比及平台分布，支持导出当前范围的 CSV。

### 产品首页与平台卫星轨道

![交互式地球产品首页](AI-GEO-workspace/docs/images/showcase/home.png)

高清地球和六条独立轨道在本机渲染。可拖动地球，暂停或反转轨道，从左侧输入主题开始规划问题。

## v2.1.0 多品牌项目

![GEO Radar 品牌项目选择（隔离演示数据）](AI-GEO-workspace/docs/images/showcase/project-picker.png)

点击侧栏的品牌项目名，即可新建或切换项目。每个项目有独立的任务、资料、关键词、计划、统计和导出。升级后，原有记录留在原品牌项目中。

队列和每日计划随当前项目执行。新项目从空白工作区开始，网页通道按项目配置。升级或迁移请保留整个本机数据目录。

## v2.0.1 可靠性更新

修复豆包虚拟列表导致原问题缺失、回答无法关联的情况；补齐DeepSeek非原生新对话入口识别。识别登录、安全验证和限流后暂停自动操作，连接失败退避，保留已有登录窗口与用户草稿。[更新与验证说明](AI-GEO-workspace/docs/platform-reliability-v201.md)

## 核心能力

| 能力 | 具体实现 |
| --- | --- |
| 多品牌项目 | 切换独立品牌工作区，按项目保存任务、资料、计划和统计 |
| 分平台问题规划 | 六个平台独立词库、本地模板、问题编辑与完整提示词预览 |
| 三种观察目标 | 自然发现、品牌信息核对、来源核验，使用不同问题与统计口径 |
| 网页与 API 通道 | 专用 Edge 会话、本人登录与控件标定；四个平台的官方 API 适配 |
| 任务执行与恢复 | SQLite 队列、同平台顺序执行、跨平台并行、间隔与额度控制、幂等批次 |
| 证据留存与核对 | 保存实际提示词、回答、截图、来源及发送阶段，支持采集校验与人工核对 |
| 观察、计划与导出 | 交互式统计看板、每日问题整理与计划快照，Excel／CSV／Markdown 导出 |

### 平台与通道

| 平台 | 网页通道 | 官方 API 通道 | 默认问题方向 |
| --- | :---: | :---: | --- |
| 豆包 | ✓ | 火山方舟 | 消费选择与常见疑问 |
| DeepSeek | ✓ | ✓ | 原始证据与比较依据 |
| Kimi | ✓ | Moonshot | 文档研究与信息缺口 |
| 千问 | ✓ | DashScope | 产品规格与选品比较 |
| 腾讯元宝 | ✓ | — | 微信生态可访问公开线索 |
| 知乎直答 | ✓ | — | 问答观点与原始依据 |

提问方向是本项目的查询设计，不是平台独占信源或推荐权重。网页通道需要本人登录和校准，API 需要对应 Key 与可用模型；适配范围不代表六个平台均已完成实站端到端发送验收。[平台策略与证据](AI-GEO-workspace/docs/platform-strategies.md)

## 工作流程

```mermaid
flowchart LR
    A[业务主题与企业资料] --> B[按平台生成问题]
    B --> C[编辑与提示词预览]
    C --> D[确认创建 / SQLite 队列]
    D --> E[专用 Edge 网页]
    D --> F[官方 API]
    E --> G[采集与核对]
    F --> H[回答记录]
    G --> H
    H --> I[分通道统计 / 证据回看 / 导出]
```

| 目标 | 适合的问题 | 统计口径 |
| --- | --- | --- |
| 自然发现 | 不给出企业、品牌与官网，观察行业问题会出现什么 | 符合口径的独立、已核对非空回答 |
| 品牌信息核对 | 直接询问品牌名称、运营企业和公开介绍 | 与自然发现分开 |
| 来源核验 | 追溯主体、日期、原文与链接 | 不计入自然发现 |

## 快速开始

需要 **Windows 10/11、Python 3.10–3.13 和 Microsoft Edge**。这是源码应用，首次安装依赖需要网络。

```powershell
git clone https://github.com/keke152/geo-radar.git
cd geo-radar\AI-GEO-workspace
.\start.bat
```

也可以下载 ZIP，进入 `AI-GEO-workspace` 目录，双击 `start.bat` 或 `open_client.bat`。后台就绪后打开 Edge 应用窗口，本机地址为 [http://127.0.0.1:8020/](http://127.0.0.1:8020/)。

1. **准备资料**：确认企业、品牌与官网，逐条核准允许外发的资料卡。
2. **连接平台**：本人在专用 Edge 登录，检查输入框、发送方式和新对话入口并保存。
3. **规划问题**：填写主题、选择目标与平台，逐条编辑问题，预览实际提示词。
4. **执行与回看**：确认创建后进入队列，在记录与统计中核对回答、来源和样本口径。

本地规划与预览不调用模型；外部执行需要对应的平台配置。每日执行计划保存后默认不启用，核对出题方式和平台后再启用。

<details>
<summary>API 配置与后台控制</summary>

复制 `AI-GEO-workspace/.env.example` 为同目录下的 `AI-GEO-workspace/.env`，只在本机填写需要的 `ARK_API_KEY`、`DEEPSEEK_API_KEY`、`MOONSHOT_API_KEY` 或 `DASHSCOPE_API_KEY`，重启后在平台页选择 API 通道及实际可用的模型 ID。

API 与消费端网页能力分别解释，API 不一定具备 App 的联网工具。`open_browser.bat` 使用普通浏览器；`stop_background.bat` 临时停止后台；`disable_autostart.bat` 取消登录自启并停止后台。升级时保留本机 `runtime` 与 `.env`。[后台说明](AI-GEO-workspace/docs/background-service.md)

</details>

## 工程结构与验证

```text
AI-GEO-workspace/
├─ app.py / config.py          HTTP 接口、配置与产品信息
├─ platform_planner.py         分平台词库、问题与每日计划
├─ engine.py / storage.py      任务队列、调度与 SQLite 持久化
├─ browser_bridge.py           专用 Edge 会话与网页采集
├─ providers.py                官方 API 适配
├─ insights.py                 统计口径与观察报告
├─ record_export.py            Excel 模板与原始回答导出
├─ static/                     客户端界面、地球场景与交互
├─ tests/                      隔离 HTTP、DOM 与交互回归
└─ docs/                       架构、使用说明与界面截图
```

2.4.1 在 Windows 上通过 **443 项 Python 测试**、**17 组离线检查脚本**和 **7 项 Node.js 测试**。新增检查覆盖企业简称重名、域名去重、选题简报、事实有效期、稿件关联和草稿保留。浏览器测试使用隔离数据，未向真实 AI 平台发送问题或发布文章。

```powershell
# 在 AI-GEO-workspace 目录执行
.\.venv\Scripts\python -m unittest discover -s tests -p "test_*.py" -v
.\.venv\Scripts\python tests\ui_submission_checks.py
.\.venv\Scripts\python tests\connection_wizard_checks.py
.\.venv\Scripts\python tests\daily_report_checks.py
.\.venv\Scripts\python tests\geo_operations_checks.py
.\.venv\Scripts\python tests\editorial_checks.py
.\.venv\Scripts\python tests\visibility_compare_checks.py
node --test tests\editor_checks.js
.\.venv\Scripts\python tests\showcase_capture.py
```

2026-11-11 已修复定时调度异常退出、提交期间草稿丢失、刷新重试重复创建、Host 校验与特殊字符 Excel 导出问题。[检查与优化记录](AI-GEO-workspace/docs/project-review-2026-11-11.md)

## 使用与指标边界

- 问题草案来自本地模板，不是实时热词、搜索量或平台排名分析。
- 名称出现代表文本提及；正文官网地址不等于来源引用；发送资料不代表永久收录。
- 自动校验检查回答对应与生成结束状态，不验证回答中的事实。不同措辞、网页／API 以及引导样本分别解释。
- 当前是绑定 `127.0.0.1` 的本机单用户工作台。关机、休眠或退出登录期间不运行；验证码与登录失效由本人处理。

## 文档与其他项目

[完整使用说明](AI-GEO-workspace/README.md) · [架构与指标](AI-GEO-workspace/docs/architecture.md) · [分平台策略](AI-GEO-workspace/docs/platform-strategies.md) · [记录、导出与回收站](AI-GEO-workspace/docs/records-export-and-trash.md) · [截图复现说明](AI-GEO-workspace/docs/images/showcase/README.md)

本仓库由原 `keke152/code` 更名，保留既有提交与三个旧项目目录；这三个项目继续在各自的独立仓库维护：

| 项目 | 独立仓库 |
| --- | --- |
| Commerce Insight · 知购 | [commerce-insight](https://github.com/keke152/commerce-insight) |
| Thesis Agent Workbench · 学术同行 | [thesis-agent-workbench](https://github.com/keke152/thesis-agent-workbench) |
| AlphaLens Stock Lab | [alphalens-stock-lab](https://github.com/keke152/alphalens-stock-lab) |
