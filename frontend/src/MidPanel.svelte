<script lang="ts">
  import SimPanel from "./SimPanel.svelte";
  import Dashboard from "./Dashboard.svelte";
  import Correlation from "./Correlation.svelte";

  type MidTab = "sim" | "dashboard" | "correlation";
  const STORAGE_KEY = "stoex.midpanel.tab";

  function loadTab(): MidTab {
    if (typeof localStorage === "undefined") return "sim";
    const v = localStorage.getItem(STORAGE_KEY);
    return v === "dashboard" ? "dashboard" : "sim";
  }

  let tab = $state<MidTab>(loadTab());
  let midEl = $state<HTMLDivElement | null>(null);
  let isFullscreen = $state(false);

  $effect(() => {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(STORAGE_KEY, tab);
  });

  $effect(() => {
    const handler = () => {
      isFullscreen = !!document.fullscreenElement;
    };
    document.addEventListener("fullscreenchange", handler);
    return () => document.removeEventListener("fullscreenchange", handler);
  });

  function toggleFullscreen() {
    if (!midEl) return;
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      midEl.requestFullscreen();
    }
  }
</script>

<div class="mid" bind:this={midEl}>
  <div class="tab-bar">
    <div class="tabs" role="tablist" aria-label="Mittelspalte">
      <button
        role="tab"
        aria-selected={tab === "sim"}
        class:active={tab === "sim"}
        onclick={() => (tab = "sim")}
      >
        Simulation
      </button>
      <button
        role="tab"
        aria-selected={tab === "dashboard"}
        class:active={tab === "dashboard"}
        onclick={() => (tab = "dashboard")}
      >
        Dashboard
      </button>
      <button
        role="tab"
        aria-selected={tab === "correlation"}
        class:active={tab === "correlation"}
        onclick={() => (tab = "correlation")}
      >
        Korrelation
      </button>
    </div>

    <button
      class="fs-btn"
      onclick={toggleFullscreen}
      title={isFullscreen ? "Vollbild beenden (Esc)" : "Vollbild"}
      aria-label={isFullscreen ? "Vollbild beenden" : "Vollbild"}
    >
      {#if isFullscreen}
        <!-- Compress icon -->
        <svg viewBox="0 0 16 16" fill="currentColor" width="15" height="15">
          <path d="M5.5 0v1.5H1.5v4H0V0h5.5zm5 0h5.5v5.5H14.5v-4h-4V0zM0 10.5h1.5v4h4V16H0v-5.5zm14.5 4v-4H16V16h-5.5v-1.5h4z"/>
        </svg>
      {:else}
        <!-- Expand icon -->
        <svg viewBox="0 0 16 16" fill="currentColor" width="15" height="15">
          <path d="M0 0h5.5v1.5h-4v4H0V0zm10.5 0H16v5.5h-1.5v-4h-4V0zM0 10.5h1.5v4h4V16H0v-5.5zm14.5 0V16h-5.5v-1.5h4v-4H16z"/>
        </svg>
      {/if}
    </button>
  </div>

  <div class="content">
    {#if tab === "sim"}
      <SimPanel />
    {:else if tab === "dashboard"}
      <Dashboard />
    {:else}
      <Correlation />
    {/if}
  </div>
</div>

<style>
  .mid {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    height: 100%;
    min-height: 0;
  }

  .tab-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .tabs {
    display: inline-flex;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 0.15rem;
    gap: 0.1rem;
  }
  .tabs button {
    background: none;
    border: none;
    color: var(--text);
    padding: 0.35rem 0.85rem;
    border-radius: 4px;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
  }
  .tabs button:hover:not(.active) {
    background: var(--bg-hover);
    color: var(--text-bright);
  }
  .tabs button.active {
    background: #1d4ed8;
    color: #fff;
  }

  .fs-btn {
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--bg-input);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: var(--text);
    width: 2rem;
    height: 2rem;
    cursor: pointer;
    flex-shrink: 0;
  }
  .fs-btn:hover {
    background: var(--bg-hover);
    color: var(--text-bright);
    border-color: var(--border-strong);
  }

  .content {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
  }

  /* Vollbild-Modus */
  .mid:fullscreen {
    background: var(--bg-base);
    padding: 1rem;
    overflow-y: auto;
    gap: 0.5rem;
  }
  .mid:fullscreen .content {
    overflow-y: auto;
  }
</style>
