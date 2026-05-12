"""Historische Equity-Kurve.

Idee: Heutige Mengen pro Holding auf jeden Tag der letzten N Jahre
rückprojizieren. EUR-Wert pro Tag t:
    value(t) = Σ_i  qty_i * price_i(t) / fx_native_to_eur_i(t)

FX-Reihen: EUR{X}=X = wieviel X pro 1 EUR; native→EUR = native / rate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd

from backend.sim.selection import ResolvedHolding


@dataclass
class HistoricalSeries:
    dates: list[str]
    values_eur: list[float]


@dataclass
class HistoricalMetrics:
    start_value: float
    end_value: float
    total_return_pct: float
    annualized_return_pct: float
    volatility_pct: float
    max_drawdown_pct: float
    days: int


@dataclass
class HistoricalResult:
    series: HistoricalSeries
    metrics: HistoricalMetrics
    tickers_used: list[str]
    missing_tickers: list[str]


def _fetch_history(tickers: list[str], window_years: int) -> pd.DataFrame:
    """Liefert DataFrame mit Close-Spalten pro Ticker. Indiziert auf Handelstage.

    Wird zur Test-Zeit per monkeypatch ersetzt.
    """
    import yfinance as yf

    df = yf.download(
        tickers=tickers,
        period=f"{window_years}y",
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=True,
        group_by="ticker",
    )
    if df is None or df.empty:
        return pd.DataFrame()

    # extract per-ticker Close
    cols: dict[str, pd.Series] = {}
    for t in tickers:
        try:
            cols[t] = df[t]["Close"]
        except (KeyError, AttributeError):
            continue
    if not cols:
        return pd.DataFrame()
    return pd.DataFrame(cols).dropna(how="all")


def fetch_market_eur_series(
    currencies: set[str],
    ticker_map: dict[str, str],
    window_years: int,
) -> dict[str, pd.Series]:
    """Pro Currency eine EUR-Wert-Reihe des Markt-Index (für CAPM-β).

    Wir ziehen den Markt-Index in seiner Native-Currency und rechnen ihn analog
    zu Holdings in EUR um, damit β zwischen EUR-Asset-Returns und EUR-Markt-Returns
    geschätzt werden kann (konsistente Basis, kein FX-Mischeffekt).
    """
    tickers = sorted({ticker_map.get(c) for c in currencies if ticker_map.get(c)})
    if not tickers:
        return {}
    fx_tickers = sorted({f"EUR{c}=X" for c in currencies if c != "EUR"})
    history = _fetch_history(tickers + fx_tickers, window_years)
    if history.empty:
        return {}

    history = history.sort_index().ffill().bfill()
    fx_series: dict[str, pd.Series] = {"EUR": pd.Series(1.0, index=history.index)}
    for ccy in currencies:
        if ccy == "EUR":
            continue
        ft = f"EUR{ccy}=X"
        if ft in history.columns:
            fx_series[ccy] = history[ft].replace(0.0, np.nan).ffill().bfill()
        else:
            fx_series[ccy] = pd.Series(1.0, index=history.index)

    out: dict[str, pd.Series] = {}
    for ccy in currencies:
        ticker = ticker_map.get(ccy)
        if ticker is None or ticker not in history.columns:
            continue
        # Markt-EUR = native_index / fx_native_to_eur
        out[ccy] = (history[ticker] / fx_series[ccy]).dropna()
    return out


def fetch_eur_series_per_holding(
    holdings: list[ResolvedHolding],
    window_years: int,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Pro Holding eine EUR-Wert-Zeitreihe (= qty * native_price / fx_to_eur).

    Returns (df, tickers_used, missing_tickers). Spalten = stock_id.
    """
    if not holdings:
        return pd.DataFrame(), [], []

    stock_tickers = sorted({h.ticker for h in holdings})
    currencies = {h.currency for h in holdings}
    fx_tickers = sorted({f"EUR{c}=X" for c in currencies if c != "EUR"})

    history = _fetch_history(stock_tickers + fx_tickers, window_years)
    if history.empty:
        return pd.DataFrame(), [], stock_tickers

    history = history.sort_index().ffill().bfill()
    present = set(history.columns)
    missing = sorted(t for t in stock_tickers if t not in present)
    tickers_used = sorted(t for t in stock_tickers if t in present)

    fx_series: dict[str, pd.Series] = {"EUR": pd.Series(1.0, index=history.index)}
    for ccy in currencies:
        if ccy == "EUR":
            continue
        ft = f"EUR{ccy}=X"
        if ft in history.columns:
            fx_series[ccy] = history[ft].replace(0.0, np.nan).ffill().bfill()
        else:
            fx_series[ccy] = pd.Series(1.0, index=history.index)

    cols: dict[str, pd.Series] = {}
    for h in holdings:
        if h.ticker not in present:
            continue
        cols[h.stock_id] = history[h.ticker] * h.quantity / fx_series[h.currency]

    if not cols:
        return pd.DataFrame(), tickers_used, missing
    return pd.DataFrame(cols).dropna(how="all"), tickers_used, missing


def compute(
    holdings: Iterable[ResolvedHolding],
    window_years: int = 5,
) -> HistoricalResult:
    holdings = list(holdings)
    df, tickers_used, missing = fetch_eur_series_per_holding(holdings, window_years)
    if df.empty:
        return HistoricalResult(
            series=HistoricalSeries(dates=[], values_eur=[]),
            metrics=_empty_metrics(),
            tickers_used=tickers_used,
            missing_tickers=missing,
        )

    eq = df.sum(axis=1).dropna()
    if eq.empty:
        return HistoricalResult(
            series=HistoricalSeries(dates=[], values_eur=[]),
            metrics=_empty_metrics(),
            tickers_used=tickers_used,
            missing_tickers=missing,
        )

    dates = [d.strftime("%Y-%m-%d") for d in eq.index]
    values = [float(v) for v in eq.values]
    metrics = _compute_metrics(eq)

    return HistoricalResult(
        series=HistoricalSeries(dates=dates, values_eur=values),
        metrics=metrics,
        tickers_used=tickers_used,
        missing_tickers=missing,
    )


def _compute_metrics(eq: pd.Series) -> HistoricalMetrics:
    start = float(eq.iloc[0])
    end = float(eq.iloc[-1])
    days = int((eq.index[-1] - eq.index[0]).days) or 1
    years = days / 365.25

    total_return = (end / start - 1.0) if start > 0 else 0.0
    annualized = ((end / start) ** (1.0 / years) - 1.0) if start > 0 and years > 0 else 0.0

    # Tagesrenditen für Volatilität
    daily_returns = eq.pct_change().dropna()
    vol_daily = float(daily_returns.std()) if not daily_returns.empty else 0.0
    vol_annual = vol_daily * np.sqrt(252)

    # Max Drawdown
    cummax = eq.cummax()
    dd = (eq / cummax - 1.0).min()
    max_dd = float(dd) if pd.notna(dd) else 0.0

    return HistoricalMetrics(
        start_value=start,
        end_value=end,
        total_return_pct=total_return * 100,
        annualized_return_pct=annualized * 100,
        volatility_pct=vol_annual * 100,
        max_drawdown_pct=max_dd * 100,
        days=days,
    )


def _empty_metrics() -> HistoricalMetrics:
    return HistoricalMetrics(
        start_value=0.0,
        end_value=0.0,
        total_return_pct=0.0,
        annualized_return_pct=0.0,
        volatility_pct=0.0,
        max_drawdown_pct=0.0,
        days=0,
    )
