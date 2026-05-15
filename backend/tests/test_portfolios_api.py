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
        {"tree": [
            {"id": "g", "type": "group", "name": "G", "children": [
                {"id": "stk_aaa", "type": "stock", "ticker": "AAA", "name": "A",
                 "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                {"id": "stk_bbb", "type": "stock", "ticker": "BBB", "name": "B",
                 "currency": "USD", "asset_class": "stock", "analyst_estimates": []},
            ]}
        ]},
    )
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_index_migrates_when_no_index_but_old_portfolio(client):
    """Legacy: data/portfolio.json existiert, kein portfolios.json. Beim ersten GET
    sollte ein 'default'-Portfolio im Index erscheinen mit den Inhalten des alten Files."""
    storage.write_json("portfolio.json", {
        "name": "Altes Portfolio",
        "display_currency": "EUR",
        "batches": [{"id": "b1", "name": "B1", "color": "#000",
                     "holdings": [{"stock_id": "stk_aaa", "quantity": 5}]}],
    })
    res = client.get("/api/portfolios")
    assert res.status_code == 200
    idx = res.json()
    assert idx["active_id"] == "default"
    assert len(idx["portfolios"]) == 1
    assert idx["portfolios"][0]["name"] == "Altes Portfolio"
    # Aktives Portfolio liefert die Daten
    p = client.get("/api/portfolio").json()
    assert p["name"] == "Altes Portfolio"
    assert p["batches"][0]["holdings"][0]["stock_id"] == "stk_aaa"


def test_create_and_activate(client):
    client.get("/api/portfolios")  # triggert migration zu default
    new_meta = client.post("/api/portfolios", json={"name": "Zweites"}).json()
    assert new_meta["name"] == "Zweites"
    pid = new_meta["id"]
    # Aktivieren
    r = client.post(f"/api/portfolios/{pid}/activate")
    assert r.status_code == 200
    assert r.json()["active_id"] == pid
    # /api/portfolio liefert jetzt das neue (leer, name="Zweites")
    p = client.get("/api/portfolio").json()
    assert p["name"] == "Zweites"
    assert p["batches"] == []


def test_put_writes_to_active(client):
    client.get("/api/portfolios")
    new = client.post("/api/portfolios", json={"name": "Zweites"}).json()
    client.post(f"/api/portfolios/{new['id']}/activate")
    body = {"name": "Zweites", "display_currency": "EUR",
            "batches": [{"id": "b1", "name": "B1", "color": "#000",
                         "holdings": [{"stock_id": "stk_bbb", "quantity": 7}]}]}
    r = client.put("/api/portfolio", json=body)
    assert r.status_code == 200
    # Re-lesen
    p = client.get("/api/portfolio").json()
    assert p["batches"][0]["holdings"][0]["quantity"] == 7
    # default-Portfolio ist unverändert (leer)
    client.post("/api/portfolios/default/activate")
    p_default = client.get("/api/portfolio").json()
    assert p_default["batches"] == []


def test_rename_and_delete(client):
    client.get("/api/portfolios")
    new = client.post("/api/portfolios", json={"name": "Loeschmich"}).json()
    pid = new["id"]
    # rename
    r = client.patch(f"/api/portfolios/{pid}", json={"name": "Umbenannt"})
    assert r.status_code == 200
    assert r.json()["name"] == "Umbenannt"
    # delete (nicht active, nicht letzte)
    r = client.delete(f"/api/portfolios/{pid}")
    assert r.status_code == 200
    # weg aus Index
    idx = client.get("/api/portfolios").json()
    assert pid not in [e["id"] for e in idx["portfolios"]]


def test_cannot_delete_active_or_last(client):
    client.get("/api/portfolios")
    # default ist active und einziges → delete muss 400 sein
    r = client.delete("/api/portfolios/default")
    assert r.status_code == 400
    # Mit einem zweiten Portfolio: default bleibt active, kann nicht gelöscht werden
    client.post("/api/portfolios", json={"name": "Zwei"}).json()
    r = client.delete("/api/portfolios/default")
    assert r.status_code == 400


