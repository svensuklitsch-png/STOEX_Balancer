from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core import market


@pytest.fixture(autouse=True)
def clean_cache():
    market.clear_cache()
    yield
    market.clear_cache()


@pytest.fixture()
def client():
    return TestClient(app)


def _patch_fetchers(monkeypatch, *, fng=None, cfng=None, vix=None, idx=None, fail=None):
    """fail=set of keys whose fetcher should raise."""
    fail = fail or set()

    def make(name, payload):
        def fn():
            if name in fail:
                raise RuntimeError(f"{name} simulated fail")
            return payload
        return fn

    monkeypatch.setattr(market, "fetch_cnn_fng", make("cnn_fng", fng or {"value": 50.0, "rating": "Neutral", "ts": "2026-05-15T00:00:00Z", "previous_close": 45.0}))
    monkeypatch.setattr(market, "fetch_crypto_fng", make("crypto_fng", cfng or {"value": 60.0, "rating": "Greed", "ts": "2026-05-15T00:00:00Z"}))
    monkeypatch.setattr(market, "fetch_vix", make("vix", vix or {"value": 14.2, "change_pct": -3.1, "ts": "2026-05-15T00:00:00Z"}))
    monkeypatch.setattr(market, "fetch_indizes", make("indizes", idx or {
        "dax":   {"label": "DAX", "ticker": "^GDAXI", "value": 18500.0, "change_pct": 0.4, "ts": "2026-05-15"},
        "sp500": {"label": "S&P 500", "ticker": "^GSPC", "value": 5500.0, "change_pct": 0.2, "ts": "2026-05-15"},
        "ndx":   {"label": "Nasdaq 100", "ticker": "^NDX", "value": 19000.0, "change_pct": -0.1, "ts": "2026-05-15"},
    }))


def test_get_indicators_shape(client, monkeypatch):
    _patch_fetchers(monkeypatch)
    res = client.get("/api/market/indicators")
    assert res.status_code == 200
    data = res.json()
    assert set(data.keys()) >= {"cnn_fng", "crypto_fng", "vix", "indizes", "as_of"}
    assert data["cnn_fng"]["value"] == 50.0
    assert data["cnn_fng"]["rating"] == "Neutral"
    assert data["crypto_fng"]["value"] == 60.0
    assert data["vix"]["value"] == 14.2
    assert data["indizes"]["dax"]["label"] == "DAX"
    assert data["indizes"]["sp500"]["value"] == 5500.0


def test_cache_hits(client, monkeypatch):
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        return {"value": 42.0, "rating": "x", "ts": "t", "previous_close": None}

    monkeypatch.setattr(market, "fetch_cnn_fng", fn)
    monkeypatch.setattr(market, "fetch_crypto_fng", lambda: {"value": 0, "rating": None, "ts": None})
    monkeypatch.setattr(market, "fetch_vix", lambda: {"value": 0, "change_pct": 0, "ts": None})
    monkeypatch.setattr(market, "fetch_indizes", lambda: {})

    client.get("/api/market/indicators")
    client.get("/api/market/indicators")
    client.get("/api/market/indicators")
    assert calls["n"] == 1, "cache should have served the last two"


def test_force_refresh_bypasses_cache(client, monkeypatch):
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        return {"value": 42.0, "rating": "x", "ts": "t", "previous_close": None}

    monkeypatch.setattr(market, "fetch_cnn_fng", fn)
    monkeypatch.setattr(market, "fetch_crypto_fng", lambda: {"value": 0, "rating": None, "ts": None})
    monkeypatch.setattr(market, "fetch_vix", lambda: {"value": 0, "change_pct": 0, "ts": None})
    monkeypatch.setattr(market, "fetch_indizes", lambda: {})

    client.get("/api/market/indicators")
    client.get("/api/market/indicators?force_refresh=true")
    assert calls["n"] == 2


def test_stale_fallback_on_error(client, monkeypatch):
    """Wenn fetcher beim zweiten Aufruf fehlschlägt, bekomme ich den alten Wert mit stale=True."""
    state = {"fail": False}

    def fn():
        if state["fail"]:
            raise RuntimeError("boom")
        return {"value": 33.0, "rating": "Fear", "ts": "t1", "previous_close": None}

    monkeypatch.setattr(market, "fetch_cnn_fng", fn)
    monkeypatch.setattr(market, "fetch_crypto_fng", lambda: {"value": 0, "rating": None, "ts": None})
    monkeypatch.setattr(market, "fetch_vix", lambda: {"value": 0, "change_pct": 0, "ts": None})
    monkeypatch.setattr(market, "fetch_indizes", lambda: {})

    client.get("/api/market/indicators")
    state["fail"] = True
    res = client.get("/api/market/indicators?force_refresh=true")
    assert res.status_code == 200
    fng = res.json()["cnn_fng"]
    assert fng["value"] == 33.0
    assert fng.get("stale") is True
    assert "boom" in fng.get("error", "")


def test_initial_error_returns_none(client, monkeypatch):
    def fn():
        raise RuntimeError("nope")

    monkeypatch.setattr(market, "fetch_cnn_fng", fn)
    monkeypatch.setattr(market, "fetch_crypto_fng", lambda: {"value": 0, "rating": None, "ts": None})
    monkeypatch.setattr(market, "fetch_vix", lambda: {"value": 0, "change_pct": 0, "ts": None})
    monkeypatch.setattr(market, "fetch_indizes", lambda: {})

    res = client.get("/api/market/indicators")
    assert res.status_code == 200
    fng = res.json()["cnn_fng"]
    assert fng["value"] is None
    assert "nope" in fng.get("error", "")
