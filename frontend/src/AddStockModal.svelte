<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import { api } from "./lib/api";
  import type { AssetClass, ProbeResult } from "./types";

  interface Props {
    onClose: () => void;
  }
  let { onClose }: Props = $props();

  const NEW_GROUP_SENTINEL = "__NEW__";
  const TOP_LEVEL_SENTINEL = "";

  let ticker = $state("");
  let name = $state("");
  let currency = $state("USD");
  let assetClass = $state<AssetClass>("stock");
  let groupChoice = $state<string>(TOP_LEVEL_SENTINEL); // "" = Top-Level, "__NEW__" = neu, sonst group_id
  let newGroupName = $state("");

  let probing = $state(false);
  let probe = $state<ProbeResult | null>(null);
  let saving = $state(false);
  let err = $state<string | null>(null);

  const groups = $derived(store.listGroups());

  async function doProbe() {
    err = null;
    if (!ticker.trim()) {
      err = "Ticker eingeben.";
      return;
    }
    probing = true;
    try {
      probe = await api.probeTicker(ticker.trim());
      if (probe.found) {
        if (probe.name && !name.trim()) name = probe.name;
        if (probe.currency) currency = probe.currency.toUpperCase();
      } else {
        err = probe.error || "Ticker nicht gefunden.";
      }
    } catch (e) {
      err = (e as Error).message;
    } finally {
      probing = false;
    }
  }

  async function save(e: Event) {
    e.preventDefault();
    err = null;
    const t = ticker.trim();
    const n = name.trim();
    if (!t || !n) {
      err = "Ticker und Name sind Pflicht.";
      return;
    }
    if (currency.length !== 3) {
      err = "Währung muss 3 Buchstaben sein (z.B. USD, EUR).";
      return;
    }
    saving = true;
    try {
      // Falls neue Gruppe gewählt: erst die anlegen, dann group_id verwenden
      let groupId: string | null = null;
      if (groupChoice === NEW_GROUP_SENTINEL) {
        const gname = newGroupName.trim();
        if (!gname) {
          err = "Name für neue Gruppe eingeben.";
          saving = false;
          return;
        }
        const g = await store.addGroup({ name: gname });
        groupId = g?.id ?? null;
      } else if (groupChoice && groupChoice !== TOP_LEVEL_SENTINEL) {
        groupId = groupChoice;
      }
      await store.addStock({
        ticker: t,
        name: n,
        currency: currency.toUpperCase(),
        asset_class: assetClass,
        group_id: groupId,
      });
      onClose();
    } catch (e) {
      err = (e as Error).message;
    } finally {
      saving = false;
    }
  }

  function escClose(e: KeyboardEvent) {
    if (e.key === "Escape") onClose();
  }
  function backdrop(e: MouseEvent) {
    if (e.target === e.currentTarget) onClose();
  }
</script>

<svelte:window onkeydown={escClose} />

