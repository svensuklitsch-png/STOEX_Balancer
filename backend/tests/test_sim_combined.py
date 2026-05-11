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
                    "id": "g", "type": "group", "name": "G",
                    "children": [
                        {"id": "stk_a", "type": "stock", "ticker": "A", "name": "A",
                         "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                        {"id": "stk_b", "type": "stock", "ticker": "B", "name": "B",
                         "currency": "EUR", "asset_class": "stock", "analyst_estimates": []},
                    ],
                }
            ]
        },
    )
    storage.write_json(
        "portfolio.json",
        {
            "name": "T", "display_currency": "EUR",
            "batches": [
                {"id": "b1", "name": "B1", "color": "#000",
                 "holdings": [{"stock_id": "stk_a", "quantity": 10}, {"stock_id": "stk_b", "quantity": 5}]}
            ],
        },
    )

    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-01", periods=100, freq="B")
    rA = rng.normal(0.0005, 0.01, size=100)
    rB = rng.normal(0.0003, 0.012, size=100)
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


def test_combined_no_shocks_matches_montecarlo(client):
    payload = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 300, "seed": 99}
    mc = client.post("/api/sim/montecarlo", json=payload).json()
    cb = client.post("/api/sim/combined", json={**payload, "shocks": {}}).json()
    # Mit denselben Seeds und ohne shocks erwarten wir identische Bänder
    assert mc["bands"]["50"] == cb["bands"]["50"]
    assert mc["stats"]["start_value"] == cb["stats"]["start_value"]


def test_combined_shock_reduces_start_value(client):
    payload = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 300, "seed": 99}
    mc = client.post("/api/sim/montecarlo", json=payload).json()
    cb_minus50 = client.post(
        "/api/sim/combined",
        json={**payload, "shocks": {"stk_a": -50.0}},  # 50% Schock auf A
    ).json()
    # Start war qty_A * price_A_end + qty_B * price_B_end
    # Mit -50% auf A erwarten wir: start - 0.5 * (qty_A * price_A_end)
    # Wir prüfen nur grob: Combined-Start < MC-Start
    assert cb_minus50["stats"]["start_value"] < mc["stats"]["start_value"]
    # Median-Ende sollte ebenfalls niedriger sein
    assert cb_minus50["stats"]["median_end"] < mc["stats"]["median_end"]


def test_combined_returns_shocks_in_response(client):
    payload = {
        "selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 200, "seed": 1,
        "shocks": {"stk_a": -20.0, "stk_b": 10.0},
    }
    res = client.post("/api/sim/combined", json=payload).json()
    assert res["shocks"] == {"stk_a": -20.0, "stk_b": 10.0}


def test_combined_minus_100_clamps_not_crashes(client):
    # -100 würde V0=0 -> log(0)=-inf; unser Code clampt auf 1e-6
    res = client.post(
        "/api/sim/combined",
        json={"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 200, "seed": 1,
              "shocks": {"stk_a": -100.0, "stk_b": -100.0}},
    ).json()
    assert res["error"] is None
    # Start nahe 0 (~1e-6 * qty_summe)
    assert res["stats"]["start_value"] < 1.0
