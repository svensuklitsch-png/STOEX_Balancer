"""Gespeicherte Schock-Szenarien (Phase 6b).

Ein Szenario ist ein benannter Bundle von Schocks pro Batch:
  {id, name, color, shocks: {batch_id: pct}, created_at}

Wird vom Frontend in die Stress-Slider geladen (Phase 5) und kann mit
Combined-Sim (Phase 6d) durchgespielt werden.
"""

from __future__ import annotations

import secrets
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core import storage

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default="#ef4444", min_length=4, max_length=9)
    shocks: dict[str, float] = Field(default_factory=dict)  # batch_id -> pct


class ScenarioPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    color: Optional[str] = Field(default=None, min_length=4, max_length=9)
    shocks: Optional[dict[str, float]] = None


def _read() -> dict:
    return storage.read_json("scenarios.json", default={"scenarios": []})


def _write(doc: dict) -> None:
    storage.write_json("scenarios.json", doc)


def _new_id() -> str:
    return f"sc_{secrets.token_hex(4)}"


def _clamp_shocks(shocks: dict[str, float]) -> dict[str, float]:
    return {k: max(-100.0, min(200.0, float(v))) for k, v in shocks.items()}


@router.get("")
def list_scenarios() -> dict:
    return _read()


@router.post("", status_code=201)
def create_scenario(body: ScenarioIn) -> dict:
    doc = _read()
    new = {
        "id": _new_id(),
        "name": body.name,
        "color": body.color,
        "shocks": _clamp_shocks(body.shocks),
        "created_at": date.today().isoformat(),
    }
    doc["scenarios"].append(new)
    _write(doc)
    return new


@router.patch("/{scenario_id}")
def patch_scenario(scenario_id: str, body: ScenarioPatch) -> dict:
    doc = _read()
    target = next((s for s in doc["scenarios"] if s["id"] == scenario_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail=f"scenario '{scenario_id}' nicht gefunden")

    data = body.model_dump(exclude_unset=True)
    if "name" in data:
        target["name"] = data["name"]
    if "color" in data:
        target["color"] = data["color"]
    if "shocks" in data:
        target["shocks"] = _clamp_shocks(data["shocks"])
    _write(doc)
    return target


@router.delete("/{scenario_id}", status_code=204)
def delete_scenario(scenario_id: str) -> None:
    doc = _read()
    before = len(doc["scenarios"])
    doc["scenarios"] = [s for s in doc["scenarios"] if s["id"] != scenario_id]
    if len(doc["scenarios"]) == before:
        raise HTTPException(status_code=404, detail=f"scenario '{scenario_id}' nicht gefunden")
    _write(doc)
