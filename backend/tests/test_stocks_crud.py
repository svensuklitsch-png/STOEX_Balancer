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
    storage.write_json(
        "stocks.json",
        {
            "tree": [
                {
                    "id": "grp_tech",
                    "type": "group",
                    "name": "Tech",
                    "children": [
                        {
                            "id": "stk_existing",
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


# ---- Stock anlegen -----------------------------------------------------------


def test_add_stock_top_level(client):
    res = client.post(
        "/api/stocks",
        json={"ticker": "AAPL", "name": "Apple", "currency": "USD", "asset_class": "stock"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["id"].startswith("stk_")
    assert body["ticker"] == "AAPL"
    # In doc gespeichert (Top-Level)
    doc = storage.read_json("stocks.json", default=None)
    top_ids = [n["id"] for n in doc["tree"]]
    assert body["id"] in top_ids


def test_add_stock_into_group(client):
    res = client.post(
        "/api/stocks",
        json={"ticker": "MSFT", "name": "Microsoft", "currency": "USD", "group_id": "grp_tech"},
    )
    assert res.status_code == 201
    new_id = res.json()["id"]
    doc = storage.read_json("stocks.json", default=None)
    tech = next(n for n in doc["tree"] if n["id"] == "grp_tech")
    assert new_id in [c["id"] for c in tech["children"]]


def test_add_stock_rejects_unknown_group(client):
    res = client.post(
        "/api/stocks",
        json={"ticker": "X", "name": "X", "currency": "USD", "group_id": "grp_nope"},
    )
    assert res.status_code == 404


def test_add_stock_rejects_duplicate_ticker(client):
    res = client.post(
        "/api/stocks",
        json={"ticker": "NVDA", "name": "Dup", "currency": "USD"},
    )
    assert res.status_code == 409


def test_add_stock_uppercases_currency(client):
    res = client.post(
        "/api/stocks", json={"ticker": "TSLA", "name": "Tesla", "currency": "usd"}
    )
    assert res.json()["currency"] == "USD"


# ---- Stock patchen -----------------------------------------------------------


def test_patch_rename_and_currency(client):
    res = client.patch(
        "/api/stocks/stk_existing",
        json={"name": "NVIDIA Corp", "currency": "eur"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "NVIDIA Corp"
    assert body["currency"] == "EUR"


def test_patch_move_to_top_level(client):
    res = client.patch("/api/stocks/stk_existing", json={"group_id": None})
    assert res.status_code == 200
    doc = storage.read_json("stocks.json", default=None)
    assert any(n.get("id") == "stk_existing" for n in doc["tree"])
    # nicht mehr in grp_tech
    tech = next(n for n in doc["tree"] if n["id"] == "grp_tech")
    assert all(c["id"] != "stk_existing" for c in tech["children"])


def test_patch_ticker_conflict(client):
    # Zweiten Stock anlegen
    new = client.post("/api/stocks", json={"ticker": "AAPL", "name": "A", "currency": "USD"}).json()
    res = client.patch(f"/api/stocks/{new['id']}", json={"ticker": "NVDA"})
    assert res.status_code == 409


def test_patch_unknown_returns_404(client):
    res = client.patch("/api/stocks/stk_nope", json={"name": "X"})
    assert res.status_code == 404


def test_patch_sets_and_clears_model_override(client):
    """Setzen und Loeschen des Drift-Overrides per PATCH (Phase 6e.2)."""
    # Setzen
    res = client.patch("/api/stocks/stk_existing", json={"model_override": {"drift": "capm"}})
    assert res.status_code == 200
    doc = storage.read_json("stocks.json", default=None)
    stock = next(s for n in doc["tree"] for s in n.get("children", []) if s["id"] == "stk_existing")
    assert stock["model_override"] == {"drift": "capm"}

    # Loeschen: drift=null
    res = client.patch("/api/stocks/stk_existing", json={"model_override": {"drift": None}})
    assert res.status_code == 200
    doc = storage.read_json("stocks.json", default=None)
    stock = next(s for n in doc["tree"] for s in n.get("children", []) if s["id"] == "stk_existing")
    assert "model_override" not in stock


def test_patch_invalid_drift_mode_rejected(client):
    """Pydantic Literal-Validierung wirft 422 bei unbekanntem Drift-Mode."""
    res = client.patch("/api/stocks/stk_existing", json={"model_override": {"drift": "bogus"}})
    assert res.status_code == 422


# ---- Stock löschen -----------------------------------------------------------


def test_delete_stock_ok(client):
    res = client.delete("/api/stocks/stk_existing")
    assert res.status_code == 204
    doc = storage.read_json("stocks.json", default=None)
    tech = next(n for n in doc["tree"] if n["id"] == "grp_tech")
    assert tech["children"] == []


def test_delete_stock_blocked_if_in_portfolio(client):
    storage.write_json(
        "portfolio.json",
        {
            "name": "P",
            "display_currency": "EUR",
            "batches": [{"id": "b1", "name": "B", "color": "#000",
                         "holdings": [{"stock_id": "stk_existing", "quantity": 10}]}],
        },
    )
    res = client.delete("/api/stocks/stk_existing")
    assert res.status_code == 409
    assert "Portfolio" in res.json()["detail"]


def test_delete_unknown_stock_404(client):
    res = client.delete("/api/stocks/stk_nope")
    assert res.status_code == 404


# ---- Gruppen -----------------------------------------------------------------


def test_add_group_top_level(client):
    res = client.post("/api/stocks/groups", json={"name": "Bonds"})
    assert res.status_code == 201
    new_id = res.json()["id"]
    assert new_id.startswith("grp_")
    doc = storage.read_json("stocks.json", default=None)
    assert any(n["id"] == new_id for n in doc["tree"])


def test_add_group_nested(client):
    res = client.post("/api/stocks/groups", json={"name": "Cloud", "parent_id": "grp_tech"})
    assert res.status_code == 201
    new_id = res.json()["id"]
    doc = storage.read_json("stocks.json", default=None)
    tech = next(n for n in doc["tree"] if n["id"] == "grp_tech")
    assert any(c["id"] == new_id for c in tech["children"])


def test_delete_empty_group(client):
    new = client.post("/api/stocks/groups", json={"name": "Empty"}).json()
    res = client.delete(f"/api/stocks/groups/{new['id']}")
    assert res.status_code == 204


def test_delete_non_empty_group_blocked(client):
    res = client.delete("/api/stocks/groups/grp_tech")
    assert res.status_code == 409
