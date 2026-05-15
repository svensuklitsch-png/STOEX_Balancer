"""Monte-Carlo-Forward-Simulation per Geometric Brownian Motion.

Daten: Wir nehmen die historische EUR-Wert-Zeitreihe pro Holding
(= qty * Native-Kurs / FX_today...t für jeden Tag, siehe historical.fetch_eur_series_per_holding).
Daraus berechnen wir log-Tagesrenditen, schätzen die Korrelationsstruktur (Σ → Cholesky L)
und simulieren mit korrelierten Schocks:

    log V(t+1) - log V(t)  =  μ + shock(t) · vol_scale(t)

Die drei Achsen (μ-Drift, Schock-Verteilung, Volatilität) sind über ``ModelChoice``
auswählbar — siehe ``backend/sim/models/``. Defaults reproduzieren das ursprüngliche
GBM-Verhalten (historische μ, Normal-Schocks, konstante Vol).

**Multi-Slot-Modus** (`model_slots`): bis zu k ModelChoices werden parallel gerechnet
(n_paths/k Pfade pro Slot), die Portfolio-Pfade gepooled und Quantile/Stats aus dem
Pool gezogen. So sieht man Modellunsicherheit direkt — die Bänder werden breiter,
weil sie auch das Modellrisiko enthalten.

Memory-Budget: float32 für alle großen Arrays. paths * horizon_days * n_assets ≤ MAX_CELLS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

import numpy as np
import pandas as pd

from backend.sim.selection import ResolvedHolding
from backend.sim import historical
from backend.sim.models import ModelChoice, drift, distribution, volatility

MAX_CELLS = 50_000_000  # paths * horizon_days * n_assets — gibt ~200 MB bei float32
MIN_HISTORY_DAYS = 30   # weniger Daten → keine sinnvolle μ/σ-Schätzung
MIN_PATHS_PER_SLOT = 100  # bei Multi-Slot: nie weniger als 100 Pfade pro Slot


@dataclass
class MonteCarloStats:
    start_value: float
    median_end: float
    p5_end: float
    p25_end: float
    p75_end: float
    p95_end: float
    expected_end: float
    # VaR(95%, Horizont) = start − P5; positiv = Verlust, negativ = Gewinn sogar im schlechtesten Fünftel
    var_95_eur: float
    # CVaR/Expected Shortfall(95%): E[Start − End | End ≤ P5]; immer ≥ var_95_eur
    cvar_95_eur: float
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
    # Multi-Slot-Modus: gefüllt wenn model_slots aktiv, sonst None
    slot_median_paths: Optional[list[list[float]]] = None    # pro Slot der Pfad der Median-Werte
    slot_median_ends: Optional[list[float]] = None           # pro Slot End-Median
    n_slots_used: Optional[int] = None


@dataclass
class _SimContext:
    """Vorberechnete Mengen, die Single- und Multi-Slot-Modus gemeinsam haben."""
    df: pd.DataFrame
    log_returns: pd.DataFrame
    cov: np.ndarray
    L: np.ndarray
    V0: np.ndarray
    log_V0: np.ndarray
    today_val: float
    n_assets: int
    tickers_used: list[str]
    missing: list[str]
    stock_currencies: dict[str, str]
    market_log_returns: dict[str, pd.Series]
    extra_drift_tensor: Optional[np.ndarray] = None   # (horizon_days, n_assets) oder None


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
    model_slots: Optional[list[ModelChoice]] = None,
    yahoo_betas: Optional[dict[str, float]] = None,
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
            Hat Vorrang vor ``analyst_weight``. Ignoriert wenn ``model_slots`` gesetzt.
        model_slots: Liste von ``ModelChoice`` für **Multi-Slot-Modus** (max ~4).
            Wenn gesetzt und nicht leer: rechnet pro Slot ``n_paths/k`` Pfade, pooled die
            Portfolio-Pfade, Quantile/Stats kommen aus dem Pool.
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

    # Multi-Slot: leere/None-Liste → fallback auf single-slot
    use_multi = bool(model_slots) and len(model_slots) > 0

    # Bei Multi-Slot bestimmt der erste Slot den "primary"-Choice (z.B. für CAPM-Marktdaten);
    # in der Praxis brauchen wir Markt-Indizes wenn IRGENDEIN Slot CAPM verwendet.
    primary_choice = model_slots[0] if use_multi else models
    all_choices = list(model_slots) if use_multi else [models]

    # --- Setup (gemeinsam für Single- und Multi-Slot) ---
    ctx_or_err = _prepare_context(
        holdings=holdings,
        horizon_days=horizon_days,
        n_paths_total=n_paths,
        n_slots=len(all_choices),
        history_window_years=history_window_years,
        initial_shocks=initial_shocks,
        extra_drift_per_day=extra_drift_per_day,
        all_choices=all_choices,
        stock_overrides=stock_overrides,
        primary_choice=primary_choice,
    )
    if isinstance(ctx_or_err, MonteCarloResult):
        return ctx_or_err
    ctx = ctx_or_err

    if use_multi:
        return _compute_multi_slot(
            ctx=ctx, horizon_days=horizon_days, n_paths_total=n_paths,
            n_sample_paths=n_sample_paths, seed=seed,
            analyst_growth=analyst_growth, stock_overrides=stock_overrides,
            yahoo_betas=yahoo_betas,
            model_slots=model_slots,
        )
    return _compute_single_slot(
        ctx=ctx, horizon_days=horizon_days, n_paths=n_paths,
        n_sample_paths=n_sample_paths, seed=seed,
        analyst_growth=analyst_growth, stock_overrides=stock_overrides,
        yahoo_betas=yahoo_betas,
        choice=models,
    )


def _prepare_context(
    *,
    holdings: list[ResolvedHolding],
    horizon_days: int,
    n_paths_total: int,
    n_slots: int,
    history_window_years: int,
    initial_shocks: Optional[dict[str, float]],
    extra_drift_per_day: Optional[dict[str, list[float]]],
    all_choices: list[ModelChoice],
    stock_overrides: Optional[dict[str, str]],
    primary_choice: ModelChoice,
) -> "_SimContext | MonteCarloResult":
    """Lade Historie, berechne cov/L/V0/log_V0, prüfe Limits.

    Returns: _SimContext bei Erfolg, sonst MonteCarloResult mit ``error``.
    """
    df, tickers_used, missing = historical.fetch_eur_series_per_holding(holdings, history_window_years)
    if df.empty:
        return _empty(horizon_days, n_paths_total, tickers_used=tickers_used, missing=missing,
                      error="Keine Historie verfügbar.")

    log_returns = np.log(df.replace(0.0, np.nan)).diff().dropna()
    if len(log_returns) < MIN_HISTORY_DAYS:
        return _empty(horizon_days, n_paths_total, tickers_used=tickers_used, missing=missing,
                      error=f"Zu wenig Historie ({len(log_returns)} Tage, min {MIN_HISTORY_DAYS}).")

    n_assets = log_returns.shape[1]

    # --- Markt-Indizes für CAPM (irgendein Slot CAPM/CAPM-Yahoo, oder Per-Stock-Override) ---
    needs_capm = any(c.drift in ("capm", "capm_yahoo") for c in all_choices) or any(
        m in ("capm", "capm_yahoo") for m in (stock_overrides or {}).values()
    )
    stock_currencies = {h.stock_id: h.currency for h in holdings}
    market_log_returns: dict[str, pd.Series] = {}
    if needs_capm:
        currencies = {h.currency for h in holdings}
        market_eur = historical.fetch_market_eur_series(
            currencies, primary_choice.capm_market_tickers, history_window_years,
        )
        for ccy, series in market_eur.items():
            mret = np.log(series.replace(0.0, np.nan)).diff().dropna()
            market_log_returns[ccy] = mret

    cov = np.cov(log_returns.to_numpy().T).astype(np.float32)
    if cov.ndim == 0:
        cov = np.array([[float(cov)]], dtype=np.float32)
    L = _safe_cholesky(cov)

    V0 = df.iloc[-1].to_numpy().astype(np.float32)
    if initial_shocks:
        stock_ids = list(df.columns)
        for i, sid in enumerate(stock_ids):
            pct = initial_shocks.get(sid)
            if pct is not None:
                factor = max(1e-6, 1.0 + pct / 100.0)
                V0[i] = V0[i] * factor
    log_V0 = np.log(V0)

    # extra_drift Tensor einmal vorberechnen
    extra_tensor = None
    if extra_drift_per_day:
        stock_ids = list(df.columns)
        extra_tensor = np.zeros((horizon_days, n_assets), dtype=np.float32)
        for col_idx, sid in enumerate(stock_ids):
            schedule = extra_drift_per_day.get(sid)
            if not schedule:
                continue
            arr = np.asarray(schedule[:horizon_days], dtype=np.float32)
            extra_tensor[: len(arr), col_idx] = arr

    return _SimContext(
        df=df, log_returns=log_returns, cov=cov, L=L,
        V0=V0, log_V0=log_V0, today_val=float(V0.sum()),
        n_assets=n_assets, tickers_used=tickers_used, missing=missing,
        stock_currencies=stock_currencies, market_log_returns=market_log_returns,
        extra_drift_tensor=extra_tensor,
    )


def _compute_port_paths(
    ctx: _SimContext,
    horizon_days: int,
    n_paths: int,
    seed: Optional[int],
    choice: ModelChoice,
    analyst_growth: Optional[dict[str, float]],
    stock_overrides: Optional[dict[str, str]],
    yahoo_betas: Optional[dict[str, float]] = None,
) -> tuple[np.ndarray, np.random.Generator]:
    """Eine Sim-Pass: rechnet Portfolio-Pfade für genau einen ModelChoice.

    Returns: (port_array[n_paths, horizon_days+1], rng)  — rng wird für sample-Auswahl wieder genutzt.
    Wirft ValueError aus drift/distribution/volatility weiter.
    """
    mu = drift.compute_mu(
        ctx.log_returns, choice, analyst_growth,
        stock_currencies=ctx.stock_currencies,
        market_log_returns=ctx.market_log_returns,
        stock_overrides=stock_overrides,
        yahoo_betas=yahoo_betas,
    )
    rng = np.random.default_rng(seed)
    vol_scale = volatility.compute_vol_scale(ctx.log_returns, horizon_days, choice)

    # Schritt-Tensor (n_paths × n_assets) als laufender Zustand — kein 3D-Alloc über gesamten Horizont.
    # chunk_size: wieviele Tage pro Iteration in den Arbeitsspeicher passen.
    chunk_size = max(1, MAX_CELLS // max(1, n_paths * ctx.n_assets))
    log_v = np.broadcast_to(ctx.log_V0, (n_paths, ctx.n_assets)).copy()   # (paths, assets) float32

    port_full = np.empty((n_paths, horizon_days + 1), dtype=np.float32)
    port_full[:, 0] = ctx.today_val

    t = 0
    while t < horizon_days:
        c = min(chunk_size, horizon_days - t)
        shocks = distribution.generate_correlated_shocks(
            rng, n_paths, c, ctx.log_returns, ctx.L, choice,
        )                                                                    # (paths, c, assets)
        dlog = mu[None, None, :] + shocks * vol_scale[None, t:t + c, :]
        if ctx.extra_drift_tensor is not None:
            dlog = dlog + ctx.extra_drift_tensor[None, t:t + c, :]

        # Kumulativer Log-Return innerhalb des Chunks, aufbauend auf laufendem Zustand.
        log_v_chunk = log_v[:, None, :] + dlog.cumsum(axis=1)               # (paths, c, assets)
        port_full[:, t + 1:t + c + 1] = np.exp(log_v_chunk).sum(axis=2)    # (paths, c)
        log_v = log_v_chunk[:, -1, :].copy()
        t += c

    return port_full, rng


def _compute_single_slot(
    *,
    ctx: _SimContext,
    horizon_days: int,
    n_paths: int,
    n_sample_paths: int,
    seed: Optional[int],
    analyst_growth: Optional[dict[str, float]],
    stock_overrides: Optional[dict[str, str]],
    yahoo_betas: Optional[dict[str, float]],
    choice: ModelChoice,
) -> MonteCarloResult:
    try:
        port, rng = _compute_port_paths(
            ctx, horizon_days, n_paths, seed, choice, analyst_growth, stock_overrides,
            yahoo_betas=yahoo_betas,
        )
    except ValueError as e:
        return _empty(horizon_days, n_paths, tickers_used=ctx.tickers_used,
                      missing=ctx.missing, error=str(e))

    qs = np.percentile(port, _PERCENTILES, axis=0)
    bands = {str(p): qs[i].tolist() for i, p in enumerate(_PERCENTILES)}

    sample_count = max(0, min(n_sample_paths, n_paths))
    sample_idx = rng.choice(n_paths, size=sample_count, replace=False) if sample_count else []
    sample_paths = [port[i].tolist() for i in sample_idx]

    end = port[:, -1]
    p5_val = float(np.percentile(end, 5))
    tail = end[end <= p5_val]
    stats = MonteCarloStats(
        start_value=ctx.today_val,
        median_end=float(np.median(end)),
        p5_end=p5_val,
        p25_end=float(np.percentile(end, 25)),
        p75_end=float(np.percentile(end, 75)),
        p95_end=float(np.percentile(end, 95)),
        expected_end=float(end.mean()),
        var_95_eur=ctx.today_val - p5_val,
        cvar_95_eur=ctx.today_val - float(tail.mean()) if len(tail) > 0 else ctx.today_val - p5_val,
        n_paths=n_paths,
        horizon_days=horizon_days,
        n_history_days=int(len(ctx.log_returns)),
    )
    return MonteCarloResult(
        dates=_forward_dates(horizon_days),
        percentiles=_PERCENTILES,
        bands=bands,
        sample_paths=sample_paths,
        stats=stats,
        tickers_used=ctx.tickers_used,
        missing_tickers=ctx.missing,
    )


def _compute_multi_slot(
    *,
    ctx: _SimContext,
    horizon_days: int,
    n_paths_total: int,
    n_sample_paths: int,
    seed: Optional[int],
    analyst_growth: Optional[dict[str, float]],
    stock_overrides: Optional[dict[str, str]],
    yahoo_betas: Optional[dict[str, float]],
    model_slots: list[ModelChoice],
) -> MonteCarloResult:
    k = len(model_slots)
    paths_per_slot = max(MIN_PATHS_PER_SLOT, n_paths_total // k)

    slot_ports: list[np.ndarray] = []
    slot_median_paths: list[list[float]] = []
    slot_median_ends: list[float] = []
    slot_rngs: list[np.random.Generator] = []

    for slot_idx, slot_choice in enumerate(model_slots):
        # Pro Slot eigener seed-Offset, damit unterschiedliche Pfad-Realisierungen
        slot_seed = (seed + slot_idx) if seed is not None else None
        try:
            port, rng = _compute_port_paths(
                ctx, horizon_days, paths_per_slot, slot_seed,
                slot_choice, analyst_growth, stock_overrides,
                yahoo_betas=yahoo_betas,
            )
        except ValueError as e:
            return _empty(horizon_days, n_paths_total, tickers_used=ctx.tickers_used,
                          missing=ctx.missing,
                          error=f"Slot {slot_idx + 1}: {e}")
        slot_ports.append(port)
        slot_rngs.append(rng)
        slot_median_paths.append(np.median(port, axis=0).astype(np.float32).tolist())
        slot_median_ends.append(float(np.median(port[:, -1])))

    pool = np.concatenate(slot_ports, axis=0)                          # (k * paths_per_slot, days+1)

    qs = np.percentile(pool, _PERCENTILES, axis=0)
    bands = {str(p): qs[i].tolist() for i, p in enumerate(_PERCENTILES)}

    # Stratified Sample: pro Slot 2 Pfade (bei n_sample_paths=8 und k=4)
    per_slot_sample = max(1, n_sample_paths // k)
    sample_paths: list[list[float]] = []
    for port, rng in zip(slot_ports, slot_rngs):
        n = port.shape[0]
        count = min(per_slot_sample, n)
        if count == 0:
            continue
        idxs = rng.choice(n, size=count, replace=False)
        for i in idxs:
            sample_paths.append(port[i].tolist())

    end = pool[:, -1]
    p5_val = float(np.percentile(end, 5))
    tail = end[end <= p5_val]
    stats = MonteCarloStats(
        start_value=ctx.today_val,
        median_end=float(np.median(end)),
        p5_end=p5_val,
        p25_end=float(np.percentile(end, 25)),
        p75_end=float(np.percentile(end, 75)),
        p95_end=float(np.percentile(end, 95)),
        expected_end=float(end.mean()),
        var_95_eur=ctx.today_val - p5_val,
        cvar_95_eur=ctx.today_val - float(tail.mean()) if len(tail) > 0 else ctx.today_val - p5_val,
        n_paths=int(pool.shape[0]),
        horizon_days=horizon_days,
        n_history_days=int(len(ctx.log_returns)),
    )
    return MonteCarloResult(
        dates=_forward_dates(horizon_days),
        percentiles=_PERCENTILES,
        bands=bands,
        sample_paths=sample_paths,
        stats=stats,
        tickers_used=ctx.tickers_used,
        missing_tickers=ctx.missing,
        slot_median_paths=slot_median_paths,
        slot_median_ends=slot_median_ends,
        n_slots_used=k,
    )


def _safe_cholesky(cov: np.ndarray) -> np.ndarray:
    n = cov.shape[0]
    for jitter in (0.0, 1e-10, 1e-8, 1e-6):
        try:
            return np.linalg.cholesky(cov + np.eye(n, dtype=cov.dtype) * jitter)
        except np.linalg.LinAlgError:
            continue
    return np.diag(np.sqrt(np.maximum(np.diag(cov), 0.0))).astype(cov.dtype)


def _forward_dates(horizon_days: int) -> list[str]:
    today = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(start=today, periods=horizon_days + 1)
    return [d.strftime("%Y-%m-%d") for d in dates]


def _empty(horizon_days: int, n_paths: int, *, tickers_used: list[str], missing: list[str],
           error: Optional[str]) -> MonteCarloResult:
    stats = MonteCarloStats(
        start_value=0.0, median_end=0.0, p5_end=0.0, p25_end=0.0, p75_end=0.0, p95_end=0.0,
        expected_end=0.0, var_95_eur=0.0, cvar_95_eur=0.0,
        n_paths=n_paths, horizon_days=horizon_days, n_history_days=0,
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
