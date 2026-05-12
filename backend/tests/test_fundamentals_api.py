from __future__ import annotations

import json
import math

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core import fundamentals as funda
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
                {"id": "stk_a", "type": "stock", "ticker": "AAA", "name": "A",
                 "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                {"id": "stk_b", "type": "stock", "ticker": "BBB", "name": "B",
                 "currency": "USD", "asset_class": "stock", "analyst_estimates": []},
            ]}
        ]},
    )
    storage.write_json(
        "portfolio.json",
        {"name": "T", "display_currency": "EUR",
         "batches": [{"id": "b1", "name": "B1", "color": "#000",
                      "holdings": [{"stock_id": "stk_a", "quantity": 10}]}]},
    )
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_get_cached_returns_empty_when_no_db(client):
    res = client.get("/api/fundamentals")
    assert res.status_code == 200
    assert res.json() == {"fundamentals": {}}


def test_refresh_portfolio_writes_cache(client, monkeypatch):
    """Mock _fetch_one — refresh schreibt in den Cache und GET liefert sie zurück."""
    captured: list[str] = []

    def fake_fetch(ticker: str):
        captured.append(ticker)
        return {
            "kgv_trailing": 20.5, "kgv_forward": 18.0, "kbv": 5.1, "kuv": 7.3,
            "roe": 0.22, "net_margin": 0.18,
            "revenue_growth": 0.12, "earnings_growth": 0.15,
            "dividend_yield": 0.015, "payout_ratio": 0.30,
            "market_cap": 2_500_000_000_000.0,
            "recommendation_mean": 1.8, "target_mean_price": 250.0, "num_analysts": 32,
        }

    monkeypatch.setattr(funda, "_fetch_one", fake_fetch)

    res = client.post("/api/fundamentals/refresh")
    assert res.status_code == 200
    body = res.json()
    assert "AAA" in captured                          # nur Portfolio-Ticker, nicht BBB
    assert body["refreshed_count"] == 1
    assert "AAA" in body["fundamentals"]
    assert body["fundamentals"]["AAA"]["data"]["kgv_trailing"] == 20.5

    # GET ohne refresh liefert denselben Stand
    res2 = client.get("/api/fundamentals")
    assert res2.json()["fundamentals"]["AAA"]["data"]["roe"] == 0.22


def test_refresh_single_stock(client, monkeypatch):
    def fake_fetch(ticker: str):
        return {k: 1.0 for k in funda.OUR_KEYS}

    monkeypatch.setattr(funda, "_fetch_one", fake_fetch)
    res = client.post("/api/fundamentals/refresh/stk_b")           # stk_b ist nicht im Portfolio
    assert res.status_code == 200
    assert res.json()["ticker"] == "BBB"


def test_refresh_single_unknown_id(client):
    res = client.post("/api/fundamentals/refresh/stk_unknown")
    assert res.status_code == 404


def test_refresh_single_no_data(client, monkeypatch):
    """yfinance liefert None für einen Ticker → 502 statt stiller Erfolg."""
    monkeypatch.setattr(funda, "_fetch_one", lambda t: None)
    res = client.post("/api/fundamentals/refresh/stk_a")
    assert res.status_code == 502


def test_field_mapping_drops_nan_inf_and_strings():
    info = {
        "trailingPE": 20.5,
        "forwardPE": math.nan,         # NaN → None
        "priceToBook": float("inf"),   # Inf → None
        "kuv":  "n/a",                 # unmapped, irrelevant
        "returnOnEquity": "0.22",      # String → None (wir wollen nur Zahlen)
        "marketCap": 1_000_000_000,
    }
    out = funda._map_info(info)
    assert out["kgv_trailing"] == 20.5
    assert out["kgv_forward"] is None
    assert out["kbv"] is None
    assert out["roe"] is None
    assert out["market_cap"] == 1_000_000_000.0
    # alle anderen sollten None sein
    assert out["dividend_yield"] is None


def test_cache_roundtrip_serializes_via_json(tmp_path, monkeypatch):
    """Cache speichert via JSON-Blob — Roundtrip muss exakt sein."""
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    f = funda.Fundamentals(
        ticker="X",
        ts="2026-05-12T10:00:00Z",
        data={k: (i * 0.5 if i % 2 else None) for i, k in enumerate(funda.OUR_KEYS)},
    )
    funda._write_cache([f])
    cached = funda.latest_cached()
    assert "X" in cached
    assert cached["X"].ts == "2026-05-12T10:00:00Z"
    assert cached["X"].data == f.data
