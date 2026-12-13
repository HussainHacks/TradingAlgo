from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np
import pytest
from fastapi.testclient import TestClient
from apex import api, study

admin = {"Authorization": "Bearer " + "a" * 32}
viewer = {"Authorization": "Bearer " + "b" * 32}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APEX_ADMIN", "a" * 32)
    monkeypatch.setenv("APEX_VIEW", "b" * 32)
    monkeypatch.setenv("APEX_LEDGER", str(tmp_path / "test.db"))
    for mod in (api, study):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    with TestClient(api.app) as c:
        yield c


def test_permissions(client):
    assert client.get("/api/state").status_code == 401
    assert client.post("/api/kill", headers=viewer).status_code == 403
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/runs/invalid", headers=viewer).status_code == 404
    assert client.get("/metrics").status_code == 200


def test_internal_paper(client):
    now = datetime.now(timezone.utc)

    def feed(age, w):
        bar = dict(
            timestamp=(now - timedelta(seconds=age)).isoformat(),
            symbol="BTC/USD",
            open=100,
            high=102,
            low=99,
            close=101,
            volume=1e6,
            target=w,
        )
        return client.post("/api/paper", json=bar, headers=admin)

    assert feed(600, 0.04).status_code == 422
    assert feed(120, 0.04).status_code == 200
    assert feed(60, None).status_code == 200
    assert client.get("/api/state", headers=viewer).json()["paper"]["cash"] < 100000
    assert client.post("/api/kill", headers=admin).json()["killed"]
    assert client.get("/api/state", headers=admin).json()["paper"]["killed"]


def test_study(client, tmp_path):
    ix = pd.date_range("2020-01-01", periods=720, tz="UTC")
    p = 100 + np.sin(np.arange(720) / 10)
    f = pd.DataFrame(dict(open=p, close=p, high=p + 1, low=p - 1, volume=1e5), index=ix)
    path = tmp_path / "BTCUSDT.parquet"
    f.to_parquet(path)
    resp = client.post("/api/study/BTCUSDT/trend", headers=admin)
    assert resp.status_code == 200, resp.text
    result = client.get("/api/runs/" + resp.json()["id"], headers=viewer).json()
    assert len(result["results"]) == 8
    assert result["status"] == "complete"
    assert (
        client.get("/api/state", headers=viewer).json()["runs"][0]["id"] == result["id"]
    )
    f.drop(ix[20]).to_parquet(path)
    with pytest.raises(ValueError):
        study.execute("BTCUSDT", "trend")
