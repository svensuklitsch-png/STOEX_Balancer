"""Live-Kurse + FX → EUR, mit SQLite-Cache.

Tickerquelle ist yfinance. Cache liegt in `data/prices.db` und sammelt
nebenbei Historie für Phase 6 (Monte Carlo aus Tagesrenditen).

Annahmen:
- Die Währung eines Titels steht in stocks.json (manuell gepflegt),
  nicht aus yfinance gezogen — yfinance ist hier inkonsistent.
- FX-Konvertierung über EUR-Crossrates: 'EURUSD=X' liefert "wieviel USD = 1 EUR".
  Umrechnung Fremdwährung → EUR: native_price / rate.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

from backend.core import storage

DB_PATH = storage.DATA_DIR / "prices.db"


@dataclass
class Quote:
    ticker: str
    price: float
    currency: str
    eur_price: float
    ts: str  # ISO-8601 UTC


@dataclass
class RefreshResult:
    quotes: dict[str, Quote]
    fx: dict[str, float]  # 'USD' -> EURUSD=X-Rate, etc. 'EUR' -> 1.0
    as_of: str


def _db_path() -> Path:
    # Re-resolve durch storage.DATA_DIR — wichtig für Tests (monkeypatch)
    return storage.DATA_DIR / "prices.db"


def _init_db() -> None:
    storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(_db_path())) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS prices (
                ticker   TEXT NOT NULL,
                ts       TEXT NOT NULL,
                price    REAL NOT NULL,
                currency TEXT NOT NULL,
                PRIMARY KEY (ticker, ts)
            );
            CREATE INDEX IF NOT EXISTS prices_ticker_ts ON prices(ticker, ts DESC);
            """
        )


def _write_cache(quotes: Iterable[Quote]) -> None:
    _init_db()
    with closing(sqlite3.connect(_db_path())) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO prices(ticker, ts, price, currency) VALUES (?,?,?,?)",
            [(q.ticker, q.ts, q.price, q.currency) for q in quotes],
        )
        conn.commit()


def latest_cached() -> dict[str, Quote]:
    """Letzten Cache-Stand pro Ticker laden."""
    path = _db_path()
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path)) as conn:
        rows = conn.execute(
            """
            SELECT ticker, ts, price, currency
            FROM prices p
            WHERE ts = (SELECT MAX(ts) FROM prices WHERE ticker = p.ticker)
            """
        ).fetchall()
    out: dict[str, Quote] = {}
    for ticker, ts, price, ccy in rows:
        # eur_price wird im latest_cached nicht persistiert — der Caller muss
        # FX kennen, um EUR umzurechnen. Für GET reicht die native Quote;
        # das Frontend bekommt FX-Map separat.
        out[ticker] = Quote(ticker=ticker, price=price, currency=ccy, eur_price=price, ts=ts)
    return out


# ---- yfinance-Wrapper (austauschbar, deshalb thin) ----------------------------


def _fetch_prices(tickers: list[str]) -> dict[str, float]:
    """Letzter Schlusskurs pro Ticker. Leere oder unbekannte Ticker -> NaN -> übersprungen."""
    if not tickers:
        return {}
    import yfinance as yf
    import pandas as pd

    df = yf.download(
        tickers=tickers,
        period="5d",
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=True,
        group_by="ticker",
    )
    if df is None or df.empty:
        return {}

    # group_by="ticker" liefert auch bei einem einzelnen Ticker MultiIndex-Spalten,
    # daher derselbe Zugriffspfad für alle Fälle.
    out: dict[str, float] = {}
    for t in tickers:
        try:
            series = df[t]["Close"].dropna()
        except (KeyError, AttributeError):
            continue
        if not series.empty:
            out[t] = float(series.iloc[-1])
    return out


def _fetch_fx(currencies: set[str]) -> dict[str, float]:
    """Liefert je Fremdwährung den Kurs EURX=X (z.B. EURUSD=X = USD pro 1 EUR).

    EUR selbst bekommt 1.0.
    """
    rates: dict[str, float] = {"EUR": 1.0}
    needed = [c for c in currencies if c != "EUR"]
    if not needed:
        return rates
    fx_tickers = [f"EUR{c}=X" for c in needed]
    prices = _fetch_prices(fx_tickers)
    for c, t in zip(needed, fx_tickers):
        if t in prices:
            rates[c] = prices[t]
    return rates


# ---- Hauptlogik --------------------------------------------------------------


def refresh(stock_currencies: Mapping[str, tuple[str, str]]) -> RefreshResult:
    """Holt aktuelle Kurse + FX für die übergebenen Stocks, schreibt Cache.

    Args:
        stock_currencies: stock_id -> (ticker, currency).
            Wir liefern die Daten unter `ticker` (yfinance-Symbol).
    """
    if not stock_currencies:
        return RefreshResult(quotes={}, fx={"EUR": 1.0}, as_of=_now_iso())

    tickers = [t for t, _ in stock_currencies.values()]
    currencies = {c for _, c in stock_currencies.values()}

    prices = _fetch_prices(tickers)
    fx = _fetch_fx(currencies)

    now = _now_iso()
    quotes: dict[str, Quote] = {}
    cache_rows: list[Quote] = []
    for stock_id, (ticker, ccy) in stock_currencies.items():
        if ticker not in prices:
            continue
        native = prices[ticker]
        rate = fx.get(ccy)
        if rate is None or rate == 0:
            continue
        eur = native / rate
        q = Quote(ticker=ticker, price=native, currency=ccy, eur_price=eur, ts=now)
        quotes[ticker] = q
        cache_rows.append(q)

    # FX selbst auch cachen (wertvoll für Phase 6 — historische EUR-Renditen)
    for ccy, rate in fx.items():
        if ccy == "EUR":
            continue
        cache_rows.append(Quote(ticker=f"EUR{ccy}=X", price=rate, currency=ccy, eur_price=rate, ts=now))

    if cache_rows:
        _write_cache(cache_rows)

    return RefreshResult(quotes=quotes, fx=fx, as_of=now)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
