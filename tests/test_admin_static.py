from __future__ import annotations

from fastapi.testclient import TestClient

from stock_news import main


def test_admin_spa_serves_index_for_root_and_subroute(tmp_path, monkeypatch) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<!doctype html><div id=\"root\"></div>", encoding="utf-8")
    monkeypatch.setattr(main, "ADMIN_DIST_DIR", dist)
    monkeypatch.setattr(main, "ADMIN_INDEX", index)

    client = TestClient(main.app)

    root_response = client.get("/admin")
    subroute_response = client.get("/admin/pipeline-traces")

    assert root_response.status_code == 200
    assert "<div id=\"root\"></div>" in root_response.text
    assert subroute_response.status_code == 200
    assert "<div id=\"root\"></div>" in subroute_response.text


def test_admin_spa_serves_built_assets(tmp_path, monkeypatch) -> None:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    index = dist / "index.html"
    index.write_text("<!doctype html>", encoding="utf-8")
    asset = assets / "index.js"
    asset.write_text("console.log('ok')", encoding="utf-8")
    monkeypatch.setattr(main, "ADMIN_DIST_DIR", dist)
    monkeypatch.setattr(main, "ADMIN_INDEX", index)

    response = TestClient(main.app).get("/admin/assets/index.js")

    assert response.status_code == 200
    assert "console.log" in response.text


def test_admin_api_is_not_handled_by_spa_fallback(tmp_path, monkeypatch) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_text("<!doctype html>", encoding="utf-8")
    monkeypatch.setattr(main, "ADMIN_DIST_DIR", dist)
    monkeypatch.setattr(main, "ADMIN_INDEX", index)

    response = TestClient(main.app).get("/admin/api/missing-route")

    assert response.status_code == 404
    assert "doctype" not in response.text.lower()
