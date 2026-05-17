<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import Batch from "./Batch.svelte";

  const NEW_BATCH_COLORS = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899"];

  function addBatch() {
    const name = prompt("Name des neuen Batches?", "Neuer Batch");
    if (!name) return;
    const color = NEW_BATCH_COLORS[store.portfolio.batches.length % NEW_BATCH_COLORS.length];
    store.addBatch(name.trim(), color);
  }
</script>

<main class="workspace">
  <header>
    <h2>{store.portfolio.name}</h2>
    <div class="actions">
      {#if store.saving}<span class="muted">speichern…</span>{/if}
      <button
        class="secondary"
        onclick={() => store.openScenariosModal()}
        title="Schock-Szenarien speichern und anwenden"
      >
        Szenarien…{#if store.scenarios.length > 0} <span class="count">({store.scenarios.length})</span>{/if}
      </button>
      <button class="primary" onclick={addBatch}>+ Batch</button>
    </div>
  </header>

  <div class="batches">
    {#each store.portfolio.batches as batch (batch.id)}
      <Batch {batch} />
    {/each}
    {#if store.portfolio.batches.length === 0}
      <div class="empty">
        <p>Noch keine Batches.</p>
        <button class="primary" onclick={addBatch}>+ Ersten Batch anlegen</button>
      </div>
    {/if}
  </div>
</main>

<style>
  .workspace {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
    color: var(--text);
    font-weight: 500;
  }
  .actions {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .muted {
    color: var(--text-subtle);
    font-size: 0.8rem;
  }
  .primary {
    background: #1d4ed8;
    color: #fff;
    border: none;
    border-radius: 5px;
    padding: 0.35rem 0.75rem;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .primary:hover {
    background: #2563eb;
  }
  .secondary {
    background: var(--bg-hover);
    color: var(--text-bright);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 0.35rem 0.75rem;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .secondary:hover {
    background: #232a35;
    border-color: #3b82f6;
  }
  .secondary .count {
    color: #66d9a8;
    font-weight: 500;
  }
  .batches {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
  .empty {
    text-align: center;
    color: var(--text-subtle);
    padding: 2rem 1rem;
    border: 1px dashed var(--border);
    border-radius: 8px;
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    align-items: center;
  }
  .empty p {
    margin: 0;
  }
</style>
