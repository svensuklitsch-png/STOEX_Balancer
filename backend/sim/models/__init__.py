"""Wählbare Sim-Modelle: Drift, Schock-Verteilung, Volatilität.

Die drei Achsen sind orthogonal. ModelChoice trägt die Auswahl + Parameter,
die compute-Funktionen pro Modul liefern die jeweilige Komponente:

    mu      = drift.compute_mu(log_returns, choice, analyst_growth)
    shocks  = distribution.generate_correlated_shocks(rng, paths, days, log_returns, L, choice)
    vol     = volatility.compute_vol_scale(log_returns, horizon_days, choice)

Verbunden in montecarlo.compute():

    dlog_t = mu + shocks_t * vol_t
"""

from backend.sim.models.choice import ModelChoice, ModelOverride, DEFAULT_MODELS
from backend.sim.models import drift, distribution, volatility

__all__ = ["ModelChoice", "ModelOverride", "DEFAULT_MODELS",
           "drift", "distribution", "volatility"]
