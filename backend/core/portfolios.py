"""Multi-Portfolio-Speicher: Index + eine Datei pro Portfolio.

- ``data/portfolios.json`` — Index mit ``active_id`` und Meta-Liste.
- ``data/portfolios/<id>.json`` — die eigentlichen Portfolio-Daten.

Beim ersten Aufruf wird, falls noch kein Index existiert, ein bestehendes
``data/portfolio.json`` als Portfolio mit ID ``default`` migriert (das alte
File bleibt liegen — Backup). Andere Module (api/portfolio.py) sollten
ausschließlich diese Funktionen aufrufen, nicht direkt ``portfolio.json``
lesen.

Import/Export-Format ist version-tagged und in sich geschlossen — enthält
die Stock-Definitionen der referenzierten Tickers, sodass der Empfänger
nichts zusätzlich anlegen muss.
"""

from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from typing import Optional

from backend.core import storage
from backend.models import Portfolio

INDEX_FILE = "portfolios.json"
SUBDIR = "portfolios"
INDEX_VERSION = 1
EXPORT_VERSION = 1

_ID_RE = re.compile(r"[a-z0-9_-]{1,48}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gen_pid() -> str:
    return f"pf_{secrets.token_hex(4)}"


def _gen_stock_id() -> str:
    return f"stk_{secrets.token_hex(4)}"


def _portfolio_filename(pid: str) -> str:
    _ensure_id_valid(pid)
    return f"{SUBDIR}/{pid}.json"


def _ensure_id_valid(pid: str) -> None:
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid):
        raise ValueError(f"invalid portfolio id: '{pid}'")


def _ensure_subdir() -> None:
    (storage.DATA_DIR / SUBDIR).mkdir(parents=True, exist_ok=True)


def _empty_portfolio() -> dict:
    return Portfolio().model_dump()


# ---------------------------------------------------------------------------
# Index + Migration
# ---------------------------------------------------------------------------


def _migrate_if_needed() -> None:
    """Wenn ``portfolios.json`` fehlt: migriere altes ``portfolio.json`` (oder leg leeres an)."""
    if (storage.DATA_DIR / INDEX_FILE).exists():
        return
    _ensure_subdir()
    old_path = storage.DATA_DIR / "portfolio.json"
    if old_path.exists():
        with old_path.open("r", encoding="utf-8") as f:
            old_data = json.load(f)
        name = old_data.get("name") or "Mein Portfolio"
    else:
        old_data = _empty_portfolio()
        name = old_data.get("name") or "Mein Portfolio"
    pid = "default"
    storage.write_json(_portfolio_filename(pid), old_data)
    storage.write_json(
        INDEX_FILE,
        {
            "version": INDEX_VERSION,
            "active_id": pid,
            "portfolios": [
                {"id": pid, "name": name, "modified_at": _now()},
            ],
        },
    )


def get_index() -> dict:
    _migrate_if_needed()
    return storage.read_json(
        INDEX_FILE,
        default={"version": INDEX_VERSION, "active_id": "default", "portfolios": []},
    )


def _write_index(idx: dict) -> None:
    storage.write_json(INDEX_FILE, idx)


def list_portfolios() -> list[dict]:
    return get_index().get("portfolios", [])


def active_id() -> str:
    return get_index().get("active_id") or "default"


# ---------------------------------------------------------------------------
# Read / Write
# ---------------------------------------------------------------------------


def read(pid: str) -> dict:
    _migrate_if_needed()
    return storage.read_json(_portfolio_filename(pid), default=_empty_portfolio())


def read_active() -> dict:
    return read(active_id())


def write(pid: str, portfolio: dict) -> None:
    _migrate_if_needed()
    _ensure_subdir()
    storage.write_json(_portfolio_filename(pid), portfolio)
    _touch_meta(pid, portfolio.get("name"))


def write_active(portfolio: dict) -> None:
    write(active_id(), portfolio)


def _touch_meta(pid: str, name: Optional[str] = None) -> None:
    idx = get_index()
    entries = idx.setdefault("portfolios", [])
    for e in entries:
        if e.get("id") == pid:
            e["modified_at"] = _now()
            if name:
                e["name"] = name
            _write_index(idx)
            return
    entries.append({"id": pid, "name": name or "Unbenannt", "modified_at": _now()})
    _write_index(idx)


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create(name: str) -> dict:
    _migrate_if_needed()
    name = (name or "").strip()
    if not name:
        raise ValueError("name required")
    pid = _gen_pid()
    _ensure_subdir()
    p = _empty_portfolio()
    p["name"] = name
    storage.write_json(_portfolio_filename(pid), p)
    _touch_meta(pid, name)
    return {"id": pid, "name": name, "modified_at": _now()}


def rename(pid: str, name: str) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("name required")
    p = read(pid)
    p["name"] = name
    storage.write_json(_portfolio_filename(pid), p)
    _touch_meta(pid, name)
    return {"id": pid, "name": name, "modified_at": _now()}


def delete(pid: str) -> None:
    _ensure_id_valid(pid)
    idx = get_index()
    entries = idx.get("portfolios", [])
    if len(entries) <= 1:
        raise ValueError("cannot delete the last portfolio")
    if idx.get("active_id") == pid:
        raise ValueError("cannot delete the active portfolio")
    new_entries = [e for e in entries if e.get("id") != pid]
    if len(new_entries) == len(entries):
        raise KeyError(f"portfolio '{pid}' not found")
    idx["portfolios"] = new_entries
    _write_index(idx)
    path = storage.DATA_DIR / _portfolio_filename(pid)
    if path.exists():
        path.unlink()


