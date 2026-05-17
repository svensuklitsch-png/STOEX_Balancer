<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import uPlot from "uplot";
  import "uplot/dist/uPlot.min.css";
  import { createZoom } from "./lib/chartZoom.svelte";

  interface Props {
    dates: string[];
    bands: Record<string, number[]>;   // "5","25","50","75","95"
    sample_paths: number[][];
    /** Multi-Slot: pro Slot ein Pfad der Median-Werte (Overlay-Linien). */
    slot_median_paths?: number[][];
    slot_labels?: string[];
  }
  let { dates, bands, sample_paths, slot_median_paths = [], slot_labels = [] }: Props = $props();

  /** Farben für bis zu 4 Slot-Median-Linien (orange / rosa / blau / cyan). */
  const SLOT_COLORS = ["#fbbf24", "#f472b6", "#3b82f6", "#06b6d4"];

  let containerEl: HTMLDivElement;
  let chartHostEl: HTMLDivElement;
  let plot: uPlot | null = null;
  let resizeObs: ResizeObserver | null = null;
  const zoom = createZoom();

  const fmtEur = (v: number | null | undefined) =>
    v == null
      ? "—"
      : new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(v);

  function buildData(): number[][] {
    const xs = dates.map((d) => new Date(d + "T00:00:00Z").getTime() / 1000);
    // Reihenfolge der Datenspalten muss zu makeOptions().series passen:
    // [x, p5, p95, p25, p75, median, ...samples, ...slot_medians]
    const data: number[][] = [xs, bands["5"], bands["95"], bands["25"], bands["75"], bands["50"]];
    for (const path of sample_paths) data.push(path);
    for (const path of slot_median_paths) data.push(path);
    return data;
  }

  function makeOptions(width: number): uPlot.Options {
    const sampleSeries: uPlot.Series[] = sample_paths.map((_, i) => ({
      label: `Pfad ${i + 1}`,
      stroke: "rgba(102, 217, 168, 0.18)",
      width: 0.8,
      points: { show: false },
      value: (_u, v) => fmtEur(v),
      show: true,
    }));

    const slotSeries: uPlot.Series[] = slot_median_paths.map((_, i) => ({
      label: slot_labels[i] || `Slot ${i + 1}`,
      stroke: SLOT_COLORS[i % SLOT_COLORS.length],
      width: 1.3,
      dash: [4, 3],
      points: { show: false },
      value: (_u, v) => fmtEur(v),
      show: true,
    }));

    return {
      width,
      height: 320,
      class: "dark",
      cursor: { drag: { x: true, y: false, uni: 50 } },
      hooks: { setScale: [(u, key) => zoom.syncFromUplot(u, key)] },
      scales: { x: { time: true }, y: { auto: true } },
      series: [
        { label: "Datum" },
        // P5 (lower outer)
        { label: "P5", stroke: "transparent", points: { show: false }, value: (_u, v) => fmtEur(v) },
        // P95 (upper outer)
        { label: "P95", stroke: "transparent", points: { show: false }, value: (_u, v) => fmtEur(v) },
        // P25 (lower inner)
        { label: "P25", stroke: "transparent", points: { show: false }, value: (_u, v) => fmtEur(v) },
        // P75 (upper inner)
        { label: "P75", stroke: "transparent", points: { show: false }, value: (_u, v) => fmtEur(v) },
        // Pool-Median (dick, grün)
        {
          label: slot_median_paths.length > 0 ? "Pool-Median" : "Median",
          stroke: "#66d9a8",
          width: 2,
          points: { show: false },
          value: (_u, v) => fmtEur(v),
        },
        ...sampleSeries,
        ...slotSeries,
      ],
      bands: [
        // Reihenfolge: hi-Index, lo-Index. Außenband leichter, Innenband stärker
        { series: [2, 1], fill: "rgba(102, 217, 168, 0.08)" },
        { series: [4, 3], fill: "rgba(102, 217, 168, 0.20)" },
      ],
      axes: [
        { stroke: "#7a818a", grid: { stroke: "rgba(122, 129, 138, 0.15)" }, ticks: { stroke: "#2a2e36" } },
        {
          stroke: "#7a818a",
          grid: { stroke: "rgba(122, 129, 138, 0.15)" },
          ticks: { stroke: "#2a2e36" },
          values: (_u, vs) =>
            vs.map((v) => new Intl.NumberFormat("de-DE", { notation: "compact", maximumFractionDigits: 1 }).format(v)),
        },
      ],
    };
  }

  function render() {
    if (!chartHostEl) return;
    const data = buildData();
    if (plot) plot.destroy();
    plot = new uPlot(makeOptions(chartHostEl.clientWidth || 600), data as any, chartHostEl);
    const xs = data[0];
    zoom.bind(plot, xs[0] ?? 0, xs[xs.length - 1] ?? 0);
  }

  $effect(() => {
    if (chartHostEl) {
      void dates; void bands; void sample_paths; void slot_median_paths; void slot_labels;
      render();
    }
  });

  onMount(() => {
    render();
    resizeObs = new ResizeObserver(() => {
      if (plot && chartHostEl) plot.setSize({ width: chartHostEl.clientWidth, height: 320 });
    });
    resizeObs.observe(chartHostEl);
  });

  onDestroy(() => {
    resizeObs?.disconnect();
    plot?.destroy();
  });
