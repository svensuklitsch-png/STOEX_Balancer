<script lang="ts">
  import SimPanel from "./SimPanel.svelte";
  import Dashboard from "./Dashboard.svelte";

  type MidTab = "sim" | "dashboard";
  const STORAGE_KEY = "stoex.midpanel.tab";

  function loadTab(): MidTab {
    if (typeof localStorage === "undefined") return "sim";
    const v = localStorage.getItem(STORAGE_KEY);
    return v === "dashboard" ? "dashboard" : "sim";
  }

  let tab = $state<MidTab>(loadTab());
  $effect(() => {
    if (typeof localStorage === "undefined") return;
    localStorage.setItem(STORAGE_KEY, tab);
  });
</script>

<div class="mid">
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
  </div>

  <div class="content">
    {#if tab === "sim"}
      <SimPanel />
    {:else}
      <Dashboard />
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
  .tabs {
    display: inline-flex;
    background: #11141a;
    border: 1px solid #2a2e36;
    border-radius: 6px;
    padding: 0.15rem;
    gap: 0.1rem;
    align-self: flex-start;
  }
  .tabs button {
    background: none;
    border: none;
    color: #a8b0bb;
    padding: 0.35rem 0.85rem;
    border-radius: 4px;
    font-size: 0.85rem;
    cursor: pointer;
    font-weight: 500;
  }
  .tabs button:hover:not(.active) {
    background: #1c2129;
    color: #e6e6e6;
  }
  .tabs button.active {
    background: #1d4ed8;
    color: #fff;
  }
  .content {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
  }
</style>
