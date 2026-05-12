import type { Batch, FundamentalsData, FundamentalsEntry } from "../types";

/** Welche Felder sind Prozentsätze (×100 fürs Anzeigen). */
export const PCT_FIELDS: (keyof FundamentalsData)[] = [
  "roe",
  "net_margin",
  "revenue_growth",
  "earnings_growth",
  "dividend_yield",
  "payout_ratio",
];

export const LABEL: Record<keyof FundamentalsData, string> = {
  kgv_trailing: "KGV (trail.)",
  kgv_forward: "KGV (forw.)",
  kbv: "KBV",
  kuv: "KUV",
  roe: "ROE",
  net_margin: "Nettomarge",
  revenue_growth: "Umsatzwachstum",
  earnings_growth: "Gewinnwachstum",
  dividend_yield: "Div.-Rendite",
  payout_ratio: "Payout-Ratio",
  market_cap: "Marktkap.",
  recommendation_mean: "Konsens (1=Buy)",
  target_mean_price: "Kursziel Ø",
  num_analysts: "# Analysten",
};

/** Gruppierte Reihenfolge für die Anzeige. */
export const GROUPS: { title: string; fields: (keyof FundamentalsData)[] }[] = [
  { title: "Bewertung", fields: ["kgv_trailing", "kgv_forward", "kbv", "kuv"] },
  { title: "Profit",    fields: ["roe", "net_margin"] },
  { title: "Wachstum",  fields: ["revenue_growth", "earnings_growth"] },
  { title: "Dividende", fields: ["dividend_yield", "payout_ratio"] },
  { title: "Größe",     fields: ["market_cap"] },
  { title: "Konsens",   fields: ["recommendation_mean", "target_mean_price", "num_analysts"] },
];

/** Formatiert einen Wert für ein gegebenes Feld. null/undefined → "—". */
export function formatValue(field: keyof FundamentalsData, value: number | null | undefined): string {
  if (value === null || value === undefined || !isFinite(value)) return "—";
  if (PCT_FIELDS.includes(field)) {
    return `${(value * 100).toFixed(1)} %`;
  }
  if (field === "market_cap") return formatMarketCap(value);
  if (field === "num_analysts") return value.toFixed(0);
  if (field === "recommendation_mean") return value.toFixed(1);
  if (field === "target_mean_price") return value.toFixed(2);
  // KGV/KBV/KUV
  return value.toFixed(1);
}

/** Berechnet EUR-gewichteten Mittelwert pro Kennzahl über die Holdings eines Batches.
 *
 * @param batch                  Batch mit Holdings
 * @param fundamentalsByTicker   Cache: ticker → entry
 * @param tickerForStock         Helper stock_id → ticker (oder null)
 * @param weightForHolding       Helper stock_id, qty → EUR-Gewicht (0 ⇒ Holding wird übersprungen)
 */
export interface BatchAggregate {
  data: Partial<FundamentalsData>;
  coverage: Partial<Record<keyof FundamentalsData, { present: number; total: number }>>;
  /** Anzahl Holdings mit überhaupt Cache-Eintrag (für "0/5 geladen"-Hinweis). */
  holdings_with_cache: number;
  /** Anzahl Holdings im Batch (Nenner). */
  total_holdings: number;
  /** Ältester ts in dem Aggregat — als Stand-Anzeige. */
  oldest_ts: string | null;
}

export function aggregateBatch(
  batch: Batch,
  fundamentalsByTicker: Record<string, FundamentalsEntry>,
  tickerForStock: (stockId: string) => string | undefined,
  weightForHolding: (stockId: string, quantity: number) => number,
): BatchAggregate {
  const data: Partial<FundamentalsData> = {};
  const coverage: Partial<Record<keyof FundamentalsData, { present: number; total: number }>> = {};
  let holdings_with_cache = 0;
  let oldest_ts: string | null = null;

  const fields = Object.values(LABEL) as string[];      // nicht direkt nutzbar, brauchen Keys:
  const keys = Object.keys(LABEL) as (keyof FundamentalsData)[];

  // pro Feld: sum_weighted_values, sum_weights, count_present
  const sumW: Record<string, number> = {};
  const sumWV: Record<string, number> = {};
  const present: Record<string, number> = {};
  for (const k of keys) { sumW[k] = 0; sumWV[k] = 0; present[k] = 0; }

  const total = batch.holdings.length;
  for (const h of batch.holdings) {
    const ticker = tickerForStock(h.stock_id);
    const w = weightForHolding(h.stock_id, h.quantity);
    if (!ticker) continue;
    const entry = fundamentalsByTicker[ticker];
    if (!entry) continue;
    holdings_with_cache += 1;
    if (!oldest_ts || entry.ts < oldest_ts) oldest_ts = entry.ts;
    if (w <= 0) continue;   // kein Gewicht → skip (z.B. fehlt Preis)
    for (const k of keys) {
      const v = entry.data[k];
      if (v === null || v === undefined || !isFinite(v as number)) continue;
      sumW[k] += w;
      sumWV[k] += w * (v as number);
      present[k] += 1;
    }
  }

  for (const k of keys) {
    coverage[k] = { present: present[k], total };
    if (sumW[k] > 0) {
      data[k] = sumWV[k] / sumW[k];
    } else {
      data[k] = null;
    }
  }

  return { data, coverage, holdings_with_cache, total_holdings: total, oldest_ts };
}

/** Welche Felder zeigen wir in der Kompakt-Zeile (Batch-Header). */
export const COMPACT_FIELDS: (keyof FundamentalsData)[] = [
  "kgv_trailing",
  "roe",
  "revenue_growth",
  "dividend_yield",
  "market_cap",
];

function formatMarketCap(v: number): string {
  const abs = Math.abs(v);
  if (abs >= 1e12) return `${(v / 1e12).toFixed(2)} Bio.`;
  if (abs >= 1e9) return `${(v / 1e9).toFixed(2)} Mrd.`;
  if (abs >= 1e6) return `${(v / 1e6).toFixed(0)} Mio.`;
  return v.toLocaleString("de-DE");
}

/** Farb-Klasse abhängig von Wert (positiv/negativ) für Wachstum, ROE etc. */
export function colorClassFor(field: keyof FundamentalsData, value: number | null | undefined): string {
  if (value === null || value === undefined || !isFinite(value)) return "";
  // Konsens: 1 = Buy (gut), 5 = Sell (schlecht)
  if (field === "recommendation_mean") {
    if (value <= 2.0) return "up";
    if (value >= 3.5) return "down";
    return "";
  }
  // Wachstums-/Profit-Felder: positiv = grün, negativ = rot
  if (["roe", "net_margin", "revenue_growth", "earnings_growth", "dividend_yield"].includes(field)) {
    if (value > 0) return "up";
    if (value < 0) return "down";
  }
  return "";
}
