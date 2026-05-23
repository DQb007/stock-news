# React 后台管理系统实施计划

## 目标

基于 `docs/superpowers/specs/2026-05-18-react-admin-console-design.md`，实现一个中文、运维控制台优先的 React/Vite 后台管理系统，替换当前 FastAPI 内嵌 HTML 管理页。

已确认方向：

- 采用运维控制台优先，不做 CRUD 首页。
- 页面主语言使用中文。
- 原型参考：
  - `docs/superpowers/mockups/admin-console-operations.html`
  - `docs/superpowers/mockups/admin-console-operations.png`
- 当前 `/admin` 内嵌页只是临时页面，不作为最终视觉标准。

## 非目标

- 第一版不接 OAuth、SAML、SSO。
- 第一版不做多租户。
- 第一版不做按 ticker 细分权限。
- 第一版不做 WebSocket 实时刷新。
- 第一版不引入完整 Prometheus/Grafana 监控体系。

## 阶段计划

### Phase 1: 后端鉴权、权限与审计基础

状态：complete

任务：

- 新增 `admin_users` 表。
- 新增 `admin_audit_logs` 表。
- 增加密码哈希与校验。
- 实现 Redis session。
- 实现 `POST /admin/api/auth/login`。
- 实现 `POST /admin/api/auth/logout`。
- 实现 `GET /admin/api/auth/me`。
- 实现 `viewer`、`operator`、`admin` 权限依赖。
- 实现后台用户 CLI：创建、列表、启停、改角色、重置密码。
- 实现审计日志写入工具和敏感字段脱敏。

验收：

- 可以通过 CLI 创建第一个 `admin` 用户。
- 未登录访问受保护 `/admin/api/*` 返回 `401`。
- 登录成功返回 HttpOnly Cookie。
- `/admin/api/auth/me` 返回当前用户、角色和权限。
- 三种角色的后端权限校验测试通过。
- 写操作成功和失败都能写入审计日志。

### Phase 2: `/admin/api/*` 资源接口

状态：complete

任务：

- 新增 Dashboard 接口：
  - `GET /admin/api/dashboard/summary`
  - `GET /admin/api/dashboard/recent-failures`
  - `POST /admin/api/scheduler/run-once`
- 新增配置管理接口：
  - 自选股 CRUD。
  - 新闻源 CRUD。
  - 收件人 CRUD。
  - 后台用户管理。
- 新增事件链路接口：
  - 候选事件列表和详情。
  - AI 评分列表和详情。
  - 推送决策列表和详情。
  - 邮件记录列表和详情。
  - 邮件重试。
- 新增失败恢复接口：
  - Pipeline trace 列表和详情。
  - Dead letter 列表和详情。
  - Dead letter 重放和忽略。
- 新增审计日志列表和详情。
- 所有列表接口支持 `limit`、`offset` 和基础筛选。

验收：

- `viewer` 可以访问所有只读列表和详情。
- `operator` 可以执行邮件重试、死信重放/忽略、手动调度、新闻源启停。
- `admin` 可以执行配置和用户管理。
- 所有写操作接入审计。
- 只读接口不写审计。
- 现有 CLI 能力保留。

### Phase 3: React/Vite 前端骨架

状态：complete

任务：

- 创建 `admin-ui/`。
- 配置 Vite、React、TypeScript。
- 配置 React Router。
- 配置 TanStack Query。
- 实现 API client，默认 `credentials: "include"`。
- 实现 `AppShell`。
- 实现登录页。
- 实现受保护路由。
- 实现角色权限组件 `RoleGate`。
- 建立中文 UI 文案规范和状态文案映射。
- 建立全局样式 token：深色中性底、青绿/琥珀/红状态色、紧凑表格。

验收：

- `cd admin-ui && npm run build` 成功。
- 未登录访问后台会进入登录页。
- 登录成功进入控制台。
- `401` 会清空用户状态并回到登录页。
- `403` 会显示中文权限不足提示。
- 基础布局与原型视觉方向一致。

### Phase 4: 运维控制台与事件链路页面

状态：complete

任务：

- 实现 Dashboard：
  - 待处理死信。
  - 失败邮件。
  - 批准推送。
  - 候选事件。
  - 启用来源。
  - 队列延迟或积压摘要。
  - 最近高分候选事件。
  - 最近失败任务。
- 实现 `DataTable`。
- 实现 `FilterBar`。
- 实现 `DetailDrawer`。
- 实现事件链路页面：
  - 候选事件。
  - AI 评分。
  - 推送决策。
  - 邮件记录。
- 在详情抽屉中串联候选事件、AI 评分、推送决策、邮件记录和 trace 信息。

验收：

- Dashboard 第一屏信息密度和原型一致。
- 主要表格支持加载态、空态、错误态、分页和筛选。
- 点击行可以打开详情抽屉。
- 详情抽屉中的业务字段使用中文标签。
- 邮件重试操作只对有权限角色显示。

### Phase 5: 失败恢复、配置管理与审计页面

状态：complete

任务：

- 实现 Pipeline trace 页面。
- 实现 Dead letter 页面。
- 实现死信重放和忽略确认流程。
- 实现自选股管理。
- 实现新闻源管理。
- 实现收件人管理。
- 实现后台用户管理。
- 实现审计日志页面。
- 实现 `ResourceFormDrawer`。
- 实现 `ConfirmDialog`。
- 实现 `JsonBlock`。

