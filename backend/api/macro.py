"""API-Router für Makroökonomische Indikatoren."""

from __future__ import annotations

from fastapi import APIRouter, Query

from backend.core import macro

router = APIRouter(prefix="/api/macro", tags=["macro"])


@router.get("/indicators")
def get_macro_indicators(force_refresh: bool = Query(False)) -> dict:
    """Liefert Misery Index, CPI, Financial Stress, Yield Curve, HY Spread,
    UMich Sentiment und DXY — jeweils mit Sparkline (24 Punkte) und
    10-Jahres-Historie für den Detail-Chart.

    Cache: 4 h (tägliche Serien) / 24 h (monatliche). ``force_refresh=true``
    leert den Cache vollständig.
    """
    return macro.get_indicators(force_refresh=force_refresh)