<div class="backdrop" onclick={backdrop} role="presentation">
  <div class="modal" role="dialog" aria-labelledby="add-title">
    <header>
      <h2 id="add-title">Neue Aktie / ETF anlegen</h2>
      <button class="close" onclick={onClose} aria-label="Schließen">✕</button>
    </header>

    <form onsubmit={save}>
      <div class="row">
        <label class="grow">
          <span>Yahoo-Ticker</span>
          <input
            type="text"
            bind:value={ticker}
            placeholder="z.B. NVDA, SAP.DE, VWCE.DE"
            disabled={saving}
            autofocus
          />
        </label>
        <button type="button" class="probe" onclick={doProbe} disabled={probing || saving}>
          {probing ? "…" : "Prüfen"}
        </button>
      </div>

      {#if probe?.found}
        <div class="probe-result ok">
          ✓ Bei Yahoo gefunden:
          <span class="kv">Kurs: {probe.last_price?.toFixed(2)} {probe.currency}</span>
          {#if probe.exchange}<span class="kv">Börse: {probe.exchange}</span>{/if}
          {#if probe.name}<span class="kv">Name: {probe.name}</span>{/if}
        </div>
      {:else if probe && !probe.found}
        <div class="probe-result fail">⚠ Nicht gefunden: {probe.error}</div>
      {/if}

      <div class="row">
        <label class="grow">
          <span>Name</span>
          <input type="text" bind:value={name} placeholder="z.B. NVIDIA" disabled={saving} />
        </label>
      </div>

      <div class="row">
        <label>
          <span>Währung</span>
          <select bind:value={currency} disabled={saving}>
            <option>USD</option>
            <option>EUR</option>
            <option>CHF</option>
            <option>GBP</option>
            <option>JPY</option>
            <option>CAD</option>
            <option>AUD</option>
          </select>
        </label>
        <label>
          <span>Asset-Klasse</span>
          <select bind:value={assetClass} disabled={saving}>
            <option value="stock">Aktie</option>
            <option value="etf">ETF</option>
            <option value="bond">Anleihe</option>
            <option value="cash">Cash</option>
          </select>
        </label>
      </div>

      <div class="row">
        <label class="grow">
          <span>Gruppe</span>
          <select bind:value={groupChoice} disabled={saving}>
            <option value="">— Top-Level (keine Gruppe) —</option>
            {#each groups as g (g.id)}
              <option value={g.id}>{g.path}</option>
            {/each}
            <option value={NEW_GROUP_SENTINEL}>+ Neue Gruppe anlegen…</option>
          </select>
        </label>
      </div>

      {#if groupChoice === NEW_GROUP_SENTINEL}
        <div class="row">
          <label class="grow">
            <span>Neue Gruppe — Name</span>
            <input type="text" bind:value={newGroupName} placeholder="z.B. Energie" disabled={saving} />
          </label>
        </div>
      {/if}

      {#if err}<p class="err">{err}</p>{/if}

      <footer>
        <button type="button" class="secondary" onclick={onClose} disabled={saving}>Abbrechen</button>
        <button type="submit" class="primary" disabled={saving}>
          {saving ? "Speichere…" : "Speichern"}
        </button>
      </footer>
    </form>
  </div>
</div>

<style>
  .backdrop {
    position: fixed; inset: 0;
    background: rgba(0,0,0,0.6);
    display: flex; align-items: center; justify-content: center;
    z-index: 100; padding: 1rem;
  }
  .modal {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px;
    padding: 1.25rem; width: 100%; max-width: 560px;
    max-height: 90vh; overflow-y: auto;
    display: flex; flex-direction: column; gap: 1rem;
  }
  header { display: flex; justify-content: space-between; align-items: center; }
  h2 { margin: 0; font-size: 1.05rem; color: var(--text-bright); }
  .close {
    background: none; border: 1px solid var(--border); color: var(--text);
    width: 2rem; height: 2rem; border-radius: 5px; cursor: pointer;
  }
  .close:hover { background: var(--bg-hover); }
  form { display: flex; flex-direction: column; gap: 0.7rem; }
  .row { display: flex; gap: 0.6rem; align-items: end; }
  label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.8rem; color: var(--text); }
  label.grow { flex: 1; }
  input, select {
    background: var(--bg-pane); border: 1px solid var(--border); color: var(--text-bright);
    border-radius: 4px; padding: 0.4rem 0.55rem; font-size: 0.9rem;
  }
  input:focus, select:focus { outline: none; border-color: #3b82f6; }
  .probe {
    background: var(--bg-hover); color: #66d9a8; border: 1px solid #2a3a32;
    border-radius: 5px; padding: 0.4rem 0.9rem; font-size: 0.85rem;
    cursor: pointer; font-weight: 500;
  }
  .probe:hover:not(:disabled) { background: #1f2a23; border-color: #66d9a8; }
  .probe:disabled { opacity: 0.5; cursor: wait; }
  .probe-result {
    padding: 0.4rem 0.6rem; border-radius: 5px; font-size: 0.85rem;
    display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: baseline;
  }
  .probe-result.ok { background: #1a2f24; color: #66d9a8; border: 1px solid #2a3a32; }
  .probe-result.fail { background: var(--danger-subtle); color: #ff8a8a; border: 1px solid #5a2a30; }
  .kv { color: var(--text); font-size: 0.78rem; }
  .err { background: var(--danger-subtle); color: #ff8a8a; border: 1px solid #5a2a30;
         padding: 0.4rem 0.6rem; border-radius: 5px; font-size: 0.85rem; margin: 0; }
  footer { display: flex; justify-content: flex-end; gap: 0.5rem; }
  .primary {
    background: #1d4ed8; color: #fff; border: none; border-radius: 5px;
    padding: 0.45rem 1rem; font-size: 0.9rem; cursor: pointer; font-weight: 500;
  }
  .primary:hover:not(:disabled) { background: #2563eb; }
  .primary:disabled { opacity: 0.5; }
  .secondary {
    background: none; color: var(--text); border: 1px solid var(--border);
    border-radius: 5px; padding: 0.45rem 1rem; font-size: 0.9rem; cursor: pointer;
  }
  .secondary:hover { background: var(--bg-hover); color: var(--text-bright); }
</style>