验收：

- 失败恢复操作有二次确认。
- 危险操作失败时不会乐观更新。
- 配置表单能显示后端字段错误。
- 审计日志支持按 actor、action、resource、status 和时间筛选。
- 审计日志详情不展示明文密码、session、token、SMTP 密码或 AI key。

### Phase 6: 静态挂载、替换旧页面与验证

状态：complete

任务：

- FastAPI 挂载 `admin-ui/dist` 到 `/admin`。
- 支持 SPA 刷新路由 fallback。
- `/admin/api/*` 仍由 FastAPI 提供。
- 移除或降级当前内嵌 HTML 管理台。
- 保留 CLI 作为运维兜底。
- 更新 README 的后台构建和访问说明。

验收：

- `cd admin-ui && npm run build` 成功。
- `python -m pytest -q` 成功。
- `python -m ruff check .` 成功。
- `python -m uvicorn stock_news.main:app --host 127.0.0.1 --port 8010` 后可以访问 `/admin`。
- 刷新 `/admin/...` 子路由不 404。
- `/admin/api/*` 不被静态挂载吞掉。

## 风险与对策

| 风险 | 对策 |
| --- | --- |
| 后台一次性改造范围大 | 按后端基础、API、前端骨架、核心页面、辅助页面、挂载替换分阶段交付 |
| 权限只在前端隐藏导致安全问题 | 所有写接口必须后端强制校验角色 |
| 审计日志泄露敏感信息 | 审计写入前统一脱敏密码、session、token、SMTP 密码、AI key |
| 当前旧 HTML 页面影响视觉判断 | 明确旧页只是临时页，最终 React 视觉以中文运维控制台原型为准 |
| 预览服务不稳定 | 原型以 HTML 文件和 PNG 截图形式持久保存，不依赖临时端口 |
| 前端页面重复代码过多 | 第一版先沉淀 `DataTable`、`DetailDrawer`、`ResourceFormDrawer`、`StatusBadge` 等共享组件 |

## 当前状态

设计已确认，实施已开始。

已恢复的实际进度：

- 已新增迁移 `20260518_0004_admin_auth_audit.py`，包含 `admin_users` 和 `admin_audit_logs`。
- 已新增 `src/stock_news/admin_auth.py`，包含后台用户模型操作、密码哈希校验、Redis session、登录态依赖和权限依赖。
- 已新增 `src/stock_news/admin_audit.py`，包含审计日志写入和敏感字段脱敏。
- 已在 `src/stock_news/web_admin.py` 增加登录、登出、`/admin/api/auth/me` 接口。
- 已新增后台用户 CLI：创建、列表、启停、改角色、重置密码。
- 已给现有 `/admin/api/*` 资源接口接入登录态保护；配置写操作要求 `config:write`，新闻源启停允许 `source:set_enabled`。
- 已给现有配置写接口接入审计，成功和失败都会写 `admin_audit_logs`，并对敏感字段脱敏。
- 已有 `pipeline_traces`、`dead_letter_jobs` 相关迁移、模型、服务和测试，用于后续失败恢复页面。
- 已完成 Phase 2 `/admin/api/*` 资源接口：dashboard summary、recent failures、scheduler run-once、后台用户管理、事件链路列表/详情、邮件重试、pipeline trace、dead letter、审计日志。
- 已给 Phase 2 写操作接入角色权限和审计：调度、后台用户管理、邮件重试、死信重放/忽略。
- 已给主要列表接口加入 `limit`、`offset` 和基础筛选。
- 已完成 Phase 3 React/Vite 前端骨架：`admin-ui/`、Vite、React、TypeScript、React Router、TanStack Query、API client、`AppShell`、登录页、受保护路由、`RoleGate`、中文状态文案和深色运维控制台样式 token。
- 已验证 `npm run build` 成功。沙箱内 Vite/esbuild 解析配置会遇到上级目录拒绝访问，已用提升权限执行构建通过。
- 已完成 Phase 4：Dashboard 增加队列、流水线状态和最近失败摘要；新增 `DataTable`、`FilterBar`、`DetailDrawer`、`JsonBlock`；候选事件、AI 评分、推送决策、邮件记录页面已接入真实 API 和详情抽屉；邮件重试按钮按 `email:retry` 权限显示。
- 已完成 Phase 5：Pipeline trace、Dead letter、Watchlist、Sources、Recipients、Admin Users、Audit Logs 页面已接入真实 API；新增 `ConfirmDialog` 和 `ResourceFormDrawer`；死信重放/忽略、配置删除等危险操作有二次确认；表单显示后端错误；审计日志详情使用后端脱敏 JSON。
- 已完成 Phase 6：FastAPI 将 `admin-ui/dist` 挂载到 `/admin`，支持 SPA 子路由 fallback；`/admin/api/*` 不被静态 fallback 吞掉；旧内嵌 HTML 管理台已降级为 React 静态页面；README 已补充构建、访问和首个管理员创建说明。

下一步建议：

- React 后台 Phase 1 到 Phase 6 已完成；下一步建议做端到端人工验收：创建管理员、登录 `/admin`、验证主要页面、执行一次非危险写操作和一次失败恢复确认流程。
