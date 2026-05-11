import type { Portfolio, StocksResponse } from "../types";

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
};
