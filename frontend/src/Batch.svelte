<script lang="ts">
  import { dndzone, type DndEvent } from "svelte-dnd-action";
  import { flip } from "svelte/animate";
  import { store } from "./lib/stores.svelte";
  import { fmtEur } from "./lib/format";
  import type { Batch, DndItem } from "./types";
  import FundamentalsView from "./FundamentalsView.svelte";
  import QuantityInput from "./QuantityInput.svelte";
  import { aggregateBatch, COMPACT_FIELDS, formatValue, LABEL, colorClassFor } from "./lib/fundamentalsFormat";
  import { batchRiskMix, RISK_COLOR } from "./lib/riskClass";

  interface Props {
    batch: Batch;
  }
  let { batch }: Props = $props();

  const DND_TYPE = "stocks";
  const PALETTE = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899", "#6b7280"];

  let editingName = $state(false);
  let nameDraft = $state(batch.name);
  let paletteOpen = $state(false);

  const COLLAPSE_KEY = `stoex.batch.collapsed:${batch.id}`;
  let collapsed = $state(
    typeof localStorage !== "undefined" && localStorage.getItem(COLLAPSE_KEY) === "1",
  );
  $effect(() => {
    if (typeof localStorage === "undefined") return;
    if (collapsed) localStorage.setItem(COLLAPSE_KEY, "1");
    else localStorage.removeItem(COLLAPSE_KEY);
  });

  function items() {
    return store.batchDndItems[batch.id] ?? [];
  }

  function onConsider(e: CustomEvent<DndEvent<DndItem>>) {
    store.setBatchItems(batch.id, e.detail.items);
  }
  function onFinalize(e: CustomEvent<DndEvent<DndItem>>) {
    store.setBatchItems(batch.id, e.detail.items);
    store.commitDndToPortfolio();
  }

  function startRename() {
    nameDraft = batch.name;
    editingName = true;
  }
  function commitRename() {
    const trimmed = nameDraft.trim();
    if (trimmed && trimmed !== batch.name) store.updateBatch(batch.id, { name: trimmed });
    editingName = false;
  }
  function cancelRename() {
    editingName = false;
  }

  function pickColor(c: string) {
    store.updateBatch(batch.id, { color: c });
    paletteOpen = false;
  }

  function confirmDelete() {
    if (confirm(`Batch "${batch.name}" löschen? Holdings gehen zurück in die Bibliothek.`)) {
      store.deleteBatch(batch.id);
    }
  }

  function onQuantityChange(stockId: string, v: number) {
    if (v >= 0) store.setHoldingQuantity(batch.id, stockId, v);
  }

  function quantityFor(stockId: string): number {
    const h = batch.holdings.find((h) => h.stock_id === stockId);
    return h?.quantity ?? 0;
  }

  let notingId = $state<string | null>(null);
  let noteDraft = $state("");

  function noteFor(stockId: string): string | null {
    return batch.holdings.find((h) => h.stock_id === stockId)?.note ?? null;
  }
  function openNote(stockId: string) {
    noteDraft = noteFor(stockId) ?? "";
    notingId = stockId;
  }
  function closeNote() {
    if (notingId) {
      store.setHoldingNote(batch.id, notingId, noteDraft.trim() || null);
    }
    notingId = null;
  }
  function onNoteKeydown(e: KeyboardEvent) {
    if (e.key === "Escape") { notingId = null; }
  }

  let fundamentalsOpen = $state(false);
  const aggregate = $derived(
    aggregateBatch(
      batch,
      store.fundamentals,
      (sid) => store.getStock(sid)?.ticker,
      (sid, qty) => store.holdingValueEur(sid, qty),
    ),
  );
  const riskMix = $derived(
    batchRiskMix(
      batch,
      store.fundamentals,
      (sid) => store.getStock(sid)?.ticker,
      (sid, qty) => store.holdingValueEur(sid, qty),
    ),
  );

  /** Ø Analyst-Wachstum über alle Holdings, EUR-gewichtet (aus analyst_estimates). */
  const avgAnalystGrowth = $derived.by(() => {
    let sumW = 0;
    let sumWV = 0;
    let presentCount = 0;
    for (const h of batch.holdings) {
      const g = store.averageGrowth(h.stock_id);
      if (g === null) continue;
      const w = store.holdingValueEur(h.stock_id, h.quantity);
      if (w <= 0) continue;
      sumW += w;
      sumWV += w * g;
      presentCount += 1;
    }
    if (sumW === 0) return { value: null as number | null, present: presentCount, total: batch.holdings.length };
    return { value: sumWV / sumW, present: presentCount, total: batch.holdings.length };
  });

  let stress = $derived(store.stressPct(batch.id));
  function onStressInput(ev: Event) {
    const v = parseFloat((ev.target as HTMLInputElement).value);
    if (!Number.isNaN(v)) store.setStress(batch.id, v);
  }
  function resetStress() {
    store.setStress(batch.id, 0);
  }
