from __future__ import annotations

from datetime import date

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
    storage.write_json(
        "stocks.json",
        {
            "tree": [
                {
                    "id": "grp",
                    "type": "group",
                    "name": "G",
                    "children": [
                        {
                            "id": "stk_nvda",
                            "type": "stock",
                            "ticker": "NVDA",
                            "name": "NVIDIA",
                            "currency": "USD",
                            "asset_class": "stock",
                            "analyst_estimates": [],
                        }
                    ],
                }
            ]
        },
    )
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_add_estimate_assigns_id_and_date(client):
    res = client.post("/api/stocks/stk_nvda/estimates", json={"growth_pct": 15.5, "source": "Goldman"})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["id"].startswith("est_")
    assert body["date"] == date.today().isoformat()
    assert body["growth_pct"] == 15.5
    assert body["source"] == "Goldman"


def test_add_estimate_persists_in_stocks_json(client):
    client.post("/api/stocks/stk_nvda/estimates", json={"growth_pct": 10, "source": "Source A"})
    client.post("/api/stocks/stk_nvda/estimates", json={"growth_pct": 20, "source": "Source B"})
    doc = storage.read_json("stocks.json", default=None)
    estimates = doc["tree"][0]["children"][0]["analyst_estimates"]
    assert len(estimates) == 2
    assert {e["source"] for e in estimates} == {"Source A", "Source B"}


def test_add_estimate_unknown_stock_returns_404(client):
    res = client.post("/api/stocks/stk_unknown/estimates", json={"growth_pct": 1, "source": "x"})
    assert res.status_code == 404


def test_add_estimate_rejects_empty_source(client):
    res = client.post("/api/stocks/stk_nvda/estimates", json={"growth_pct": 1, "source": ""})
    assert res.status_code == 422


def test_delete_estimate_removes_it(client):
    add = client.post("/api/stocks/stk_nvda/estimates", json={"growth_pct": 12, "source": "X"})
    est_id = add.json()["id"]
    res = client.delete(f"/api/stocks/stk_nvda/estimates/{est_id}")
    assert res.status_code == 204
    doc = storage.read_json("stocks.json", default=None)
    assert doc["tree"][0]["children"][0]["analyst_estimates"] == []


def test_delete_estimate_unknown_returns_404(client):
    res = client.delete("/api/stocks/stk_nvda/estimates/est_nope")
    assert res.status_code == 404
