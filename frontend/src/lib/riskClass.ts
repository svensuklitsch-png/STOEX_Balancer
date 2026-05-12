import type { Batch, FundamentalsData, FundamentalsEntry } from "../types";

export type RiskClass = "defensive" | "neutral" | "aggressive";

/** Yahoo-Sektor-Strings (englisch) — Yahoo liefert sie so. */
const DEFENSIVE_SECTORS = new Set([
  "Utilities",
  "Consumer Defensive",
  "Consumer Staples",
  "Healthcare",
  "Health Care",
  "Real Estate",
  "REIT",
]);

const AGGRESSIVE_SECTORS = new Set([
  "Technology",
  "Communication Services",
  "Consumer Cyclical",
  "Consumer Discretionary",
]);

/** Klassifiziert eine Aktie als defensive / neutral / aggressive aus Yahoo-Fundamentaldaten.
 *
 * Score = Σ wᵢ · scoreᵢ / Σ wᵢ  über vorhandene Komponenten
 *   β-Score:      clamp(β − 1, [−1, +1])     (β=1 neutral; β<1 defensiv)
 *   Sektor-Score: defensive −1, aggressive +1, sonst 0
 *   Div-Score:    clamp(−20·yield, [−1, 0])  (5 % Yield → −1)
 *
 * Gewichte 0.5 / 0.3 / 0.2. Schwellen ±0.3.
 * Wenn keine Komponente verfügbar → null.
 */
export function classifyRisk(data: Partial<FundamentalsData>): {
  cls: RiskClass | null;
  score: number;
  parts: { beta: number | null; sector: number | null; div: number | null };
} {
  const beta = data.beta_yahoo ?? null;
  const sector = data.sector ?? null;
  const div = data.dividend_yield ?? null;

  const betaScore =
    beta === null || !isFinite(beta) ? null : Math.max(-1, Math.min(1, beta - 1.0));

  const sectorScore =
    sector === null
      ? null
      : DEFENSIVE_SECTORS.has(sector)
        ? -1
        : AGGRESSIVE_SECTORS.has(sector)
          ? +1
          : 0;

  const divScore =
    div === null || !isFinite(div) ? null : Math.max(-1, Math.min(0, -div * 20));

  const W_BETA = 0.5;
  const W_SECTOR = 0.3;
  const W_DIV = 0.2;
  let totalW = 0;
  let totalScore = 0;
  if (betaScore !== null)   { totalScore += W_BETA   * betaScore;   totalW += W_BETA; }
  if (sectorScore !== null) { totalScore += W_SECTOR * sectorScore; totalW += W_SECTOR; }
  if (divScore !== null)    { totalScore += W_DIV    * divScore;    totalW += W_DIV; }

  if (totalW === 0) {
    return { cls: null, score: 0, parts: { beta: betaScore, sector: sectorScore, div: divScore } };
  }
  const score = totalScore / totalW;
  const cls: RiskClass = score < -0.3 ? "defensive" : score > 0.3 ? "aggressive" : "neutral";
  return { cls, score, parts: { beta: betaScore, sector: sectorScore, div: divScore } };
}

export const RISK_LABEL: Record<RiskClass, string> = {
  defensive: "defensiv",
  neutral: "neutral",
  aggressive: "aggressiv",
};

export const RISK_COLOR: Record<RiskClass, string> = {
  defensive: "#66d9a8",
  neutral: "#a8b0bb",
  aggressive: "#fbbf24",
};

export interface BatchRiskMix {
  defensive: number;     // Anteil 0..1
  neutral: number;
  aggressive: number;
  unknown: number;       // Holdings ohne Klassifikation
  total_holdings: number;
}

/** EUR-gewichtete Risiko-Mischung eines Batches. */
export function batchRiskMix(
  batch: Batch,
  fundamentalsByTicker: Record<string, FundamentalsEntry>,
  tickerForStock: (stockId: string) => string | undefined,
  weightForHolding: (stockId: string, quantity: number) => number,
): BatchRiskMix | null {
  let totalW = 0;
  let wDef = 0;
  let wNeu = 0;
  let wAgg = 0;
  let wUnk = 0;

  for (const h of batch.holdings) {
    const w = weightForHolding(h.stock_id, h.quantity);
    if (w <= 0) continue;
    totalW += w;
    const ticker = tickerForStock(h.stock_id);
    const entry = ticker ? fundamentalsByTicker[ticker] : undefined;
    if (!entry) { wUnk += w; continue; }
    const { cls } = classifyRisk(entry.data);
    if (cls === "defensive") wDef += w;
    else if (cls === "aggressive") wAgg += w;
    else if (cls === "neutral") wNeu += w;
    else wUnk += w;
  }
  if (totalW === 0) return null;
  return {
    defensive: wDef / totalW,
    neutral: wNeu / totalW,
    aggressive: wAgg / totalW,
    unknown: wUnk / totalW,
    total_holdings: batch.holdings.length,
  };
}
