# Stock News

美股自选股“超级利好”新闻筛选与中文邮件推送系统。项目面向团队内部使用，目标是从公司官方新闻、SEC EDGAR 8-K、RSS 等来源发现新闻，补全正文，标准化为内部事件，再经过规则、AI 评分和高阈值决策，只在高可信、强利好、时效性足够的新事件出现时发送中文邮件。

## 功能概览

- 自选股管理：维护 ticker、公司名、别名、行业、启用状态和优先级。
- 新闻源管理：内置 SEC EDGAR、公司 IR/官方新闻源、通用 RSS 源。
- 新闻发现：支持 RSS、公司官方 IR 源、SEC EDGAR 最新 8-K。
- 正文补全：RSS 只作为发现入口，系统会尝试抓取原文正文并计算正文质量。
- 事件标准化：把原始新闻转换为 `ticker + company + event_time + dedupe_key` 的内部事件。
- 候选规则筛选：识别纳斯达克 100 纳入、FDA/临床重大成功、财报超预期并上调指引、重大合同、并购溢价、大额回购、战略合作、监管/法律胜利、纳斯达克上市或升板等事件。
- AI 评分：默认使用本地启发式 provider，也可接入 OpenAI-compatible `/v1/chat/completions` HTTP 服务。
- 推送决策：用高阈值过滤普通利好、传闻、付费推广、非约束性协议、低可信来源、低质量正文和旧新闻。
- 中文邮件：生成中文标题、摘要、利好理由、风险提示，并记录发送结果和失败原因。
- 队列编排：基于 Redis Queue(RQ) 把发现、补全、标准化、候选、AI 评分、决策、邮件发送串成异步任务链。
- 健康检查：FastAPI 提供 `/health` 和 `/health/ready`。

## 技术栈

- Python 3.12+
- FastAPI / Uvicorn
- SQLAlchemy 2.x / Alembic / PyMySQL
- MySQL 8.x 或 MariaDB 10.11+
- Redis / RQ
- httpx / feedparser / trafilatura
- pytest / ruff

## 实现方式

核心链路如下：

```text
新闻发现
  -> 原始新闻 raw_items
  -> 正文补全和质量评分
  -> normalized_events 标准化事件
  -> candidate_events 规则候选
  -> ai_assessments 结构化评分和中文素材
  -> push_decisions 高阈值推送决策
  -> email_deliveries 邮件发送记录
```

主要模块：

- `src/stock_news/config.py`：读取 `.env`，生成 MySQL、Redis、SMTP、AI 等运行配置。
- `src/stock_news/models.py`：SQLAlchemy 数据模型。
- `src/stock_news/ingestion.py`：RSS 发现、原文补全、原始新闻管理。
- `src/stock_news/company_ir.py`：公司官方新闻源抓取。
- `src/stock_news/sec_edgar.py`：SEC EDGAR 8-K 抓取。
- `src/stock_news/normalization.py`：新闻标准化和去重键生成。
- `src/stock_news/rules.py`：超级利好候选规则。
- `src/stock_news/ai.py`：本地启发式评分和 HTTP AI provider。
- `src/stock_news/decisions.py`：推送决策阈值、风险阻断和同事件去重。
- `src/stock_news/email.py`：中文邮件预览、发送、重试和记录。
- `src/stock_news/jobs.py` / `queues.py`：RQ 任务入队、稳定 job id、失败重试。
- `src/stock_news/scheduler.py`：周期性入队公司 IR 和 SEC EDGAR 抓取任务。
- `src/stock_news/main.py`：FastAPI 健康检查服务。
- `src/stock_news/cli.py`：管理和手动执行入口。

推送决策默认阈值：

- `bullish_score >= 90`
- `confidence_score >= 85`
- 来源可信等级 `>= 85`
- 正文质量 `>= 70`
- 新闻未超过 `NEWS_MAX_AGE_HOURS`
- 不包含传闻、付费推广、非约束性协议、低可信来源、正文质量不足等阻断风险标记
- 同一 ticker、事件类型、事件时间未曾推送过

## 本地开发

### WSL2 / Linux 快速启动

如果这份仓库同时也在 Windows 下使用，推荐在 WSL2 / Linux 中单独使用 `.venv-linux`，
避免和 Windows 的 `.venv\Scripts\python.exe` 混用。

首次初始化：

```bash
bash tools/dev.sh setup
bash tools/dev.sh bootstrap-db
```

启动整套本地服务：

