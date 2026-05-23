# 股票新闻超级利好邮件推送系统实现计划

## 目标

基于已确认的设计文档，实现一个团队内部使用的美股自选股“超级利好”中文邮件推送系统。

设计文档：

- `docs/superpowers/specs/2026-05-18-stock-news-push-design.md`

## 技术栈假设

- 后端语言：Python 3.12
- Web/API：FastAPI
- 数据库：MySQL 8
- ORM/迁移：SQLAlchemy + Alembic
- 队列：Redis + RQ workers
- HTTP 抓取：httpx
- RSS 解析：feedparser
- 正文抽取：trafilatura 或 readability-lxml，按可用性选择
- 邮件：SMTP，配置支持后续替换为 SES/SendGrid/Mailgun
- AI 评分：通过可配置 provider 调用结构化输出接口
- 运行环境：连接服务器本地已部署的 MySQL 和 Redis
- 进程管理：MVP 先用命令行启动 app 和 worker，后续可接入 systemd 或 supervisor

## 阶段计划

### Phase 1: 项目骨架与运行环境

状态：complete

任务：

- 创建 Python 项目结构。
- 添加配置管理，支持 `.env`。
- 添加 MySQL 和 Redis 连接配置。
- 添加数据库和 Redis 连通性检查。
- 提供 app 和 worker 的本地启动命令。
- 添加基础日志配置。
- 添加健康检查命令或 API。

验收：

- 已完成：应用可以读取配置。
- 已完成：CLI、FastAPI app、worker 入口可启动。
- 已完成：MySQL/Redis 连通性检查命令可执行并返回结构化结果。
- 已完成：填入服务器本地 MySQL/Redis 真实 `.env` 参数后，连通性检查为 `ok`。

### Phase 2: 数据库模型与迁移

状态：complete

任务：

- 实现设计文档中的核心表。
- 添加必要唯一约束和索引。
- 添加 Alembic 初始化迁移。
- 写入基础 seed 数据结构，例如默认 source trust level。

验收：

- 已完成：可以创建完整 MySQL schema。
- 已完成：重复 URL、内容 hash、标准化事件、推送决策、邮件发送有唯一约束保护。
- 已完成：`alembic upgrade head` 成功执行到 `20260518_0001`。
- 已完成：默认数据源 seed 命令幂等，第二次执行返回 `changed: 0`。

### Phase 3: Watchlist 与 Source 配置

状态：complete

任务：

- 实现自选股配置读取和数据库维护逻辑。
- 实现数据源配置读取。
- 提供最小 CLI 或 API 用于列出、添加、启停 watchlist symbols 和 sources。

验收：

- 已完成：可以通过 CLI 添加、更新、列出、启停、删除美股 ticker。
- 已完成：可以通过 CLI 列出和启停 news sources。
- 已完成：source seed 已提供默认启用的 `sec-edgar`、`company-ir` 和默认禁用的 `finance-rss`。
- 已完成：后续 worker 可基于 enabled symbols 和 enabled sources 抓取。

### Phase 4: 采集与正文补全

状态：complete

任务：

- 实现 RSS connector，RSS 只作为链接发现入口。
- 实现 SEC/company IR connector 的接口边界。
- 实现 `Content Enricher`：抓原文页、提取正文、canonical URL、正文长度和 `content_quality_score`。
- 对 paywall、短正文、抓取失败做明确状态记录。

验收：

- 已完成：RSS 短摘要可作为发现入口写入 `raw_items`，状态为 `discovered`。
- 已完成：正文补全会抓取原文 URL，抽取正文、canonical URL 和 `content_quality_score`。
- 已完成：正文质量不足时会标记为 `content_too_short`，抓取失败会标记为 `article_fetch_failed`，不会被视为可评分正文。
- 已完成：重复 RSS item 会基于内容 hash 跳过，不重复写入。
- 已完成：本地 fixture 验证通过，测试 raw item 已清理。

### Phase 5: 标准化与候选规则

状态：complete

任务：

