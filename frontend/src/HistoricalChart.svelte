<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import uPlot from "uplot";
  import "uplot/dist/uPlot.min.css";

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

  // Vollständige X-Range in Unix-Sekunden (für Zoom/Pan-Limits)
  let xs: number[] = $state([]);
  let xMinFull = $state(0);
  let xMaxFull = $state(0);

  // Sichtbarer Bereich (uPlot-Skalen-Min/Max). null = auto = volle Range.
  let viewMin = $state<number | null>(null);
  let viewMax = $state<number | null>(null);

  function buildData(): [number[], number[]] {
    const x = dates.map((d) => new Date(d + "T00:00:00Z").getTime() / 1000);
    return [x, values];
  }

  function makeOptions(width: number): uPlot.Options {
    return {
      width,
      height: 280,
      class: "dark",
      cursor: {
        drag: { x: true, y: false, uni: 50 },
      },
      hooks: {
        // Wenn der User per Drag-Select zoomt, sync mit unserem State
        setScale: [
          (u, key) => {
            if (key !== "x") return;
            const scale = u.scales.x;
            if (scale.min != null && scale.max != null) {
              viewMin = scale.min;
              viewMax = scale.max;
            }
          },
        ],
      },
      scales: {
        x: { time: true },
        y: { auto: true },
      },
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
              : new Intl.NumberFormat("de-DE", {
                  style: "currency",
                  currency: "EUR",
                  maximumFractionDigits: 0,
                }).format(v),
        },
      ],
      axes: [
        {
          stroke: "#7a818a",
          grid: { stroke: "rgba(122, 129, 138, 0.15)" },
          ticks: { stroke: "#2a2e36" },
        },
        {
          stroke: "#7a818a",
          grid: { stroke: "rgba(122, 129, 138, 0.15)" },
          ticks: { stroke: "#2a2e36" },
          values: (_u, vs) =>
            vs.map((v) =>
              new Intl.NumberFormat("de-DE", {
                notation: "compact",
                maximumFractionDigits: 1,
              }).format(v),
            ),
        },
      ],
    };
  }

  function render() {
    if (!chartHostEl) return;
    const data = buildData();
    xs = data[0];
    xMinFull = xs[0] ?? 0;
    xMaxFull = xs[xs.length - 1] ?? 0;
    if (plot) plot.destroy();
    plot = new uPlot(makeOptions(chartHostEl.clientWidth || 600), data, chartHostEl);
    // Bei neuem Datensatz: voller Range
    viewMin = null;
    viewMax = null;
  }

  function applyView() {
    if (!plot) return;
    if (viewMin == null || viewMax == null) {
      plot.setScale("x", { min: xMinFull, max: xMaxFull });
    } else {
      // Clamp ans Original-Range
      const min = Math.max(xMinFull, viewMin);
      const max = Math.min(xMaxFull, viewMax);
      if (max - min < 86400) return; // Mindestens 1 Tag Spanne
      plot.setScale("x", { min, max });
      viewMin = min;
      viewMax = max;
    }
  }

  function visibleRange(): { min: number; max: number; span: number } {
    const min = viewMin ?? xMinFull;
    const max = viewMax ?? xMaxFull;
    return { min, max, span: max - min };
  }

  function zoom(factor: number) {
    const { min, max, span } = visibleRange();
    const center = (min + max) / 2;
    const newSpan = Math.max(86400, Math.min(xMaxFull - xMinFull, span * factor));
    let newMin = center - newSpan / 2;
    let newMax = center + newSpan / 2;
    // Innerhalb der Gesamtgrenzen halten
    if (newMin < xMinFull) {
      newMin = xMinFull;
      newMax = newMin + newSpan;
    }
    if (newMax > xMaxFull) {
      newMax = xMaxFull;
      newMin = newMax - newSpan;
    }
    viewMin = newMin;
    viewMax = newMax;
    applyView();
  }

  function pan(direction: -1 | 1, ratio = 0.2) {
    const { min, max, span } = visibleRange();
    const delta = span * ratio * direction;
    let newMin = min + delta;
    let newMax = max + delta;
    if (newMin < xMinFull) {
      newMin = xMinFull;
      newMax = newMin + span;
    }
    if (newMax > xMaxFull) {
      newMax = xMaxFull;
      newMin = newMax - span;
    }
    viewMin = newMin;
    viewMax = newMax;
    applyView();
  }

  function resetZoom() {
    viewMin = null;
    viewMax = null;
    applyView();
  }

  function onKeyDown(e: KeyboardEvent) {
    // Nur reagieren, wenn unser Container den Fokus hat
    if (!containerEl.contains(document.activeElement)) return;
    const tag = (document.activeElement as HTMLElement | null)?.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    switch (e.key) {
      case "ArrowLeft":
        e.preventDefault(); pan(-1, e.shiftKey ? 0.5 : 0.2); break;
      case "ArrowRight":
        e.preventDefault(); pan(1, e.shiftKey ? 0.5 : 0.2); break;
      case "+":
      case "=":
        e.preventDefault(); zoom(0.7); break;
      case "-":
        e.preventDefault(); zoom(1 / 0.7); break;
      case "0":
      case "Home":
        e.preventDefault(); resetZoom(); break;
    }
  }

  $effect(() => {
    if (chartHostEl) {
      void dates;
      void values;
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

  function fmtRange(): string {
    const { min, max } = visibleRange();
    if (min === 0 || max === 0) return "";
    const f = (s: number) =>
      new Date(s * 1000).toLocaleDateString("de-DE", { year: "numeric", month: "short", day: "numeric" });
    return `${f(min)} – ${f(max)}`;
  }
</script>

<div
  class="chart-container"
  bind:this={containerEl}
  tabindex="0"
  onkeydown={onKeyDown}
  role="figure"
  aria-label="Equity-Kurve mit Zoom-Steuerung"
>
  <div class="toolbar">
    <button title="Voller Bereich (0 / Home)" onclick={resetZoom} aria-label="Max Zoom">⤢</button>
    <button title="Hineinzoomen (+)" onclick={() => zoom(0.7)} aria-label="Zoom in">+</button>
    <button title="Herauszoomen (-)" onclick={() => zoom(1 / 0.7)} aria-label="Zoom out">−</button>
    <button title="Pan links (←)" onclick={() => pan(-1)} aria-label="Pan links">◀</button>
    <button title="Pan rechts (→)" onclick={() => pan(1)} aria-label="Pan rechts">▶</button>
    <span class="range">{fmtRange()}</span>
    <span class="hint">Tastatur: ←/→ pan, +/− zoom, 0 reset</span>
  </div>
  <div class="chart-host" bind:this={chartHostEl}></div>
</div>

<style>
  .chart-container {
    width: 100%;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    outline: none;
  }
  .chart-container:focus-visible {
    outline: 2px solid #3b82f6;
    outline-offset: 2px;
    border-radius: 4px;
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: 0.3rem;
    flex-wrap: wrap;
  }
  .toolbar button {
    background: #11141a;
    color: #a8b0bb;
    border: 1px solid #2a2e36;
    border-radius: 4px;
    padding: 0.25rem 0.55rem;
    font-size: 0.85rem;
    cursor: pointer;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    line-height: 1;
  }
  .toolbar button:hover {
    background: #1c2129;
    color: #e6e6e6;
    border-color: #3b82f6;
  }
  .range {
    color: #a8b0bb;
    font-size: 0.8rem;
    font-variant-numeric: tabular-nums;
    margin-left: 0.5rem;
  }
  .hint {
    color: #6b7280;
    font-size: 0.72rem;
    margin-left: auto;
  }
  .chart-host {
    width: 100%;
    min-height: 280px;
  }
  :global(.uplot, .uplot *) {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  :global(.uplot .u-legend) {
    color: #a8b0bb;
    font-size: 0.8rem;
  }
  :global(.uplot .u-legend .u-marker) {
    border-color: #66d9a8;
  }
</style>
