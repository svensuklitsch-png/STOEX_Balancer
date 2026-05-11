"""Tests fuer den erweiterten Combined-Endpoint:
- analyst_weight blendet μ
- scenarios werden zusätzlich angewendet
- Kombination aus shocks + scenarios + analysts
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
                 # ein Analystwert: 30 % p.a.
                 "analyst_estimates": [{"id": "est_1", "date": "2026-01-01",
                                         "growth_pct": 30.0, "source": "Test"}]},
                {"id": "stk_b", "type": "stock", "ticker": "B", "name": "B",
                 "currency": "EUR", "asset_class": "stock",
                 # zwei Analystwerte: 10 % und 20 % → avg 15 %
                 "analyst_estimates": [
                     {"id": "est_2", "date": "2026-01-01", "growth_pct": 10.0, "source": "X"},
                     {"id": "est_3", "date": "2026-01-01", "growth_pct": 20.0, "source": "Y"},
                 ]},
                {"id": "stk_c", "type": "stock", "ticker": "C", "name": "C",
                 "currency": "EUR", "asset_class": "stock",
                 "analyst_estimates": []},  # kein Analyst → bleibt historisch
            ]}]},
    )
    storage.write_json(
        "portfolio.json",
        {"name": "T", "display_currency": "EUR",
         "batches": [{"id": "b_main", "name": "Main", "color": "#000",
                      "holdings": [
                          {"stock_id": "stk_a", "quantity": 10},
                          {"stock_id": "stk_b", "quantity": 5},
                          {"stock_id": "stk_c", "quantity": 3},
                      ]}]},
    )
    storage.write_json(
        "scenarios.json",
        {"scenarios": [
            {"id": "sc_crash", "name": "Crash", "color": "#ef4444",
             "shocks": {"b_main": -30.0}, "created_at": "2026-01-01"},
        ]},
    )

    # Sehr stabile Historie: μ ≈ 0
    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-01", periods=150, freq="B")
    cols = {}
    for ticker, base in [("A", 100), ("B", 200), ("C", 150)]:
        r = rng.normal(0.0, 1e-5, size=150)
        cols[ticker] = pd.Series(base * np.exp(np.cumsum(r)), index=dates)

    def fake(tickers, window_years):
        return pd.DataFrame({k: v for k, v in cols.items() if k in tickers})

    monkeypatch.setattr(historical, "_fetch_history", fake)
    yield


@pytest.fixture()
def client():
    return TestClient(app)


def test_combined_analyst_weight_0_same_as_no_analyst(client):
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42}
    pure = client.post("/api/sim/combined", json={**base, "analyst_weight": 0.0}).json()
    nothing = client.post("/api/sim/combined", json=base).json()
    assert pure["bands"]["50"] == nothing["bands"]["50"]


def test_combined_analyst_weight_1_lifts_median(client):
    """Mit weight=1 nimmt μ den Analyst-Wert (30%, 15% p.a.) — Median nach 1 Jahr deutlich höher."""
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 1000, "seed": 42}
    weight_0 = client.post("/api/sim/combined", json={**base, "analyst_weight": 0.0}).json()
    weight_1 = client.post("/api/sim/combined", json={**base, "analyst_weight": 1.0}).json()
    # Bei μ ≈ 0 historisch und 15-30% jährlich Analyst sollte der Median bei voller Gewichtung
    # markant höher sein
    start = weight_1["stats"]["start_value"]
    assert weight_1["stats"]["median_end"] > start * 1.10  # mindestens 10 % höher
    assert weight_1["stats"]["median_end"] > weight_0["stats"]["median_end"]


def test_combined_analyst_used_returned_in_response(client):
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 200, "seed": 1,
            "analyst_weight": 0.5}
    res = client.post("/api/sim/combined", json=base).json()
    assert res["analyst_weight"] == 0.5
    # stk_a (30%) und stk_b (15%) tauchen auf, stk_c (keine Schätzung) nicht
    used = res["analyst_growth_used"]
    assert used["stk_a"] == pytest.approx(30.0)
    assert used["stk_b"] == pytest.approx(15.0)
    assert "stk_c" not in used


def test_combined_scenarios_in_request_apply_drift(client):
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 800, "seed": 42}
    no_sc = client.post("/api/sim/combined", json=base).json()
    with_sc = client.post("/api/sim/combined", json={
        **base, "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60, "offset_days": 0}],
    }).json()
    # Mit Crash-Szenario sollte median@60 deutlich tiefer sein als ohne
    assert with_sc["bands"]["50"][60] < no_sc["bands"]["50"][60] * 0.85


def test_combined_all_three_inputs_compose(client):
    """Initial-Schock + Szenario + Analyst gleichzeitig."""
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42}
    res = client.post("/api/sim/combined", json={
        **base,
        "shocks": {"stk_a": -25.0},
        "scenarios": [{"id": "sc_crash", "scale": 0.5, "duration_days": 90, "offset_days": 0}],
        "analyst_weight": 0.5,
    }).json()
    assert res["error"] is None
    assert res["shocks"] == {"stk_a": -25.0}
    assert len(res["scenarios"]) == 1
    assert res["analyst_weight"] == 0.5
    # Start ist nach Initial-Schock auf stk_a reduziert (= -25 % auf NVDA-Position)
    # Vor Schock: 10*100 + 5*200 + 3*150 = 1000 + 1000 + 450 = 2450
    # Nach -25% auf stk_a: 750 + 1000 + 450 = 2200
    assert res["stats"]["start_value"] == pytest.approx(2200.0, rel=0.01)


def test_combined_analyst_only_no_shocks_no_scenarios(client):
    """Reiner Analyst-Boost: leeres shocks, leere scenarios."""
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42}
    res = client.post("/api/sim/combined", json={
        **base, "shocks": {}, "scenarios": [], "analyst_weight": 1.0,
    }).json()
    # Start unverändert (keine Shocks) — Toleranz für Mikro-Rauschen im Test-History-Fake
    assert res["stats"]["start_value"] == pytest.approx(2450.0, rel=0.01)
    # Median deutlich höher als Start (Analyst-Drift positive)
    assert res["stats"]["median_end"] > res["stats"]["start_value"] * 1.10
