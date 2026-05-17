<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import type { DriftMode, StockNode } from "./types";
  import { IMPLEMENTED_DRIFT } from "./types";
  import FundamentalsView from "./FundamentalsView.svelte";
  import { classifyRisk, RISK_LABEL, RISK_COLOR } from "./lib/riskClass";

  interface Props {
    stockId: string;
    onClose: () => void;
  }
  let { stockId, onClose }: Props = $props();

  let stock = $derived<StockNode | undefined>(store.getStock(stockId));
  let avg = $derived(store.averageGrowth(stockId));
  let fundamentals = $derived(store.getFundamentals(stockId));
  let risk = $derived(fundamentals ? classifyRisk(fundamentals.data) : null);

  let growthDraft = $state("");
  let sourceDraft = $state("");
  let submitting = $state(false);
  let localErr = $state<string | null>(null);

  // --- Drift-Override (Phase 6e.2) ---
  const DRIFT_LABEL: Record<DriftMode, string> = {
    historical: "Historisch (Status Quo)",
    analyst: "Analyst (rein)",
    analyst_blend: "Analyst-Blend",
    capm: "CAPM",
    zero: "Null-Drift",
  };
  let overrideSaving = $state(false);

  async function setOverride(mode: DriftMode | null) {
    overrideSaving = true;
    localErr = null;
    try {
      await store.patchStock(stockId, { model_override: { drift: mode } });
    } catch (e) {
      localErr = (e as Error).message;
    } finally {
      overrideSaving = false;
    }
  }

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

      <section class="fundamentals">
        <div class="fund-head">
          <h3>Fundamentaldaten</h3>
          {#if risk && risk.cls}
            <span class="risk-badge" style:--rc={RISK_COLOR[risk.cls]}
                  title={`Score ${risk.score.toFixed(2)} · aus β ${risk.parts.beta !== null ? "✓" : "—"} · Sektor ${risk.parts.sector !== null ? "✓" : "—"} · Div ${risk.parts.div !== null ? "✓" : "—"}`}>
              <span class="risk-dot"></span> {RISK_LABEL[risk.cls]}
            </span>
          {/if}
          <button
            class="refresh-btn"
            type="button"
            onclick={() => store.refreshFundamentalsOne(stockId)}
            disabled={store.refreshingFundamentals}
            title="Diese Aktie jetzt von Yahoo nachladen"
          >
            {store.refreshingFundamentals ? "…" : "↻ aktualisieren"}
          </button>
        </div>
        {#if fundamentals}
          <FundamentalsView data={fundamentals.data} ts={fundamentals.ts} />
        {:else}
          <p class="empty">Noch nicht geladen. Klick „↻ aktualisieren" — Yahoo-Daten brauchen ein paar Sekunden.</p>
        {/if}
      </section>

      <section class="override">
        <h3>Drift-Override (nur für Simulation)</h3>
        <div class="ov-row">
          <label>
            <span>Drift-Modell</span>
            <select
              value={stock.model_override?.drift ?? ""}
              disabled={overrideSaving}
              onchange={(e) => {
                const v = (e.target as HTMLSelectElement).value;
                setOverride(v === "" ? null : (v as DriftMode));
              }}
            >
              <option value="">vererbt (globale Wahl im Sim-Panel)</option>
              {#each IMPLEMENTED_DRIFT as mode (mode)}
                <option value={mode}>{DRIFT_LABEL[mode]}</option>
              {/each}
            </select>
          </label>
          {#if stock.model_override?.drift}
            <span class="override-active">Aktiv: {DRIFT_LABEL[stock.model_override.drift]}</span>
          {/if}
        </div>
        <p class="hint">
          Setzt das Drift-Modell speziell für diese Aktie. Parameter (rf, μ_Markt,
          Analyst-Gewicht) kommen weiterhin aus der globalen Auswahl.
        </p>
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
    background: var(--bg-card);
    border: 1px solid var(--border);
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
    color: var(--text-bright);
    font-weight: 500;
  }
  .meta {
    margin-top: 0.35rem;
    color: var(--text-subtle);
    font-size: 0.85rem;
    display: flex;
    align-items: center;
    gap: 0.6rem;
  }
  .avg {
    background: var(--bg-hover);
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
    border: 1px solid var(--border);
    color: var(--text);
    width: 2rem;
    height: 2rem;
    border-radius: 5px;
    cursor: pointer;
  }
  .close:hover {
    background: var(--bg-hover);
  }
  h3 {
    margin: 0 0 0.5rem;
    font-size: 0.85rem;
    color: var(--text);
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
    background: var(--bg-input);
    border-radius: 5px;
    font-size: 0.85rem;
  }
  .date {
    color: var(--text-subtle);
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
    color: var(--text-subtle);
    cursor: pointer;
    border-radius: 4px;
  }
  .del:hover {
    color: #ff6b6b;
    border-color: #ff6b6b;
  }
  .empty {
    color: var(--text-subtle);
    font-style: italic;
    margin: 0;
  }
  form {
    background: var(--bg-input);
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
    color: var(--text);
  }
  label.grow {
    flex-grow: 1;
  }
  input {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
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
    color: var(--text-subtle);
    font-size: 0.75rem;
    margin: 0.4rem 0 0;
  }
  .err {
    color: #ff8a8a;
    font-size: 0.8rem;
    margin: 0.4rem 0 0;
  }
  .override {
    background: var(--bg-input);
    padding: 0.6rem 0.75rem;
    border-radius: 6px;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }
  .ov-row {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
  }
  .ov-row label {
    flex: 1;
    min-width: 14rem;
  }
  .ov-row select {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 4px;
    padding: 0.35rem 0.5rem;
    font-size: 0.85rem;
  }
  .ov-row select:focus {
    outline: none;
    border-color: #3b82f6;
  }
  .override-active {
    color: #66d9a8;
    font-size: 0.78rem;
    font-weight: 500;
    background: var(--bg-hover);
    padding: 0.15rem 0.5rem;
    border-radius: 999px;
  }
  .fundamentals {
    background: var(--bg-input);
    padding: 0.6rem 0.75rem;
    border-radius: 6px;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  .fund-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }
  .risk-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.15rem 0.6rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 500;
    color: var(--rc);
    background: rgba(0, 0, 0, 0.25);
    border: 1px solid var(--rc);
    margin-left: auto;
  }
  .risk-dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: var(--rc);
  }
  .refresh-btn {
    background: var(--bg-hover);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 0.25rem 0.6rem;
    border-radius: 4px;
    font-size: 0.78rem;
    cursor: pointer;
  }
  .refresh-btn:hover:not(:disabled) {
    background: var(--border);
    color: var(--text-bright);
  }
  .refresh-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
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
