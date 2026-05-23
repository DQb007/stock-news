from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus


def load_dotenv(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ[key] = value


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return int(value)


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    log_level: str
    admin_session_secret: str

    mysql_host: str
    mysql_port: int
    mysql_database: str
    mysql_user: str
    mysql_password: str
    mysql_charset: str

    redis_host: str
    redis_port: int
    redis_db: int
    redis_password: str | None

    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    smtp_from: str
    smtp_recipients: str
    smtp_recipient_group: str
    smtp_use_tls: bool

    ai_provider: str
    ai_model: str
    ai_api_key: str

    news_max_age_hours: int

    @property
    def mysql_url(self) -> str:
        user = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password)
        database = quote_plus(self.mysql_database)
        return (
            f"mysql+pymysql://{user}:{password}@{self.mysql_host}:{self.mysql_port}/"
            f"{database}?charset={self.mysql_charset}"
        )

    @property
    def redis_url(self) -> str:
        auth = ""
        if self.redis_password:
            auth = f":{quote_plus(self.redis_password)}@"
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    def redacted(self) -> dict[str, str | int | bool | None]:
        return {
            "app_name": self.app_name,
            "app_env": self.app_env,
            "log_level": self.log_level,
            "admin_session_secret": "***" if self.admin_session_secret else "",
            "mysql_host": self.mysql_host,
            "mysql_port": self.mysql_port,
            "mysql_database": self.mysql_database,
            "mysql_user": self.mysql_user,
            "mysql_password": "***" if self.mysql_password else "",
            "mysql_charset": self.mysql_charset,
            "redis_host": self.redis_host,
            "redis_port": self.redis_port,
            "redis_db": self.redis_db,
            "redis_password": "***" if self.redis_password else "",
            "smtp_host": self.smtp_host,
            "smtp_port": self.smtp_port,
            "smtp_username": self.smtp_username,
            "smtp_password": "***" if self.smtp_password else "",
            "smtp_from": self.smtp_from,
            "smtp_recipients": self.smtp_recipients,
            "smtp_recipient_group": self.smtp_recipient_group,
            "smtp_use_tls": self.smtp_use_tls,
            "ai_provider": self.ai_provider,
            "ai_model": self.ai_model,
            "ai_api_key": "***" if self.ai_api_key else "",
            "news_max_age_hours": self.news_max_age_hours,
        }


def get_settings() -> Settings:
    load_dotenv()
    return Settings(
        app_name=os.getenv("APP_NAME", "stock-news"),
        app_env=os.getenv("APP_ENV", "development"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        admin_session_secret=(
            os.getenv("ADMIN_SESSION_SECRET")
            or os.getenv("APP_SECRET")
            or os.getenv("MYSQL_PASSWORD")
            or "stock-news-dev-session-secret"
        ),
        mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        mysql_port=_int_env("MYSQL_PORT", 3306),
        mysql_database=os.getenv("MYSQL_DATABASE", "stock_news"),
        mysql_user=os.getenv("MYSQL_USER", "stock_news"),
        mysql_password=os.getenv("MYSQL_PASSWORD", ""),
        mysql_charset=os.getenv("MYSQL_CHARSET", "utf8mb4"),
        redis_host=os.getenv("REDIS_HOST", "127.0.0.1"),
        redis_port=_int_env("REDIS_PORT", 6379),
        redis_db=_int_env("REDIS_DB", 0),
        redis_password=os.getenv("REDIS_PASSWORD") or None,
        smtp_host=os.getenv("SMTP_HOST", ""),
        smtp_port=_int_env("SMTP_PORT", 587),
        smtp_username=os.getenv("SMTP_USERNAME", ""),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_from=os.getenv("SMTP_FROM", ""),
        smtp_recipients=os.getenv("SMTP_RECIPIENTS", ""),
        smtp_recipient_group=os.getenv("SMTP_RECIPIENT_GROUP", "internal-team"),
        smtp_use_tls=_bool_env("SMTP_USE_TLS", True),
        ai_provider=os.getenv("AI_PROVIDER", ""),
        ai_model=os.getenv("AI_MODEL", ""),
        ai_api_key=os.getenv("AI_API_KEY", ""),
        news_max_age_hours=_int_env("NEWS_MAX_AGE_HOURS", 24),
    )
