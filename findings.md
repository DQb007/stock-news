# Findings

## 已确认需求

- 系统面向团队内部使用。
- 推送通道是邮件。
- 只推送“超级利好”，宁可少发也要避免误报。
- 监控范围是美股固定自选股池。
- 架构选择事件流架构，数据库使用 MySQL。
- 数据源架构需要可插拔：MVP 可用免费/低成本源，后续接付费源。
- 采集到的英文新闻需要生成中文邮件提醒。
- 评分策略为规则筛选候选 + AI 结构化复核。
- RSS 内容很短，不能作为完整正文来源，只能用于发现原文链接。

## 设计结论

- RSS connector 只负责发现入口，不直接进入 AI 评分。
- 需要 `Content Enricher` 阶段抓取原文网页、SEC filing 或公司官方新闻稿。
- 正文不足、paywall 限制或抓取失败时，默认拒绝推送，除非有官方来源补足证据。
- 每次推送必须解释两个问题：
  - 为什么是超级利好。
  - 为什么可信。
- MySQL 需要记录 raw item、normalized event、candidate event、AI assessment、push decision 和 email delivery。
- Redis Queue 负责阶段性异步处理和重试。

## 技术假设

- Python + FastAPI + SQLAlchemy + Alembic 适合快速构建可审计后端。
- Redis + RQ 适合 MVP 的队列和 worker 编排。
- SMTP 作为第一版邮件实现，后续可替换为云邮件服务。
- 服务器本地已部署 MySQL 和 Redis，因此 MVP 不需要 Docker Compose 部署中间件。
- MySQL/Redis 连接参数应全部通过 `.env` 配置。

## 待确认但可先按默认推进

- 具体 AI provider 和模型。
- 初始免费新闻 API 列表。
- 邮件服务商和发件邮箱。
- 第一批 watchlist ticker。
- 服务器本地 MySQL 数据库名、用户名、密码、host、port。
- 服务器本地 Redis host、port、db、密码。

## 2026-05-19 Debian 12 部署与最新新闻验证发现

- Debian 12 部署需要 Python 3.12+、MySQL 8 或 MariaDB 10.11+、Redis 7、Node.js/npm（仅构建 React 管理台时需要）、systemd。
- Debian 12 默认 Python 通常不是 3.12，建议用 `pyenv`、`uv python install 3.12` 或受控的 Python 3.12 包源；不要直接用系统 Python 3.11 跑生产环境。
- 本地 MySQL/Redis 连通性正常，Alembic 当前为 `20260518_0004 (head)`。
- 本地 Redis 版本为 `3.0.504`，RQ 入队失败：`wrong number of arguments for 'hset' command`。原因是 Redis 服务端太旧，不支持 RQ 依赖的多字段 `HSET` 用法。Debian 12 的 Redis 7 可规避该问题。
- 最新 Yahoo Finance RSS 抓取有效：NVDA feed 新增 raw item `348`、`349`、`350`，发布时间为 2026-05-19 08:50 到 09:30 UTC。
- 新增的 3 条 RSS raw item 均可正文补全，正文质量分分别为 100、90、100，并生成 canonical URL。
- 新增的 3 条 RSS raw item 均可标准化为 normalized event `65`、`66`、`67`，但规则筛选未产生 candidate event，符合其分析/观点类内容性质。
- SEC EDGAR 请求全部返回 200，但本次 enabled watchlist 最近 8-K 均超过 `NEWS_MAX_AGE_HOURS=24`，结果 `created: 0, skipped: 46`。
- 官方 IR 全量抓取超时；逐源探测显示 Google Keyword RSS 约 10.65 秒无条目，Alphabet Blog RSS 约 31.75 秒无条目，是主要拖慢源。AAPL 单源抓取正常。
