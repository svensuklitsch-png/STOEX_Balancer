<script lang="ts">
  import type {
    ModelChoice,
    DriftMode,
    DistributionMode,
    VolatilityMode,
  } from "./types";
  import {
    IMPLEMENTED_DRIFT,
    IMPLEMENTED_DISTRIBUTION,
    IMPLEMENTED_VOLATILITY,
  } from "./types";

  /** Komponente bindet den Choice direkt — der Aufrufer hält den State. */
  let { choice = $bindable() }: { choice: ModelChoice } = $props();

  let paramsOpen = $state(false);

  type ModeOption<T extends string> = {
    value: T;
    label: string;
    /** Kurz: einzeiliger Tooltip im Dropdown. */
    tip: string;
    /** Lang: Erklärung im Hinweisblock unter den Selects. 1–2 Sätze. */
    description: string;
  };

  const DRIFT_OPTIONS: ModeOption<DriftMode>[] = [
    {
      value: "historical",
      label: "Historisch",
      tip: "μ = Mittel der log-Renditen aus der Historie.",
      description:
        "Drift = Mittelwert der täglichen log-Renditen aus dem History-Fenster (default 5 J). " +
        "Status Quo. Reagiert nicht auf aktuelle Bewertung — kann nach Boom-Phasen zu optimistisch sein.",
    },
    {
      value: "analyst",
      label: "Analyst (rein)",
      tip: "μ = Ø Analystenschätzung pro Aktie (Aktien ohne Schätzung bleiben historisch).",
      description:
        "Drift = Ø der eingetragenen Analystenschätzungen pro Aktie, konvertiert in tägliche log-Rendite. " +
        "Aktien ohne Schätzung fallen automatisch auf das historische μ zurück.",
    },
    {
      value: "analyst_blend",
      label: "Analyst-Blend",
      tip: "(1−w)·historisch + w·analyst — Gewichtung im Parameter-Editor.",
      description:
        "Linearer Mix aus historischem und Analyst-Drift pro Aktie. " +
        "Bei w=0 reine Historie, bei w=1 reine Schätzung. Aktien ohne Schätzung bleiben rein historisch.",
    },
    {
      value: "capm",
      label: "CAPM (hist. β)",
      tip: "μ = rf + β·(μ_Markt − rf), β aus Cov(Asset, Markt) der Historie.",
      description:
        "Marktbasiert. β aus historischer Kovarianz zum Markt-Index der Native-Currency (USD→S&P 500, " +
        "EUR→Euro Stoxx 50, …). μ_Markt und rf gibst du als Parameter vor — viel stabiler als Drift aus Einzeltitel-Historie.",
    },
    {
      value: "capm_yahoo",
      label: "CAPM (Yahoo-β)",
      tip: "μ = rf + β_Yahoo·(μ_Markt − rf). Defensive Titel (β<1) bekommen weniger Drift, aggressive (β>1) mehr.",
      description:
        "Wie CAPM, aber β kommt direkt aus Yahoo (geglättet, 5J wöchentlich gegen S&P 500). Stabiler als " +
        "hist-β-Schätzung aus eigener Holdings-Historie. Fehlt das Yahoo-β für eine Aktie → Fallback auf hist-β. " +
        "Bedingt voherigen ↻ Fundamentals-Refresh.",
    },
    {
      value: "zero",
      label: "Null",
      tip: "μ = 0 — diagnostisch: nur Vol und Korrelation, kein Drift.",
      description:
        "Drift exakt 0 für alle Aktien. Nützlich zur Diagnose der reinen Risiko-Verteilung — " +
        "Median bleibt nah am Startwert, P-Bänder zeigen nur Vol- und Korrelationswirkung.",
    },
  ];

  const DISTRIBUTION_OPTIONS: ModeOption<DistributionMode>[] = [
    {
      value: "normal",
      label: "Normal",
      tip: "Z ~ N(0, I). Status Quo. Unterschätzt Tail-Risiko.",
      description:
        "Schocks sind normalverteilt. Schnell, mathematisch sauber, aber Realität hat fettere Schwänze — " +
        "extreme Tagesbewegungen (>3σ) sind in echten Märkten häufiger als hier modelliert.",
    },
    {
      value: "student_t",
      label: "Student-t",
      tip: "Fat-Tails, Parameter ν. Bei ν=5 sind 3σ-Events ~2× häufiger als unter Normal.",
      description:
        "Student-t mit ν Freiheitsgraden, standardisiert auf Varianz 1. Realistischere Krisen — " +
        "kleines ν (3–5) = sehr fette Tails, großes ν (>20) ≈ Normal. Default ν=5.",
    },
    {
      value: "bootstrap",
      label: "Bootstrap",
      tip: "Sampelt Blöcke von echten historischen Tagen — keine Verteilungsannahme.",
      description:
        "Block-Bootstrap: für jeden Pfad werden zufällige Blöcke aus den historischen Tages-Returns " +
        "aneinandergehängt. Behält Korrelationen und reale Vol-Cluster, da ganze Tage gesampled werden. " +
        "Mittelwert wird abgezogen, μ kommt separat aus dem Drift-Modell.",
    },
  ];

  const VOLATILITY_OPTIONS: ModeOption<VolatilityMode>[] = [
    {
      value: "constant",
      label: "Konstant",
      tip: "σ über Horizont konstant aus Historie. Status Quo.",
      description:
        "Volatilität konstant gleich der historischen Stdabweichung der log-Renditen. Reagiert nicht " +
        "auf jüngste Marktphase — bei aktuell ruhigem Markt eher zu konservativ, bei Krise zu optimistisch.",
    },
    {
      value: "ewma",
      label: "EWMA",
      tip: "Vol reagiert auf jüngste Tage (RiskMetrics, λ=0.94).",
      description:
        "Exponentially-Weighted Moving Average der Volatilität. σ²_t = λ·σ²_{t-1} + (1−λ)·r²_{t-1} rekursiv " +
        "aus der Historie. Die heute aktuelle EWMA-Vol wird gegen die langjährige Vol skaliert — bei aktuell " +
        "ruhigem Markt simulieren wir mit niedrigerer Vol, bei Krise mit höherer.",
    },
  ];

  const DRIFT_BY: Record<DriftMode, ModeOption<DriftMode>> =
    Object.fromEntries(DRIFT_OPTIONS.map((o) => [o.value, o])) as any;
  const DIST_BY: Record<DistributionMode, ModeOption<DistributionMode>> =
    Object.fromEntries(DISTRIBUTION_OPTIONS.map((o) => [o.value, o])) as any;
  const VOL_BY: Record<VolatilityMode, ModeOption<VolatilityMode>> =
    Object.fromEntries(VOLATILITY_OPTIONS.map((o) => [o.value, o])) as any;

  function isImpl<T extends string>(value: T, list: readonly T[]): boolean {
    return list.includes(value);
  }

  function setDrift(v: DriftMode) { choice = { ...choice, drift: v }; }
  function setDist(v: DistributionMode) { choice = { ...choice, distribution: v }; }
  function setVol(v: VolatilityMode) { choice = { ...choice, volatility: v }; }
  function setNum(field: keyof ModelChoice, value: number) {
    choice = { ...choice, [field]: value } as ModelChoice;
  }

  // Erklärungs-Block: kombiniert Beschreibung der drei aktiven Modi.
  const driftDesc = $derived(DRIFT_BY[choice.drift]?.description ?? "");
  const distDesc = $derived(DIST_BY[choice.distribution]?.description ?? "");
  const volDesc = $derived(VOL_BY[choice.volatility]?.description ?? "");

  // Welche Parameter sind relevant zur aktuellen Auswahl?
  const showAnalystWeight = $derived(choice.drift === "analyst_blend");
  const showCapm = $derived(choice.drift === "capm" || choice.drift === "capm_yahoo");
  const showStudentT = $derived(choice.distribution === "student_t");
  const showBootstrap = $derived(choice.distribution === "bootstrap");
  const showEwma = $derived(choice.volatility === "ewma");
  const anyParam = $derived(showAnalystWeight || showCapm || showStudentT || showBootstrap || showEwma);
