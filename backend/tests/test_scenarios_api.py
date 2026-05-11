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
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_list_empty_when_no_file(client):
    res = client.get("/api/scenarios")
    assert res.status_code == 200
    assert res.json() == {"scenarios": []}


def test_create_assigns_id_and_date(client):
    res = client.post(
        "/api/scenarios",
        json={"name": "Krise 2008", "color": "#ef4444", "shocks": {"b1": -50, "b2": -25}},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["id"].startswith("sc_")
    assert body["name"] == "Krise 2008"
    assert body["created_at"] == date.today().isoformat()
    assert body["shocks"] == {"b1": -50.0, "b2": -25.0}


def test_create_clamps_shock_values(client):
    res = client.post(
        "/api/scenarios",
        json={"name": "Extrem", "shocks": {"b1": -200, "b2": 500}},
    )
    body = res.json()
    assert body["shocks"]["b1"] == -100.0
    assert body["shocks"]["b2"] == 200.0


def test_patch_updates_partial(client):
    new = client.post("/api/scenarios", json={"name": "X", "shocks": {"b1": -10}}).json()
    res = client.patch(f"/api/scenarios/{new['id']}", json={"name": "Y"})
    assert res.status_code == 200
    assert res.json()["name"] == "Y"
    # shocks unverändert
    assert res.json()["shocks"] == {"b1": -10.0}


def test_patch_unknown_404(client):
    res = client.patch("/api/scenarios/sc_nope", json={"name": "X"})
    assert res.status_code == 404


def test_delete_removes(client):
    new = client.post("/api/scenarios", json={"name": "X"}).json()
    res = client.delete(f"/api/scenarios/{new['id']}")
    assert res.status_code == 204
    listing = client.get("/api/scenarios").json()
    assert listing["scenarios"] == []


def test_delete_unknown_404(client):
    res = client.delete("/api/scenarios/sc_nope")
    assert res.status_code == 404


def test_list_returns_multiple(client):
    client.post("/api/scenarios", json={"name": "A", "shocks": {"b1": -10}})
    client.post("/api/scenarios", json={"name": "B", "shocks": {"b1": -20}})
    listing = client.get("/api/scenarios").json()
    assert len(listing["scenarios"]) == 2
    assert {s["name"] for s in listing["scenarios"]} == {"A", "B"}
