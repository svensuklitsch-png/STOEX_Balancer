import type uPlot from "uplot";

/**
 * State + Aktionen für uPlot-Zoom/Pan, gemeinsam für Historical- und Forecast-Chart.
 * Wird in der Komponente per `createZoom()` instanziiert.
 */
export function createZoom() {
  let plot: uPlot | null = null;
  let xMin = $state(0);
  let xMax = $state(0);
  let viewMin = $state<number | null>(null);
  let viewMax = $state<number | null>(null);

  function bind(p: uPlot, fullMin: number, fullMax: number) {
    plot = p;
    xMin = fullMin;
    xMax = fullMax;
    viewMin = null;
    viewMax = null;
  }

  function visible(): { min: number; max: number; span: number } {
    const min = viewMin ?? xMin;
    const max = viewMax ?? xMax;
    return { min, max, span: max - min };
  }

  function apply() {
    if (!plot) return;
    if (viewMin == null || viewMax == null) {
      plot.setScale("x", { min: xMin, max: xMax });
    } else {
      const min = Math.max(xMin, viewMin);
      const max = Math.min(xMax, viewMax);
      if (max - min < 86400) return;
      plot.setScale("x", { min, max });
      viewMin = min;
      viewMax = max;
    }
  }

  function zoom(factor: number) {
    const { min, max, span } = visible();
    const center = (min + max) / 2;
    const newSpan = Math.max(86400, Math.min(xMax - xMin, span * factor));
    let newMin = center - newSpan / 2;
    let newMax = center + newSpan / 2;
    if (newMin < xMin) {
      newMin = xMin;
      newMax = newMin + newSpan;
    }
    if (newMax > xMax) {
      newMax = xMax;
      newMin = newMax - newSpan;
    }
    viewMin = newMin;
    viewMax = newMax;
    apply();
  }

  function pan(direction: -1 | 1, ratio = 0.2) {
    const { min, max, span } = visible();
    const delta = span * ratio * direction;
    let newMin = min + delta;
    let newMax = max + delta;
    if (newMin < xMin) {
      newMin = xMin;
      newMax = newMin + span;
    }
    if (newMax > xMax) {
      newMax = xMax;
      newMin = newMax - span;
    }
    viewMin = newMin;
    viewMax = newMax;
    apply();
  }

  function reset() {
    viewMin = null;
    viewMax = null;
    apply();
  }

  function syncFromUplot(p: uPlot, key: string) {
    if (key !== "x") return;
    const scale = p.scales.x;
    if (scale.min != null && scale.max != null) {
      viewMin = scale.min;
      viewMax = scale.max;
    }
  }

  function onKey(e: KeyboardEvent, container: HTMLElement) {
    if (!container.contains(document.activeElement)) return;
    const tag = (document.activeElement as HTMLElement | null)?.tagName;
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    switch (e.key) {
      case "ArrowLeft": e.preventDefault(); pan(-1, e.shiftKey ? 0.5 : 0.2); break;
      case "ArrowRight": e.preventDefault(); pan(1, e.shiftKey ? 0.5 : 0.2); break;
      case "+": case "=": e.preventDefault(); zoom(0.7); break;
      case "-": e.preventDefault(); zoom(1 / 0.7); break;
      case "0": case "Home": e.preventDefault(); reset(); break;
    }
  }

  function rangeLabel(): string {
    const { min, max } = visible();
    if (min === 0 || max === 0) return "";
    const f = (s: number) =>
      new Date(s * 1000).toLocaleDateString("de-DE", { year: "numeric", month: "short", day: "numeric" });
    return `${f(min)} – ${f(max)}`;
  }

  return {
    bind,
    zoom,
    pan,
    reset,
    syncFromUplot,
    onKey,
    rangeLabel,
    get viewMin() {
      return viewMin;
    },
    get viewMax() {
      return viewMax;
    },
  };
}
