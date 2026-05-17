# 股票新闻超级利好邮件推送系统设计

## 1. 目标

建设一个团队内部使用的股票新闻推送系统，监控美股固定自选股池，只在识别到“超级利好”消息时，通过邮件向团队推送提醒。

系统第一原则是“少发但准”。宁可漏掉边缘利好，也不推送普通利好、分析师观点、传闻、营销软文、标题党或证据不足的消息。

新闻采集和分析可以处理英文原文，但最终发送给团队的邮件必须使用中文。邮件中可以保留英文原文标题和链接，方便追溯来源。

## 2. 范围

### 2.1 MVP 范围

- 监控美股固定自选股池。
- 面向团队内部邮箱组推送。
- 数据源 connector 可插拔。
- 第一版数据源包括 SEC EDGAR、公司投资者关系页面或 RSS、免费或低成本财经新闻源。
- 使用 Redis Queue 做异步事件流处理。
- 使用 MySQL 作为事实库、审计库和决策记录库。
- 使用规则引擎筛选候选新闻。
- 使用 AI 做结构化复核、利好强度评分、可信度评分和中文摘要生成。
- 使用高阈值决策策略，只推极高置信度的超级利好。
- 记录邮件发送状态、失败原因和重试次数。
- 提供基础运行日志、指标和死信队列。

### 2.2 MVP 暂不包含

- 完整 Web 管理后台。
- 多租户 SaaS 账号体系。
- 短信、微信、飞书、Telegram 或 App 推送。
- 自动交易。
- 全市场扫描。
- 复杂权限管理。
- 每条推送前的人工审批流。

## 3. 推荐架构

采用简化事件流架构：

```text
Source Connectors
  -> Ingestion Queue
  -> Content Enricher
  -> Normalizer
  -> Candidate Filter
  -> AI Scorer
  -> Decision Engine
  -> Email Dispatcher
```

MySQL 负责保存原始内容、标准化事件、候选结果、AI 评分、最终决策和邮件发送记录。Redis Queue 负责任务编排、异步处理、失败重试和死信转移。

这个架构让采集、解析、筛选、评分、决策和推送彼此解耦。后续接入付费新闻源、更换 AI 模型或新增推送渠道时，不需要重写核心流程。

## 4. 数据流

1. 数据源 connector 根据启用的自选股抓取新闻、公告和公司新闻稿。
2. RSS 或聚合源只作为“发现入口”，用于拿到标题、摘要、发布时间和原文 URL，不能直接当作完整正文来源。
3. 原始入口内容写入 MySQL 的 `raw_items`，同时投递到正文补全队列。
4. `Content Enricher` 根据原文 URL 抓取完整网页、SEC filing 正文或公司官方新闻稿正文，并评估正文质量。
5. `Normalizer` 清洗正文、标准化时间、匹配 ticker 和公司实体、识别语言、生成去重 key。
6. `Candidate Filter` 使用强事件规则筛出可能是超级利好的候选事件。
7. `AI Scorer` 只处理候选事件，输出结构化评分、事件类型、风险标记和中文邮件内容。
8. `Decision Engine` 应用高阈值策略，判断是否真的推送。
9. `Email Dispatcher` 只对通过决策的事件发送中文邮件，并记录发送结果。

## 5. 模块边界

### 5.1 Watchlist Service

维护团队固定自选股池：

- ticker。
- 公司名称。
- 公司别名。
- 所属行业。
- 是否启用。
- 重要性权重。

MVP 阶段可以直接通过 MySQL 表或简单配置文件维护，不需要先做管理后台。

### 5.2 Source Connectors

每个数据源独立实现一个 connector，例如：

- SEC EDGAR filings。
- 公司 Investor Relations 页面或 RSS。
- 免费财经新闻 API。
- 后续可接入 Benzinga、Polygon、FactSet、AlphaSense、Bloomberg 或 Reuters 等付费数据源。

connector 只负责抓取和保存入口内容，不负责判断是否利好。

RSS connector 的职责是发现新链接，而不是提供完整分析正文。RSS 常见问题是摘要很短、缺少数字、缺少上下文、缺少风险说明，因此不能直接送入 AI 评分。RSS 命中后必须进入 `Content Enricher`，由后续阶段抓取原文页或优先寻找对应的公司官方公告、SEC filing。

### 5.3 Content Enricher

补全 RSS、聚合源或短摘要源缺失的正文信息。

处理策略：

