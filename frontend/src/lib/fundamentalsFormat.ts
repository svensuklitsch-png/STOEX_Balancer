import type { Batch, FundamentalsData, FundamentalsEntry } from "../types";

/** Welche Felder sind Prozentsätze (×100 fürs Anzeigen). */
export const PCT_FIELDS: (keyof FundamentalsData)[] = [
  "roe",
  "roa",
  "net_margin",
  "operating_margin",
  "gross_margin",
  "revenue_growth",
  "earnings_growth",
  "earnings_quarterly_growth",
  "dividend_yield",
  "payout_ratio",
  "five_year_avg_div_yield",
  "fifty_two_week_change",
];

/** Klassifikations-/String-Felder (keine Aggregation). */
export const STRING_FIELDS: (keyof FundamentalsData)[] = ["sector", "industry", "country"];

export const LABEL: Record<keyof FundamentalsData, string> = {
  kgv_trailing: "KGV (trail.)",
  kgv_forward: "KGV (forw.)",
  kbv: "KBV",
  kuv: "KUV",
  ev_ebitda: "EV / EBITDA",
  ev_revenue: "EV / Umsatz",
  peg: "PEG",
  roe: "ROE",
  roa: "ROA",
  net_margin: "Nettomarge",
  operating_margin: "Operativ-Marge",
  gross_margin: "Bruttomarge",
  revenue_growth: "Umsatzwachstum",
  earnings_growth: "Gewinnwachstum",
  earnings_quarterly_growth: "Gewinn (Q-YoY)",
  debt_to_equity: "Debt / Equity",
  current_ratio: "Current Ratio",
  quick_ratio: "Quick Ratio",
  beta_yahoo: "β (Yahoo)",
  dividend_yield: "Div.-Rendite",
  payout_ratio: "Payout-Ratio",
  five_year_avg_div_yield: "Div.-Rendite (Ø 5J)",
  market_cap: "Marktkap.",
  enterprise_value: "Enterprise Value",
  recommendation_mean: "Konsens (1=Buy)",
  target_mean_price: "Kursziel Ø",
  target_low_price: "Kursziel min.",
  target_high_price: "Kursziel max.",
  num_analysts: "# Analysten",
  fifty_two_week_low: "52w Tief",
  fifty_two_week_high: "52w Hoch",
  fifty_two_week_change: "52w Veränd.",
  current_price: "Akt. Kurs",
  sector: "Sektor",
  industry: "Industrie",
  country: "Land",
};

/** Gruppierte Reihenfolge für die Anzeige. */
export const GROUPS: { title: string; fields: (keyof FundamentalsData)[] }[] = [
  { title: "Bewertung",      fields: ["kgv_trailing", "kgv_forward", "kbv", "kuv", "ev_ebitda", "ev_revenue", "peg"] },
  { title: "Profit",         fields: ["roe", "roa", "net_margin", "operating_margin", "gross_margin"] },
  { title: "Wachstum",       fields: ["revenue_growth", "earnings_growth", "earnings_quarterly_growth"] },
  { title: "Sicherheit",     fields: ["debt_to_equity", "current_ratio", "quick_ratio", "beta_yahoo"] },
  { title: "Dividende",      fields: ["dividend_yield", "payout_ratio", "five_year_avg_div_yield"] },
  { title: "Größe",          fields: ["market_cap", "enterprise_value"] },
  { title: "Konsens",        fields: ["recommendation_mean", "target_mean_price", "target_low_price", "target_high_price", "num_analysts"] },
  { title: "Range",          fields: ["fifty_two_week_low", "current_price", "fifty_two_week_high", "fifty_two_week_change"] },
  { title: "Klassifikation", fields: ["sector", "industry", "country"] },
];

/** Formatiert einen Wert für ein gegebenes Feld. null/undefined → "—". */
export function formatValue(
  field: keyof FundamentalsData,
  value: number | string | null | undefined,
): string {
  if (value === null || value === undefined) return "—";
  // String-Felder (Sektor / Industrie / Land)
  if (STRING_FIELDS.includes(field)) {
    return typeof value === "string" ? value : "—";
  }
  if (typeof value !== "number" || !isFinite(value)) return "—";
  if (PCT_FIELDS.includes(field)) {
    return `${(value * 100).toFixed(1)} %`;
  }
  if (field === "market_cap" || field === "enterprise_value") return formatMarketCap(value);
  if (field === "num_analysts") return value.toFixed(0);
  if (field === "recommendation_mean") return value.toFixed(1);
  if (["target_mean_price", "target_low_price", "target_high_price",
       "fifty_two_week_low", "fifty_two_week_high", "current_price"].includes(field)) {
    return value.toFixed(2);
  }
  if (field === "debt_to_equity") return value.toFixed(1);   // Yahoo liefert z.B. 88.5 (Prozent-Style)
  // KGV/KBV/KUV/EV-Mult/PEG/Beta/Ratio-Felder
  return value.toFixed(2);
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

  // Nur numerische Felder aggregieren (String-Felder wie sector sind nicht mittelbar).
  const keys = (Object.keys(LABEL) as (keyof FundamentalsData)[])
    .filter((k) => !STRING_FIELDS.includes(k));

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
      if (typeof v !== "number" || !isFinite(v)) continue;
      sumW[k] += w;
      sumWV[k] += w * v;
      present[k] += 1;
    }
  }

  for (const k of keys) {
    coverage[k] = { present: present[k], total };
    if (sumW[k] > 0) {
      (data as Record<string, number | null>)[k] = sumWV[k] / sumW[k];
    } else {
      (data as Record<string, number | null>)[k] = null;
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
export function colorClassFor(
  field: keyof FundamentalsData,
  value: number | string | null | undefined,
): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return "";
  if (!isFinite(value)) return "";
  // Konsens: 1 = Buy (gut), 5 = Sell (schlecht)
  if (field === "recommendation_mean") {
    if (value <= 2.0) return "up";
    if (value >= 3.5) return "down";
    return "";
  }
  // Wachstums-/Profit-Felder + 52w-Veränderung: positiv = grün, negativ = rot
  if ([
    "roe", "roa", "net_margin", "operating_margin", "gross_margin",
    "revenue_growth", "earnings_growth", "earnings_quarterly_growth",
    "dividend_yield", "fifty_two_week_change",
  ].includes(field)) {
    if (value > 0) return "up";
    if (value < 0) return "down";
  }
  return "";
}
