import { api } from "./api";
import { buildStockIndex, placedStockIds } from "./stocksIndex";
import type { Batch, DndItem, Holding, Portfolio, PricesResponse, Quote, StockNode, TreeNode } from "../types";

/**
 * Globaler App-Store. Hält:
 *  - Master-Daten: tree, portfolio (echte Wahrheit, geht ins Backend).
 *  - DnD-Sicht: libItems + batchDndItems (parallele Zone-Arrays, die
 *    svelte-dnd-action zur Laufzeit mutiert). Auf finalize wird das
 *    Portfolio aus diesen Arrays rekonstruiert und persistiert.
 */
function createStore() {
  let tree = $state<TreeNode[]>([]);
  let portfolio = $state<Portfolio>({ name: "Mein Portfolio", display_currency: "EUR", batches: [] });
  let libItems = $state<DndItem[]>([]);
  let batchDndItems = $state<Record<string, DndItem[]>>({});
  let prices = $state<Record<string, Quote>>({});
  let fx = $state<Record<string, number>>({ EUR: 1.0 });
  let pricesAsOf = $state<string>("");
  let loading = $state(true);
  let error = $state<string | null>(null);
  let saving = $state(false);
  let refreshingPrices = $state(false);

  const stockIndex = $derived(buildStockIndex(tree));

  async function load() {
    loading = true;
    error = null;
    try {
      const [s, p, pr] = await Promise.all([api.getStocks(), api.getPortfolio(), api.getPrices()]);
      tree = s.tree;
      portfolio = p;
      applyPrices(pr);
      rebuildDndFromPortfolio();
    } catch (e) {
      error = (e as Error).message;
    } finally {
      loading = false;
    }
  }

  function applyPrices(pr: PricesResponse) {
    prices = pr.prices;
    fx = pr.fx;
    pricesAsOf = pr.as_of;
  }

  async function refreshPrices() {
    refreshingPrices = true;
    error = null;
    try {
      applyPrices(await api.refreshPrices());
    } catch (e) {
      error = (e as Error).message;
    } finally {
      refreshingPrices = false;
    }
  }

  /** EUR-Wert eines Holdings = qty * eur_price (per Ticker). 0 wenn kein Kurs da. */
  function holdingValueEur(stockId: string, quantity: number): number {
    const s = stockIndex.get(stockId);
    if (!s) return 0;
    const q = prices[s.ticker];
    if (!q) return 0;
    return quantity * q.eur_price;
  }

  function batchValueEur(batch: Batch): number {
    return batch.holdings.reduce((sum, h) => sum + holdingValueEur(h.stock_id, h.quantity), 0);
  }

  function portfolioValueEur(): number {
    return portfolio.batches.reduce((sum, b) => sum + batchValueEur(b), 0);
  }

  /** Initialisiert / re-synchronisiert die DnD-Arrays aus dem Portfolio. */
  function rebuildDndFromPortfolio() {
    const placed = placedStockIds(portfolio.batches);
    const free: DndItem[] = [];
    stockIndex.forEach((s) => {
      if (!placed.has(s.id)) free.push({ id: s.id, stock_id: s.id, quantity: 0 });
    });
    libItems = free;
    const next: Record<string, DndItem[]> = {};
    for (const b of portfolio.batches) {
      next[b.id] = b.holdings.map((h) => ({ id: h.stock_id, stock_id: h.stock_id, quantity: h.quantity }));
    }
    batchDndItems = next;
  }

  function setLibItems(items: DndItem[]) {
    libItems = items;
  }
  function setBatchItems(batchId: string, items: DndItem[]) {
    batchDndItems = { ...batchDndItems, [batchId]: items };
  }

  /** Schreibt die DnD-Arrays zurück in `portfolio.batches.holdings`, dann PUT ans Backend. */
  function commitDndToPortfolio() {
    portfolio.batches = portfolio.batches.map((b) => {
      const items = batchDndItems[b.id] ?? [];
      const oldByStock = new Map(b.holdings.map((h) => [h.stock_id, h]));
      const holdings: Holding[] = items.map((it) => {
        const prev = oldByStock.get(it.stock_id);
        return {
          stock_id: it.stock_id,
          quantity: prev?.quantity ?? it.quantity ?? 0,
          avg_cost_eur: prev?.avg_cost_eur ?? null,
        };
      });
      return { ...b, holdings };
    });
    void save();
  }

  async function save() {
    saving = true;
    error = null;
    try {
      const fresh = await api.putPortfolio($state.snapshot(portfolio) as Portfolio);
      portfolio = fresh;
    } catch (e) {
      error = (e as Error).message;
      // Bei Fehler State aus DnD-Sicht neu aufbauen (Server hat sich nicht geändert)
    } finally {
      saving = false;
    }
  }

  function addBatch(name: string, color: string): string {
    const id = `batch_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
    portfolio.batches = [...portfolio.batches, { id, name, color, holdings: [] }];
    batchDndItems = { ...batchDndItems, [id]: [] };
    void save();
    return id;
  }

  function updateBatch(id: string, patch: Partial<Pick<Batch, "name" | "color">>) {
    portfolio.batches = portfolio.batches.map((b) => (b.id === id ? { ...b, ...patch } : b));
    void save();
  }

  function deleteBatch(id: string) {
    const removed = portfolio.batches.find((b) => b.id === id);
    portfolio.batches = portfolio.batches.filter((b) => b.id !== id);
    const { [id]: _gone, ...rest } = batchDndItems;
    batchDndItems = rest;
    // Holdings des gelöschten Batches gehen zurück in die Library
    if (removed) {
      libItems = [
        ...libItems,
        ...removed.holdings.map((h) => ({ id: h.stock_id, stock_id: h.stock_id, quantity: 0 })),
      ];
    }
    void save();
  }

  function setHoldingQuantity(batchId: string, stockId: string, qty: number) {
    portfolio.batches = portfolio.batches.map((b) =>
      b.id !== batchId
        ? b
        : { ...b, holdings: b.holdings.map((h) => (h.stock_id === stockId ? { ...h, quantity: qty } : h)) },
    );
    void save();
  }

  function getStock(id: string): StockNode | undefined {
    return stockIndex.get(id);
  }

  return {
    get tree() {
      return tree;
    },
    get portfolio() {
      return portfolio;
    },
    get libItems() {
      return libItems;
    },
    get batchDndItems() {
      return batchDndItems;
    },
    get loading() {
      return loading;
    },
    get error() {
      return error;
    },
    get saving() {
      return saving;
    },
    get prices() {
      return prices;
    },
    get fx() {
      return fx;
    },
    get pricesAsOf() {
      return pricesAsOf;
    },
    get refreshingPrices() {
      return refreshingPrices;
    },
    holdingValueEur,
    batchValueEur,
    portfolioValueEur,
    refreshPrices,
    load,
    setLibItems,
    setBatchItems,
    commitDndToPortfolio,
    addBatch,
    updateBatch,
    deleteBatch,
    setHoldingQuantity,
    getStock,
  };
}

export const store = createStore();
