from __future__ import annotations

from typing import Dict, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.core import fundamentals as fundamentals_cache, storage
from backend.sim import historical, montecarlo, scenario as scenario_sim
from backend.sim.models import ModelChoice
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
    models: Optional[ModelChoice] = None
    # Multi-Slot-Modus: bis zu 4 ModelChoices parallel → Pfade gepooled (Ensemble Sampling).
    # Wenn gesetzt und nicht leer, hat es Vorrang vor ``models``.
    model_slots: Optional[list[ModelChoice]] = Field(default=None, max_length=4)


class ScenarioConfigInput(BaseModel):
    """Pro Szenario: ob aktiv, Skala (0..2 = 0..200%), Dauer in Tagen, Start-Offset in Tagen."""
    id: str
    scale: float = Field(default=1.0, ge=0.0, le=2.0)
    duration_days: int = Field(default=90, ge=0, le=20 * 252)
    offset_days: int = Field(default=0, ge=0, le=20 * 252)


class ScenarioSimRequest(MonteCarloRequest):
    scenarios: list[ScenarioConfigInput] = Field(default_factory=list)


class CombinedRequest(MonteCarloRequest):
    """Wie MC, plus drei optionale Inputs (jeder einzeln aktivierbar):

    - shocks: Initiale Schocks pro stock_id (V_0-Multiplikator) - leer = kein Schock
    - scenarios: Liste von Szenario-Configs (zeitvariable Drift) - leer = keine
    - analyst_weight: 0..1 - Legacy-Eingang. Wenn ``models`` nicht gesetzt, wird daraus
                     ``ModelChoice(drift="analyst_blend", analyst_weight=…)`` gebaut.
                     Wenn ``models`` gesetzt ist, hat ``models`` Vorrang.
    """
    shocks: Dict[str, float] = Field(default_factory=dict)
    scenarios: list[ScenarioConfigInput] = Field(default_factory=list)
    analyst_weight: float = Field(default=0.0, ge=0.0, le=1.0)


