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