- 对 RSS item 的 `link` 抓取原文网页正文。
- 如果来源是 SEC 或公司 IR，优先使用官方正文。
- 如果财经媒体正文受 paywall 限制，只保留可合法访问的摘要和原文链接，并降低正文质量评分。
- 如果原文页含有 canonical URL，使用 canonical URL 做去重和来源归一。
- 提取标题、正文、作者、发布时间、页面元数据和可见正文长度。
- 计算 `content_quality_score`，用于判断是否足够进入候选筛选和 AI 评分。

正文不足时不能直接推送。系统应记录原因，例如 `content_too_short`、`paywall_limited`、`article_fetch_failed`、`official_source_missing`。

### 5.4 Normalizer

把不同来源的内容统一成系统内部事件格式：

- 匹配到的 ticker。
- 公司名和别名。
- 来源。
- 原文 URL。
- 原文标题。
- 清洗后的正文。
- 语言。
- 新闻发布时间。
- 系统抓取时间。
- 可提取的事件发生时间。
- 去重 key。

### 5.5 Candidate Filter

使用确定性规则筛选“可能是超级利好”的事件。这个模块只负责召回候选，不直接触发邮件。

### 5.6 AI Scorer

只读取候选事件，并输出结构化结果：

- 利好强度分 `bullish_score`。
- 可信度分 `confidence_score`。
- 标准事件类型 `event_type`。
- 影响周期 `impact_horizon`。
- 风险标记 `risk_flags`。
- 中文标题 `cn_title`。
- 中文一句话摘要 `cn_summary`。
- 中文利好理由 `cn_bullish_reason`。
- 中文风险提示 `cn_risk_note`。
- 证据摘要 `evidence_summary`。
- 模型版本和提示词版本。

AI 评分器不能直接发送邮件，只能为决策引擎提供结构化判断。

### 5.7 Decision Engine

应用硬阈值和业务规则，决定是否推送。每个候选事件都必须产生一条决策记录，包括被拒绝的事件。

### 5.8 Email Dispatcher

只处理已经通过决策的推送事件。邮件正文必须是中文，英文原文标题和链接只作为来源证据保留。

## 6. MySQL 表设计

### 6.1 `watchlist_symbols`

保存固定自选股池。

关键字段：

- `id`
- `ticker`
- `company_name`
- `aliases`
- `sector`
- `enabled`
- `priority_weight`
- `created_at`
- `updated_at`

### 6.2 `news_sources`

保存数据源配置和可信等级。

关键字段：

- `id`
- `name`
- `source_type`
- `trust_level`
- `fetch_interval_seconds`
- `enabled`
- `config_json`
- `created_at`
- `updated_at`

### 6.3 `raw_items`

保存抓取到的原始内容。

关键字段：

- `id`
- `source_id`
- `source_item_id`
- `url`
- `raw_title`
- `raw_summary`
- `raw_body`
- `published_at`
- `fetched_at`
- `content_hash`
- `content_fetch_status`
- `content_quality_score`
- `canonical_url`
- `created_at`

`content_hash` 用于原始内容级别的去重。

### 6.4 `normalized_events`

保存清洗后且已关联 ticker 的标准化事件。

关键字段：

- `id`
- `raw_item_id`
- `ticker`
- `company_name`
- `normalized_title`
- `summary`
- `language`
- `event_url`
- `event_time`
- `dedupe_key`
- `created_at`

### 6.5 `candidate_events`

保存规则命中的候选超级利好事件。

关键字段：

- `id`
- `normalized_event_id`
- `event_type`
- `rule_id`
- `rule_score`
- `evidence_json`
- `created_at`

### 6.6 `ai_assessments`

保存 AI 复核结果和中文邮件素材。

关键字段：

- `id`
- `candidate_event_id`
- `bullish_score`
- `confidence_score`
- `event_type`
- `impact_horizon`
- `risk_flags_json`
- `cn_title`
- `cn_summary`
- `cn_bullish_reason`
- `cn_risk_note`
- `evidence_summary`
- `model_version`
- `prompt_version`
- `created_at`

### 6.7 `push_decisions`

保存最终推送决策。

关键字段：

- `id`
- `ai_assessment_id`
- `should_push`
- `decision_reason`
- `threshold_snapshot_json`
- `decided_at`

被拒绝的事件也必须记录原因，例如分数不足、可信度不足、来源可信等级不足、疑似传闻、重复事件、新闻过期或公司相关性弱。

