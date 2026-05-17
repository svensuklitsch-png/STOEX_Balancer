<script lang="ts">
  import type { FundamentalsData } from "./types";
  import { GROUPS, LABEL, formatValue, colorClassFor } from "./lib/fundamentalsFormat";

  interface Props {
    data: Partial<FundamentalsData>;
    /** Optionale Coverage-Info pro Feld (für Batch-Aggregat). */
    coverage?: Partial<Record<keyof FundamentalsData, { present: number; total: number }>>;
    /** Optionaler Zeitstempel ("zuletzt geladen"). */
    ts?: string | null;
  }
  let { data, coverage, ts }: Props = $props();

  function fmtTs(s?: string | null): string {
    if (!s) return "";
    try {
      return new Date(s).toLocaleString("de-DE", {
        day: "2-digit", month: "2-digit", year: "numeric",
        hour: "2-digit", minute: "2-digit",
      });
    } catch {
      return s;
    }
  }
</script>

<div class="fund-view">
  {#each GROUPS as group (group.title)}
    <div class="group">
      <div class="g-title">{group.title}</div>
      <div class="g-fields">
        {#each group.fields as f (f)}
          {@const val = data[f] ?? null}
          {@const cov = coverage?.[f]}
          <div class="kv">
            <span class="k">{LABEL[f]}</span>
            <span class="v {colorClassFor(f, val)}">{formatValue(f, val)}</span>
            {#if cov && (cov.present < cov.total || cov.present === 0)}
              <span class="cov">({cov.present}/{cov.total})</span>
            {/if}
          </div>
        {/each}
      </div>
    </div>
  {/each}
  {#if ts}
    <p class="ts">Stand: {fmtTs(ts)}</p>
  {/if}
</div>

<style>
  .fund-view {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  .group {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }
  .g-title {
    color: var(--text-subtle);
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .g-fields {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
    gap: 0.3rem 0.6rem;
  }
  .kv {
    display: grid;
    grid-template-columns: 1fr auto auto;
    gap: 0.4rem;
    align-items: baseline;
    padding: 0.25rem 0.45rem;
    background: var(--bg-input);
    border-radius: 4px;
  }
  .k {
    color: var(--text);
    font-size: 0.78rem;
  }
  .v {
    color: var(--text-bright);
    font-variant-numeric: tabular-nums;
    font-size: 0.85rem;
    font-weight: 500;
    text-align: right;
  }
  .v.up { color: #66d9a8; }
  .v.down { color: #ff8a8a; }
  .cov {
    color: var(--text-subtle);
    font-size: 0.7rem;
    font-variant-numeric: tabular-nums;
  }
  .ts {
    color: var(--text-subtle);
    font-size: 0.72rem;
    margin: 0.2rem 0 0;
    font-style: italic;
  }
</style>
