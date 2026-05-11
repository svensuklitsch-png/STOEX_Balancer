from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.core import storage
from backend.sim import historical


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
    storage.write_json(
        "portfolio.json",
        {
            "name": "T",
            "display_currency": "EUR",
            "batches": [
                {
                    "id": "b1",
                    "name": "B1",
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


def _fake_history(monkeypatch, frames: dict):
    """frames: ticker -> list[(date, price)]"""

    def fake(tickers, window_years):
        idx = None
        cols = {}
        for t in tickers:
            if t not in frames:
                continue
            ds, ps = zip(*frames[t])
            s = pd.Series(ps, index=pd.to_datetime(ds))
            cols[t] = s
            idx = s.index if idx is None else idx.union(s.index)
        if not cols:
            return pd.DataFrame()
        return pd.DataFrame(cols, index=idx)

    monkeypatch.setattr(historical, "_fetch_history", fake)


@pytest.fixture()
def client():
    return TestClient(app)


def test_historical_basic_returns_series(client, monkeypatch):
    # 4 Handelstage, FX konstant 1.10, Preise steigend
    _fake_history(
        monkeypatch,
        {
            "NVDA": [("2026-01-02", 100.0), ("2026-01-03", 105.0), ("2026-01-06", 110.0), ("2026-01-07", 110.0)],
            "SAP.DE": [("2026-01-02", 100.0), ("2026-01-03", 102.0), ("2026-01-06", 104.0), ("2026-01-07", 106.0)],
            "EURUSD=X": [("2026-01-02", 1.10), ("2026-01-03", 1.10), ("2026-01-06", 1.10), ("2026-01-07", 1.10)],
        },
    )
    res = client.post("/api/sim/historical", json={"selection": {"scope": "portfolio"}, "window_years": 1})
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body["dates"]) == 4
    # Tag 1: 10 * 100 / 1.10 + 5 * 100 = 909.0909... + 500 = 1409.09
    assert body["values_eur"][0] == pytest.approx(10 * 100 / 1.10 + 5 * 100, rel=1e-6)
    assert "NVDA" in body["tickers_used"]
    assert "SAP.DE" in body["tickers_used"]
    assert body["missing_tickers"] == []


def test_historical_with_batches_filter(client, monkeypatch):
    _fake_history(
        monkeypatch,
        {
            "NVDA": [("2026-01-02", 100.0)],
            "SAP.DE": [("2026-01-02", 100.0)],
            "EURUSD=X": [("2026-01-02", 1.10)],
        },
    )
    # nicht-existenter Batch -> keine Holdings -> leere Serie
    res = client.post(
        "/api/sim/historical",
        json={"selection": {"scope": "batches", "ids": ["b_nope"]}, "window_years": 1},
    )
    body = res.json()
    assert body["dates"] == []


def test_historical_with_stocks_filter(client, monkeypatch):
    _fake_history(
        monkeypatch,
        {
            "SAP.DE": [("2026-01-02", 100.0), ("2026-01-03", 110.0)],
        },
    )
    res = client.post(
        "/api/sim/historical",
        json={"selection": {"scope": "stocks", "ids": ["stk_sap"]}, "window_years": 1},
    )
    body = res.json()
    # nur SAP, qty 5 -> 500, 550
    assert body["values_eur"] == pytest.approx([500.0, 550.0])
    assert body["tickers_used"] == ["SAP.DE"]
    # NVDA wurde nicht angefordert -> nicht in missing
    assert "NVDA" not in body["missing_tickers"]


def test_metrics_total_return(client, monkeypatch):
    # Konstantes Wachstum 100 -> 200 in 1 Tag
    _fake_history(
        monkeypatch,
        {
            "SAP.DE": [("2026-01-02", 100.0), ("2026-01-03", 200.0)],
        },
    )
    res = client.post(
        "/api/sim/historical",
        json={"selection": {"scope": "stocks", "ids": ["stk_sap"]}, "window_years": 1},
    )
    m = res.json()["metrics"]
    assert m["start_value"] == pytest.approx(500.0)
    assert m["end_value"] == pytest.approx(1000.0)
    assert m["total_return_pct"] == pytest.approx(100.0)


def test_metrics_max_drawdown(client, monkeypatch):
    _fake_history(
        monkeypatch,
        {
            "SAP.DE": [
                ("2026-01-02", 100.0),
                ("2026-01-03", 120.0),
                ("2026-01-06", 90.0),
                ("2026-01-07", 100.0),
            ],
        },
    )
    res = client.post(
        "/api/sim/historical",
        json={"selection": {"scope": "stocks", "ids": ["stk_sap"]}, "window_years": 1},
    )
    m = res.json()["metrics"]
    # Peak war 120 (Tag 2), tief 90 (Tag 3) -> -25%
    assert m["max_drawdown_pct"] == pytest.approx(-25.0, abs=0.01)


def test_historical_no_holdings_empty_response(client, monkeypatch):
    storage.write_json(
        "portfolio.json", {"name": "T", "display_currency": "EUR", "batches": []}
    )
    res = client.post("/api/sim/historical", json={"selection": {"scope": "portfolio"}})
    assert res.status_code == 200
    assert res.json()["dates"] == []
