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
                            "id": "stk_a",
                            "type": "stock",
                            "ticker": "A",
                            "name": "Asset A",
                            "currency": "EUR",
                            "asset_class": "stock",
                            "analyst_estimates": [],
                        },
                        {
                            "id": "stk_b",
                            "type": "stock",
                            "ticker": "B",
                            "name": "Asset B",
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
                        {"stock_id": "stk_a", "quantity": 10},
                        {"stock_id": "stk_b", "quantity": 5},
                    ],
                }
            ],
        },
    )
    yield


def _fake_constant_returns(monkeypatch):
    """100 Tage Historie mit μ=0, σ klein > 0 — Quantile sollten geordnet bleiben."""
    rng = np.random.default_rng(0)
    dates = pd.date_range("2025-01-01", periods=100, freq="B")
    # log-Returns ~ N(0, 0.01); kumulieren zu Preisen
    rA = rng.normal(0.0005, 0.01, size=100)
    rB = rng.normal(0.0003, 0.012, size=100)
    pA = 100 * np.exp(np.cumsum(rA))
    pB = 200 * np.exp(np.cumsum(rB))

    def fake(tickers, window_years):
        cols = {}
        if "A" in tickers:
            cols["A"] = pd.Series(pA, index=dates)
        if "B" in tickers:
            cols["B"] = pd.Series(pB, index=dates)
        if not cols:
            return pd.DataFrame()
        return pd.DataFrame(cols)

    monkeypatch.setattr(historical, "_fetch_history", fake)


@pytest.fixture()
def client():
    return TestClient(app)


def test_mc_returns_bands_in_order(client, monkeypatch):
    _fake_constant_returns(monkeypatch)
    res = client.post(
        "/api/sim/montecarlo",
        json={"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 500, "seed": 42},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["error"] is None
    assert len(body["dates"]) == 1 + 252  # heute + 1y forward
    for p in ["5", "25", "50", "75", "95"]:
        assert p in body["bands"]
        assert len(body["bands"][p]) == len(body["dates"])
    # An jedem Tag: P5 ≤ P25 ≤ P50 ≤ P75 ≤ P95
    for i in range(len(body["dates"])):
        p5, p25, p50, p75, p95 = (body["bands"][k][i] for k in ("5", "25", "50", "75", "95"))
        assert p5 <= p25 <= p50 <= p75 <= p95


def test_mc_start_value_consistent(client, monkeypatch):
    _fake_constant_returns(monkeypatch)
    res = client.post(
        "/api/sim/montecarlo",
        json={"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 200, "seed": 7},
    )
    body = res.json()
    # Tag 0 ist heutiger Startwert — alle Bänder identisch
    today = {k: body["bands"][k][0] for k in ("5", "25", "50", "75", "95")}
    assert max(today.values()) - min(today.values()) < 1e-3
    assert body["stats"]["start_value"] == pytest.approx(today["50"])


def test_mc_seed_is_deterministic(client, monkeypatch):
    _fake_constant_returns(monkeypatch)
    payload = {"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 300, "seed": 123}
    a = client.post("/api/sim/montecarlo", json=payload).json()
    b = client.post("/api/sim/montecarlo", json=payload).json()
    assert a["bands"]["50"] == b["bands"]["50"]
    assert a["stats"]["median_end"] == b["stats"]["median_end"]


def test_mc_empty_holdings_returns_error(client, monkeypatch):
    storage.write_json("portfolio.json", {"name": "T", "display_currency": "EUR", "batches": []})
    res = client.post(
        "/api/sim/montecarlo",
        json={"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 100, "seed": 1},
    )
    body = res.json()
    assert body["dates"] == []
    assert body["error"] is not None


def test_mc_rejects_too_large_request(client, monkeypatch):
    _fake_constant_returns(monkeypatch)
    res = client.post(
        "/api/sim/montecarlo",
        # 10000 paths × 5*252 = 12.6M cells × 2 assets = 25M (unter Limit)
        # → mit großem Horizont über Limit erzwingen:
        json={"selection": {"scope": "portfolio"}, "horizon_years": 20, "n_paths": 20000, "seed": 1},
    )
    body = res.json()
    # erwartet: error gesetzt
    assert body["error"] is not None


def test_mc_sample_paths_count(client, monkeypatch):
    _fake_constant_returns(monkeypatch)
    res = client.post(
        "/api/sim/montecarlo",
        json={"selection": {"scope": "portfolio"}, "horizon_years": 1, "n_paths": 200, "seed": 1},
    )
    body = res.json()
    assert len(body["sample_paths"]) == 8
    assert all(len(p) == len(body["dates"]) for p in body["sample_paths"])