- 实现 ticker/company entity 匹配。
- 实现 normalized event 创建。
- 实现超级利好候选规则：
  - FDA/临床/监管成功。
  - 财报超预期并上调指引。
  - 重大合同或关键客户。
  - 收购/私有化/高溢价交易。
  - 大额回购或特别股息。
  - 战略合作。
  - 重大诉讼或监管胜利。

验收：

- 已完成：补全后的 raw item 可以匹配启用自选股并生成 normalized event。
- 已完成：重大合同 fixture 命中 `MAJOR_CONTRACT_OR_CUSTOMER` 规则，证据包含 major/multi-year contract、large enterprise customer、committed minimum purchases。
- 已完成：候选规则会跳过 rumor、unconfirmed、sponsored、non-binding 等弱信号，同时不会误伤 `not a rumor`、`not sponsored` 这类否定说明。
- 已完成：测试产生的候选事件、标准化事件、raw item 和临时自选股已清理。

### Phase 6: AI 评分与中文摘要

状态：complete

任务：

- 定义 AI 结构化输出 schema。
- 实现 AI provider 抽象。
- 实现提示词版本管理。
- 输出 `bullish_score`、`confidence_score`、`risk_flags`、中文标题、中文摘要、中文利好理由、中文风险提示。
- 保存模型版本、提示词版本和证据摘要。

验收：

- 已完成：AI 输出结构会在保存前校验分数范围、必填中文字段、版本字段和风险标记类型。
- 已完成：英文原文可以生成中文标题、中文摘要、中文利好理由、中文风险提示和中文证据摘要。
- 已完成：AI provider 抽象已实现，当前默认使用本地 `heuristic` provider，不依赖外部 API key。
- 已完成：同一候选事件、同一模型版本和提示词版本的评分幂等，重复执行会返回 `skipped`。
- 已完成：AI 输出校验失败或 provider 不支持时不会写入评分记录，也不会进入后续推送阶段。

### Phase 7: 决策引擎与去重

状态：complete

任务：

- 实现默认阈值：`bullish_score >= 90`、`confidence_score >= 85`。
- 实现来源可信等级校验。
- 实现正文质量校验。
- 实现严重风险标记阻断。
- 实现同一 ticker、事件类型、事件时间的推送去重。
- 为通过和拒绝的候选都写入 `push_decisions`。

验收：

- 已完成：被拒绝事件会写入 `push_decisions`，并保留明确中文原因和阈值快照。
- 已完成：已实现同一 ticker、事件类型、事件时间的已通过推送去重拦截。
- 已完成：RSS 发现源生成的低可信/低评分事件不会通过推送决策。
- 已完成：高可信官方来源、正文质量足够、评分达标且无阻断风险的事件可以通过推送决策。

### Phase 8: 中文邮件发送

状态：complete

任务：

- 实现中文邮件模板。
- 实现 SMTP dispatcher。
- 保存邮件正文快照、发送状态、失败原因和重试次数。
- 失败只重试邮件发送，不重新评分。

验收：

- 已完成：邮件正文解释性内容全部为中文。
- 已完成：英文只保留在股票代码、公司名、来源名、原文标题和 URL 等必要字段。
- 已完成：邮件失败会写入 `email_deliveries`，保留失败原因和重试次数。
- 已完成：失败重试只重试邮件发送，不重新评分、不重新决策。

### Phase 9: 队列编排与 worker

状态：complete

任务：

- 实现 RQ 队列：
  - `ingest.fetch`
  - `news.enrich_content`
  - `news.normalize`
  - `news.filter_candidate`
  - `news.ai_score`
  - `push.decide`
  - `email.send`
  - `dead_letter`
- 实现任务幂等 key。
- 实现失败重试和死信转移。

验收：

- 已完成：RQ worker 可以从 RSS 抓取自动推进到正文补全、标准化、候选规则、AI 评分和推送决策。
- 已完成：高可信官方来源测试记录可以从标准化阶段自动推进到 `email.send` 队列并写入邮件发送记录。
- 已完成：任务使用稳定幂等 job id，重复入队同一任务返回 `exists`，不会重复创建队列任务。
- 已完成：worker 支持 `--burst`，便于处理当前队列后退出；Windows 本地验证自动使用 RQ `SimpleWorker`。
- 已完成：任务最终失败时会通过失败回调进入 `dead_letter` 队列留痕。

