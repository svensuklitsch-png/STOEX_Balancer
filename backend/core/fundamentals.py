"""Fundamentaldaten pro Aktie aus yfinance, mit SQLite-Cache.

Wir holen ~14 Kennzahlen via ``yf.Ticker(ticker).info`` und cachen den ganzen
Satz unter ``data/fundamentals.db``. Refresh ist ausschließlich manuell — der
GET-Endpoint liefert den letzten gecachten Stand.

Felder (siehe ``FIELD_MAP``):
- Bewertung: KGV trailing/forward, KBV, KUV
- Profit:    ROE, Nettomarge
- Wachstum:  Umsatz-Wachstum, Gewinn-Wachstum
- Dividende: Rendite, Payout-Ratio
- Größe:     Marktkap
- Konsens:   Mean-Recommendation (1=Buy..5=Sell), Kursziel Ø, #Analysten

yfinance liefert manche Felder nicht für jeden Titel (insb. ETFs). Fehlende
Werte werden als ``None`` gespeichert und im UI als "—" angezeigt.
"""

from __future__ import annotations

import json
import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from backend.core import storage


NUMERIC_FIELD_MAP: dict[str, str] = {
    # yfinance-Key → unser Schema-Key
    # ---- Bewertung ----
    "trailingPE": "kgv_trailing",
    "forwardPE": "kgv_forward",
    "priceToBook": "kbv",
    "priceToSalesTrailing12Months": "kuv",
    "enterpriseToEbitda": "ev_ebitda",
    "enterpriseToRevenue": "ev_revenue",
    "pegRatio": "peg",
    # ---- Profitabilitaet ----
    "returnOnEquity": "roe",
    "returnOnAssets": "roa",
    "profitMargins": "net_margin",
    "operatingMargins": "operating_margin",
    "grossMargins": "gross_margin",
    # ---- Wachstum (trailing) ----
    "revenueGrowth": "revenue_growth",
    "earningsGrowth": "earnings_growth",
    "earningsQuarterlyGrowth": "earnings_quarterly_growth",
    # ---- Sicherheit / Bilanzqualitaet ----
    "debtToEquity": "debt_to_equity",
    "currentRatio": "current_ratio",
    "quickRatio": "quick_ratio",
    "beta": "beta_yahoo",
    # ---- Dividende ----
    "dividendYield": "dividend_yield",
    "payoutRatio": "payout_ratio",
    "fiveYearAvgDividendYield": "five_year_avg_div_yield",
    # ---- Groesse ----
    "marketCap": "market_cap",
    "enterpriseValue": "enterprise_value",
    # ---- Analystenkonsens ----
    "recommendationMean": "recommendation_mean",
    "targetMeanPrice": "target_mean_price",
    "targetLowPrice": "target_low_price",
    "targetHighPrice": "target_high_price",
    "numberOfAnalystOpinions": "num_analysts",
    # ---- Kurs-Range ----
    "fiftyTwoWeekLow": "fifty_two_week_low",
    "fiftyTwoWeekHigh": "fifty_two_week_high",
    "52WeekChange": "fifty_two_week_change",
    "currentPrice": "current_price",
}

STRING_FIELD_MAP: dict[str, str] = {
    # Klassifikation
    "sector": "sector",
    "industry": "industry",
    "country": "country",
}

# Backwards-Compat: alter Name FIELD_MAP wird noch in Tests benutzt
FIELD_MAP = NUMERIC_FIELD_MAP

OUR_NUMERIC_KEYS: list[str] = list(NUMERIC_FIELD_MAP.values())
OUR_STRING_KEYS: list[str] = list(STRING_FIELD_MAP.values())
OUR_KEYS: list[str] = OUR_NUMERIC_KEYS + OUR_STRING_KEYS


@dataclass
class Fundamentals:
    ticker: str
    ts: str                       # ISO-8601 UTC, wann geholt
    data: dict[str, Optional[float]]  # ein Eintrag pro OUR_KEYS, evtl. None


def _db_path() -> Path:
    return storage.DATA_DIR / "fundamentals.db"


def _init_db() -> None:
    storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(_db_path())) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fundamentals (
                ticker TEXT PRIMARY KEY,
                ts     TEXT NOT NULL,
                data   TEXT NOT NULL
            )
            """
        )


def _write_cache(items: Iterable[Fundamentals]) -> None:
    _init_db()
    with closing(sqlite3.connect(_db_path())) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO fundamentals(ticker, ts, data) VALUES (?,?,?)",
            [(f.ticker, f.ts, json.dumps(f.data, ensure_ascii=False)) for f in items],
        )
        conn.commit()


def latest_cached() -> dict[str, Fundamentals]:
    path = _db_path()
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as conn:
        rows = conn.execute("SELECT ticker, ts, data FROM fundamentals").fetchall()
    out: dict[str, Fundamentals] = {}
    for ticker, ts, data_json in rows:
        try:
            data = json.loads(data_json)
        except json.JSONDecodeError:
            data = {k: None for k in OUR_KEYS}
        out[ticker] = Fundamentals(ticker=ticker, ts=ts, data=data)
    return out


# ---- yfinance-Wrapper --------------------------------------------------------


def _fetch_one(ticker: str) -> Optional[dict[str, Optional[float]]]:
    """Liefert das gemappte Field-Dict für einen Ticker oder None bei Fehler."""
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info or {}
    except Exception:
        return None
    return _map_info(info)


def _map_info(info: dict) -> dict[str, Optional[float] | Optional[str]]:
    out: dict[str, Optional[float] | Optional[str]] = {k: None for k in OUR_KEYS}
    # Numerische Felder
    for yf_key, our_key in NUMERIC_FIELD_MAP.items():
        v = info.get(yf_key)
        if v is None:
            continue
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[our_key] = float(v)
    # String-Felder (Sektor / Industrie / Land)
    for yf_key, our_key in STRING_FIELD_MAP.items():
        v = info.get(yf_key)
        if isinstance(v, str) and v.strip():
            out[our_key] = v.strip()

    # Yahoo-Quirk: dividendYield kommt mal als Decimal (0.015), mal als Percent (1.5).
    # Heuristik: Werte > 0.5 sind sicher Prozent → durch 100 teilen. Echte 50 %+
    # Dividendenrenditen sind nicht realistisch.
    for k in ("dividend_yield", "five_year_avg_div_yield"):
        val = out.get(k)
        if isinstance(val, (int, float)) and val > 0.5:
            out[k] = float(val) / 100.0

    return out


def refresh(tickers: Iterable[str], max_workers: int = 8) -> dict[str, Fundamentals]:
    """Holt Fundamentaldaten für alle Tickers parallel und cached sie.

    Tickers ohne Treffer werden übersprungen (kein DB-Eintrag, kein Crash).
    """
    tickers = sorted({t for t in tickers if t})
    if not tickers:
        return {}

    now = _now_iso()
    out: dict[str, Fundamentals] = {}

    def task(t: str) -> tuple[str, Optional[dict]]:
        return t, _fetch_one(t)

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for ticker, data in pool.map(task, tickers):
            if data is None:
                continue
            out[ticker] = Fundamentals(ticker=ticker, ts=now, data=data)

    if out:
        _write_cache(out.values())
    return out


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
