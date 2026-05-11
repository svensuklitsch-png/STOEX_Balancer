import type {
  AnalystEstimate,
  EstimateIn,
  HistoricalRequest,
  HistoricalResponse,
  CombinedRequest,
  CombinedResponse,
  MonteCarloRequest,
  MonteCarloResponse,
  Portfolio,
  PricesResponse,
  StocksResponse,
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
};