### 6.8 `email_deliveries`

保存邮件发送记录。

关键字段：

- `id`
- `push_decision_id`
- `recipient_group`
- `subject`
- `body_snapshot`
- `status`
- `failure_reason`
- `retry_count`
- `sent_at`
- `created_at`
- `updated_at`

## 7. Redis Queue 设计

队列：

- `ingest.fetch`
- `news.enrich_content`
- `news.normalize`
- `news.filter_candidate`
- `news.ai_score`
- `push.decide`
- `email.send`
- `dead_letter`

每个任务必须包含：

- `task_id`
- `entity_id`
- `task_type`
- `idempotency_key`
- `attempt_count`
- `created_at`

所有 worker 必须幂等。重复执行同一个任务不能重复创建原始记录、候选记录、推送决策或邮件发送记录。

失败任务使用退避策略重试。超过最大重试次数后，任务进入 `dead_letter` 队列，并记录失败阶段和错误信息。

## 8. 超级利好候选规则

MVP 阶段先支持以下强事件类型：

- `FDA_APPROVAL_OR_BREAKTHROUGH`：FDA 批准、突破性疗法认定、关键三期成功或其他重大临床/监管成功。
- `EARNINGS_BEAT_AND_RAISE`：营收或利润显著超预期，并且上调未来指引。
- `MAJOR_CONTRACT_OR_CUSTOMER`：重大订单、关键客户、大额多年合同或金额明确的项目中标。
- `ACQUISITION_OR_BUYOUT_PREMIUM`：被收购、私有化、合并或明确带有溢价的交易。
- `LARGE_BUYBACK_OR_DIVIDEND`：相对市值有意义的大额回购或特别股息。
- `STRATEGIC_PARTNERSHIP`：与大型公司、政府、核心平台或战略买家达成实质合作。
- `LEGAL_OR_REGULATORY_WIN`：重大诉讼胜利、监管批准、关键牌照获批或重大限制解除。

规则命中不代表可以推送，只代表这条新闻值得进入 AI 复核。

## 9. 利好强度依据

`bullish_score` 衡量消息对公司基本面或股价的潜在正面影响，不等于新闻措辞有多积极。

建议评分结构：

```text
bullish_score =
  event_type_base_score
  + quantitative_impact_score
  + certainty_score
  + novelty_score
  + company_relevance_score
  + timing_score
  - risk_penalty
```

评分维度：

- 事件类型强度：高溢价收购、FDA 批准、关键三期成功的基础分高；普通产品发布、分析师上调评级、管理层乐观表态的基础分低。
- 量化影响：合同金额、回购金额、营收或 EPS 超预期幅度、指引上调幅度、并购溢价、目标市场规模、相对市值影响。
- 确定性：已经完成、批准、签署、中标、正式披露的事件分数高；计划、探索、非约束协议、传闻或潜在事件分数低。
- 新信息程度：首次官方披露和突发公告分数高；重复报道、旧闻重发、已预告内容分数低。
- 公司相关性：直接影响自选股主体的消息分数高；只影响行业、供应链或远期主题的消息分数低。
- 时效性：盘前、盘中、盘后刚发布的重大新闻分数高；已经被市场充分消化的旧消息分数低。
- 风险扣分：增发、稀释、付费软文、诉讼风险、来源质量弱、没有披露财务条款、纯前瞻性表述都会降低分数。

AI 的职责是阅读英文原文并填充这些维度，不能只凭“看起来很正面”给高分。

## 10. 可信性依据

`confidence_score` 衡量系统对这条利好判断的可靠程度。

可信性维度：

- 来源可信等级：
  - 最高：SEC filings、交易所公告、公司 Investor Relations、官方新闻稿。
  - 高：Reuters、AP、Bloomberg、WSJ、CNBC、MarketWatch 等主流财经媒体或通讯社。
  - 中：聚合器、行业媒体、普通财经 API。
  - 低：博客、社交媒体、论坛、未知转载站、付费推广内容。
- 证据质量：公告编号、批准文件、合同金额、财务数字、官方引用、明确交易对手方会提高可信度。
- 多源确认：官方来源加主流媒体确认会提高可信度。SEC 或公司官方公告作为单一来源时也可以足够可信。
- 实体匹配：ticker、公司、子公司、产品、药品、交易对手和事件主体必须匹配清楚。
- 时间一致性：新闻发布时间、事件发生时间、公告时间和转载时间必须合理。
- 风险标记：rumor、unconfirmed、sources say、sponsored、paid content、non-binding、no financial terms disclosed、forward-looking only 等信号会降低可信度。

