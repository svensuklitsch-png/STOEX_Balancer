export type AssetClass = "stock" | "etf" | "bond" | "cash";

export interface AnalystEstimate {
  id: string;
  date: string;
  growth_pct: number;
  source: string;
}

export interface EstimateIn {
  growth_pct: number;
  source: string;
}

export interface StockIn {
  ticker: string;
  name: string;
  currency: string;
  asset_class?: AssetClass;
  group_id?: string | null;
}

export interface StockPatch {
  ticker?: string;
  name?: string;
  currency?: string;
  asset_class?: AssetClass;
  group_id?: string | null;
  model_override?: ModelOverride | null;
}

export interface GroupIn {
  name: string;
  parent_id?: string | null;
}

export interface ProbeResult {
  ticker: string;
  found: boolean;
  last_price?: number;
  currency?: string | null;
  exchange?: string | null;
  name?: string | null;
  error?: string | null;
}

export interface StockNode {
  id: string;
  type: "stock";
  ticker: string;
  name: string;
  currency: string;
  asset_class: AssetClass;
  analyst_estimates: AnalystEstimate[];
  model_override?: ModelOverride;
}

export interface GroupNode {
  id: string;
  type: "group";
  name: string;
  children: TreeNode[];
}

export type TreeNode = StockNode | GroupNode;

export interface StocksResponse {
  tree: TreeNode[];
}

export interface Holding {
  stock_id: string;
  quantity: number;
  avg_cost_eur?: number | null;
  note?: string | null;
}

export interface Batch {
  id: string;
  name: string;
  color: string;
  holdings: Holding[];
}

export interface Portfolio {
  name: string;
  display_currency: string;
  batches: Batch[];
}

/** DnD-Item: was während des Ziehens hin- und hergeschoben wird. */
export interface DndItem {
  /** Eindeutige ID für dnd-action — gleich stock_id, da Move-Semantik */
  id: string;
  stock_id: string;
  quantity: number;
}

export interface Quote {
  price: number;
  currency: string;
  eur_price: number;
  ts: string;
}

/** Fundamentaldaten pro Ticker — alle Felder optional/null bei Fehlen. */
export interface FundamentalsData {
  // Bewertung
  kgv_trailing: number | null;
  kgv_forward: number | null;
  kbv: number | null;
  kuv: number | null;
  ev_ebitda: number | null;
  ev_revenue: number | null;
  peg: number | null;
  // Profitabilität
  roe: number | null;
  roa: number | null;
  net_margin: number | null;
  operating_margin: number | null;
  gross_margin: number | null;
  // Wachstum
  revenue_growth: number | null;
  earnings_growth: number | null;
  earnings_quarterly_growth: number | null;
  // Sicherheit
  debt_to_equity: number | null;
  current_ratio: number | null;
  quick_ratio: number | null;
  beta_yahoo: number | null;
  // Dividende
  dividend_yield: number | null;
  payout_ratio: number | null;
  five_year_avg_div_yield: number | null;
  // Größe
  market_cap: number | null;
  enterprise_value: number | null;
  // Analystenkonsens
  recommendation_mean: number | null;
  target_mean_price: number | null;
  target_low_price: number | null;
  target_high_price: number | null;
  num_analysts: number | null;
  // Range
  fifty_two_week_low: number | null;
  fifty_two_week_high: number | null;
  fifty_two_week_change: number | null;
  current_price: number | null;
  // Klassifikation (Strings)
  sector: string | null;
  industry: string | null;
  country: string | null;
}

export interface FundamentalsEntry {
  ts: string;
  data: FundamentalsData;
}

export interface FundamentalsResponse {
  fundamentals: Record<string, FundamentalsEntry>;   // key = ticker
  refreshed_count?: number;
  requested_count?: number;
}

export interface PricesResponse {
  prices: Record<string, Quote>;
  fx: Record<string, number>;
  as_of: string;
}

export type SimScope = "portfolio" | "batches" | "stocks";

export interface Selection {
  scope: SimScope;
  ids?: string[];
}

export interface HistoricalRequest {
  selection: Selection;
  window_years?: number;
}

