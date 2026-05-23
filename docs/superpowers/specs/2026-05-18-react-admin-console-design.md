# React 后台管理系统设计

## 目标

把当前内嵌在 FastAPI 里的简单 HTML 管理页，替换成一个生产可用的 React/Vite 后台管理系统。新后台用于管理股票新闻推送系统的配置、事件审核、邮件发送、失败任务恢复和操作审计。

后台要解决的问题：

- 管理自选股、新闻源、收件人。
- 查看候选事件、AI 评分、推送决策、邮件发送记录。
- 查看 pipeline trace 和 dead letter，支持失败任务重放。
- 提供登录鉴权和角色权限。
- 记录后台操作审计日志，便于追责和排查问题。

## 总体架构

使用 `admin-ui/` 目录放 React/Vite 单页应用。

开发环境：

- FastAPI 继续运行现有后端，例如 `127.0.0.1:8000` 或 `127.0.0.1:8010`。
- Vite 单独运行前端开发服务器。
- 前端通过 FastAPI 的 `/admin/api/*` 调用后台接口。

生产环境：

- 在 `admin-ui/` 里执行 `npm run build`。
- 构建产物输出到 `admin-ui/dist`。
- FastAPI 把 `admin-ui/dist` 挂载到 `/admin`。
- FastAPI 负责 `/admin/api/*` 接口和鉴权。
- Nginx 可以把全部请求代理给 FastAPI；也可以直接托管 `admin-ui/dist`，只把 API 请求代理给 FastAPI。

现有 CLI 继续保留。当前的 `web_admin.py` 内嵌页面在 React 后台完成后可以被替换为静态文件挂载。

## 后端组件

### 鉴权系统

新增本地后台账号登录，不接 OAuth、SAML 或企业 SSO。

新增数据表：`admin_users`

字段：

- `id`：主键。
- `email`：登录邮箱，唯一，统一转成小写。
- `password_hash`：密码哈希。
- `role`：角色，可选值为 `admin`、`operator`、`viewer`。
- `enabled`：账号是否启用。
- `last_login_at`：最后登录时间。
- `created_at`：创建时间。
- `updated_at`：更新时间。

会话机制：

- 登录成功后返回 HttpOnly Cookie。
- Session 存在 Redis 里，默认有效期 12 小时。
- 退出登录时删除 Redis session，并清除 Cookie。
- `/admin` 和 `/admin/api/*` 默认都需要有效 session。
- 例外接口：`/admin/login` 页面和 `/admin/api/auth/login` 登录接口。

密码处理：

- 使用标准密码哈希库，例如 `passlib[bcrypt]`。
- 不能保存明文密码。
- 不能把密码等价的 token 写入日志或审计记录。

新增 CLI：

```bash
python -m stock_news.cli admin-users create --email user@example.com --password 'change-me' --role admin
python -m stock_news.cli admin-users list
python -m stock_news.cli admin-users set-enabled --email user@example.com --enabled false
python -m stock_news.cli admin-users set-role --email user@example.com --role operator
python -m stock_news.cli admin-users reset-password --email user@example.com --password 'new-password'
```

### 角色权限

后台角色分三类：

- `viewer`：只读权限。可以查看所有页面和详情，不能执行修改操作。
- `operator`：运维权限。包含 `viewer` 权限，并且可以重试失败邮件、重放/忽略 dead letter、手动触发一次调度、启停新闻源。
- `admin`：管理员权限。拥有全部权限，可以增删改自选股、新闻源、收件人和后台用户。

权限必须由后端接口强制校验。前端可以隐藏没有权限的按钮，但前端隐藏按钮不是安全边界。

### 审计日志

新增数据表：`admin_audit_logs`

字段：

- `id`：主键。
- `actor_user_id`：操作人用户 ID。
- `actor_email`：操作人邮箱。
- `actor_role`：操作人角色。
- `action`：动作，例如 `create`、`update`、`delete`、`retry`、`replay`。
- `resource_type`：资源类型，例如 `watchlist_symbol`、`news_source`、`email_delivery`。
- `resource_id`：资源 ID 或资源唯一标识。
- `method`：HTTP 方法。
- `path`：请求路径。
- `request_ip`：请求 IP。
- `status`：操作结果，例如 `success` 或 `failed`。
- `before_json`：修改前摘要。
- `after_json`：修改后摘要。
- `error_message`：失败原因。
- `created_at`：创建时间。

