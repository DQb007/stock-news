from __future__ import annotations

from fastapi import FastAPI

from stock_news.checks import run_checks
from stock_news.config import get_settings
from stock_news.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(title=settings.app_name)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


@app.get("/health/ready")
def ready() -> dict[str, object]:
    results = run_checks(settings)
    is_ready = all(result.status == "ok" for result in results)
    return {
        "status": "ok" if is_ready else "error",
        "checks": [result.as_dict() for result in results],
    }
