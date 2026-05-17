<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import { fmtEur } from "./lib/format";
  import { aggregateBatch, formatValue, LABEL, colorClassFor } from "./lib/fundamentalsFormat";
  import { batchRiskMix, RISK_COLOR } from "./lib/riskClass";
  import type { Batch } from "./types";

  function tickerOf(sid: string): string | undefined {
    return store.getStock(sid)?.ticker;
  }
  function weightOf(sid: string, qty: number): number {
    return store.holdingValueEur(sid, qty);
  }

  /** EUR-gewichtetes Ø Analystenwachstum über eine Holdings-Menge. */
  function analystAvg(holdings: { stock_id: string; quantity: number }[]): {
    value: number | null;
    present: number;
    total: number;
  } {
    let sumW = 0;
    let sumWV = 0;
    let present = 0;
    for (const h of holdings) {
      const g = store.averageGrowth(h.stock_id);
      if (g === null) continue;
      const w = store.holdingValueEur(h.stock_id, h.quantity);
      if (w <= 0) continue;
      sumW += w;
      sumWV += w * g;
      present += 1;
    }
    return {
      value: sumW > 0 ? sumWV / sumW : null,
      present,
      total: holdings.length,
    };
  }

  const batchRows = $derived(
    store.portfolio.batches.map((b) => ({
      batch: b,
      valueEur: store.stressedBatchValueEur(b),
      baseValueEur: b.holdings.reduce(
        (s, h) => s + store.holdingValueEur(h.stock_id, h.quantity),
        0,
      ),
      aggregate: aggregateBatch(b, store.fundamentals, tickerOf, weightOf),
      risk: batchRiskMix(b, store.fundamentals, tickerOf, weightOf),
      analyst: analystAvg(b.holdings),
      stress: store.stressPct(b.id),
    })),
  );

  const portfolioBatch = $derived<Batch>({
    id: "__portfolio__",
    name: "Portfolio",
    color: "#a8b0bb",
    holdings: store.portfolio.batches.flatMap((b) => b.holdings),
  });

  const totalBaseEur = $derived(store.portfolioValueEur());
  const totalStressedEur = $derived(store.stressedPortfolioValueEur());
  const totalAggregate = $derived(
    aggregateBatch(portfolioBatch, store.fundamentals, tickerOf, weightOf),
  );
  const totalRisk = $derived(
    batchRiskMix(portfolioBatch, store.fundamentals, tickerOf, weightOf),
  );
  const totalAnalyst = $derived(analystAvg(portfolioBatch.holdings));

  // --- Donut-Geometrie ---
  const RADIUS = 14;
  const STROKE = 5;
  const CIRC = 2 * Math.PI * RADIUS;
  const donutSegs = $derived.by(() => {
    const total = batchRows.reduce((s, r) => s + Math.max(0, r.valueEur), 0);
    if (total <= 0) return [];
    let cum = 0;
    return batchRows.map((r) => {
      const frac = Math.max(0, r.valueEur) / total;
      const len = frac * CIRC;
      const offset = -cum;
      cum += len;
      return {
        id: r.batch.id,
        name: r.batch.name,
        color: r.batch.color,
        frac,
        len,
        offset,
        valueEur: r.valueEur,
      };
    });
  });

  function deltaPct(stressed: number, base: number): number {
    if (base === 0) return 0;
    return ((stressed - base) / base) * 100;
  }
</script>

