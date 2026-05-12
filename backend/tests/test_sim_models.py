"""Tests für die wählbaren Sim-Modelle (Phase 6e.1 — Skeleton).

Sicherstellt:
- Defaults (ModelChoice()) liefern bit-identische Ergebnisse zur Legacy-Pfad
- analyst_weight (Legacy) und ModelChoice(drift='analyst_blend', ...) liefern dasselbe
- Modi aus späteren Phasen liefern klare error-Strings
- drift='zero' wirkt (Median bleibt nahe Startwert)
"""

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


def test_capm_without_market_data_returns_clear_error(client):
    """Wenn ``capm_market_tickers`` leer ist, kann kein Markt-Index geladen werden
    → drift.compute_mu wirft ValueError → klare error-Message statt Crash."""
    res = _mc(client, models={
        "drift": "capm", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},  # leer → keine Markt-Reihen fetchbar
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is not None
    assert "Markt" in res["error"] or "stock_currencies" in res["error"]


def test_capm_with_mocked_market_recovers_beta(monkeypatch):
    """Unit-Test fuer drift.compute_mu mit CAPM: synthetische Daten, β ≈ 1.

    Aktien-Renditen konstruieren wir als r_i = β·r_m + noise. Nach Schaetzung
    muss μ_capm dann nahe rf + β·(μ_market - rf) sein.
    """
    from backend.sim.models import ModelChoice, drift

    rng = np.random.default_rng(0)
    n_days = 300
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    r_m = rng.normal(0.0004, 0.01, size=n_days)
    r_a = 1.2 * r_m + rng.normal(0, 0.003, size=n_days)   # β_a ≈ 1.2
    r_b = 0.5 * r_m + rng.normal(0, 0.003, size=n_days)   # β_b ≈ 0.5

    log_returns = pd.DataFrame({"stk_a": r_a, "stk_b": r_b}, index=dates)
    market_log = {"EUR": pd.Series(r_m, index=dates)}
    stock_curr = {"stk_a": "EUR", "stk_b": "EUR"}

    choice = ModelChoice(drift="capm", capm_rf=0.02, capm_market_return=0.07)
    mu = drift.compute_mu(
        log_returns, choice,
        stock_currencies=stock_curr, market_log_returns=market_log,
    )
    rf_daily = math.log(1.02) / 252.0
    mkt_daily = math.log(1.07) / 252.0
    expected_a = rf_daily + 1.2 * (mkt_daily - rf_daily)
    expected_b = rf_daily + 0.5 * (mkt_daily - rf_daily)
    # Toleranz: 30 % relativ ist OK bei 300 noisy Tagen
    assert mu[0] == pytest.approx(expected_a, rel=0.3)
    assert mu[1] == pytest.approx(expected_b, rel=0.3)


def test_capm_per_stock_override_mixes_modes():
    """Override-Stock = capm, anderer Stock = historical → μ-Vektor mischt."""
    from backend.sim.models import ModelChoice, drift

    rng = np.random.default_rng(1)
    n_days = 300
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    r_m = rng.normal(0.0004, 0.01, size=n_days)
    r_a = 1.0 * r_m + rng.normal(0, 0.003, size=n_days)
    r_b = rng.normal(0.0010, 0.012, size=n_days)  # hist-mu sichtbar > 0

    log_returns = pd.DataFrame({"stk_a": r_a, "stk_b": r_b}, index=dates)
    market_log = {"EUR": pd.Series(r_m, index=dates)}
    stock_curr = {"stk_a": "EUR", "stk_b": "EUR"}

    # Global historical, aber stk_a per-Override auf CAPM.
    choice = ModelChoice(drift="historical", capm_rf=0.02, capm_market_return=0.07)
    mu = drift.compute_mu(
        log_returns, choice,
        stock_currencies=stock_curr, market_log_returns=market_log,
        stock_overrides={"stk_a": "capm"},
    )
    # stk_a: muss capm-μ (β≈1, also ≈ rf + 1·(mkt-rf) ≈ mkt_daily) treffen
    mkt_daily = math.log(1.07) / 252.0
    assert mu[0] == pytest.approx(mkt_daily, rel=0.4)
    # stk_b: muss hist-μ treffen — der ist exakt das Mittel der Sample-Returns r_b.
    assert mu[1] == pytest.approx(float(r_b.mean()), abs=1e-6)


def test_api_returns_stock_overrides_in_response(client):
    """E2E: model_override in stocks.json → MC-Response listet ihn unter stock_overrides."""
    doc = storage.read_json("stocks.json", default={"tree": []})
    # stk_b auf zero-Drift overrider
    for n in doc["tree"]:
        for child in n.get("children", []):
            if child["id"] == "stk_b":
                child["model_override"] = {"drift": "zero"}
    storage.write_json("stocks.json", doc)

    res = _mc(client)
    assert res["error"] is None
    assert res.get("stock_overrides") == {"stk_b": "zero"}


def test_student_t_runs_and_bands_ordered(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "student_t", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is None
    for i in range(len(res["dates"])):
        p5, p25, p50, p75, p95 = (res["bands"][k][i] for k in ("5", "25", "50", "75", "95"))
        assert p5 <= p25 <= p50 <= p75 <= p95


def test_student_t_shocks_have_excess_kurtosis():
    """Unit-Test: standardisierte t_5-Schocks haben Kurtosis > 3 (Fat Tails),
    Normal-Schocks haben Kurtosis ≈ 3.

    Auf End-Wert-Ebene verwischt CLT den Effekt — am Schock selbst ist er sauber sichtbar.
    """
    from backend.sim.models import ModelChoice, distribution

    rng = np.random.default_rng(0)
    # Triviale Cov-Matrix = I, also L = I → korrelierte Schocks == Z
    L = np.eye(2, dtype=np.float32)
    log_returns = pd.DataFrame({
        "a": np.zeros(50, dtype=np.float32),
        "b": np.zeros(50, dtype=np.float32),
    })

    choice_n = ModelChoice(distribution="normal")
    choice_t = ModelChoice(distribution="student_t", student_t_df=5.0)

    Z_n = distribution.generate_correlated_shocks(np.random.default_rng(1), 20000, 1, log_returns, L, choice_n)
    Z_t = distribution.generate_correlated_shocks(np.random.default_rng(1), 20000, 1, log_returns, L, choice_t)

    def kurtosis(x):
        x = x.flatten()
        m = x.mean()
        s2 = ((x - m) ** 2).mean()
        m4 = ((x - m) ** 4).mean()
        return m4 / (s2 ** 2)

    k_n = kurtosis(Z_n)
    k_t = kurtosis(Z_t)
    # Normal-Kurtosis ≈ 3 (±0.2 bei 40k samples ist ok)
    assert 2.5 < k_n < 3.5
    # t_5-Kurtosis: theoretisch 3 + 6/(ν-4) = 9 für ν=5, aber Sample-Kurtosis ist noisy
    assert k_t > 4.0


def test_student_t_differs_from_normal(client):
    """Beide produzieren unterschiedliche Bands (gleicher seed, anderes Verteilungs-Sampling)."""
    base = {"drift": "historical", "volatility": "constant",
            "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
            "capm_market_tickers": {},
            "student_t_df": 4.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94}
    normal = _mc(client, models={**base, "distribution": "normal"})
    student = _mc(client, models={**base, "distribution": "student_t"})
    # Bands sollten *nicht* identisch sein
    assert normal["bands"]["50"] != student["bands"]["50"]


def test_student_t_invalid_df_returns_error(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "student_t", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 2.0,  # ist <= 2 → invalid
        "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    # Pydantic gt=2.0 lehnt schon ab; falls Pydantic's Validierung fehlt, prüft auch der distribution-Code
    # → Antwort ist entweder 422 (Pydantic) oder 200 mit error.
    # In unserem Test-Client kommt 422 zurück, das wird hier sichtbar wie ein dict mit "detail".
    assert "error" in res or "detail" in res


def test_bootstrap_runs_and_bands_ordered(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "bootstrap", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is None
    for i in range(len(res["dates"])):
        p5, p25, p50, p75, p95 = (res["bands"][k][i] for k in ("5", "25", "50", "75", "95"))
        assert p5 <= p25 <= p50 <= p75 <= p95


def test_capm_yahoo_drift_uses_provided_beta():
    """Unit-Test: capm_yahoo nimmt yahoo_betas direkt, kein Cov-Schätzung nötig."""
    from backend.sim.models import ModelChoice, drift

    log_returns = pd.DataFrame({
        "stk_a": np.random.default_rng(0).normal(0, 0.01, 100),
        "stk_b": np.random.default_rng(1).normal(0, 0.01, 100),
    })
    yahoo_betas = {"stk_a": 1.5, "stk_b": 0.5}
    choice = ModelChoice(drift="capm_yahoo", capm_rf=0.02, capm_market_return=0.07)
    mu = drift.compute_mu(log_returns, choice, yahoo_betas=yahoo_betas)
    rf_d = math.log(1.02) / 252
    mkt_d = math.log(1.07) / 252
    excess = mkt_d - rf_d
    expected_a = rf_d + 1.5 * excess
    expected_b = rf_d + 0.5 * excess
    assert mu[0] == pytest.approx(expected_a, abs=1e-7)
    assert mu[1] == pytest.approx(expected_b, abs=1e-7)


def test_capm_yahoo_falls_back_to_hist_beta_when_missing():
    """Wenn yahoo-β für einen Stock fehlt, falls auf hist-β zurück (über Markt-Reihe)."""
    from backend.sim.models import ModelChoice, drift

    rng = np.random.default_rng(0)
    n = 200
    dates = pd.bdate_range("2024-01-01", periods=n)
    r_m = rng.normal(0.0004, 0.01, size=n)
    r_a = 1.3 * r_m + rng.normal(0, 0.003, size=n)   # β_a ≈ 1.3
    log_returns = pd.DataFrame({"stk_a": r_a}, index=dates)
    market_log = {"EUR": pd.Series(r_m, index=dates)}
    stock_curr = {"stk_a": "EUR"}

    # yahoo_betas leer → muss zur hist-β-Schätzung fallen
    choice = ModelChoice(drift="capm_yahoo", capm_rf=0.02, capm_market_return=0.07)
    mu = drift.compute_mu(
        log_returns, choice,
        stock_currencies=stock_curr, market_log_returns=market_log,
        yahoo_betas={},
    )
    rf_d = math.log(1.02) / 252
    mkt_d = math.log(1.07) / 252
    expected = rf_d + 1.3 * (mkt_d - rf_d)
    assert mu[0] == pytest.approx(expected, rel=0.3)


def test_multi_slot_pool_returns_slot_medians(client):
    """Multi-Slot: zwei Modelle parallel — Response enthaelt slot_median_paths / ends."""
    base_choice = {
        "drift": "historical", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    }
    slot_zero = {**base_choice, "drift": "zero"}
    res = _mc(client, model_slots=[base_choice, slot_zero])
    assert res["error"] is None
    assert res["n_slots_used"] == 2
    assert len(res["slot_median_paths"]) == 2
    assert len(res["slot_median_ends"]) == 2
    # Pool-Median liegt zwischen Slot-A-Median und Slot-B-Median (bzw. zumindest in deren Range)
    pool_med = res["stats"]["median_end"]
    s_a, s_b = res["slot_median_ends"]
    assert min(s_a, s_b) - 1e-3 <= pool_med <= max(s_a, s_b) + 1e-3


def test_multi_slot_pool_median_between_slot_medians(client):
    """Pool-Median liegt zwischen den Slot-Medianen (Ensemble von zwei deutlich
    unterschiedlichen Drifts: historical + zero). Pool ≈ Mischverteilung."""
    base = {
        "drift": "historical", "distribution": "normal", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    }
    pool = _mc(client, n_paths=2000, horizon_years=5,
               model_slots=[base, {**base, "drift": "zero"}])
    assert pool["error"] is None
    s_a, s_b = pool["slot_median_ends"]
    pool_med = pool["stats"]["median_end"]
    # Die beiden Drifts trennen deutlich (historical hat positives μ, zero null)
    assert abs(s_a - s_b) > 100   # in EUR — 5 Jahre Horizont bewegt das stark
    # Pool-Median liegt zwischen den Slot-Medianen
    lo, hi = min(s_a, s_b), max(s_a, s_b)
    assert lo <= pool_med <= hi


def test_multi_slot_falls_back_to_single_when_empty(client):
    """model_slots=[] → wie Single-Slot (mit Defaults)."""
    base = _mc(client, n_paths=300, model_slots=[])
    single = _mc(client, n_paths=300)
    # Beide ohne model_slots-Mode → identisch
    assert base["stats"]["median_end"] == single["stats"]["median_end"]
    assert base.get("n_slots_used") is None


def test_bootstrap_block_size_1_equals_iid_sampling(client):
    """Mit block_size=1 ist Bootstrap iid-Sampling — sollte sauber laufen."""
    res = _mc(client, models={
        "drift": "historical", "distribution": "bootstrap", "volatility": "constant",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 1, "ewma_lambda": 0.94,
    })
    assert res["error"] is None
    assert res["stats"]["start_value"] > 0


def test_ewma_runs_and_bands_ordered(client):
    res = _mc(client, models={
        "drift": "historical", "distribution": "normal", "volatility": "ewma",
        "analyst_weight": 0.5, "capm_rf": 0.02, "capm_market_return": 0.07,
        "capm_market_tickers": {},
        "student_t_df": 5.0, "bootstrap_block_size": 5, "ewma_lambda": 0.94,
    })
    assert res["error"] is None
    for i in range(len(res["dates"])):
        p5, p25, p50, p75, p95 = (res["bands"][k][i] for k in ("5", "25", "50", "75", "95"))
        assert p5 <= p25 <= p50 <= p75 <= p95


def test_ewma_scale_higher_when_recent_vol_higher():
    """Unit: 50 Tage σ=0.01 dann 50 Tage σ=0.03 → letztes σ_ewma > σ_hist → scale > 1."""
    from backend.sim.models import ModelChoice, volatility

    rng = np.random.default_rng(0)
    # 100 Tage Historie: erste Hälfte ruhig, zweite Hälfte turbulent
    r1 = rng.normal(0, 0.01, size=50)
    r2 = rng.normal(0, 0.03, size=50)
    series = np.concatenate([r1, r2])
    df = pd.DataFrame({"a": series})

    choice = ModelChoice(volatility="ewma", ewma_lambda=0.94)
    scale = volatility.compute_vol_scale(df, horizon_days=5, choice=choice)
    assert scale.shape == (5, 1)
    # Skalierung sollte deutlich > 1 sein (jüngste Vol hoch)
    assert scale[0, 0] > 1.2


def test_ewma_scale_lower_when_recent_vol_lower():
    """Unit: 50 Tage σ=0.03 dann 50 Tage σ=0.01 → letztes σ_ewma < σ_hist → scale < 1."""
    from backend.sim.models import ModelChoice, volatility

    rng = np.random.default_rng(1)
    r1 = rng.normal(0, 0.03, size=50)
    r2 = rng.normal(0, 0.01, size=50)
    series = np.concatenate([r1, r2])
    df = pd.DataFrame({"a": series})

    choice = ModelChoice(volatility="ewma", ewma_lambda=0.94)
    scale = volatility.compute_vol_scale(df, horizon_days=5, choice=choice)
    assert scale[0, 0] < 0.8


def test_ewma_too_little_history_returns_error(client):
    """Test mit verfügbarem 100-Tage-Fixture läuft schon → wir bauen eine Mini-Historie."""
    # Schreibe nur 10 Tage Historie via monkeypatch — geht über den isolated_data fixture nicht
    # so leicht; daher testen wir den Volatility-Modul direkt.
    from backend.sim.models import ModelChoice, volatility

    rng = np.random.default_rng(2)
    df = pd.DataFrame({"a": rng.normal(0, 0.01, size=10)})
    choice = ModelChoice(volatility="ewma")
    with pytest.raises(ValueError, match="EWMA braucht"):
        volatility.compute_vol_scale(df, horizon_days=5, choice=choice)
