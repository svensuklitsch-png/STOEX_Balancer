<script lang="ts">
  import { store } from "./lib/stores.svelte";
  import type { PortfolioExport, PortfolioMeta } from "./types";

  let open = $state(false);
  let manageMode = $state(false);
  let renamingId = $state<string | null>(null);
  let renameDraft = $state("");

  let fileInput: HTMLInputElement | null = $state(null);

  const idx = $derived(store.portfolioIndex);
  const portfolios = $derived<PortfolioMeta[]>(idx?.portfolios ?? []);
  const activeId = $derived<string>(idx?.active_id ?? "default");
  const activeMeta = $derived<PortfolioMeta | undefined>(
    portfolios.find((p) => p.id === activeId),
  );
  const currentName = $derived(activeMeta?.name ?? "Portfolio");

  function close() {
    open = false;
    manageMode = false;
    renamingId = null;
  }

  $effect(() => {
    if (!open) return;
    // pointerdown statt click: feuert _vor_ State-Update und DOM-Re-Render.
    // Sonst kann ein onclick-Handler (z.B. "Verwalten") manageMode wechseln und
    // damit den ursprünglich geklickten Button aus dem DOM entfernen — danach
    // gibt closest(".switcher") für das orphan Element null zurück und das
    // Menü würde fälschlich geschlossen.
    const handler = (e: PointerEvent) => {
      const t = e.target as HTMLElement | null;
      if (!t || !t.closest(".switcher")) close();
    };
    document.addEventListener("pointerdown", handler);
    return () => document.removeEventListener("pointerdown", handler);
  });

  async function selectPortfolio(id: string) {
    if (id === activeId) {
      close();
      return;
    }
    close();
    await store.switchPortfolio(id);
  }

  async function createNew() {
    close();
    const name = window.prompt("Name des neuen Portfolios?", "Neues Portfolio");
    if (!name || !name.trim()) return;
    await store.createPortfolio(name.trim());
  }

  function triggerImport() {
    fileInput?.click();
  }

  /** Aus "Kumpel-Portfolio.stoex.json" → "Kumpel-Portfolio". */
  function defaultNameFromFilename(filename: string): string {
    return filename
      .replace(/\.stoex\.json$/i, "")
      .replace(/\.json$/i, "")
      .replace(/[_]+/g, " ")
      .trim();
  }

  async function onFileChosen(e: Event) {
    const f = (e.target as HTMLInputElement).files?.[0];
    if (!f) return;
    try {
      const text = await f.text();
      const data = JSON.parse(text) as PortfolioExport;
      const suggested = defaultNameFromFilename(f.name);
      const chosen = window.prompt(
        "Name für das importierte Portfolio:",
        suggested || data.portfolio?.name || "Importiert",
      );
      if (chosen === null) return; // abgebrochen
      const finalName = chosen.trim();
      close();
      await store.importPortfolio(data, finalName);
    } catch (err) {
      alert(`Import fehlgeschlagen: ${(err as Error).message}`);
    } finally {
      if (fileInput) fileInput.value = "";
    }
  }

  function sanitizeFilename(s: string): string {
    return s.replace(/[\\/:*?"<>|]/g, "_").trim() || "portfolio";
  }

  async function exportActive() {
    try {
      const data = await store.exportPortfolio(activeId);
      const defaultName = `${sanitizeFilename(data.portfolio.name || "portfolio")}.stoex.json`;
      const chosen = window.prompt("Dateiname für den Export:", defaultName);
      if (chosen === null) return;
      let filename = sanitizeFilename(chosen);
      if (!/\.json$/i.test(filename)) filename += ".json";
      close();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      alert(`Export fehlgeschlagen: ${(err as Error).message}`);
    }
  }

  function startRename(p: PortfolioMeta) {
    renamingId = p.id;
    renameDraft = p.name;
  }

  async function commitRename(p: PortfolioMeta) {
    const name = renameDraft.trim();
    renamingId = null;
    if (!name || name === p.name) return;
    await store.renamePortfolio(p.id, name);
  }

  async function doDelete(p: PortfolioMeta) {
    if (!confirm(`Portfolio "${p.name}" wirklich löschen?`)) return;
    await store.deletePortfolio(p.id);
  }
</script>

<div class="switcher">
  <button
    class="trigger"
    class:loading={store.switchingPortfolio}
    onclick={() => (open = !open)}
    title="Portfolio wechseln / verwalten"
  >
    <span class="folder">📁</span>
    <span class="name">{currentName}</span>
    <span class="arrow" class:up={open}>▾</span>
  </button>

  <input
    type="file"
    accept=".json,application/json"
    bind:this={fileInput}
    onchange={onFileChosen}
    style="display:none"
  />

  {#if open}
    <div class="menu" role="menu">
      {#if !manageMode}
        <div class="section-label">Portfolios</div>
        <ul class="list">
          {#each portfolios as p (p.id)}
            <li>
              <button
                class="item"
                class:active={p.id === activeId}
                onclick={() => selectPortfolio(p.id)}
              >
                <span class="check">{p.id === activeId ? "✓" : ""}</span>
                <span class="item-name">{p.name}</span>
              </button>
            </li>
          {/each}
        </ul>
        <div class="sep"></div>
        <button class="item action" onclick={createNew}>
          <span class="icon">+</span> Neues Portfolio
        </button>
        <button class="item action" onclick={triggerImport}>
          <span class="icon">↑</span> Importieren…
        </button>
        <button class="item action" onclick={exportActive}>
          <span class="icon">↓</span> Aktives exportieren
        </button>
        <button class="item action" onclick={() => (manageMode = true)}>
          <span class="icon">⚙</span> Verwalten…
        </button>
      {:else}
        <div class="section-label">Verwalten</div>
        <ul class="list">
          {#each portfolios as p (p.id)}
            <li class="manage-row">
              {#if renamingId === p.id}
                <input
                  class="rename"
                  bind:value={renameDraft}
                  onkeydown={(e) => {
                    if (e.key === "Enter") commitRename(p);
                    else if (e.key === "Escape") renamingId = null;
                  }}
                  onblur={() => commitRename(p)}
                  autofocus
                />
              {:else}
                <span class="item-name" class:active={p.id === activeId}>
                  {p.id === activeId ? "● " : ""}{p.name}
                </span>
                <span class="manage-actions">
                  <button class="micro" title="Umbenennen" onclick={() => startRename(p)}>✎</button>
                  <button
                    class="micro danger"
                    title={p.id === activeId
                      ? "Aktives Portfolio kann nicht gelöscht werden"
                      : portfolios.length <= 1
                      ? "Letztes Portfolio kann nicht gelöscht werden"
                      : "Löschen"}
                    disabled={p.id === activeId || portfolios.length <= 1}
                    onclick={() => doDelete(p)}
                  >✕</button>
                </span>
              {/if}
            </li>
          {/each}
        </ul>
        <div class="sep"></div>
        <button class="item action" onclick={() => (manageMode = false)}>
          ← Zurück
        </button>
      {/if}
    </div>
  {/if}
</div>

<style>
  .switcher {
    position: relative;
    display: inline-block;
  }
  .trigger {
    background: var(--bg-hover);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 6px;
    padding: 0.35rem 0.7rem;
    font-size: 0.9rem;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    font-weight: 500;
    transition: background 100ms, border-color 100ms;
  }
  .trigger:hover {
    background: #232934;
    border-color: #3b4252;
  }
  .trigger.loading {
    opacity: 0.6;
    cursor: wait;
  }
  .folder { font-size: 0.95rem; }
  .name {
    max-width: 16rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .arrow {
    color: var(--text-subtle);
    font-size: 0.75rem;
    transition: transform 120ms;
  }
  .arrow.up { transform: rotate(180deg); }

  .menu {
    position: absolute;
    top: calc(100% + 0.35rem);
    left: 0;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 0.35rem;
    min-width: 18rem;
    z-index: 100;
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.5);
    display: flex;
    flex-direction: column;
    gap: 0.1rem;
  }
  .section-label {
    color: var(--text-subtle);
    font-size: 0.66rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 0.35rem 0.5rem 0.2rem;
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.05rem;
  }
  .item {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    width: 100%;
    text-align: left;
    background: none;
    border: none;
    color: var(--text-bright);
    padding: 0.35rem 0.5rem;
    border-radius: 4px;
    cursor: pointer;
    font-size: 0.85rem;
    font-family: inherit;
  }
  .item:hover {
    background: var(--bg-hover);
  }
  .item.active {
    background: #1d2a3a;
    color: #66d9a8;
  }
  .check {
    width: 0.9rem;
    color: #66d9a8;
    font-weight: 600;
    text-align: center;
  }
  .item-name {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .item-name.active {
    color: #66d9a8;
    font-weight: 500;
  }
  .sep {
    height: 1px;
    background: var(--border);
    margin: 0.35rem 0;
  }
  .icon {
    color: #66d9a8;
    width: 0.9rem;
    text-align: center;
    font-weight: 600;
  }
  .item.action:hover .icon {
    color: #88e9b8;
  }
  .manage-row {
    display: flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.25rem 0.5rem;
    border-radius: 4px;
  }
  .manage-row:hover {
    background: var(--bg-hover);
  }
  .manage-actions {
    display: inline-flex;
    gap: 0.15rem;
  }
  .micro {
    background: none;
    border: 1px solid transparent;
    color: var(--text);
    cursor: pointer;
    padding: 0.1rem 0.35rem;
    border-radius: 4px;
    font-size: 0.8rem;
  }
  .micro:hover:not(:disabled) {
    background: var(--bg-hover);
    border-color: #3b4252;
  }
  .micro.danger:hover:not(:disabled) {
    color: #ff6b6b;
    border-color: #ff6b6b;
  }
  .micro:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }
  .rename {
    flex: 1;
    background: var(--bg-pane);
    border: 1px solid #3b82f6;
    color: var(--text-bright);
    border-radius: 4px;
    padding: 0.2rem 0.4rem;
    font-size: 0.85rem;
    font-family: inherit;
  }
</style>
