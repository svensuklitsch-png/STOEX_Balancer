from __future__ import annotations

from typing import Optional

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.core import portfolios as portfolios_store, storage
from backend.sim import historical
from backend.sim.selection import resolve

router = APIRouter(prefix="/api/correlation", tags=["correlation"])


class CorrelationRequest(BaseModel):
    window_years: int = Field(default=3, ge=1, le=20)
    stock_ids: Optional[list[str]] = None  # None = alle Portfolio-Stocks


def _empty(error: str, missing: list[str] | None = None) -> dict:
    return {"labels": [], "stock_info": [], "matrix": [], "window_years": 0,
            "n_days": 0, "missing_tickers": missing or [], "error": error}


def _index_stocks_meta(stocks_doc: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}

    def walk(nodes: list) -> None:
        for n in nodes:
            if n.get("type") == "stock":
                out[n["id"]] = {"name": n.get("name", ""), "ticker": n.get("ticker", "")}
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return out


def _index_batch_membership(portfolio: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for batch in portfolio.get("batches", []):
        for h in batch.get("holdings", []):
            out[h["stock_id"]] = {"batch_id": batch["id"], "batch_name": batch.get("name", "")}
    return out


@router.post("")
def compute_correlation(req: CorrelationRequest) -> dict:
    portfolio = portfolios_store.read_active()
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    all_holdings = resolve({"scope": "portfolio"}, portfolio, stocks_doc)

    # Deduplizieren (Move-Semantik garantiert Eindeutigkeit, aber sicher ist sicher)
    seen: set[str] = set()
    unique: list = []
    for h in all_holdings:
        if h.stock_id not in seen:
            seen.add(h.stock_id)
            unique.append(h)

    if req.stock_ids is not None:
        id_set = set(req.stock_ids)
        holdings = [h for h in unique if h.stock_id in id_set]
    else:
        holdings = unique

    if len(holdings) < 2:
        return _empty("Mindestens 2 Titel benötigt.")

    df, tickers_used, missing = historical.fetch_eur_series_per_holding(holdings, req.window_years)

    if df.empty or df.shape[1] < 2:
        return _empty("Nicht genug historische Daten.", missing)

    log_returns = np.log(df.replace(0.0, np.nan)).diff().dropna()

    if len(log_returns) < 30:
        return _empty(f"Zu wenig Handelstage ({len(log_returns)}, Minimum 30).", missing)

    corr_df = log_returns.corr()

    stock_meta = _index_stocks_meta(stocks_doc)
    batch_mem = _index_batch_membership(portfolio)

    stock_info = []
    for sid in corr_df.columns:
        meta = stock_meta.get(sid, {})
        batch = batch_mem.get(sid, {})
        h = next((x for x in holdings if x.stock_id == sid), None)
        stock_info.append({
            "stock_id": sid,
            "ticker": h.ticker if h else sid,
            "name": meta.get("name", sid),
            "batch_id": batch.get("batch_id"),
            "batch_name": batch.get("batch_name"),
        })

    raw = corr_df.values.tolist()
    matrix = [
        [None if (isinstance(v, float) and v != v) else round(float(v), 4) for v in row]
        for row in raw
    ]

    return {
        "labels": [s["ticker"] for s in stock_info],
        "stock_info": stock_info,
        "matrix": matrix,
        "window_years": req.window_years,
        "n_days": int(len(log_returns)),
        "missing_tickers": missing,
        "error": None,
    }
