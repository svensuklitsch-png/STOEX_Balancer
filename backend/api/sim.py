from __future__ import annotations

from typing import Dict, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.core import storage
from backend.sim import historical, montecarlo, scenario as scenario_sim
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


class ScenarioConfigInput(BaseModel):
    """Pro Szenario: ob aktiv, Skala (0..2 = 0..200%), Dauer in Tagen, Start-Offset in Tagen."""
    id: str
    scale: float = Field(default=1.0, ge=0.0, le=2.0)
    duration_days: int = Field(default=90, ge=0, le=20 * 252)
    offset_days: int = Field(default=0, ge=0, le=20 * 252)


class ScenarioSimRequest(MonteCarloRequest):
    scenarios: list[ScenarioConfigInput] = Field(default_factory=list)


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


@router.post("/scenario")
def sim_scenario(req: ScenarioSimRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    scenario_doc = storage.read_json("scenarios.json", default={"scenarios": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    horizon_days = req.horizon_years * 252

    holdings_by_batch: dict[str, list[str]] = {
        b["id"]: [h["stock_id"] for h in b.get("holdings", [])]
        for b in portfolio.get("batches", [])
    }
    configs = [
        scenario_sim.ScenarioConfig(
            id=c.id, scale=c.scale, duration_days=c.duration_days, offset_days=c.offset_days
        )
        for c in req.scenarios
    ]
    result = scenario_sim.compute(
        holdings=holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        scenario_doc=scenario_doc,
        configs=configs,
        holdings_by_batch=holdings_by_batch,
        history_window_years=req.history_window_years,
        seed=req.seed,
    )
    out = _serialize_mc(result, req)
    out["scenarios"] = [c.model_dump() for c in req.scenarios]
    return out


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
