"""Volatilitäts-Modelle für die Forward-Sim.

Liefert einen Skalierungs-Tensor (horizon_days, n_assets), mit dem die
korrelierten Schocks multipliziert werden:

    dlog_t = mu + shocks_t * vol_scale_t

Bei ``constant`` ist der Tensor überall 1.0 — die historische Vol steckt bereits
in der Cholesky-Zerlegung der Kovarianzmatrix.

Bei ``ewma`` skalieren wir die Schocks pro Asset um den Faktor

    σ_ewma(heute) / σ_hist

— also: wenn der jüngste Markt ruhiger ist als der historische Schnitt, kommt
weniger Vol durch (scale < 1); bei aktuell turbulenter Phase mehr (scale > 1).
Der Tensor ist über den Horizont konstant — wir projizieren die heute-aktuelle
EWMA-σ in die Zukunft, ohne sie weiter zu modulieren.

Modi:

- ``constant``  Skalierung = 1.0 überall                        [Status Quo]
- ``ewma``      σ²_t = λ·σ²_{t-1} + (1−λ)·r²_{t-1} rekursiv aus Historie;
                Skalierung = σ_ewma(heute) / σ_hist konstant über den Horizont.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.sim.models.choice import ModelChoice

_EWMA_INIT_DAYS = 20   # Init-Fenster für σ²_0


def compute_vol_scale(
    log_returns: pd.DataFrame,
    horizon_days: int,
    choice: ModelChoice,
) -> np.ndarray:
    """Skalierungs-Tensor (horizon_days, n_assets), float32."""
    n_assets = log_returns.shape[1]
    mode = choice.volatility

    if mode == "constant":
        return np.ones((horizon_days, n_assets), dtype=np.float32)

    if mode == "ewma":
        lam = float(choice.ewma_lambda)
        if not (0.0 < lam < 1.0):
            raise ValueError(f"ewma_lambda muss in (0, 1) liegen (war {lam}).")
        log_array = log_returns.to_numpy().astype(np.float64)   # 64-bit für Rekursion-Stabilität
        T = log_array.shape[0]
        if T < _EWMA_INIT_DAYS + 5:
            raise ValueError(
                f"EWMA braucht mindestens {_EWMA_INIT_DAYS + 5} Tage Historie (vorhanden: {T})."
            )
        # σ²_0 aus dem Init-Fenster
        sigma2 = np.var(log_array[:_EWMA_INIT_DAYS], axis=0)    # (n,)
        sigma2 = np.maximum(sigma2, 1e-12)
        # Rekursion mit r_{t-1}² → σ²_t (wir verwenden gestern's Return für heute's σ)
        for t in range(_EWMA_INIT_DAYS, T):
            r = log_array[t - 1]
            sigma2 = lam * sigma2 + (1.0 - lam) * (r ** 2)

        sigma_today = np.sqrt(np.maximum(sigma2, 1e-12))         # (n,)
        sigma_hist = log_array.std(axis=0)                        # (n,)
        scale_assets = (sigma_today / np.maximum(sigma_hist, 1e-12)).astype(np.float32)
        # konstant über Horizont
        out = np.broadcast_to(scale_assets, (horizon_days, n_assets))
        return np.asarray(out, dtype=np.float32).copy()

    raise ValueError(f"Unbekannter Vol-Modus: {mode}")
