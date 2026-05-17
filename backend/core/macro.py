"""Makroökonomische Indikatoren (FRED CSV + yfinance).

Quellen:
- FRED fredgraph.csv — kostenloser CSV-Endpunkt, kein API-Key.
- yfinance — DXY Dollar-Index (DX-Y.NYB).

Cache: 4 h für tägliche Serien (FSI, Yield Curve, HY Spread, DXY),
       24 h für monatliche (CPI, Misery, UMich).
"""
from __future__ import annotations

import csv
import io
import logging
import time
from datetime import date

log = logging.getLogger(__name__)

_TTL_DAILY = 4 * 3600
_TTL_MONTHLY = 24 * 3600

# Indicator-level cache: key → (timestamp, dict)
_cache: dict[str, tuple[float, dict]] = {}
# Raw-series cache: FRED series_id → (timestamp, [(date_str, float)])
_raw: dict[str, tuple[float, list]] = {}


# ── FRED raw fetcher ──────────────────────────────────────────────────────────

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) stoex_balancer/1.0"}


def _fred(series_id: str, ttl: float = _TTL_MONTHLY) -> list[tuple[str, float]]:
    """Liefert [(date_str, value)] für eine FRED-Serie; in-memory-gecacht."""
    now = time.time()
    entry = _raw.get(series_id)
    if entry and now - entry[0] < ttl:
        return entry[1]
    import requests  # requests-Library umgeht SSL-Probleme mit urllib
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    r = requests.get(url, headers=_HEADERS, timeout=20)
    r.raise_for_status()
    rows: list[tuple[str, float]] = []
    reader = csv.reader(io.StringIO(r.text))
    next(reader)
    for row in reader:
        if len(row) < 2 or row[1].strip() in ("", "."):
            continue
        try:
            rows.append((row[0].strip(), float(row[1])))
        except ValueError:
            pass
    _raw[series_id] = (now, rows)
    return rows


# ── Helper: sparkline + history ───────────────────────────────────────────────

def _sparkline(data: list[tuple[str, float]], n: int) -> dict:
    pts = data[-n:]
    return {"dates": [d for d, _ in pts], "values": [v for _, v in pts]}


def _history(data: list[tuple[str, float]], years: int = 10) -> dict:
    today = date.today()
    cutoff = date(today.year - years, today.month, today.day).isoformat()
    pts = [(d, v) for d, v in data if d >= cutoff]
    return {"dates": [d for d, _ in pts], "values": [v for _, v in pts]}


def _build(
    id_: str,
    name: str,
    unit: str,
    direction: str,
    thresholds: list[float],
    data: list[tuple[str, float]],
    sparkline_n: int = 24,
    history_years: int = 10,
) -> dict:
    if not data:
        return {
            "id": id_, "name": name, "unit": unit, "direction": direction,
            "thresholds": thresholds, "value": None, "prev": None, "delta": None,
            "as_of": None,
            "sparkline": {"dates": [], "values": []},
            "history": {"dates": [], "values": []},
        }
    value = round(data[-1][1], 2)
    prev = round(data[-2][1], 2) if len(data) >= 2 else value
    return {
        "id": id_,
        "name": name,
        "unit": unit,
        "direction": direction,
        "thresholds": thresholds,
        "value": value,
        "prev": prev,
        "delta": round(value - prev, 2),
        "as_of": data[-1][0],
        "sparkline": _sparkline(data, sparkline_n),
        "history": _history(data, history_years),
    }


# ── Individual fetchers ───────────────────────────────────────────────────────

def _fetch_cpi() -> dict:
    raw = _fred("CPIAUCSL")
    yoy = [(raw[i][0], round((raw[i][1] / raw[i - 12][1] - 1) * 100, 2))
           for i in range(12, len(raw))]
    return _build("cpi", "US CPI (YoY)", "%", "neutral_target", [1.5, 2.5, 4.0], yoy)


