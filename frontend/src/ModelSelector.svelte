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

  type ModeOption<T extends string> = { value: T; label: string; tip: string };

  const DRIFT_OPTIONS: ModeOption<DriftMode>[] = [
    { value: "historical",    label: "Historisch",          tip: "μ = Mittel der log-Renditen der letzten N Jahre (Status Quo)." },
    { value: "analyst",       label: "Analyst (rein)",      tip: "μ = Ø Analystenschätzung pro Aktie. Aktien ohne Schätzung bleiben historisch." },
    { value: "analyst_blend", label: "Analyst-Blend",       tip: "(1−w)·historisch + w·analyst, pro Aktie." },
    { value: "capm",          label: "CAPM",                tip: "μ = rf + β·(μ_Markt − rf). Kommt in Phase 6e.2." },
    { value: "zero",          label: "Null",                tip: "μ = 0 — diagnostisch (nur Volatilität + Korrelation, kein Drift)." },
  ];
  const DISTRIBUTION_OPTIONS: ModeOption<DistributionMode>[] = [
    { value: "normal",     label: "Normal",     tip: "Z ~ N(0, I). Status Quo. Unterschätzt Tail-Risiko." },
    { value: "student_t",  label: "Student-t",  tip: "Fat-Tails. Kommt in Phase 6e.3." },
    { value: "bootstrap",  label: "Bootstrap",  tip: "Sampelt historische Tagessequenzen. Kommt in Phase 6e.3." },
  ];
  const VOLATILITY_OPTIONS: ModeOption<VolatilityMode>[] = [
    { value: "constant", label: "Konstant", tip: "Vol über Horizont konstant aus Historie. Status Quo." },
    { value: "ewma",     label: "EWMA",     tip: "Volatilität reagiert auf jüngste Tage (λ=0.94). Kommt in Phase 6e.4." },
  ];

  function isImpl<T extends string>(value: T, list: readonly T[]): boolean {
    return list.includes(value);
  }

  function setDrift(v: DriftMode) { choice = { ...choice, drift: v }; }
  function setDist(v: DistributionMode) { choice = { ...choice, distribution: v }; }
  function setVol(v: VolatilityMode) { choice = { ...choice, volatility: v }; }

  function setNum(field: keyof ModelChoice, value: number) {
    choice = { ...choice, [field]: value } as ModelChoice;
  }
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

  <button class="params-toggle" type="button" onclick={() => (paramsOpen = !paramsOpen)}>
    {paramsOpen ? "▾" : "▸"} Parameter
  </button>

  {#if paramsOpen}
    <div class="params">
      {#if choice.drift === "analyst_blend"}
        <label class="param">
          <span>Analyst-Gewicht w</span>
          <input type="range" min="0" max="1" step="0.05"
                 value={choice.analyst_weight}
                 oninput={(e) => setNum("analyst_weight", parseFloat((e.target as HTMLInputElement).value))} />
          <span class="num">{(choice.analyst_weight * 100).toFixed(0)} %</span>
        </label>
      {/if}
      {#if choice.drift === "capm"}
        <label class="param">
          <span>Risk-free p.a.</span>
          <input type="number" step="0.005" min="-0.05" max="0.20"
                 value={choice.capm_rf}
                 oninput={(e) => setNum("capm_rf", parseFloat((e.target as HTMLInputElement).value) || 0)} />
        </label>
        <label class="param">
          <span>μ_Markt p.a.</span>
          <input type="number" step="0.005" min="-0.20" max="0.50"
                 value={choice.capm_market_return}
                 oninput={(e) => setNum("capm_market_return", parseFloat((e.target as HTMLInputElement).value) || 0)} />
        </label>
      {/if}
      {#if choice.distribution === "student_t"}
        <label class="param">
          <span>Freiheitsgrade ν</span>
          <input type="number" step="0.5" min="2.5" max="50"
                 value={choice.student_t_df}
                 oninput={(e) => setNum("student_t_df", parseFloat((e.target as HTMLInputElement).value) || 5)} />
        </label>
      {/if}
      {#if choice.distribution === "bootstrap"}
        <label class="param">
          <span>Blockgröße (Tage)</span>
          <input type="number" step="1" min="1" max="60"
                 value={choice.bootstrap_block_size}
                 oninput={(e) => setNum("bootstrap_block_size", parseInt((e.target as HTMLInputElement).value) || 5)} />
        </label>
      {/if}
      {#if choice.volatility === "ewma"}
        <label class="param">
          <span>λ (Decay)</span>
          <input type="number" step="0.01" min="0.51" max="0.99"
                 value={choice.ewma_lambda}
                 oninput={(e) => setNum("ewma_lambda", parseFloat((e.target as HTMLInputElement).value) || 0.94)} />
        </label>
      {/if}
      {#if choice.drift === "historical" && choice.distribution === "normal" && choice.volatility === "constant"}
        <p class="hint">Alles auf Default — kein Modell-Override aktiv.</p>
      {/if}
    </div>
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
    color: #a8b0bb;
  }
  .label {
    color: #7a818a;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 0.7rem;
  }
  select {
    background: #0f1115;
    color: #e6e6e6;
    border: 1px solid #2a2e36;
    border-radius: 4px;
    padding: 0.3rem 0.4rem;
    font-size: 0.85rem;
  }
  select:focus {
    outline: none;
    border-color: #3b82f6;
  }
  .params-toggle {
    align-self: flex-start;
    background: none;
    border: 1px solid #2a2e36;
    color: #a8b0bb;
    padding: 0.2rem 0.5rem;
    border-radius: 4px;
    font-size: 0.78rem;
    cursor: pointer;
  }
  .params-toggle:hover { background: #1c2129; }
  .params {
    display: flex;
    flex-direction: column;
    gap: 0.35rem;
    padding: 0.4rem 0.55rem;
    background: #0f1115;
    border: 1px solid #2a2e36;
    border-radius: 5px;
  }
  .param {
    display: grid;
    grid-template-columns: 9rem 1fr 4rem;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.82rem;
    color: #a8b0bb;
  }
  .param input[type="number"] {
    background: #0f1115;
    border: 1px solid #2a2e36;
    color: #e6e6e6;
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
    color: #e6e6e6;
    font-variant-numeric: tabular-nums;
  }
  .hint {
    color: #6b7280;
    font-size: 0.78rem;
    margin: 0;
    font-style: italic;
  }
  @media (max-width: 720px) {
    .row { grid-template-columns: 1fr; }
  }
</style>
