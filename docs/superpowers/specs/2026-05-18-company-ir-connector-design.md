# 公司官方新闻源 Connector 设计

## 背景

当前系统已经具备 RSS 到邮件推送的完整链路，但高可信的 `company-ir` 和 `sec-edgar` 还只是数据源配置，没有实际抓取 connector。实际跑 Yahoo Finance RSS 时，低可信来源会被决策引擎阻断，且部分原文页返回 403，导致“超级利好”命中率偏低。

## 目标

- 为 `company-ir` 增加可运行的官方新闻源抓取入口。
- 优先采集七姐妹公司的官方 Newsroom、Investor Relations、官方博客 RSS。
- 对没有稳定 RSS 的公司，支持从官方页面发现新闻链接。
- 采集结果继续写入 `raw_items`，并复用现有正文补全、标准化、候选规则、AI 评分、决策和邮件队列。
- 保持 `company-ir` 来源可信等级为 95，不降低现有“只推超级利好”的决策阈值。

## 非目标

- 本次不实现 SEC EDGAR filing 解析。
- 本次不新增数据库表。
- 本次不实现复杂网页爬虫，只做官方页面内链接发现。

## 配置方式

继续使用 `news_sources.config_json` 保存 `company-ir` 的官方源列表：

```json
{
  "description": "Company investor relations pages and official press releases.",
  "official_sources": [
    {
      "ticker": "AAPL",
      "label": "Apple Newsroom",
      "feed_url": "https://www.apple.com/newsroom/rss-feed.rss"
    }
  ]
}
```

支持字段：

- `ticker`：绑定的自选股代码。
- `label`：官方源名称。
- `feed_url`：RSS/Atom feed 地址。
- `page_url`：官方新闻页面地址。
- `link_include_patterns`：页面链接发现时必须包含的 URL 片段。

## 数据流

1. CLI 或 RQ job 触发 `company-ir` 抓取。
2. 读取 `company-ir.config_json.official_sources`。
3. 对每个 `feed_url` 解析 RSS/Atom entries。
4. 对每个 `page_url` 抓取 HTML，提取符合规则的新闻链接。
5. 写入 `raw_items`：
   - `source` 为 `company-ir`。
   - `raw_title` 前缀带 ticker，确保后续标准化能稳定匹配自选股。
   - `content_fetch_status` 为 `discovered`。
6. 自动入队正文补全任务，继续走现有链路。

## CLI 与队列

新增命令：

```powershell
python -m stock_news.cli ingest company-ir --limit 20
python -m stock_news.cli queue enqueue-company-ir --limit 20
```

新增 RQ task：

- `ingest_company_ir`，队列仍使用 `ingest.fetch`。

## 测试

- 使用本地 RSS fixture 验证 company-ir feed 可以写入 `raw_items`。
- 验证重复 feed item 不重复写入。
- 验证 page discovery 可以从官方页面 HTML 中发现符合规则的链接。
- 验证 company-ir job id 稳定且 RQ safe。
