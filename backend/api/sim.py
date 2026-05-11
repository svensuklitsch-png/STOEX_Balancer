from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.core import storage
from backend.sim import historical
from backend.sim.selection import resolve

router = APIRouter(prefix="/api/sim", tags=["sim"])


class Selection(BaseModel):
    scope: Literal["portfolio", "batches", "stocks"] = "portfolio"
    ids: Optional[list[str]] = None


class HistoricalRequest(BaseModel):
    selection: Selection = Field(default_factory=Selection)
    window_years: int = Field(default=5, ge=1, le=20)


@router.post("/historical")
def sim_historical(req: HistoricalRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    result = historical.compute(holdings, window_years=req.window_years)

    return {
        "dates": result.series.dates,
        "values_eur": result.series.values_eur,
        "metrics": {
            "start_value": result.metrics.start_value,
            "end_value": result.metrics.end_value,
            "total_return_pct": result.metrics.total_return_pct,
            "annualized_return_pct": result.metrics.annualized_return_pct,
            "volatility_pct": result.metrics.volatility_pct,
            "max_drawdown_pct": result.metrics.max_drawdown_pct,
            "days": result.metrics.days,
        },
        "tickers_used": result.tickers_used,
        "missing_tickers": result.missing_tickers,
        "selection": req.selection.model_dump(),
        "window_years": req.window_years,
    }
