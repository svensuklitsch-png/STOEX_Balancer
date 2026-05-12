"""ModelChoice: Auswahl der drei Sim-Achsen + Parameter.

Default = aktueller Status Quo (historical / normal / constant).
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

DriftMode = Literal["historical", "analyst", "analyst_blend", "capm", "capm_yahoo", "zero"]
DistributionMode = Literal["normal", "student_t", "bootstrap"]
VolatilityMode = Literal["constant", "ewma"]


# Markt-Indizes pro Native-Currency für CAPM (kommt in 6e.2 zum Tragen).
DEFAULT_MARKET_TICKERS: dict[str, str] = {
    "USD": "^GSPC",       # S&P 500
    "EUR": "^STOXX50E",   # Euro Stoxx 50
    "GBP": "^FTSE",       # FTSE 100
    "CHF": "^SSMI",       # Swiss Market Index
    "JPY": "^N225",       # Nikkei 225
    "CAD": "^GSPTSE",     # S&P/TSX
    "AUD": "^AXJO",       # ASX 200
}


class ModelChoice(BaseModel):
    """Wahl der drei Sim-Achsen + alle Parameter. Alle Felder optional."""

    drift: DriftMode = "historical"
    distribution: DistributionMode = "normal"
    volatility: VolatilityMode = "constant"

    # --- Drift-Parameter ---
    analyst_weight: float = Field(default=0.5, ge=0.0, le=1.0,
                                   description="Blend-Gewicht für analyst_blend (0..1).")
    capm_rf: float = Field(default=0.02, ge=-0.05, le=0.20,
                            description="Risk-free Rate p.a. (z. B. 0.02 = 2 %).")
    capm_market_return: float = Field(default=0.07, ge=-0.20, le=0.50,
                                       description="Erwartete Marktrendite p.a.")
    capm_market_tickers: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_MARKET_TICKERS),
        description="Markt-Index-Ticker pro Native-Currency (für β-Schätzung).",
    )

    # --- Distribution-Parameter ---
    student_t_df: float = Field(default=5.0, gt=2.0, le=50.0,
                                 description="Freiheitsgrade ν der Student-t-Verteilung.")
    bootstrap_block_size: int = Field(default=5, ge=1, le=60,
                                       description="Blockgröße in Handelstagen für Block-Bootstrap.")

    # --- Volatility-Parameter ---
    ewma_lambda: float = Field(default=0.94, gt=0.5, lt=1.0,
                                description="EWMA-Decay (RiskMetrics: 0.94 für Daily).")


DEFAULT_MODELS = ModelChoice()


class ModelOverride(BaseModel):
    """Pro-Stock-Override fürs Drift-Modell (in stocks.json).

    Nur Drift wird per Stock überschrieben — Distribution/Volatility wären pro Asset
    konzeptuell schwierig (Korrelationsstruktur). Die Parameter (rf, market_return,
    analyst_weight) kommen weiterhin aus dem globalen ``ModelChoice``.
    """
    drift: Optional[DriftMode] = None

