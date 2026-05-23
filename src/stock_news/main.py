from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from stock_news.checks import run_checks
from stock_news.config import get_settings
from stock_news.logging import configure_logging
from stock_news.web_admin import router as admin_router

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(title=settings.app_name)
app.include_router(admin_router)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ADMIN_DIST_DIR = PROJECT_ROOT / "admin-ui" / "dist"
ADMIN_INDEX = ADMIN_DIST_DIR / "index.html"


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


@app.get("/admin", include_in_schema=False)
@app.get("/admin/{path:path}", include_in_schema=False)
def admin_spa(path: str = ""):
    if path.startswith("api/"):
        raise HTTPException(status_code=404, detail="admin api route not found")
    if not ADMIN_INDEX.exists():
        return HTMLResponse(
            "<!doctype html><title>Admin UI not built</title>"
            "<h1>Admin UI not built</h1>"
            "<p>Run <code>cd admin-ui && npm run build</code>.</p>",
            status_code=503,
        )

    if path:
        candidate = (ADMIN_DIST_DIR / path).resolve()
        try:
            candidate.relative_to(ADMIN_DIST_DIR.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="admin asset not found") from None
        if candidate.is_file():
            return FileResponse(candidate)

    return FileResponse(ADMIN_INDEX)
