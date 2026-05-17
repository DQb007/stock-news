# 股票新闻超级利好邮件推送系统

团队内部使用的美股自选股新闻推送系统。系统只在识别到高置信度“超级利好”事件时发送中文邮件。

## 当前进度

已完成 Phase 1 项目骨架，正在推进 Phase 2 数据库 schema：

- Python 项目结构。
- `.env` 配置读取。
- MySQL 和 Redis 连接配置。
- MySQL/Redis 连通性检查。
- FastAPI 健康检查入口。
- RQ worker 启动入口。
- Alembic 数据库迁移入口。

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
```

## 安装依赖

```powershell
python -m pip install -e .[dev]
```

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

默认监听 MVP 队列：

- `ingest.fetch`
- `news.enrich_content`
- `news.normalize`
- `news.filter_candidate`
- `news.ai_score`
- `push.decide`
- `email.send`
- `dead_letter`