export interface HistoricalMetrics {
  start_value: number;
  end_value: number;
  total_return_pct: number;
  annualized_return_pct: number;
  volatility_pct: number;
  max_drawdown_pct: number;
  days: number;
}

export interface HistoricalResponse {
  dates: string[];
  values_eur: number[];
  metrics: HistoricalMetrics;
  tickers_used: string[];
  missing_tickers: string[];
  selection: Selection;
  window_years: number;
}

export type DriftMode = "historical" | "analyst" | "analyst_blend" | "capm" | "capm_yahoo" | "zero";
export type DistributionMode = "normal" | "student_t" | "bootstrap";
export type VolatilityMode = "constant" | "ewma";

export interface ModelChoice {
  drift: DriftMode;
  distribution: DistributionMode;
  volatility: VolatilityMode;
  analyst_weight: number;            // 0..1, für analyst_blend
  capm_rf: number;                   // p.a. (0.02 = 2 %)
  capm_market_return: number;        // p.a. (0.07 = 7 %)
  capm_market_tickers: Record<string, string>;  // currency → ticker
  student_t_df: number;              // ν, > 2
  bootstrap_block_size: number;      // Handelstage
  ewma_lambda: number;               // 0.5..1.0 exklusiv, default 0.94
}

export const DEFAULT_MODEL_CHOICE: ModelChoice = {
  drift: "historical",
  distribution: "normal",
  volatility: "constant",
  analyst_weight: 0.5,
  capm_rf: 0.02,
  capm_market_return: 0.07,
  capm_market_tickers: {
    USD: "^GSPC",
    EUR: "^STOXX50E",
    GBP: "^FTSE",
    CHF: "^SSMI",
    JPY: "^N225",
    CAD: "^GSPTSE",
    AUD: "^AXJO",
  },
  student_t_df: 5.0,
  bootstrap_block_size: 5,
  ewma_lambda: 0.94,
};

/** Welche Modi sind in welcher Phase real implementiert. */
export const IMPLEMENTED_DRIFT: DriftMode[] = ["historical", "analyst", "analyst_blend", "capm", "capm_yahoo", "zero"];
export const IMPLEMENTED_DISTRIBUTION: DistributionMode[] = ["normal", "student_t", "bootstrap"];
export const IMPLEMENTED_VOLATILITY: VolatilityMode[] = ["constant", "ewma"];

export interface ModelOverride {
  drift: DriftMode | null;
}

export interface MonteCarloRequest {
  selection: Selection;
  horizon_years: number;
  n_paths: number;
  history_window_years?: number;
  seed?: number | null;
  models?: ModelChoice | null;
  /** Multi-Slot-Modus: bis zu 4 ModelChoices parallel → Pool-Sampling. */
  model_slots?: ModelChoice[] | null;
}

export interface MonteCarloStats {
  start_value: number;
  median_end: number;
  p5_end: number;
  p25_end: number;
  p75_end: number;
  p95_end: number;
  expected_end: number;
  /** VaR(95 %, Horizont): start − P5. Positiv = Verlust, negativ = Gewinn sogar im schlechtesten Fünftel. */
  var_95_eur: number;
  /** CVaR / Expected Shortfall (95 %): E[start − end | end ≤ P5]. Immer ≥ var_95_eur. */
  cvar_95_eur: number;
  n_paths: number;
  horizon_days: number;
  n_history_days: number;
}

export interface MonteCarloResponse {
  dates: string[];
  percentiles: number[];
  bands: Record<string, number[]>;
  sample_paths: number[][];
  stats: MonteCarloStats;
  tickers_used: string[];
  missing_tickers: string[];
  selection: Selection;
  horizon_years: number;
  error: string | null;
  models?: ModelChoice;
  stock_overrides?: Record<string, DriftMode>;
  /** Multi-Slot-Modus: pro Slot ein Pfad der Median-Werte (length = days+1). */
  slot_median_paths?: number[][];
  /** Multi-Slot-Modus: pro Slot der End-Median. */
  slot_median_ends?: number[];
  n_slots_used?: number;
  model_slots?: ModelChoice[];
}

