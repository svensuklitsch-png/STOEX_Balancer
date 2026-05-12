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


def _full_data(**overrides):
    """Helper: ein vollständiges Field-Dict mit None-Defaults, das overrides erlaubt."""
    base = {k: None for k in funda.OUR_KEYS}
    base.update(overrides)
    return base


def test_refresh_portfolio_writes_cache(client, monkeypatch):
    """Mock _fetch_one — refresh schreibt in den Cache und GET liefert sie zurück."""
    captured: list[str] = []

    def fake_fetch(ticker: str):
        captured.append(ticker)
        return _full_data(
            kgv_trailing=20.5, kgv_forward=18.0, kbv=5.1, kuv=7.3,
            roe=0.22, net_margin=0.18,
            revenue_growth=0.12, earnings_growth=0.15,
            dividend_yield=0.015, payout_ratio=0.30,
            market_cap=2_500_000_000_000.0,
            recommendation_mean=1.8, target_mean_price=250.0, num_analysts=32,
        )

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
        # Numerische Felder = 1.0, Strings = None (würden sonst floaten)
        out = {k: 1.0 for k in funda.OUR_NUMERIC_KEYS}
        out.update({k: None for k in funda.OUR_STRING_KEYS})
        return out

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


def test_field_mapping_extended_fields():
    """Phase 7b: neue Felder (Operating-Margin, beta, Sector etc.) werden erfasst."""
    info = {
        "enterpriseToEbitda": 14.2,
        "pegRatio": 1.8,
        "returnOnAssets": 0.11,
        "operatingMargins": 0.25,
        "grossMargins": 0.42,
        "debtToEquity": 88.5,
        "beta": 1.15,
        "currentRatio": 1.4,
        "fiftyTwoWeekLow": 80.0,
        "fiftyTwoWeekHigh": 220.0,
        "52WeekChange": 0.18,
        "currentPrice": 165.0,
        "sector": "Technology",
        "industry": "Semiconductors",
        "country": "United States",
    }
    out = funda._map_info(info)
    assert out["ev_ebitda"] == 14.2
    assert out["peg"] == 1.8
    assert out["roa"] == 0.11
    assert out["operating_margin"] == 0.25
    assert out["gross_margin"] == 0.42
    assert out["debt_to_equity"] == 88.5
    assert out["beta_yahoo"] == 1.15
    assert out["current_ratio"] == 1.4
    assert out["fifty_two_week_low"] == 80.0
    assert out["fifty_two_week_high"] == 220.0
    assert out["fifty_two_week_change"] == 0.18
    assert out["current_price"] == 165.0
    assert out["sector"] == "Technology"
    assert out["industry"] == "Semiconductors"
    assert out["country"] == "United States"


def test_dividend_yield_normalized_when_yahoo_returns_percent():
    """Yahoo liefert dividendYield manchmal als Prozent (1.5) statt Decimal (0.015).
    Heuristik: Werte > 0.5 sind sicher Prozent → /100."""
    decimal_in = {"dividendYield": 0.015}
    percent_in = {"dividendYield": 1.5}
    assert funda._map_info(decimal_in)["dividend_yield"] == pytest.approx(0.015)
    assert funda._map_info(percent_in)["dividend_yield"] == pytest.approx(0.015)


def test_yahoo_estimate_written_on_refresh(client, monkeypatch):
    """Nach /refresh wird pro Stock ein Yahoo-Estimate in stocks.json gesetzt."""
    from backend.core import pricing

    # Mock fundamentals fetch
    monkeypatch.setattr(funda, "_fetch_one", lambda t: _full_data(target_mean_price=120.0))

    # Mock pricing.latest_cached: AAA hat Kurs 100 → implied growth +20 %
    from backend.core.pricing import Quote
    monkeypatch.setattr(
        pricing, "latest_cached",
        lambda: {"AAA": Quote(ticker="AAA", price=100.0, currency="EUR",
                              eur_price=100.0, ts="2026-05-12T10:00:00Z")},
    )

    res = client.post("/api/fundamentals/refresh")
    assert res.status_code == 200
    assert res.json()["yahoo_estimates_count"] == 1

    doc = storage.read_json("stocks.json", default=None)
    stock_a = next(s for n in doc["tree"] for s in n.get("children", []) if s["id"] == "stk_a")
    yahoo_ests = [e for e in stock_a.get("analyst_estimates", []) if "Yahoo" in e["source"]]
    assert len(yahoo_ests) == 1
    assert yahoo_ests[0]["growth_pct"] == 20.0
    assert yahoo_ests[0]["id"] == "est_yahoo_stk_a"


def test_yahoo_estimate_overwritten_on_re_refresh(client, monkeypatch):
    """Zweiter Refresh aktualisiert den Eintrag statt zu duplizieren."""
    from backend.core import pricing
    from backend.core.pricing import Quote

    monkeypatch.setattr(funda, "_fetch_one", lambda t: _full_data(target_mean_price=120.0))
    monkeypatch.setattr(
        pricing, "latest_cached",
        lambda: {"AAA": Quote(ticker="AAA", price=100.0, currency="EUR",
                              eur_price=100.0, ts="2026-05-12T10:00:00Z")},
    )

    client.post("/api/fundamentals/refresh")
    # Andere Mock-Daten: Target jetzt 110 → +10 %
    monkeypatch.setattr(funda, "_fetch_one", lambda t: _full_data(target_mean_price=110.0))
    client.post("/api/fundamentals/refresh")

    doc = storage.read_json("stocks.json", default=None)
    stock_a = next(s for n in doc["tree"] for s in n.get("children", []) if s["id"] == "stk_a")
    yahoo_ests = [e for e in stock_a.get("analyst_estimates", []) if "Yahoo" in e["source"]]
    assert len(yahoo_ests) == 1                      # nicht dupliziert
    assert yahoo_ests[0]["growth_pct"] == 10.0


def test_yahoo_estimate_skipped_without_price(client, monkeypatch):
    """Ohne current price wird kein Yahoo-Estimate erzeugt."""
    from backend.core import pricing

    monkeypatch.setattr(funda, "_fetch_one", lambda t: _full_data(target_mean_price=120.0))
    monkeypatch.setattr(pricing, "latest_cached", lambda: {})

    res = client.post("/api/fundamentals/refresh")
    assert res.json()["yahoo_estimates_count"] == 0


def test_yahoo_estimate_skipped_for_absurd_target(client, monkeypatch):
    """Target → Implied Growth 5000 % wird ignoriert."""
    from backend.core import pricing
    from backend.core.pricing import Quote

    monkeypatch.setattr(funda, "_fetch_one", lambda t: _full_data(target_mean_price=10000.0))
    monkeypatch.setattr(
        pricing, "latest_cached",
        lambda: {"AAA": Quote(ticker="AAA", price=100.0, currency="EUR",
                              eur_price=100.0, ts="2026-05-12T10:00:00Z")},
    )
    res = client.post("/api/fundamentals/refresh")
    assert res.json()["yahoo_estimates_count"] == 0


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
