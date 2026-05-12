"""Schock-Verteilungen für die Forward-Sim.

Liefert *korrelierte* log-Schocks der Form (n_paths, horizon_days, n_assets).
Die Funktion bekommt die Cholesky-Matrix L der historischen Kovarianz, damit
die korrekte Korrelation berücksichtigt wird.

Modi (Phase 6e.1 — Skeleton):

- ``normal``      Z ~ N(0, I); shocks = Z @ Lᵀ              [Status Quo]
- ``student_t``   → kommt in Phase 6e.3 (Fat Tails)
- ``bootstrap``   → kommt in Phase 6e.3 (Block-Sampling historischer Returns)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.sim.models.choice import ModelChoice


def generate_correlated_shocks(
    rng: np.random.Generator,
    n_paths: int,
    horizon_days: int,
    log_returns: pd.DataFrame,
    L: np.ndarray,
    choice: ModelChoice,
) -> np.ndarray:
    """Korrelierte log-Schocks. shape (n_paths, horizon_days, n_assets), float32."""
    n_assets = log_returns.shape[1]
    mode = choice.distribution

    if mode == "normal":
        Z = rng.standard_normal((n_paths, horizon_days, n_assets)).astype(np.float32)
        return Z @ L.T.astype(np.float32)
    if mode == "student_t":
        raise ValueError("Student-t-Verteilung kommt in Phase 6e.3.")
    if mode == "bootstrap":
        raise ValueError("Bootstrap-Verteilung kommt in Phase 6e.3.")
    raise ValueError(f"Unbekannte Verteilung: {mode}")