export interface CombinedRequest extends MonteCarloRequest {
  shocks: Record<string, number>;                 // leer = kein Initial-Schock
  scenarios?: ScenarioConfigInput[];              // leer/fehlt = keine Szenarien
  analyst_weight?: number;                        // 0..1, 0 = ignore
  /** Multi-Slot Pool-Sampling (max 4). Wenn aktiv, hat es Vorrang vor ``models``. */
  model_slots?: ModelChoice[] | null;
}

export interface CombinedResponse extends MonteCarloResponse {
  shocks: Record<string, number>;
  scenarios?: ScenarioConfigInput[];
  analyst_weight?: number;
  analyst_growth_used?: Record<string, number>;
}

export interface ScenarioConfigInput {
  id: string;
  scale: number;          // 0..2 (= 0..200 %)
  duration_days: number;  // 0..5040
  offset_days: number;    // 0..5040, Startzeitpunkt
}

export interface ScenarioSimRequest extends MonteCarloRequest {
  scenarios: ScenarioConfigInput[];
}

export interface ScenarioSimResponse extends MonteCarloResponse {
  scenarios: ScenarioConfigInput[];
}

export interface Scenario {
  id: string;
  name: string;
  color: string;
  shocks: Record<string, number>; // batch_id -> pct
  created_at: string;
}

export interface ScenarioIn {
  name: string;
  color?: string;
  shocks: Record<string, number>;
}

export interface ScenarioPatch {
  name?: string;
  color?: string;
  shocks?: Record<string, number>;
}

/** Marktindikatoren — Fear & Greed, VIX, Indizes. */
export interface FngEntry {
  value: number | null;
  rating: string | null;
  ts: string | null;
  previous_close?: number | null;
  stale?: boolean;
  error?: string;
}

export interface VixEntry {
  value: number | null;
  change_pct: number | null;
  ts: string | null;
  stale?: boolean;
  error?: string;
}

export interface IndexEntry {
  label: string;
  ticker: string;
  value: number | null;
  change_pct: number | null;
  ts: string | null;
}

export type IndexKey = "dax" | "atx" | "ftse" | "sp500" | "ndx" | "nikkei" | "hsi";

/** Multi-Portfolio: Index-Meta. */
export interface PortfolioMeta {
  id: string;
  name: string;
  modified_at: string;
}

export interface PortfolioIndex {
  version: number;
  active_id: string;
  portfolios: PortfolioMeta[];
}

export interface ExportedStock {
  id: string;
  ticker: string;
  name: string;
  currency: string;
  asset_class?: string;
}

export interface PortfolioExport {
  version: number;
  exported_at: string;
  portfolio: Portfolio;
  stocks: ExportedStock[];
}

export interface ImportResult extends PortfolioMeta {
  stocks_added: number;
}

export interface MarketIndicators {
  cnn_fng: FngEntry;
  crypto_fng: FngEntry;
  vix: VixEntry;
  indizes: Record<IndexKey, IndexEntry> & { stale?: boolean; error?: string };
  as_of: string;
}

export interface MacroSeries {
  dates: string[];
  values: number[];
}

export interface MacroIndicator {
  id: string;
  name: string;
  unit: string;
  value: number | null;
  prev: number | null;
  delta: number | null;
  direction: "lower_better" | "higher_better" | "neutral_target" | "neutral";
  thresholds: number[];
  as_of: string | null;
  sparkline: MacroSeries;
  history: MacroSeries;
  stale?: boolean;
  error?: string;
}

export interface MacroIndicatorList {
  indicators: MacroIndicator[];
}

export interface CorrelationRequest {
  window_years?: number;
  stock_ids?: string[] | null;
}

export interface CorrelationStockInfo {
  stock_id: string;
  ticker: string;
  name: string;
  batch_id: string | null;
  batch_name: string | null;
}

export interface CorrelationResponse {
  labels: string[];
  stock_info: CorrelationStockInfo[];
  matrix: (number | null)[][];
  window_years: number;
  n_days: number;
  missing_tickers: string[];
  error: string | null;
}
