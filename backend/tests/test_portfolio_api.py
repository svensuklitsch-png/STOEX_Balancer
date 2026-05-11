from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core import storage


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    data = tmp_path / "data"
    backups = data / "backups"
    monkeypatch.setattr(storage, "DATA_DIR", data)
    monkeypatch.setattr(storage, "BACKUP_DIR", backups)
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_get_returns_default_when_no_file(client):
    res = client.get("/api/portfolio")
    assert res.status_code == 200
    body = res.json()
    assert body["batches"] == []
    assert body["display_currency"] == "EUR"


def test_put_roundtrip(client):
    payload = {
        "name": "Test",
        "display_currency": "EUR",
        "batches": [
            {
                "id": "b1",
                "name": "KI",
                "color": "#ff6b6b",
                "holdings": [{"stock_id": "stk_nvda", "quantity": 30}],
            }
        ],
    }
    res = client.put("/api/portfolio", json=payload)
    assert res.status_code == 200, res.text

    res2 = client.get("/api/portfolio")
    assert res2.json()["batches"][0]["holdings"][0]["stock_id"] == "stk_nvda"


def test_put_rejects_duplicate_stock_across_batches(client):
    payload = {
        "name": "Test",
        "display_currency": "EUR",
        "batches": [
            {"id": "b1", "name": "A", "color": "#000", "holdings": [{"stock_id": "stk_x", "quantity": 1}]},
            {"id": "b2", "name": "B", "color": "#000", "holdings": [{"stock_id": "stk_x", "quantity": 1}]},
        ],
    }
    res = client.put("/api/portfolio", json=payload)
    assert res.status_code == 400
    assert "Move-Semantik" in res.json()["detail"]
