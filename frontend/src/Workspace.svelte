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
    height: 100%;
    min-height: 0;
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
    color: #a8b0bb;
    font-weight: 500;
  }
  .actions {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .muted {
    color: #7a818a;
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
  .batches {
    flex: 1;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
    padding-right: 0.25rem;
  }
  .empty {
    text-align: center;
    color: #7a818a;
    padding: 2rem 1rem;
    border: 1px dashed #2a2e36;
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
