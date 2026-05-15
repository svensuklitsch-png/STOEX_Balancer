"""API für Marktindikatoren (Fear & Greed, VIX, Indizes)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from backend.core import market

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/indicators")
def get_indicators(force_refresh: bool = Query(False)) -> dict:
    """Liefert alle Marktindikatoren mit 15-min TTL-Cache pro Quelle.

    ``force_refresh=true`` umgeht den Cache. Bei Fehlern einer einzelnen
    Quelle bleibt der vorige gecachte Wert (mit ``stale=true``) erhalten.
    """
    return market.get_indicators(force_refresh=force_refresh)
