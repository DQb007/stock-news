# Progress

## 2026-05-18

- 已完成中文设计文档：`docs/superpowers/specs/2026-05-18-stock-news-push-design.md`。
- 已提交设计文档：`e953b18 Add stock news push system design`。
- 已根据 RSS 内容过短的问题补充正文补全设计。
- 已提交 RSS 正文补全修订：`3fb6c57 Clarify RSS content enrichment design`。
- 已创建实现计划文件：`task_plan.md`。
- 已创建发现记录文件：`findings.md`。
- 已创建进度记录文件：`progress.md`。
- 用户补充：服务器本地已部署 MySQL 和 Redis，MVP 不需要 Docker Compose 部署这些中间件。
- 已更新实现计划，Phase 1 改为配置并连接已有 MySQL/Redis。
- 开始 Phase 1：已创建 Python 项目骨架、配置加载、日志、健康检查、CLI、worker 入口和 `.env.example`。
- 验证发现：项目使用 `src/` layout，未执行 `python -m pip install -e .[dev]` 前，直接运行 `python -m stock_news.cli` 找不到包；本地验证需先安装或临时设置 `PYTHONPATH=src`。
- Phase 1 依赖安装首次失败：pip 构建 `sgmllib3k` wheel 时写入用户缓存目录被拒绝，并出现一次 PyPI 读取超时；下一步使用 `.venv` 内 pip 加 `--no-cache-dir` 重试。
- Phase 1 依赖安装已通过：`.venv\Scripts\python -m pip install --no-cache-dir -e .[dev]`。
- Phase 1 静态验证已通过：`ruff check .` 和 `python -m compileall src`。
- Phase 1 CLI 验证已通过：`python -m stock_news.cli --help` 和 `print-config`。
- Phase 1 连通性检查命令可执行，但默认 `127.0.0.1:3306` 和 `127.0.0.1:6379` 被拒绝；需要 `.env` 填入服务器本地真实 MySQL/Redis 参数后复测。
- 用户已修改 `.env` 配置，MySQL 和 Redis 连通性检查均返回 `ok`。
- Phase 1 已完成。
- Phase 2 已实现 SQLAlchemy 模型、Alembic 配置和初始迁移 `20260518_0001`。
- 已执行 `python -m alembic upgrade head`，MySQL schema 创建成功。
- 数据库表清单已确认：`watchlist_symbols`、`news_sources`、`raw_items`、`normalized_events`、`candidate_events`、`ai_assessments`、`push_decisions`、`email_deliveries`、`alembic_version`。
- 已实现 `python -m stock_news.cli seed-defaults`，默认数据源 seed 首次写入 3 条，第二次执行返回 `changed: 0`。
- Phase 2 验证通过：`ruff check .`、`python -m compileall src migrations`、`alembic current`、MySQL/Redis 连通性检查。
- Phase 3 已实现 watchlist/source 管理服务和 CLI。
- 已验证 `symbols upsert/list/set-enabled/delete`，临时测试 ticker `ZZPHASE3TEST` 已删除。
- 已验证 `sources list/set-enabled`，测试后将 `finance-rss` 恢复为默认禁用状态。
- Phase 3 验证通过：`ruff check .`、`python -m compileall src migrations`、真实 MySQL CLI 操作。
- Phase 4 已实现 RSS 发现入口和正文补全服务。
- 新增 CLI：`ingest rss`、`ingest enrich`、`ingest enrich-pending`、`ingest raw-items`、`ingest delete-raw-item`。
- 使用本地 fixture 验证 RSS 短摘要写入 `raw_items`，正文补全状态为 `enriched`，质量分为 75，并提取 canonical URL。
- 重复采集同一 RSS fixture 返回 `created: 0, skipped: 1`。
- 测试 raw item 已清理，复查 `ingest raw-items` 返回空列表。
- Phase 4 验证通过：`ruff check .`、`python -m compileall src migrations`、真实 MySQL ingestion/enrichment CLI 操作。