需要记录审计日志的操作：

- 创建、更新、删除自选股。
- 创建、更新、删除新闻源。
- 创建、更新、删除收件人。
- 启用、停用自选股/新闻源/收件人。
- 重试失败邮件。
- 重放或忽略 dead letter。
- 手动运行一次 scheduler。
- 创建、更新、禁用后台用户。

只读列表和详情接口不需要写审计日志。

## 后台 API

所有后台接口统一放在 `/admin/api` 下。

### 登录接口

- `POST /admin/api/auth/login`：登录。
- `POST /admin/api/auth/logout`：退出登录。
- `GET /admin/api/auth/me`：获取当前用户和权限。

### Dashboard

- `GET /admin/api/dashboard/summary`：系统汇总。
- `GET /admin/api/dashboard/recent-failures`：最近失败任务。
- `POST /admin/api/scheduler/run-once`：手动触发一轮调度。

### 配置管理

自选股：

- `GET /admin/api/watchlist`
- `POST /admin/api/watchlist`
- `GET /admin/api/watchlist/{ticker}`
- `PATCH /admin/api/watchlist/{ticker}`
- `DELETE /admin/api/watchlist/{ticker}`

新闻源：

- `GET /admin/api/sources`
- `POST /admin/api/sources`
- `GET /admin/api/sources/{name}`
- `PATCH /admin/api/sources/{name}`
- `DELETE /admin/api/sources/{name}`

收件人：

- `GET /admin/api/recipients`
- `POST /admin/api/recipients`
- `GET /admin/api/recipients/{email}`
- `PATCH /admin/api/recipients/{email}`
- `DELETE /admin/api/recipients/{email}`

后台用户：

- `GET /admin/api/admin-users`
- `POST /admin/api/admin-users`
- `PATCH /admin/api/admin-users/{email}`
- `POST /admin/api/admin-users/{email}/reset-password`
- `POST /admin/api/admin-users/{email}/set-enabled`

### 事件和推送监控

- `GET /admin/api/candidates`
- `GET /admin/api/candidates/{id}`
- `GET /admin/api/ai-assessments`
- `GET /admin/api/ai-assessments/{id}`
- `GET /admin/api/push-decisions`
- `GET /admin/api/push-decisions/{id}`
- `GET /admin/api/email-deliveries`
- `GET /admin/api/email-deliveries/{id}`
- `POST /admin/api/email-deliveries/{id}/retry`
- `GET /admin/api/pipeline-traces`
- `GET /admin/api/pipeline-traces/{id}`
- `GET /admin/api/dead-letters`
- `POST /admin/api/dead-letters/{id}/replay`
- `POST /admin/api/dead-letters/{id}/ignore`
- `GET /admin/api/audit-logs`

所有列表接口至少支持：

- `limit`
- `offset` 或游标分页
- 与资源相关的基础筛选条件

第一版可以使用 `offset + limit` 分页，后续数据量大了再改游标分页。

## 前端设计

使用 React + Vite + TypeScript。

已确认的产品方向是 **运维控制台优先**，不是普通 CRUD 后台优先。首页和主导航要围绕事件审核、推送决策、邮件失败、pipeline trace、dead letter 和审计排查组织。配置管理仍然完整提供，但不作为第一屏主线。

界面语言使用中文。股票代码、公司英文名、接口路径、任务名、trace key、队列名、模型名等技术标识可以保留英文；导航、按钮、表头、筛选项、状态标签、错误提示、确认弹窗和详情说明必须使用中文。

视觉原型：

- HTML 原型：`docs/superpowers/mockups/admin-console-operations.html`
- PNG 效果图：`docs/superpowers/mockups/admin-console-operations.png`

原型表达的是最终 React 后台的视觉方向，不代表当前 FastAPI 内嵌 HTML 管理页。当前 `/admin` 旧页面只能作为临时可用页面，不能作为最终视觉标准。

目录：

```text
admin-ui/
  src/
  package.json
  vite.config.ts
  tsconfig.json
```

建议依赖：

- React
- Vite
- TypeScript
- React Router
- 如果依赖可接受，使用 TanStack Query 做数据请求和缓存；如果想保持轻量，可以先写一个本地 `fetch` 封装。

