"""Drift-Modelle: liefern den μ-Vektor (n_assets,) für die Forward-Sim.

Modi:

- ``historical``     μᵢ = mean(log_returns_i)                                 [Status Quo]
- ``zero``           μᵢ = 0
- ``analyst``        μᵢ = log(1 + ann_pct/100) / 252  (Fallback historical, falls keine Schätzung)
- ``analyst_blend``  μᵢ = (1−w)·hist + w·analyst
- ``capm``           μᵢ = rf_daily + βᵢ·(μ_market_daily − rf_daily) — pro Stock mit dem
                     Markt-Index der Native-Currency. Asset- und Markt-Reihen werden in EUR
                     verglichen, damit β kein FX-Mischeffekt drinhängt.

Per-Stock-Overrides: ``stock_overrides[stock_id] = mode`` überschreibt den globalen
``choice.drift`` für einzelne Aktien. Parameter (analyst_weight, capm_rf, …) kommen
weiterhin aus ``choice``.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

from backend.sim.models.choice import ModelChoice


def compute_mu(
    log_returns: pd.DataFrame,
    choice: ModelChoice,
    analyst_growth: Optional[dict[str, float]] = None,
    *,
    stock_currencies: Optional[dict[str, str]] = None,
    market_log_returns: Optional[dict[str, pd.Series]] = None,
    stock_overrides: Optional[dict[str, str]] = None,
    yahoo_betas: Optional[dict[str, float]] = None,
) -> np.ndarray:
    """μ-Vektor (n_assets,), Reihenfolge = ``log_returns.columns``, dtype=float32.

    Args:
        stock_currencies: ``{stock_id: currency}``. Wird für CAPM gebraucht, um pro
            Stock den richtigen Markt-Index auszuwählen.
        market_log_returns: ``{currency: log_returns_series}``. Wird für CAPM gebraucht.
        stock_overrides: ``{stock_id: drift_mode}``. Falls für einen Stock gesetzt,
            überschreibt das den globalen ``choice.drift`` *für diesen Stock*.
        yahoo_betas: ``{stock_id: beta_yahoo}``. Wird für ``capm_yahoo`` genutzt.
            Bei fehlendem β für einen Stock fällt der Mode auf hist-β-CAPM zurück.
    """
    stock_ids = list(log_returns.columns)
    hist_mu = log_returns.mean().to_numpy().astype(np.float32)

    _capm_cache: Optional[np.ndarray] = None
    _capm_yahoo_cache: Optional[np.ndarray] = None
    _analyst_blend_cache: Optional[np.ndarray] = None
    _analyst_pure_cache: Optional[np.ndarray] = None

    def get_capm() -> np.ndarray:
        nonlocal _capm_cache
        if _capm_cache is None:
            if not stock_currencies or not market_log_returns:
                raise ValueError(
                    "CAPM-Drift braucht stock_currencies und market_log_returns. "
                    "Pruefe, ob die Markt-Indizes geladen werden konnten."
                )
            _capm_cache = _capm_mu(
                log_returns, stock_ids, hist_mu,
                stock_currencies, market_log_returns,
                rf_annual=float(choice.capm_rf),
                market_return_annual=float(choice.capm_market_return),
            )
        return _capm_cache

    def get_capm_yahoo() -> np.ndarray:
        nonlocal _capm_yahoo_cache
        if _capm_yahoo_cache is None:
            _capm_yahoo_cache = _capm_yahoo_mu(
                log_returns, stock_ids, hist_mu,
                yahoo_betas or {},
                stock_currencies or {},
                market_log_returns or {},
                rf_annual=float(choice.capm_rf),
                market_return_annual=float(choice.capm_market_return),
            )
        return _capm_yahoo_cache

    def get_analyst_blend() -> np.ndarray:
        nonlocal _analyst_blend_cache
        if _analyst_blend_cache is None:
            _analyst_blend_cache = _analyst_mu(
                hist_mu, stock_ids, analyst_growth or {},
                weight=float(choice.analyst_weight),
            )
        return _analyst_blend_cache

    def get_analyst_pure() -> np.ndarray:
        nonlocal _analyst_pure_cache
        if _analyst_pure_cache is None:
            _analyst_pure_cache = _analyst_mu(
                hist_mu, stock_ids, analyst_growth or {}, weight=1.0,
            )
        return _analyst_pure_cache

    def mu_for_mode(mode: str, i: int) -> float:
        if mode == "historical":
            return float(hist_mu[i])
        if mode == "zero":
            return 0.0
        if mode == "analyst":
            return float(get_analyst_pure()[i])
        if mode == "analyst_blend":
            return float(get_analyst_blend()[i])
        if mode == "capm":
            return float(get_capm()[i])
        if mode == "capm_yahoo":
            return float(get_capm_yahoo()[i])
        raise ValueError(f"Unbekannter Drift-Modus: {mode}")

    overrides = stock_overrides or {}
    out = np.empty(len(stock_ids), dtype=np.float32)
    for i, sid in enumerate(stock_ids):
        mode = overrides.get(sid) or choice.drift
        out[i] = mu_for_mode(mode, i)
    return out


def _analyst_mu(
    hist_mu: np.ndarray,
    stock_ids: list[str],
    analyst_growth: dict[str, float],
    weight: float,
) -> np.ndarray:
    """Blend hist mit Analyst-μ pro Aktie. Ohne Schätzung → bleibt hist."""
    w = max(0.0, min(1.0, weight))
    out = hist_mu.copy()
    for i, sid in enumerate(stock_ids):
        annual_pct = analyst_growth.get(sid)
        if annual_pct is None:
            continue
        factor_annual = max(1e-6, 1.0 + annual_pct / 100.0)
        analyst_mu_daily = math.log(factor_annual) / 252.0
        out[i] = (1 - w) * float(hist_mu[i]) + w * np.float32(analyst_mu_daily)
    return out


def _capm_yahoo_mu(
    log_returns: pd.DataFrame,
    stock_ids: list[str],
    hist_mu: np.ndarray,
    yahoo_betas: dict[str, float],
    stock_currencies: dict[str, str],
    market_log_returns: dict[str, pd.Series],
    rf_annual: float,
    market_return_annual: float,
) -> np.ndarray:
    """CAPM mit β aus Yahoo statt aus historischer Kovarianz.

    Fallback pro Stock, wenn yahoo-β nicht vorhanden:
    - falls Markt-Reihe verfügbar → schätze β historisch (wie ``_capm_mu``)
    - sonst → historischer μ
    """
    rf_daily = math.log(max(1e-6, 1.0 + rf_annual)) / 252.0
    mu_market_daily = math.log(max(1e-6, 1.0 + market_return_annual)) / 252.0
    excess = mu_market_daily - rf_daily

    out = np.full(len(stock_ids), rf_daily, dtype=np.float32)
    for i, sid in enumerate(stock_ids):
        beta = yahoo_betas.get(sid)
        if beta is not None and np.isfinite(beta):
            out[i] = np.float32(rf_daily + float(beta) * excess)
            continue
        # Fallback: hist-β über Markt-Reihe, sonst hist-μ
        ccy = stock_currencies.get(sid)
        market_series = market_log_returns.get(ccy) if ccy else None
        if market_series is None or market_series.empty:
            out[i] = hist_mu[i]
            continue
        asset = log_returns[sid].dropna()
        common = asset.index.intersection(market_series.index)
        if len(common) < 20:
            out[i] = hist_mu[i]
            continue
        a = asset.loc[common].to_numpy()
        m = market_series.loc[common].to_numpy()
        var_m = float(np.var(m))
        if var_m <= 0:
            out[i] = hist_mu[i]
            continue
        cov_am = float(np.mean((a - a.mean()) * (m - m.mean())))
        beta_hist = cov_am / var_m
        out[i] = np.float32(rf_daily + beta_hist * excess)
    return out


def _capm_mu(
    log_returns: pd.DataFrame,
    stock_ids: list[str],
    hist_mu: np.ndarray,
    stock_currencies: dict[str, str],
    market_log_returns: dict[str, pd.Series],
    rf_annual: float,
    market_return_annual: float,
) -> np.ndarray:
    """CAPM: μᵢ = rf_daily + βᵢ·(μ_m_daily − rf_daily), β EUR-basiert."""
    rf_daily = math.log(max(1e-6, 1.0 + rf_annual)) / 252.0
    mu_market_daily = math.log(max(1e-6, 1.0 + market_return_annual)) / 252.0
    excess = mu_market_daily - rf_daily

    out = np.full(len(stock_ids), rf_daily, dtype=np.float32)
    for i, sid in enumerate(stock_ids):
        ccy = stock_currencies.get(sid)
        market_series = market_log_returns.get(ccy) if ccy else None
        if market_series is None or market_series.empty:
            # Markt-Reihe nicht verfügbar → konservativer Fallback: historisch
            out[i] = hist_mu[i]
            continue
        asset = log_returns[sid].dropna()
        common = asset.index.intersection(market_series.index)
        if len(common) < 20:                       # zu wenig gemeinsame Daten
            out[i] = hist_mu[i]
            continue
        a = asset.loc[common].to_numpy()
        m = market_series.loc[common].to_numpy()
        var_m = float(np.var(m))
        if var_m <= 0:
            out[i] = hist_mu[i]
            continue
        cov_am = float(np.mean((a - a.mean()) * (m - m.mean())))
        beta = cov_am / var_m
        out[i] = np.float32(rf_daily + beta * excess)
    return out
