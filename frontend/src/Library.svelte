<script lang="ts">
  import { dndzone, type DndEvent } from "svelte-dnd-action";
  import { flip } from "svelte/animate";
  import { store } from "./lib/stores.svelte";
  import type { DndItem } from "./types";

  const DND_TYPE = "stocks";

  function onConsider(e: CustomEvent<DndEvent<DndItem>>) {
    store.setLibItems(e.detail.items);
  }
  function onFinalize(e: CustomEvent<DndEvent<DndItem>>) {
    store.setLibItems(e.detail.items);
    store.commitDndToPortfolio();
  }
</script>

<aside class="library">
  <header>
    <h2>Bibliothek</h2>
    <span class="hint">→ in Batch ziehen</span>
  </header>

  <div
    class="zone"
    use:dndzone={{ items: store.libItems, type: DND_TYPE, flipDurationMs: 150, dropTargetStyle: {} }}
    onconsider={onConsider}
    onfinalize={onFinalize}
  >
    {#each store.libItems as item (item.id)}
      {@const s = store.getStock(item.stock_id)}
      {@const avg = store.averageGrowth(item.stock_id)}
      <div class="card" animate:flip={{ duration: 150 }}>
        {#if s}
          <span class="ticker">{s.ticker}</span>
          <span class="name">{s.name}</span>
          {#if avg !== null}
            <span class="avg" class:up={avg >= 0} class:down={avg < 0}>
              {avg >= 0 ? "+" : ""}{avg.toFixed(0)}%
            </span>
          {:else}
            <span class="ccy">{s.currency}</span>
          {/if}
          <button
            type="button"
            class="info"
            onclick={(e) => {
              e.stopPropagation();
              store.openStockModal(item.stock_id);
            }}
            aria-label="Analystenschätzungen"
            title="Analystenschätzungen"
          >ⓘ</button>
        {:else}
          <span class="ticker err">?</span>
          <span class="name">unbekannt: {item.stock_id}</span>
          <span></span>
          <span></span>
        {/if}
      </div>
    {/each}
    {#if store.libItems.length === 0}
      <p class="empty">Alle Titel sind in Batches.</p>
    {/if}
  </div>
</aside>

<style>
  .library {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    height: 100%;
    min-height: 0;
  }
  header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 0.5rem;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
    color: #a8b0bb;
    font-weight: 500;
  }
  .hint {
    color: #6b7280;
    font-size: 0.75rem;
  }
  .zone {
    flex: 1;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
    padding: 0.25rem;
    border-radius: 6px;
    background: #11141a;
    min-height: 8rem;
  }
  .card {
    display: grid;
    grid-template-columns: 5.5rem 1fr 3rem 1.6rem;
    gap: 0.5rem;
    align-items: center;
    padding: 0.4rem 0.6rem;
    background: #1b2029;
    border: 1px solid #262c36;
    border-radius: 5px;
    cursor: grab;
    user-select: none;
    touch-action: none;
  }
  .card:active {
    cursor: grabbing;
  }
  .ticker {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    color: #66d9a8;
    font-size: 0.9rem;
  }
  .ticker.err {
    color: #ff6b6b;
  }
  .name {
    color: #e6e6e6;
    font-size: 0.9rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .ccy {
    color: #7a818a;
    font-size: 0.8rem;
    text-align: right;
  }
  .avg {
    font-size: 0.78rem;
    text-align: right;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }
  .avg.up {
    color: #66d9a8;
  }
  .avg.down {
    color: #ff8a8a;
  }
  .info {
    background: none;
    border: 1px solid transparent;
    color: #6b7280;
    cursor: pointer;
    border-radius: 4px;
    padding: 0 0.3rem;
    font-size: 0.95rem;
    /* dnd-action soll Klicks auf Buttons NICHT als drag interpretieren */
    touch-action: auto;
  }
  .info:hover {
    color: #66d9a8;
    border-color: #2a3a32;
  }
  .empty {
    color: #6b7280;
    font-size: 0.85rem;
    text-align: center;
    padding: 1rem;
    margin: 0;
  }
</style>
