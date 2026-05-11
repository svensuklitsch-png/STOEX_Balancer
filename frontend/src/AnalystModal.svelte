<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import type { StockNode } from "./types";

  interface Props {
    stockId: string;
    onClose: () => void;
  }
  let { stockId, onClose }: Props = $props();

  let stock = $derived<StockNode | undefined>(store.getStock(stockId));
  let avg = $derived(store.averageGrowth(stockId));

  let growthDraft = $state("");
  let sourceDraft = $state("");
  let submitting = $state(false);
  let localErr = $state<string | null>(null);

  async function submit(e: Event) {
    e.preventDefault();
    localErr = null;
    const growth = parseFloat(growthDraft.replace(",", "."));
    if (!isFinite(growth)) {
      localErr = "Bitte einen gültigen Prozentwert eingeben.";
      return;
    }
    const src = sourceDraft.trim();
    if (!src) {
      localErr = "Quelle darf nicht leer sein.";
      return;
    }
    submitting = true;
    const ok = await store.addEstimate(stockId, { growth_pct: growth, source: src });
    submitting = false;
    if (ok) {
      growthDraft = "";
      sourceDraft = "";
    }
  }

  function backdropClick(e: MouseEvent) {
    if (e.target === e.currentTarget) onClose();
  }

  function escClose(e: KeyboardEvent) {
    if (e.key === "Escape") onClose();
  }
</script>

<svelte:window onkeydown={escClose} />

<div class="backdrop" onclick={backdropClick} role="presentation">
  <div class="modal" role="dialog" aria-labelledby="modal-title">
    {#if stock}
      <header>
        <div>
          <h2 id="modal-title">
            <span class="ticker">{stock.ticker}</span>
            <span class="name">{stock.name}</span>
          </h2>
          <div class="meta">
            {stock.currency} · {stock.asset_class}
            {#if avg !== null}
              <span class="avg" class:up={avg >= 0} class:down={avg < 0}>
                Ø {avg >= 0 ? "+" : ""}{avg.toFixed(1)} %
              </span>
            {/if}
          </div>
        </div>
        <button class="close" onclick={onClose} aria-label="Schließen">✕</button>
      </header>

      <section class="estimates">
        <h3>Analystenschätzungen</h3>
        {#if stock.analyst_estimates.length === 0}
          <p class="empty">Noch keine Schätzungen.</p>
        {:else}
          <ul>
            {#each stock.analyst_estimates as est (est.id)}
              <li>
                <span class="date">{est.date}</span>
                <span class="growth" class:up={est.growth_pct >= 0} class:down={est.growth_pct < 0}>
                  {est.growth_pct >= 0 ? "+" : ""}{est.growth_pct.toFixed(1)} %
                </span>
                <span class="source" title={est.source}>{est.source}</span>
                <button class="del" onclick={() => store.deleteEstimate(stockId, est.id)} aria-label="Löschen">✕</button>
              </li>
            {/each}
          </ul>
        {/if}
      </section>

      <form onsubmit={submit}>
        <h3>Neue Schätzung</h3>
        <div class="row">
          <label>
            <span>Wachstum % (p.a.)</span>
            <input
              type="text"
              inputmode="decimal"
              bind:value={growthDraft}
              placeholder="z.B. 15.5 oder -8"
              disabled={submitting}
            />
          </label>
          <label class="grow">
            <span>Quelle</span>
            <input
              type="text"
              bind:value={sourceDraft}
              placeholder="z.B. Goldman Sachs Q2-Report"
              disabled={submitting}
            />
          </label>
          <button type="submit" disabled={submitting} class="primary">
            {submitting ? "…" : "Hinzufügen"}
          </button>
        </div>
        <p class="hint">Datum wird automatisch auf heute gesetzt.</p>
        {#if localErr}<p class="err">{localErr}</p>{/if}
      </form>
    {:else}
      <p>Unbekannte Aktie.</p>
      <button onclick={onClose}>Schließen</button>
    {/if}
  </div>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.6);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 100;
    padding: 1rem;
  }
  .modal {
    background: #161a21;
    border: 1px solid #2a2e36;
    border-radius: 10px;
    padding: 1.25rem;
    width: 100%;
    max-width: 560px;
    max-height: 90vh;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 0.5rem;
  }
  h2 {
    margin: 0;
    font-size: 1.1rem;
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
  }
  .ticker {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    color: #66d9a8;
  }
  .name {
    color: #e6e6e6;
    font-weight: 500;
  }
  .meta {
    margin-top: 0.35rem;
    color: #7a818a;
    font-size: 0.85rem;
    display: flex;
    align-items: center;
    gap: 0.6rem;
  }
  .avg {
    background: #1c2129;
    padding: 0.15rem 0.5rem;
    border-radius: 999px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }
  .avg.up {
    color: #66d9a8;
  }
  .avg.down {
    color: #ff8a8a;
  }
  .close {
    background: none;
    border: 1px solid #2a2e36;
    color: #a8b0bb;
    width: 2rem;
    height: 2rem;
    border-radius: 5px;
    cursor: pointer;
  }
  .close:hover {
    background: #1c2129;
  }
  h3 {
    margin: 0 0 0.5rem;
    font-size: 0.85rem;
    color: #a8b0bb;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .estimates ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
  }
  .estimates li {
    display: grid;
    grid-template-columns: 6rem 5rem 1fr 2rem;
    gap: 0.5rem;
    align-items: center;
    padding: 0.4rem 0.6rem;
    background: #11141a;
    border-radius: 5px;
    font-size: 0.85rem;
  }
  .date {
    color: #7a818a;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .growth {
    text-align: right;
    font-variant-numeric: tabular-nums;
    font-weight: 500;
  }
  .growth.up {
    color: #66d9a8;
  }
  .growth.down {
    color: #ff8a8a;
  }
  .source {
    color: #c8ccd2;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .del {
    background: none;
    border: 1px solid transparent;
    color: #6b7280;
    cursor: pointer;
    border-radius: 4px;
  }
  .del:hover {
    color: #ff6b6b;
    border-color: #ff6b6b;
  }
  .empty {
    color: #6b7280;
    font-style: italic;
    margin: 0;
  }
  form {
    background: #11141a;
    padding: 0.75rem;
    border-radius: 6px;
  }
  .row {
    display: grid;
    grid-template-columns: 8rem 1fr auto;
    gap: 0.5rem;
    align-items: end;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    font-size: 0.8rem;
    color: #a8b0bb;
  }
  label.grow {
    flex-grow: 1;
  }
  input {
    background: #0f1115;
    border: 1px solid #2a2e36;
    color: #e6e6e6;
    border-radius: 4px;
    padding: 0.35rem 0.5rem;
    font-size: 0.9rem;
  }
  input:focus {
    outline: none;
    border-color: #3b82f6;
  }
  .primary {
    background: #1d4ed8;
    color: #fff;
    border: none;
    border-radius: 5px;
    padding: 0.4rem 0.9rem;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
  }
  .primary:hover:not(:disabled) {
    background: #2563eb;
  }
  .primary:disabled {
    opacity: 0.5;
  }
  .hint {
    color: #6b7280;
    font-size: 0.75rem;
    margin: 0.4rem 0 0;
  }
  .err {
    color: #ff8a8a;
    font-size: 0.8rem;
    margin: 0.4rem 0 0;
  }
  @media (max-width: 540px) {
    .row {
      grid-template-columns: 1fr;
    }
    .estimates li {
      grid-template-columns: 1fr 5rem 2rem;
    }
    .estimates .date {
      grid-column: 1 / -1;
      font-size: 0.75rem;
    }
  }
</style>
