import type {
  AnalystEstimate,
  EstimateIn,
  GroupIn,
  GroupNode,
  ProbeResult,
  StockIn,
  StockNode,
  StockPatch,
  HistoricalRequest,
  HistoricalResponse,
  CombinedRequest,
  CombinedResponse,
  MonteCarloRequest,
  MonteCarloResponse,
  ScenarioSimRequest,
  ScenarioSimResponse,
  Portfolio,
  PricesResponse,
  Scenario,
  ScenarioIn,
  ScenarioPatch,
  StocksResponse,
  FundamentalsResponse,
  FundamentalsEntry,
  MarketIndicators,
  PortfolioIndex,
  PortfolioMeta,
  PortfolioExport,
  ImportResult,
  CorrelationRequest,
  CorrelationResponse,
  MacroIndicatorList,
} from "../types";

async function jsonOrThrow<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text}`);
  }
  return res.json();
}

export const api = {
  getStocks: () => fetch("/api/stocks").then((r) => jsonOrThrow<StocksResponse>(r)),
  getPortfolio: () => fetch("/api/portfolio").then((r) => jsonOrThrow<Portfolio>(r)),
  putPortfolio: (p: Portfolio) =>
    fetch("/api/portfolio", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(p),
    }).then((r) => jsonOrThrow<Portfolio>(r)),
  getPrices: () => fetch("/api/prices").then((r) => jsonOrThrow<PricesResponse>(r)),
  refreshPrices: () =>
    fetch("/api/prices/refresh", { method: "POST" }).then((r) => jsonOrThrow<PricesResponse>(r)),
  addEstimate: (stockId: string, body: EstimateIn) =>
    fetch(`/api/stocks/${encodeURIComponent(stockId)}/estimates`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<AnalystEstimate>(r)),
  deleteEstimate: async (stockId: string, estId: string) => {
    const res = await fetch(
      `/api/stocks/${encodeURIComponent(stockId)}/estimates/${encodeURIComponent(estId)}`,
      { method: "DELETE" },
    );
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  },
  simHistorical: (body: HistoricalRequest) =>
    fetch("/api/sim/historical", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<HistoricalResponse>(r)),
  simMonteCarlo: (body: MonteCarloRequest) =>
    fetch("/api/sim/montecarlo", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<MonteCarloResponse>(r)),
  simCombined: (body: CombinedRequest) =>
    fetch("/api/sim/combined", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<CombinedResponse>(r)),
  simScenario: (body: ScenarioSimRequest) =>
    fetch("/api/sim/scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<ScenarioSimResponse>(r)),

  // Stock-Verwaltung
  probeTicker: (ticker: string) =>
    fetch(`/api/stocks/probe?ticker=${encodeURIComponent(ticker)}`).then((r) => jsonOrThrow<ProbeResult>(r)),
  addStock: (body: StockIn) =>
    fetch("/api/stocks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<StockNode>(r)),
  patchStock: (id: string, patch: StockPatch) =>
    fetch(`/api/stocks/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }).then((r) => jsonOrThrow<StockNode>(r)),
  deleteStock: async (id: string) => {
    const res = await fetch(`/api/stocks/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  },
  addGroup: (body: GroupIn) =>
    fetch("/api/stocks/groups", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<GroupNode>(r)),
  deleteGroup: async (id: string) => {
    const res = await fetch(`/api/stocks/groups/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  },

  // Fundamentaldaten
  getFundamentals: () => fetch("/api/fundamentals").then((r) => jsonOrThrow<FundamentalsResponse>(r)),
  refreshFundamentals: () =>
    fetch("/api/fundamentals/refresh", { method: "POST" }).then((r) => jsonOrThrow<FundamentalsResponse>(r)),
  refreshFundamentalsOne: (stockId: string) =>
    fetch(`/api/fundamentals/refresh/${encodeURIComponent(stockId)}`, { method: "POST" }).then((r) =>
      jsonOrThrow<{ ticker: string; ts: string; data: FundamentalsEntry["data"] }>(r),
    ),

  // Szenarien
  getScenarios: () => fetch("/api/scenarios").then((r) => jsonOrThrow<{ scenarios: Scenario[] }>(r)),
  addScenario: (body: ScenarioIn) =>
    fetch("/api/scenarios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<Scenario>(r)),
  patchScenario: (id: string, body: ScenarioPatch) =>
    fetch(`/api/scenarios/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<Scenario>(r)),
  deleteScenario: async (id: string) => {
    const res = await fetch(`/api/scenarios/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  },

  // Korrelationsmatrix
  computeCorrelation: (body: CorrelationRequest) =>
    fetch("/api/correlation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => jsonOrThrow<CorrelationResponse>(r)),

  // Makro-Indikatoren (FRED + yfinance, langer Cache)
  getMacroIndicators: (forceRefresh = false) =>
    fetch(`/api/macro/indicators${forceRefresh ? "?force_refresh=true" : ""}`).then((r) =>
      jsonOrThrow<MacroIndicatorList>(r),
    ),

  // Marktindikatoren
  getMarketIndicators: (forceRefresh = false) =>
    fetch(`/api/market/indicators${forceRefresh ? "?force_refresh=true" : ""}`).then((r) =>
      jsonOrThrow<MarketIndicators>(r),
    ),

  // Multi-Portfolio
  getPortfolios: () => fetch("/api/portfolios").then((r) => jsonOrThrow<PortfolioIndex>(r)),
  createPortfolio: (name: string) =>
    fetch("/api/portfolios", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }).then((r) => jsonOrThrow<PortfolioMeta>(r)),
  renamePortfolio: (id: string, name: string) =>
    fetch(`/api/portfolios/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }).then((r) => jsonOrThrow<PortfolioMeta>(r)),
  deletePortfolio: async (id: string) => {
    const res = await fetch(`/api/portfolios/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  },
  activatePortfolio: (id: string) =>
    fetch(`/api/portfolios/${encodeURIComponent(id)}/activate`, { method: "POST" }).then((r) =>
      jsonOrThrow<PortfolioIndex>(r),
    ),
  exportPortfolio: (id: string) =>
    fetch(`/api/portfolios/${encodeURIComponent(id)}/export`).then((r) =>
      jsonOrThrow<PortfolioExport>(r),
    ),
  importPortfolio: (data: PortfolioExport, nameOverride?: string) => {
    const q = nameOverride ? `?name=${encodeURIComponent(nameOverride)}` : "";
    return fetch(`/api/portfolios/import${q}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => jsonOrThrow<ImportResult>(r));
  },
};