def _serialize_mc(result, req) -> dict:
    out = {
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
            "var_95_eur": result.stats.var_95_eur,
            "cvar_95_eur": result.stats.cvar_95_eur,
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
    if result.n_slots_used is not None:
        out["n_slots_used"] = result.n_slots_used
        out["slot_median_paths"] = result.slot_median_paths
        out["slot_median_ends"] = result.slot_median_ends
    return out


@router.post("/montecarlo")
def sim_montecarlo(req: MonteCarloRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    horizon_days = req.horizon_years * 252

    # Wenn das Modell analyst[_blend] braucht, Analyst-Wachstum aus stocks.json sammeln.
    analyst_growth = _collect_analyst_growth(
        stocks_doc, holdings, req.models, model_slots=req.model_slots,
    )
    stock_overrides = _collect_drift_overrides(stocks_doc, holdings)
    yahoo_betas = (
        _collect_yahoo_betas(holdings)
        if _needs_yahoo_betas(req.models, req.model_slots, stock_overrides)
        else None
    )

    result = montecarlo.compute(
        holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        history_window_years=req.history_window_years,
        seed=req.seed,
        analyst_growth=analyst_growth,
        models=req.models,
        stock_overrides=stock_overrides,
        model_slots=req.model_slots,
        yahoo_betas=yahoo_betas,
    )
    out = _serialize_mc(result, req)
    if req.models is not None:
        out["models"] = req.models.model_dump()
    if req.model_slots:
        out["model_slots"] = [m.model_dump() for m in req.model_slots]
    if stock_overrides:
        out["stock_overrides"] = stock_overrides
    return out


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
    stock_overrides = _collect_drift_overrides(stocks_doc, holdings)
    analyst_growth = _collect_analyst_growth(stocks_doc, holdings, req.models)
    result = scenario_sim.compute(
        holdings=holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        scenario_doc=scenario_doc,
        configs=configs,
        holdings_by_batch=holdings_by_batch,
        history_window_years=req.history_window_years,
        seed=req.seed,
        models=req.models,
        stock_overrides=stock_overrides,
        analyst_growth=analyst_growth,
    )
    out = _serialize_mc(result, req)
    out["scenarios"] = [c.model_dump() for c in req.scenarios]
    if stock_overrides:
        out["stock_overrides"] = stock_overrides
    return out


@router.post("/combined")
def sim_combined(req: CombinedRequest) -> dict:
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    scenario_doc = storage.read_json("scenarios.json", default={"scenarios": []})

    holdings = resolve(req.selection.model_dump(), portfolio, stocks_doc)
    horizon_days = req.horizon_years * 252

    # Szenarien → zeitvariable Drift pro stock_id
    drift = None
    if req.scenarios:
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
        drift = scenario_sim.build_drift_schedule(
            holdings=holdings,
            scenario_doc=scenario_doc,
            configs=configs,
            holdings_by_batch=holdings_by_batch,
            horizon_days=horizon_days,
        )

    # Analyst-Wachstum: wird gebraucht, wenn (a) explizites models analyst/analyst_blend
    # verlangt, (b) Legacy: analyst_weight > 0 ohne explizites models,
    # oder (c) irgendein model_slots analyst[_blend] verlangt.
    analyst_growth = _collect_analyst_growth(
        stocks_doc, holdings, req.models, req.analyst_weight, model_slots=req.model_slots,
    )
    stock_overrides = _collect_drift_overrides(stocks_doc, holdings)
    yahoo_betas = (
        _collect_yahoo_betas(holdings)
        if _needs_yahoo_betas(req.models, req.model_slots, stock_overrides)
        else None
    )

    result = montecarlo.compute(
        holdings,
        horizon_days=horizon_days,
        n_paths=req.n_paths,
        history_window_years=req.history_window_years,
        seed=req.seed,
        initial_shocks=req.shocks,
        extra_drift_per_day=drift,
        analyst_growth=analyst_growth,
        analyst_weight=req.analyst_weight,
        models=req.models,
        stock_overrides=stock_overrides,
        model_slots=req.model_slots,
        yahoo_betas=yahoo_betas,
    )
    out = _serialize_mc(result, req)
    out["shocks"] = req.shocks
    out["scenarios"] = [c.model_dump() for c in req.scenarios]
    out["analyst_weight"] = req.analyst_weight
    out["analyst_growth_used"] = analyst_growth
    if req.models is not None:
        out["models"] = req.models.model_dump()
    if req.model_slots:
        out["model_slots"] = [m.model_dump() for m in req.model_slots]
    if stock_overrides:
        out["stock_overrides"] = stock_overrides
    return out


def _index_estimates(stocks_doc: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                out[n["id"]] = n.get("analyst_estimates", [])
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return out


def _needs_yahoo_betas(
    models: Optional[ModelChoice],
    model_slots: Optional[list[ModelChoice]],
    stock_overrides: dict[str, str],
) -> bool:
    if models is not None and models.drift == "capm_yahoo":
        return True
    if model_slots and any(s.drift == "capm_yahoo" for s in model_slots):
        return True
    if any(m == "capm_yahoo" for m in stock_overrides.values()):
        return True
    return False


def _collect_yahoo_betas(holdings: list) -> dict[str, float]:
    """stock_id → beta_yahoo aus dem fundamentals-Cache.

    Stocks ohne Cache-Eintrag oder ohne ``beta_yahoo`` fehlen — die Sim faellt
    fuer sie auf hist-β zurueck.
    """
    cache = fundamentals_cache.latest_cached()
    out: dict[str, float] = {}
    for h in holdings:
        entry = cache.get(h.ticker)
        if not entry:
            continue
        beta = entry.data.get("beta_yahoo")
        if isinstance(beta, (int, float)) and beta == beta:    # NaN-Filter
            out[h.stock_id] = float(beta)
    return out


def _collect_drift_overrides(stocks_doc: dict, holdings: list) -> dict[str, str]:
    """Sammelt ``model_override.drift`` pro stock_id aus stocks.json.

    Nur Stocks, die wirklich in den ``holdings`` der Sim drinhaengen, kommen vor —
    spart Arbeit, wenn nur ein Batch selektiert ist.
    """
    held_ids = {h.stock_id for h in holdings}
    out: dict[str, str] = {}

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock" and n.get("id") in held_ids:
                ov = n.get("model_override") or {}
                drift_mode = ov.get("drift")
                if drift_mode:
                    out[n["id"]] = drift_mode
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return out


def _collect_analyst_growth(
    stocks_doc: dict,
    holdings: list,
    models: Optional[ModelChoice],
    legacy_analyst_weight: float = 0.0,
    model_slots: Optional[list[ModelChoice]] = None,
) -> dict[str, float]:
    """Sammelt Ø-Wachstum pro stock_id, wenn IRGENDEIN gewähltes Modell es braucht.

    Trigger: drift ∈ {analyst, analyst_blend} im Single-Modell, in einem der ``model_slots``,
    in irgendeinem Per-Stock-Override, oder Legacy ``analyst_weight`` > 0.
    """
    overrides = _collect_drift_overrides(stocks_doc, holdings)
    needs_analyst = False
    if models is not None and models.drift in ("analyst", "analyst_blend"):
        needs_analyst = True
    elif models is None and legacy_analyst_weight > 0:
        needs_analyst = True
    if model_slots and any(s.drift in ("analyst", "analyst_blend") for s in model_slots):
        needs_analyst = True
    if any(m in ("analyst", "analyst_blend") for m in overrides.values()):
        needs_analyst = True

    if not needs_analyst:
        return {}

    meta = _index_estimates(stocks_doc)
    out: dict[str, float] = {}
    for h in holdings:
        estimates = meta.get(h.stock_id, [])
        if estimates:
            out[h.stock_id] = sum(e["growth_pct"] for e in estimates) / len(estimates)
    return out
