<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import { api } from "./lib/api";
  import { fmtEur } from "./lib/format";
  import HistoricalChart from "./HistoricalChart.svelte";
  import ForecastChart from "./ForecastChart.svelte";
  import ModelSelector from "./ModelSelector.svelte";
  import type {
    CombinedResponse,
    HistoricalResponse,
    MonteCarloResponse,
    ScenarioSimResponse,
    ScenarioConfigInput,
    SimScope,
    Selection,
    ModelChoice,
  } from "./types";
  import { DEFAULT_MODEL_CHOICE } from "./types";

  type SimType = "historical" | "scenario" | "montecarlo" | "combined";

  let scope = $state<SimScope>("portfolio");
  let selectedBatchIds = $state<Record<string, boolean>>({});
  let selectedStockIds = $state<Record<string, boolean>>({});
  let simType = $state<SimType>("historical");
  let windowYears = $state(10);
  let horizonYears = $state(5);
  let nPaths = $state(5000);
  let running = $state(false);
  let result = $state<HistoricalResponse | null>(null);
  let mcResult = $state<MonteCarloResponse | null>(null);
  let cbResult = $state<CombinedResponse | null>(null);
  let scResult = $state<ScenarioSimResponse | null>(null);
  let localErr = $state<string | null>(null);

  // --- Combined-Tab: drei optionale Inputs ---
  let cbUseShocks = $state(true);       // Initial-Schock aus Stress-Slidern
  let cbUseScenarios = $state(false);   // Szenarien anwenden (nutzt scConfigs)
  let cbUseAnalysts = $state(false);    // Analystenwerte einfließen lassen
  let cbAnalystWeightPct = $state(50);  // 0..100

  // --- Modell-Override (gemeinsam für MC & Combined) ---
  let useModelOverride = $state(false);
  let modelChoice = $state<ModelChoice>({ ...DEFAULT_MODEL_CHOICE });

  // --- Modell-Vergleich (Multi-Slot Pool-Sampling, max 4) ---
  type Slot = { enabled: boolean; label: string; choice: ModelChoice };
  let modelMode = $state<"single" | "compare">("single");
  let modelSlots = $state<Slot[]>([
    { enabled: true,  label: "Historical", choice: { ...DEFAULT_MODEL_CHOICE, drift: "historical" } },
    { enabled: true,  label: "CAPM",       choice: { ...DEFAULT_MODEL_CHOICE, drift: "capm" } },
    { enabled: false, label: "Analyst",    choice: { ...DEFAULT_MODEL_CHOICE, drift: "analyst_blend" } },
    { enabled: false, label: "Zero-Drift", choice: { ...DEFAULT_MODEL_CHOICE, drift: "zero" } },
  ]);
  const SLOT_COLORS = ["#fbbf24", "#f472b6", "#3b82f6", "#06b6d4"];
  const activeSlots = $derived(modelSlots.filter((s) => s.enabled));
  const isMultiSlotActive = $derived(
    useModelOverride && modelMode === "compare" && activeSlots.length > 0,
  );
  /** Labels werden zum Sim-Zeitpunkt eingefroren, damit das Result-Chart konsistent bleibt. */
  let lastRunSlotLabels = $state<string[]>([]);

  /** Pro Szenario-ID: angehakt / Skala (%) / Start (Monate ab heute) / Dauer (Monate). */
  type ScConfig = { checked: boolean; scale_pct: number; start_months: number; duration_months: number };
  let scConfigs = $state<Record<string, ScConfig>>({});

  function configFor(id: string): ScConfig {
    return scConfigs[id] ?? { checked: false, scale_pct: 100, start_months: 0, duration_months: 3 };
  }
  function setConfig(id: string, patch: Partial<ScConfig>) {
    scConfigs = { ...scConfigs, [id]: { ...configFor(id), ...patch } };
  }
  // ~21 Handelstage/Monat
  const TRADING_DAYS_PER_MONTH = 21;
  const selectedScenarios = $derived<ScenarioConfigInput[]>(
    store.scenarios
      .filter((s) => configFor(s.id).checked)
      .map((s) => {
        const c = configFor(s.id);
        return {
          id: s.id,
          scale: c.scale_pct / 100,
          duration_days: Math.max(0, Math.round(c.duration_months * TRADING_DAYS_PER_MONTH)),
          offset_days: Math.max(0, Math.round(c.start_months * TRADING_DAYS_PER_MONTH)),
        };
      }),
  );

  /** Übersetzt die Batch-Stress-Slider in stock_id-Schocks. */
  function shocksFromStress(): Record<string, number> {
    const out: Record<string, number> = {};
    for (const b of store.portfolio.batches) {
      const pct = store.stressPct(b.id);
      if (pct === 0) continue;
      for (const h of b.holdings) out[h.stock_id] = pct;
    }
    return out;
  }

  const activeShocks = $derived(shocksFromStress());
  const activeShockBatches = $derived(
    store.portfolio.batches.filter((b) => store.stressPct(b.id) !== 0),
  );

  function currentSelection(): Selection {
    if (scope === "batches") {
      return { scope, ids: Object.entries(selectedBatchIds).filter(([, v]) => v).map(([k]) => k) };
    }
    if (scope === "stocks") {
      return { scope, ids: Object.entries(selectedStockIds).filter(([, v]) => v).map(([k]) => k) };
    }
    return { scope: "portfolio" };
  }

  function selectionLooksEmpty(): boolean {
    const s = currentSelection();
    if (s.scope === "portfolio") return store.portfolio.batches.every((b) => b.holdings.length === 0);
    if (!s.ids || s.ids.length === 0) return true;
    return false;
  }

  function pct(v: number): string {
    if (!isFinite(v)) return "—";
    const sign = v >= 0 ? "+" : "";
    return `${sign}${v.toFixed(1)} %`;
  }

  function colorClass(v: number): string {
    if (!isFinite(v) || v === 0) return "";
    return v > 0 ? "up" : "down";
  }

  async function run() {
    localErr = null;
    running = true;
    try {
      if (simType === "historical") {
        result = await api.simHistorical({ selection: currentSelection(), window_years: windowYears });
        mcResult = null;
      } else if (simType === "montecarlo") {
        lastRunSlotLabels = isMultiSlotActive ? activeSlots.map((s) => s.label) : [];
        mcResult = await api.simMonteCarlo({
          selection: currentSelection(),
          horizon_years: horizonYears,
          n_paths: nPaths,
          models: useModelOverride && modelMode === "single" ? modelChoice : null,
          model_slots: isMultiSlotActive ? activeSlots.map((s) => s.choice) : null,
        });
        result = null;
        cbResult = null;
        if (mcResult.error) localErr = mcResult.error;
      } else if (simType === "combined") {
        lastRunSlotLabels = isMultiSlotActive ? activeSlots.map((s) => s.label) : [];
        cbResult = await api.simCombined({
          selection: currentSelection(),
          horizon_years: horizonYears,
          n_paths: nPaths,
          shocks: cbUseShocks ? activeShocks : {},
          scenarios: cbUseScenarios ? selectedScenarios : [],
          analyst_weight: cbUseAnalysts && !useModelOverride ? cbAnalystWeightPct / 100 : 0,
          models: useModelOverride && modelMode === "single" ? modelChoice : null,
          model_slots: isMultiSlotActive ? activeSlots.map((s) => s.choice) : null,
        });
        result = null;
        mcResult = null;
        scResult = null;
        if (cbResult.error) localErr = cbResult.error;
      } else if (simType === "scenario") {
        scResult = await api.simScenario({
          selection: currentSelection(),
          horizon_years: horizonYears,
          n_paths: nPaths,
          scenarios: selectedScenarios,
        });
        result = null;
        mcResult = null;
        cbResult = null;
        if (scResult.error) localErr = scResult.error;
      }
    } catch (e) {
      localErr = (e as Error).message;
    } finally {
      running = false;
    }
  }

  function setScope(s: SimScope) {
    scope = s;
    if (s === "batches") {
      selectedBatchIds = Object.fromEntries(store.portfolio.batches.map((b) => [b.id, true]));
    } else if (s === "stocks") {
      const all: Record<string, boolean> = {};
      for (const b of store.portfolio.batches) for (const h of b.holdings) all[h.stock_id] = true;
      selectedStockIds = all;
    }
  }
