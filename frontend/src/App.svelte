<script lang="ts">
  import { onMount } from "svelte";
  import { store } from "./lib/stores.svelte";
  import { fmtEur, fmtTs } from "./lib/format";
  import Library from "./Library.svelte";
  import Workspace from "./Workspace.svelte";
  import AnalystModal from "./AnalystModal.svelte";

  let mobileLibOpen = $state(false);

  onMount(() => {
    void store.load();
  });
</script>

<div class="app">
  <header class="topbar">
    <h1>stoex_balancer</h1>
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
    <button class="mobile-toggle" onclick={() => (mobileLibOpen = !mobileLibOpen)}>
      {mobileLibOpen ? "Workspace" : "Bibliothek"}
    </button>
  </header>

  {#if store.error}
    <div class="banner err">⚠ {store.error}</div>
  {/if}

  {#if store.loading}
    <p class="loading">Lade…</p>
  {:else}
    <div class="layout" class:lib-open={mobileLibOpen}>
      <div class="pane lib"><Library /></div>
      <div class="pane work"><Workspace /></div>
    </div>
  {/if}

  {#if store.modalStockId}
    <AnalystModal stockId={store.modalStockId} onClose={() => store.closeStockModal()} />
  {/if}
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
    max-width: 1400px;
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
  h1 {
    margin: 0;
    font-size: 1.2rem;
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
  .mobile-toggle {
    display: none;
    background: #1c2129;
    color: #e6e6e6;
    border: 1px solid #2a2e36;
    border-radius: 5px;
    padding: 0.3rem 0.7rem;
    font-size: 0.8rem;
    cursor: pointer;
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
  .layout {
    flex: 1;
    display: grid;
    grid-template-columns: minmax(220px, 320px) 1fr;
    gap: 0.75rem;
    min-height: 0;
  }
  .pane {
    background: #0f1115;
    min-height: 0;
    min-width: 0;
  }

  @media (max-width: 720px) {
    .mobile-toggle {
      display: inline-block;
    }
    .layout {
      grid-template-columns: 1fr;
    }
    .pane.lib {
      display: none;
    }
    .layout.lib-open .pane.lib {
      display: block;
    }
    .layout.lib-open .pane.work {
      display: none;
    }
  }
</style>
