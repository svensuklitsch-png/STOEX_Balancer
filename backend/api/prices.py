from __future__ import annotations

from fastapi import APIRouter

from backend.core import pricing, storage

router = APIRouter(prefix="/api/prices", tags=["prices"])


def _stocks_in_portfolio() -> dict[str, tuple[str, str]]:
    """stock_id -> (ticker, currency) für alle Holdings in allen Batches."""
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    # Featurebaum flach: stock_id -> {ticker, currency}
    meta: dict[str, tuple[str, str]] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                meta[n["id"]] = (n["ticker"], n["currency"])
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))

    needed: dict[str, tuple[str, str]] = {}
    for b in portfolio.get("batches", []):
        for h in b.get("holdings", []):
            sid = h["stock_id"]
            if sid in meta:
                needed[sid] = meta[sid]
    return needed


def _serialize(result: pricing.RefreshResult) -> dict:
    return {
        "prices": {
            t: {"price": q.price, "currency": q.currency, "eur_price": q.eur_price, "ts": q.ts}
            for t, q in result.quotes.items()
        },
        "fx": result.fx,
        "as_of": result.as_of,
    }


@router.post("/refresh")
def refresh_prices() -> dict:
    needed = _stocks_in_portfolio()
    result = pricing.refresh(needed)
    return _serialize(result)


@router.get("")
def get_cached_prices() -> dict:
    cached = pricing.latest_cached()
    # Trenne FX-Pseudo-Ticker (EURUSD=X etc.) von Stocks
    fx: dict[str, float] = {"EUR": 1.0}
    quotes_native: dict[str, pricing.Quote] = {}
    for ticker, q in cached.items():
        if ticker.startswith("EUR") and ticker.endswith("=X"):
            ccy = ticker[3:-2]
            fx[ccy] = q.price
        else:
            quotes_native[ticker] = q

    # eur_price im Cache war nur Platzhalter; jetzt mit aktuellem FX rechnen
    prices_out: dict[str, dict] = {}
    as_of = ""
    for ticker, q in quotes_native.items():
        rate = fx.get(q.currency)
        eur = q.price / rate if rate else q.price
        prices_out[ticker] = {"price": q.price, "currency": q.currency, "eur_price": eur, "ts": q.ts}
        if q.ts > as_of:
            as_of = q.ts

    return {"prices": prices_out, "fx": fx, "as_of": as_of}
