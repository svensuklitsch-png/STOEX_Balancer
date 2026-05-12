"""Szenario-Sim: gespeicherte Szenarien linear über eine Dauer entfalten.

Idee: Statt einen Schock bei t=0 sofort wirksam zu machen (Combined),
verteilt der Szenario-Sim ihn linear über `duration_days` Tage. Damit
sieht man im Chart, wie der Median *während* des Rücksetzers fällt
und sich danach unter den gegebenen μ/σ-Annahmen weiterentwickelt.

Mehrere Szenarien können gleichzeitig aktiv sein — ihre Drifts addieren
sich tagesweise auf.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional

from backend.sim.selection import ResolvedHolding
from backend.sim import montecarlo


@dataclass
class ScenarioConfig:
    """Pro angewähltem Szenario: Skala (0..2.0), Dauer in Tagen, optionaler Start-Offset in Tagen."""
    id: str
    scale: float
    duration_days: int
    offset_days: int = 0


def build_drift_schedule(
    holdings: Iterable[ResolvedHolding],
    scenario_doc: dict,
    configs: list[ScenarioConfig],
    holdings_by_batch: dict[str, list[str]],  # batch_id -> [stock_id, ...]
    horizon_days: int,
) -> dict[str, list[float]]:
    """Baut pro stock_id eine Liste extra-Drifts in log-Rendite/Tag.

    Pro Szenario × Batch:
        total_log_shock = log(1 + scale * pct/100)
        per_day = total_log_shock / duration_days   für Tage 1..duration_days
        per_day = 0                                  für Tage > duration_days

    Mehrere Szenarien werden addiert.
    """
    by_id = {s["id"]: s for s in scenario_doc.get("scenarios", [])}

    # stock_id -> [drift_day_0, drift_day_1, ...]
    drifts: dict[str, list[float]] = {}
    held_ids = {h.stock_id for h in holdings}

    for cfg in configs:
        sc = by_id.get(cfg.id)
        if sc is None:
            continue
        if cfg.duration_days <= 0:
            # duration=0 → kompakte 1-Tag-Rampe.
            duration = 1
        else:
            duration = cfg.duration_days

        offset = max(0, cfg.offset_days)
        # Effektiv aktiver Bereich [offset, offset+duration) ∩ [0, horizon_days)
        start = min(offset, horizon_days)
        end = min(offset + duration, horizon_days)
        active_days = end - start
        if active_days <= 0:
            # Komplett außerhalb des Horizonts → nichts zu tun
            continue

        for batch_id, pct in (sc.get("shocks") or {}).items():
            scaled_pct = pct * cfg.scale
            factor = 1.0 + scaled_pct / 100.0
            if factor <= 0.0:
                factor = 1e-6
            total_log = math.log(factor)
            # per_day bezieht sich auf die volle (geplante) Dauer, auch wenn der
            # Horizont sie abschneidet — Halb-im-Horizont bedeutet halber Schock.
            per_day = total_log / duration

            for stock_id in holdings_by_batch.get(batch_id, []):
                if stock_id not in held_ids:
                    continue
                arr = drifts.setdefault(stock_id, [0.0] * horizon_days)
                for t in range(start, end):
                    arr[t] += per_day
    return drifts


def compute(
    holdings: Iterable[ResolvedHolding],
    horizon_days: int,
    n_paths: int,
    scenario_doc: dict,
    configs: list[ScenarioConfig],
    holdings_by_batch: dict[str, list[str]],
    history_window_years: int = 5,
    seed: Optional[int] = None,
    models=None,
    stock_overrides: Optional[dict[str, str]] = None,
    analyst_growth: Optional[dict[str, float]] = None,
):
    drift = build_drift_schedule(
        holdings=holdings,
        scenario_doc=scenario_doc,
        configs=configs,
        holdings_by_batch=holdings_by_batch,
        horizon_days=horizon_days,
    )
    return montecarlo.compute(
        holdings=holdings,
        horizon_days=horizon_days,
        n_paths=n_paths,
        history_window_years=history_window_years,
        seed=seed,
        extra_drift_per_day=drift,
        models=models,
        stock_overrides=stock_overrides,
        analyst_growth=analyst_growth,
    )
