"""Drift-Modelle: liefern den μ-Vektor (n_assets,) für die Forward-Sim.

Modi (Phase 6e.1 — Skeleton; CAPM kommt in 6e.2):

- ``historical``     μᵢ = mean(log_returns_i)                                 [Status Quo]
- ``zero``           μᵢ = 0
- ``analyst``        μᵢ = log(1 + ann_pct/100) / 252  (Fallback historical, falls keine Schätzung)
- ``analyst_blend``  μᵢ = (1−w)·hist + w·analyst   [Status Quo des Combined-Tabs]
- ``capm``           μᵢ = rf + βᵢ·(μ_market − rf)    → kommt in Phase 6e.2

``analyst_growth`` ist ein Dict ``{stock_id: annual_pct}``. Aktien ohne Schätzung
fallen automatisch auf ihr historisches μ zurück.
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
) -> np.ndarray:
    """μ-Vektor (n_assets,), Reihenfolge = ``log_returns.columns``, dtype=float32."""
    stock_ids = list(log_returns.columns)
    hist_mu = log_returns.mean().to_numpy().astype(np.float32)
    mode = choice.drift

    if mode == "historical":
        return hist_mu
    if mode == "zero":
        return np.zeros_like(hist_mu)
    if mode == "analyst":
        return _analyst_mu(hist_mu, stock_ids, analyst_growth or {}, weight=1.0)
    if mode == "analyst_blend":
        return _analyst_mu(hist_mu, stock_ids, analyst_growth or {},
                           weight=float(choice.analyst_weight))
    if mode == "capm":
        raise ValueError("CAPM-Drift kommt in Phase 6e.2.")
    raise ValueError(f"Unbekannter Drift-Modus: {mode}")


def _analyst_mu(
    hist_mu: np.ndarray,
    stock_ids: list[str],
    analyst_growth: dict[str, float],
    weight: float,
) -> np.ndarray:
    w = max(0.0, min(1.0, weight))
    out = hist_mu.copy()
    for i, sid in enumerate(stock_ids):
        annual_pct = analyst_growth.get(sid)
        if annual_pct is None:
            continue  # keine Schätzung → bleib bei hist_mu
        factor_annual = max(1e-6, 1.0 + annual_pct / 100.0)
        analyst_mu_daily = math.log(factor_annual) / 252.0
        out[i] = (1 - w) * float(hist_mu[i]) + w * np.float32(analyst_mu_daily)
    return out
