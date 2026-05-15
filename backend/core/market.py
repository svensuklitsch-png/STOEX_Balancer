"""Marktindikatoren — Fear & Greed, VIX, Indizes.

Datenquellen:
- **CNN Fear & Greed**: inoffizielle JSON-API
  (``production.dataviz.cnn.io/index/fearandgreed/graphdata``).
  Browser-User-Agent erforderlich, sonst 403. Quelle kann jederzeit brechen —
  Fehler werden als ``None``-Werte propagiert (UI zeigt dann "—").
- **Crypto Fear & Greed**: alternative.me öffentliche API.
- **VIX + Indizes (DAX/S&P 500/NDX)**: yfinance, 2 letzte Tageswerte für Δ.

Jede Quelle hat einen eigenen In-Memory-Cache mit 15-Minuten-TTL. Ein
Backend-Restart leert den Cache — bewusst keine Persistenz, weil die Daten
einen sinnvollen TTL haben und Refresh billig ist.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional

log = logging.getLogger(__name__)


# --- TTL-Cache pro Quelle -----------------------------------------------------

CACHE_TTL_SECONDS = 15 * 60

_cache: dict[str, tuple[float, dict]] = {}


def _cached(key: str, fetcher: Callable[[], dict], force_refresh: bool = False) -> dict:
    """Holt den letzten Wert aus dem Cache oder ruft ``fetcher`` neu auf.

    Wenn ``fetcher`` fehlschlägt, wird ein vorheriger (auch abgelaufener) Wert
    zurückgegeben, sodass die UI nicht komplett leer wird wenn die Quelle
    einmal nicht antwortet. Fehlt ein vorheriger Wert, gibt es ein
    Error-Payload mit ``value=None``.
    """
    now = time.time()
    entry = _cache.get(key)
    if entry and not force_refresh and now - entry[0] < CACHE_TTL_SECONDS:
        return entry[1]
    try:
        data = fetcher()
        _cache[key] = (now, data)
        return data
    except Exception as e:
        log.warning("market fetcher %s failed: %s", key, e)
        if entry:
            stale = dict(entry[1])
            stale["stale"] = True
            stale["error"] = str(e)
            return stale
        return {"value": None, "error": str(e)}


def clear_cache() -> None:
    """Cache vollständig leeren — nur für Tests."""
    _cache.clear()


# --- HTTP-Helper --------------------------------------------------------------

_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _http_json(url: str, timeout: float = 8.0, extra_headers: dict | None = None) -> dict:
    headers = {
        "User-Agent": _BROWSER_UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fest)
        return json.loads(r.read().decode("utf-8", errors="replace"))


# --- CNN Fear & Greed ---------------------------------------------------------

_CNN_FNG_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"


def fetch_cnn_fng() -> dict:
    """Liefert ``{"value": float|None, "rating": str|None, "ts": iso, "previous_close": float|None}``.

    CNN returnt sonst 418 (anti-bot) wenn Origin/Referer fehlen.
    """
    raw = _http_json(
        _CNN_FNG_URL,
        extra_headers={
            "Origin": "https://edition.cnn.com",
            "Referer": "https://edition.cnn.com/",
        },
    )
    payload = raw.get("fear_and_greed") or {}
    score = payload.get("score")
    rating = payload.get("rating")
    ts = payload.get("timestamp")
    prev = payload.get("previous_close")
    return {
        "value": float(score) if isinstance(score, (int, float)) else None,
        "rating": rating if isinstance(rating, str) else None,
        "previous_close": float(prev) if isinstance(prev, (int, float)) else None,
        "ts": str(ts) if ts else datetime.now(timezone.utc).isoformat(),
    }


# --- Crypto Fear & Greed (alternative.me) -------------------------------------

_CRYPTO_FNG_URL = "https://api.alternative.me/fng/?limit=1"


def fetch_crypto_fng() -> dict:
    raw = _http_json(_CRYPTO_FNG_URL)
    items = raw.get("data") or []
    if not items:
        return {"value": None, "rating": None, "ts": None}
    item = items[0]
    val = item.get("value")
    cls = item.get("value_classification")
    ts_unix = item.get("timestamp")
    try:
        ts_iso = datetime.fromtimestamp(int(ts_unix), tz=timezone.utc).isoformat() if ts_unix else None
    except Exception:
        ts_iso = None
    try:
        value = float(val)
    except (TypeError, ValueError):
        value = None
    return {"value": value, "rating": cls if isinstance(cls, str) else None, "ts": ts_iso}


# --- yfinance: VIX + Indizes --------------------------------------------------


@dataclass
class _Quote:
    value: float
    change_pct: float
    ts: str


def _yf_last_two(ticker: str) -> Optional[_Quote]:
    """Letzter Close + Tagesveränderung in %. None bei Fehler/ungenug Daten."""
    import yfinance as yf  # lazy import — Tests können das mocken

    t = yf.Ticker(ticker)
    hist = t.history(period="5d", auto_adjust=False)
    if hist is None or hist.empty or len(hist) < 1:
        return None
    closes = hist["Close"].dropna()
    if len(closes) < 1:
        return None
    last = float(closes.iloc[-1])
    prev = float(closes.iloc[-2]) if len(closes) >= 2 else last
    chg = ((last - prev) / prev) * 100.0 if prev != 0 else 0.0
    last_ts = closes.index[-1].isoformat()
    return _Quote(value=last, change_pct=chg, ts=last_ts)


def fetch_vix() -> dict:
    q = _yf_last_two("^VIX")
    if q is None:
        return {"value": None, "change_pct": None, "ts": None}
    return {"value": q.value, "change_pct": q.change_pct, "ts": q.ts}


_INDIZES = [
    # Europa
    ("dax", "^GDAXI", "DAX"),
    ("atx", "^ATX", "ATX"),
    ("ftse", "^FTSE", "FTSE 100"),
    # USA
    ("sp500", "^GSPC", "S&P 500"),
    ("ndx", "^NDX", "Nasdaq 100"),
    # Asien
    ("nikkei", "^N225", "Nikkei 225"),
    ("hsi", "^HSI", "Hang Seng"),
]


def fetch_indizes() -> dict:
    out: dict = {}
    for key, ticker, label in _INDIZES:
        q = _yf_last_two(ticker)
        if q is None:
            out[key] = {"label": label, "ticker": ticker, "value": None, "change_pct": None, "ts": None}
        else:
            out[key] = {
                "label": label,
                "ticker": ticker,
                "value": q.value,
                "change_pct": q.change_pct,
                "ts": q.ts,
            }
    return out


# --- Aggregierte Indikatoren --------------------------------------------------


def get_indicators(force_refresh: bool = False) -> dict:
    """Holt alle Indikatoren — je Quelle TTL-gecached."""
    return {
        "cnn_fng": _cached("cnn_fng", fetch_cnn_fng, force_refresh),
        "crypto_fng": _cached("crypto_fng", fetch_crypto_fng, force_refresh),
        "vix": _cached("vix", fetch_vix, force_refresh),
        "indizes": _cached("indizes", fetch_indizes, force_refresh),
        "as_of": datetime.now(timezone.utc).isoformat(),
    }