def test_export_roundtrip(client):
    client.get("/api/portfolios")
    body = {"name": "Original", "display_currency": "EUR",
            "batches": [{"id": "b1", "name": "Tech", "color": "#000",
                         "holdings": [
                             {"stock_id": "stk_aaa", "quantity": 3},
                             {"stock_id": "stk_bbb", "quantity": 4.5},
                         ]}]}
    client.put("/api/portfolio", json=body)
    export = client.get("/api/portfolios/default/export").json()
    assert export["version"] == 1
    assert export["portfolio"]["name"] == "Original"
    tickers = [s["ticker"] for s in export["stocks"]]
    assert sorted(tickers) == ["AAA", "BBB"]
    # Re-import (gleiche Tickers existieren bereits → kein neuer Stock angelegt)
    imp = client.post("/api/portfolios/import", json=export).json()
    assert imp["stocks_added"] == 0
    new_pid = imp["id"]
    client.post(f"/api/portfolios/{new_pid}/activate")
    p = client.get("/api/portfolio").json()
    assert p["name"] == "Original"
    # gemappte stock_ids zeigen auf die existierenden
    sids = sorted(h["stock_id"] for b in p["batches"] for h in b["holdings"])
    assert sids == ["stk_aaa", "stk_bbb"]


def test_import_with_unknown_tickers_adds_to_library(client):
    client.get("/api/portfolios")
    export = {
        "version": 1,
        "exported_at": "2026-05-15T00:00:00Z",
        "portfolio": {
            "name": "Vom Kumpel",
            "display_currency": "EUR",
            "batches": [{"id": "b1", "name": "Crypto", "color": "#000",
                         "holdings": [{"stock_id": "ext_xyz", "quantity": 2}]}],
        },
        "stocks": [
            {"id": "ext_xyz", "ticker": "XYZ", "name": "XYZ Corp",
             "currency": "USD", "asset_class": "stock"},
        ],
    }
    imp = client.post("/api/portfolios/import", json=export).json()
    assert imp["stocks_added"] == 1
    # stocks.json hat jetzt eine "Importiert"-Gruppe mit XYZ
    stocks_doc = storage.read_json("stocks.json", default={})
    names = []

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                names.append(n["ticker"])
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    assert "XYZ" in names
    # neues Portfolio hat den gemappten stock_id
    new_pid = imp["id"]
    client.post(f"/api/portfolios/{new_pid}/activate")
    p = client.get("/api/portfolio").json()
    sid = p["batches"][0]["holdings"][0]["stock_id"]
    assert sid.startswith("stk_")  # neu generiert, nicht "ext_xyz"


def test_import_with_name_override(client):
    """Wenn ?name= gesetzt ist, überschreibt es den Portfolio-Namen aus dem JSON."""
    client.get("/api/portfolios")
    export = {
        "version": 1,
        "exported_at": "2026-05-15T00:00:00Z",
        "portfolio": {
            "name": "Original-Name",
            "display_currency": "EUR",
            "batches": [],
        },
        "stocks": [],
    }
    imp = client.post("/api/portfolios/import?name=Kumpel-Portfolio", json=export).json()
    assert imp["name"] == "Kumpel-Portfolio"
    # Aktivieren + auslesen
    client.post(f"/api/portfolios/{imp['id']}/activate")
    p = client.get("/api/portfolio").json()
    assert p["name"] == "Kumpel-Portfolio"
    # Leerer name → falls auf default (eingebetteten Namen)
    imp2 = client.post("/api/portfolios/import?name=", json=export).json()
    assert imp2["name"] == "Original-Name"


def test_invalid_id_rejected(client):
    client.get("/api/portfolios")
    r = client.post("/api/portfolios/INVALID-ID-with-UPPER/activate")
    # entweder 400 (validation) oder 404 (not found via id-check)
    assert r.status_code in (400, 404)
