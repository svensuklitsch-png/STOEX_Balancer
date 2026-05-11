from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core import storage

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


class EstimateIn(BaseModel):
    growth_pct: float
    source: str = Field(min_length=1, max_length=200)


class Estimate(EstimateIn):
    id: str
    date: str  # ISO-Date (YYYY-MM-DD), automatisch gesetzt


@router.get("")
def get_stocks() -> dict:
    return storage.read_json("stocks.json", default={"tree": []})


def _find_stock(tree: list, stock_id: str) -> Optional[dict]:
    for n in tree:
        if n.get("type") == "stock" and n.get("id") == stock_id:
            return n
        if n.get("type") == "group":
            found = _find_stock(n.get("children", []), stock_id)
            if found:
                return found
    return None


def _new_estimate_id() -> str:
    import secrets

    return f"est_{secrets.token_hex(4)}"


@router.post("/{stock_id}/estimates", status_code=201)
def add_estimate(stock_id: str, body: EstimateIn) -> dict:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = _find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock_id '{stock_id}' nicht gefunden")

    est = Estimate(id=_new_estimate_id(), date=date.today().isoformat(), **body.model_dump())
    stock.setdefault("analyst_estimates", []).append(est.model_dump())
    storage.write_json("stocks.json", doc)
    return est.model_dump()


@router.delete("/{stock_id}/estimates/{est_id}", status_code=204)
def delete_estimate(stock_id: str, est_id: str) -> None:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = _find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock_id '{stock_id}' nicht gefunden")

    before = len(stock.get("analyst_estimates", []))
    stock["analyst_estimates"] = [e for e in stock.get("analyst_estimates", []) if e.get("id") != est_id]
    if len(stock["analyst_estimates"]) == before:
        raise HTTPException(status_code=404, detail=f"estimate '{est_id}' nicht gefunden")
    storage.write_json("stocks.json", doc)
