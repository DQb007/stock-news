# 股票新闻超级利好邮件推送系统

团队内部使用的美股自选股新闻推送系统。系统只在识别到高置信度“超级利好”事件时发送中文邮件。

## 当前进度

已完成 Phase 1 到 Phase 10，当前系统已经具备从新闻发现、正文补全、事件标准化、超级利好候选筛选、AI 评分、推送决策、中文邮件发送、RQ worker 队列编排到核心测试覆盖的 MVP 链路：

- Python 项目结构。
- `.env` 配置读取。
- MySQL 和 Redis 连接配置。
- MySQL/Redis 连通性检查。
- FastAPI 健康检查入口。
- RQ worker 启动入口。
- Alembic 数据库迁移入口。
- Watchlist 和数据源管理。
- RSS 发现与正文补全。
- 标准化事件和超级利好候选规则。
- AI/provider 抽象、本地启发式评分、中文邮件素材字段。
- 推送决策引擎、高阈值过滤、风险阻断和同事件去重。
- 中文邮件模板、SMTP 发送、失败留痕和邮件重试。
- RQ 队列 job 编排、稳定幂等 job id、worker `--burst` 验证和死信回调。
- 核心单元测试与样本 fixtures，覆盖弱信号误报、AI 输出校验、推送阈值、中文邮件正文和队列幂等。

## 环境配置

复制 `.env.example` 为 `.env`，填入服务器本地 MySQL 和 Redis 配置：

```powershell
Copy-Item .env.example .env
```

关键配置：

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=stock_news
MYSQL_USER=stock_news
MYSQL_PASSWORD=change-me

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=

SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_RECIPIENTS=
SMTP_RECIPIENT_GROUP=internal-team
SMTP_USE_TLS=true

AI_PROVIDER=heuristic
AI_MODEL=
AI_API_KEY=

NEWS_MAX_AGE_HOURS=24
```

默认使用本地 `heuristic` provider，不依赖外部 AI API key。若 `AI_PROVIDER` 配置为 `http://` 或 `https://` URL，系统会按 OpenAI-compatible `/v1/chat/completions` 调用外部模型；调用失败或返回结构不合法时，会回退到本地 `heuristic` provider，避免中断队列链路。

`NEWS_MAX_AGE_HOURS` 是新闻时效性闸门，默认 24 小时。超过该时间窗口的新闻不会进入标准化候选链路，决策阶段也会再次兜底拒绝，避免旧新闻触发“最新利好”邮件。

## 安装依赖

```powershell
python -m pip install -e .[dev]
```

## 测试与本地验证

运行核心测试：

```powershell
python -m pytest -q
```

运行代码风格检查：

```powershell
python -m ruff check .
```

运行编译检查：

```powershell
python -m compileall src migrations
```

`tests/fixtures/` 中包含普通利好、传闻和重复 RSS 样本，用于验证系统不会把短摘要、传闻或重复新闻误推送为“超级利好”。

## 连通性检查

```powershell
python -m stock_news.cli check
```

只检查 MySQL：

```powershell
python -m stock_news.cli check --target mysql
```

只检查 Redis：

```powershell
python -m stock_news.cli check --target redis
```

## 数据库迁移

创建或更新 MySQL schema：

```powershell
python -m alembic upgrade head
```

查看当前迁移版本：

```powershell
python -m alembic current
```

写入默认数据源配置：

```powershell
python -m stock_news.cli seed-defaults
```

## 管理自选股和数据源

添加或更新自选股：

```powershell
python -m stock_news.cli symbols upsert --ticker AAPL --company-name "Apple Inc." --aliases "Apple" --sector Technology
```

列出启用的自选股：

```powershell
python -m stock_news.cli symbols list --enabled true
```

启停自选股：

```powershell
python -m stock_news.cli symbols set-enabled --ticker AAPL --enabled false
```

删除自选股：

```powershell
python -m stock_news.cli symbols delete --ticker AAPL
```

列出数据源：

```powershell
python -m stock_news.cli sources list
```

启停数据源：

```powershell
python -m stock_news.cli sources set-enabled --name finance-rss --enabled true
```

## RSS 发现与正文补全

RSS 只作为发现入口，写入标题、摘要和原文链接：

```powershell
python -m stock_news.cli ingest rss --source-name finance-rss --feed-url "https://example.com/feed.xml" --limit 10
```

抓取已配置的公司官方新闻源：

```powershell
python -m stock_news.cli ingest company-ir --limit 20
```

抓取 SEC EDGAR 最新 8-K：

```powershell
python -m stock_news.cli ingest sec-edgar --limit 5
```

查看原始新闻：

```powershell
python -m stock_news.cli ingest raw-items --status discovered
```

补全单条原文正文：

```powershell
python -m stock_news.cli ingest enrich --raw-item-id 1
```

批量补全待处理正文：

```powershell
python -m stock_news.cli ingest enrich-pending --limit 20
```

删除原始新闻：

```powershell
python -m stock_news.cli ingest delete-raw-item --raw-item-id 1
```

## 标准化与候选规则

把补全后的原始新闻标准化为内部事件：

```powershell
python -m stock_news.cli normalize one --raw-item-id 1
```

批量标准化待处理新闻：

```powershell
python -m stock_news.cli normalize pending --limit 20
```

查看标准化事件：

```powershell
python -m stock_news.cli normalize events --ticker AAPL
```

对标准化事件执行超级利好候选规则：