</script>

<div class="model-selector">
  <div class="row">
    <label>
      <span class="label">Drift μ</span>
      <select value={choice.drift} onchange={(e) => setDrift((e.target as HTMLSelectElement).value as DriftMode)}>
        {#each DRIFT_OPTIONS as opt (opt.value)}
          <option value={opt.value} disabled={!isImpl(opt.value, IMPLEMENTED_DRIFT)} title={opt.tip}>
            {opt.label}{!isImpl(opt.value, IMPLEMENTED_DRIFT) ? " ⏳" : ""}
          </option>
        {/each}
      </select>
    </label>
    <label>
      <span class="label">Verteilung</span>
      <select value={choice.distribution} onchange={(e) => setDist((e.target as HTMLSelectElement).value as DistributionMode)}>
        {#each DISTRIBUTION_OPTIONS as opt (opt.value)}
          <option value={opt.value} disabled={!isImpl(opt.value, IMPLEMENTED_DISTRIBUTION)} title={opt.tip}>
            {opt.label}{!isImpl(opt.value, IMPLEMENTED_DISTRIBUTION) ? " ⏳" : ""}
          </option>
        {/each}
      </select>
    </label>
    <label>
      <span class="label">Volatilität</span>
      <select value={choice.volatility} onchange={(e) => setVol((e.target as HTMLSelectElement).value as VolatilityMode)}>
        {#each VOLATILITY_OPTIONS as opt (opt.value)}
          <option value={opt.value} disabled={!isImpl(opt.value, IMPLEMENTED_VOLATILITY)} title={opt.tip}>
            {opt.label}{!isImpl(opt.value, IMPLEMENTED_VOLATILITY) ? " ⏳" : ""}
          </option>
        {/each}
      </select>
    </label>
  </div>

  <div class="descriptions">
    <div class="desc-row"><span class="tag">Drift</span><span>{driftDesc}</span></div>
    <div class="desc-row"><span class="tag">Verteilung</span><span>{distDesc}</span></div>
    <div class="desc-row"><span class="tag">Vol</span><span>{volDesc}</span></div>
  </div>

  {#if anyParam}
    <button class="params-toggle" type="button" onclick={() => (paramsOpen = !paramsOpen)}>
      {paramsOpen ? "▾" : "▸"} Parameter
    </button>
  {/if}

  {#if paramsOpen && anyParam}
    <div class="params">
      {#if showAnalystWeight}
        <div class="param">
          <label>
            <span class="p-label">Analyst-Gewicht w</span>
            <input type="range" min="0" max="1" step="0.05"
                   value={choice.analyst_weight}
                   oninput={(e) => setNum("analyst_weight", parseFloat((e.target as HTMLInputElement).value))} />
            <span class="num">{(choice.analyst_weight * 100).toFixed(0)} %</span>
          </label>
          <p class="p-hint">
            0 % = nur Historie, 100 % = nur Analystenschätzung. Aktien ohne Schätzung bleiben unabhängig vom Wert rein historisch.
          </p>
        </div>
      {/if}

      {#if showCapm}
        <div class="param">
          <label>
            <span class="p-label">Risk-free Rate p.a.</span>
            <input type="number" step="0.005" min="-0.05" max="0.20"
                   value={choice.capm_rf}
                   oninput={(e) => setNum("capm_rf", parseFloat((e.target as HTMLInputElement).value) || 0)} />
          </label>
          <p class="p-hint">
            Risk-free Zinssatz pro Jahr (z.B. 0.02 = 2 %). Üblicherweise 10y-Bund oder ESTR-OIS — bei aktuell höheren Zinsen entsprechend hoch ansetzen.
          </p>
        </div>
        <div class="param">
          <label>
            <span class="p-label">Erwartete Marktrendite p.a.</span>
            <input type="number" step="0.005" min="-0.20" max="0.50"
                   value={choice.capm_market_return}
                   oninput={(e) => setNum("capm_market_return", parseFloat((e.target as HTMLInputElement).value) || 0)} />
          </label>
          <p class="p-hint">
            Erwartete Aktienmarkt-Rendite p.a. (z.B. 0.07 = 7 %). Üblich: 6–8 % nominal. Höher → Aktien mit β&gt;1 bekommen mehr Drift, β&lt;1 weniger.
          </p>
        </div>
        <p class="p-hint">
          {#if choice.drift === "capm_yahoo"}
            β kommt aus Yahoo (geglättet, 5J wöchentlich). Fehlt es für eine Aktie → Fallback auf hist-β gegen Markt-Index der Native-Currency.
          {:else}
            β wird automatisch aus der Historie gegen den Markt-Index der Native-Currency geschätzt (USD→^GSPC, EUR→^STOXX50E, …).
          {/if}
        </p>
      {/if}

      {#if showStudentT}
        <div class="param">
          <label>
            <span class="p-label">Freiheitsgrade ν</span>
            <input type="number" step="0.5" min="2.5" max="50"
                   value={choice.student_t_df}
                   oninput={(e) => setNum("student_t_df", parseFloat((e.target as HTMLInputElement).value) || 5)} />
          </label>
          <p class="p-hint">
            Je kleiner ν, desto fetter die Schwänze. ν=3 ≈ sehr extreme Crashes häufig; ν=5 (Default) ≈ typische Aktienmärkte; ν=30 ≈ fast Normal. Muss &gt; 2 sein (sonst unendliche Varianz).
          </p>
        </div>
      {/if}

      {#if showBootstrap}
        <div class="param">
          <label>
            <span class="p-label">Blockgröße (Tage)</span>
            <input type="number" step="1" min="1" max="60"
                   value={choice.bootstrap_block_size}
                   oninput={(e) => setNum("bootstrap_block_size", parseInt((e.target as HTMLInputElement).value) || 5)} />
          </label>
          <p class="p-hint">
            Wie viele aufeinanderfolgende Handelstage pro Block gesampled werden. 1 = i.i.d. (Korrelation nur cross-asset, nicht zeitlich). 5–20 = behält Vol-Cluster und kurzfristige Autokorrelation.
          </p>
        </div>
      {/if}

      {#if showEwma}
        <div class="param">
          <label>
            <span class="p-label">λ (Decay)</span>
            <input type="number" step="0.01" min="0.51" max="0.99"
                   value={choice.ewma_lambda}
                   oninput={(e) => setNum("ewma_lambda", parseFloat((e.target as HTMLInputElement).value) || 0.94)} />
          </label>
          <p class="p-hint">
            Wie schnell EWMA vergisst. λ=0.94 (RiskMetrics-Standard für Daily) → Halbwertszeit ~11 Tage. λ=0.97 → längeres Gedächtnis (~23 Tage). Niedrig = reaktiver, hoch = ruhiger.
          </p>
        </div>
      {/if}
    </div>
  {/if}

  {#if choice.drift === "historical" && choice.distribution === "normal" && choice.volatility === "constant"}
    <p class="default-hint">Alles auf Default — entspricht dem reinen GBM-Status-Quo.</p>
  {/if}
</div>

<style>
  .model-selector {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .row {
    display: grid;
    grid-template-columns: repeat(3, minmax(8rem, 1fr));
    gap: 0.5rem;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 0.15rem;
    font-size: 0.78rem;
    color: var(--text);
  }
  .label {
    color: var(--text-subtle);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 0.7rem;
  }
  select {
    background: var(--bg-pane);
    color: var(--text-bright);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 0.3rem 0.4rem;
    font-size: 0.85rem;
  }
  select:focus {
    outline: none;
    border-color: #3b82f6;
  }
  .descriptions {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    padding: 0.4rem 0.55rem;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    border-radius: 5px;
    font-size: 0.78rem;
    color: #c8ccd2;
    line-height: 1.4;
  }
  .desc-row {
    display: grid;
    grid-template-columns: 4rem 1fr;
    gap: 0.5rem;
    align-items: start;
  }
  .tag {
    color: var(--text-subtle);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 0.7rem;
    padding-top: 0.1rem;
  }
  .params-toggle {
    align-self: flex-start;
    background: none;
    border: 1px solid var(--border);
    color: var(--text);
    padding: 0.2rem 0.5rem;
    border-radius: 4px;
    font-size: 0.78rem;
    cursor: pointer;
  }
  .params-toggle:hover { background: var(--bg-hover); }
  .params {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
    padding: 0.5rem 0.6rem;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    border-radius: 5px;
  }
  .param {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }
  .param label {
    display: grid;
    grid-template-columns: 11rem 1fr 4rem;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.82rem;
    color: var(--text);
  }
  .p-label {
    color: var(--text-bright);
  }
  .param input[type="number"] {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.15rem 0.3rem;
    font-size: 0.85rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    grid-column: 2 / 4;
  }
  .param input[type="range"] {
    accent-color: #3b82f6;
  }
  .param .num {
    text-align: right;
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
  }
  .p-hint {
    margin: 0.1rem 0 0;
    color: var(--text-subtle);
    font-size: 0.75rem;
    line-height: 1.4;
    padding-left: 11.5rem;
  }
  .default-hint {
    color: var(--text-subtle);
    font-size: 0.78rem;
    margin: 0;
    font-style: italic;
  }
  @media (max-width: 720px) {
    .row { grid-template-columns: 1fr; }
    .param label { grid-template-columns: 1fr; }
    .param input[type="number"] { grid-column: 1; }
    .p-hint { padding-left: 0; }
  }
</style>
