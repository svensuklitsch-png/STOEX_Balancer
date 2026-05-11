<script lang="ts">
  import { onMount } from "svelte";
  import type { StocksResponse, TreeNode } from "./types";
  import TreeView from "./TreeView.svelte";

  let tree = $state<TreeNode[]>([]);
  let error = $state<string | null>(null);
  let loading = $state(true);

  onMount(async () => {
    try {
      const res = await fetch("/api/stocks");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: StocksResponse = await res.json();
      tree = data.tree;
    } catch (e) {
      error = (e as Error).message;
    } finally {
      loading = false;
    }
  });
</script>

<main>
  <header>
    <h1>stoex_balancer</h1>
    <span class="phase">Phase 1 — Skeleton</span>
  </header>

  <section class="panel">
    <h2>Stamm-Liste</h2>
    {#if loading}
      <p class="muted">Lade…</p>
    {:else if error}
      <p class="error">Fehler: {error}</p>
    {:else if tree.length === 0}
      <p class="muted">Keine Stocks angelegt.</p>
    {:else}
      <TreeView nodes={tree} />
    {/if}
  </section>
</main>

<style>
  :global(html, body) {
    margin: 0;
    padding: 0;
    background: #0f1115;
    color: #e6e6e6;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  main {
    max-width: 800px;
    margin: 0 auto;
    padding: 1.5rem;
  }
  header {
    display: flex;
    align-items: baseline;
    gap: 0.75rem;
    border-bottom: 1px solid #2a2e36;
    padding-bottom: 0.75rem;
    margin-bottom: 1.5rem;
  }
  h1 {
    margin: 0;
    font-size: 1.4rem;
  }
  .phase {
    color: #7a818a;
    font-size: 0.85rem;
  }
  .panel {
    background: #161a21;
    border: 1px solid #2a2e36;
    border-radius: 8px;
    padding: 1rem;
  }
  h2 {
    margin: 0 0 0.75rem;
    font-size: 1rem;
    color: #a8b0bb;
    font-weight: 500;
  }
  .muted {
    color: #7a818a;
  }
  .error {
    color: #ff6b6b;
  }
</style>
