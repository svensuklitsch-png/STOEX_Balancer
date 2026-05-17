<script lang="ts">
  import { store } from "./lib/stores.svelte";

  interface Props {
    onClose: () => void;
  }
  let { onClose }: Props = $props();

  const PALETTE = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#ec4899"];

  interface Template {
    id: string;
    name: string;
    desc: string;
    shockPct: number;
    color: string;
  }
  const TEMPLATES: Template[] = [
    { id: "tpl_krise2008", name: "Finanzkrise 2008",   desc: "S&P 500 −57 % (Sep 2008 – Feb 2009)",   shockPct: -50, color: "#ef4444" },
    { id: "tpl_covid2020", name: "COVID-Crash 2020",   desc: "S&P 500 −34 % (Feb – Mar 2020)",         shockPct: -34, color: "#f97316" },
    { id: "tpl_dotcom",    name: "Dot-Com-Blase 2000", desc: "NASDAQ −78 % Peak-to-Trough (2000–2002)", shockPct: -70, color: "#a855f7" },
    { id: "tpl_bull",      name: "Bull-Markt +30 %",   desc: "Starkes Erholungsjahr (z.B. 2023: +26 %)", shockPct: 30, color: "#22c55e" },
  ];

  function applyTemplate(tpl: Template) {
    const batches = store.portfolio.batches;
    if (batches.length === 0) {
      info = "Kein Batch im Portfolio – zuerst Batches anlegen.";
      return;
    }
    const map: Record<string, number> = {};
    for (const b of batches) map[b.id] = tpl.shockPct;
    store.setAllStress(map);
    newName = tpl.name;
    newColor = tpl.color;
    info = `"${tpl.name}" angewendet (${tpl.shockPct > 0 ? "+" : ""}${tpl.shockPct} % auf alle Batches). Namen oben anpassen und speichern.`;
    err = null;
  }

  let newName = $state("");
  let newColor = $state<string>(PALETTE[0]);
  let saving = $state(false);
  let err = $state<string | null>(null);
  let info = $state<string | null>(null);

  // Edit-Modus
  let editingId = $state<string | null>(null);
  let editName = $state("");
  let editColor = $state<string>(PALETTE[0]);
  let editShocks = $state<Record<string, number>>({});
  let editAddBatchId = $state<string>("");
  let editSaving = $state(false);

  const currentShocks = $derived(store.stressByBatch);
  const hasCurrentStress = $derived(Object.keys(currentShocks).length > 0);

  function startEdit(id: string) {
    const sc = store.scenarios.find((s) => s.id === id);
    if (!sc) return;
    editingId = id;
    editName = sc.name;
    editColor = sc.color;
    editShocks = { ...sc.shocks };
    editAddBatchId = "";
    err = null;
  }

  function cancelEdit() {
    editingId = null;
  }

  function setEditShock(bid: string, pct: number) {
    editShocks = { ...editShocks, [bid]: Math.max(-100, Math.min(200, pct)) };
  }

  function removeEditShock(bid: string) {
    const { [bid]: _gone, ...rest } = editShocks;
    editShocks = rest;
  }

  function addEditShock() {
    if (!editAddBatchId) return;
    if (editAddBatchId in editShocks) return;
    editShocks = { ...editShocks, [editAddBatchId]: 0 };
    editAddBatchId = "";
  }

  const editAvailableBatches = $derived(
    store.portfolio.batches.filter((b) => !(b.id in editShocks)),
  );

  async function saveEdit() {
    if (!editingId) return;
    err = null;
    const name = editName.trim();
    if (!name) {
      err = "Name darf nicht leer sein.";
      return;
    }
    editSaving = true;
    const updated = await store.updateScenario(editingId, {
      name,
      color: editColor,
      shocks: editShocks,
    });
    editSaving = false;
    if (updated) {
      info = `"${updated.name}" aktualisiert.`;
      editingId = null;
    } else {
      err = "Speichern fehlgeschlagen.";
    }
  }

  function batchName(id: string): string {
    return store.portfolio.batches.find((b) => b.id === id)?.name ?? id;
  }

  function batchColor(id: string): string | undefined {
    return store.portfolio.batches.find((b) => b.id === id)?.color;
  }

  async function save(e: Event) {
    e.preventDefault();
    err = null;
    info = null;
    if (!newName.trim()) {
      err = "Name eingeben.";
      return;
    }
    if (!hasCurrentStress) {
      err = "Setze zuerst Stress-Slider an einem Batch (im Workspace).";
      return;
    }
    saving = true;
    const sc = await store.saveScenario({
      name: newName.trim(),
      color: newColor,
      shocks: { ...currentShocks },
    });
    saving = false;
    if (sc) {
      info = `"${sc.name}" gespeichert.`;
      newName = "";
    } else {
      err = "Speichern fehlgeschlagen.";
    }
  }

  function apply(id: string) {
    err = null;
    const { missingBatches } = store.applyScenario(id);
    if (missingBatches.length) {
      info = `Angewendet. ${missingBatches.length} Schock(s) für nicht mehr existierende Batches ignoriert.`;
    } else {
      const sc = store.scenarios.find((s) => s.id === id);
      info = `"${sc?.name}" angewendet.`;
    }
  }

  async function confirmDelete(id: string, name: string) {
    if (!confirm(`Szenario "${name}" löschen?`)) return;
    try {
      await store.deleteScenario(id);
      info = `"${name}" gelöscht.`;
    } catch (e) {
      err = (e as Error).message;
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
  <div class="modal" role="dialog" aria-labelledby="sc-title">
    <header>
      <h2 id="sc-title">Szenarien</h2>
      <button class="close" onclick={onClose} aria-label="Schließen">✕</button>
    </header>

    <section class="templates">
      <h3>Vorlagen</h3>
      <ul class="tpl-list">
        {#each TEMPLATES as tpl (tpl.id)}
          <li class="tpl-item">
            <span class="tpl-sw" style:background={tpl.color}></span>
            <div class="tpl-main">
              <span class="tpl-name">{tpl.name}</span>
              <span class="tpl-desc">{tpl.desc}</span>
            </div>
            <span class="tpl-pct" class:up={tpl.shockPct > 0} class:down={tpl.shockPct < 0}>
              {tpl.shockPct > 0 ? "+" : ""}{tpl.shockPct} %
            </span>
            <button class="ghost small" onclick={() => applyTemplate(tpl)}>Anwenden</button>
          </li>
        {/each}
      </ul>
    </section>

    <section class="list">
      <h3>Gespeichert</h3>
      {#if store.scenarios.length === 0}
        <p class="empty">Noch keine Szenarien.</p>
      {:else}
        <ul>
          {#each store.scenarios as sc (sc.id)}
            <li>
              <span class="sw" style:background={sc.color}></span>
              <div class="sc-main">
                <div class="sc-name">{sc.name}</div>
                <div class="sc-chips">
                  {#each Object.entries(sc.shocks) as [bid, pct]}
                    {@const bc = batchColor(bid)}
                    {@const exists = bc !== undefined}
                    <span class="chip" class:up={pct > 0} class:down={pct < 0} class:missing={!exists}
                          title={exists ? "" : "Batch existiert nicht mehr"}>
                      {#if bc}<span class="dot" style:background={bc}></span>{/if}
                      {batchName(bid)}: {pct > 0 ? "+" : ""}{pct.toFixed(0)}%
                    </span>
                  {/each}
                </div>
                <div class="sc-date">erstellt {sc.created_at}</div>
              </div>
              <div class="sc-actions">
                <button class="primary small" onclick={() => apply(sc.id)} title="Slider auf diese Werte setzen">Anwenden</button>
                <button class="ghost small" onclick={() => startEdit(sc.id)} title="Bearbeiten" aria-label="Bearbeiten">✎</button>
                <button class="danger small" onclick={() => confirmDelete(sc.id, sc.name)} aria-label="Löschen">✕</button>
              </div>

              {#if editingId === sc.id}
                <div class="edit-form">
                  <div class="edit-row">
                    <label class="grow">
                      <span>Name</span>
                      <input type="text" bind:value={editName} disabled={editSaving} />
                    </label>
                    <div class="palette" role="radiogroup" aria-label="Farbe">
                      {#each PALETTE as c}
                        <button type="button" class="swatch" class:active={c === editColor}
                                style:background={c} onclick={() => (editColor = c)} aria-label={c}></button>
                      {/each}
                    </div>
                  </div>

                  <div class="edit-shocks">
                    <div class="shocks-head">Schocks pro Batch</div>
                    {#if Object.keys(editShocks).length === 0}
                      <p class="hint">Keine Schocks — fügen Sie unten Batches hinzu.</p>
                    {/if}
                    {#each Object.entries(editShocks) as [bid, pct] (bid)}
                      {@const bc = batchColor(bid)}
                      {@const exists = bc !== undefined}
                      <div class="shock-edit-row">
                        {#if bc}<span class="dot" style:background={bc}></span>{:else}<span class="dot missing"></span>{/if}
                        <span class="bn" class:missing={!exists}>{batchName(bid)}</span>
                        <input type="number" min="-100" max="200" step="1"
                               value={pct}
                               oninput={(e) => setEditShock(bid, parseFloat((e.target as HTMLInputElement).value) || 0)}
                               disabled={editSaving} />
                        <span class="unit">%</span>
                        <button type="button" class="danger small" onclick={() => removeEditShock(bid)} aria-label="Entfernen">✕</button>
                      </div>
                    {/each}

                    {#if editAvailableBatches.length > 0}
                      <div class="shock-add-row">
                        <select bind:value={editAddBatchId} disabled={editSaving}>
                          <option value="">— Batch hinzufügen —</option>
                          {#each editAvailableBatches as b (b.id)}
                            <option value={b.id}>{b.name}</option>
                          {/each}
                        </select>
                        <button type="button" class="ghost small" onclick={addEditShock} disabled={!editAddBatchId || editSaving}>+ Hinzufügen</button>
                      </div>
                    {/if}
                  </div>

                  <div class="edit-actions">
                    <button type="button" class="secondary" onclick={cancelEdit} disabled={editSaving}>Abbrechen</button>
                    <button type="button" class="primary" onclick={saveEdit} disabled={editSaving}>
                      {editSaving ? "…" : "Übernehmen"}
                    </button>
                  </div>
                </div>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </section>

    <form onsubmit={save}>
      <h3>Aktuellen Stand speichern</h3>
      {#if hasCurrentStress}
        <div class="preview">
          {#each Object.entries(currentShocks) as [bid, pct]}
            <span class="chip" class:up={pct > 0} class:down={pct < 0}>
              <span class="dot" style:background={batchColor(bid)}></span>
              {batchName(bid)}: {pct > 0 ? "+" : ""}{pct.toFixed(0)}%
            </span>
          {/each}
        </div>
      {:else}
        <p class="hint">Keine Schocks aktiv. Stelle im Workspace einen Stress-Slider ein.</p>
      {/if}

      <div class="row">
        <label class="grow">
          <span>Name (z.B. "Krise 2008")</span>
          <input type="text" bind:value={newName} placeholder="Krise 2008" disabled={saving} />
        </label>
        <div class="palette" role="radiogroup" aria-label="Farbe">
          {#each PALETTE as c}
            <button type="button" class="swatch" class:active={c === newColor}
                    style:background={c} onclick={() => (newColor = c)} aria-label={c}></button>
          {/each}
        </div>
        <button type="submit" class="primary" disabled={saving || !hasCurrentStress}>
          {saving ? "…" : "Speichern"}
        </button>
      </div>
    </form>

    {#if err}<p class="err">{err}</p>{/if}
    {#if info}<p class="info">{info}</p>{/if}
  </div>
</div>

<style>
  .backdrop {
    position: fixed; inset: 0; background: rgba(0,0,0,0.6);
    display: flex; align-items: center; justify-content: center;
    z-index: 100; padding: 1rem;
  }
  .modal {
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px;
    padding: 1.25rem; width: 100%; max-width: 640px;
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
  h3 {
    margin: 0 0 0.5rem; font-size: 0.85rem; color: var(--text);
    text-transform: uppercase; letter-spacing: 0.04em; font-weight: 500;
  }
  .list ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
  .list li {
    display: grid; grid-template-columns: 0.3rem 1fr auto;
    gap: 0.6rem; padding: 0.5rem 0.6rem; align-items: center;
    background: var(--bg-input); border-radius: 5px;
  }
  .sw { width: 0.3rem; height: 2rem; border-radius: 2px; }
  .sc-name { color: var(--text-bright); font-weight: 500; font-size: 0.95rem; }
  .sc-chips { display: flex; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.2rem; }
  .sc-date { color: var(--text-subtle); font-size: 0.72rem; margin-top: 0.15rem; }
  .sc-actions { display: flex; gap: 0.3rem; }
  .chip {
    display: inline-flex; align-items: center; gap: 0.3rem;
    padding: 0.05rem 0.45rem; background: #1b2029; border-radius: 999px;
    font-size: 0.75rem; font-variant-numeric: tabular-nums; color: var(--text-bright);
  }
  .chip.up { color: #66d9a8; }
  .chip.down { color: #ff8a8a; }
  .chip.missing { opacity: 0.5; text-decoration: line-through; }
  .chip .dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; }
  .empty, .hint { color: var(--text-subtle); font-size: 0.85rem; font-style: italic; margin: 0; }
  form { background: var(--bg-input); padding: 0.75rem; border-radius: 6px; display: flex; flex-direction: column; gap: 0.5rem; }
  .preview { display: flex; flex-wrap: wrap; gap: 0.3rem; }
  .row { display: flex; gap: 0.5rem; align-items: end; flex-wrap: wrap; }
  label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.8rem; color: var(--text); }
  label.grow { flex: 1; min-width: 12rem; }
  input {
    background: var(--bg-pane); border: 1px solid var(--border); color: var(--text-bright);
    border-radius: 4px; padding: 0.35rem 0.5rem; font-size: 0.9rem;
  }
  input:focus { outline: none; border-color: #3b82f6; }
  .palette { display: flex; gap: 0.25rem; }
  .swatch {
    width: 1.3rem; height: 1.3rem; border-radius: 3px;
    border: 1px solid var(--border); cursor: pointer;
  }
  .swatch.active { outline: 2px solid #3b82f6; outline-offset: 1px; }
  .primary {
    background: #1d4ed8; color: #fff; border: none; border-radius: 5px;
    padding: 0.4rem 0.9rem; font-size: 0.85rem; cursor: pointer; font-weight: 500;
  }
  .primary:hover:not(:disabled) { background: #2563eb; }
  .primary:disabled { opacity: 0.5; cursor: not-allowed; }
  .primary.small { padding: 0.25rem 0.55rem; font-size: 0.78rem; }
  .danger.small {
    background: none; color: var(--text-subtle); border: 1px solid var(--border);
    border-radius: 5px; padding: 0.25rem 0.5rem; font-size: 0.78rem; cursor: pointer;
  }
  .danger.small:hover { color: #ff6b6b; border-color: #ff6b6b; }
  .ghost.small {
    background: none; color: var(--text); border: 1px solid var(--border);
    border-radius: 5px; padding: 0.25rem 0.5rem; font-size: 0.78rem; cursor: pointer;
  }
  .ghost.small:hover { color: #3b82f6; border-color: #3b82f6; }
  .ghost.small:disabled { opacity: 0.4; cursor: not-allowed; }
  .secondary {
    background: none; color: var(--text); border: 1px solid var(--border);
    border-radius: 5px; padding: 0.4rem 0.9rem; font-size: 0.85rem; cursor: pointer;
  }
  .secondary:hover { background: var(--bg-hover); color: var(--text-bright); }

  /* Edit-Form innerhalb der List-Item-Grid */
  .edit-form {
    grid-column: 1 / -1;
    margin-top: 0.4rem;
    padding: 0.6rem;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    border-radius: 5px;
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }
  .edit-row {
    display: flex;
    gap: 0.6rem;
    align-items: end;
    flex-wrap: wrap;
  }
  .shocks-head {
    color: var(--text);
    font-size: 0.78rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 0.2rem;
  }
  .edit-shocks {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
  }
  .shock-edit-row {
    display: grid;
    grid-template-columns: 0.6rem 1fr 4.5rem auto 1.8rem;
    gap: 0.4rem;
    align-items: center;
    padding: 0.2rem 0.4rem;
    background: var(--bg-card);
    border-radius: 4px;
  }
  .shock-edit-row .bn {
    color: var(--text-bright);
    font-size: 0.85rem;
  }
  .shock-edit-row .bn.missing {
    opacity: 0.5;
    text-decoration: line-through;
  }
  .shock-edit-row .dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
  }
  .shock-edit-row .dot.missing {
    background: #5a2a30;
  }
  .shock-edit-row input {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.2rem 0.35rem;
    font-size: 0.85rem;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .shock-edit-row .unit {
    color: var(--text-subtle);
    font-size: 0.78rem;
  }
  .shock-add-row {
    display: flex;
    gap: 0.4rem;
    align-items: center;
    margin-top: 0.2rem;
  }
  .shock-add-row select {
    flex: 1;
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 4px;
    padding: 0.25rem 0.45rem;
    font-size: 0.85rem;
  }
  .edit-actions {
    display: flex;
    gap: 0.4rem;
    justify-content: flex-end;
  }
  .err {
    background: var(--danger-subtle); color: #ff8a8a; border: 1px solid #5a2a30;
    padding: 0.4rem 0.6rem; border-radius: 5px; font-size: 0.85rem; margin: 0;
  }
  .info {
    background: #1a2f24; color: #66d9a8; border: 1px solid #2a3a32;
    padding: 0.4rem 0.6rem; border-radius: 5px; font-size: 0.85rem; margin: 0;
  }

  /* Templates */
  .tpl-list {
    list-style: none; margin: 0; padding: 0;
    display: flex; flex-direction: column; gap: 0.3rem;
  }
  .tpl-item {
    display: grid;
    grid-template-columns: 0.3rem 1fr auto auto;
    gap: 0.6rem;
    align-items: center;
    padding: 0.45rem 0.6rem;
    background: var(--bg-input);
    border-radius: 5px;
  }
  .tpl-sw { width: 0.3rem; height: 2rem; border-radius: 2px; }
  .tpl-main { display: flex; flex-direction: column; gap: 0.1rem; }
  .tpl-name { color: var(--text-bright); font-weight: 500; font-size: 0.9rem; }
  .tpl-desc { color: var(--text-subtle); font-size: 0.75rem; }
  .tpl-pct {
    font-size: 1rem; font-weight: 700;
    font-variant-numeric: tabular-nums;
    min-width: 4.5rem; text-align: right;
  }
  .tpl-pct.up { color: #66d9a8; }
  .tpl-pct.down { color: #ff8a8a; }
</style>