页面：

- 登录页。
- Dashboard 总览页。
- 自选股管理页。
- 新闻源管理页。
- 收件人管理页。
- 候选事件页。
- AI 评分页。
- 推送决策页。
- 邮件记录页。
- Pipeline trace 页。
- Dead letter 页。
- 审计日志页。
- 后台用户管理页。

### 信息架构

左侧导航按工作流分组：

- 总览：
  - 控制台。
  - 最近失败。
- 事件链路：
  - 候选事件。
  - AI 评分。
  - 推送决策。
  - 邮件记录。
- 失败恢复：
  - 流水线追踪。
  - 死信任务。
- 配置管理：
  - 自选股。
  - 新闻源。
  - 收件人。
- 安全审计：
  - 后台用户。
  - 审计日志。

Dashboard 第一屏显示：

- 待处理死信数量。
- 失败邮件数量。
- 已批准推送数量。
- 候选事件数量。
- 启用新闻源数量。
- 队列延迟或队列积压摘要。
- 最近高分候选事件。
- 最近失败任务。
- `operator` 和 `admin` 可见的“手动运行调度”操作。

### 页面交互模式

事件链路、失败恢复和审计类页面采用统一的“表格 + 详情抽屉”模式：

- 主区域是紧凑表格，支持搜索、筛选、分页。
- 点击表格行后打开右侧详情抽屉，不跳转页面。
- 详情抽屉展示当前行关联的上下游信息，例如候选事件、AI 评分、推送决策、邮件发送记录和 pipeline trace。
- 可执行操作放在详情抽屉底部，避免表格行内塞太多危险按钮。
- 删除、重放、忽略、重试、手动调度等危险操作必须二次确认。
- 危险操作失败时页面不能乐观更新，必须保留原状态并展示失败原因。

配置管理类页面采用“资源表格 + 表单抽屉”模式：

- 自选股、新闻源、收件人和后台用户都有列表、创建、编辑、启停或禁用操作。
- 创建和编辑使用右侧表单抽屉。
- 表单字段错误展示在对应字段附近。
- 后端返回的结构化错误要转成中文提示。

### 共享组件

React 第一版至少沉淀以下共享组件：

- `AppShell`：左侧导航、顶部用户栏、主内容区域。
- `ProtectedRoute`：根据 `/admin/api/auth/me` 判断登录状态。
- `RoleGate`：按角色隐藏或禁用操作入口。
- `DataTable`：表格、分页、加载态、空态、错误态。
- `FilterBar`：搜索、状态筛选、ticker、event type、时间范围。
- `DetailDrawer`：右侧详情抽屉。
- `ResourceFormDrawer`：配置资源创建和编辑表单。
- `ConfirmDialog`：危险操作确认。
- `StatusBadge`：统一状态颜色和中文状态文案。
- `JsonBlock`：格式化展示 JSON。
- `ToastProvider`：普通操作反馈。
- `ApiError` 解析工具：把 `{"detail": ...}` 和字段错误转成前端提示。

建议目录：

```text
admin-ui/src/
  app/
    App.tsx
    router.tsx
    queryClient.ts
  api/
    client.ts
    types.ts
    auth.ts
    dashboard.ts
    resources.ts
  components/
    AppShell.tsx
    DataTable.tsx
    DetailDrawer.tsx
    FilterBar.tsx
    ConfirmDialog.tsx
    ResourceFormDrawer.tsx
    StatusBadge.tsx
    JsonBlock.tsx
  pages/
    LoginPage.tsx
    DashboardPage.tsx
    event-flow/
    recovery/
    configuration/
    security/
  styles/
    tokens.css
    global.css
```

交互要求：

- 登录后进入统一布局。
- 左侧导航栏。
- 顶部状态栏，显示当前用户、角色、退出按钮。
- 表格支持搜索、筛选、分页。
- 点击表格行打开详情抽屉。
- 修改操作需要明确按钮和错误提示。
- 删除、重放、重试等危险操作需要确认。
- 表单展示后端返回的校验错误。
- session 过期后自动跳转登录页。
- 根据 `/admin/api/auth/me` 返回的角色隐藏或禁用无权限按钮。

视觉方向：

