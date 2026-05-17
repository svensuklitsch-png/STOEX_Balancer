<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import { api } from "./lib/api";
  import { fmtEur } from "./lib/format";
  import HistoricalChart from "./HistoricalChart.svelte";
  import ForecastChart from "./ForecastChart.svelte";
  import ModelSelector from "./ModelSelector.svelte";
  import HelpModal from "./HelpModal.svelte";

  let helpOpen = $state(false);
  let helpTab = $state<"historisch" | "montecarlo" | "szenario" | "modelle">("historisch");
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
    <button class="help-btn" onclick={() => (helpOpen = true)} title="Hilfe zur Simulation">?</button>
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

<HelpModal bind:open={helpOpen} title="Simulation — Hilfe">
  {#snippet children()}
    <div class="sim-help">

      <div class="sh-tabs">
        {#each [
          { id: "historisch",  label: "Historisch"   },
          { id: "montecarlo", label: "Monte Carlo"  },
          { id: "szenario",   label: "Szenarien"    },
          { id: "modelle",    label: "Modelle"      },
        ] as t}
          <button
            class:sh-active={helpTab === t.id}
            onclick={() => (helpTab = t.id as typeof helpTab)}
          >{t.label}</button>
        {/each}
      </div>

      {#if helpTab === "historisch"}
        <div class="sh-section">
          <h3>Was zeigt die historische Simulation?</h3>
          <p>
            Die reale Entwicklung deines Portfolios anhand echter Kursdaten — kein Modell, keine
            Prognose. Ideal um vergangene Krisen zu verstehen und die eigene Verlusttoleranz zu
            kalibrieren.
          </p>
          <div class="sh-example">
            <div class="sh-ex-title">Beispiel: Portfolio mit 10 Apple + 5 MSCI World ETF</div>
            <div class="sh-timeline">
              <div class="sh-tl-row">
                <span class="sh-tl-date">Jan 2020</span>
                <span class="sh-tl-val">€ 65.000</span>
                <span class="sh-tl-desc">Ausgangswert</span>
              </div>
              <div class="sh-tl-row bad">
                <span class="sh-tl-date">Mrz 2020</span>
                <span class="sh-tl-val">€ 44.000</span>
                <span class="sh-tl-desc">Corona-Crash — Max Drawdown <strong>−32 %</strong></span>
              </div>
              <div class="sh-tl-row good">
                <span class="sh-tl-date">Dez 2021</span>
                <span class="sh-tl-val">€ 98.000</span>
                <span class="sh-tl-desc">Erholung — Total Return <strong>+51 %</strong></span>
              </div>
            </div>
          </div>
          <div class="sh-metric-list">
            <div class="sh-metric"><span class="sh-mname">Max Drawdown</span><span class="sh-mdesc">Tiefster Punkt gemessen vom vorherigen Hochpunkt — zeigt wie viel du im schlimmsten Fall zwischenzeitlich verloren hättest</span></div>
            <div class="sh-metric"><span class="sh-mname">Ann. Rendite</span><span class="sh-mdesc">Durchschnittliche Jahresrendite über den Betrachtungszeitraum, geometrisch berechnet</span></div>
            <div class="sh-metric"><span class="sh-mname">Volatilität</span><span class="sh-mdesc">Annualisierte Standardabweichung der Tagesrenditen — je höher, desto stärkere Schwankungen</span></div>
          </div>
        </div>

      {:else if helpTab === "montecarlo"}
        <div class="sh-section">
          <h3>Wie funktioniert Monte Carlo?</h3>
          <p>
            Das Modell schätzt aus der historischen Renditeverteilung deiner Aktien (μ, σ,
            Korrelationen) tausende zufällige Zukunftspfade. Der Chart zeigt keine Prognose,
            sondern eine <em>Wahrscheinlichkeitsverteilung</em> von Szenarien.
          </p>
          <div class="sh-example">
            <div class="sh-ex-title">Beispiel: Portfolio heute € 80.000, Horizont 3 Jahre, 5.000 Pfade</div>
            <div class="sh-band-list">
              <div class="sh-band"><span class="sh-band-label p95">P95</span><span class="sh-band-val">€ 145.000</span><span class="sh-band-desc">Nur in den besten 5 % der Szenarien</span></div>
              <div class="sh-band"><span class="sh-band-label p75">P75</span><span class="sh-band-val">€ 122.000</span><span class="sh-band-desc">Oberer "normaler" Bereich</span></div>
              <div class="sh-band"><span class="sh-band-label p50">Median</span><span class="sh-band-val">€ 97.000</span><span class="sh-band-desc">Hälfte der Szenarien besser, Hälfte schlechter</span></div>
              <div class="sh-band"><span class="sh-band-label p25">P25</span><span class="sh-band-val">€ 76.000</span><span class="sh-band-desc">Unterer "normaler" Bereich</span></div>
              <div class="sh-band bad"><span class="sh-band-label p5">P5</span><span class="sh-band-val">€ 58.000</span><span class="sh-band-desc">Schlimmste 5 % — VaR-Grenze</span></div>
            </div>
          </div>
          <div class="sh-metric-list">
            <div class="sh-metric"><span class="sh-mname">VaR 95 %</span><span class="sh-mdesc">Value at Risk: In den schlimmsten 5 % der Simulationen verlierst du mehr als diesen Betrag. Hier: Start € 80.000 − P5 € 58.000 = <strong>VaR € 22.000</strong></span></div>
            <div class="sh-metric"><span class="sh-mname">CVaR 95 %</span><span class="sh-mdesc">Expected Shortfall: Durchschnittlicher Verlust <em>innerhalb</em> der schlimmsten 5 % — immer größer als VaR, zeigt wie tief es wirklich gehen kann</span></div>
          </div>
        </div>

      {:else if helpTab === "szenario"}
        <div class="sh-section">
          <h3>Was bringen Szenarien?</h3>
          <p>
            Du legst eine zeitvariable Krisendrift an — z. B. "Tech-Crash in 6 Monaten" — und
            siehst konkret wie dein Portfolio reagiert. Szenarien überlagern die MC-Simulation
            als zusätzliche Drift-Komponente.
          </p>
          <div class="sh-example">
            <div class="sh-ex-title">Beispiel: Portfolio € 80.000, Horizon 3J — mit und ohne Krise 2008-Szenario</div>
            <div class="sh-compare">
              <div class="sh-cmp-row">
                <span class="sh-cmp-label">Ohne Szenario</span>
                <span class="sh-cmp-median">Median € 97.000</span>
                <span class="sh-cmp-desc">Basis-MC-Ergebnis</span>
              </div>
              <div class="sh-cmp-row bad">
                <span class="sh-cmp-label">Krise 2008 (−35 %, 180 Tage, Start nach 6 Mon.)</span>
                <span class="sh-cmp-median">Median € 61.000</span>
                <span class="sh-cmp-desc">−€ 36.000 durch die Krise</span>
              </div>
              <div class="sh-cmp-row ok">
                <span class="sh-cmp-label">+ Gold im Portfolio (ρ = −0.12)</span>
                <span class="sh-cmp-median">Median € 74.000</span>
                <span class="sh-cmp-desc">Diversifikation puffert +€ 13.000</span>
              </div>
            </div>
          </div>
          <p>
            Szenarien speicherst du im Workspace unter "Szenarien…". Du kannst Startzeit,
            Dauer und Intensität pro Szenario einstellen.
          </p>
        </div>

      {:else}
        <div class="sh-section">
          <h3>Welches Modell passt wann?</h3>
          <p>Im Monte-Carlo- und Combined-Tab kannst du drei Achsen unabhängig wählen:</p>

          <div class="sh-model-group">
            <div class="sh-mg-title">Drift — woher kommt die erwartete Rendite?</div>
            <div class="sh-model-row"><span class="sh-mkey">Historisch</span><span class="sh-mval">Schätzt μ direkt aus den vergangenen Renditen — solide Baseline</span></div>
            <div class="sh-model-row"><span class="sh-mkey">CAPM</span><span class="sh-mval">Rendite = rf + β × Marktprämie — sinnvoll wenn du dem Marktmodell vertraust</span></div>
            <div class="sh-model-row"><span class="sh-mkey">Analyst-Blend</span><span class="sh-mval">Mischt historische Drift mit deinen eingetragenen Wachstumsschätzungen — Gewichtung einstellbar</span></div>
            <div class="sh-model-row"><span class="sh-mkey">Zero-Drift</span><span class="sh-mval">μ = 0, nur Volatilität wirkt — konservativste Annahme</span></div>
          </div>

          <div class="sh-model-group">
            <div class="sh-mg-title">Verteilung — wie sehen die Zufallsschocks aus?</div>
            <div class="sh-model-row"><span class="sh-mkey">Normal</span><span class="sh-mval">Standardannahme — Extremereignisse werden unterschätzt</span></div>
            <div class="sh-model-row"><span class="sh-mkey">Student-t</span><span class="sh-mval">Dickere Enden — mehr Crash-Szenarien als Normal, realistischer für Aktien</span></div>
            <div class="sh-model-row"><span class="sh-mkey">Bootstrap</span><span class="sh-mval">Zieht echte Renditetage aus der Historie — keine Verteilungsannahme nötig</span></div>
          </div>

          <div class="sh-model-group">
            <div class="sh-mg-title">Volatilität — konstant oder zeitvariabel?</div>
            <div class="sh-model-row"><span class="sh-mkey">Konstant</span><span class="sh-mval">σ aus dem gesamten Historien-Fenster — einfach, aber ignoriert Regime-Wechsel</span></div>
            <div class="sh-model-row"><span class="sh-mkey">EWMA</span><span class="sh-mval">Exponentially Weighted — jüngere Renditen zählen mehr, passt sich aktueller Marktlage an</span></div>
          </div>

          <p class="sh-note">
            Modellvergleich: Aktiviere "Modelle vergleichen" um bis zu 4 Konfigurationen
            gleichzeitig zu simulieren. Die Bänder werden breiter — sie zeigen dann auch die
            <strong>Modellunsicherheit</strong>, nicht nur die Marktunsicherheit.
          </p>
        </div>
      {/if}

    </div>
  {/snippet}
</HelpModal>

<style>
  .sim {
    background: var(--bg-card);
    border: 1px solid var(--border);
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
  .help-btn {
    background: none;
    border: 1px solid var(--border);
    border-radius: 50%;
    color: var(--text-muted);
    width: 1.55rem;
    height: 1.55rem;
    font-size: 0.82rem;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    margin-left: auto;
    flex-shrink: 0;
  }
  .help-btn:hover { background: var(--bg-hover); color: var(--text-head); border-color: var(--border-strong); }

  /* Sim-Help Modal-Inhalt */
  :global(.sim-help) {
    display: flex;
    flex-direction: column;
    gap: 0;
    font-size: 0.84rem;
    color: var(--text);
    line-height: 1.6;
  }
  :global(.sh-tabs) {
    display: flex;
    gap: 0.1rem;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 0.15rem;
    margin-bottom: 1rem;
  }
  :global(.sh-tabs button) {
    background: none;
    border: none;
    color: var(--text-subtle);
    padding: 0.3rem 0.75rem;
    border-radius: 4px;
    font-size: 0.8rem;
    cursor: pointer;
    font-weight: 500;
  }
  :global(.sh-tabs button:hover:not(.sh-active)) { background: var(--bg-hover); color: var(--text-head); }
  :global(.sh-tabs button.sh-active) { background: #1d4ed8; color: #fff; }

  :global(.sh-section) { display: flex; flex-direction: column; gap: 0.75rem; }
  :global(.sh-section h3) { margin: 0; font-size: 0.88rem; color: var(--text-head); font-weight: 600; }
  :global(.sh-section p) { margin: 0; }
  :global(.sh-section em) { color: #fbbf24; font-style: normal; }
  :global(.sh-section strong) { color: var(--text-head); }

  :global(.sh-example) {
    background: var(--bg-base);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 0.7rem 0.85rem;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  :global(.sh-ex-title) { font-size: 0.76rem; color: var(--text-muted); font-style: italic; }

  :global(.sh-timeline) { display: flex; flex-direction: column; gap: 0.25rem; }
  :global(.sh-tl-row) {
    display: grid;
    grid-template-columns: 70px 80px 1fr;
    gap: 0.5rem;
    align-items: baseline;
    font-size: 0.8rem;
    padding: 0.2rem 0.4rem;
    border-radius: 4px;
  }
  :global(.sh-tl-row.bad)  { background: var(--danger-subtle); }
  :global(.sh-tl-row.good) { background: var(--success-subtle); }
  :global(.sh-tl-date) { color: var(--text-muted); }
  :global(.sh-tl-val)  { color: var(--text-bright); font-weight: 700; font-family: monospace; }
  :global(.sh-tl-desc) { color: var(--text-sec); }

  :global(.sh-band-list) { display: flex; flex-direction: column; gap: 0.2rem; }
  :global(.sh-band) {
    display: grid;
    grid-template-columns: 56px 90px 1fr;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.8rem;
    padding: 0.2rem 0.4rem;
    border-radius: 4px;
  }
  :global(.sh-band.bad) { background: var(--danger-subtle); }
  :global(.sh-band-label) { font-family: monospace; font-weight: 700; font-size: 0.75rem; }
  :global(.sh-band-label.p95) { color: #34d399; }
  :global(.sh-band-label.p75) { color: #6ee7b7; }
  :global(.sh-band-label.p50) { color: #fbbf24; }
  :global(.sh-band-label.p25) { color: #f97316; }
  :global(.sh-band-label.p5)  { color: #f87171; }
  :global(.sh-band-val)  { color: var(--text-bright); font-weight: 700; }
  :global(.sh-band-desc) { color: var(--text-sec); }

  :global(.sh-metric-list) { display: flex; flex-direction: column; gap: 0.35rem; }
  :global(.sh-metric) {
    display: grid;
    grid-template-columns: 80px 1fr;
    gap: 0.5rem;
    font-size: 0.8rem;
    padding: 0.25rem 0.4rem;
    background: var(--bg-base);
    border-radius: 4px;
    border-left: 2px solid #1d4ed8;
  }
  :global(.sh-mname) { color: var(--text-head); font-weight: 600; }
  :global(.sh-mdesc) { color: var(--text-sec); }

  :global(.sh-compare) { display: flex; flex-direction: column; gap: 0.25rem; }
  :global(.sh-cmp-row) {
    display: grid;
    grid-template-columns: 1fr 90px 1fr;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.79rem;
    padding: 0.25rem 0.5rem;
    border-radius: 4px;
  }
  :global(.sh-cmp-row.bad) { background: var(--danger-subtle); }
  :global(.sh-cmp-row.ok)  { background: var(--success-subtle); }
  :global(.sh-cmp-label)  { color: var(--text); }
  :global(.sh-cmp-median) { color: var(--text-bright); font-weight: 700; font-family: monospace; text-align: right; }
  :global(.sh-cmp-desc)   { color: var(--text-subtle); }

  :global(.sh-model-group) {
    background: var(--bg-base);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 0.55rem 0.75rem;
    display: flex;
    flex-direction: column;
    gap: 0.3rem;
  }
  :global(.sh-mg-title) { color: var(--text-muted); font-size: 0.75rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 0.15rem; }
  :global(.sh-model-row) { display: grid; grid-template-columns: 100px 1fr; gap: 0.5rem; font-size: 0.8rem; }
  :global(.sh-mkey) { color: var(--text-head); font-weight: 600; }
  :global(.sh-mval) { color: var(--text-sec); }

  :global(.sh-note) {
    background: var(--bg-base);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 0.45rem 0.65rem;
    font-size: 0.78rem;
    color: var(--text-subtle);
  }
  h2 {
    margin: 0;
    font-size: 1rem;
    color: var(--text);
    font-weight: 500;
  }
  .muted {
    color: var(--text-subtle);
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
    background: var(--bg-input);
    padding: 0.2rem;
    border-radius: 6px;
    gap: 0.1rem;
  }
  .tabs button {
    background: none;
    border: none;
    color: var(--text);
    padding: 0.3rem 0.7rem;
    border-radius: 4px;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .tabs button:hover:not(:disabled) {
    background: var(--bg-hover);
    color: var(--text-bright);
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
    color: var(--text-subtle);
    font-size: 0.85rem;
    display: flex;
    align-items: center;
    gap: 0.35rem;
  }
  .window select {
    background: var(--bg-input);
    color: var(--text-bright);
    border: 1px solid var(--border);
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
    background: var(--bg-input);
    border-radius: 5px;
    max-height: 8rem;
    overflow-y: auto;
  }
  .choice {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    font-size: 0.85rem;
    color: var(--text-bright);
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
    color: var(--text);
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
    color: var(--text-subtle);
    font-size: 0.75rem;
  }
  .empty {
    color: var(--text-subtle);
    margin: 0.5rem 0;
    font-size: 0.85rem;
    font-style: italic;
  }
  .err {
    background: var(--danger-subtle);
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
    background: var(--bg-input);
    padding: 0.4rem 0.55rem;
    border-radius: 5px;
  }
  .m-label {
    color: var(--text-subtle);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .m-value {
    color: var(--text-bright);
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
    color: var(--text-subtle);
    font-size: 0.8rem;
    margin: 0;
  }
  .scenario-picker {
    background: var(--bg-input);
    border-radius: 5px;
    padding: 0.5rem 0.6rem;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .picker-head {
    color: var(--text);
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
    background: var(--bg-card);
    border: 1px solid var(--border);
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
    color: var(--text-bright);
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
    background: var(--bg-input);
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
    color: var(--text-subtle);
  }
  .sc-row .param input {
    width: 3.5rem;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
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
    color: var(--text-subtle);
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
    background: var(--bg-input);
    border: 1px solid var(--border);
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
    color: var(--text-bright);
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
    color: var(--text);
    padding: 0.25rem 0.7rem;
    border-radius: 4px;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .mode-switch button:hover:not(.active) {
    background: var(--bg-hover);
    color: var(--text-bright);
  }
  .mode-switch button.active {
    background: #1d4ed8;
    color: #fff;
  }
  .ms-hint {
    color: var(--text-subtle);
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
    background: var(--bg-pane);
    border: 1px solid var(--border);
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
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.2rem 0.4rem;
    font-size: 0.85rem;
  }
  .slot-label-input:focus { outline: none; border-color: var(--slot-c); }
  .slot-label-input:disabled { color: var(--text-subtle); }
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
    background: var(--bg-input);
    border-radius: 5px;
    font-size: 0.8rem;
  }
  .slot-stats-head {
    color: var(--text);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .slot-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.1rem 0.55rem;
    background: var(--bg-pane);
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    color: var(--text-bright);
  }
  .slot-pill-dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: var(--c);
  }
  .cb-section.dimmed .cb-head {
    color: var(--text-subtle);
    cursor: not-allowed;
  }
  .analyst-body .param {
    display: grid;
    grid-template-columns: auto 1fr 4rem auto;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.85rem;
    color: var(--text);
  }
  .analyst-body input[type="range"] {
    accent-color: #3b82f6;
  }
  .analyst-body .num {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.2rem 0.35rem;
    font-size: 0.85rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .analyst-body .unit {
    color: var(--text-subtle);
  }

  .shocks-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
    padding: 0.45rem 0.6rem;
    background: var(--warn-subtle);
    border: 1px solid #5a3f10;
    border-radius: 5px;
    font-size: 0.82rem;
  }
  .shocks-summary.empty {
    background: var(--bg-input);
    border-color: var(--border);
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
    background: var(--bg-input);
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    color: var(--text-bright);
  }
  .shocks-summary .chip.up { color: #66d9a8; }
  .shocks-summary .chip.down { color: #ff8a8a; }
  .shocks-summary .chip .dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
  }
</style>
