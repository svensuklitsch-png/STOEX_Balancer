<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import uPlot from "uplot";
  import "uplot/dist/uPlot.min.css";
  import { createZoom } from "./lib/chartZoom.svelte";

  interface Props {
    dates: string[];
    values: number[];
    label?: string;
  }
  let { dates, values, label = "Portfolio (EUR)" }: Props = $props();

  let containerEl: HTMLDivElement;
  let chartHostEl: HTMLDivElement;
  let plot: uPlot | null = null;
  let resizeObs: ResizeObserver | null = null;
  const zoom = createZoom();

  function buildData(): [number[], number[]] {
    const x = dates.map((d) => new Date(d + "T00:00:00Z").getTime() / 1000);
    return [x, values];
  }

  function makeOptions(width: number): uPlot.Options {
    return {
      width,
      height: 280,
      class: "dark",
      cursor: { drag: { x: true, y: false, uni: 50 } },
      hooks: { setScale: [(u, key) => zoom.syncFromUplot(u, key)] },
      scales: { x: { time: true }, y: { auto: true } },
      series: [
        { label: "Datum" },
        {
          label,
          stroke: "#66d9a8",
          width: 1.5,
          fill: "rgba(102, 217, 168, 0.08)",
          points: { show: false },
          value: (_u, v) =>
            v == null
              ? "—"
              : new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(v),
        },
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
    plot = new uPlot(makeOptions(chartHostEl.clientWidth || 600), data, chartHostEl);
    zoom.bind(plot, data[0][0] ?? 0, data[0][data[0].length - 1] ?? 0);
  }

  $effect(() => {
    if (chartHostEl) {
      void dates; void values;
      render();
    }
  });

  onMount(() => {
    render();
    resizeObs = new ResizeObserver(() => {
      if (plot && chartHostEl) plot.setSize({ width: chartHostEl.clientWidth, height: 280 });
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
  aria-label="Equity-Kurve mit Zoom-Steuerung"
>
  <div class="toolbar">
    <button title="Voller Bereich (0 / Home)" onclick={() => zoom.reset()} aria-label="Max Zoom">⤢</button>
    <button title="Hineinzoomen (+)" onclick={() => zoom.zoom(0.7)} aria-label="Zoom in">+</button>
    <button title="Herauszoomen (-)" onclick={() => zoom.zoom(1 / 0.7)} aria-label="Zoom out">−</button>
    <button title="Pan links (←)" onclick={() => zoom.pan(-1)} aria-label="Pan links">◀</button>
    <button title="Pan rechts (→)" onclick={() => zoom.pan(1)} aria-label="Pan rechts">▶</button>
    <span class="range">{zoom.rangeLabel()}</span>
    <span class="hint">←/→ pan, +/− zoom, 0 reset</span>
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
  .hint { color: var(--text-subtle); font-size: 0.72rem; margin-left: auto; }
  .chart-host { width: 100%; min-height: 280px; }
  :global(.uplot, .uplot *) { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  :global(.uplot .u-legend) { color: var(--text); font-size: 0.8rem; }
  :global(.uplot .u-legend .u-marker) { border-color: #66d9a8; }
</style>