```bash
bash tools/dev.sh up
bash tools/dev.sh status
```

访问地址：

```text
http://127.0.0.1:8000/admin
```

常用运维命令：

```bash
bash tools/dev.sh check
bash tools/dev.sh logs api
bash tools/dev.sh logs worker
bash tools/dev.sh logs scheduler
bash tools/dev.sh down
```

如果更习惯 `make`，也可以用：

```bash
make setup
make bootstrap-db
make up
make status
make down
```

脚本支持这些环境变量覆盖默认行为：

```bash
STOCK_NEWS_VENV=/path/to/.venv-linux
STOCK_NEWS_HOST=127.0.0.1
STOCK_NEWS_PORT=8000
STOCK_NEWS_SCHEDULER_INTERVAL=600
```

### 手动方式

在 WSL2 / Linux 下手动创建虚拟环境并安装依赖：

```bash
python3.12 -m venv .venv-linux
source .venv-linux/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
```

复制配置文件：

```bash
cp .env.example .env
```

关键配置：

```env
APP_NAME=stock-news
APP_ENV=development
LOG_LEVEL=INFO

MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=stock_news
MYSQL_USER=stock_news
MYSQL_PASSWORD=change-me
MYSQL_CHARSET=utf8mb4

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=

SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_RECIPIENTS=
SMTP_RECIPIENT_GROUP=internal-team
SMTP_USE_TLS=true

AI_PROVIDER=heuristic
AI_MODEL=
AI_API_KEY=

NEWS_MAX_AGE_HOURS=24
```

初始化数据库：

```bash
python -m alembic upgrade head
python -m stock_news.cli seed-defaults
```

检查连接：

```bash
python -m stock_news.cli check
```

运行测试和代码检查：

```bash
python -m pytest -q
python -m ruff check .
python -m compileall src migrations
```

启动 API：

```bash
python -m uvicorn stock_news.main:app --host 127.0.0.1 --port 8000 --reload
```

构建 React 后台：

```bash
cd admin-ui
npm ci --cache ./.npm-cache
npm run build
cd ..
```

管理台访问地址：

```text
http://127.0.0.1:8000/admin
```

前台开发如果希望保留前台进程，可以分别使用：

```bash
bash tools/dev.sh run-api
bash tools/dev.sh run-worker
bash tools/dev.sh run-scheduler
```

需要 FastAPI 热重载时可使用：

```bash
bash tools/dev.sh run-api-dev
```

FastAPI 会把 `admin-ui/dist` 挂载到 `/admin`，并对 `/admin/...` 子路由使用 SPA fallback；
`/admin/api/*` 继续由 FastAPI 后端接口提供，不会被静态文件挂载吞掉。管理台支持登录鉴权、
角色权限、Dashboard、事件链路、失败恢复、配置管理、后台用户和审计日志。

创建第一个后台管理员：

```bash
python -m stock_news.cli admin-users create --email admin@example.com --password 'change-me' --role admin
```

启动 worker：

```bash
python -m stock_news.worker
```

只处理当前队列后退出：

```bash
python -m stock_news.worker --burst
```

## 常用命令

查看脱敏配置：

```bash
python -m stock_news.cli print-config
```

管理自选股：

```bash
python -m stock_news.cli symbols upsert --ticker AAPL --company-name "Apple Inc." --aliases "Apple" --sector Technology
python -m stock_news.cli symbols list --enabled true
python -m stock_news.cli symbols set-enabled --ticker AAPL --enabled false
python -m stock_news.cli symbols delete --ticker AAPL
```

管理新闻源：

```bash
python -m stock_news.cli sources list
python -m stock_news.cli sources set-enabled --name finance-rss --enabled true
```

管理邮件收件人：

```bash
python -m stock_news.cli recipients upsert --email user@example.com --name "张三" --group internal-team
python -m stock_news.cli recipients list --enabled true
python -m stock_news.cli recipients set-enabled --email user@example.com --enabled false
python -m stock_news.cli recipients delete --email user@example.com
```

手动抓取新闻：

```bash
python -m stock_news.cli ingest company-ir --limit 20
python -m stock_news.cli ingest sec-edgar --limit 5
python -m stock_news.cli ingest rss --source-name finance-rss --feed-url "https://example.com/feed.xml" --limit 10
```

手动执行处理链路：

```bash
python -m stock_news.cli ingest enrich-pending --limit 20
python -m stock_news.cli normalize pending --limit 20
python -m stock_news.cli candidates filter-pending --limit 20
python -m stock_news.cli ai assess-pending --limit 20
python -m stock_news.cli decisions decide-pending --limit 20
python -m stock_news.cli email send-pending --limit 20
```