def _fetch_misery() -> dict:
    cpi_raw = _fred("CPIAUCSL")
    unrate = _fred("UNRATE")
    cpi_yoy = {cpi_raw[i][0]: round((cpi_raw[i][1] / cpi_raw[i - 12][1] - 1) * 100, 2)
               for i in range(12, len(cpi_raw))}
    merged = [(d, round(u + cpi_yoy[d], 2)) for d, u in unrate if d in cpi_yoy]
    return _build("misery", "Misery Index", "%", "lower_better", [5.0, 8.0, 12.0], merged)


def _fetch_fsi() -> dict:
    data = _fred("STLFSI4", _TTL_DAILY)
    return _build("fsi", "Financial Stress", "", "lower_better", [-1.0, 0.0, 1.0],
                  data, sparkline_n=52)


def _fetch_yield_curve() -> dict:
    data = _fred("T10Y2Y", _TTL_DAILY)
    return _build("yield_curve", "Yield Curve (10J−2J)", "%", "higher_better",
                  [-0.5, 0.0, 0.5], data, sparkline_n=60)


def _fetch_hy_spread() -> dict:
    data = _fred("BAMLH0A0HYM2", _TTL_DAILY)
    return _build("hy_spread", "High Yield Spread", "%", "lower_better",
                  [3.0, 5.0, 8.0], data, sparkline_n=60)


def _fetch_umich() -> dict:
    data = _fred("UMCSENT")
    return _build("umich", "UMich Sentiment", "", "higher_better",
                  [60.0, 75.0, 90.0], data)


def _fetch_dxy() -> dict:
    import yfinance as yf  # lokaler Import; yfinance ist schwer
    df = yf.download("DX-Y.NYB", period="10y", auto_adjust=True, progress=False)
    if df.empty:
        raise ValueError("DXY: keine Daten von yfinance")
    close = df["Close"]
    if hasattr(close, "columns"):  # MultiIndex → erste Spalte
        close = close.iloc[:, 0]
    data = [(d.date().isoformat(), round(float(v), 2))
            for d, v in zip(close.index, close.values)
            if not __import__("math").isnan(float(v))]
    return _build("dxy", "Dollar Index (DXY)", "", "neutral", [90.0, 100.0, 110.0],
                  data, sparkline_n=60)


# ── Public API ────────────────────────────────────────────────────────────────

_SPECS: list[tuple[str, float, object]] = [
    ("misery",      _TTL_MONTHLY, _fetch_misery),
    ("cpi",         _TTL_MONTHLY, _fetch_cpi),
    ("fsi",         _TTL_DAILY,   _fetch_fsi),
    ("yield_curve", _TTL_DAILY,   _fetch_yield_curve),
    ("hy_spread",   _TTL_DAILY,   _fetch_hy_spread),
    ("umich",       _TTL_MONTHLY, _fetch_umich),
    ("dxy",         _TTL_DAILY,   _fetch_dxy),
]


def _cached(key: str, ttl: float, fetcher) -> dict:
    now = time.time()
    entry = _cache.get(key)
    if entry and now - entry[0] < ttl:
        return entry[1]
    try:
        result = fetcher()
        _cache[key] = (now, result)
        return result
    except Exception as e:
        log.warning("macro %s failed: %s", key, e)
        if entry:
            stale = dict(entry[1])
            stale["stale"] = True
            return stale
        return {
            "id": key, "name": key, "unit": "", "direction": "neutral",
            "thresholds": [], "value": None, "prev": None, "delta": None,
            "as_of": None, "error": str(e),
            "sparkline": {"dates": [], "values": []},
            "history": {"dates": [], "values": []},
        }


def get_indicators(force_refresh: bool = False) -> dict:
    """Gibt alle Makro-Indikatoren zurück, mit Cache."""
    if force_refresh:
        _cache.clear()
        _raw.clear()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = {key: ex.submit(_cached, key, ttl, fn) for key, ttl, fn in _SPECS}
        indicators = [futures[key].result() for key, _, _ in _SPECS]
    return {"indicators": indicators}
