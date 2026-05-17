<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import { api } from "./lib/api";
  import HelpModal from "./HelpModal.svelte";
  import { themeState } from "./lib/theme.svelte";
  import type { CorrelationResponse, CorrelationStockInfo } from "./types";

  let helpOpen = $state(false);

  const LABEL_W = 72;
  const LABEL_H = 72;

  let batchGroups = $derived(
    store.portfolio.batches
      .map((b) => ({
        id: b.id,
        name: b.name,
        stockIds: b.holdings.map((h) => h.stock_id),
      }))
      .filter((b) => b.stockIds.length > 0),
  );

  let allStockIds = $derived(batchGroups.flatMap((b) => b.stockIds));

  let selectedIds = $state<Set<string>>(new Set());
  let windowYears = $state(3);

  $effect(() => {
    selectedIds = new Set(batchGroups.flatMap((b) => b.stockIds));
  });

  let loading = $state(false);
  let result = $state<CorrelationResponse | null>(null);
  let errorMsg = $state<string | null>(null);

  async function compute() {
    if (selectedIds.size < 2) {
      errorMsg = "Mindestens 2 Titel auswählen.";
      return;
    }
    loading = true;
    errorMsg = null;
    try {
      const r = await api.computeCorrelation({
        window_years: windowYears,
        stock_ids: [...selectedIds],
      });
      if (r.error) {
        errorMsg = r.error;
        result = null;
      } else {
        result = r;
      }
    } catch (e: unknown) {
      errorMsg = e instanceof Error ? e.message : "Fehler beim Laden";
    } finally {
      loading = false;
    }
  }

  function toggleBatch(stockIds: string[]) {
    const allSel = stockIds.every((id) => selectedIds.has(id));
    const next = new Set(selectedIds);
    stockIds.forEach((id) => (allSel ? next.delete(id) : next.add(id)));
    selectedIds = next;
  }

  function toggleStock(id: string) {
    const next = new Set(selectedIds);
    next.has(id) ? next.delete(id) : next.add(id);
    selectedIds = next;
  }

  function toggleAll() {
    selectedIds =
      selectedIds.size === allStockIds.length ? new Set() : new Set(allStockIds);
  }

  function indeterminate(node: HTMLInputElement, value: boolean) {
    node.indeterminate = value;
    return { update: (v: boolean) => { node.indeterminate = v; } };
  }

  // --- Heatmap ---
  function cellSize(n: number): number {
    return Math.max(32, Math.min(64, Math.floor(500 / Math.max(1, n))));
  }

  function lerpHex(a: string, b: string, t: number): string {
    const p = (h: string, o: number) => parseInt(h.slice(o, o + 2), 16);
    const ch = (x: number) => x.toString(16).padStart(2, "0");
    const r = Math.round(p(a, 1) + (p(b, 1) - p(a, 1)) * t);
    const g = Math.round(p(a, 3) + (p(b, 3) - p(a, 3)) * t);
    const bv = Math.round(p(a, 5) + (p(b, 5) - p(a, 5)) * t);
    return `#${ch(r)}${ch(g)}${ch(bv)}`;
  }

  const RED   = "#dc2626";
  const GREEN = "#16a34a";

  function cellFill(v: number | null, diag: boolean): string {
    const NEUTRAL = themeState.isLight ? "#c4cdd8" : "#252930";
    const DIAG    = themeState.isLight ? "#dde4ec" : "#1a1d23";
    if (diag) return DIAG;
    if (v === null) return NEUTRAL;
    return v >= 0 ? lerpHex(NEUTRAL, RED, Math.min(1, v)) : lerpHex(NEUTRAL, GREEN, Math.min(1, -v));
  }

  function cellTextFill(v: number | null, diag: boolean): string {
    if (diag) return themeState.isLight ? "#64748b" : "#4a5060";
    if (v === null) return themeState.isLight ? "#94a3b8" : "#666";
    return Math.abs(v) > 0.5 ? "#fff" : (themeState.isLight ? "#475569" : "#8a9099");
  }

  function cellLabel(v: number | null, diag: boolean): string {
    if (diag) return "1.00";
    return v === null ? "—" : v.toFixed(2);
  }

  function corrDesc(v: number | null): string {
    if (v === null) return "k. A.";
    if (v >  0.70) return "stark positiv";
    if (v >  0.40) return "positiv";
    if (v >  0.10) return "leicht positiv";
    if (v >= -0.10) return "kaum Korrelation";
    if (v >= -0.40) return "leicht negativ";
    if (v >= -0.70) return "negativ";
    return "stark negativ";
  }

  // --- Tooltip ---
  let tooltip = $state<{ x: number; y: number; text: string } | null>(null);

  function onEnter(e: MouseEvent, row: CorrelationStockInfo, col: CorrelationStockInfo, v: number | null) {
    const text =
      row.stock_id === col.stock_id
        ? `${row.ticker} — Autokorrelation`
        : `${row.ticker} × ${col.ticker}:  ${v === null ? "k. A." : v.toFixed(3)}  (${corrDesc(v)})`;
    tooltip = { x: e.clientX, y: e.clientY, text };
  }
  function onLeave() { tooltip = null; }
  function onMove(e: MouseEvent) { if (tooltip) tooltip = { ...tooltip, x: e.clientX, y: e.clientY }; }
