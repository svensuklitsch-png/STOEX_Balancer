from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.core import storage, stocks_tree
from backend.sim.models import ModelOverride

router = APIRouter(prefix="/api/stocks", tags=["stocks"])

VALID_ASSET_CLASSES = {"stock", "etf", "bond", "cash"}


# ---- Models ------------------------------------------------------------------


class EstimateIn(BaseModel):
    growth_pct: float
    source: str = Field(min_length=1, max_length=200)


class Estimate(EstimateIn):
    id: str
    date: str


class StockIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    currency: str = Field(min_length=3, max_length=3)
    asset_class: Literal["stock", "etf", "bond", "cash"] = "stock"
    group_id: Optional[str] = None  # None = Top-Level


class StockPatch(BaseModel):
    ticker: Optional[str] = Field(default=None, min_length=1, max_length=20)
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    asset_class: Optional[Literal["stock", "etf", "bond", "cash"]] = None
    group_id: Optional[str] = None  # zum Verschieben; "" = Top-Level
    model_override: Optional[ModelOverride] = None  # None oder {drift: null} = Override entfernen


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    parent_id: Optional[str] = None


# ---- Stock-Liste lesen -------------------------------------------------------


@router.get("")
def get_stocks() -> dict:
    return storage.read_json("stocks.json", default={"tree": []})


# ---- yfinance-Probe (validiert Ticker, schlägt Name/Currency vor) ------------


def _fastinfo_get(fi, key: str):
    """FastInfo unterstützt mal __getitem__, mal Attribute, je nach yfinance-Version."""
    try:
        v = fi[key]
        if v is not None:
            return v
    except (KeyError, TypeError, AttributeError):
        pass
    return getattr(fi, key, None)


@router.get("/probe")
def probe(ticker: str = Query(..., min_length=1, max_length=20)) -> dict:
    try:
        import yfinance as yf

        t = yf.Ticker(ticker)
        fi = t.fast_info
        lp = _fastinfo_get(fi, "last_price")
        last_price = float(lp) if lp is not None else None
    except Exception as e:
        return {"ticker": ticker, "found": False, "error": f"{type(e).__name__}: {e}"}

    if last_price is None or last_price != last_price:  # NaN-Check
        # Fallback: yf.download() — wir wissen, dass das in Phase 3 zuverlässig funktioniert
        try:
            import yfinance as yf
            df = yf.download(ticker, period="5d", interval="1d", auto_adjust=False,
                             progress=False, threads=False, group_by="ticker")
            if df is not None and not df.empty:
                try:
                    series = df[ticker]["Close"].dropna()
                except (KeyError, AttributeError):
                    series = df["Close"].dropna() if "Close" in df.columns else None
                if series is not None and not series.empty:
                    last_price = float(series.iloc[-1])
        except Exception:
            pass

    if last_price is None or last_price != last_price:
        return {"ticker": ticker, "found": False, "error": "Kein Kurs verfügbar."}

    currency = _fastinfo_get(fi, "currency")
    exchange = _fastinfo_get(fi, "exchange")

    name = None
    try:
        info = t.info or {}
        name = info.get("longName") or info.get("shortName") or info.get("displayName")
    except Exception:
        name = None

    return {
        "ticker": ticker,
        "found": True,
        "last_price": last_price,
        "currency": currency,
        "exchange": exchange,
        "name": name,
        "error": None,
    }


# ---- Gruppe anlegen / löschen ------------------------------------------------


@router.post("/groups", status_code=201)
def add_group(body: GroupIn) -> dict:
    doc = storage.read_json("stocks.json", default={"tree": []})
    new = {
        "id": stocks_tree.new_group_id(),
        "type": "group",
        "name": body.name,
        "children": [],
    }
    if not stocks_tree.append_to_group(doc["tree"], body.parent_id, new):
        raise HTTPException(status_code=404, detail=f"parent group '{body.parent_id}' nicht gefunden")
    storage.write_json("stocks.json", doc)
    return new


@router.delete("/groups/{group_id}", status_code=204)
def delete_group(group_id: str) -> None:
    doc = storage.read_json("stocks.json", default={"tree": []})
    grp = stocks_tree.find_group(doc["tree"], group_id)
    if grp is None:
        raise HTTPException(status_code=404, detail=f"group '{group_id}' nicht gefunden")
    if grp.get("children"):
        raise HTTPException(
            status_code=409,
            detail=f"Gruppe '{grp['name']}' hat {len(grp['children'])} Kinder — erst leeren.",
        )
    stocks_tree.remove_node(doc["tree"], group_id)
    storage.write_json("stocks.json", doc)


# ---- Stock anlegen / ändern / löschen ----------------------------------------