### Phase 10: 测试、样本与文档

状态：complete

任务：

- 添加规则单元测试。
- 添加评分 schema 测试。
- 添加端到端模拟测试。
- 添加 README：环境变量配置、数据库迁移、运行 app、运行 worker、添加 ticker、发送测试邮件。
- 添加样本 fixtures：超级利好、普通利好、传闻、RSS 短摘要、重复新闻。

验收：

- 已完成：规则测试覆盖重大合同命中、传闻/未确认弱信号阻断，以及 `not a rumor`、`not sponsored` 等否定弱信号不误伤。
- 已完成：AI 测试覆盖本地启发式评分的中文字段输出和非法分数 schema 校验。
- 已完成：决策测试覆盖高质量官方事件通过、利好强度不足拒绝、阻断风险标记拒绝。
- 已完成：邮件测试覆盖解释性正文为中文，并避免把英文证据短语、规则名和模型版本暴露在邮件正文里。
- 已完成：队列测试覆盖稳定幂等 job id 和 payload 变化时 job id 变化。
- 已完成：README 已补充测试命令和样本 fixtures 说明，新人可以按 README 启动和验证 MVP。

## 风险与对策

| 风险 | 对策 |
| --- | --- |
| RSS 内容太短 | RSS 只做发现入口，必须进入正文补全 |
| paywall 导致正文不可用 | 降低正文质量评分，优先寻找 SEC/公司官方来源 |
| AI 误判利好 | 规则召回 + 结构化评分 + 高阈值 + 风险阻断 |
| 重复邮件 | content hash、canonical URL、dedupe key、push decision 唯一约束 |
| 数据源质量不稳定 | source trust level、抓取成功率监控、connector 可插拔 |
| 邮件失败 | 独立 email queue，只重试发送阶段 |
| 服务器本地 MySQL/Redis 配置差异 | 所有连接参数放入 `.env`，启动前执行连通性检查 |

## 当前状态

Phase 1 到 Phase 10 已完成；系统已具备 MVP 主链路、中文邮件推送、RQ 队列编排和核心测试覆盖。服务器本地已有 MySQL 和 Redis，Docker Compose 不是必需部署方式。

## 错误记录

| 错误 | 阶段 | 处理 |
| --- | --- | --- |
| `git add` 和 `git commit` 初次遇到 `.git/index.lock` 权限问题 | 设计文档提交 | 使用提升权限完成暂存和提交 |
| `pip install -e .[dev]` 构建 `sgmllib3k` wheel 时写入用户 pip cache 权限被拒绝 | Phase 1 依赖安装验证 | 改用 `.venv` 内 pip 并添加 `--no-cache-dir` |
| 默认 `127.0.0.1:3306` 和 `127.0.0.1:6379` 连接被拒绝 | Phase 1 连通性验证 | 代码正常返回结构化错误；需要填入服务器本地真实 MySQL/Redis 配置后复测 |
| 删除 normalized event 时 SQLAlchemy 尝试把 `candidate_events.normalized_event_id` 置空，触发 NOT NULL 约束 | Phase 5 测试数据清理 | 为 ORM relationship 增加 `cascade="all, delete-orphan"` 和 `passive_deletes=True` |

## 2026-05-19 Debian 12 部署分析与最新新闻验证

状态：complete

目标：
- 梳理 Debian 12 部署依赖、服务进程、数据库/Redis/SMTP/AI 配置和启动顺序。
- 在当前本地环境测试“最新新闻获取”是否能从真实外部来源抓取并进入处理链路。

步骤：
- [x] 读取 README、配置和 CLI 入口。
- [x] 读取 company-ir、SEC EDGAR、scheduler、worker 和运行方式。
- [x] 本地执行连通性、迁移状态和默认源检查。
- [x] 执行最新新闻抓取测试并查看 raw/event/decision 输出。
- [x] 汇总部署方案、验证结论和风险点。
