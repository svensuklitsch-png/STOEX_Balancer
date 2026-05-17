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
  import { themeState } from "./lib/theme.svelte";

  type Pane = "pulse" | "lib" | "sim" | "work";
  let mobilePane = $state<Pane>("work");

  const THEME_KEY = "stoex.theme";
  let isLight = $state(false);

  onMount(() => {
    void store.load();
    // Sync state with what the anti-FOUC script already set
    isLight = document.documentElement.classList.contains("light");
    themeState.isLight = isLight;
  });

  function toggleTheme() {
    isLight = !isLight;
    themeState.isLight = isLight;
    if (isLight) {
      document.documentElement.classList.add("light");
    } else {
      document.documentElement.classList.remove("light");
    }
    localStorage.setItem(THEME_KEY, isLight ? "light" : "dark");
  }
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

    <button
      class="theme-btn"
      onclick={toggleTheme}
      title={isLight ? "Dark Mode" : "Light Mode"}
      aria-label={isLight ? "Dark Mode aktivieren" : "Light Mode aktivieren"}
    >
      {#if isLight}
        <!-- Moon icon -->
        <svg viewBox="0 0 24 24" fill="currentColor" width="16" height="16">
          <path d="M21 12.79A9 9 0 1 1 11.21 3a7 7 0 0 0 9.79 9.79z"/>
        </svg>
      {:else}
        <!-- Sun icon -->
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="16" height="16">
          <circle cx="12" cy="12" r="5"/>
          <line x1="12" y1="1" x2="12" y2="3"/>
          <line x1="12" y1="21" x2="12" y2="23"/>
          <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/>
          <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/>
          <line x1="1" y1="12" x2="3" y2="12"/>
          <line x1="21" y1="12" x2="23" y2="12"/>
          <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/>
          <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>
        </svg>
      {/if}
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
  /* ── CSS Custom Properties ─────────────────────────────────────────── */
  :global(:root) {
    /* Backgrounds */
    --bg-base:    #0d1117;
    --bg-pane:    #0f1115;
    --bg-card:    #161a21;
    --bg-input:   #11141a;
    --bg-hover:   #1c2129;
    /* Borders */
    --border:        #2a2e36;
    --border-mid:    #2a3040;
    --border-strong: #3a3e46;
    /* Text */
    --text-faint:  #3a4050;
    --text-dim:    #4a5060;
    --text-muted:  #5a6170;
    --text-subtle: #7a818a;
    --text-sec:    #8a9099;
    --text:        #a8b0bb;
    --text-head:   #c8d0db;
    --text-bright: #e6e6e6;
    /* Subtle state backgrounds */
    --danger-subtle:  #2d1010;
    --success-subtle: #0d1a0d;
    --warn-subtle:    #1a1206;
    --info-subtle:    #0d1f3c;
  }

  :global(html.light) {
    /* Backgrounds */
    --bg-base:    #f0f4f8;
    --bg-pane:    #f4f7fa;
    --bg-card:    #ffffff;
    --bg-input:   #ffffff;
    --bg-hover:   #f1f5f9;
    /* Borders */
    --border:        #e2e8f0;
    --border-mid:    #e2e8f0;
    --border-strong: #cbd5e1;
    /* Text */
    --text-faint:  #94a3b8;
    --text-dim:    #7a8fa8;
    --text-muted:  #64748b;
    --text-subtle: #475569;
    --text-sec:    #475569;
    --text:        #334155;
    --text-head:   #1e293b;
    --text-bright: #0f172a;
    /* Subtle state backgrounds */
    --danger-subtle:  #fef2f2;
    --success-subtle: #f0fdf4;
    --warn-subtle:    #fffbeb;
    --info-subtle:    #eff6ff;
  }

  :global(html, body) {
    margin: 0;
    padding: 0;
    height: 100%;
    background: var(--bg-base);
    color: var(--text-bright);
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
    border-bottom: 1px solid var(--border);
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
    color: var(--text-subtle);
    font-size: 0.8rem;
  }
  .total-value {
    font-weight: 600;
    font-size: 1.05rem;
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
  }
  .total-value.stressed {
    color: #fbbf24;
  }
  .delta {
    font-size: 0.8rem;
    padding: 0.1rem 0.5rem;
    border-radius: 999px;
    background: var(--bg-input);
    font-variant-numeric: tabular-nums;
  }
  .delta.up {
    color: #66d9a8;
  }
  .delta.down {
    color: #ff8a8a;
  }
  .reset-all {
    background: var(--warn-subtle);
    color: #fbbf24;
    border: 1px solid #5a3f10;
    border-radius: 5px;
    padding: 0.25rem 0.6rem;
    font-size: 0.78rem;
    cursor: pointer;
  }
  .reset-all:hover {
    background: var(--warn-subtle);
    filter: brightness(0.9);
  }
  .as-of {
    color: var(--text-muted);
    font-size: 0.75rem;
    margin-left: auto;
  }
  .refresh {
    background: var(--bg-hover);
    color: #66d9a8;
    border: 1px solid #2a3a32;
    border-radius: 5px;
    padding: 0.35rem 0.75rem;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
  }
  .refresh:hover:not(:disabled) {
    background: var(--bg-hover);
    border-color: #66d9a8;
  }
  .refresh:disabled {
    opacity: 0.5;
    cursor: wait;
  }

  .theme-btn {
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--text-subtle);
    width: 2rem;
    height: 2rem;
    cursor: pointer;
    flex-shrink: 0;
    align-self: center;
  }
  .theme-btn:hover {
    background: var(--bg-hover);
    color: var(--text-bright);
    border-color: var(--border-strong);
  }

  .mobile-tabs {
    display: none;
    background: var(--bg-input);
    padding: 0.15rem;
    border-radius: 6px;
    gap: 0.1rem;
  }
  .mobile-tabs button {
    background: none;
    border: none;
    color: var(--text);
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
    background: var(--danger-subtle);
    color: #ff8a8a;
    border: 1px solid #5a2a30;
  }
  .loading {
    color: var(--text-subtle);
    padding: 1rem;
  }
  .app-footer {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.72rem;
    padding: 0.5rem 0 0.25rem;
    border-top: 1px solid var(--border);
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
    background: var(--bg-pane);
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
