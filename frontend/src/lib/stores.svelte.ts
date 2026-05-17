import { api } from "./api";
import { buildStockIndex, placedStockIds } from "./stocksIndex";
import type {
  AnalystEstimate,
  Batch,
  DndItem,
  EstimateIn,
  FundamentalsEntry,
  GroupIn,
  GroupNode,
  Holding,
  MacroIndicatorList,
  MarketIndicators,
  PortfolioExport,
  PortfolioIndex,
  Portfolio,
  PricesResponse,
  Quote,
  Scenario,
  ScenarioIn,
  ScenarioPatch,
  StockIn,
  StockNode,
  StockPatch,
  TreeNode,
} from "../types";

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
  let modalStockId = $state<string | null>(null);
  let addStockModalOpen = $state(false);
  let scenariosModalOpen = $state(false);
  let scenarios = $state<Scenario[]>([]);
  /** Stress-Schock pro Batch in Prozent. 0 = unverändert. Nur in-memory (Phase 6 speichert Szenarien). */
  let stressByBatch = $state<Record<string, number>>({});
  /** Fundamentaldaten pro Ticker (KGV, ROE, …). Nur manuell refresht. */
  let fundamentals = $state<Record<string, FundamentalsEntry>>({});
  let refreshingFundamentals = $state(false);
  /** Marktindikatoren (Fear & Greed, VIX, Indizes). 15-min TTL im Backend. */
  let marketIndicators = $state<MarketIndicators | null>(null);
  let refreshingMarket = $state(false);
  /** Makro-Indikatoren (FRED + yfinance). 4/24-h TTL im Backend. */
  let macroIndicators = $state<MacroIndicatorList | null>(null);
  let refreshingMacro = $state(false);
  /** Multi-Portfolio: Index mit aktivem ID + Meta-Liste. */
  let portfolioIndex = $state<PortfolioIndex | null>(null);
  let switchingPortfolio = $state(false);

  const stockIndex = $derived(buildStockIndex(tree));

  async function load() {
    loading = true;
    error = null;
    try {
      const [s, p, pr, sc, fd, pi] = await Promise.all([
        api.getStocks(),
        api.getPortfolio(),
        api.getPrices(),
        api.getScenarios(),
        api.getFundamentals(),
        api.getPortfolios(),
      ]);
      tree = s.tree;
      portfolio = p;
      applyPrices(pr);
      scenarios = sc.scenarios;
      fundamentals = fd.fundamentals;
      portfolioIndex = pi;
      rebuildDndFromPortfolio();
    } catch (e) {
      error = (e as Error).message;
    } finally {
      loading = false;
    }
    // Marktindikatoren + Makro im Hintergrund — blockieren nicht den initial render.
    void loadMarketIndicators(false);
    void loadMacroIndicators(false);
  }

  /** Wechselt das aktive Portfolio, lädt anschließend alle Daten neu. */
  async function switchPortfolio(id: string): Promise<void> {
    if (portfolioIndex?.active_id === id) return;
    switchingPortfolio = true;
    error = null;
    try {
      portfolioIndex = await api.activatePortfolio(id);
      // Stress-Slider verlieren beim Wechsel ihren Bezug
      stressByBatch = {};
      // Portfolio + Tree (stocks) neu laden — Tree weil Import-Stocks neu sein können
      const [s, p] = await Promise.all([api.getStocks(), api.getPortfolio()]);
      tree = s.tree;
      portfolio = p;
      rebuildDndFromPortfolio();
    } catch (e) {
      error = (e as Error).message;
    } finally {
      switchingPortfolio = false;
    }
  }

  async function createPortfolio(name: string): Promise<void> {
    error = null;
    try {
      const meta = await api.createPortfolio(name);
      portfolioIndex = await api.getPortfolios();
      await switchPortfolio(meta.id);
    } catch (e) {
      error = (e as Error).message;
    }
  }

  async function renamePortfolio(id: string, name: string): Promise<void> {
    error = null;
    try {
      await api.renamePortfolio(id, name);
      portfolioIndex = await api.getPortfolios();
      if (portfolioIndex.active_id === id) {
        portfolio = { ...portfolio, name };
      }
    } catch (e) {
      error = (e as Error).message;
    }
  }

  async function deletePortfolio(id: string): Promise<void> {
    error = null;
    try {
      await api.deletePortfolio(id);
      portfolioIndex = await api.getPortfolios();
    } catch (e) {
      error = (e as Error).message;
    }
  }

  async function importPortfolio(data: PortfolioExport, nameOverride?: string): Promise<void> {
    error = null;
    try {
      const result = await api.importPortfolio(data, nameOverride);
      portfolioIndex = await api.getPortfolios();
      await switchPortfolio(result.id);
    } catch (e) {
      error = (e as Error).message;
    }
  }

  async function exportPortfolio(id: string): Promise<PortfolioExport> {
    return api.exportPortfolio(id);
  }

  async function loadMarketIndicators(forceRefresh = false): Promise<void> {
    refreshingMarket = true;
    try {
      marketIndicators = await api.getMarketIndicators(forceRefresh);
    } catch (e) {
      // Quelle-Ausfall darf den Rest nicht killen — nur loggen.
      console.warn("market indicators load failed:", (e as Error).message);
    } finally {
      refreshingMarket = false;
    }
  }

  async function loadMacroIndicators(forceRefresh = false): Promise<void> {
    refreshingMacro = true;
    try {
      macroIndicators = await api.getMacroIndicators(forceRefresh);
    } catch (e) {
      console.warn("macro indicators load failed:", (e as Error).message);
    } finally {
      refreshingMacro = false;
    }
  }

  async function refreshFundamentals(): Promise<void> {
    refreshingFundamentals = true;
    error = null;
    try {
      const res = await api.refreshFundamentals();
      fundamentals = res.fundamentals;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      refreshingFundamentals = false;
    }
  }

  async function refreshFundamentalsOne(stockId: string): Promise<void> {
    const s = stockIndex.get(stockId);
    if (!s) return;
    refreshingFundamentals = true;
    error = null;
    try {
      const r = await api.refreshFundamentalsOne(stockId);
      fundamentals = { ...fundamentals, [r.ticker]: { ts: r.ts, data: r.data } };
    } catch (e) {
      error = (e as Error).message;
    } finally {
      refreshingFundamentals = false;
    }
  }

  /** Fundamentaldaten-Eintrag für einen stock_id, sucht via Ticker im Cache. */
  function getFundamentals(stockId: string): FundamentalsEntry | undefined {
    const s = stockIndex.get(stockId);
    if (!s) return undefined;
    return fundamentals[s.ticker];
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

  // ---- Stress-Logik -----------------------------------------------------

  function stressPct(batchId: string): number {
    return stressByBatch[batchId] ?? 0;
  }
  function setStress(batchId: string, pct: number) {
    const clamped = Math.max(-100, Math.min(200, pct));
    if (clamped === 0) {
      const { [batchId]: _drop, ...rest } = stressByBatch;
      stressByBatch = rest;
    } else {
      stressByBatch = { ...stressByBatch, [batchId]: clamped };
    }
  }
  function resetAllStress() {
    stressByBatch = {};
  }
  /** Setzt komplett neuen Stress-Stand (für Szenario-Anwenden). 0/fehlend = kein Schock. */
  function setAllStress(map: Record<string, number>) {
    const next: Record<string, number> = {};
    for (const [k, v] of Object.entries(map)) {
      const clamped = Math.max(-100, Math.min(200, v));
      if (clamped !== 0) next[k] = clamped;
    }
    stressByBatch = next;
  }
  function anyStressActive(): boolean {
    return Object.keys(stressByBatch).length > 0;
  }

  /** Wert eines Holdings unter Berücksichtigung des Batch-Stress. */
  function stressedHoldingValueEur(batchId: string, stockId: string, quantity: number): number {
    const base = holdingValueEur(stockId, quantity);
    return base * (1 + stressPct(batchId) / 100);
  }
  function stressedBatchValueEur(batch: Batch): number {
    return batchValueEur(batch) * (1 + stressPct(batch.id) / 100);
  }
  function stressedPortfolioValueEur(): number {
    return portfolio.batches.reduce((sum, b) => sum + stressedBatchValueEur(b), 0);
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
          note: prev?.note ?? null,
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
      // Snapshot beim Aufruf sichert den aktuellen Stand — wir ersetzen portfolio NICHT
      // mit der Server-Antwort, weil das eine Race-Condition erzeugt: ein älterer Save
      // (ohne zwischenzeitliche Änderungen wie Notizen) würde danach den neueren Zustand
      // überschreiben. Der lokale State ist immer autoritativ; der Server persistiert nur.
      await api.putPortfolio($state.snapshot(portfolio) as Portfolio);
    } catch (e) {
      error = (e as Error).message;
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

  function setHoldingNote(batchId: string, stockId: string, note: string | null) {
    portfolio.batches = portfolio.batches.map((b) =>
      b.id !== batchId
        ? b
        : { ...b, holdings: b.holdings.map((h) => (h.stock_id === stockId ? { ...h, note } : h)) },
    );
    void save();
  }

  function getStock(id: string): StockNode | undefined {
    return stockIndex.get(id);
  }

  /** Liefert den Durchschnitt der growth_pct, oder null wenn keine Schätzungen. */
  function averageGrowth(stockId: string): number | null {
    const s = stockIndex.get(stockId);
    if (!s || s.analyst_estimates.length === 0) return null;
    const sum = s.analyst_estimates.reduce((a, e) => a + e.growth_pct, 0);
    return sum / s.analyst_estimates.length;
  }

  async function addEstimate(stockId: string, body: EstimateIn): Promise<AnalystEstimate | null> {
    try {
      const est = await api.addEstimate(stockId, body);
      // lokal in den Baum einhängen (kein Reload nötig)
      const s = stockIndex.get(stockId);
      if (s) s.analyst_estimates = [...s.analyst_estimates, est];
      // re-trigger Reaktivität: tree-Referenz erneuern, damit $derived stockIndex
      // konsistent bleibt (Mutation auf Node funktioniert mit Svelte 5 Runes,
      // aber wir setzen tree neu, damit auch listener auf store.tree feuern).
      tree = [...tree];
      return est;
    } catch (e) {
      error = (e as Error).message;
      return null;
    }
  }

  /** Liste aller Gruppen flach mit Tiefe und Voll-Pfad, zum Anzeigen in Dropdowns. */
  function listGroups(): { id: string; name: string; path: string }[] {
    const out: { id: string; name: string; path: string }[] = [];
    const walk = (nodes: TreeNode[], path: string[]) => {
      for (const n of nodes) {
        if (n.type === "group") {
          const newPath = [...path, n.name];
          out.push({ id: n.id, name: n.name, path: newPath.join(" › ") });
          walk(n.children, newPath);
        }
      }
    };
    walk(tree, []);
    return out;
  }

  async function reloadStocks(): Promise<void> {
    const s = await api.getStocks();
    tree = s.tree;
    rebuildDndFromPortfolio();
  }

  async function addStock(body: StockIn): Promise<StockNode | null> {
    try {
      await api.addStock(body);
      await reloadStocks();
      return null as any;
    } catch (e) {
      error = (e as Error).message;
      throw e;
    }
  }

  async function patchStock(id: string, patch: StockPatch): Promise<void> {
    try {
      await api.patchStock(id, patch);
      await reloadStocks();
    } catch (e) {
      error = (e as Error).message;
      throw e;
    }
  }

  async function deleteStockFromLibrary(id: string): Promise<void> {
    try {
      await api.deleteStock(id);
      await reloadStocks();
    } catch (e) {
      error = (e as Error).message;
      throw e;
    }
  }

  // ---- Szenarien ---------------------------------------------------------

  async function reloadScenarios(): Promise<void> {
    const sc = await api.getScenarios();
    scenarios = sc.scenarios;
  }

  async function saveScenario(body: ScenarioIn): Promise<Scenario | null> {
    try {
      const sc = await api.addScenario(body);
      scenarios = [...scenarios, sc];
      return sc;
    } catch (e) {
      error = (e as Error).message;
      return null;
    }
  }

  async function updateScenario(id: string, patch: ScenarioPatch): Promise<Scenario | null> {
    try {
      const updated = await api.patchScenario(id, patch);
      scenarios = scenarios.map((s) => (s.id === id ? updated : s));
      return updated;
    } catch (e) {
      error = (e as Error).message;
      return null;
    }
  }

  async function deleteScenario(id: string): Promise<void> {
    try {
      await api.deleteScenario(id);
      scenarios = scenarios.filter((s) => s.id !== id);
    } catch (e) {
      error = (e as Error).message;
      throw e;
    }
  }

  /** Wendet ein Szenario an: setzt die Stress-Slider auf die gespeicherten Werte.
   *  Schocks für nicht-existierende Batches werden ignoriert (gibt Warnungen zurück). */
  function applyScenario(id: string): { missingBatches: string[] } {
    const sc = scenarios.find((s) => s.id === id);
    if (!sc) return { missingBatches: [] };
    const existingIds = new Set(portfolio.batches.map((b) => b.id));
    const valid: Record<string, number> = {};
    const missing: string[] = [];
    for (const [batchId, pct] of Object.entries(sc.shocks)) {
      if (existingIds.has(batchId)) valid[batchId] = pct;
      else missing.push(batchId);
    }
    setAllStress(valid);
    return { missingBatches: missing };
  }

  async function addGroup(body: GroupIn): Promise<GroupNode | null> {
    try {
      const g = await api.addGroup(body);
      await reloadStocks();
      return g;
    } catch (e) {
      error = (e as Error).message;
      throw e;
    }
  }

  async function deleteEstimate(stockId: string, estId: string): Promise<boolean> {
    try {
      await api.deleteEstimate(stockId, estId);
      const s = stockIndex.get(stockId);
      if (s) s.analyst_estimates = s.analyst_estimates.filter((e) => e.id !== estId);
      tree = [...tree];
      return true;
    } catch (e) {
      error = (e as Error).message;
      return false;
    }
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
    stressPct,
    setStress,
    setAllStress,
    resetAllStress,
    anyStressActive,
    get stressByBatch() {
      return stressByBatch;
    },
    stressedHoldingValueEur,
    stressedBatchValueEur,
    stressedPortfolioValueEur,
    refreshPrices,
    load,
    setLibItems,
    setBatchItems,
    commitDndToPortfolio,
    addBatch,
    updateBatch,
    deleteBatch,
    setHoldingQuantity,
    setHoldingNote,
    getStock,
    averageGrowth,
    addEstimate,
    deleteEstimate,
    get modalStockId() {
      return modalStockId;
    },
    openStockModal(id: string) {
      modalStockId = id;
    },
    closeStockModal() {
      modalStockId = null;
    },
    get addStockModalOpen() {
      return addStockModalOpen;
    },
    openAddStockModal() {
      addStockModalOpen = true;
    },
    closeAddStockModal() {
      addStockModalOpen = false;
    },
    listGroups,
    addStock,
    patchStock,
    deleteStockFromLibrary,
    addGroup,
    get scenarios() {
      return scenarios;
    },
    get scenariosModalOpen() {
      return scenariosModalOpen;
    },
    openScenariosModal() {
      scenariosModalOpen = true;
    },
    closeScenariosModal() {
      scenariosModalOpen = false;
    },
    saveScenario,
    updateScenario,
    deleteScenario,
    applyScenario,
    reloadScenarios,
    get fundamentals() {
      return fundamentals;
    },
    get refreshingFundamentals() {
      return refreshingFundamentals;
    },
    refreshFundamentals,
    refreshFundamentalsOne,
    getFundamentals,
    get marketIndicators() {
      return marketIndicators;
    },
    get refreshingMarket() {
      return refreshingMarket;
    },
    loadMarketIndicators,
    get macroIndicators() {
      return macroIndicators;
    },
    get refreshingMacro() {
      return refreshingMacro;
    },
    loadMacroIndicators,
    get portfolioIndex() {
      return portfolioIndex;
    },
    get switchingPortfolio() {
      return switchingPortfolio;
    },
    switchPortfolio,
    createPortfolio,
    renamePortfolio,
    deletePortfolio,
    importPortfolio,
    exportPortfolio,
  };
}

export const store = createStore();