</script>

<section class="batch" class:collapsed style:--c={batch.color}>
  <header>
    <button
      type="button"
      class="collapse"
      onclick={() => (collapsed = !collapsed)}
      aria-expanded={!collapsed}
      title={collapsed ? "Aufklappen" : "Zuklappen"}
    >{collapsed ? "▸" : "▾"}</button>
    <span class="dot" aria-hidden="true"></span>
    {#if editingName}
      <input
        class="name-input"
        bind:value={nameDraft}
        onkeydown={(e) => (e.key === "Enter" ? commitRename() : e.key === "Escape" ? cancelRename() : null)}
        onblur={commitRename}
        autofocus
      />
    {:else}
      <button class="name" onclick={startRename} title="Klick zum Umbenennen">{batch.name}</button>
    {/if}
    <span class="count">{items().length}</span>
    {#if avgAnalystGrowth.value !== null}
      <span
        class="analyst-avg"
        class:up={avgAnalystGrowth.value >= 0}
        class:down={avgAnalystGrowth.value < 0}
        title={`Ø Analyst-Wachstum (EUR-gewichtet) über ${avgAnalystGrowth.present}/${avgAnalystGrowth.total} Holdings — aus Schätzungen + Yahoo-Konsens.`}
      >
        Ø {avgAnalystGrowth.value >= 0 ? "+" : ""}{avgAnalystGrowth.value.toFixed(1)} %
        {#if avgAnalystGrowth.present < avgAnalystGrowth.total}
          <span class="cov-small">{avgAnalystGrowth.present}/{avgAnalystGrowth.total}</span>
        {/if}
      </span>
    {/if}
    {#if aggregate.data.recommendation_mean !== null && aggregate.data.recommendation_mean !== undefined}
      {@const rec = aggregate.data.recommendation_mean}
      <span
        class="analyst-avg consensus"
        class:up={rec <= 2.0}
        class:down={rec >= 3.5}
        title={`Yahoo-Konsens (1 = Buy, 5 = Sell), EUR-gewichtet über ${aggregate.coverage.recommendation_mean?.present ?? 0}/${aggregate.total_holdings} Holdings.`}
      >
        ★ {rec.toFixed(1)}
      </span>
    {/if}
    {#if collapsed && aggregate.data.kgv_trailing !== null && aggregate.data.kgv_trailing !== undefined}
      {@const cov = aggregate.coverage.kgv_trailing}
      <span
        class="metric-chip"
        title={`Ø KGV (trail.), EUR-gewichtet · ${cov?.present ?? 0}/${aggregate.total_holdings} Holdings`}
      >
        KGV {formatValue("kgv_trailing", aggregate.data.kgv_trailing)}
      </span>
    {/if}
    {#if collapsed && aggregate.data.net_margin !== null && aggregate.data.net_margin !== undefined}
      {@const nm = aggregate.data.net_margin as number}
      {@const cov = aggregate.coverage.net_margin}
      <span
        class="metric-chip"
        class:up={nm > 0}
        class:down={nm < 0}
        title={`Ø Nettomarge, EUR-gewichtet · ${cov?.present ?? 0}/${aggregate.total_holdings} Holdings`}
      >
        NM {formatValue("net_margin", nm)}
      </span>
    {/if}
    <span class="sum" class:stressed={stress !== 0} title="Summe Batch-Wert in EUR (mit Stress)">
      Σ {fmtEur(store.stressedBatchValueEur(batch))}
    </span>
    <button class="icon" title="Farbe" onclick={() => (paletteOpen = !paletteOpen)}>🎨</button>
    <button class="icon danger" title="Löschen" onclick={confirmDelete}>✕</button>
  </header>

  {#if !collapsed}
  <div class="stress-row" class:active={stress !== 0}>
    <span class="stress-label" title="Stress-Schock auf diesen Batch in %">Stress</span>
    <input
      type="range"
      min="-100"
      max="200"
      step="5"
      value={stress}
      oninput={onStressInput}
      aria-label="Stress in %"
    />
    <input
      type="number"
      class="stress-num"
      min="-100"
      max="200"
      step="1"
      value={stress}
      oninput={onStressInput}
      aria-label="Stress in % (numerisch)"
    />
    <span class="stress-unit">%</span>
    {#if stress !== 0}
      <button class="reset" onclick={resetStress} title="Stress zurücksetzen">↺</button>
    {/if}
  </div>

  {#if riskMix && (riskMix.defensive + riskMix.neutral + riskMix.aggressive) > 0}
    <div class="risk-mix" title="EUR-gewichtete Risiko-Mischung. Klasse aus Yahoo-β, Sektor und Div-Yield abgeleitet.">
      <span class="risk-mix-label">Risiko-Mix</span>
      <div class="risk-bar">
        {#if riskMix.defensive > 0}
          <div class="risk-seg" style:width={`${riskMix.defensive * 100}%`}
               style:background={RISK_COLOR.defensive}
               title={`Defensiv: ${(riskMix.defensive * 100).toFixed(0)} %`}></div>
        {/if}
        {#if riskMix.neutral > 0}
          <div class="risk-seg" style:width={`${riskMix.neutral * 100}%`}
               style:background={RISK_COLOR.neutral}
               title={`Neutral: ${(riskMix.neutral * 100).toFixed(0)} %`}></div>
        {/if}
        {#if riskMix.aggressive > 0}
          <div class="risk-seg" style:width={`${riskMix.aggressive * 100}%`}
               style:background={RISK_COLOR.aggressive}
               title={`Aggressiv: ${(riskMix.aggressive * 100).toFixed(0)} %`}></div>
        {/if}
        {#if riskMix.unknown > 0}
          <div class="risk-seg unk" style:width={`${riskMix.unknown * 100}%`}
               title={`Unbekannt: ${(riskMix.unknown * 100).toFixed(0)} %`}></div>
        {/if}
      </div>
      <span class="risk-pct"
            style:color={RISK_COLOR.defensive}
            title="Defensiv">{Math.round(riskMix.defensive * 100)}%</span>
      <span class="risk-pct"
            style:color={RISK_COLOR.neutral}>{Math.round(riskMix.neutral * 100)}%</span>
      <span class="risk-pct"
            style:color={RISK_COLOR.aggressive}>{Math.round(riskMix.aggressive * 100)}%</span>
    </div>
  {/if}

  {#if aggregate.holdings_with_cache > 0}
    <div class="fund-compact">
      <button
        type="button"
        class="fund-toggle"
        onclick={() => (fundamentalsOpen = !fundamentalsOpen)}
        aria-expanded={fundamentalsOpen}
        title="EUR-gewichtete Durchschnittswerte der Holdings"
      >
        {fundamentalsOpen ? "▾" : "▸"} Σ
      </button>
      {#each COMPACT_FIELDS as f (f)}
        {@const v = aggregate.data[f] ?? null}
        {@const cov = aggregate.coverage[f]}
        <span class="fund-kv" title={LABEL[f]}>
          <span class="fk">{LABEL[f]}</span>
          <span class="fv {colorClassFor(f, v)}">{formatValue(f, v)}</span>
          {#if cov && cov.present < cov.total}
            <span class="fcov">{cov.present}/{cov.total}</span>
          {/if}
        </span>
      {/each}
    </div>
    {#if fundamentalsOpen}
      <div class="fund-detail">
        <FundamentalsView data={aggregate.data} coverage={aggregate.coverage} ts={aggregate.oldest_ts} />
      </div>
    {/if}
  {:else if batch.holdings.length > 0}
    <div class="fund-compact muted">
      <span>Σ noch keine Fundamentaldaten — „↻ Fundamentals" im Header.</span>
    </div>
  {/if}

  {#if paletteOpen}
    <div class="palette">
      {#each PALETTE as c}
        <button class="swatch" style:background={c} aria-label={c} onclick={() => pickColor(c)}></button>
      {/each}
    </div>
  {/if}

  <div
    class="zone"
    use:dndzone={{ items: items(), type: DND_TYPE, flipDurationMs: 150, dropTargetStyle: {} }}
    onconsider={onConsider}
    onfinalize={onFinalize}
  >
    {#each items() as item (item.id)}
      {@const s = store.getStock(item.stock_id)}
      {@const qty = quantityFor(item.stock_id)}
      {@const avg = store.averageGrowth(item.stock_id)}
      <div class="holding" animate:flip={{ duration: 150 }}>
        {#if s}
          <div class="row1">
            <span class="name-text" title={s.name}>{s.name}</span>
            {#if avg !== null}
              <span class="avg-badge" class:up={avg >= 0} class:down={avg < 0}>
                {avg >= 0 ? "+" : ""}{avg.toFixed(0)}%
              </span>
            {/if}
          </div>
          <div class="row2">
            <span class="ticker">{s.ticker}</span>
            <QuantityInput
              value={qty}
              onChange={(v) => onQuantityChange(item.stock_id, v)}
            />
            <span
              class="eur"
              class:stressed={stress !== 0}
              title={`Kurs: ${store.prices[s.ticker]?.price.toFixed(2) ?? "—"} ${s.currency}${stress !== 0 ? ` · base: ${fmtEur(store.holdingValueEur(item.stock_id, qty), true)}` : ""}`}
            >
              {fmtEur(store.stressedHoldingValueEur(batch.id, item.stock_id, qty), true)}
            </span>
            <button
              type="button"
              class="info"
              onclick={(e) => { e.stopPropagation(); store.openStockModal(item.stock_id); }}
              aria-label="Analystenschätzungen"
              title="Analystenschätzungen"
            >ⓘ</button>
            <button
              type="button"
              class="note-btn"
              class:has-note={!!noteFor(item.stock_id)}
              onclick={(e) => { e.stopPropagation(); openNote(item.stock_id); }}
              aria-label="Notiz"
              title={noteFor(item.stock_id) ? "Notiz bearbeiten" : "Notiz hinzufügen"}
              touch-action="auto"
            >✎</button>
          </div>
          {#if notingId === item.stock_id}
            <textarea
              class="note-area"
              bind:value={noteDraft}
              onblur={closeNote}
              onkeydown={onNoteKeydown}
              placeholder="Warum habe ich diese Aktie gekauft?"
              rows="2"
              autofocus
            ></textarea>
          {:else if noteFor(item.stock_id)}
            <button
              type="button"
              class="note-preview"
              onclick={(e) => { e.stopPropagation(); openNote(item.stock_id); }}
            >{noteFor(item.stock_id)}</button>
          {/if}
        {:else}
          <div class="row1">
            <span class="name-text">unbekannt: {item.stock_id}</span>
          </div>
          <div class="row2">
            <span class="ticker err">?</span>
          </div>
        {/if}
      </div>
    {/each}
    {#if items().length === 0}
      <p class="empty">Aktien hierher ziehen</p>
    {/if}
  </div>
  {/if}
</section>

<style>
  .batch {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-left: 3px solid var(--c);
    border-radius: 8px;
    padding: 0.6rem 0.75rem 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    transition: box-shadow 120ms, border-color 120ms;
  }
  .batch:has(.stress-row.active) {
    border-color: #f59e0b;
    box-shadow: 0 0 0 1px rgba(245, 158, 11, 0.25);
  }
  header {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .collapse {
    background: none;
    border: 1px solid transparent;
    color: var(--text);
    cursor: pointer;
    border-radius: 4px;
    padding: 0 0.3rem;
    font-size: 0.85rem;
    line-height: 1.2;
    flex-shrink: 0;
  }
  .collapse:hover {
    background: var(--bg-hover);
    border-color: var(--border);
  }
  .metric-chip {
    color: var(--text-bright);
    font-size: 0.78rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    background: var(--bg-input);
    border-radius: 999px;
    padding: 0.1rem 0.55rem;
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
  }
  .metric-chip.up { color: #66d9a8; }
  .metric-chip.down { color: #ff8a8a; }
  .batch.collapsed {
    padding-bottom: 0.6rem;
  }
  .dot {
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    background: var(--c);
    flex-shrink: 0;
  }
  .name {
    flex: 1;
    text-align: left;
    background: none;
    border: none;
    color: var(--text-bright);
    font-weight: 500;
    font-size: 0.95rem;
    cursor: text;
    padding: 0.2rem 0.3rem;
    border-radius: 4px;
  }
  .name:hover {
    background: var(--bg-hover);
  }
  .name-input {
    flex: 1;
    background: var(--bg-pane);
    border: 1px solid #3b82f6;
    color: var(--text-bright);
    border-radius: 4px;
    padding: 0.2rem 0.4rem;
    font-size: 0.95rem;
  }
  .count {
    color: var(--text-subtle);
    font-size: 0.8rem;
    padding: 0 0.2rem;
  }
  .sum {
    color: var(--text-bright);
    font-size: 0.82rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 0.1rem 0.65rem;
  }
  .analyst-avg {
    color: var(--text-bright);
    font-size: 0.78rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    background: var(--bg-input);
    border-radius: 999px;
    padding: 0.1rem 0.55rem;
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
  }
  .analyst-avg.up { color: #66d9a8; }
  .analyst-avg.down { color: #ff8a8a; }
  .analyst-avg .cov-small {
    color: var(--text-subtle);
    font-size: 0.68rem;
  }
  .sum.stressed {
    color: #fbbf24;
  }
  .stress-row {
    display: grid;
    grid-template-columns: auto 1fr 4rem auto auto;
    gap: 0.5rem;
    align-items: center;
    padding: 0.25rem 0.5rem;
    background: var(--bg-input);
    border-radius: 5px;
    color: var(--text-subtle);
    font-size: 0.8rem;
  }
  .stress-row.active {
    background: var(--warn-subtle);
    color: #fbbf24;
  }
  .stress-label {
    user-select: none;
  }
  .stress-row input[type="range"] {
    accent-color: #f59e0b;
    margin: 0;
  }
  .stress-num {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.15rem 0.35rem;
    font-size: 0.8rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    width: 100%;
  }
  .stress-num:focus {
    outline: none;
    border-color: #f59e0b;
  }
  .stress-unit {
    color: inherit;
  }
  .reset {
    background: none;
    border: 1px solid var(--border);
    color: #fbbf24;
    cursor: pointer;
    padding: 0.05rem 0.4rem;
    border-radius: 3px;
    font-size: 0.85rem;
  }
  .reset:hover {
    background: var(--warn-subtle);
  }
  .eur.stressed {
    color: #fbbf24;
  }
  .icon {
    background: none;
    border: 1px solid transparent;
    color: var(--text);
    cursor: pointer;
    padding: 0.15rem 0.4rem;
    border-radius: 4px;
    font-size: 0.85rem;
  }
  .icon:hover {
    background: var(--bg-hover);
    border-color: var(--border);
  }
  .icon.danger:hover {
    color: #ff6b6b;
    border-color: #ff6b6b;
  }
  .palette {
    display: flex;
    gap: 0.3rem;
    padding: 0.3rem;
    background: var(--bg-input);
    border-radius: 5px;
  }
  .swatch {
    width: 1.3rem;
    height: 1.3rem;
    border: 1px solid var(--border);
    border-radius: 3px;
    cursor: pointer;
  }
  .swatch:hover {
    transform: scale(1.1);
  }
  .zone {
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
    min-height: 3rem;
    padding: 0.2rem;
    border-radius: 5px;
    background: var(--bg-input);
  }
  .holding {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    padding: 0.35rem 0.55rem;
    background: #1b2029;
    border: 1px solid #262c36;
    border-radius: 4px;
    cursor: grab;
    user-select: none;
    touch-action: none;
  }
  .holding:active {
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
    grid-template-columns: minmax(0, auto) 5rem 1fr 1.6rem 1.4rem;
    gap: 0.5rem;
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
  .name-text {
    color: var(--text-bright);
    font-size: 0.92rem;
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  .eur {
    color: var(--text-bright);
    font-size: 0.85rem;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .avg-badge {
    display: inline-block;
    background: var(--bg-input);
    padding: 0.05rem 0.4rem;
    border-radius: 999px;
    font-size: 0.7rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }
  .avg-badge.up {
    color: #66d9a8;
  }
  .avg-badge.down {
    color: #ff8a8a;
  }
  .info {
    background: none;
    border: 1px solid transparent;
    color: var(--text-subtle);
    cursor: pointer;
    border-radius: 4px;
    padding: 0 0.3rem;
    font-size: 0.9rem;
    /* dnd-action soll Klicks auf Buttons NICHT als drag interpretieren */
    touch-action: auto;
  }
  .info:hover {
    color: #66d9a8;
    border-color: #2a3a32;
  }
  .note-btn {
    background: none;
    border: 1px solid transparent;
    color: var(--text-faint);
    cursor: pointer;
    border-radius: 4px;
    padding: 0 0.25rem;
    font-size: 0.95rem;
    line-height: 1;
    touch-action: auto;
  }
  .note-btn:hover, .note-btn.has-note {
    color: #38bdf8;
  }
  .note-area {
    width: 100%;
    background: var(--bg-pane);
    border: 1px solid #38bdf8;
    border-radius: 4px;
    color: var(--text);
    font-size: 0.78rem;
    font-family: inherit;
    padding: 0.3rem 0.5rem;
    resize: vertical;
    outline: none;
    min-height: 2.8rem;
    line-height: 1.5;
    touch-action: auto;
  }
  .note-preview {
    display: block;
    width: 100%;
    text-align: left;
    background: none;
    border: none;
    color: #38bdf8;
    font-size: 0.75rem;
    line-height: 1.4;
    padding: 0.1rem 0.2rem;
    cursor: text;
    white-space: pre-wrap;
    word-break: break-word;
    border-radius: 3px;
    opacity: 0.85;
    touch-action: auto;
  }
  .note-preview:hover {
    opacity: 1;
    background: var(--bg-hover);
  }
  .empty {
    color: var(--text-subtle);
    font-size: 0.8rem;
    text-align: center;
    padding: 0.5rem;
    margin: 0;
    font-style: italic;
  }
  .fund-compact {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 0.8rem;
    align-items: center;
    padding: 0.25rem 0.5rem;
    background: var(--bg-input);
    border-radius: 5px;
    font-size: 0.75rem;
    color: #c8ccd2;
  }
  .fund-compact.muted {
    color: var(--text-subtle);
    font-style: italic;
  }
  .fund-toggle {
    background: none;
    border: 1px solid var(--border);
    color: var(--text);
    padding: 0.05rem 0.4rem;
    border-radius: 4px;
    cursor: pointer;
    font-size: 0.75rem;
  }
  .fund-toggle:hover {
    background: var(--bg-hover);
    color: var(--text-bright);
  }
  .fund-kv {
    display: inline-flex;
    align-items: baseline;
    gap: 0.25rem;
  }
  .fk {
    color: var(--text-subtle);
  }
  .fv {
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
    font-weight: 500;
  }
  .fv.up { color: #66d9a8; }
  .fv.down { color: #ff8a8a; }
  .fcov {
    color: var(--text-subtle);
    font-size: 0.68rem;
    font-variant-numeric: tabular-nums;
  }
  .fund-detail {
    padding: 0.5rem 0.5rem;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    border-radius: 5px;
  }
  .risk-mix {
    display: grid;
    grid-template-columns: auto 1fr auto auto auto;
    gap: 0.4rem 0.5rem;
    align-items: center;
    padding: 0.3rem 0.55rem;
    background: var(--bg-input);
    border-radius: 5px;
    font-size: 0.75rem;
    color: #c8ccd2;
  }
  .risk-mix-label {
    color: var(--text-subtle);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 0.68rem;
  }
  .risk-bar {
    display: flex;
    width: 100%;
    height: 0.55rem;
    border-radius: 999px;
    overflow: hidden;
    background: #0a0c10;
  }
  .risk-seg {
    height: 100%;
  }
  .risk-seg.unk {
    background: repeating-linear-gradient(
      45deg, var(--border), var(--border) 4px, #0a0c10 4px, #0a0c10 8px
    );
  }
  .risk-pct {
    font-variant-numeric: tabular-nums;
    font-weight: 500;
    font-size: 0.7rem;
    min-width: 1.8rem;
    text-align: right;
  }
</style>
