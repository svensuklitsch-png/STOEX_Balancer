"""Selection → konkrete Holdings (stock_id, qty, ticker, currency).

Selection-Schema:
- {scope: "portfolio"}                    → alle Holdings aller Batches
- {scope: "batches", ids: ["b1", ...]}    → Holdings dieser Batches
- {scope: "stocks",  ids: ["stk_x", ...]} → diese Einzeltitel (sofern im Portfolio)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ResolvedHolding:
    stock_id: str
    ticker: str
    currency: str
    quantity: float


def _index_stocks(stocks_doc: dict) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                out[n["id"]] = (n["ticker"], n["currency"])
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return out


def resolve(
    selection: dict,
    portfolio: dict,
    stocks_doc: dict,
) -> list[ResolvedHolding]:
    scope = selection.get("scope", "portfolio")
    ids: Optional[list[str]] = selection.get("ids")
    meta = _index_stocks(stocks_doc)

    out: list[ResolvedHolding] = []
    for batch in portfolio.get("batches", []):
        if scope == "batches" and batch["id"] not in (ids or []):
            continue
        for h in batch.get("holdings", []):
            sid = h["stock_id"]
            if scope == "stocks" and sid not in (ids or []):
                continue
            if sid not in meta:
                continue
            ticker, ccy = meta[sid]
            qty = float(h.get("quantity", 0))
            if qty <= 0:
                continue
            out.append(ResolvedHolding(stock_id=sid, ticker=ticker, currency=ccy, quantity=qty))
    return out
