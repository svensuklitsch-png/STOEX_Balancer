"""API für Fundamentaldaten (KGV, ROE, Marktkap, …).

- GET    /api/fundamentals               → letzter gecachter Stand (alle Tickers)
- POST   /api/fundamentals/refresh       → alle Holdings im Portfolio refreshen
- POST   /api/fundamentals/refresh/{id}  → einzelne Aktie refreshen
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.core import fundamentals, storage

router = APIRouter(prefix="/api/fundamentals", tags=["fundamentals"])


def _portfolio_tickers() -> dict[str, str]:
    """stock_id → ticker für alle Holdings im Portfolio."""
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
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
    """Refreshed alle Holdings im aktuellen Portfolio."""
    tickers = list(set(_portfolio_tickers().values()))
    fetched = fundamentals.refresh(tickers)
    # Antwort: kompletter Cache-Stand inkl. eventuell schon vorhandener Tickers,
    # damit der Client nicht zweimal laden muss.
    return {
        "fundamentals": _serialize(fundamentals.latest_cached()),
        "refreshed_count": len(fetched),
        "requested_count": len(tickers),
    }


@router.post("/refresh/{stock_id}")
def refresh_one(stock_id: str) -> dict:
    ticker = _find_stock_ticker(stock_id)
    if ticker is None:
        raise HTTPException(status_code=404, detail=f"stock '{stock_id}' nicht gefunden")
    fetched = fundamentals.refresh([ticker])
    if not fetched:
        raise HTTPException(status_code=502, detail=f"yfinance lieferte keine Daten fuer '{ticker}'")
    f = fetched[ticker]
    return {"ticker": ticker, "ts": f.ts, "data": f.data}
