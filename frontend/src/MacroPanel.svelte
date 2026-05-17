<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import type { MacroIndicator } from "./types";
  import { themeState } from "./lib/theme.svelte";

  // ── Farblogik ──────────────────────────────────────────────────────────────

  /**
   * Gibt eine Signalfarbe zurück basierend auf direction + thresholds.
   * thresholds[0] = "gut bis hier", thresholds[1] = "warn bis hier", darüber = schlecht.
   * Für higher_better umgekehrt.
   */
  function valueColor(ind: MacroIndicator): string {
    const { value, direction, thresholds } = ind;
    if (value === null || !thresholds.length) return "var(--text)";
    const [t1, t2] = thresholds;
    const GREEN = "#4ade80";
    const YELLOW = "#fbbf24";
    const RED = "#f87171";
    const NEUTRAL = "var(--text)";

    if (direction === "lower_better") {
      if (value <= t1) return GREEN;
      if (value <= t2) return YELLOW;
      return RED;
    }
    if (direction === "higher_better") {
      if (value >= t2) return GREEN;
      if (value >= t1) return YELLOW;
      return RED;
    }
    if (direction === "neutral_target") {
      // CPI: zu niedrig (<t1) leicht grau, t1-t2 grün, t2-t3 gelb, >t3 rot
      const [lo, hi_green, hi_warn] = thresholds;
      if (value < lo) return "var(--text-subtle)";
      if (value <= hi_green) return GREEN;
      if (value <= hi_warn) return YELLOW;
      return RED;
    }
    return NEUTRAL;
  }

  function deltaColor(ind: MacroIndicator): string {
    const { delta, direction } = ind;
    if (delta === null) return "var(--text-muted)";
    const up = delta > 0;
    if (direction === "lower_better") return up ? "#f87171" : "#4ade80";
    if (direction === "higher_better") return up ? "#4ade80" : "#f87171";
    return "var(--text-muted)";
  }

  // ── Formatierung ───────────────────────────────────────────────────────────

  function fmtVal(ind: MacroIndicator): string {
    if (ind.value === null) return "—";
    const digits = Math.abs(ind.value) < 10 ? 2 : 1;
    return ind.value.toLocaleString("de-DE", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }) + (ind.unit ? " " + ind.unit : "");
  }

  function fmtDelta(ind: MacroIndicator): string {
    if (ind.delta === null) return "";
    const sign = ind.delta > 0 ? "+" : "";
    const digits = Math.abs(ind.delta) < 1 ? 2 : 1;
    return sign + ind.delta.toLocaleString("de-DE", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
  }

  function fmtDate(iso: string | null): string {
    if (!iso) return "";
    const d = new Date(iso);
    return d.toLocaleDateString("de-DE", { month: "short", year: "2-digit" });
  }

  // ── Mini-Sparkline SVG ─────────────────────────────────────────────────────

  function sparklinePath(values: number[], w: number, h: number): string {
    if (values.length < 2) return "";
    const min = Math.min(...values);
    const max = Math.max(...values);
    const range = max - min || 0.001;
    const pts = values.map((v, i) => {
      const x = (i / (values.length - 1)) * w;
      const y = h - ((v - min) / range) * (h - 2) - 1;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    return "M " + pts.join(" L ");
  }

  // ── Tooltip ───────────────────────────────────────────────────────────────

  const TOOLTIPS: Record<string, string> = {
    misery:      "Misery Index = Arbeitslosenquote + CPI-Inflation (YoY).\nHohe Werte zeigen wirtschaftliche Not. Historischer US-Durchschnitt ~9–10 %.\nThresholds: grün < 5, gelb 5–8, rot > 8.",
    cpi:         "US Consumer Price Index — Jahresveränderung der Verbraucherpreise.\nFed-Ziel: ~2 %. Grün: 1,5–2,5 %, Gelb: 2,5–4 %, Rot: > 4 %.\nQuelle: FRED CPIAUCSL (monatlich).",
    fsi:         "St. Louis Financial Stress Index — aggregierter Stressindikator aus 18 Marktgrößen (Zinsdifferenzen, Volatilität, Spreads).\n< 0 = normale Bedingungen, > 0 = erhöhter Stress, > 1 = Krisenzone.\nQuelle: FRED STLFSI4 (wöchentlich).",
    yield_curve: "US Treasury Spread 10 Jahre minus 2 Jahre.\nInversion (< 0) gilt als zuverlässigstes Rezessions-Frühwarnsignal.\nQuelle: FRED T10Y2Y (täglich).",
    hy_spread:   "High Yield Option-Adjusted Spread — Risikoaufschlag von US-Hochzinsanleihen vs. Treasuries.\nHohe Spreads = Markt rechnet mit mehr Ausfällen = Risk-off.\nQuelle: FRED BAMLH0A0HYM2 (täglich).",
    umich:       "University of Michigan Consumer Sentiment Index — monatliche US-Konsumentenstimmung.\n> 80 positiv, 60–80 neutral, < 60 pessimistisch.\nQuelle: FRED UMCSENT.",
    dxy:         "US Dollar Index — Stärke des Dollar gegen einen Korb aus 6 Währungen (EUR, JPY, GBP, CAD, SEK, CHF).\nSteigender DXY = Flucht in Safe Haven oder starke US-Wirtschaft.\nQuelle: yfinance DX-Y.NYB (täglich).",
  };

  // ── Histogramm-Modal ───────────────────────────────────────────────────────

  let selectedInd = $state<MacroIndicator | null>(null);

  function openChart(ind: MacroIndicator) {
    selectedInd = ind;
  }
  function closeChart() {
    selectedInd = null;
  }

  function onBackdropKey(e: KeyboardEvent) {
    if (e.key === "Escape") closeChart();
  }

  // uPlot für History-Chart
  import uPlot from "uplot";
  import { onDestroy } from "svelte";
  let chartEl = $state<HTMLDivElement | null>(null);
  let uplot: uPlot | null = null;

  $effect(() => {
    if (!selectedInd || !chartEl) {
      if (uplot) { uplot.destroy(); uplot = null; }
      return;
    }
    const ind = selectedInd;
    const { dates, values } = ind.history;
    if (!dates.length) return;

    if (uplot) { uplot.destroy(); uplot = null; }

    const xs = dates.map((d) => new Date(d).getTime() / 1000);
    const ys = values;
    const lineColor = valueColor(ind);
    const isDark = !themeState.isLight;

    uplot = new uPlot(
      {
        width: chartEl.clientWidth || 560,
        height: 240,
        cursor: { show: true },
        scales: { x: { time: true }, y: {} },
        axes: [
          {
            stroke: isDark ? "#6b7280" : "#94a3b8",
            grid: { stroke: isDark ? "#1c2129" : "#e2e8f0", width: 1 },
            ticks: { stroke: isDark ? "#1c2129" : "#e2e8f0" },
          },
          {
            stroke: isDark ? "#6b7280" : "#94a3b8",
            grid: { stroke: isDark ? "#1c2129" : "#e2e8f0", width: 1 },
            ticks: { stroke: isDark ? "#1c2129" : "#e2e8f0" },
            size: 52,
            values: (_u: uPlot, vals: (number | null)[]) =>
              vals.map((v) => (v != null ? v.toFixed(1) + (ind.unit ? " " + ind.unit : "") : "")),
          },
        ],
        series: [
          {},
          {
            label: ind.name,
            stroke: lineColor,
            width: 1.5,
            fill: lineColor + "22",
          },
        ],
      },
      [xs, ys],
      chartEl,
    );
  });

  onDestroy(() => { if (uplot) { uplot.destroy(); uplot = null; } });

  const indicators = $derived(store.macroIndicators?.indicators ?? []);
</script>

<!-- ── Kachel-Liste ─────────────────────────────────────────────────────────── -->
<section class="macro-panel">
  <header class="mp-header">
    <h3 class="mp-title">Makro</h3>
    <button
      class="mp-refresh"
      onclick={() => store.loadMacroIndicators(true)}
      disabled={store.refreshingMacro}
      title="Makro-Daten neu laden (Cache wird umgangen)"
    >{store.refreshingMacro ? "⟳" : "↻"}</button>
  </header>

  {#if !store.macroIndicators}
    <p class="mp-loading">Lade Makrodaten…</p>
  {:else}
    {#each indicators as ind (ind.id)}
      {@const sparkVals = ind.sparkline.values}
      {@const W = 100}
      {@const H = 28}
      <button
        class="mc"
        class:stale={ind.stale}
        onclick={() => openChart(ind)}
        title={TOOLTIPS[ind.id] ?? ind.name}
        aria-label="{ind.name} — Detail-Chart öffnen"
      >
        <div class="mc-top">
          <span class="mc-name">{ind.name}</span>
          <span class="mc-date">{fmtDate(ind.as_of)}</span>
        </div>
        <div class="mc-row">
          <span class="mc-val" style:color={valueColor(ind)}>{fmtVal(ind)}</span>
          {#if ind.delta !== null}
            <span class="mc-delta" style:color={deltaColor(ind)}>
              {ind.delta > 0 ? "▲" : ind.delta < 0 ? "▼" : "●"} {fmtDelta(ind)}
            </span>
          {/if}
        </div>
        {#if sparkVals.length >= 2}
          <svg class="mc-spark" viewBox="0 0 {W} {H}" preserveAspectRatio="none" aria-hidden="true">
            <path
              d={sparklinePath(sparkVals, W, H)}
              fill="none"
              stroke={valueColor(ind)}
              stroke-width="1.5"
              stroke-linejoin="round"
              stroke-linecap="round"
            />
          </svg>
        {/if}
        {#if ind.stale}
          <div class="mc-stale">Quelle nicht erreichbar</div>
        {/if}
      </button>
    {/each}
  {/if}
</section>

<!-- ── History-Modal ────────────────────────────────────────────────────────── -->
{#if selectedInd}
  {@const ind = selectedInd}
  <div
    class="backdrop"
    onclick={closeChart}
    onkeydown={onBackdropKey}
    role="dialog"
    aria-modal="true"
    aria-label="{ind.name} — Verlauf"
    tabindex="-1"
  >
    <div class="chart-modal" onclick={(e) => e.stopPropagation()}>
      <div class="cm-header">
        <div class="cm-title-block">
          <span class="cm-title">{ind.name}</span>
          <span class="cm-subtitle">
            Aktuell: <strong style:color={valueColor(ind)}>{fmtVal(ind)}</strong>
            {#if ind.delta !== null}
              &nbsp;<span style:color={deltaColor(ind)}>
                {ind.delta > 0 ? "▲" : "▼"} {fmtDelta(ind)}
              </span>
            {/if}
            &nbsp;·&nbsp;Stand: {fmtDate(ind.as_of)}
          </span>
        </div>
        <button class="cm-close" onclick={closeChart} aria-label="Schließen">✕</button>
      </div>
      <p class="cm-desc">{TOOLTIPS[ind.id] ?? ""}</p>
      {#if ind.history.dates.length}
        <div class="cm-chart" bind:this={chartEl}></div>
      {:else}
        <p class="cm-nodata">Keine Verlaufsdaten verfügbar.</p>
      {/if}
    </div>
  </div>
{/if}

<style>
  /* ── Panel ── */
  .macro-panel {
    border-top: 1px solid var(--border);
    padding-top: 0.75rem;
    margin-top: 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
  }

  .mp-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.25rem;
  }

  .mp-title {
    margin: 0;
    font-size: 0.7rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--text-muted);
  }

  .mp-refresh {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 0.85rem;
    padding: 0;
    line-height: 1;
  }
  .mp-refresh:hover { color: var(--text); }

  .mp-loading {
    color: var(--text-muted);
    font-size: 0.75rem;
    text-align: center;
    margin: 0.5rem 0;
  }

  /* ── Kachel ── */
  .mc {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 0.45rem 0.6rem 0.3rem;
    cursor: pointer;
    text-align: left;
    width: 100%;
    transition: border-color 0.15s, background 0.15s;
  }
  .mc:hover {
    border-color: var(--border-strong);
    background: var(--bg-hover);
  }
  .mc.stale { opacity: 0.65; }

  .mc-top {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
  }
  .mc-name {
    font-size: 0.68rem;
    font-weight: 600;
    color: var(--text-subtle);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .mc-date {
    font-size: 0.6rem;
    color: var(--text-muted);
  }

  .mc-row {
    display: flex;
    align-items: baseline;
    gap: 0.4rem;
  }
  .mc-val {
    font-size: 0.95rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
  }
  .mc-delta {
    font-size: 0.65rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .mc-spark {
    width: 100%;
    height: 28px;
    display: block;
    margin-top: 0.1rem;
    overflow: visible;
  }

  .mc-stale {
    font-size: 0.6rem;
    color: #fbbf24;
    margin-top: 0.1rem;
  }

  /* ── Modal ── */
  .backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.55);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 200;
  }

  .chart-modal {
    background: var(--bg-card);
    border: 1px solid var(--border-strong);
    border-radius: 10px;
    width: min(640px, 95vw);
    padding: 1.25rem 1.5rem 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .cm-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
  }

  .cm-title-block {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }

  .cm-title {
    font-size: 1rem;
    font-weight: 700;
    color: var(--text-head);
  }

  .cm-subtitle {
    font-size: 0.78rem;
    color: var(--text-sec);
  }

  .cm-close {
    background: none;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 1rem;
    padding: 0.1rem 0.3rem;
    line-height: 1;
    flex-shrink: 0;
  }
  .cm-close:hover { color: var(--text); }

  .cm-desc {
    font-size: 0.72rem;
    color: var(--text-muted);
    line-height: 1.5;
    white-space: pre-line;
    margin: 0;
    border-left: 2px solid var(--border-mid);
    padding-left: 0.6rem;
  }

  .cm-chart {
    width: 100%;
    min-height: 240px;
  }

  /* uPlot override */
  :global(.cm-chart .uplot) {
    width: 100% !important;
  }

  .cm-nodata {
    color: var(--text-muted);
    font-size: 0.8rem;
    text-align: center;
  }
</style>