严重风险标记可以直接阻止推送，即使利好强度分较高。

## 11. 推送决策策略

MVP 默认阈值：

- `bullish_score >= 90`
- `confidence_score >= 85`
- 来源可信等级达到配置要求。
- 正文质量达到最低要求，不能只依赖 RSS 短摘要完成判断。
- 没有严重风险标记。
- 同一 ticker、同一事件类型、同一事件时间没有推送过。
- 不是普通分析师观点、纯传闻、弱评论、营销软文或过期重复报道。

系统必须为所有候选事件写入 `push_decisions`，包括通过和拒绝两种结果。

## 12. 中文邮件模板

邮件主题：

```text
【超级利好】{TICKER} {中文事件标题}
```

邮件正文：

```text
股票：{TICKER} - {公司名}
事件类型：{中文事件类型}
利好等级：{bullish_score}/100
可信度：{confidence_score}/100

中文摘要：
{cn_summary}

为什么是超级利好：
{cn_bullish_reason}

可信性依据：
{evidence_summary}

风险提示：
{cn_risk_note}

来源：
{原文标题}
{URL}

时间：
新闻发布时间：{published_at}
系统判定时间：{decided_at}
```

正文解释性内容必须全部使用中文。英文只保留在原文标题和 URL 等来源字段中。

## 13. 异常处理

- 数据源抓取失败后退避重试，并进入监控指标。
- RSS 或聚合源只抓到短摘要时，必须进入正文补全流程，不能直接进入 AI 评分。
- 原文抓取失败、paywall 限制或正文过短时，应记录状态并拒绝推送，除非另有 SEC 或公司官方来源可补足证据。
- 标准化失败时保留原始内容，任务进入重试或死信队列。
- AI 评分失败时不能发送邮件，只能重试或进入人工排查。
- 决策失败时可以重试，但不能重复生成决策。
- 邮件发送失败时只重试邮件发送，不能重新触发评分或决策。
- 原始内容、标准化事件和邮件推送都必须通过幂等 key 和唯一约束避免重复。

## 14. 监控与审计

需要监控：

- 各数据源抓取成功率。
- 各数据源抓取延迟。
- 各来源原始新闻数量。
- 正文补全成功率。
- 正文质量不足的拒绝数量。
- 各事件类型候选数量。
- AI 评分数量。
- 最终推送数量。
- 拒绝原因分布。
- 邮件发送成功率。
- 各队列深度。
- 死信任务数量。

审计要求：

- 每封已推送邮件都能追溯到原始来源内容。
- 每条被拒绝候选都必须有机器可读的拒绝原因。
- 每次 AI 复核都必须记录模型版本和提示词版本。
- 每次决策都必须保存阈值快照，避免后续配置变化导致历史决策不可解释。

## 15. 测试策略

### 15.1 规则测试

使用英文新闻标题和正文样本，验证 FDA 批准、财报超预期并上调指引、重大合同、高溢价收购、大额回购、战略合作、诉讼或监管胜利等规则是否正确命中。

### 15.2 评分测试

维护一组历史样本：

- 历史上真正的美股超级利好事件。
- 普通正面新闻，但不应推送。
- 传闻或弱来源新闻，应拒绝。
- 重复新闻或旧闻重发，应拒绝。

验证 AI 结构化输出、评分区间和最终阈值决策是否符合预期。

### 15.3 端到端测试

模拟从新闻源进入系统到生成邮件的完整流程，验证：

- 原始内容入库。
- RSS 短摘要能触发原文抓取。
- 原文抓取失败或正文过短时不会推送。
- 标准化事件创建。
- 候选规则命中。
- AI 复核结构完整。
- 推送决策创建。
- 中文邮件内容完整。
- 不重复发送。
- 失败重试和死信队列行为正确。

## 16. 后续实现阶段需要确定的选择

以下是实现计划阶段再确定的工程选型，不影响本设计边界：

- 后端语言和框架。
- Redis 队列库。
- 邮件服务商。
- AI 模型和结构化输出 schema。
- 第一批免费或低成本新闻 API。
- 运行监控和管理方式。

无论具体技术栈如何选择，都必须保留本文定义的模块边界、审计链路、低频高置信推送策略，以及中文邮件要求。