<section class="dashboard">
  <!-- Oben: Donut + KPI-Strip -->
  <div class="top-row">
    <div class="donut-card">
      {#if donutSegs.length > 0}
        <svg viewBox="0 0 32 32" class="donut" role="img" aria-label="Allokation nach Batch">
          <circle cx="16" cy="16" r={RADIUS} fill="none"
                  stroke="#1c2129" stroke-width={STROKE - 0.5} />
          {#each donutSegs as seg (seg.id)}
            <circle cx="16" cy="16" r={RADIUS} fill="none"
                    stroke={seg.color} stroke-width={STROKE}
                    stroke-dasharray={`${seg.len} ${CIRC - seg.len}`}
                    stroke-dashoffset={seg.offset}
                    transform="rotate(-90 16 16)"
                    stroke-linecap="butt" />
          {/each}
          <text x="16" y="15.4" text-anchor="middle" class="donut-eur">
            {fmtEur(totalStressedEur)}
          </text>
          <text x="16" y="19.6" text-anchor="middle" class="donut-sub">Total</text>
        </svg>
        <ul class="legend">
          {#each donutSegs as seg (seg.id)}
            <li class="legend-row">
              <span class="leg-dot" style:background={seg.color}></span>
              <span class="leg-name" title={seg.name}>{seg.name}</span>
              <span class="leg-pct">{(seg.frac * 100).toFixed(0)} %</span>
              <span class="leg-eur">{fmtEur(seg.valueEur)}</span>
            </li>
          {/each}
        </ul>
      {:else}
        <div class="donut-empty">Keine Batches mit Wert</div>
      {/if}
    </div>

    <div class="kpi-card">
      <div class="kpi-total">
        <span class="kpi-total-label">Portfolio-Wert</span>
        <span class="kpi-total-value" class:stressed={totalStressedEur !== totalBaseEur}>
          {fmtEur(totalStressedEur)}
        </span>
        {#if totalStressedEur !== totalBaseEur}
          {@const d = totalStressedEur - totalBaseEur}
          {@const p = deltaPct(totalStressedEur, totalBaseEur)}
          <span class="kpi-delta" class:up={d >= 0} class:down={d < 0}>
            {d >= 0 ? "+" : ""}{fmtEur(d)} ({d >= 0 ? "+" : ""}{p.toFixed(1)} %)
          </span>
        {/if}
      </div>

      <div class="kpi-grid">
        {#if totalAggregate.data.kgv_trailing !== null && totalAggregate.data.kgv_trailing !== undefined}
          {@const cov = totalAggregate.coverage.kgv_trailing}
          <div class="kpi-cell" title={`Ø ${LABEL.kgv_trailing}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">KGV</span>
            <span class="kpi-v">{formatValue("kgv_trailing", totalAggregate.data.kgv_trailing)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.roe !== null && totalAggregate.data.roe !== undefined}
          {@const v = totalAggregate.data.roe as number}
          {@const cov = totalAggregate.coverage.roe}
          <div class="kpi-cell" title={`Ø ${LABEL.roe}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">ROE</span>
            <span class="kpi-v {colorClassFor('roe', v)}">{formatValue("roe", v)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.net_margin !== null && totalAggregate.data.net_margin !== undefined}
          {@const v = totalAggregate.data.net_margin as number}
          {@const cov = totalAggregate.coverage.net_margin}
          <div class="kpi-cell" title={`Ø ${LABEL.net_margin}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">Marge</span>
            <span class="kpi-v {colorClassFor('net_margin', v)}">{formatValue("net_margin", v)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.beta_yahoo !== null && totalAggregate.data.beta_yahoo !== undefined}
          {@const cov = totalAggregate.coverage.beta_yahoo}
          <div class="kpi-cell" title={`Ø ${LABEL.beta_yahoo}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">β</span>
            <span class="kpi-v">{formatValue("beta_yahoo", totalAggregate.data.beta_yahoo)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.dividend_yield !== null && totalAggregate.data.dividend_yield !== undefined}
          {@const cov = totalAggregate.coverage.dividend_yield}
          <div class="kpi-cell" title={`Ø ${LABEL.dividend_yield}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">Div.</span>
            <span class="kpi-v">{formatValue("dividend_yield", totalAggregate.data.dividend_yield)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.revenue_growth !== null && totalAggregate.data.revenue_growth !== undefined}
          {@const v = totalAggregate.data.revenue_growth as number}
          {@const cov = totalAggregate.coverage.revenue_growth}
          <div class="kpi-cell" title={`Ø ${LABEL.revenue_growth}, EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">UmsW.</span>
            <span class="kpi-v {colorClassFor('revenue_growth', v)}">{formatValue("revenue_growth", v)}</span>
          </div>
        {/if}
        {#if totalAggregate.data.recommendation_mean !== null && totalAggregate.data.recommendation_mean !== undefined}
          {@const v = totalAggregate.data.recommendation_mean as number}
          {@const cov = totalAggregate.coverage.recommendation_mean}
          <div class="kpi-cell" title={`Yahoo-Konsens (1 = Buy, 5 = Sell), EUR-gewichtet · ${cov?.present ?? 0}/${totalAggregate.total_holdings} Holdings`}>
            <span class="kpi-k">★</span>
            <span class="kpi-v {colorClassFor('recommendation_mean', v)}">{v.toFixed(1)}</span>
          </div>
        {/if}
        {#if totalAnalyst.value !== null}
          {@const v = totalAnalyst.value}
          <div class="kpi-cell" title={`Ø Analyst-Wachstum (Schätzungen + Yahoo-Konsens), EUR-gewichtet · ${totalAnalyst.present}/${totalAnalyst.total} Holdings`}>
            <span class="kpi-k">Analyst</span>
            <span class="kpi-v" class:up={v >= 0} class:down={v < 0}>
              {v >= 0 ? "+" : ""}{v.toFixed(1)} %
            </span>
          </div>
        {/if}
      </div>

      {#if totalRisk && (totalRisk.defensive + totalRisk.neutral + totalRisk.aggressive) > 0}
        <div class="risk-row" title="EUR-gewichtete Risiko-Mischung über alle Holdings — Klasse aus β, Sektor, Div.-Rendite.">
          <span class="risk-label">Risk-Mix</span>
          <div class="risk-bar">
            {#if totalRisk.defensive > 0}
              <div class="seg" style:width={`${totalRisk.defensive * 100}%`}
                   style:background={RISK_COLOR.defensive}
                   title={`Defensiv: ${(totalRisk.defensive * 100).toFixed(0)} %`}></div>
            {/if}
            {#if totalRisk.neutral > 0}
              <div class="seg" style:width={`${totalRisk.neutral * 100}%`}
                   style:background={RISK_COLOR.neutral}
                   title={`Neutral: ${(totalRisk.neutral * 100).toFixed(0)} %`}></div>
            {/if}
            {#if totalRisk.aggressive > 0}
              <div class="seg" style:width={`${totalRisk.aggressive * 100}%`}
                   style:background={RISK_COLOR.aggressive}
                   title={`Aggressiv: ${(totalRisk.aggressive * 100).toFixed(0)} %`}></div>
            {/if}
            {#if totalRisk.unknown > 0}
              <div class="seg unk" style:width={`${totalRisk.unknown * 100}%`}
                   title={`Unbekannt: ${(totalRisk.unknown * 100).toFixed(0)} %`}></div>
            {/if}
          </div>
          <span class="risk-pcts">
            <span style:color={RISK_COLOR.defensive}>{Math.round(totalRisk.defensive * 100)} %</span>
            <span style:color={RISK_COLOR.neutral}>{Math.round(totalRisk.neutral * 100)} %</span>
            <span style:color={RISK_COLOR.aggressive}>{Math.round(totalRisk.aggressive * 100)} %</span>
          </span>
        </div>
      {/if}

      {#if totalAggregate.holdings_with_cache === 0 && portfolioBatch.holdings.length > 0}
        <p class="hint">Noch keine Fundamentaldaten — auf „↻ Fundamentals" im Header klicken.</p>
      {/if}
    </div>
  </div>

  <!-- Batch-Streifen -->
  <div class="batches">
    <h3 class="batches-title">Batches</h3>
    {#each batchRows as row (row.batch.id)}
      {@const frac = totalStressedEur > 0 ? row.valueEur / totalStressedEur : 0}
      <div class="strip" class:stressed={row.stress !== 0} style:--c={row.batch.color}>
        <span class="bs-dot"></span>
        <span class="bs-name" title={row.batch.name}>{row.batch.name}</span>
        <span class="bs-value" title={row.stress !== 0 ? `Stress ${row.stress > 0 ? "+" : ""}${row.stress} % · base ${fmtEur(row.baseValueEur)}` : ""}>
          {fmtEur(row.valueEur)}
        </span>
        <span class="bs-pct">{(frac * 100).toFixed(0)} %</span>

        <div class="bs-kpis">
          {#if row.aggregate.data.kgv_trailing !== null && row.aggregate.data.kgv_trailing !== undefined}
            {@const cov = row.aggregate.coverage.kgv_trailing}
            <span class="bs-kpi" title={`KGV (trail.) · ${cov?.present ?? 0}/${row.aggregate.total_holdings}`}>
              <span class="bs-k">KGV</span>
              <span class="bs-v">{formatValue("kgv_trailing", row.aggregate.data.kgv_trailing)}</span>
            </span>
          {/if}
          {#if row.aggregate.data.roe !== null && row.aggregate.data.roe !== undefined}
            {@const v = row.aggregate.data.roe as number}
            {@const cov = row.aggregate.coverage.roe}
            <span class="bs-kpi" title={`ROE · ${cov?.present ?? 0}/${row.aggregate.total_holdings}`}>
              <span class="bs-k">ROE</span>
              <span class="bs-v {colorClassFor('roe', v)}">{formatValue("roe", v)}</span>
            </span>
          {/if}
          {#if row.aggregate.data.beta_yahoo !== null && row.aggregate.data.beta_yahoo !== undefined}
            {@const cov = row.aggregate.coverage.beta_yahoo}
            <span class="bs-kpi" title={`β (Yahoo) · ${cov?.present ?? 0}/${row.aggregate.total_holdings}`}>
              <span class="bs-k">β</span>
              <span class="bs-v">{formatValue("beta_yahoo", row.aggregate.data.beta_yahoo)}</span>
            </span>
          {/if}
          {#if row.aggregate.data.dividend_yield !== null && row.aggregate.data.dividend_yield !== undefined}
            {@const cov = row.aggregate.coverage.dividend_yield}
            <span class="bs-kpi" title={`Div.-Rendite · ${cov?.present ?? 0}/${row.aggregate.total_holdings}`}>
              <span class="bs-k">Div</span>
              <span class="bs-v">{formatValue("dividend_yield", row.aggregate.data.dividend_yield)}</span>
            </span>
          {/if}
          {#if row.aggregate.data.recommendation_mean !== null && row.aggregate.data.recommendation_mean !== undefined}
            {@const v = row.aggregate.data.recommendation_mean as number}
            {@const cov = row.aggregate.coverage.recommendation_mean}
            <span class="bs-kpi" title={`Yahoo-Konsens (1 = Buy, 5 = Sell) · ${cov?.present ?? 0}/${row.aggregate.total_holdings}`}>
              <span class="bs-k">★</span>
              <span class="bs-v {colorClassFor('recommendation_mean', v)}">{v.toFixed(1)}</span>
            </span>
          {/if}
          {#if row.analyst.value !== null}
            {@const v = row.analyst.value}
            <span class="bs-kpi" title={`Ø Analyst-Wachstum · ${row.analyst.present}/${row.analyst.total}`}>
              <span class="bs-k">An.</span>
              <span class="bs-v" class:up={v >= 0} class:down={v < 0}>
                {v >= 0 ? "+" : ""}{v.toFixed(0)} %
              </span>
            </span>
          {/if}
        </div>

        {#if row.risk && (row.risk.defensive + row.risk.neutral + row.risk.aggressive) > 0}
          <span class="bs-risk"
                title={`Risk: defensiv ${(row.risk.defensive * 100).toFixed(0)} % · neutral ${(row.risk.neutral * 100).toFixed(0)} % · aggressiv ${(row.risk.aggressive * 100).toFixed(0)} %`}>
            <span class="risk-bar mini">
              {#if row.risk.defensive > 0}<span class="seg" style:width={`${row.risk.defensive * 100}%`} style:background={RISK_COLOR.defensive}></span>{/if}
              {#if row.risk.neutral > 0}<span class="seg" style:width={`${row.risk.neutral * 100}%`} style:background={RISK_COLOR.neutral}></span>{/if}
              {#if row.risk.aggressive > 0}<span class="seg" style:width={`${row.risk.aggressive * 100}%`} style:background={RISK_COLOR.aggressive}></span>{/if}
              {#if row.risk.unknown > 0}<span class="seg unk" style:width={`${row.risk.unknown * 100}%`}></span>{/if}
            </span>
          </span>
        {/if}
      </div>
    {/each}
    {#if batchRows.length === 0}
      <p class="empty">Noch keine Batches angelegt — zieh Aktien aus der Bibliothek in den Workspace.</p>
    {/if}
  </div>
</section>

<style>
  .dashboard {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 0.25rem;
  }
  .top-row {
    display: grid;
    grid-template-columns: minmax(220px, 280px) minmax(0, 1fr);
    gap: 0.75rem;
  }
  @media (max-width: 880px) {
    .top-row {
      grid-template-columns: 1fr;
    }
  }

  /* --- Donut + Legende --- */
  .donut-card {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
    padding: 0.75rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .donut {
    width: 100%;
    aspect-ratio: 1;
    max-width: 220px;
    margin: 0 auto;
    display: block;
  }
  .donut-eur {
    font-size: 3.2px;
    font-weight: 600;
    fill: var(--text-bright);
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .donut-sub {
    font-size: 2.4px;
    fill: var(--text-subtle);
  }
  .donut-empty {
    color: var(--text-subtle);
    text-align: center;
    padding: 1rem;
    font-size: 0.85rem;
    font-style: italic;
  }
  .legend {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    font-size: 0.78rem;
  }
  .legend-row {
    display: grid;
    grid-template-columns: 0.65rem minmax(0, 1fr) auto auto;
    gap: 0.4rem;
    align-items: center;
  }
  .leg-dot {
    width: 0.65rem;
    height: 0.65rem;
    border-radius: 2px;
    display: inline-block;
  }
  .leg-name {
    color: var(--text-bright);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  .leg-pct {
    color: var(--text);
    font-variant-numeric: tabular-nums;
    text-align: right;
  }
  .leg-eur {
    color: var(--text-subtle);
    font-variant-numeric: tabular-nums;
    font-size: 0.72rem;
    text-align: right;
  }

  /* --- KPI Strip --- */
  .kpi-card {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
    padding: 0.75rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 8px;
  }
  .kpi-total {
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .kpi-total-label {
    color: var(--text-subtle);
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .kpi-total-value {
    color: var(--text-bright);
    font-size: 1.4rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .kpi-total-value.stressed {
    color: #fbbf24;
  }
  .kpi-delta {
    font-size: 0.82rem;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    background: var(--bg-input);
    font-variant-numeric: tabular-nums;
  }
  .kpi-delta.up { color: #66d9a8; }
  .kpi-delta.down { color: #ff8a8a; }

  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(80px, 1fr));
    gap: 0.4rem;
  }
  .kpi-cell {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    padding: 0.4rem 0.6rem;
    background: var(--bg-input);
    border: 1px solid #1f242c;
    border-radius: 5px;
    min-width: 0;
  }
  .kpi-k {
    color: var(--text-subtle);
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .kpi-v {
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
    font-weight: 500;
    font-size: 0.95rem;
  }
  .kpi-v.up { color: #66d9a8; }
  .kpi-v.down { color: #ff8a8a; }

  /* --- Risk Row --- */
  .risk-row {
    display: grid;
    grid-template-columns: auto 1fr auto;
    gap: 0.6rem;
    align-items: center;
  }
  .risk-label {
    color: var(--text-subtle);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-size: 0.68rem;
  }
  .risk-bar {
    display: flex;
    width: 100%;
    height: 0.6rem;
    border-radius: 999px;
    overflow: hidden;
    background: #0a0c10;
  }
  .risk-bar.mini {
    height: 0.4rem;
    width: 4rem;
  }
  .seg {
    height: 100%;
  }
  .seg.unk {
    background: repeating-linear-gradient(
      45deg, var(--border), var(--border) 4px, #0a0c10 4px, #0a0c10 8px
    );
  }
  .risk-pcts {
    display: inline-flex;
    gap: 0.5rem;
    font-size: 0.72rem;
    font-variant-numeric: tabular-nums;
    font-weight: 500;
  }
  .hint {
    margin: 0;
    color: var(--text-subtle);
    font-size: 0.78rem;
    font-style: italic;
  }

  /* --- Batch-Streifen --- */
  .batches {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .batches-title {
    margin: 0.25rem 0 0.2rem;
    font-size: 0.85rem;
    font-weight: 500;
    color: var(--text);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .strip {
    display: grid;
    grid-template-columns: 0.55rem minmax(7rem, 11rem) 5rem 2.6rem minmax(0, 1fr) auto;
    gap: 0.55rem;
    align-items: center;
    padding: 0.45rem 0.7rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-left: 3px solid var(--c);
    border-radius: 6px;
  }
  .strip.stressed {
    border-color: #f59e0b;
  }
  .bs-dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: var(--c);
  }
  .bs-name {
    color: var(--text-bright);
    font-weight: 500;
    font-size: 0.92rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    min-width: 0;
  }
  .bs-value {
    color: var(--text-bright);
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    font-size: 0.88rem;
    text-align: right;
  }
  .strip.stressed .bs-value {
    color: #fbbf24;
  }
  .bs-pct {
    color: var(--text-subtle);
    font-variant-numeric: tabular-nums;
    font-size: 0.78rem;
    text-align: right;
  }
  .bs-kpis {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 0.6rem;
    align-items: baseline;
    min-width: 0;
  }
  .bs-kpi {
    display: inline-flex;
    gap: 0.25rem;
    align-items: baseline;
    font-size: 0.78rem;
  }
  .bs-k {
    color: var(--text-subtle);
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .bs-v {
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
    font-weight: 500;
  }
  .bs-v.up { color: #66d9a8; }
  .bs-v.down { color: #ff8a8a; }
  .bs-risk {
    display: inline-flex;
    align-items: center;
  }
  .empty {
    color: var(--text-subtle);
    font-size: 0.85rem;
    text-align: center;
    padding: 1.5rem;
    margin: 0;
    background: var(--bg-input);
    border: 1px dashed var(--border);
    border-radius: 6px;
  }

  /* Schmal: Strip umbruchsfreundlicher */
  @media (max-width: 720px) {
    .strip {
      grid-template-columns: 0.55rem minmax(6rem, 1fr) 4.5rem 2.4rem;
      grid-template-areas:
        "dot name value pct"
        "kpis kpis kpis kpis"
        "risk risk risk risk";
    }
    .bs-dot { grid-area: dot; }
    .bs-name { grid-area: name; }
    .bs-value { grid-area: value; }
    .bs-pct { grid-area: pct; }
    .bs-kpis { grid-area: kpis; }
    .bs-risk { grid-area: risk; }
  }
</style>