@router.post("", status_code=201)
def add_stock(body: StockIn) -> dict:
    doc = storage.read_json("stocks.json", default={"tree": []})
    # Ticker-Duplikat verhindern (lockere Regel — gleicher Ticker zweimal ist meist Fehler)
    existing = {t.upper() for t in stocks_tree.all_tickers(doc["tree"])}
    if body.ticker.upper() in existing:
        raise HTTPException(status_code=409, detail=f"Ticker '{body.ticker}' existiert bereits.")

    new = {
        "id": stocks_tree.new_stock_id(),
        "type": "stock",
        "ticker": body.ticker,
        "name": body.name,
        "currency": body.currency.upper(),
        "asset_class": body.asset_class,
        "analyst_estimates": [],
    }
    if not stocks_tree.append_to_group(doc["tree"], body.group_id, new):
        raise HTTPException(status_code=404, detail=f"group '{body.group_id}' nicht gefunden")
    storage.write_json("stocks.json", doc)
    return new


@router.patch("/{stock_id}")
def patch_stock(stock_id: str, body: StockPatch) -> dict:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = stocks_tree.find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock '{stock_id}' nicht gefunden")

    data = body.model_dump(exclude_unset=True)

    # Verschieben: group_id-Update behandelt sich anders als simples Feld
    if "group_id" in data:
        target = data.pop("group_id")  # "" oder None bedeutet Top-Level
        target = target or None
        # vom aktuellen Parent lösen
        stocks_tree.remove_node(doc["tree"], stock_id)
        if not stocks_tree.append_to_group(doc["tree"], target, stock):
            # Rollback wäre kompliziert; einfach Fehler werfen — Datei wurde noch nicht geschrieben
            raise HTTPException(status_code=404, detail=f"target group '{target}' nicht gefunden")

    # Übrige Felder aktualisieren
    if "ticker" in data:
        new_ticker = data["ticker"]
        clash = any(
            n.get("ticker", "").upper() == new_ticker.upper() and n.get("id") != stock_id
            for n in _iter_stocks(doc["tree"])
        )
        if clash:
            raise HTTPException(status_code=409, detail=f"Ticker '{new_ticker}' existiert bereits.")
        stock["ticker"] = new_ticker
    if "name" in data:
        stock["name"] = data["name"]
    if "currency" in data:
        stock["currency"] = data["currency"].upper()
    if "asset_class" in data:
        stock["asset_class"] = data["asset_class"]
    if "model_override" in data:
        ov = data["model_override"]
        # ov ist ein dict (durch model_dump) oder None
        if not ov or not ov.get("drift"):
            stock.pop("model_override", None)
        else:
            stock["model_override"] = {"drift": ov["drift"]}

    storage.write_json("stocks.json", doc)
    return stock


@router.delete("/{stock_id}", status_code=204)
def delete_stock(stock_id: str) -> None:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = stocks_tree.find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock '{stock_id}' nicht gefunden")

    # Im Portfolio? Dann erst aus Batches rausnehmen — wir blockieren mit 409.
    portfolio = storage.read_json("portfolio.json", default={"batches": []})
    used_in_batches = [
        b["name"]
        for b in portfolio.get("batches", [])
        if any(h["stock_id"] == stock_id for h in b.get("holdings", []))
    ]
    if used_in_batches:
        raise HTTPException(
            status_code=409,
            detail=f"Stock ist im Portfolio (Batch(es): {', '.join(used_in_batches)}). Vorher aus Batch entfernen.",
        )

    stocks_tree.remove_node(doc["tree"], stock_id)
    storage.write_json("stocks.json", doc)


def _iter_stocks(tree: list):
    for n in tree:
        if n.get("type") == "stock":
            yield n
        elif n.get("type") == "group":
            yield from _iter_stocks(n.get("children", []))


# ---- Analystenschätzungen (Phase 4) ------------------------------------------


def _new_estimate_id() -> str:
    import secrets

    return f"est_{secrets.token_hex(4)}"


@router.post("/{stock_id}/estimates", status_code=201)
def add_estimate(stock_id: str, body: EstimateIn) -> dict:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = stocks_tree.find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock_id '{stock_id}' nicht gefunden")

    est = Estimate(id=_new_estimate_id(), date=date.today().isoformat(), **body.model_dump())
    stock.setdefault("analyst_estimates", []).append(est.model_dump())
    storage.write_json("stocks.json", doc)
    return est.model_dump()


@router.delete("/{stock_id}/estimates/{est_id}", status_code=204)
def delete_estimate(stock_id: str, est_id: str) -> None:
    doc = storage.read_json("stocks.json", default={"tree": []})
    stock = stocks_tree.find_stock(doc["tree"], stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail=f"stock_id '{stock_id}' nicht gefunden")

    before = len(stock.get("analyst_estimates", []))
    stock["analyst_estimates"] = [e for e in stock.get("analyst_estimates", []) if e.get("id") != est_id]
    if len(stock["analyst_estimates"]) == before:
        raise HTTPException(status_code=404, detail=f"estimate '{est_id}' nicht gefunden")
    storage.write_json("stocks.json", doc)
