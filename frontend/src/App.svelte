<script lang="ts">
  import { onMount } from "svelte";
  import { store } from "./lib/stores.svelte";
  import { fmtEur, fmtTs } from "./lib/format";
  import Library from "./Library.svelte";
  import Workspace from "./Workspace.svelte";
  import AnalystModal from "./AnalystModal.svelte";
  import AddStockModal from "./AddStockModal.svelte";
  import ScenariosModal from "./ScenariosModal.svelte";
  import MidPanel from "./MidPanel.svelte";
  import MarketPulse from "./MarketPulse.svelte";
  import InvestorsColumn from "./InvestorsColumn.svelte";
  import PortfolioSwitcher from "./PortfolioSwitcher.svelte";
  import QuotesTicker from "./QuotesTicker.svelte";

  type Pane = "pulse" | "lib" | "sim" | "work";
  let mobilePane = $state<Pane>("work");

  onMount(() => {
    void store.load();
  });
</script>

<div class="app">
  <QuotesTicker />
  <header class="topbar">
    <span class="brand" title="stoex_balancer">📈</span>
    <PortfolioSwitcher />
    <div class="total">
      <span class="total-label">Total</span>
      {#if store.anyStressActive()}
        {@const base = store.portfolioValueEur()}
        {@const stressed = store.stressedPortfolioValueEur()}
        {@const delta = stressed - base}
        {@const pct = base !== 0 ? (delta / base) * 100 : 0}
        <span class="total-value stressed">{fmtEur(stressed)}</span>
        <span class="delta" class:up={delta >= 0} class:down={delta < 0}>
          {delta >= 0 ? "+" : ""}{fmtEur(delta)} ({delta >= 0 ? "+" : ""}{pct.toFixed(1)}%)
        </span>
        <button class="reset-all" onclick={() => store.resetAllStress()} title="Alle Stresstests zurücksetzen">
          ↺ Stress
        </button>
      {:else}
        <span class="total-value">{fmtEur(store.portfolioValueEur())}</span>
      {/if}
      {#if store.pricesAsOf}
        <span class="as-of" title="Kurs-Stand">{fmtTs(store.pricesAsOf)}</span>
      {/if}
    </div>
    <button
      class="refresh"
      onclick={() => store.refreshPrices()}
      disabled={store.refreshingPrices}
      title="Kurse von Yahoo Finance neu laden"
    >
      {store.refreshingPrices ? "⟳ lädt…" : "↻ Kurse"}
    </button>
    <button
      class="refresh"
      onclick={() => store.refreshFundamentals()}
      disabled={store.refreshingFundamentals}
      title="Fundamentaldaten (KGV, ROE, …) für alle Holdings neu laden — dauert bei vielen Titeln einige Sekunden"
    >
      {store.refreshingFundamentals ? "⟳ lädt…" : "↻ Fundamentals"}
    </button>
    <div class="mobile-tabs" role="tablist" aria-label="Ansicht">
      <button class:active={mobilePane === "pulse"} onclick={() => (mobilePane = "pulse")}>Markt</button>
      <button class:active={mobilePane === "lib"} onclick={() => (mobilePane = "lib")}>Bib</button>
      <button class:active={mobilePane === "sim"} onclick={() => (mobilePane = "sim")}>Sim</button>
      <button class:active={mobilePane === "work"} onclick={() => (mobilePane = "work")}>Batches</button>
    </div>
  </header>

  {#if store.error}
    <div class="banner err">⚠ {store.error}</div>
  {/if}

  {#if store.loading}
    <p class="loading">Lade…</p>
  {:else}
    <div class="layout" data-pane={mobilePane}>
      <div class="pane invl"><InvestorsColumn side="left" /></div>
      <div class="pane pulse"><MarketPulse /></div>
      <div class="pane lib"><Library /></div>
      <div class="pane sim"><MidPanel /></div>
      <div class="pane work"><Workspace /></div>
      <div class="pane invr"><InvestorsColumn side="right" /></div>
    </div>
  {/if}

  {#if store.modalStockId}
    <AnalystModal stockId={store.modalStockId} onClose={() => store.closeStockModal()} />
  {/if}

  {#if store.addStockModalOpen}
    <AddStockModal onClose={() => store.closeAddStockModal()} />
  {/if}

  {#if store.scenariosModalOpen}
    <ScenariosModal onClose={() => store.closeScenariosModal()} />
  {/if}

  <footer class="app-footer">
    created by choke1508
  </footer>
</div>

<style>
  :global(html, body) {
    margin: 0;
    padding: 0;
    height: 100%;
    background: #0f1115;
    color: #e6e6e6;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  :global(*) {
    box-sizing: border-box;
  }
  .app {
    display: flex;
    flex-direction: column;
    height: 100vh;
    max-width: 1900px;
    margin: 0 auto;
    padding: 0.75rem;
    gap: 0.75rem;
  }
  .topbar {
    display: flex;
    align-items: baseline;
    gap: 0.75rem;
    border-bottom: 1px solid #2a2e36;
    padding-bottom: 0.5rem;
  }
  .brand {
    font-size: 1.3rem;
    line-height: 1;
  }
  .total {
    flex: 1;
    display: flex;
    align-items: baseline;
    gap: 0.5rem;
  }
  .total-label {
    color: #7a818a;
    font-size: 0.8rem;
  }
  .total-value {
    font-weight: 600;
    font-size: 1.05rem;
    color: #e6e6e6;
    font-variant-numeric: tabular-nums;
  }
  .total-value.stressed {
    color: #fbbf24;
  }
  .delta {
    font-size: 0.8rem;
    padding: 0.1rem 0.5rem;
    border-radius: 999px;
    background: #11141a;
    font-variant-numeric: tabular-nums;
  }
  .delta.up {
    color: #66d9a8;
  }
  .delta.down {
    color: #ff8a8a;
  }
  .reset-all {
    background: #2a1f0a;
    color: #fbbf24;
    border: 1px solid #5a3f10;
    border-radius: 5px;
    padding: 0.25rem 0.6rem;
    font-size: 0.78rem;
    cursor: pointer;
  }
  .reset-all:hover {
    background: #3a2810;
  }
  .as-of {
    color: #6b7280;
    font-size: 0.75rem;
    margin-left: auto;
  }
  .refresh {
    background: #1c2129;
    color: #66d9a8;
    border: 1px solid #2a3a32;
    border-radius: 5px;
    padding: 0.35rem 0.75rem;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
  }
  .refresh:hover:not(:disabled) {
    background: #1f2a23;
    border-color: #66d9a8;
  }
  .refresh:disabled {
    opacity: 0.5;
    cursor: wait;
  }
  .mobile-tabs {
    display: none;
    background: #11141a;
    padding: 0.15rem;
    border-radius: 6px;
    gap: 0.1rem;
  }
  .mobile-tabs button {
    background: none;
    border: none;
    color: #a8b0bb;
    padding: 0.3rem 0.6rem;
    border-radius: 4px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .mobile-tabs button.active {
    background: #1d4ed8;
    color: #fff;
  }
  .banner {
    padding: 0.5rem 0.75rem;
    border-radius: 5px;
    font-size: 0.85rem;
  }
  .banner.err {
    background: #3a1f23;
    color: #ff8a8a;
    border: 1px solid #5a2a30;
  }
  .loading {
    color: #7a818a;
    padding: 1rem;
  }
  .app-footer {
    text-align: center;
    color: #6b7280;
    font-size: 0.72rem;
    padding: 0.5rem 0 0.25rem;
    border-top: 1px solid #1a1d24;
    margin-top: 0.25rem;
    letter-spacing: 0.04em;
  }
  /* Default >=1500px: 6 Spalten — InvestorsL | Marktampel | Library | Sim | Workspace | InvestorsR */
  .layout {
    flex: 1;
    display: grid;
    grid-template-columns:
      72px
      minmax(180px, 220px)
      minmax(220px, 280px)
      minmax(0, 1fr)
      minmax(320px, 420px)
      72px;
    grid-template-areas: "invl pulse lib sim work invr";
    gap: 0.5rem;
    min-height: 0;
  }
  .pane {
    background: #0f1115;
    min-height: 0;
    min-width: 0;
    overflow-y: auto;
  }
  .pane.invl { grid-area: invl; }
  .pane.pulse { grid-area: pulse; }
  .pane.lib { grid-area: lib; }
  .pane.sim { grid-area: sim; }
  .pane.work { grid-area: work; }
  .pane.invr { grid-area: invr; }

  /* 1300–1499px: Investoren-Säulen ausblenden, 4-Spalten-Hauptlayout */
  @media (max-width: 1499px) {
    .layout {
      grid-template-columns:
        minmax(180px, 220px)
        minmax(220px, 280px)
        minmax(0, 1fr)
        minmax(320px, 420px);
      grid-template-areas: "pulse lib sim work";
      gap: 0.75rem;
    }
    .pane.invl, .pane.invr { display: none; }
  }

  /* Medium 900–1299px: Marktampel + Library stacked links, Sim + Batches rechts */
  @media (max-width: 1299px) {
    .layout {
      grid-template-columns: minmax(220px, 280px) minmax(0, 1fr) minmax(320px, 420px);
      grid-template-rows: minmax(0, auto) minmax(0, 1fr);
      grid-template-areas:
        "pulse sim work"
        "lib   sim work";
    }
    .pane.pulse { max-height: 280px; }
  }

  /* Kleiner Medium 720–899px: pulse + lib stacked, sim und work in Spalte 2 stacked */
  @media (max-width: 899px) {
    .layout {
      grid-template-columns: minmax(220px, 280px) minmax(0, 1fr);
      grid-template-rows: auto minmax(0, 1fr) auto;
      grid-template-areas:
        "pulse sim"
        "lib   sim"
        "lib   work";
    }
    .pane.pulse { max-height: 240px; }
  }

  /* Schmal: nur ein Pane sichtbar, gesteuert über Tabs (Investor-Säulen ausgeblendet) */
  @media (max-width: 720px) {
    .mobile-tabs {
      display: inline-flex;
    }
    .layout {
      grid-template-columns: 1fr;
      grid-template-rows: 1fr;
      grid-template-areas: "main";
    }
    .pane { grid-area: main; display: none; max-height: none; }
    .pane.invl, .pane.invr { display: none; }
    .layout[data-pane="pulse"] .pane.pulse { display: block; }
    .layout[data-pane="lib"] .pane.lib { display: block; }
    .layout[data-pane="sim"] .pane.sim { display: block; }
    .layout[data-pane="work"] .pane.work { display: block; }
  }
</style>
