<script lang="ts">
  import type { TreeNode } from "./types";
  import TreeView from "./TreeView.svelte";

  interface Props {
    nodes: TreeNode[];
  }
  let { nodes }: Props = $props();
</script>

<ul>
  {#each nodes as node (node.id)}
    <li>
      {#if node.type === "group"}
        <div class="group">📁 {node.name}</div>
        {#if node.children.length}
          <TreeView nodes={node.children} />
        {/if}
      {:else}
        <div class="stock">
          <span class="ticker">{node.ticker}</span>
          <span class="name">{node.name}</span>
          <span class="ccy">{node.currency}</span>
        </div>
      {/if}
    </li>
  {/each}
</ul>

<style>
  ul {
    list-style: none;
    margin: 0;
    padding-left: 1rem;
  }
  li {
    margin: 0.25rem 0;
  }
  .group {
    color: #a8b0bb;
    font-weight: 500;
  }
  .stock {
    display: grid;
    grid-template-columns: 6rem 1fr 3rem;
    gap: 0.5rem;
    padding: 0.25rem 0.5rem;
    border-radius: 4px;
  }
  .stock:hover {
    background: #1c2129;
  }
  .ticker {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    color: #66d9a8;
  }
  .name {
    color: #e6e6e6;
  }
  .ccy {
    color: #7a818a;
    font-size: 0.85rem;
    text-align: right;
  }
</style>