</script>

<svelte:window onmousemove={onMove} />

<div class="root">

  <!-- Sidebar: Titel-Auswahl -->
  <aside class="sidebar">
    <div class="sidebar-top">
      <span class="sidebar-title">Titel</span>
      <button class="all-btn" onclick={toggleAll}>
        {selectedIds.size === allStockIds.length ? "Keine" : "Alle"}
      </button>
    </div>

    <div class="groups">
      {#each batchGroups as bg}
        {@const allSel = bg.stockIds.every((id) => selectedIds.has(id))}
        {@const someSel = bg.stockIds.some((id) => selectedIds.has(id))}
        <div class="group">
          <label class="group-header">
            <input
              type="checkbox"
              checked={allSel}
              use:indeterminate={someSel && !allSel}
              onchange={() => toggleBatch(bg.stockIds)}
            />
            <span class="group-name">{bg.name}</span>
          </label>
          {#each bg.stockIds as sid}
            <label class="stock-row">
              <input
                type="checkbox"
                checked={selectedIds.has(sid)}
                onchange={() => toggleStock(sid)}
              />
              <span class="stock-ticker">{store.getStock(sid)?.ticker ?? sid}</span>
              <span class="stock-name">{store.getStock(sid)?.name ?? ""}</span>
            </label>
          {/each}
        </div>
      {/each}
    </div>

    <div class="sel-count">{selectedIds.size} / {allStockIds.length} ausgewählt</div>
  </aside>

  <!-- Hauptbereich -->
  <div class="main">
    <div class="controls">
      <div class="period-row">
        <span class="ctrl-lbl">Zeitraum</span>
        {#each [1, 3, 5, 10] as y}
          <button
            class="period-btn"
            class:active={windowYears === y}
            onclick={() => (windowYears = y)}>{y}J</button
          >
        {/each}
      </div>
      <button
        class="run-btn"
        onclick={compute}
        disabled={loading || selectedIds.size < 2}
      >
        {loading ? "Lädt…" : "Berechnen"}
      </button>
      <button class="help-btn" onclick={() => (helpOpen = true)} title="Hilfe">?</button>
    </div>

    {#if errorMsg}
      <div class="error-box">{errorMsg}</div>
    {/if}

    {#if result && result.matrix.length > 0}
      {@const si = result.stock_info}
      {@const n = si.length}
      {@const cs = cellSize(n)}
      {@const svgW = LABEL_W + n * cs + 1}
      {@const svgH = LABEL_H + n * cs + 1}

      <div class="heatmap-wrap">
        <svg width={svgW} height={svgH} class="heatmap">
          <!-- Spalten-Labels oben (rotiert) -->
          {#each si as col, j}
            <text
              x={LABEL_W + j * cs + cs / 2}
              y={LABEL_H - 8}
              class="ax-lbl"
              transform="rotate(-45,{LABEL_W + j * cs + cs / 2},{LABEL_H - 8})"
              text-anchor="start">{col.ticker}</text
            >
          {/each}

          {#each si as row, i}
            <!-- Zeilen-Label links -->
            <text
              x={LABEL_W - 7}
              y={LABEL_H + i * cs + cs / 2 + 4}
              class="ax-lbl"
              text-anchor="end">{row.ticker}</text
            >

            <!-- Zellen -->
            {#each si as col, j}
              {@const v = result.matrix[i][j]}
              {@const diag = i === j}
              <rect
                x={LABEL_W + j * cs}
                y={LABEL_H + i * cs}
                width={cs - 1}
                height={cs - 1}
                rx={3}
                fill={cellFill(v, diag)}
                style="cursor:default"
                onmouseenter={(e) => onEnter(e, row, col, v)}
                onmouseleave={onLeave}
              />
              {#if cs >= 36}
                <text
                  x={LABEL_W + j * cs + cs / 2}
                  y={LABEL_H + i * cs + cs / 2 + (cs >= 48 ? 4 : 3)}
                  text-anchor="middle"
                  fill={cellTextFill(v, diag)}
                  font-size={cs >= 52 ? 11 : 9}
                  font-family="monospace"
                  pointer-events="none"
                >{cellLabel(v, diag)}</text
                >
              {/if}
            {/each}
          {/each}
        </svg>
      </div>

      <div class="footer">
        <div class="legend">
          <span class="leg-val neg">−1</span>
          <div class="leg-bar neg-bar"></div>
          <span class="leg-val zero">0</span>
          <div class="leg-bar pos-bar"></div>
          <span class="leg-val pos">+1</span>
        </div>
        <span class="stats-txt">
          {result.n_days} Handelstage · {result.window_years}J Fenster{result.missing_tickers.length
            ? ` · Fehlend: ${result.missing_tickers.join(", ")}`
            : ""}
        </span>
      </div>
    {:else if !loading}
      <div class="hint">Titel auswählen und "Berechnen" klicken.</div>
    {/if}
  </div>
</div>

{#if tooltip}
  <div class="tt" style="left:{tooltip.x + 14}px;top:{tooltip.y - 38}px">
    {tooltip.text}
  </div>
{/if}

<HelpModal bind:open={helpOpen} title="Korrelationsmatrix — Hilfe">
  {#snippet children()}
    <div class="help">

      <section>
        <h3>Was bedeuten die Zahlen?</h3>
        <p>
          Die Pearson-Korrelation misst, wie eng zwei Aktien sich täglich gleichbewegen.
          Berechnet aus den täglichen Log-Renditen über den gewählten Zeitraum.
        </p>
        <table>
          <thead><tr><th>Wert</th><th>Bedeutung</th><th>Praxisbeispiel</th></tr></thead>
          <tbody>
            <tr><td class="pos">+0.87</td><td>sehr stark positiv</td><td>Apple / Microsoft — fallen und steigen fast identisch</td></tr>
            <tr><td class="pos">+0.40</td><td>moderat positiv</td><td>SAP / DAX-ETF — tendenziell gleiche Richtung</td></tr>
            <tr><td class="neu">±0.10</td><td>kaum Zusammenhang</td><td>Nestlé / Bitcoin — weitgehend unabhängig</td></tr>
            <tr><td class="neg">−0.15</td><td>leicht negativ</td><td>Tech-Portfolio / Gold — Gold stabilisiert leicht</td></tr>
            <tr><td class="neg">−0.65</td><td>stark negativ</td><td>Short-ETF / Index — gegenläufige Bewegung</td></tr>
          </tbody>
        </table>
      </section>

      <section>
        <h3>Warum ist das für Diversifikation entscheidend?</h3>
        <p>
          Echte Diversifikation bedeutet nicht "viele Aktien", sondern "Aktien die sich in Krisen
          <em>nicht</em> gleichbewegen". Beispiel: Ein Crash von −30 % in Tech-Werten.
        </p>
        <div class="example">
          <div class="ex-row bad">
            <span class="ex-label">Microsoft</span>
            <span class="ex-corr pos">ρ = +0.88 zu Apple</span>
            <span class="ex-result">fällt ebenfalls stark — kein Puffer</span>
          </div>
          <div class="ex-row ok">
            <span class="ex-label">Gold-ETF</span>
            <span class="ex-corr neu">ρ = −0.12 zu Apple</span>
            <span class="ex-result">bleibt stabil oder steigt — echter Puffer</span>
          </div>
          <div class="ex-row good">
            <span class="ex-label">Anleihen-ETF</span>
            <span class="ex-corr neg">ρ = −0.28 zu Apple</span>
            <span class="ex-result">steigt oft in Krisen — starke Absicherung</span>
          </div>
        </div>
        <p class="note">
          Portfolioeffekt: Zwei Positionen mit ρ = −0.3 haben zusammen eine
          <strong>niedrigere Gesamtvolatilität</strong> als jede für sich — das ist der
          mathematische Kern der Diversifikation.
        </p>
      </section>

      <section>
        <h3>Zeitraum wählen</h3>
        <div class="period-table">
          <div class="pt-row"><span class="pt-period">1 Jahr</span><span class="pt-desc">Aktuelle Marktkonstellation — kann durch Sonderereignisse verzerrt sein</span></div>
          <div class="pt-row"><span class="pt-period">3 Jahre</span><span class="pt-desc">Empfohlen — enthält typischerweise mindestens eine volatile Phase</span></div>
          <div class="pt-row"><span class="pt-period">5–10 Jahre</span><span class="pt-desc">Strukturelle Langzeitkorrelationen — robuster, aber ignoriert aktuelle Regime-Wechsel</span></div>
        </div>
        <p class="note warn">
          Korrelationen sind nicht stabil. In Liquiditätskrisen steigen sie oft plötzlich
          an — auch zwischen sonst unabhängigen Werten ("Correlation goes to 1 in a crash").
          Das 3J-Fenster enthält den Covid-Schock und gibt daher realistischere Werte für Stresssituationen.
        </p>
      </section>

    </div>
  {/snippet}
</HelpModal>

<style>
  .root {
    display: flex;
    height: 100%;
    min-height: 0;
    gap: 0.75rem;
    overflow: hidden;
  }

  /* Sidebar */
  .sidebar {
    width: 176px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    background: var(--bg-base);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.5rem 0.6rem;
    overflow-y: auto;
    font-size: 0.8rem;
    gap: 0.35rem;
  }
  .sidebar-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.1rem;
  }
  .sidebar-title {
    font-size: 0.72rem;
    color: var(--text-muted);
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .all-btn {
    background: none;
    border: 1px solid var(--border);
    border-radius: 4px;
    color: var(--text-subtle);
    font-size: 0.68rem;
    padding: 0.1rem 0.4rem;
    cursor: pointer;
  }
  .all-btn:hover { background: var(--bg-hover); color: var(--text-bright); }

  .groups { display: flex; flex-direction: column; gap: 0.5rem; }
  .group  { display: flex; flex-direction: column; gap: 0.1rem; }

  .group-header {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    cursor: pointer;
    padding: 0.15rem 0;
  }
  .group-name {
    color: var(--text-head);
    font-weight: 600;
    font-size: 0.78rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 120px;
  }

  .stock-row {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    cursor: pointer;
    padding: 0.08rem 0 0.08rem 1rem;
  }
  .stock-ticker { color: var(--text); font-size: 0.74rem; font-weight: 500; }
  .stock-name {
    color: var(--text-dim);
    font-size: 0.66rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 60px;
  }

  input[type="checkbox"] { accent-color: #1d4ed8; cursor: pointer; flex-shrink: 0; }

  .sel-count {
    margin-top: auto;
    padding-top: 0.4rem;
    border-top: 1px solid var(--border);
    color: var(--text-faint);
    font-size: 0.68rem;
  }

  /* Hauptbereich */
  .main {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    overflow: hidden;
  }

  .controls {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
    flex-shrink: 0;
  }
  .period-row {
    display: flex;
    align-items: center;
    gap: 0.2rem;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 0.15rem;
  }
  .ctrl-lbl {
    color: var(--text-dim);
    font-size: 0.73rem;
    padding: 0 0.4rem;
    white-space: nowrap;
  }
  .period-btn {
    background: none;
    border: none;
    color: var(--text-sec);
    padding: 0.28rem 0.6rem;
    border-radius: 4px;
    font-size: 0.82rem;
    cursor: pointer;
  }
  .period-btn:hover:not(.active) { background: var(--bg-hover); color: var(--text-bright); }
  .period-btn.active { background: #1d4ed8; color: #fff; }

  .run-btn {
    background: #1d4ed8;
    border: none;
    border-radius: 6px;
    color: #fff;
    padding: 0.32rem 1rem;
    font-size: 0.85rem;
    font-weight: 600;
    cursor: pointer;
  }
  .run-btn:hover:not(:disabled) { background: #2563eb; }
  .run-btn:disabled { opacity: 0.4; cursor: default; }

  .error-box {
    background: var(--danger-subtle);
    border: 1px solid #7f1d1d;
    border-radius: 6px;
    color: #f87171;
    padding: 0.45rem 0.75rem;
    font-size: 0.82rem;
    flex-shrink: 0;
  }

  .heatmap-wrap { overflow: auto; flex: 1; min-height: 0; }
  .heatmap { display: block; }

  .ax-lbl { fill: var(--text-subtle); font-size: 11px; font-family: monospace; }

  /* Footer */
  .footer {
    display: flex;
    align-items: center;
    gap: 1rem;
    flex-shrink: 0;
    flex-wrap: wrap;
  }
  .legend {
    display: flex;
    align-items: center;
    gap: 0.3rem;
  }
  .leg-val       { font-size: 0.7rem; color: var(--text-muted); min-width: 16px; }
  .leg-val.neg   { color: #4ade80; }
  .leg-val.pos   { color: #f87171; }
  .leg-val.zero  { color: var(--text-subtle); }
  .leg-bar {
    width: 56px;
    height: 9px;
    border-radius: 3px;
  }
  .neg-bar { background: linear-gradient(to right, #16a34a, #252930); }
  .pos-bar { background: linear-gradient(to right, #252930, #dc2626); }
  .stats-txt { color: var(--text-faint); font-size: 0.7rem; }

  .help-btn {
    background: none;
    border: 1px solid var(--border);
    border-radius: 50%;
    color: var(--text-muted);
    width: 1.7rem;
    height: 1.7rem;
    font-size: 0.85rem;
    font-weight: 700;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    margin-left: auto;
  }
  .help-btn:hover { background: var(--bg-hover); color: var(--text-head); border-color: var(--border-strong); }

  .hint {
    color: var(--text-faint);
    font-size: 0.85rem;
    text-align: center;
    margin-top: 3rem;
  }

  /* Help-Modal Inhalt */
  :global(.help) {
    display: flex;
    flex-direction: column;
    gap: 1.5rem;
    color: var(--text);
    font-size: 0.84rem;
    line-height: 1.6;
  }
  :global(.help section) { display: flex; flex-direction: column; gap: 0.6rem; }
  :global(.help h3) { margin: 0; font-size: 0.88rem; color: var(--text-head); font-weight: 600; }
  :global(.help p) { margin: 0; }
  :global(.help em) { color: #fbbf24; font-style: normal; }
  :global(.help strong) { color: var(--text-head); }

  :global(.help table) { width: 100%; border-collapse: collapse; font-size: 0.8rem; }
  :global(.help th) { text-align: left; padding: 0.3rem 0.5rem; color: var(--text-muted); font-weight: 600; border-bottom: 1px solid var(--border); }
  :global(.help td) { padding: 0.3rem 0.5rem; border-bottom: 1px solid #161a22; }
  :global(.help td.pos) { color: #f87171; font-weight: 700; font-family: monospace; }
  :global(.help td.neg) { color: #4ade80; font-weight: 700; font-family: monospace; }
  :global(.help td.neu) { color: #94a3b8; font-weight: 700; font-family: monospace; }

  :global(.help .example) { display: flex; flex-direction: column; gap: 0.35rem; }
  :global(.help .ex-row) {
    display: grid;
    grid-template-columns: 90px 120px 1fr;
    gap: 0.5rem;
    align-items: center;
    padding: 0.35rem 0.6rem;
    border-radius: 5px;
    font-size: 0.78rem;
  }
  :global(.help .ex-row.bad)  { background: var(--danger-subtle); border-left: 3px solid #7f1d1d; }
  :global(.help .ex-row.ok)   { background: #151c10; border-left: 3px solid #3d6b1a; }
  :global(.help .ex-row.good) { background: var(--info-subtle); border-left: 3px solid #1d4ed8; }
  :global(.help .ex-label)  { color: var(--text-head); font-weight: 600; }
  :global(.help .ex-corr)   { font-family: monospace; font-weight: 700; }
  :global(.help .ex-corr.pos) { color: #f87171; }
  :global(.help .ex-corr.neg) { color: #4ade80; }
  :global(.help .ex-corr.neu) { color: #94a3b8; }
  :global(.help .ex-result) { color: var(--text-sec); }

  :global(.help .note) { background: var(--bg-base); border: 1px solid var(--border); border-radius: 5px; padding: 0.5rem 0.7rem; font-size: 0.78rem; color: var(--text-subtle); }
  :global(.help .note.warn) { border-color: #7c4a12; background: var(--warn-subtle); color: #9a7040; }

  :global(.help .period-table) { display: flex; flex-direction: column; gap: 0.3rem; }
  :global(.help .pt-row) { display: grid; grid-template-columns: 70px 1fr; gap: 0.75rem; font-size: 0.8rem; }
  :global(.help .pt-period) { color: #1d4ed8; font-weight: 600; white-space: nowrap; }
  :global(.help .pt-desc) { color: var(--text-sec); }

  /* Tooltip */
  .tt {
    position: fixed;
    z-index: 9999;
    background: #1a1e25;
    border: 1px solid var(--border-mid);
    border-radius: 6px;
    color: var(--text-head);
    font-size: 0.8rem;
    padding: 0.38rem 0.7rem;
    pointer-events: none;
    white-space: nowrap;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.55);
  }
</style>
