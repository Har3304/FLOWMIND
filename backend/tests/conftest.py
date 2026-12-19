import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOWMIND_DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("FLOWMIND_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FLOWMIND_SYNC_RUNS", "1")
    monkeypatch.setenv("FLOWMIND_SQL_ALLOW_DIR", str(tmp_path))
    monkeypatch.setenv("FLOWMIND_FRONTEND_DIST", str(tmp_path / "nodist"))
    monkeypatch.setenv("FLOWMIND_LLM_PROVIDER", "offline")
    from flowmind import config, db, llm
    config.get_settings.cache_clear()
    db.reset_engine()
    llm.set_client(None)
    from flowmind.security import LIMITS
    LIMITS.reset()
    from fastapi.testclient import TestClient

    from flowmind.api import app
    with TestClient(app) as c:
        yield c
    db.reset_engine()
    config.get_settings.cache_clear()


def auth(tok):
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def demo_ws(client):
    d = client.post("/api/demo/session").json()
    d["h"] = auth(d["token"])
    d["base"] = f"/api/ws/{d['workspace_id']}"
    return d