</script>

<section class="sim">
  <header>
    <h2>Simulation</h2>
    {#if running}<span class="muted">läuft…</span>{/if}
  </header>

  <div class="control-row">
    <div class="tabs" role="tablist" aria-label="Sim-Typ">
      <button class:active={simType === "historical"} onclick={() => (simType = "historical")}
              title="Reale historische Portfolioentwicklung aus echten Kursdaten — kein Zukunftsbezug.">Historisch</button>
      <button class:active={simType === "scenario"} onclick={() => (simType = "scenario")}
              title="MC-Sim mit zeitvariablen Schocks: Szenarien setzen zu wählbarem Zeitpunkt ein und wirken über eine einstellbare Dauer.">Szenario</button>
      <button class:active={simType === "montecarlo"} onclick={() => (simType = "montecarlo")}
              title="Forward-Simulation per Geometric Brownian Motion (GBM): tausende zufällige Zukunftspfade aus historischem μ und Σ. Chart zeigt P5/P25/Median/P75/P95-Bänder.">Monte Carlo</button>
      <button class:active={simType === "combined"} onclick={() => (simType = "combined")}
              title="MC mit drei frei kombinierbaren Inputs: Initial-Schock aus Stress-Slidern, zeitvariable Szenarien und Analystenwachstum — jeder Input einzeln aktivierbar.">Kombiniert</button>
    </div>

    {#if simType === "historical"}
      <label class="window" title="Wieviel historische Kursdaten geladen werden. Sichtbaren Bereich danach mit Toolbar/Pfeiltasten anpassen.">
        Daten:
        <select bind:value={windowYears}>
          <option value={1}>1 Jahr</option>
          <option value={3}>3 Jahre</option>
          <option value={5}>5 Jahre</option>
          <option value={10}>10 Jahre (max)</option>
        </select>
      </label>
    {:else if simType === "montecarlo" || simType === "combined" || simType === "scenario"}
      <label class="window" title="Wie weit die Sim vorwärts rechnet. Längerer Horizont → breitere P-Bänder (mehr Unsicherheit über Zeit).">
        Horizont:
        <select bind:value={horizonYears}>
          <option value={1}>1 Jahr</option>
          <option value={3}>3 Jahre</option>
          <option value={5}>5 Jahre</option>
          <option value={10}>10 Jahre</option>
        </select>
      </label>
      <label class="window" title="Anzahl simulierter Zufallspfade. Mehr Pfade → stabilere Perzentile, aber längere Rechenzeit.">
        Pfade:
        <select bind:value={nPaths}>
          <option value={1000}>1.000</option>
          <option value={5000}>5.000</option>
          <option value={10000}>10.000</option>
        </select>
      </label>
    {/if}
  </div>

  <div class="control-row">
    <div class="tabs scope" role="tablist" aria-label="Auswahl-Scope">
      <button class:active={scope === "portfolio"} onclick={() => setScope("portfolio")}
              title="Simuliert das gesamte Portfolio über alle Batches.">Gesamt</button>
      <button class:active={scope === "batches"} onclick={() => setScope("batches")}
              title="Wähle einzelne Batches — Korrelationen zwischen Titeln im gewählten Scope bleiben erhalten.">Batches</button>
      <button class:active={scope === "stocks"} onclick={() => setScope("stocks")}
              title="Simuliere ausgewählte Einzeltitel — Korrelationen zwischen ihnen bleiben erhalten.">Einzeltitel</button>
    </div>

    <button class="run primary" onclick={run} disabled={running || selectionLooksEmpty()}>
      ▶ Simulieren
    </button>
  </div>

  {#if scope === "batches"}
    <div class="choices">
      {#each store.portfolio.batches as b (b.id)}
        <label class="choice">
          <input type="checkbox" bind:checked={selectedBatchIds[b.id]} />
          <span class="dot" style:background={b.color}></span>
          {b.name}
          <span class="count">({b.holdings.length})</span>
        </label>
      {/each}
      {#if store.portfolio.batches.length === 0}
        <p class="empty">Keine Batches vorhanden.</p>
      {/if}
    </div>
  {:else if scope === "stocks"}
    <div class="choices">
      {#each store.portfolio.batches as b (b.id)}
        {#if b.holdings.length}
          <div class="group-head">
            <span class="dot" style:background={b.color}></span>
            {b.name}
          </div>
          {#each b.holdings as h (h.stock_id)}
            {@const s = store.getStock(h.stock_id)}
            <label class="choice indent">
              <input type="checkbox" bind:checked={selectedStockIds[h.stock_id]} />
              {#if s}<span class="ticker">{s.ticker}</span><span>{s.name}</span>{:else}<span>{h.stock_id}</span>{/if}
            </label>
          {/each}
        {/if}
      {/each}
      {#if selectionLooksEmpty()}
        <p class="empty">Keine Einzeltitel im Portfolio.</p>
      {/if}
    </div>
  {/if}

  {#snippet scenarioPicker()}
    <div class="scenario-picker">
      {#if store.scenarios.length === 0}
        <p class="hint">Noch keine Szenarien angelegt. Speichere welche über den „Szenarien…"-Knopf im Workspace.</p>
      {:else}
        <div class="picker-head">Anwenden:</div>
        {#each store.scenarios as sc (sc.id)}
          {@const cfg = configFor(sc.id)}
          <div class="sc-row" class:active={cfg.checked}>
            <label class="check">
              <input type="checkbox" checked={cfg.checked}
                     onchange={(e) => setConfig(sc.id, { checked: (e.target as HTMLInputElement).checked })} />
              <span class="dot" style:background={sc.color}></span>
              <span class="name">{sc.name}</span>
            </label>
            <div class="shock-chips">
              {#each Object.entries(sc.shocks) as [bid, pct]}
                {@const bn = store.portfolio.batches.find((b) => b.id === bid)?.name ?? bid}
                <span class="chip" class:up={pct > 0} class:down={pct < 0}>
                  {bn}: {pct > 0 ? "+" : ""}{pct.toFixed(0)}%
                </span>
              {/each}
            </div>
            <label class="param" title="Skala in % — 100 = wie gespeichert, 50 = halbe Wirkung">
              <span>Skala</span>
              <input type="number" min="0" max="200" step="5"
                     value={cfg.scale_pct}
                     oninput={(e) => setConfig(sc.id, { scale_pct: parseFloat((e.target as HTMLInputElement).value) || 0 })}
                     disabled={!cfg.checked} />
              <span class="unit">%</span>
            </label>
            <label class="param" title="Wann der Schock einsetzt (Monate ab heute). 0 = sofort.">
              <span>Start</span>
              <input type="number" min="0" max="240" step="1"
                     value={cfg.start_months}
                     oninput={(e) => setConfig(sc.id, { start_months: parseFloat((e.target as HTMLInputElement).value) || 0 })}
                     disabled={!cfg.checked} />
              <span class="unit">M</span>
            </label>
            <label class="param" title="Über welchen Zeitraum sich der Schock entfaltet (in Monaten).">
              <span>Dauer</span>
              <input type="number" min="0" max="60" step="1"
                     value={cfg.duration_months}
                     oninput={(e) => setConfig(sc.id, { duration_months: parseFloat((e.target as HTMLInputElement).value) || 0 })}
                     disabled={!cfg.checked} />
              <span class="unit">M</span>
            </label>
          </div>
        {/each}
      {/if}
    </div>
  {/snippet}

  {#if simType === "scenario"}
    {@render scenarioPicker()}
  {/if}

  {#if scResult && simType === "scenario"}
    {#if scResult.dates.length === 0}
      <p class="empty">Keine Daten ({scResult.error ?? "—"}).</p>
    {:else}
      <ForecastChart dates={scResult.dates} bands={scResult.bands} sample_paths={scResult.sample_paths} />
      <div class="metrics">
        <div class="metric" title="Portfoliowert zu Simulationsbeginn (heute)."><span class="m-label">Start (heute)</span><span class="m-value">{fmtEur(scResult.stats.start_value)}</span></div>
        <div class="metric" title="5. Perzentil am Horizont-Ende: In 5 % der Szenarien liegt der Endwert darunter. Untere Grenze des äußeren Farbbands im Chart."><span class="m-label">P5 Ende</span><span class="m-value down">{fmtEur(scResult.stats.p5_end)}</span></div>
        <div class="metric" title="Median: 50 % der Pfade enden über, 50 % unter diesem Wert. Die grüne Linie im Chart. Robuster als der Erwartungswert."><span class="m-label">Median Ende</span><span class="m-value">{fmtEur(scResult.stats.median_end)}</span></div>
        <div class="metric" title="95. Perzentil am Horizont-Ende: Nur 5 % der Szenarien übertreffen diesen Wert. Obere Grenze des äußeren Farbbands."><span class="m-label">P95 Ende</span><span class="m-value up">{fmtEur(scResult.stats.p95_end)}</span></div>
        <div class="metric" title="VaR (95 %, Horizont): Verlust, der mit 95 % Wahrscheinlichkeit nicht überschritten wird. Berechnung: Start − P5. Negativ = du liegst sogar im schlechtesten Fünftel im Plus."><span class="m-label">VaR 95 %</span><span class="m-value {colorClass(-scResult.stats.var_95_eur)}">{fmtEur(-scResult.stats.var_95_eur)}</span></div>
        <div class="metric" title="CVaR / Expected Shortfall (95 %): Durchschnittlicher Verlust in den schlimmsten 5 % aller Szenarien — geht über den VaR hinaus und misst die echte Verlusttiefe im Tail. CVaR ≥ VaR."><span class="m-label">CVaR 95 %</span><span class="m-value {colorClass(-scResult.stats.cvar_95_eur)}">{fmtEur(-scResult.stats.cvar_95_eur)}</span></div>
        <div class="metric" title="Prozentuale Veränderung: (Median Ende − Start) / Start."><span class="m-label">Δ Median</span><span class="m-value {colorClass(scResult.stats.median_end - scResult.stats.start_value)}">{pct(((scResult.stats.median_end / Math.max(1e-9, scResult.stats.start_value)) - 1) * 100)}</span></div>
        <div class="metric" title="Anzahl aktiver Szenarien — jedes definiert zeitvariable Zusatz-Drifts (z.B. Schock über 3 Monate)."><span class="m-label">Szenarien</span><span class="m-value">{scResult.scenarios.length}</span></div>
        <div class="metric" title="Anzahl simulierter Pfade × Handelstage Horizont. Mehr Pfade → stabilere Perzentile."><span class="m-label">Pfade × Tage</span><span class="m-value">{scResult.stats.n_paths.toLocaleString("de-DE")} × {scResult.stats.horizon_days}</span></div>
        <div class="metric" title="Handelstage historischer Kursdaten, aus denen μ (Drift) und Kovarianzmatrix (Korrelationen/Volatilität) geschätzt wurden."><span class="m-label">Historie</span><span class="m-value">{scResult.stats.n_history_days} d</span></div>
      </div>
      {#if scResult.missing_tickers.length}
        <p class="hint">Ohne Historie: {scResult.missing_tickers.join(", ")}</p>
      {/if}
    {/if}
  {/if}

  {#snippet modelSection(label: string)}
    <div class="cb-section" class:on={useModelOverride}>
      <label class="cb-head">
        <input type="checkbox" bind:checked={useModelOverride} />
        <span>{label}</span>
      </label>
      {#if useModelOverride}
        <div class="cb-body model-body">
          <div class="mode-switch">
            <button class:active={modelMode === "single"} onclick={() => (modelMode = "single")}
                    title="Eine ModelChoice für die gesamte Sim.">
              Single
            </button>
            <button class:active={modelMode === "compare"} onclick={() => (modelMode = "compare")}
                    title="Bis zu 4 ModelChoices parallel — Pool-Sampling über alle aktiven Slots.">
              Vergleich · {activeSlots.length}/4 Slots aktiv
            </button>
          </div>

          {#if modelMode === "single"}
            <ModelSelector bind:choice={modelChoice} />
          {:else}
            <p class="ms-hint">
              Jeder aktive Slot bekommt {Math.floor(nPaths / Math.max(1, activeSlots.length))} Pfade.
              Median und Bänder ergeben sich aus dem Pool — Modellunsicherheit kommt damit in die Bänder.
            </p>
            <div class="slots">
              {#each modelSlots as slot, i (i)}
                <div class="slot-card" class:active={slot.enabled} style:--slot-c={SLOT_COLORS[i]}>
                  <header>
                    <input type="checkbox" bind:checked={slot.enabled} />
                    <input type="text" class="slot-label-input" bind:value={slot.label}
                           placeholder={`Slot ${i + 1}`} disabled={!slot.enabled} />
                    <span class="slot-dot" aria-hidden="true"></span>
                  </header>
                  {#if slot.enabled}
                    <ModelSelector bind:choice={slot.choice} />
                  {/if}
                </div>
              {/each}
            </div>
          {/if}
        </div>
      {/if}
    </div>
  {/snippet}

  {#if simType === "montecarlo"}
    {@render modelSection("Modell-Override (Drift / Verteilung / Volatilität)")}
  {/if}

  {#if simType === "combined"}
    <div class="combined-toggles">
      <!-- 1. Initial-Schock -->
      <div class="cb-section" class:on={cbUseShocks}>
        <label class="cb-head">
          <input type="checkbox" bind:checked={cbUseShocks} />
          <span>Initial-Schock (Slider im Workspace)</span>
        </label>
        {#if cbUseShocks}
          <div class="cb-body">
            {#if activeShockBatches.length === 0}
              <span class="hint">Keine Stress-Slider aktiv. Stelle im Workspace einen Batch ein, sonst hat das hier keinen Effekt.</span>
            {:else}
              {#each activeShockBatches as b (b.id)}
                {@const pct = store.stressPct(b.id)}
                <span class="chip" class:up={pct > 0} class:down={pct < 0}>
                  <span class="dot" style:background={b.color}></span>
                  {b.name}: {pct > 0 ? "+" : ""}{pct.toFixed(0)} %
                </span>
              {/each}
            {/if}
          </div>
        {/if}
      </div>

      <!-- 2. Szenarien -->
      <div class="cb-section" class:on={cbUseScenarios}>
        <label class="cb-head">
          <input type="checkbox" bind:checked={cbUseScenarios} />
          <span>Szenarien anwenden ({selectedScenarios.length} gewählt)</span>
        </label>
        {#if cbUseScenarios}
          <div class="cb-body">
            {@render scenarioPicker()}
          </div>
        {/if}
      </div>

      <!-- 3. Analystenwerte -->
      <div class="cb-section" class:on={cbUseAnalysts} class:dimmed={useModelOverride}>
        <label class="cb-head">
          <input type="checkbox" bind:checked={cbUseAnalysts} disabled={useModelOverride} />
          <span>Analystenwerte einfließen lassen</span>
        </label>
        {#if cbUseAnalysts}
          <div class="cb-body analyst-body">
            <label class="param">
              <span>Gewicht μ_Analyst</span>
              <input type="range" min="0" max="100" step="5" bind:value={cbAnalystWeightPct} disabled={useModelOverride} />
              <input type="number" min="0" max="100" step="5" bind:value={cbAnalystWeightPct} class="num" disabled={useModelOverride} />
              <span class="unit">%</span>
            </label>
            <p class="hint">
              {useModelOverride ? "Modell-Override aktiv — diese Sektion ist deaktiviert. Stelle Drift im Modell-Bereich um." :
               cbAnalystWeightPct === 0 ? "Kein Analyst-Einfluss (= historischer Drift)." :
               cbAnalystWeightPct === 100 ? "Reiner Analystwert pro Aktie statt historischem Drift." :
               `Blend: ${100 - cbAnalystWeightPct}% historisch + ${cbAnalystWeightPct}% Analyst pro Aktie. Aktien ohne Analystenschätzung bleiben rein historisch.`}
            </p>
          </div>
        {/if}
      </div>

      <!-- 4. Modell-Override -->
      {@render modelSection("Modell-Override (Drift / Verteilung / Volatilität)")}
    </div>
  {/if}

  {#if localErr}
    <div class="err">{localErr}</div>
  {/if}

  {#if cbResult && simType === "combined"}
    {#if cbResult.dates.length === 0}
      <p class="empty">Keine Daten ({cbResult.error ?? "—"}).</p>
    {:else}
      <ForecastChart
        dates={cbResult.dates}
        bands={cbResult.bands}
        sample_paths={cbResult.sample_paths}
        slot_median_paths={cbResult.slot_median_paths ?? []}
        slot_labels={lastRunSlotLabels}
      />
      {#if cbResult.n_slots_used}
        <div class="slot-stats">
          <span class="slot-stats-head">Slot-Mediane (Ende):</span>
          {#each cbResult.slot_median_ends ?? [] as median, i (i)}
            <span class="slot-pill" style:--c={SLOT_COLORS[i]}>
              <span class="slot-pill-dot"></span>
              {lastRunSlotLabels[i] ?? `Slot ${i + 1}`}: {fmtEur(median)}
            </span>
          {/each}
        </div>
      {/if}
      <div class="metrics">
        <div class="metric" title="Portfoliowert nach Anwendung des Initial-Schocks aus den Stress-Slidern — Startpunkt der eigentlichen Forward-Sim."><span class="m-label">Start nach Schock</span><span class="m-value">{fmtEur(cbResult.stats.start_value)}</span></div>
        <div class="metric" title="5. Perzentil am Horizont-Ende: In 5 % der Szenarien liegt der Endwert darunter. Untere Grenze des äußeren Farbbands im Chart."><span class="m-label">P5 Ende</span><span class="m-value down">{fmtEur(cbResult.stats.p5_end)}</span></div>
        <div class="metric" title="Median: 50 % der Pfade enden über, 50 % unter diesem Wert. Die grüne Linie im Chart. Robuster als der Erwartungswert."><span class="m-label">Median Ende</span><span class="m-value">{fmtEur(cbResult.stats.median_end)}</span></div>
        <div class="metric" title="95. Perzentil am Horizont-Ende: Nur 5 % der Szenarien übertreffen diesen Wert. Obere Grenze des äußeren Farbbands."><span class="m-label">P95 Ende</span><span class="m-value up">{fmtEur(cbResult.stats.p95_end)}</span></div>
        <div class="metric" title="Arithmetischer Mittelwert aller simulierten Endwerte. Durch seltene Extrem-Gewinne oft leicht über dem Median — theoretisch fairer Erwartungswert, aber kein typisches Ergebnis."><span class="m-label">Erwartet</span><span class="m-value">{fmtEur(cbResult.stats.expected_end)}</span></div>
        <div class="metric" title="VaR (95 %, Horizont): Verlust, der mit 95 % Wahrscheinlichkeit nicht überschritten wird. Berechnung: Start − P5. Negativ = du liegst sogar im schlechtesten Fünftel im Plus."><span class="m-label">VaR 95 %</span><span class="m-value {colorClass(-cbResult.stats.var_95_eur)}">{fmtEur(-cbResult.stats.var_95_eur)}</span></div>
        <div class="metric" title="CVaR / Expected Shortfall (95 %): Durchschnittlicher Verlust in den schlimmsten 5 % aller Szenarien — geht über den VaR hinaus und misst die echte Verlusttiefe im Tail. CVaR ≥ VaR."><span class="m-label">CVaR 95 %</span><span class="m-value {colorClass(-cbResult.stats.cvar_95_eur)}">{fmtEur(-cbResult.stats.cvar_95_eur)}</span></div>
        <div class="metric" title="Prozentuale Veränderung: (Median Ende − Start nach Schock) / Start nach Schock."><span class="m-label">Δ Median</span><span class="m-value {colorClass(cbResult.stats.median_end - cbResult.stats.start_value)}">{pct(((cbResult.stats.median_end / Math.max(1e-9, cbResult.stats.start_value)) - 1) * 100)}</span></div>
        <div class="metric" title="Anzahl simulierter Pfade × Handelstage Horizont. Mehr Pfade → stabilere Perzentile."><span class="m-label">Pfade × Tage</span><span class="m-value">{cbResult.stats.n_paths.toLocaleString("de-DE")} × {cbResult.stats.horizon_days}</span></div>
        <div class="metric" title="Welche Inputs in diese Sim eingeflossen sind: Initial-Schock, Szenarien (zeitvariable Drift), Analyst-Gewicht."><span class="m-label">Aktive Inputs</span><span class="m-value">
          {[
            Object.keys(cbResult.shocks).length > 0 ? "Schock" : null,
            (cbResult.scenarios?.length ?? 0) > 0 ? `${cbResult.scenarios?.length} Szenario` : null,
            (cbResult.analyst_weight ?? 0) > 0 ? `Analyst ${Math.round((cbResult.analyst_weight ?? 0) * 100)}%` : null,
          ].filter(Boolean).join(" · ") || "keine"}
        </span></div>
      </div>
      {#if cbResult.analyst_growth_used && Object.keys(cbResult.analyst_growth_used).length > 0}
        <p class="hint">
          Analyst-μ angewendet auf:
          {Object.entries(cbResult.analyst_growth_used).map(([sid, pct]) => {
            const s = store.getStock(sid);
            return `${s?.ticker ?? sid} (${(pct as number) >= 0 ? "+" : ""}${(pct as number).toFixed(1)}% p.a.)`;
          }).join(", ")}
        </p>
      {/if}
      {#if cbResult.missing_tickers.length}
        <p class="hint">Ohne Historie: {cbResult.missing_tickers.join(", ")}</p>
      {/if}
      {#if cbResult.stock_overrides && Object.keys(cbResult.stock_overrides).length}
        <p class="hint">
          Aktien-Override: {Object.entries(cbResult.stock_overrides).map(([sid, mode]) => {
            const s = store.getStock(sid);
            return `${s?.ticker ?? sid} → ${mode}`;
          }).join(", ")}
        </p>
      {/if}
    {/if}
  {/if}

  {#if mcResult && simType === "montecarlo"}
    {#if mcResult.dates.length === 0}
      <p class="empty">Keine Daten ({mcResult.error ?? "—"}).</p>
    {:else}
      <ForecastChart
        dates={mcResult.dates}
        bands={mcResult.bands}
        sample_paths={mcResult.sample_paths}
        slot_median_paths={mcResult.slot_median_paths ?? []}
        slot_labels={lastRunSlotLabels}
      />
      <div class="metrics">
        <div class="metric" title="Portfoliowert zu Simulationsbeginn (heute)."><span class="m-label">Start (heute)</span><span class="m-value">{fmtEur(mcResult.stats.start_value)}</span></div>
        <div class="metric" title="5. Perzentil am Horizont-Ende: In 5 % der simulierten Szenarien liegt der Endwert darunter. Untere Grenze des äußeren Farbbands im Chart."><span class="m-label">P5 Ende</span><span class="m-value down">{fmtEur(mcResult.stats.p5_end)}</span></div>
        <div class="metric" title="{mcResult.n_slots_used ? 'Pool-Median: Median über alle Modell-Slots gepooled — breite Bänder enthalten auch Modellunsicherheit.' : 'Median: 50 % der Pfade enden über, 50 % unter diesem Wert. Die grüne Linie im Chart. Robuster als der Erwartungswert.'}"><span class="m-label">{mcResult.n_slots_used ? "Pool-Median" : "Median Ende"}</span><span class="m-value">{fmtEur(mcResult.stats.median_end)}</span></div>
        <div class="metric" title="95. Perzentil am Horizont-Ende: Nur 5 % der Szenarien übertreffen diesen Wert. Obere Grenze des äußeren Farbbands."><span class="m-label">P95 Ende</span><span class="m-value up">{fmtEur(mcResult.stats.p95_end)}</span></div>
        <div class="metric" title="Arithmetischer Mittelwert aller simulierten Endwerte. Durch seltene Extrem-Gewinne oft leicht über dem Median — theoretisch fairer Erwartungswert, aber kein typisches Ergebnis."><span class="m-label">Erwartet</span><span class="m-value">{fmtEur(mcResult.stats.expected_end)}</span></div>
        <div class="metric" title="VaR (95 %, Horizont): Verlust, der mit 95 % Wahrscheinlichkeit nicht überschritten wird. Berechnung: Start − P5. Negativ = du liegst sogar im schlechtesten Fünftel im Plus."><span class="m-label">VaR 95 %</span><span class="m-value {colorClass(-mcResult.stats.var_95_eur)}">{fmtEur(-mcResult.stats.var_95_eur)}</span></div>
        <div class="metric" title="CVaR / Expected Shortfall (95 %): Durchschnittlicher Verlust in den schlimmsten 5 % aller Szenarien — geht über den VaR hinaus und misst die echte Verlusttiefe im Tail. CVaR ≥ VaR."><span class="m-label">CVaR 95 %</span><span class="m-value {colorClass(-mcResult.stats.cvar_95_eur)}">{fmtEur(-mcResult.stats.cvar_95_eur)}</span></div>
        <div class="metric" title="Prozentuale Veränderung: (Median Ende − Start) / Start."><span class="m-label">Δ Median</span><span class="m-value {colorClass(mcResult.stats.median_end - mcResult.stats.start_value)}">{pct(((mcResult.stats.median_end / Math.max(1e-9, mcResult.stats.start_value)) - 1) * 100)}</span></div>
        <div class="metric" title="Anzahl simulierter Pfade × Handelstage Horizont. Mehr Pfade → stabilere Perzentile."><span class="m-label">Pfade × Tage</span><span class="m-value">{mcResult.stats.n_paths.toLocaleString("de-DE")} × {mcResult.stats.horizon_days}</span></div>
        <div class="metric" title="{mcResult.n_slots_used ? 'Multi-Slot-Modus: N verschiedene Modelle wurden parallel gerechnet, ihre Pfade zu einem Pool zusammengeführt. Bänder enthalten so auch Modellunsicherheit.' : 'Handelstage historischer Kursdaten, aus denen μ (Drift) und Kovarianzmatrix (Korrelationen/Volatilität) geschätzt wurden.'}"><span class="m-label">{mcResult.n_slots_used ? "Slots" : "Historie"}</span><span class="m-value">{mcResult.n_slots_used ? `${mcResult.n_slots_used} × Pool` : `${mcResult.stats.n_history_days} d`}</span></div>
      </div>
      {#if mcResult.n_slots_used}
        <div class="slot-stats">
          <span class="slot-stats-head">Slot-Mediane (Ende):</span>
          {#each mcResult.slot_median_ends ?? [] as median, i (i)}
            <span class="slot-pill" style:--c={SLOT_COLORS[i]}>
              <span class="slot-pill-dot"></span>
              {lastRunSlotLabels[i] ?? `Slot ${i + 1}`}: {fmtEur(median)}
            </span>
          {/each}
        </div>
      {/if}
      {#if mcResult.missing_tickers.length}
        <p class="hint">Ohne Historie: {mcResult.missing_tickers.join(", ")}</p>
      {/if}
      {#if mcResult.stock_overrides && Object.keys(mcResult.stock_overrides).length}
        <p class="hint">
          Aktien-Override: {Object.entries(mcResult.stock_overrides).map(([sid, mode]) => {
            const s = store.getStock(sid);
            return `${s?.ticker ?? sid} → ${mode}`;
          }).join(", ")}
        </p>
      {/if}
    {/if}
  {/if}

  {#if result && simType === "historical"}
    {#if result.values_eur.length === 0}
      <p class="empty">Keine Daten in diesem Zeitfenster (Auswahl leer oder keine Historie).</p>
    {:else}
      <HistoricalChart dates={result.dates} values={result.values_eur} />
      <div class="metrics">
        <div class="metric" title="Portfoliowert am ersten Tag des betrachteten Fensters.">
          <span class="m-label">Start</span>
          <span class="m-value">{fmtEur(result.metrics.start_value)}</span>
        </div>
        <div class="metric" title="Portfoliowert am letzten verfügbaren Handelstag im Fenster.">
          <span class="m-label">Ende</span>
          <span class="m-value">{fmtEur(result.metrics.end_value)}</span>
        </div>
        <div class="metric" title="Gesamtrendite über den gesamten betrachteten Zeitraum: (Ende − Start) / Start.">
          <span class="m-label">Total</span>
          <span class="m-value {colorClass(result.metrics.total_return_pct)}">{pct(result.metrics.total_return_pct)}</span>
        </div>
        <div class="metric" title="Annualisierte Rendite (CAGR): geometrisches Wachstum pro Jahr, das den gleichen Gesamtertrag ergibt wie der betrachtete Zeitraum.">
          <span class="m-label">p.a.</span>
          <span class="m-value {colorClass(result.metrics.annualized_return_pct)}">{pct(result.metrics.annualized_return_pct)}</span>
        </div>
        <div class="metric" title="Annualisierte Volatilität: Standardabweichung der täglichen log-Renditen × √252. Misst die durchschnittliche Schwankungsbreite pro Jahr.">
          <span class="m-label">Vol p.a.</span>
          <span class="m-value">{pct(result.metrics.volatility_pct)}</span>
        </div>
        <div class="metric" title="Maximum Drawdown: größter prozentualer Rückgang vom Hochpunkt bis zum nachfolgenden Tief im Beobachtungszeitraum — Worst-Case-Verlust aus historischer Sicht.">
          <span class="m-label">Max DD</span>
          <span class="m-value {colorClass(result.metrics.max_drawdown_pct)}">{pct(result.metrics.max_drawdown_pct)}</span>
        </div>
        <div class="metric" title="Anzahl der Handelstage im betrachteten Fenster.">
          <span class="m-label">Tage</span>
          <span class="m-value">{result.metrics.days}</span>
        </div>
      </div>
      {#if result.missing_tickers.length}
        <p class="hint">Ohne Historie: {result.missing_tickers.join(", ")}</p>
      {/if}
    {/if}
  {/if}
</section>

<style>
  .sim {
    background: #161a21;
    border: 1px solid #2a2e36;
    border-radius: 8px;
    padding: 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
  }
  header {
    display: flex;
    align-items: baseline;
    gap: 0.75rem;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
    color: #a8b0bb;
    font-weight: 500;
  }
  .muted {
    color: #7a818a;
    font-size: 0.8rem;
  }
  .control-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
  }
  .tabs {
    display: inline-flex;
    background: #11141a;
    padding: 0.2rem;
    border-radius: 6px;
    gap: 0.1rem;
  }
  .tabs button {
    background: none;
    border: none;
    color: #a8b0bb;
    padding: 0.3rem 0.7rem;
    border-radius: 4px;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .tabs button:hover:not(:disabled) {
    background: #1c2129;
    color: #e6e6e6;
  }
  .tabs button.active {
    background: #1d4ed8;
    color: #fff;
  }
  .tabs button:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }
  .window {
    color: #7a818a;
    font-size: 0.85rem;
    display: flex;
    align-items: center;
    gap: 0.35rem;
  }
  .window select {
    background: #11141a;
    color: #e6e6e6;
    border: 1px solid #2a2e36;
    border-radius: 4px;
    padding: 0.25rem 0.4rem;
    font-size: 0.85rem;
  }
  .run {
    margin-left: auto;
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
    cursor: not-allowed;
  }
  .choices {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
    padding: 0.4rem 0.6rem;
    background: #11141a;
    border-radius: 5px;
    max-height: 8rem;
    overflow-y: auto;
  }
  .choice {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.85rem;
    color: #e6e6e6;
    cursor: pointer;
  }
  .choice.indent {
    padding-left: 1.2rem;
  }
  .ticker {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    color: #66d9a8;
    margin-right: 0.4rem;
  }
  .group-head {
    color: #a8b0bb;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    display: flex;
    align-items: center;
    gap: 0.4rem;
    margin-top: 0.25rem;
  }
  .dot {
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    display: inline-block;
  }
  .count {
    color: #7a818a;
    font-size: 0.75rem;
  }
  .empty {
    color: #6b7280;
    margin: 0.5rem 0;
    font-size: 0.85rem;
    font-style: italic;
  }
  .err {
    background: #3a1f23;
    color: #ff8a8a;
    border: 1px solid #5a2a30;
    padding: 0.4rem 0.6rem;
    border-radius: 5px;
    font-size: 0.85rem;
  }
  .metrics {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(7rem, 1fr));
    gap: 0.4rem;
  }
  .metric {
    display: flex;
    flex-direction: column;
    gap: 0.1rem;
    background: #11141a;
    padding: 0.4rem 0.55rem;
    border-radius: 5px;
  }
  .m-label {
    color: #7a818a;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .m-value {
    color: #e6e6e6;
    font-size: 0.95rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }
  .m-value.up {
    color: #66d9a8;
  }
  .m-value.down {
    color: #ff8a8a;
  }
  .hint {
    color: #7a818a;
    font-size: 0.8rem;
    margin: 0;
  }
  .scenario-picker {
    background: #11141a;
    border-radius: 5px;
    padding: 0.5rem 0.6rem;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .picker-head {
    color: #a8b0bb;
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .sc-row {
    display: grid;
    grid-template-columns: minmax(10rem, 1.3fr) minmax(8rem, 1.7fr) auto auto auto;
    gap: 0.45rem;
    align-items: center;
    padding: 0.4rem 0.5rem;
    background: #161a21;
    border: 1px solid #2a2e36;
    border-radius: 5px;
    opacity: 0.6;
  }
  .sc-row.active {
    opacity: 1;
    border-color: #3b82f6;
  }
  .sc-row .check {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    color: #e6e6e6;
    font-size: 0.88rem;
    cursor: pointer;
  }
  .sc-row .check .dot {
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
  }
  .sc-row .shock-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem;
  }
  .sc-row .chip {
    display: inline-flex;
    padding: 0.05rem 0.4rem;
    background: #11141a;
    border-radius: 999px;
    font-size: 0.72rem;
    font-variant-numeric: tabular-nums;
  }
  .sc-row .chip.up { color: #66d9a8; }
  .sc-row .chip.down { color: #ff8a8a; }
  .sc-row .param {
    display: flex;
    align-items: center;
    gap: 0.2rem;
    font-size: 0.75rem;
    color: #7a818a;
  }
  .sc-row .param input {
    width: 3.5rem;
    background: #0f1115;
    border: 1px solid #2a2e36;
    color: #e6e6e6;
    border-radius: 3px;
    padding: 0.15rem 0.3rem;
    font-size: 0.85rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .sc-row .param input:focus {
    outline: none;
    border-color: #3b82f6;
  }
  .sc-row .param input:disabled {
    opacity: 0.4;
  }
  .sc-row .param .unit {
    color: #6b7280;
  }
  @media (max-width: 720px) {
    .sc-row {
      grid-template-columns: 1fr 1fr;
    }
    .sc-row .check, .sc-row .shock-chips {
      grid-column: 1 / -1;
    }
  }

  /* Combined-Toggle-Sektionen */
  .combined-toggles {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  .cb-section {
    background: #11141a;
    border: 1px solid #2a2e36;
    border-radius: 6px;
    padding: 0.5rem 0.65rem;
    opacity: 0.65;
  }
  .cb-section.on {
    opacity: 1;
    border-color: #3b82f6;
  }
  .cb-head {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    cursor: pointer;
    color: #e6e6e6;
    font-size: 0.9rem;
    font-weight: 500;
  }
  .cb-body {
    margin-top: 0.5rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    align-items: center;
  }
  .analyst-body {
    flex-direction: column;
    align-items: stretch;
  }
  .model-body {
    flex-direction: column;
    align-items: stretch;
    gap: 0.5rem;
  }
  .mode-switch {
    display: inline-flex;
    background: #0a0c10;
    padding: 0.15rem;
    border-radius: 6px;
    gap: 0.1rem;
    align-self: flex-start;
  }
  .mode-switch button {
    background: none;
    border: none;
    color: #a8b0bb;
    padding: 0.25rem 0.7rem;
    border-radius: 4px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .mode-switch button:hover:not(.active) {
    background: #1c2129;
    color: #e6e6e6;
  }
  .mode-switch button.active {
    background: #1d4ed8;
    color: #fff;
  }
  .ms-hint {
    color: #7a818a;
    font-size: 0.78rem;
    margin: 0;
    font-style: italic;
  }
  .slots {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
    gap: 0.5rem;
  }
  .slot-card {
    background: #0f1115;
    border: 1px solid #2a2e36;
    border-left: 3px solid var(--slot-c);
    border-radius: 5px;
    padding: 0.4rem 0.5rem;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    opacity: 0.6;
  }
  .slot-card.active {
    opacity: 1;
  }
  .slot-card header {
    display: flex;
    align-items: center;
    gap: 0.4rem;
  }
  .slot-label-input {
    flex: 1;
    background: #0f1115;
    border: 1px solid #2a2e36;
    color: #e6e6e6;
    border-radius: 3px;
    padding: 0.2rem 0.4rem;
    font-size: 0.85rem;
  }
  .slot-label-input:focus { outline: none; border-color: var(--slot-c); }
  .slot-label-input:disabled { color: #6b7280; }
  .slot-dot {
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    background: var(--slot-c);
  }
  .slot-stats {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
    align-items: center;
    padding: 0.4rem 0.55rem;
    background: #11141a;
    border-radius: 5px;
    font-size: 0.8rem;
  }
  .slot-stats-head {
    color: #a8b0bb;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .slot-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.1rem 0.55rem;
    background: #0f1115;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    color: #e6e6e6;
  }
  .slot-pill-dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: var(--c);
  }
  .cb-section.dimmed .cb-head {
    color: #6b7280;
    cursor: not-allowed;
  }
  .analyst-body .param {
    display: grid;
    grid-template-columns: auto 1fr 4rem auto;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.85rem;
    color: #a8b0bb;
  }
  .analyst-body input[type="range"] {
    accent-color: #3b82f6;
  }
  .analyst-body .num {
    background: #0f1115;
    border: 1px solid #2a2e36;
    color: #e6e6e6;
    border-radius: 3px;
    padding: 0.2rem 0.35rem;
    font-size: 0.85rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .analyst-body .unit {
    color: #6b7280;
  }

  .shocks-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
    padding: 0.45rem 0.6rem;
    background: #2a1f0a;
    border: 1px solid #5a3f10;
    border-radius: 5px;
    font-size: 0.82rem;
  }
  .shocks-summary.empty {
    background: #11141a;
    border-color: #2a2e36;
  }
  .shocks-summary .label {
    color: #fbbf24;
    font-weight: 500;
  }
  .shocks-summary .chip {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.1rem 0.5rem;
    background: #11141a;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    color: #e6e6e6;
  }
  .shocks-summary .chip.up { color: #66d9a8; }
  .shocks-summary .chip.down { color: #ff8a8a; }
  .shocks-summary .chip .dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
  }
</style>
