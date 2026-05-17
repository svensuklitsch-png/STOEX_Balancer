<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import type { IndexEntry, IndexKey } from "./types";
  import MacroPanel from "./MacroPanel.svelte";

  /** F&G-Zonen: [bis, label, farbe]. Klassiker CNN-Skala. */
  const FNG_ZONES: [number, string, string][] = [
    [25, "Extreme Fear", "#dc2626"],
    [45, "Fear", "#f97316"],
    [55, "Neutral", "#fbbf24"],
    [75, "Greed", "#84cc16"],
    [100, "Extreme Greed", "#16a34a"],
  ];

  /** Beschreibungstexte für die Tooltips. */
  const FNG_TIP =
    "CNN Fear & Greed Index — Stimmungsbarometer für den US-Aktienmarkt.\n" +
    "Aggregiert aus 7 Komponenten (Momentum, Strength, Breadth, Put/Call Ratio, " +
    "Junk Bond Demand, Market Volatility, Safe Haven Demand).\n\n" +
    "0–25 Extreme Fear • 25–45 Fear • 45–55 Neutral • 55–75 Greed • 75–100 Extreme Greed.\n" +
    "Niedrig = Investoren ängstlich, oft Kaufgelegenheit (contrarian).\n" +
    "Hoch = Investoren übermütig, oft Vorsicht angebracht.";

  const CRYPTO_FNG_TIP =
    "Crypto Fear & Greed Index (alternative.me) — Stimmungsindikator für den\n" +
    "Krypto-Markt (überwiegend Bitcoin-getrieben). Skala wie CNN: 0 = extreme " +
    "Angst, 100 = extreme Gier.\n\n" +
    "Komponenten: Volatilität, Volumen, Social-Media-Sentiment, Dominanz, Trends.";

  const VIX_TIP =
    "VIX — CBOE Volatility Index, oft 'Angst-Index' genannt.\n" +
    "Misst die vom Markt erwartete Volatilität des S&P 500 über die nächsten 30 Tage,\n" +
    "abgeleitet aus Optionspreisen.\n\n" +
    "< 15  ruhig (niedrige erwartete Schwankung)\n" +
    "15–20 normal\n" +
    "20–30 erhöhte Nervosität\n" +
    "> 30  Panik / Krise (z.B. COVID-Crash 2020 spitzte auf ~85)";

  const INDIZES_TIP: Record<IndexKey, string> = {
    dax: "DAX 40 — Deutschlands Leitindex, 40 größte börsennotierte Unternehmen.",
    atx: "ATX — Austrian Traded Index, Wien, 20 wichtigste österreichische Titel.",
    ftse: "FTSE 100 — UK-Leitindex, 100 größte an der London Stock Exchange notierte Unternehmen.",
    sp500: "S&P 500 — 500 größte US-Unternehmen, breitester US-Markt-Indikator.",
    ndx: "Nasdaq 100 — 100 größte Nicht-Finanz-Titel an der Nasdaq, tech-lastig.",
    nikkei: "Nikkei 225 — Japans Leitindex, 225 wichtigste Titel an der Tokyo Stock Exchange.",
    hsi: "Hang Seng — Hongkongs Leitindex, repräsentiert oft die Stimmung in China/Asien.",
  };

  function zoneOf(v: number | null | undefined): [string, string] {
    if (v === null || v === undefined || !isFinite(v)) return ["—", "#7a818a"];
    for (const [upper, label, color] of FNG_ZONES) {
      if (v <= upper) return [label, color];
    }
    return [FNG_ZONES[FNG_ZONES.length - 1][1], FNG_ZONES[FNG_ZONES.length - 1][2]];
  }

  function fmtPct(v: number | null | undefined): string {
    if (v === null || v === undefined || !isFinite(v)) return "—";
    return `${v >= 0 ? "+" : ""}${v.toFixed(2)} %`;
  }

  function fmtVal(v: number | null | undefined, digits = 2): string {
    if (v === null || v === undefined || !isFinite(v)) return "—";
    return v.toLocaleString("de-DE", { maximumFractionDigits: digits, minimumFractionDigits: digits });
  }

  function fmtRelTs(iso: string | null | undefined): string {
    if (!iso) return "";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return d.toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
  }

  // --- Gauge-Geometrie (Halbkreis, 200×110, Radius 80) ---
  const CENTER_X = 100;
  const CENTER_Y = 100;
  const RADIUS = 80;
  const STROKE = 14;
  const ARC_LEN = Math.PI * RADIUS; // Halbkreis-Bogen-Länge

  function arcSeg(fromPct: number, toPct: number): { length: number; offset: number } {
    const length = ((toPct - fromPct) / 100) * ARC_LEN;
    const offset = -((fromPct / 100) * ARC_LEN);
    return { length, offset };
  }

  function pointer(value: number | null | undefined): { x2: number; y2: number; visible: boolean } {
    if (value === null || value === undefined || !isFinite(value)) {
      return { x2: CENTER_X, y2: CENTER_Y, visible: false };
    }
    const clamped = Math.max(0, Math.min(100, value));
    const angleDeg = -180 + (clamped / 100) * 180;
    const a = (angleDeg * Math.PI) / 180;
    return {
      x2: CENTER_X + (RADIUS - 6) * Math.cos(a),
      y2: CENTER_Y + (RADIUS - 6) * Math.sin(a),
      visible: true,
    };
  }

  const fng = $derived(store.marketIndicators?.cnn_fng);
  const cfng = $derived(store.marketIndicators?.crypto_fng);
  const vix = $derived(store.marketIndicators?.vix);
  const indizes = $derived(store.marketIndicators?.indizes);
  const asOf = $derived(store.marketIndicators?.as_of);

  /** Geografisch sortierte Reihenfolge: Europa → USA → Asien. */
  const INDIZES_ORDER: IndexKey[] = ["dax", "atx", "ftse", "sp500", "ndx", "nikkei", "hsi"];
  const indizesList = $derived<IndexEntry[]>(
    indizes
      ? INDIZES_ORDER
          .map((k) => indizes[k])
          .filter((e): e is IndexEntry => Boolean(e))
      : [],
  );
  function indexKeyOf(idx: IndexEntry): IndexKey | undefined {
    if (!indizes) return undefined;
    return INDIZES_ORDER.find((k) => indizes[k] === idx);
  }

  const fngZone = $derived(zoneOf(fng?.value ?? null));
  const fngPointer = $derived(pointer(fng?.value ?? null));

  // Segmente für CNN-Gauge (5 farbige Bögen)
  const segments = [
    { from: 0,  to: 25, color: FNG_ZONES[0][2] },
    { from: 25, to: 45, color: FNG_ZONES[1][2] },
    { from: 45, to: 55, color: FNG_ZONES[2][2] },
    { from: 55, to: 75, color: FNG_ZONES[3][2] },
    { from: 75, to: 100, color: FNG_ZONES[4][2] },
  ].map((s) => ({ ...s, ...arcSeg(s.from, s.to) }));

  async function refresh() {
    await store.loadMarketIndicators(true);
  }
