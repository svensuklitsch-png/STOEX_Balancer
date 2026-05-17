from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core import pricing, storage


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    data = tmp_path / "data"
    backups = data / "backups"
    monkeypatch.setattr(storage, "DATA_DIR", data)
    monkeypatch.setattr(storage, "BACKUP_DIR", backups)
    # Beispiel-Stamm-Liste anlegen
    storage.write_json(
        "stocks.json",
        {
            "tree": [
                {
                    "id": "grp",
                    "type": "group",
                    "name": "Mix",
                    "children": [
                        {
                            "id": "stk_nvda",
                            "type": "stock",
                            "ticker": "NVDA",
                            "name": "NVIDIA",
                            "currency": "USD",
                            "asset_class": "stock",
                            "analyst_estimates": [],
                        },
                        {
                            "id": "stk_sap",
                            "type": "stock",
                            "ticker": "SAP.DE",
                            "name": "SAP",
                            "currency": "EUR",
                            "asset_class": "stock",
                            "analyst_estimates": [],
                        },
                    ],
                }
            ]
        },
    )
    # Portfolio mit beiden Stocks
    storage.write_json(
        "portfolio.json",
        {
            "name": "T",
            "display_currency": "EUR",
            "batches": [
                {
                    "id": "b1",
                    "name": "Mix",
                    "color": "#000",
                    "holdings": [
                        {"stock_id": "stk_nvda", "quantity": 10},
                        {"stock_id": "stk_sap", "quantity": 5},
                    ],
                }
            ],
        },
    )
    yield


@pytest.fixture()
def mock_yfinance(monkeypatch):
    """Ersetzt _fetch_prices durch deterministische Werte."""

    def fake_fetch(tickers):
        table = {
            "NVDA": 100.0,
            "SAP.DE": 175.0,
            "EURUSD=X": 1.10,  # 1 EUR = 1.10 USD
        }
        return {t: table[t] for t in tickers if t in table}

    monkeypatch.setattr(pricing, "_fetch_prices", fake_fetch)


@pytest.fixture()
def client():
    return TestClient(app)


def test_refresh_returns_eur_prices(client, mock_yfinance):
    res = client.post("/api/prices/refresh")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["fx"]["USD"] == pytest.approx(1.10)
    assert body["fx"]["EUR"] == 1.0
    # NVDA: 100 USD / 1.10 -> ~90.909 EUR
    assert body["prices"]["NVDA"]["eur_price"] == pytest.approx(100.0 / 1.10)
    assert body["prices"]["NVDA"]["currency"] == "USD"
    # SAP.DE: 175 EUR -> 175 EUR
    assert body["prices"]["SAP.DE"]["eur_price"] == pytest.approx(175.0)


def test_get_returns_cached_after_refresh(client, mock_yfinance):
    client.post("/api/prices/refresh")
    res = client.get("/api/prices")
    assert res.status_code == 200
    body = res.json()
    assert "NVDA" in body["prices"]
    assert "SAP.DE" in body["prices"]
    assert body["fx"]["USD"] == pytest.approx(1.10)


def test_get_empty_when_no_cache(client):
    # Cache wurde nie geschrieben — kein refresh aufgerufen
    res = client.get("/api/prices")
    assert res.status_code == 200
    assert res.json()["prices"] == {}


def test_refresh_with_empty_portfolio_still_fetches_library(client, mock_yfinance):
    """Leeres Portfolio — Library-Stocks werden trotzdem gepreist."""
    storage.write_json(
        "portfolio.json", {"name": "T", "display_currency": "EUR", "batches": []}
    )
    res = client.post("/api/prices/refresh")
    assert res.status_code == 200
    body = res.json()
    # Library hat noch NVDA + SAP.DE → beide kommen zurück
    assert "NVDA" in body["prices"]
    assert "SAP.DE" in body["prices"]


def test_refresh_with_empty_library_returns_empty(client, monkeypatch):
    """Leere Bibliothek → keine Kurse."""
    storage.write_json("stocks.json", {"tree": []})
    res = client.post("/api/prices/refresh")
    assert res.status_code == 200
    assert res.json()["prices"] == {}


def test_skips_ticker_when_yfinance_returns_nothing(client, monkeypatch):
    # Nur SAP zurückgeben — NVDA fehlt
    monkeypatch.setattr(
        pricing,
        "_fetch_prices",
        lambda tickers: {t: 1.0 for t in tickers if t == "SAP.DE"},
    )
    res = client.post("/api/prices/refresh")
    body = res.json()
    assert "SAP.DE" in body["prices"]
    assert "NVDA" not in body["prices"]
