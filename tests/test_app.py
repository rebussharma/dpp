from contextlib import contextmanager

import pytest

from server import app as app_module
from server import db
from server.app import create_app
from server.config import Config


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "_pool", None)
    monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)
    app = create_app(Config(endpoint_name=None, hold_minutes=15, pool_max_size=1))
    return app.test_client()


def fake_connection(fail: bool):
    class Conn:
        def execute(self, sql):
            if fail:
                raise OSError("db down")

    @contextmanager
    def connection():
        yield Conn()

    return connection


def test_health_ok(client, monkeypatch):
    monkeypatch.setattr(db, "connection", fake_connection(fail=False))
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}


def test_health_db_down_returns_503_json(client, monkeypatch):
    monkeypatch.setattr(db, "connection", fake_connection(fail=True))
    res = client.get("/api/health")
    assert res.status_code == 503
    assert res.get_json()["error"] == "DB_UNAVAILABLE"


def test_unknown_api_path_is_json_404_not_index(client, tmp_path):
    (tmp_path / "index.html").write_text("<html>spa</html>")
    res = client.get("/api/nope")
    assert res.status_code == 404
    assert res.get_json()["error"] == "NOT_FOUND"


def test_wrong_method_is_json(client):
    res = client.post("/api/health")
    assert res.status_code == 405
    assert res.get_json()["error"] == "METHOD_NOT_ALLOWED"


def test_spa_fallback_serves_index(client, tmp_path):
    (tmp_path / "index.html").write_text("<html>spa</html>")
    (tmp_path / "app.js").write_text("console.log(1)")
    assert client.get("/").data == b"<html>spa</html>"
    assert client.get("/showtimes/3").data == b"<html>spa</html>"
    assert client.get("/app.js").data == b"console.log(1)"


def test_missing_frontend_build_is_explicit(client):
    res = client.get("/")
    assert res.status_code == 503