</script>

<aside class="pulse">
  <header>
    <h2 title="Marktstimmungs-Indikatoren — auf einen Blick sehen, wie die Investoren-Psychologie und die Volatilität gerade stehen. Nicht für Trading-Entscheidungen, sondern als Kontext, ob deine Portfolio-Bewertung gerade in optimistischem oder pessimistischem Umfeld stattfindet.">Marktampel</h2>
    <button
      class="refresh"
      onclick={refresh}
      disabled={store.refreshingMarket}
      title="Marktdaten neu laden — Cache (15 min) wird umgangen. Holt CNN F&G, Crypto F&G, VIX, und alle Indizes von Yahoo Finance neu."
    >
      {store.refreshingMarket ? "⟳" : "↻"}
    </button>
  </header>

  {#if !store.marketIndicators}
    <p class="loading">Lade Marktdaten…</p>
  {:else}
    <!-- CNN Fear & Greed Gauge -->
    <section class="card gauge-card" class:stale={fng?.stale} title={FNG_TIP}>
      <div class="card-head">
        <span class="card-title">Fear & Greed</span>
        <span class="card-sub" title="Quelle: CNN — inoffizielle JSON-API von dataviz.cnn.io">CNN ⓘ</span>
      </div>
      <svg viewBox="0 0 200 115" class="gauge" role="img" aria-label="CNN Fear and Greed Gauge">
        <!-- Hintergrund-Bogen -->
        <path d="M 20 100 A 80 80 0 0 1 180 100"
              stroke="#1c2129" stroke-width={STROKE} fill="none" />
        <!-- Farbige Segmente -->
        {#each segments as seg}
          <path d="M 20 100 A 80 80 0 0 1 180 100"
                stroke={seg.color} stroke-width={STROKE} fill="none"
                stroke-dasharray={`${seg.length} ${ARC_LEN - seg.length}`}
                stroke-dashoffset={seg.offset}
                stroke-linecap="butt" />
        {/each}
        <!-- Pointer-Nadel -->
        {#if fngPointer.visible}
          <line
            x1={CENTER_X} y1={CENTER_Y}
            x2={fngPointer.x2} y2={fngPointer.y2}
            stroke="#e6e6e6" stroke-width="2.5" stroke-linecap="round" />
          <circle cx={CENTER_X} cy={CENTER_Y} r="5" fill="#e6e6e6" />
        {/if}
        <!-- Skala-Marker -->
        <text x="20" y="113" class="scale-tick">0</text>
        <text x="100" y="113" text-anchor="middle" class="scale-tick">50</text>
        <text x="180" y="113" text-anchor="end" class="scale-tick">100</text>
      </svg>
      <div class="gauge-readout">
        <span class="gauge-value" style:color={fngZone[1]}>
          {fng?.value !== null && fng?.value !== undefined ? Math.round(fng.value) : "—"}
        </span>
        <span class="gauge-label" style:color={fngZone[1]}>{fng?.rating ?? fngZone[0]}</span>
      </div>
      {#if fng?.previous_close !== null && fng?.previous_close !== undefined && fng?.value !== null && fng?.value !== undefined}
        {@const d = fng.value - fng.previous_close}
        <div class="gauge-prev" title="Veränderung gegenüber gestern">
          {d >= 0 ? "▲" : "▼"} {Math.abs(d).toFixed(1)} vs. gestern
        </div>
      {/if}
      {#if fng?.stale}
        <div class="warn">Quelle nicht erreichbar — Stand älter</div>
      {/if}
    </section>

    <!-- Crypto F&G als Mini-Bar -->
    <section class="card mini" class:stale={cfng?.stale} title={CRYPTO_FNG_TIP}>
      <div class="card-head">
        <span class="card-title">Crypto F&G</span>
        <span class="card-sub" title="Quelle: alternative.me — offene API">alternative.me ⓘ</span>
      </div>
      {#if cfng?.value !== null && cfng?.value !== undefined}
        {@const z = zoneOf(cfng.value)}
        <div class="cfng-row">
          <span class="cfng-val" style:color={z[1]}>{Math.round(cfng.value)}</span>
          <span class="cfng-label" style:color={z[1]}>{cfng.rating ?? z[0]}</span>
        </div>
        <div class="cfng-bar">
          {#each segments as seg}
            <div class="cfng-bar-seg" style:width={`${seg.to - seg.from}%`} style:background={seg.color}></div>
          {/each}
          <div class="cfng-marker" style:left={`${Math.max(0, Math.min(100, cfng.value))}%`}></div>
        </div>
      {:else}
        <p class="empty">—</p>
      {/if}
    </section>

    <!-- VIX -->
    <section class="card kpi" class:stale={vix?.stale} title={VIX_TIP}>
      <div class="card-head">
        <span class="card-title">VIX</span>
        <span class="card-sub" title="Quelle: Yahoo Finance ^VIX">CBOE Volatility ⓘ</span>
      </div>
      <div class="kpi-row">
        <span class="kpi-value">{fmtVal(vix?.value, 2)}</span>
        {#if vix?.change_pct !== null && vix?.change_pct !== undefined}
          <span class="kpi-delta" class:up={vix.change_pct >= 0} class:down={vix.change_pct < 0}>
            {fmtPct(vix.change_pct)}
          </span>
        {/if}
      </div>
      <div class="kpi-hint">
        {#if vix?.value !== null && vix?.value !== undefined}
          {#if vix.value < 15}ruhig
          {:else if vix.value < 20}normal
          {:else if vix.value < 30}erhöht
          {:else}Panik
          {/if}
        {/if}
      </div>
    </section>

    <!-- Indizes -->
    {#if indizesList.length > 0}
      <section class="card indizes" title="Aktuelle Kursindizes nach Region, jeweils mit Tages-Δ in %. Stand des letzten Yahoo-Finance-Schlusskurses — bei laufendem Handel evtl. nicht intraday-live.">
        <div class="card-head">
          <span class="card-title">Indizes</span>
          <span class="card-sub">Yahoo Finance</span>
        </div>
        {#each indizesList as idx}
          {@const key = indexKeyOf(idx)}
          <div class="idx-row" title={key ? INDIZES_TIP[key] : idx.label}>
            <span class="idx-label">{idx.label}</span>
            <span class="idx-val">{fmtVal(idx.value, 0)}</span>
            {#if idx.change_pct !== null && idx.change_pct !== undefined}
              <span class="idx-delta" class:up={idx.change_pct >= 0} class:down={idx.change_pct < 0}>
                {fmtPct(idx.change_pct)}
              </span>
            {:else}
              <span class="idx-delta">—</span>
            {/if}
          </div>
        {/each}
      </section>
    {/if}

    <footer>
      <span class="as-of" title={asOf}>{asOf ? `Stand ${fmtRelTs(asOf)}` : ""}</span>
    </footer>
  {/if}

  <MacroPanel />
</aside>

<style>
  .pulse {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    height: 100%;
    min-height: 0;
    overflow-y: auto;
  }
  header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 0.5rem;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
    color: var(--text);
    font-weight: 500;
  }
  .refresh {
    background: var(--bg-hover);
    color: #66d9a8;
    border: 1px solid #2a3a32;
    border-radius: 5px;
    padding: 0.2rem 0.55rem;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .refresh:disabled {
    opacity: 0.5;
    cursor: wait;
  }
  .refresh:hover:not(:disabled) {
    border-color: #66d9a8;
  }
  .loading {
    color: var(--text-subtle);
    padding: 1rem;
    font-style: italic;
  }
  .card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.6rem 0.7rem;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .card.stale {
    border-color: #6b3a1a;
  }
  .card-head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
  }
  .card-title {
    color: var(--text-bright);
    font-weight: 500;
    font-size: 0.85rem;
  }
  .card-sub {
    color: var(--text-subtle);
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  /* Hauptgauge */
  .gauge {
    width: 100%;
    height: auto;
    max-height: 130px;
  }
  .scale-tick {
    fill: var(--text-subtle);
    font-size: 8px;
    font-family: ui-monospace, monospace;
  }
  .gauge-readout {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.1rem;
  }
  .gauge-value {
    font-size: 1.8rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    line-height: 1;
  }
  .gauge-label {
    font-size: 0.82rem;
    font-weight: 500;
  }
  .gauge-prev {
    text-align: center;
    color: var(--text-subtle);
    font-size: 0.72rem;
    font-variant-numeric: tabular-nums;
  }
  .warn {
    color: #fbbf24;
    font-size: 0.7rem;
    text-align: center;
    font-style: italic;
  }

  /* Crypto F&G mini-bar */
  .cfng-row {
    display: flex;
    align-items: baseline;
    gap: 0.4rem;
  }
  .cfng-val {
    font-size: 1.2rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .cfng-label {
    font-size: 0.78rem;
  }
  .cfng-bar {
    position: relative;
    display: flex;
    height: 0.5rem;
    width: 100%;
    border-radius: 999px;
    overflow: hidden;
  }
  .cfng-bar-seg {
    height: 100%;
  }
  .cfng-marker {
    position: absolute;
    top: -0.15rem;
    width: 2px;
    height: 0.8rem;
    background: var(--text-bright);
    transform: translateX(-50%);
    border-radius: 1px;
  }
  .empty {
    margin: 0;
    color: var(--text-subtle);
    font-size: 0.82rem;
    font-style: italic;
  }

  /* VIX-KPI */
  .kpi-row {
    display: flex;
    align-items: baseline;
    gap: 0.5rem;
  }
  .kpi-value {
    color: var(--text-bright);
    font-size: 1.3rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .kpi-delta {
    font-size: 0.78rem;
    padding: 0.1rem 0.5rem;
    border-radius: 999px;
    background: var(--bg-input);
    font-variant-numeric: tabular-nums;
  }
  .kpi-delta.up { color: #66d9a8; }
  .kpi-delta.down { color: #ff8a8a; }
  .kpi-hint {
    color: var(--text-subtle);
    font-size: 0.72rem;
    font-style: italic;
  }

  /* Indizes */
  .indizes {
    gap: 0.25rem;
  }
  .idx-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    gap: 0.4rem;
    align-items: baseline;
    font-size: 0.8rem;
  }
  .idx-label {
    color: #c8ccd2;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .idx-val {
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
    font-weight: 500;
  }
  .idx-delta {
    font-variant-numeric: tabular-nums;
    font-size: 0.75rem;
    min-width: 4rem;
    text-align: right;
  }
  .idx-delta.up { color: #66d9a8; }
  .idx-delta.down { color: #ff8a8a; }

  footer {
    margin-top: auto;
    padding-top: 0.25rem;
  }
  .as-of {
    color: var(--text-subtle);
    font-size: 0.7rem;
  }
</style>
