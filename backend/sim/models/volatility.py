"""Volatilitäts-Modelle für die Forward-Sim.

Liefert einen Skalierungs-Tensor (horizon_days, n_assets), mit dem die
korrelierten Schocks multipliziert werden:

    dlog_t = mu + shocks_t * vol_scale_t

Bei ``constant`` ist der Tensor überall 1.0 — die historische Vol steckt bereits
in der Cholesky-Zerlegung der Kovarianzmatrix. Bei dynamischen Vol-Modellen
moduliert dieser Tensor die Schocks tag- und assetweise um den Faktor
σ_modell(t) / σ_historisch.

Modi (Phase 6e.1 — Skeleton):

- ``constant``  Skalierung = 1.0 überall                        [Status Quo]
- ``ewma``      → kommt in Phase 6e.4 (RiskMetrics, λ=0.94)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.sim.models.choice import ModelChoice


def compute_vol_scale(
    log_returns: pd.DataFrame,
    horizon_days: int,
    choice: ModelChoice,
) -> np.ndarray:
    """Skalierungs-Tensor (horizon_days, n_assets), float32. Default = 1.0."""
    n_assets = log_returns.shape[1]
    mode = choice.volatility

    if mode == "constant":
        return np.ones((horizon_days, n_assets), dtype=np.float32)
    if mode == "ewma":
        raise ValueError("EWMA-Volatilität kommt in Phase 6e.4.")
    raise ValueError(f"Unbekannter Vol-Modus: {mode}")
