"""Schock-Verteilungen für die Forward-Sim.

Liefert *korrelierte* log-Schocks der Form (n_paths, horizon_days, n_assets).
Die Funktion bekommt die Cholesky-Matrix L der historischen Kovarianz, damit
die korrekte Korrelation berücksichtigt wird (bei Normal/Student-t).

Modi:

- ``normal``      Z ~ N(0, I); shocks = Z @ Lᵀ                                [Status Quo]
- ``student_t``   Z ~ t_ν(0, I), standardisiert auf Var=1; shocks = Z @ Lᵀ
                  Fat Tails: bei ν=5 sind Schwanz-Quantile (~3σ) etwa doppelt
                  so wahrscheinlich wie unter Normal — bildet Krisen realistischer ab.
- ``bootstrap``   Block-Sampling ganzer Returns-Zeilen aus der Historie;
                  Korrelation kommt natuerlich aus den historischen Tagen.
                  Mittelwert wird abgezogen, weil mu separat addiert wird.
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
        df = float(choice.student_t_df)
        if df <= 2.0:
            raise ValueError(f"student_t_df muss > 2 sein (war {df}); Varianz waere unendlich.")
        Z = rng.standard_t(df, size=(n_paths, horizon_days, n_assets)).astype(np.float32)
        # Standard-t hat Varianz ν/(ν-2). Skalieren auf Var=1, damit die Cholesky
        # die korrekte Gesamt-Varianz Σ produziert (analog zu Normal).
        std_scale = np.sqrt(df / (df - 2.0)).astype(np.float32)
        Z = Z / std_scale
        return Z @ L.T.astype(np.float32)

    if mode == "bootstrap":
        block_size = max(1, int(choice.bootstrap_block_size))
        log_array = log_returns.to_numpy().astype(np.float32)     # (T, n)
        T = log_array.shape[0]
        max_start = T - block_size + 1
        if max_start < 1:
            raise ValueError(
                f"Historie ({T} Tage) zu kurz fuer Block-Bootstrap mit block_size={block_size}."
            )
        # Wieviele Blöcke brauchen wir pro Pfad, um horizon_days abzudecken?
        n_blocks = (horizon_days + block_size - 1) // block_size
        starts = rng.integers(0, max_start, size=(n_paths, n_blocks))         # (paths, blocks)
        offsets = np.arange(block_size, dtype=np.int64)                        # (block_size,)
        idx = starts[:, :, None] + offsets[None, None, :]                      # (paths, blocks, bs)
        idx_flat = idx.reshape(n_paths, -1)[:, :horizon_days]                  # (paths, horizon)
        out = log_array[idx_flat]                                              # (paths, horizon, n)
        # Mittelwert pro Asset abziehen — mu wird separat addiert (sonst doppelt).
        mu_hist = log_array.mean(axis=0).astype(np.float32)
        out = out - mu_hist[None, None, :]
        return out

    raise ValueError(f"Unbekannte Verteilung: {mode}")