查看结果：

```bash
python -m stock_news.cli ingest raw-items --limit 20
python -m stock_news.cli normalize events --ticker AAPL
python -m stock_news.cli candidates list
python -m stock_news.cli ai list
python -m stock_news.cli decisions list --should-push true
python -m stock_news.cli email list
python -m stock_news.cli monitor summary
```

队列和调度：

```bash
python -m stock_news.cli queue status
python -m stock_news.cli scheduler run-once
python -m stock_news.cli scheduler loop --interval-seconds 600
```

任务追踪和死信处理：

```bash
python -m stock_news.cli pipeline traces --limit 20
python -m stock_news.cli pipeline traces --status failed
python -m stock_news.cli dead-letter list --status open
python -m stock_news.cli dead-letter replay --dead-letter-id 1
python -m stock_news.cli dead-letter ignore --dead-letter-id 1
```

## Debian 12 部署

以下示例假设：

- 项目部署到 `/opt/stock-news`
- 运行用户为 `stocknews`
- API 监听 `127.0.0.1:8000`
- MySQL 和 Redis 安装在同一台服务器

### 1. 安装系统依赖

Debian 12 默认 Python 是 3.11，而本项目要求 Python 3.12+。建议使用 `pyenv` 安装 Python 3.12。

```bash
sudo apt update
sudo apt install -y \
  git curl build-essential pkg-config \
  libssl-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev \
  libffi-dev liblzma-dev tk-dev uuid-dev \
  default-mysql-server redis-server nginx
```

安装 Python 3.12：

```bash
curl https://pyenv.run | bash
```

把 pyenv 初始化加入当前用户 shell。若部署用户是 `stocknews`，请在该用户下执行：

```bash
echo 'export PYENV_ROOT="$HOME/.pyenv"' >> ~/.bashrc
echo 'command -v pyenv >/dev/null || export PATH="$PYENV_ROOT/bin:$PATH"' >> ~/.bashrc
echo 'eval "$(pyenv init -)"' >> ~/.bashrc
source ~/.bashrc
pyenv install 3.12.8
pyenv global 3.12.8
```

### 2. 创建运行用户和目录

```bash
sudo useradd --system --create-home --shell /bin/bash stocknews
sudo mkdir -p /opt/stock-news
sudo chown -R stocknews:stocknews /opt/stock-news
```

拉取代码：

```bash
sudo -u stocknews git clone <your-repo-url> /opt/stock-news
cd /opt/stock-news
```

如果代码已经通过其他方式上传到服务器，确保目录归属正确：

```bash
sudo chown -R stocknews:stocknews /opt/stock-news
```

### 3. 创建虚拟环境并安装项目

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
'
```

如需在服务器上运行测试，安装开发依赖：

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
'
```

### 4. 配置 MySQL

进入 MySQL：

```bash
sudo mysql
```

创建库和用户：

```sql
CREATE DATABASE stock_news CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'stock_news'@'localhost' IDENTIFIED BY 'replace-with-strong-password';
GRANT ALL PRIVILEGES ON stock_news.* TO 'stock_news'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 5. 配置 Redis

本机部署可先使用默认 Redis 配置：

```bash
sudo systemctl enable --now redis-server
redis-cli ping
```

返回 `PONG` 表示 Redis 正常。

### 6. 配置环境变量

```bash
sudo -u stocknews cp /opt/stock-news/.env.example /opt/stock-news/.env
sudo -u stocknews nano /opt/stock-news/.env
```

生产环境建议至少修改：

```env
APP_ENV=production
LOG_LEVEL=INFO

MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=stock_news
MYSQL_USER=stock_news
MYSQL_PASSWORD=replace-with-strong-password

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0

SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your-smtp-user
SMTP_PASSWORD=your-smtp-password
SMTP_FROM=stock-news@example.com
SMTP_RECIPIENTS=ops@example.com
SMTP_RECIPIENT_GROUP=internal-team
SMTP_USE_TLS=true

AI_PROVIDER=heuristic
NEWS_MAX_AGE_HOURS=24
```

如果使用外部 OpenAI-compatible 服务：

```env
AI_PROVIDER=https://your-ai-endpoint.example.com
AI_MODEL=your-model-name
AI_API_KEY=your-api-key
```

`AI_PROVIDER` 为 URL 时，系统会调用 `{AI_PROVIDER}/v1/chat/completions`。调用失败或输出结构不合法时会回退到本地启发式 provider。

### 7. 初始化数据库

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m alembic upgrade head
python -m stock_news.cli seed-defaults
python -m stock_news.cli check
'
```

