"""Monte-Carlo-Forward-Simulation per Geometric Brownian Motion.

Daten: Wir nehmen die historische EUR-Wert-Zeitreihe pro Holding
(= qty * Native-Kurs / FX_today...t für jeden Tag, siehe historical.fetch_eur_series_per_holding).
Daraus berechnen wir log-Tagesrenditen, schätzen die Korrelationsstruktur (Σ → Cholesky L)
und simulieren mit korrelierten Schocks:

    log V(t+1) - log V(t)  =  μ + shock(t) · vol_scale(t)

Die drei Achsen (μ-Drift, Schock-Verteilung, Volatilität) sind über ``ModelChoice``
auswählbar — siehe ``backend/sim/models/``. Defaults reproduzieren das ursprüngliche
GBM-Verhalten (historische μ, Normal-Schocks, konstante Vol).

Memory-Budget: float32 für alle großen Arrays. paths * horizon_days * n_assets ≤ MAX_CELLS.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from backend.sim.selection import ResolvedHolding
from backend.sim import historical
from backend.sim.models import ModelChoice, drift, distribution, volatility

MAX_CELLS = 50_000_000  # paths * horizon_days * n_assets — gibt ~200 MB bei float32
MIN_HISTORY_DAYS = 30   # weniger Daten → keine sinnvolle μ/σ-Schätzung


@dataclass
class MonteCarloStats:
    start_value: float
    median_end: float
    p5_end: float
    p25_end: float
    p75_end: float
    p95_end: float
    expected_end: float
    n_paths: int
    horizon_days: int
    n_history_days: int


@dataclass
class MonteCarloResult:
    dates: list[str]
    percentiles: list[int]
    bands: dict[str, list[float]]      # "5","25","50","75","95" → equity-Pfad
    sample_paths: list[list[float]]
    stats: MonteCarloStats
    tickers_used: list[str]
    missing_tickers: list[str]
    error: Optional[str] = None


_PERCENTILES = [5, 25, 50, 75, 95]


def compute(
    holdings: Iterable[ResolvedHolding],
    horizon_days: int,
    n_paths: int,
    history_window_years: int = 5,
    n_sample_paths: int = 8,
    seed: Optional[int] = None,
    initial_shocks: Optional[dict[str, float]] = None,
    extra_drift_per_day: Optional[dict[str, list[float]]] = None,
    analyst_growth: Optional[dict[str, float]] = None,
    analyst_weight: float = 0.0,
    models: Optional[ModelChoice] = None,
    stock_overrides: Optional[dict[str, str]] = None,
) -> MonteCarloResult:
    """Forward-Monte-Carlo.

    Args:
        initial_shocks: optionaler dict[stock_id, pct]. V₀' = V₀ * (1 + pct/100).
        extra_drift_per_day: optionaler dict[stock_id, list[float] der Länge horizon_days].
            Zusätzliche log-Rendite, die auf μ addiert wird (Szenarien).
        analyst_growth: optionaler dict[stock_id, annual_growth_pct].
        analyst_weight: 0..1. Legacy-Eingang — wenn ``models`` None ist, wird daraus
            ``ModelChoice(drift="analyst_blend", analyst_weight=…)`` gebaut.
        models: explizite ``ModelChoice`` (Drift / Distribution / Volatility + Parameter).
            Hat Vorrang vor ``analyst_weight``.
    """
    holdings = list(holdings)
    if not holdings:
        return _empty(horizon_days, n_paths, tickers_used=[], missing=[], error="Keine Holdings.")

    # Legacy-Mapping: analyst_weight im Body → ModelChoice
    if models is None:
        if analyst_weight and analyst_weight > 0:
            models = ModelChoice(drift="analyst_blend", analyst_weight=float(analyst_weight))
        else:
            models = ModelChoice()

    df, tickers_used, missing = historical.fetch_eur_series_per_holding(holdings, history_window_years)
    if df.empty:
        return _empty(horizon_days, n_paths, tickers_used=tickers_used, missing=missing,
                      error="Keine Historie verfügbar.")

    # log-Renditen pro Holding
    log_returns = np.log(df.replace(0.0, np.nan)).diff().dropna()
    if len(log_returns) < MIN_HISTORY_DAYS:
        return _empty(horizon_days, n_paths, tickers_used=tickers_used, missing=missing,
                      error=f"Zu wenig Historie ({len(log_returns)} Tage, min {MIN_HISTORY_DAYS}).")

    n_assets = log_returns.shape[1]
    cells = n_paths * horizon_days * n_assets
    if cells > MAX_CELLS:
        return _empty(horizon_days, n_paths, tickers_used=tickers_used, missing=missing,
                      error=f"Zu groß: {n_paths} Pfade × {horizon_days} Tage × {n_assets} Assets "
                            f"= {cells:,} Zellen (max {MAX_CELLS:,}).")

    # --- Markt-Indizes für CAPM (falls global oder per-Stock-Override CAPM braucht) ---
    needs_capm = (models.drift == "capm") or any(
        m == "capm" for m in (stock_overrides or {}).values()
    )
    stock_currencies = {h.stock_id: h.currency for h in holdings}
    market_log_returns: dict[str, pd.Series] = {}
    if needs_capm:
        currencies = {h.currency for h in holdings}
        market_eur = historical.fetch_market_eur_series(
            currencies, models.capm_market_tickers, history_window_years,
        )
        # log-Returns pro Currency, aligned auf den Asset-Index
        for ccy, series in market_eur.items():
            mret = np.log(series.replace(0.0, np.nan)).diff().dropna()
            market_log_returns[ccy] = mret

    # --- Modell-Komponenten ---
    try:
        mu = drift.compute_mu(
            log_returns, models, analyst_growth,
            stock_currencies=stock_currencies,
            market_log_returns=market_log_returns,
            stock_overrides=stock_overrides,
        )
    except ValueError as e:
        return _empty(horizon_days, n_paths, tickers_used=tickers_used, missing=missing, error=str(e))

    cov = np.cov(log_returns.to_numpy().T).astype(np.float32)
    if cov.ndim == 0:                                              # 1 Asset → cov ist Skalar
        cov = np.array([[float(cov)]], dtype=np.float32)
    L = _safe_cholesky(cov)

    V0 = df.iloc[-1].to_numpy().astype(np.float32)                # (n,)
    if initial_shocks:
        stock_ids = list(df.columns)
        for i, sid in enumerate(stock_ids):
            pct = initial_shocks.get(sid)
            if pct is not None:
                factor = max(1e-6, 1.0 + pct / 100.0)              # vor 0 schützen (log)
                V0[i] = V0[i] * factor

    log_V0 = np.log(V0)

    rng = np.random.default_rng(seed)
    try:
        shocks = distribution.generate_correlated_shocks(
            rng, n_paths, horizon_days, log_returns, L, models,
        )
        vol_scale = volatility.compute_vol_scale(log_returns, horizon_days, models)
    except ValueError as e:
        return _empty(horizon_days, n_paths, tickers_used=tickers_used, missing=missing, error=str(e))

    # shocks: (paths, days, n); vol_scale: (days, n) — broadcast über paths
    dlog = mu[None, None, :] + shocks * vol_scale[None, :, :]

    if extra_drift_per_day:
        stock_ids = list(df.columns)
        extra = np.zeros((horizon_days, n_assets), dtype=np.float32)
        for col_idx, sid in enumerate(stock_ids):
            schedule = extra_drift_per_day.get(sid)
            if not schedule:
                continue
            arr = np.asarray(schedule[:horizon_days], dtype=np.float32)
            extra[: len(arr), col_idx] = arr
        dlog = dlog + extra[None, :, :]

    log_V = log_V0[None, None, :] + dlog.cumsum(axis=1)
    V = np.exp(log_V)                                              # (paths, days, n)

    # Portfolio pro Pfad pro Tag
    port = V.sum(axis=2)                                           # (paths, days)
    today_val = float(V0.sum())
    # Tag 0 = heute, anschließend horizon_days Forward-Tage
    port = np.concatenate(
        [np.full((n_paths, 1), today_val, dtype=np.float32), port], axis=1
    )

    # Quantile pro Tag
    qs = np.percentile(port, _PERCENTILES, axis=0)                # (5, days+1)
    bands = {str(p): qs[i].tolist() for i, p in enumerate(_PERCENTILES)}

    # Sample-Pfade (für Visualisierung)
    sample_count = max(0, min(n_sample_paths, n_paths))
    sample_idx = rng.choice(n_paths, size=sample_count, replace=False) if sample_count else []
    sample_paths = [port[i].tolist() for i in sample_idx]

    # End-Stats
    end = port[:, -1]
    stats = MonteCarloStats(
        start_value=today_val,
        median_end=float(np.median(end)),
        p5_end=float(np.percentile(end, 5)),
        p25_end=float(np.percentile(end, 25)),
        p75_end=float(np.percentile(end, 75)),
        p95_end=float(np.percentile(end, 95)),
        expected_end=float(end.mean()),
        n_paths=n_paths,
        horizon_days=horizon_days,
        n_history_days=int(len(log_returns)),
    )

    return MonteCarloResult(
        dates=_forward_dates(horizon_days),
        percentiles=_PERCENTILES,
        bands=bands,
        sample_paths=sample_paths,
        stats=stats,
        tickers_used=tickers_used,
        missing_tickers=missing,
    )


def _safe_cholesky(cov: np.ndarray) -> np.ndarray:
    n = cov.shape[0]
    for jitter in (0.0, 1e-10, 1e-8, 1e-6):
        try:
            return np.linalg.cholesky(cov + np.eye(n, dtype=cov.dtype) * jitter)
        except np.linalg.LinAlgError:
            continue
    # Fallback: diagonale (Assets als unkorreliert behandeln)
    return np.diag(np.sqrt(np.maximum(np.diag(cov), 0.0))).astype(cov.dtype)


def _forward_dates(horizon_days: int) -> list[str]:
    # Geschäftstage von heute (inklusive) als Tag-0 + horizon_days Folgetage
    today = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(start=today, periods=horizon_days + 1)
    return [d.strftime("%Y-%m-%d") for d in dates]


def _empty(horizon_days: int, n_paths: int, *, tickers_used: list[str], missing: list[str],
           error: Optional[str]) -> MonteCarloResult:
    stats = MonteCarloStats(
        start_value=0.0, median_end=0.0, p5_end=0.0, p25_end=0.0, p75_end=0.0, p95_end=0.0,
        expected_end=0.0, n_paths=n_paths, horizon_days=horizon_days, n_history_days=0,
    )
    return MonteCarloResult(
        dates=[],
        percentiles=_PERCENTILES,
        bands={str(p): [] for p in _PERCENTILES},
        sample_paths=[],
        stats=stats,
        tickers_used=tickers_used,
        missing_tickers=missing,
        error=error,
    )
