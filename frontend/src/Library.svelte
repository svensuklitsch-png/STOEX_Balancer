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

  async function confirmDelete(stockId: string, tickerLabel: string) {
    if (!confirm(`"${tickerLabel}" aus der Bibliothek löschen?`)) return;
    try {
      await store.deleteStockFromLibrary(stockId);
    } catch (e) {
      alert(`Konnte nicht löschen: ${(e as Error).message}`);
    }
  }
</script>

<aside class="library">
  <header>
    <h2>Bibliothek</h2>
    <button class="add" onclick={() => store.openAddStockModal()} title="Neue Aktie hinzufügen">+ Aktie</button>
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
      {@const quote = s ? store.prices[s.ticker] : null}
      <div class="card" animate:flip={{ duration: 150 }}>
        {#if s}
          <div class="row1">
            <span class="name" title={s.name}>{s.name}</span>
            {#if avg !== null}
              <span class="avg" class:up={avg >= 0} class:down={avg < 0}>
                {avg >= 0 ? "+" : ""}{avg.toFixed(0)}%
              </span>
            {/if}
          </div>
          <div class="row2">
            <span class="ticker">{s.ticker}</span>
            <span class="price" title={quote ? `Stand: ${quote.ts}` : "Noch kein Kurs — Klick „↻ Kurse“ im Header"}>
              {#if quote}
                {quote.price.toFixed(2)} <span class="ccy">{s.currency}</span>
              {:else}
                <span class="ccy">{s.currency}</span>
              {/if}
            </span>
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
            <button
              type="button"
              class="del"
              onclick={(e) => {
                e.stopPropagation();
                confirmDelete(item.stock_id, s.ticker);
              }}
              aria-label="Aus Bibliothek löschen"
              title="Aus Bibliothek löschen"
            >✕</button>
          </div>
        {:else}
          <div class="row1">
            <span class="name">unbekannt: {item.stock_id}</span>
          </div>
          <div class="row2">
            <span class="ticker err">?</span>
          </div>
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
    color: var(--text);
    font-weight: 500;
  }
  .hint {
    color: var(--text-subtle);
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
    background: var(--bg-input);
    min-height: 8rem;
  }
  .card {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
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
  .row1 {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 0.4rem;
    align-items: baseline;
  }
  .row2 {
    display: grid;
    grid-template-columns: minmax(0, auto) 1fr 1.4rem 1.4rem;
    gap: 0.4rem;
    align-items: center;
  }
  .ticker {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    color: #66d9a8;
    font-size: 0.78rem;
  }
  .ticker.err {
    color: #ff6b6b;
  }
  .name {
    color: var(--text-bright);
    font-size: 0.92rem;
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  .ccy {
    color: var(--text-subtle);
    font-size: 0.72rem;
  }
  .price {
    color: var(--text-bright);
    font-size: 0.8rem;
    font-variant-numeric: tabular-nums;
    text-align: right;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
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
  .info, .del {
    background: none;
    border: 1px solid transparent;
    color: var(--text-subtle);
    cursor: pointer;
    border-radius: 4px;
    padding: 0 0.25rem;
    font-size: 0.85rem;
    /* dnd-action soll Klicks auf Buttons NICHT als drag interpretieren */
    touch-action: auto;
  }
  .info:hover {
    color: #66d9a8;
    border-color: #2a3a32;
  }
  .del:hover {
    color: #ff6b6b;
    border-color: #5a2a30;
  }
  .add {
    background: var(--bg-hover);
    color: #66d9a8;
    border: 1px solid #2a3a32;
    border-radius: 4px;
    padding: 0.2rem 0.55rem;
    font-size: 0.78rem;
    cursor: pointer;
    font-weight: 500;
  }
  .add:hover {
    background: #1f2a23;
    border-color: #66d9a8;
  }
  .empty {
    color: var(--text-subtle);
    font-size: 0.85rem;
    text-align: center;
    padding: 1rem;
    margin: 0;
  }
</style>