def activate(pid: str) -> dict:
    _ensure_id_valid(pid)
    idx = get_index()
    ids = [e.get("id") for e in idx.get("portfolios", [])]
    if pid not in ids:
        raise KeyError(f"portfolio '{pid}' not found")
    idx["active_id"] = pid
    _write_index(idx)
    return idx


# ---------------------------------------------------------------------------
# Import / Export
# ---------------------------------------------------------------------------


def export_portfolio(pid: str) -> dict:
    """In-sich geschlossen: Portfolio + Stock-Definitionen aller referenzierten Tickers."""
    p = read(pid)
    referenced_ids: set[str] = set()
    for batch in p.get("batches", []):
        for h in batch.get("holdings", []):
            sid = h.get("stock_id")
            if sid:
                referenced_ids.add(sid)

    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    stocks_out: list[dict] = []

    def walk(nodes):
        for n in nodes:
            if n.get("type") == "stock" and n.get("id") in referenced_ids:
                stocks_out.append(
                    {
                        "id": n["id"],
                        "ticker": n.get("ticker"),
                        "name": n.get("name"),
                        "currency": n.get("currency"),
                        "asset_class": n.get("asset_class", "stock"),
                    }
                )
            elif n.get("type") == "group":
                walk(n.get("children", []))

    walk(stocks_doc.get("tree", []))
    return {
        "version": EXPORT_VERSION,
        "exported_at": _now(),
        "portfolio": p,
        "stocks": stocks_out,
    }


def import_portfolio(data: dict, name_override: Optional[str] = None) -> dict:
    """Liest ein Export-JSON, fügt unbekannte Stocks zur Library hinzu und
    erstellt ein neues Portfolio. Mapping erfolgt über den Ticker.

    ``name_override`` (falls truthy) ersetzt den Portfolio-Namen aus dem
    JSON — z.B. um den Dateinamen statt des eingebetteten Namens zu nehmen.

    Returns Meta-Eintrag des neuen Portfolios.
    """
    if not isinstance(data, dict):
        raise ValueError("import payload must be a JSON object")
    v = data.get("version")
    if v is not None and v != EXPORT_VERSION:
        raise ValueError(f"unsupported import version: {v}")
    p_in = data.get("portfolio") or {}
    s_in = data.get("stocks") or []
    if not isinstance(p_in, dict) or not isinstance(s_in, list):
        raise ValueError("malformed import: portfolio/stocks invalid")

    # Stocks: bestehende Ticker → existierende stock_id; unbekannte → neuer Eintrag
    stocks_doc = storage.read_json("stocks.json", default={"tree": []})
    existing_by_ticker: dict[str, str] = {}

    def index(nodes):
        for n in nodes:
            if n.get("type") == "stock":
                t = n.get("ticker")
                if t:
                    existing_by_ticker[t] = n["id"]
            elif n.get("type") == "group":
                index(n.get("children", []))

    index(stocks_doc.get("tree", []))

    # "Importiert"-Gruppe finden oder anlegen
    tree = stocks_doc.setdefault("tree", [])
    import_group = None
    for n in tree:
        if n.get("type") == "group" and n.get("name") == "Importiert":
            import_group = n
            break
    if import_group is None:
        import_group = {
            "id": f"grp_imported_{secrets.token_hex(3)}",
            "type": "group",
            "name": "Importiert",
            "children": [],
        }
        tree.append(import_group)

    id_map: dict[str, str] = {}
    added = 0
    for s in s_in:
        ticker = (s.get("ticker") or "").strip()
        old_id = s.get("id")
        if not ticker or not old_id:
            continue
        if ticker in existing_by_ticker:
            id_map[old_id] = existing_by_ticker[ticker]
            continue
        new_id = _gen_stock_id()
        import_group.setdefault("children", []).append(
            {
                "id": new_id,
                "type": "stock",
                "ticker": ticker,
                "name": s.get("name") or ticker,
                "currency": s.get("currency") or "USD",
                "asset_class": s.get("asset_class") or "stock",
                "analyst_estimates": [],
            }
        )
        existing_by_ticker[ticker] = new_id
        id_map[old_id] = new_id
        added += 1

    if added > 0:
        storage.write_json("stocks.json", stocks_doc)

    # Portfolio mit re-mapping der stock_ids
    new_batches: list[dict] = []
    for batch in p_in.get("batches", []):
        new_holdings = []
        for h in batch.get("holdings", []):
            sid = h.get("stock_id")
            mapped = id_map.get(sid, sid)
            new_holdings.append({**h, "stock_id": mapped})
        new_batches.append({**batch, "holdings": new_holdings})

    override = (name_override or "").strip()
    new_portfolio = {
        "name": override or p_in.get("name") or "Importiert",
        "display_currency": p_in.get("display_currency") or "EUR",
        "batches": new_batches,
    }
    _ensure_subdir()
    pid = _gen_pid()
    storage.write_json(_portfolio_filename(pid), new_portfolio)
    _touch_meta(pid, new_portfolio["name"])
    return {
        "id": pid,
        "name": new_portfolio["name"],
        "modified_at": _now(),
        "stocks_added": added,
    }
