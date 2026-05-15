"""API für Multi-Portfolio-Verwaltung (Liste, Switch, Import/Export, CRUD).

Das aktive Portfolio bleibt über ``/api/portfolio`` (GET/PUT) bedient — diese
Endpoints lesen/schreiben transparent gegen das aktive Portfolio aus dem Index.
"""

from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Query

from backend.core import portfolios

router = APIRouter(prefix="/api/portfolios", tags=["portfolios"])


@router.get("")
def list_all() -> dict:
    """Index mit ``active_id`` und Meta-Liste aller Portfolios."""
    return portfolios.get_index()


@router.post("")
def create_new(body: dict = Body(default={})) -> dict:
    name = (body.get("name") if isinstance(body, dict) else "") or ""
    try:
        return portfolios.create(name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/{pid}")
def patch_one(pid: str, body: dict = Body(default={})) -> dict:
    name = (body.get("name") if isinstance(body, dict) else "") or ""
    try:
        return portfolios.rename(pid, name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"portfolio '{pid}' nicht gefunden")


@router.post("/{pid}/activate")
def activate_one(pid: str) -> dict:
    try:
        return portfolios.activate(pid)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{pid}")
def delete_one(pid: str) -> dict:
    try:
        portfolios.delete(pid)
        return {"ok": True}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{pid}/export")
def export_one(pid: str) -> dict:
    try:
        return portfolios.export_portfolio(pid)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/import")
def import_one(
    body: dict = Body(...),
    name: str = Query(default=""),
) -> dict:
    try:
        return portfolios.import_portfolio(body, name_override=name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