- 做成专业运维后台，不做营销页。
- 信息密度高，适合日常运维、连续排查和反复查看。
- 深色中性色作为基础，界面要克制、清晰、偏金融风控和运维工具。
- 用青绿色表示正常、可执行和成功；琥珀色表示待处理、复核和警告；红色表示失败、阻断和危险操作。
- 表格紧凑、导航清晰、状态标签明确。
- 首屏避免大 hero、大装饰卡片和营销式版式。
- 不使用英文作为主要界面语言。
- 不用当前 FastAPI 内嵌 HTML 页面作为最终视觉标准。

## 数据流

1. 用户访问 `/admin`。
2. 前端调用 `/admin/api/auth/me`。
3. 如果没有有效 session，跳转到登录页。
4. 用户提交邮箱和密码到 `/admin/api/auth/login`。
5. FastAPI 校验密码。
6. 登录成功后，FastAPI 在 Redis 写入 session，并返回 HttpOnly Cookie。
7. 前端重新调用 `/admin/api/auth/me`，拿到用户角色和权限。
8. 页面通过 `/admin/api/*` 加载数据。
9. 修改操作由后端做权限校验。
10. 修改成功或失败都按规则写入审计日志。

## 错误处理

后端错误：

- 登录失败返回 `401`。
- 用户被禁用返回 `403`。
- 权限不足返回 `403`。
- 参数错误返回 `422` 或结构化 `400`。
- 通用错误格式为 `{"detail": "错误说明"}`。

前端错误：

- 登录失败显示在登录表单内。
- 表单校验错误显示在对应表单区域。
- 普通操作失败用 toast 提示。
- session 过期后跳转登录页。
- 危险操作失败不能让页面假装成功，必须保留原状态。

审计日志：

- 如果是已登录用户发起的修改请求，即使操作失败，也要写入 `status=failed` 的审计日志。
- 审计日志不能记录明文密码。

## 部署方式

Debian 12 构建步骤：

```bash
cd /opt/stock-news/admin-ui
npm install
npm run build
```

生产环境：

- FastAPI 挂载 `admin-ui/dist` 到 `/admin`。
- `/admin/api/*` 仍由 FastAPI 提供。
- systemd 仍然主要运行 Python 服务。

服务：

- `stock-news-api`：提供 API 和后台静态页面。
- `stock-news-worker`：RQ worker。
- `stock-news-scheduler`：定时入队任务。

推荐生产环境不长期运行 Node 服务。Node 只用于构建前端。

## 测试要求

后端测试：

- 密码哈希和密码验证。
- 登录成功和登录失败。
- Redis session 创建和删除。
- 三种角色的权限校验。
- 自选股、新闻源、收件人 CRUD。
- 邮件重试接口。
- Dead letter 重放/忽略接口。
- 审计日志写入。
- React 静态文件挂载和刷新路由 fallback。

前端测试：

- `npm run build` 成功。
- 登录页成功和失败状态。
- 根据角色显示/隐藏操作按钮。
- 主要表格可以渲染。
- 表单错误可以显示。

手动验证：

```bash
npm run build
python -m pytest -q
python -m ruff check .
python -m uvicorn stock_news.main:app --host 127.0.0.1 --port 8010
```

然后打开：

```text
http://127.0.0.1:8010/admin
```

## 第一版范围

第一版包含：

- 本地后台账号。
- Redis session。
- 角色权限。
- React/Vite 后台。
- 后台审计日志。
- 自选股、新闻源、收件人管理。
- 候选事件、AI 评分、推送决策、邮件记录查看。
- Pipeline trace 查看。
- Dead letter 查看、重放、忽略。
- 邮件失败重试。
- 静态资源生产挂载。

第一版不包含：

- OAuth、SAML、SSO。
- 多租户组织。
- 按 ticker 细分权限。
- WebSocket 实时刷新。
- Prometheus/Grafana 这类完整监控系统。

## 迁移策略

1. 保留当前 CLI 管理能力。
2. 新增鉴权表和审计日志表。
3. 新增带鉴权的 `/admin/api/*` 接口。
4. 创建 `admin-ui/` React/Vite 项目。
5. 分模块实现 React 页面。
6. 前端构建后，由 FastAPI 挂载到 `/admin`。
7. 用 React 后台替换当前内嵌 HTML 管理台。
8. 保留 CLI 作为故障时的运维兜底工具。