</script>

<div
  class="chart-container"
  bind:this={containerEl}
  tabindex="0"
  onkeydown={(e) => zoom.onKey(e, containerEl)}
  role="figure"
  aria-label="Monte-Carlo-Bänder mit Zoom-Steuerung"
>
  <div class="toolbar">
    <button title="Voller Bereich" onclick={() => zoom.reset()} aria-label="Max Zoom">⤢</button>
    <button title="Hineinzoomen (+)" onclick={() => zoom.zoom(0.7)} aria-label="Zoom in">+</button>
    <button title="Herauszoomen (-)" onclick={() => zoom.zoom(1 / 0.7)} aria-label="Zoom out">−</button>
    <button title="Pan links (←)" onclick={() => zoom.pan(-1)} aria-label="Pan links">◀</button>
    <button title="Pan rechts (→)" onclick={() => zoom.pan(1)} aria-label="Pan rechts">▶</button>
    <span class="range">{zoom.rangeLabel()}</span>
    <span class="legend">
      <span class="sw band-outer" title="Äußeres Band: P5–P95 — 90 % aller Pfade verlaufen in diesem Bereich."></span>
      <span title="Äußeres Band: P5–P95 — 90 % aller Pfade verlaufen in diesem Bereich.">P5–P95</span> ·
      <span class="sw band-inner" title="Inneres Band: P25–P75 — 50 % aller Pfade verlaufen in diesem Bereich (Interquartilsbereich)."></span>
      <span title="Inneres Band: P25–P75 — 50 % aller Pfade (Interquartilsbereich).">P25–P75</span> ·
      <span class="sw median" title="Median-Pfad: 50 % der Simulationen enden über, 50 % unter diesem Wert."></span>
      <span title="Median-Pfad: 50 % der Simulationen enden über, 50 % unter diesem Wert.">Median</span>
    </span>
  </div>
  <div class="chart-host" bind:this={chartHostEl}></div>
</div>

<style>
  .chart-container { width: 100%; display: flex; flex-direction: column; gap: 0.4rem; outline: none; }
  .chart-container:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; border-radius: 4px; }
  .toolbar { display: flex; align-items: center; gap: 0.3rem; flex-wrap: wrap; }
  .toolbar button {
    background: var(--bg-input); color: var(--text); border: 1px solid var(--border); border-radius: 4px;
    padding: 0.25rem 0.55rem; font-size: 0.85rem; cursor: pointer;
    font-family: ui-monospace, "SF Mono", Consolas, monospace; line-height: 1;
  }
  .toolbar button:hover { background: var(--bg-hover); color: var(--text-bright); border-color: #3b82f6; }
  .range { color: var(--text); font-size: 0.8rem; font-variant-numeric: tabular-nums; margin-left: 0.5rem; }
  .legend { color: var(--text-subtle); font-size: 0.75rem; margin-left: auto; display: flex; align-items: center; gap: 0.25rem; }
  .sw { display: inline-block; width: 0.9rem; height: 0.45rem; vertical-align: middle; margin: 0 0.15rem; border-radius: 2px; }
  .sw.band-outer { background: rgba(102, 217, 168, 0.25); }
  .sw.band-inner { background: rgba(102, 217, 168, 0.5); }
  .sw.median { background: #66d9a8; height: 2px; }
  .chart-host { width: 100%; min-height: 320px; }
  :global(.uplot, .uplot *) { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  :global(.uplot .u-legend) { color: var(--text); font-size: 0.8rem; }
</style>
