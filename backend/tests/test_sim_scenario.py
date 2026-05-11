from __future__ import annotations

import math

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
            "tree": [{
                "id": "g", "type": "group", "name": "G",
                "children": [
                    {"id": "stk_a", "type": "stock", "ticker": "A", "name": "A",
                     "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                    {"id": "stk_b", "type": "stock", "ticker": "B", "name": "B",
                     "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                ],
            }],
        },
    )
    storage.write_json(
        "portfolio.json",
        {
            "name": "T", "display_currency": "EUR",
            "batches": [
                {"id": "b_ki", "name": "KI", "color": "#ef4444",
                 "holdings": [{"stock_id": "stk_a", "quantity": 10}]},
                {"id": "b_def", "name": "Def", "color": "#22c55e",
                 "holdings": [{"stock_id": "stk_b", "quantity": 5}]},
            ],
        },
    )
    storage.write_json(
        "scenarios.json",
        {
            "scenarios": [
                {"id": "sc_crash", "name": "Crash", "color": "#ef4444",
                 "shocks": {"b_ki": -50.0, "b_def": -20.0}, "created_at": "2026-01-01"},
                {"id": "sc_bull", "name": "Bull", "color": "#22c55e",
                 "shocks": {"b_ki": 80.0, "b_def": 15.0}, "created_at": "2026-01-01"},
            ]
        },
    )

    # Stabile, sehr enge Historie: μ ≈ 0, σ winzig, damit MC-Drift dominiert
    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-01", periods=200, freq="B")
    rA = rng.normal(0.0, 1e-5, size=200)
    rB = rng.normal(0.0, 1e-5, size=200)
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


def test_scenario_no_selected_matches_montecarlo(client):
    """Ohne aktive Szenarien sollte Scenario-Sim ≈ plain MC sein."""
    payload = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42}
    mc = client.post("/api/sim/montecarlo", json=payload).json()
    sc = client.post("/api/sim/scenario", json={**payload, "scenarios": []}).json()
    assert mc["bands"]["50"] == sc["bands"]["50"]


def test_scenario_crash_lowers_median_at_end_of_duration(client):
    """Mit Crash-Szenario sollte der Median am Ende der Rampe deutlich tiefer sein."""
    payload = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 1000, "seed": 42,
        "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60}],
    }
    sc = client.post("/api/sim/scenario", json=payload).json()
    start = sc["stats"]["start_value"]
    median = sc["bands"]["50"]
    # Tag 60 ist ungefähr am Ende der Rampe — wir erwarten signifikanten Drawdown
    assert median[60] < start * 0.85  # mindestens -15 % Median (selbst mit Mix)


def test_scenario_scale_50pct_is_milder(client):
    payload = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 1000, "seed": 42,
        "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 90}],
    }
    full = client.post("/api/sim/scenario", json=payload).json()
    half = client.post("/api/sim/scenario", json={
        **payload, "scenarios": [{"id": "sc_crash", "scale": 0.5, "duration_days": 90}],
    }).json()
    # Bei halber Skala ist der Median am Ende der Rampe weniger tief
    assert full["bands"]["50"][90] < half["bands"]["50"][90]


def test_scenario_unknown_id_silently_ignored(client):
    payload = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42,
        "scenarios": [{"id": "sc_nope", "scale": 1.0, "duration_days": 30}],
    }
    res = client.post("/api/sim/scenario", json=payload)
    assert res.status_code == 200
    assert res.json()["error"] is None


def test_scenario_echo_in_response(client):
    payload = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42,
        "scenarios": [
            {"id": "sc_crash", "scale": 1.0, "duration_days": 60},
            {"id": "sc_bull", "scale": 0.5, "duration_days": 90},
        ],
    }
    body = client.post("/api/sim/scenario", json=payload).json()
    ids = {c["id"] for c in body["scenarios"]}
    assert ids == {"sc_crash", "sc_bull"}


def test_scenario_offset_delays_drawdown(client):
    """Mit offset_days=60 sollte der Median in den ersten 60 Tagen ~unverändert sein
    und erst danach in die Rampe fallen."""
    base = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 1000, "seed": 42,
    }
    no_offset = client.post("/api/sim/scenario", json={
        **base, "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60, "offset_days": 0}],
    }).json()
    with_offset = client.post("/api/sim/scenario", json={
        **base, "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60, "offset_days": 60}],
    }).json()
    # Tag 30: ohne Offset bereits zur Hälfte im Rücksetzer, mit Offset noch unverändert
    assert with_offset["bands"]["50"][30] > no_offset["bands"]["50"][30] * 1.05
    # Tag 120: beide Rampen fertig — die Werte sollten ähnlich sein (gleicher kumulativer Schock,
    # nur zeitversetzt). Wir prüfen nur, dass beide ähnlich tief sind.
    a = no_offset["bands"]["50"][120]
    b = with_offset["bands"]["50"][120]
    # Sehr lockere Toleranz, da MC-Pfade rauschen
    assert abs(a - b) / max(abs(a), abs(b)) < 0.20


def test_scenario_offset_beyond_horizon_no_effect(client):
    """offset_days > horizon → kein Effekt erkennbar."""
    base = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42}
    no_sc = client.post("/api/sim/scenario", json={**base, "scenarios": []}).json()
    far = client.post("/api/sim/scenario", json={
        **base, "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60, "offset_days": 500}],
    }).json()
    # Horizon 1y = 252 Tage, Offset 500 → komplett außerhalb
    assert no_sc["bands"]["50"][251] == pytest.approx(far["bands"]["50"][251], rel=1e-4)


def test_scenario_two_offsetting_partially_cancel(client):
    """Crash + Bull mit gleicher Dauer und Skala sollten sich teilweise auslöschen."""
    payload_only_crash = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 1000, "seed": 42,
        "scenarios": [{"id": "sc_crash", "scale": 1.0, "duration_days": 60}],
    }
    payload_both = {
        **payload_only_crash,
        "scenarios": [
            {"id": "sc_crash", "scale": 1.0, "duration_days": 60},
            {"id": "sc_bull", "scale": 1.0, "duration_days": 60},
        ],
    }
    a = client.post("/api/sim/scenario", json=payload_only_crash).json()
    b = client.post("/api/sim/scenario", json=payload_both).json()
    # b ist Crash(-) + Bull(+); netto je nach Asset, aber im Mix weniger tief als nur Crash
    assert b["bands"]["50"][60] > a["bands"]["50"][60]