### 8. 配置 systemd 服务

创建 API 服务：

```bash
sudo tee /etc/systemd/system/stock-news-api.service >/dev/null <<'EOF'
[Unit]
Description=Stock News FastAPI service
After=network.target mysql.service redis-server.service
Wants=mysql.service redis-server.service

[Service]
Type=simple
User=stocknews
Group=stocknews
WorkingDirectory=/opt/stock-news
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/stock-news/.venv/bin/python -m uvicorn stock_news.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

创建 worker 服务：

```bash
sudo tee /etc/systemd/system/stock-news-worker.service >/dev/null <<'EOF'
[Unit]
Description=Stock News RQ worker
After=network.target mysql.service redis-server.service
Wants=mysql.service redis-server.service

[Service]
Type=simple
User=stocknews
Group=stocknews
WorkingDirectory=/opt/stock-news
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/stock-news/.venv/bin/python -m stock_news.worker
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

创建 scheduler 服务。该服务会每 600 秒把公司 IR 和 SEC EDGAR 抓取任务放入队列：

```bash
sudo tee /etc/systemd/system/stock-news-scheduler.service >/dev/null <<'EOF'
[Unit]
Description=Stock News scheduler
After=network.target redis-server.service
Wants=redis-server.service

[Service]
Type=simple
User=stocknews
Group=stocknews
WorkingDirectory=/opt/stock-news
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/stock-news/.venv/bin/python -m stock_news.cli scheduler loop --interval-seconds 600
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
```

启动服务：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now stock-news-api stock-news-worker stock-news-scheduler
sudo systemctl status stock-news-api stock-news-worker stock-news-scheduler
```

查看日志：

```bash
journalctl -u stock-news-api -f
journalctl -u stock-news-worker -f
journalctl -u stock-news-scheduler -f
```

### 9. 配置 Nginx 反向代理

如果需要对外暴露 API，可用 Nginx 代理到本机 `8000`：

```bash
sudo tee /etc/nginx/sites-available/stock-news >/dev/null <<'EOF'
server {
    listen 80;
    server_name stock-news.example.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/stock-news /etc/nginx/sites-enabled/stock-news
sudo nginx -t
sudo systemctl reload nginx
```

检查接口：

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/ready
```

### 10. 上线后验证

添加收件人：

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m stock_news.cli recipients upsert --email user@example.com --name "User" --group internal-team
python -m stock_news.cli recipients list --enabled true
'
```

添加自选股：

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m stock_news.cli symbols upsert --ticker AAPL --company-name "Apple Inc." --aliases "Apple" --sector Technology
python -m stock_news.cli symbols list --enabled true
'
```

手动入队一轮抓取：

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m stock_news.cli scheduler run-once
python -m stock_news.cli queue status
'
```

查看系统摘要：

```bash
sudo -u stocknews bash -lc '
cd /opt/stock-news
source .venv/bin/activate
python -m stock_news.cli monitor summary
'
```

## 运维建议

- `.env` 包含数据库、SMTP、AI 密钥，不要提交到 Git。
- 对外暴露 API 时建议配合 HTTPS、访问控制或内网限制。
- `finance-rss` 默认可信度较低且默认禁用，生产建议优先使用公司官方源和 SEC EDGAR。
- SMTP 配置完成后，可用 `python -m stock_news.cli email test-send --to user@example.com` 测试邮件样式。
- 部署更新后执行 `python -m alembic upgrade head`，再重启 systemd 服务。
- 通过 `journalctl`、`python -m stock_news.cli queue status`、`python -m stock_news.cli pipeline traces --status failed`、`python -m stock_news.cli dead-letter list --status open` 和 `python -m stock_news.cli monitor summary` 排查运行状态。

## 目录结构

```text
.
├── alembic.ini
├── migrations/
│   └── versions/
├── src/
│   └── stock_news/
│       ├── cli.py
│       ├── main.py
│       ├── worker.py
│       ├── models.py
│       ├── ingestion.py
│       ├── normalization.py
│       ├── rules.py
│       ├── ai.py
│       ├── decisions.py
│       ├── email.py
│       ├── queues.py
│       └── scheduler.py
├── tests/
├── .env.example
├── pyproject.toml
└── README.md
```