```powershell
python -m stock_news.cli candidates filter --normalized-event-id 1
```

查看候选事件：

```powershell
python -m stock_news.cli candidates list
```

## AI 评分与中文摘要

当前默认 provider 会输出结构化评分结果，包括 `bullish_score`、`confidence_score`、风险标记、中文标题、中文摘要、中文利好理由、中文风险提示、证据摘要、模型版本和提示词版本。保存前会校验字段完整性和分数范围；评分失败不会进入后续推送阶段。

对单条候选事件执行结构化评分：

```powershell
python -m stock_news.cli ai assess --candidate-event-id 1
```

批量评分待处理候选事件：

```powershell
python -m stock_news.cli ai assess-pending --limit 20
```

查看评分结果：

```powershell
python -m stock_news.cli ai list
```

## 推送决策与去重

决策引擎默认要求 `bullish_score >= 90`、`confidence_score >= 85`、来源可信等级不低于 85、正文质量不低于 70，并阻断传闻、付费推广、非约束性协议、低可信来源、正文质量不足等风险标记。通过和拒绝都会写入 `push_decisions`，并保存阈值快照和中文拒绝/通过原因。

对单条 AI 评分执行推送决策：

```powershell
python -m stock_news.cli decisions decide --ai-assessment-id 1
```

批量处理待决策评分：

```powershell
python -m stock_news.cli decisions decide-pending --limit 20
```

查看决策结果：

```powershell
python -m stock_news.cli decisions list
```

只查看已通过推送的决策：

```powershell
python -m stock_news.cli decisions list --should-push true
```

## 中文邮件发送

邮件只会发送 `should_push=true` 的推送决策。邮件正文的解释性内容使用中文，英文仅保留在股票代码、公司名、来源名、原文标题和 URL 等必要字段里。发送失败会写入 `email_deliveries`，后续重试只重试邮件发送，不重新评分、不重新决策。

收件人优先从数据库 `email_recipients` 读取：系统会选择 `enabled=true` 且 `recipient_group` 等于 `SMTP_RECIPIENT_GROUP` 的邮箱。若数据库中没有启用收件人，则回退使用 `.env` 中的 `SMTP_RECIPIENTS`。每次发送都会在 `email_deliveries.recipient_snapshot_json` 中保存当次实际收件人快照。

添加或更新收件人：

```powershell
python -m stock_news.cli recipients upsert --email user@example.com --name "张三" --group internal-team
```

列出启用收件人：

```powershell
python -m stock_news.cli recipients list --enabled true
```

启停收件人：

```powershell
python -m stock_news.cli recipients set-enabled --email user@example.com --enabled false
```

删除收件人：

```powershell
python -m stock_news.cli recipients delete --email user@example.com
```

预览邮件正文：

```powershell
python -m stock_news.cli email preview --push-decision-id 1
```

发送单条通过决策：

```powershell
python -m stock_news.cli email send --push-decision-id 1
```

批量发送待发送邮件：

```powershell
python -m stock_news.cli email send-pending --limit 20
```

重试失败邮件：

```powershell
python -m stock_news.cli email retry --email-delivery-id 1
```

查看邮件发送记录：

```powershell
python -m stock_news.cli email list
```

## 队列编排与 Worker

RSS 入队会进入 `ingest.fetch` 队列，worker 成功执行后会按链路继续入队：正文补全、标准化、候选规则、AI 评分、推送决策、邮件发送。每个任务使用稳定 job id，重复入队同一任务会返回 `exists`，不会重复创建队列任务。

查看队列状态：

```powershell
python -m stock_news.cli queue status
```

入队 RSS 抓取任务：

```powershell
python -m stock_news.cli queue enqueue-rss --source-name finance-rss --feed-url "https://example.com/feed.xml" --limit 10
```

入队公司官方新闻源抓取任务：

```powershell
python -m stock_news.cli queue enqueue-company-ir --limit 20
```

入队 SEC EDGAR 8-K 抓取任务：

```powershell
python -m stock_news.cli queue enqueue-sec-edgar --limit 5
```

入队一轮官方源抓取：

```powershell
python -m stock_news.cli scheduler run-once
```

按固定间隔持续入队：

```powershell
python -m stock_news.cli scheduler loop --interval-seconds 600
```

查看运行摘要：

```powershell
python -m stock_news.cli monitor summary
```

入队单个阶段任务：

```powershell
python -m stock_news.cli queue enqueue-enrich --raw-item-id 1
python -m stock_news.cli queue enqueue-normalize --raw-item-id 1
python -m stock_news.cli queue enqueue-candidates --normalized-event-id 1
python -m stock_news.cli queue enqueue-ai --candidate-event-id 1
python -m stock_news.cli queue enqueue-decision --ai-assessment-id 1
python -m stock_news.cli queue enqueue-email --push-decision-id 1
```

启动 worker 并持续监听：

```powershell
python -m stock_news.worker
```

只处理当前队列后退出：

```powershell
python -m stock_news.worker --burst
```

## 启动 API

```powershell
python -m uvicorn stock_news.main:app --reload
```

健康检查：

- `GET /health`
- `GET /health/ready`

## 启动 Worker

```powershell
python -m stock_news.worker
```

默认监听 MVP 队列；Windows 本地验证会自动使用 RQ `SimpleWorker`：

- `ingest.fetch`
- `news.enrich_content`
- `news.normalize`
- `news.filter_candidate`
- `news.ai_score`
- `push.decide`
- `email.send`
- `dead_letter`
