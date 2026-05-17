# 中高优先级完善批次 A 设计

## 目标

把系统从“手动 MVP”推进到“可自动运行的内部监控服务”。本批次实现：

- HTTP AI provider，支持 `.env` 中的外部模型网关。
- SEC EDGAR 8-K connector，采集七姐妹最新 8-K 披露。
- Scheduler CLI，定时或单次入队官方源抓取任务。
- Monitoring CLI，查看关键运行状态和拒绝原因分布。

## 非目标

- 不实现 Web 管理后台。
- 不实现复杂 SEC XBRL 财务解析。
- 不实现大规模历史回测。
- 不改变“只推超级利好”的高阈值决策策略。

## HTTP AI Provider

当 `AI_PROVIDER` 是 `http://` 或 `https://` URL 时，系统调用 OpenAI-compatible `/v1/chat/completions` 接口。

输入包括：

- ticker、公司名、事件类型、规则证据。
- 原文标题、摘要、正文节选、来源可信等级、正文质量。

模型必须返回 JSON，字段与 `AssessmentOutput` 一致：

- `bullish_score`
- `confidence_score`
- `event_type`
- `impact_horizon`
- `risk_flags`
- `cn_title`
- `cn_summary`
- `cn_bullish_reason`
- `cn_risk_note`
- `evidence_summary`

失败处理：

- HTTP 调用失败、返回非 JSON 或 schema 校验失败时，回退到本地 heuristic provider。
- 成功调用外部模型时，`model_version` 记录外部模型名。

## SEC EDGAR 8-K Connector

使用 SEC 官方 public data API：

- `https://data.sec.gov/submissions/CIK##########.json`

本批次只读取 `filings.recent` 中的 `8-K` 和 `8-K/A`。

写入 `raw_items`：

- source：`sec-edgar`
- title：`{ticker} SEC {form} filing: {accession}`
- url：SEC filing index URL
- summary：包含 form、filing date、report date、accession
- status：`discovered`

后续继续复用现有正文补全、标准化、候选规则、AI 评分、决策和邮件链路。

## Scheduler

新增 CLI：

```powershell
python -m stock_news.cli scheduler run-once
python -m stock_news.cli scheduler loop --interval-seconds 600
```

`run-once` 入队：

- company-ir
- sec-edgar

`loop` 按间隔重复执行 `run-once`，适合交给 systemd/supervisor 常驻运行。

## Monitoring

新增 CLI：

```powershell
python -m stock_news.cli monitor summary
```

输出：

- 队列深度。
- 最近 raw items 数量。
- 候选事件数量。
- 最近 AI 评分数量。
- 推送决策数量和通过数量。
- 拒绝原因分布。
- 邮件发送状态分布。

## 测试

- HTTP AI provider 成功解析 JSON。
- HTTP AI provider 失败时回退 heuristic。
- SEC fixture 可以解析出 8-K raw item。
- Scheduler 入队结果稳定。
- Monitoring 聚合结果结构稳定。
