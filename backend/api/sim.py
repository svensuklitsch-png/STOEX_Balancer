from __future__ import annotations

from typing import Dict, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.core import storage
from backend.sim import historical, montecarlo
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


class MonteCarloRequest(BaseModel):
    selection: Selection = Field(default_factory=Selection)
    horizon_years: int = Field(default=1, ge=1, le=20)
    n_paths: int = Field(default=5000, ge=100, le=20000)
    history_window_years: int = Field(default=5, ge=1, le=20)
    seed: Optional[int] = None


class CombinedRequest(MonteCarloRequest):
    """Wie MC, plus initiale Schocks pro stock_id in Prozent (-100..+200)."""
    shocks: Dict[str, float] = Field(default_factory=dict)


def _serialize_mc(result, req) -> dict:
    return {
        "dates": result.dates,
        "percentiles": result.percentiles,
        "bands": result.bands,
        "sample_paths": result.sample_paths,
        "stats": {
            "start_value": result.stats.start_value,
            "median_end": result.stats.median_end,
            "p5_end": result.stats.p5_end,
            "p25_end": result.stats.p25_end,
            "p75_end": result.stats.p75_end,
            "p95_end": result.stats.p95_end,
            "expected_end": result.stats.expected_end,
            "n_paths": result.stats.n_paths,
            "horizon_days": result.stats.horizon_days,
            "n_history_days": result.stats.n_history_days,
        },
        "tickers_used": result.tickers_used,
        "missing_tickers": result.missing_tickers,
        "selection": req.selection.model_dump(),
        "horizon_years": req.horizon_years,
        "error": result.error,
    }


@router.post("/montecarlo")
def sim_montecarlo(req: MonteCarloRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    horizon_days = req.horizon_years * 252
    result = montecarlo.compute(
        holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        history_window_years=req.history_window_years,
        seed=req.seed,
    )
    return _serialize_mc(result, req)


@router.post("/combined")
def sim_combined(req: CombinedRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    horizon_days = req.horizon_years * 252
    result = montecarlo.compute(
        holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        history_window_years=req.history_window_years,
        seed=req.seed,
        initial_shocks=req.shocks,
    )
    out = _serialize_mc(result, req)
    out["shocks"] = req.shocks
    return out
