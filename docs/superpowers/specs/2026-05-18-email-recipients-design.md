# 收件人数据表设计

## 背景

当前系统通过 `.env` 中的 `SMTP_RECIPIENTS` 配置固定邮件收件人，数据库只保存 `email_deliveries` 发送记录，不保存可管理的收件人主数据。用户已确认自选股是固定的，因此本次只增加收件人管理能力，不引入按人订阅股票的复杂模型。

## 目标

- 增加数据库收件人主表，支持启用、停用、备注和分组。
- 邮件发送优先读取数据库启用收件人。
- 继续兼容 `.env` 中的 `SMTP_RECIPIENTS`，避免上线迁移期间没有收件人导致现有发送流程中断。
- 在发送记录中保存本次实际收件人快照，便于审计和排查。

## 非目标

- 不支持每个收件人订阅不同股票。
- 不支持每个收件人独立设置利好阈值。
- 不增加 Web 管理后台。

## 数据库设计

新增表：`email_recipients`

字段：

- `id`：主键。
- `email`：邮箱地址，唯一，统一转小写保存。
- `name`：收件人姓名，可空。
- `recipient_group`：收件人分组，默认 `internal-team`。
- `enabled`：是否启用。
- `notes`：备注，可空。
- `created_at`：创建时间。
- `updated_at`：更新时间。

更新表：`email_deliveries`

新增字段：

- `recipient_snapshot_json`：本次发送时的实际收件人列表快照。即使后续收件人表变更，也能知道当时邮件准备发给谁。

## 邮件发送规则

发送邮件时按以下顺序确定收件人：

1. 读取 `email_recipients` 中 `enabled=true` 且 `recipient_group` 等于当前 `SMTP_RECIPIENT_GROUP` 的邮箱。
2. 如果数据库中没有启用收件人，则回退读取 `.env` 的 `SMTP_RECIPIENTS`。
3. 如果两者都为空，则发送失败并写入 `email_deliveries.failure_reason`。

`email_deliveries.recipient_group` 继续保存当前分组名；`recipient_snapshot_json` 保存实际邮箱列表。

## CLI 设计

新增命令：

```powershell
python -m stock_news.cli recipients list
python -m stock_news.cli recipients upsert --email user@example.com --name "张三"
python -m stock_news.cli recipients set-enabled --email user@example.com --enabled false
python -m stock_news.cli recipients delete --email user@example.com
```

可选参数：

- `--group`：默认使用 `internal-team`。
- `--enabled`：列表过滤支持 `all|true|false`。
- `--notes`：写入备注。

## 测试

- 收件人 upsert 会统一邮箱大小写并幂等更新。
- list 可以按启用状态和分组过滤。
- 邮件发送优先使用数据库启用收件人。
- 数据库没有启用收件人时，继续回退 `.env` 的 `SMTP_RECIPIENTS`。
- 邮件发送记录保存 `recipient_snapshot_json`。
