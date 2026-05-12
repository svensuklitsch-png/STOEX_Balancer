"""Tests für die wählbaren Sim-Modelle (Phase 6e.1 — Skeleton).

Sicherstellt:
- Defaults (ModelChoice()) liefern bit-identische Ergebnisse zur Legacy-Pfad
- analyst_weight (Legacy) und ModelChoice(drift='analyst_blend', ...) liefern dasselbe
- Modi aus späteren Phasen liefern klare error-Strings
- drift='zero' wirkt (Median bleibt nahe Startwert)
"""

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
        {"tree": [
            {"id": "g", "type": "group", "name": "G", "children": [
                {"id": "stk_a", "type": "stock", "ticker": "A", "name": "A",
                 "currency": "EUR", "asset_class": "stock",
                 "analyst_estimates": [
                     {"id": "e1", "date": "2026-04-01", "growth_pct": 20.0, "source": "X"},
                 ]},
                {"id": "stk_b", "type": "stock", "ticker": "B", "name": "B",
                 "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
            ]}
        ]},
    )
    storage.write_json(
        "portfolio.json",
        {"name": "T", "display_currency": "EUR",
         "batches": [{"id": "b1", "name": "B1", "color": "#000",
                      "holdings": [{"stock_id": "stk_a", "quantity": 10},
                                   {"stock_id": "stk_b", "quantity": 5}]}]},
    )

    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-01", periods=200, freq="B")
    rA = rng.normal(0.0006, 0.012, size=200)
    rB = rng.normal(0.0004, 0.010, size=200)
    pA = 100 * np.exp(np.cumsum(rA))
    pB = 200 * np.exp(np.cumsum(rB))

    def fake(tickers, window_years):
        cols = {}
        if "A" in tickers: cols["A"] = pd.Series(pA, index=dates)
        if "B" in tickers: cols["B"] = pd.Series(pB, index=dates)
        return pd.DataFrame(cols) if cols else pd.DataFrame()

    monkeypatch.setattr(historical, "_fetch_history", fake)
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def _mc(client, **overrides) -> dict:
    body = {"selection": {"scope": "portfolio"}, "horizon_years": 1,
            "n_paths": 300, "seed": 42}
    body.update(overrides)
    return client.post("/api/sim/montecarlo", json=body).json()


def test_default_models_matches_no_models(client):
    """models=None und models=DEFAULT liefern identische Bänder (gleicher seed)."""
    legacy = _mc(client)
    explicit = _mc(client, models={
        "drift": "historical", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert legacy["error"] is None
    assert explicit["error"] is None
    assert legacy["bands"]["50"] == explicit["bands"]["50"]
    assert legacy["bands"]["5"] == explicit["bands"]["5"]


def test_legacy_analyst_weight_matches_modelchoice(client):
    """analyst_weight (Combined) und ModelChoice(drift=analyst_blend, ...) — gleicher seed → identisch."""
    payload = {"selection": {"scope": "portfolio"}, "horizon_years": 1,
               "n_paths": 300, "seed": 7, "shocks": {}}
    legacy = client.post("/api/sim/combined",
                          json={**payload, "analyst_weight": 0.5}).json()
    explicit = client.post("/api/sim/combined", json={**payload, "models": {
        "drift": "analyst_blend", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    }}).json()
    assert legacy["error"] is None and explicit["error"] is None
    assert legacy["bands"]["50"] == explicit["bands"]["50"]


def test_drift_zero_flattens_median(client):
    """drift=zero → der Median sollte deutlich näher am Startwert bleiben als historical."""
    base = _mc(client)
    flat = _mc(client, models={
        "drift": "zero", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert base["error"] is None and flat["error"] is None
    start = flat["stats"]["start_value"]
    # historischer Median driftet positiv weg; zero-Median bleibt näher am Start
    drift_hist = abs(base["stats"]["median_end"] - start)
    drift_zero = abs(flat["stats"]["median_end"] - start)
    assert drift_zero < drift_hist


def test_unimplemented_capm_returns_error(client):
    res = _mc(client, models={
        "drift": "capm", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is not None
    assert "6e.2" in res["error"]


def test_unimplemented_student_t_returns_error(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "student_t", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is not None
    assert "6e.3" in res["error"]


def test_unimplemented_ewma_returns_error(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "normal", "volatility": "ewma",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is not None
    assert "6e.4" in res["error"]
