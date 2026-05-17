<script lang="ts">
  import { INVESTORS } from "./lib/investors";
  import InvestorAvatar from "./InvestorAvatar.svelte";

  interface Props {
    side: "left" | "right";
  }
  let { side }: Props = $props();

  const list = $derived(INVESTORS.filter((i) => i.side === side));
  const title = $derived(side === "left" ? "Vernunft" : "Spekulation");
  const subtitle = $derived(side === "left" ? "Value · Patience" : "Risk · Leverage");
  const headerIcon = $derived(side === "left" ? "🐂" : "🐻");
  const headerTip = $derived(
    side === "left"
      ? "Disziplinierte Investoren — Value, Index, Contrarian. Erinnerung: lieber langsam reich werden."
      : "Spekulanten / Pump-Manipulatoren / Macro-Risk-Takers. Erinnerung: das schnelle Geld kommt mit Knall.",
  );
</script>

<aside class="col side-{side}" aria-label={`${title}-Investoren`}>
  <header title={headerTip}>
    <span class="hdr-icon">{headerIcon}</span>
    <span class="hdr-label">{title}</span>
    <span class="hdr-sub">{subtitle}</span>
  </header>
  <div class="stack">
    {#each list as inv (inv.id)}
      <InvestorAvatar investor={inv} />
    {/each}
  </div>
</aside>

<style>
  .col {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    height: 100%;
    min-height: 0;
    overflow-y: auto;
    padding: 0.2rem 0;
  }
  .side-left {
    border-right: 1px solid var(--border);
  }
  .side-right {
    border-left: 1px solid var(--border);
  }
  header {
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
    gap: 0.05rem;
    padding: 0.3rem 0.15rem;
    border-bottom: 1px solid var(--border);
    cursor: help;
  }
  .hdr-icon {
    font-size: 1.1rem;
  }
  .hdr-label {
    font-size: 0.68rem;
    color: #c8ccd2;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }
  .hdr-sub {
    font-size: 0.58rem;
    color: var(--text-subtle);
    font-style: italic;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 0.2rem;
  }
</style>
