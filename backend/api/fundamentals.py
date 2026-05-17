"""API für Fundamentaldaten (KGV, ROE, Marktkap, …).

- GET    /api/fundamentals               → letzter gecachter Stand (alle Tickers)
- POST   /api/fundamentals/refresh       → alle Holdings im Portfolio refreshen
- POST   /api/fundamentals/refresh/{id}  → einzelne Aktie refreshen
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException

from backend.core import fundamentals, portfolios as portfolios_store, pricing, storage, stocks_tree

router = APIRouter(prefix="/api/fundamentals", tags=["fundamentals"])

# Stable Estimate-ID pro Stock, damit Re-Refresh den existierenden Yahoo-Estimate
# updated statt neue zu erzeugen.
def _yahoo_estimate_id(stock_id: str) -> str:
    return f"est_yahoo_{stock_id}"


# Yahoo-Targets sind manchmal absurd (5000 %+); wir akzeptieren nur plausible Range.
_MAX_IMPLIED_GROWTH = 500.0
_MIN_IMPLIED_GROWTH = -90.0
YAHOO_SOURCE = "Yahoo Analysten-Konsens"


def _portfolio_tickers() -> dict[str, str]:
    """stock_id → ticker für alle Holdings im aktiven Portfolio."""
    portfolio = portfolios_store.read_active()
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    meta: dict[str, str] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                meta[n["id"]] = n["ticker"]
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))

    out: dict[str, str] = {}
    for b in portfolio.get("batches", []):
        for h in b.get("holdings", []):
            sid = h["stock_id"]
            if sid in meta:
                out[sid] = meta[sid]
    return out


def _find_stock_ticker(stock_id: str) -> str | None:
    doc = storage.read_json("stocks.json", default={"tree": []})

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock" and n.get("id") == stock_id:
                return n.get("ticker")
            if n.get("type") == "group":
                found = walk(n.get("children", []))
                if found:
                    return found
        return None

    return walk(doc.get("tree", []))


def _upsert_yahoo_estimates(
    stocks_doc: dict,
    fetched: dict[str, fundamentals.Fundamentals],
    ticker_to_stock_ids: dict[str, list[str]],
    cached_prices: dict[str, pricing.Quote],
) -> int:
    """Schreibt implied Growth pro Stock als Yahoo-Estimate in stocks.json.

    implied_growth_pct = (targetMeanPrice / current_native_price - 1) * 100

    Returns: Anzahl Stocks, fuer die ein Estimate geschrieben wurde.
    """
    today = date.today().isoformat()
    count = 0

    for ticker, f in fetched.items():
        target = f.data.get("target_mean_price")
        if target is None or not isinstance(target, (int, float)) or target <= 0:
            continue
        quote = cached_prices.get(ticker)
        if not quote or quote.price <= 0:
            continue
        implied_pct = (float(target) / float(quote.price) - 1.0) * 100.0
        if not (_MIN_IMPLIED_GROWTH < implied_pct < _MAX_IMPLIED_GROWTH):
            continue

        for stock_id in ticker_to_stock_ids.get(ticker, []):
            stock = stocks_tree.find_stock(stocks_doc["tree"], stock_id)
            if not stock:
                continue
            est_id = _yahoo_estimate_id(stock_id)
            estimates = stock.setdefault("analyst_estimates", [])
            existing = next((e for e in estimates if e.get("id") == est_id), None)
            if existing:
                existing["growth_pct"] = round(implied_pct, 2)
                existing["date"] = today
                existing["source"] = YAHOO_SOURCE
            else:
                estimates.append({
                    "id": est_id,
                    "date": today,
                    "growth_pct": round(implied_pct, 2),
                    "source": YAHOO_SOURCE,
                })
            count += 1
    return count


def _ticker_to_stock_ids(stocks_doc: dict) -> dict[str, list[str]]:
    """Mehrere stock_ids koennen denselben Ticker haben (selten, aber moeglich)."""
    out: dict[str, list[str]] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                out.setdefault(n["ticker"], []).append(n["id"])
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return out


def _serialize(items: dict[str, fundamentals.Fundamentals]) -> dict:
    return {
        ticker: {"ts": f.ts, "data": f.data}
        for ticker, f in items.items()
    }


@router.get("")
def get_cached() -> dict:
    """Letzten gecachten Stand aller Tickers (kein Refresh)."""
    return {"fundamentals": _serialize(fundamentals.latest_cached())}


@router.post("/refresh")
def refresh_portfolio() -> dict:
    """Refreshed alle Holdings im aktuellen Portfolio + traegt Yahoo-Konsens-Wachstum
    als Estimate in stocks.json ein (id stable pro Stock)."""
    tickers = list(set(_portfolio_tickers().values()))
    fetched = fundamentals.refresh(tickers)

    # Yahoo-Konsens als Estimate (implied growth aus targetMeanPrice / currentPrice)
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    ticker_to_ids = _ticker_to_stock_ids(stocks_doc)
    cached_prices = pricing.latest_cached()
    yahoo_count = _upsert_yahoo_estimates(stocks_doc, fetched, ticker_to_ids, cached_prices)
    if yahoo_count > 0:
        storage.write_json("stocks.json", stocks_doc)

    return {
        "fundamentals": _serialize(fundamentals.latest_cached()),
        "refreshed_count": len(fetched),
        "requested_count": len(tickers),
        "yahoo_estimates_count": yahoo_count,
    }


@router.post("/refresh/{stock_id}")
def refresh_one(stock_id: str) -> dict:
    ticker = _find_stock_ticker(stock_id)
    if ticker is None:
        raise HTTPException(status_code=404, detail=f"stock '{stock_id}' nicht gefunden")
    fetched = fundamentals.refresh([ticker])
    if not fetched:
        raise HTTPException(status_code=502, detail=f"yfinance lieferte keine Daten fuer '{ticker}'")

    # Yahoo-Konsens-Estimate auch hier eintragen
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    cached_prices = pricing.latest_cached()
    _upsert_yahoo_estimates(stocks_doc, fetched, {ticker: [stock_id]}, cached_prices)
    storage.write_json("stocks.json", stocks_doc)

    f = fetched[ticker]
    return {"ticker": ticker, "ts": f.ts, "data": f.data}
