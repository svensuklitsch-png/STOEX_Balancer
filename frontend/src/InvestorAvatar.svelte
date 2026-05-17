<script lang="ts">
  import type { Investor } from "./lib/investors";

  interface Props {
    investor: Investor;
  }
  let { investor }: Props = $props();

  const tooltip = $derived(
    `${investor.name}\n${investor.title}\n\n„${investor.quote}"`,
  );
</script>

<div class="wrap" title={tooltip} role="img" aria-label={`Karikatur von ${investor.name}`}>
  <svg viewBox="0 0 60 80" class="ava">
    <!-- Hintergrund-Kreis: Stimmungs-Farbcode -->
    <circle cx="30" cy="38" r="28" fill={investor.bgColor} opacity="0.35" />

    <!-- Schultern / Anzug -->
    <path d="M 4 80 L 18 58 L 30 64 L 42 58 L 56 80 Z"
          fill={investor.suitColor} />
    <!-- Krawatten-Andeutung -->
    <path d="M 30 64 L 27 68 L 30 80 L 33 68 Z"
          fill="#5a1a1a" opacity="0.85" />
    <!-- Hemd-Kragen -->
    <path d="M 24 60 L 30 65 L 36 60 L 33 66 L 30 67 L 27 66 Z"
          fill="#f5f5f5" />

    <!-- Hals -->
    <rect x="26" y="52" width="8" height="9" fill={investor.skinColor} />

    <!-- Kopf -->
    <ellipse cx="30" cy="32" rx="15" ry="18" fill={investor.skinColor} />

    <!-- Ohren -->
    <ellipse cx="14.5" cy="33" rx="2" ry="3" fill={investor.skinColor} />
    <ellipse cx="45.5" cy="33" rx="2" ry="3" fill={investor.skinColor} />

    <!-- Haare ---------------------------------------------------------- -->
    {#if investor.hair === "white-thin"}
      <!-- Dünnes weißes Haar, Scheitel mittig -->
      <path d="M 14 23 Q 30 8 46 23 Q 46 26 42 24 Q 30 17 18 24 Q 14 26 14 23 Z"
            fill={investor.hairColor} />
    {:else if investor.hair === "gray-thin"}
      <path d="M 14 22 Q 30 10 46 22 Q 46 26 42 23 Q 30 17 18 23 Q 14 26 14 22 Z"
            fill={investor.hairColor} />
    {:else if investor.hair === "wild-dark"}
      <!-- Wirr / zerzaust: gezackte obere Linie -->
      <path d="M 14 22 L 17 13 L 20 20 L 24 10 L 28 18 L 32 9 L 36 18 L 40 11 L 44 20 L 46 14 L 46 26 Q 30 18 14 26 Z"
            fill={investor.hairColor} />
    {:else if investor.hair === "slicked-back"}
      <!-- Glattgekämmt nach hinten -->
      <path d="M 14 21 Q 30 10 46 21 L 46 28 Q 42 20 38 21 Q 30 18 22 21 Q 18 20 14 28 Z"
            fill={investor.hairColor} />
      <!-- Stirn-Wellenlinie -->
      <line x1="20" y1="22" x2="40" y2="22" stroke="#000" stroke-width="0.5" opacity="0.3" />
    {:else if investor.hair === "side-gray"}
      <!-- Seitlich, oben kahl -->
      <path d="M 14 32 Q 12 22 18 22 Q 22 24 22 26 Q 22 24 28 24 Q 32 24 32 26 Q 32 24 38 22 Q 46 22 46 32 Q 44 28 40 26 Q 30 22 20 26 Q 16 28 14 32 Z"
            fill={investor.hairColor} />
    {:else if investor.hair === "bald"}
      <!-- nichts -->
    {/if}

    <!-- Augenbrauen ---------------------------------------------------- -->
    {#if investor.brows === "raised"}
      <path d="M 19 28 Q 22 26 25 28" stroke="#3a2010" stroke-width="1.5" fill="none" stroke-linecap="round" />
      <path d="M 35 28 Q 38 26 41 28" stroke="#3a2010" stroke-width="1.5" fill="none" stroke-linecap="round" />
    {:else if investor.brows === "furrowed"}
      <path d="M 19 30 L 25 28" stroke="#3a2010" stroke-width="1.6" stroke-linecap="round" />
      <path d="M 35 28 L 41 30" stroke="#3a2010" stroke-width="1.6" stroke-linecap="round" />
    {:else}
      <line x1="20" y1="29" x2="25" y2="29" stroke="#3a2010" stroke-width="1.4" stroke-linecap="round" />
      <line x1="35" y1="29" x2="40" y2="29" stroke="#3a2010" stroke-width="1.4" stroke-linecap="round" />
    {/if}

    <!-- Augen + Brille ------------------------------------------------- -->
    {#if investor.glasses === "thick"}
      <circle cx="22" cy="33" r="5" fill="rgba(255,255,255,0.25)" stroke="#222" stroke-width="2" />
      <circle cx="38" cy="33" r="5" fill="rgba(255,255,255,0.25)" stroke="#222" stroke-width="2" />
      <line x1="27" y1="33" x2="33" y2="33" stroke="#222" stroke-width="2" />
      <circle cx="22" cy="33" r="1.4" fill="#111" />
      <circle cx="38" cy="33" r="1.4" fill="#111" />
    {:else if investor.glasses === "rim"}
      <circle cx="22" cy="33" r="3.8" fill="rgba(255,255,255,0.15)" stroke="#555" stroke-width="1" />
      <circle cx="38" cy="33" r="3.8" fill="rgba(255,255,255,0.15)" stroke="#555" stroke-width="1" />
      <line x1="25.8" y1="33" x2="34.2" y2="33" stroke="#555" stroke-width="1" />
      <circle cx="22" cy="33" r="1.4" fill="#111" />
      <circle cx="38" cy="33" r="1.4" fill="#111" />
    {:else}
      <circle cx="22" cy="33" r="1.7" fill="#111" />
      <circle cx="38" cy="33" r="1.7" fill="#111" />
    {/if}

    <!-- Nase ----------------------------------------------------------- -->
    <path d="M 30 35 L 28 41 L 30 42 L 32 41 Z" fill="rgba(0,0,0,0.08)" />

    <!-- Mund ----------------------------------------------------------- -->
    {#if investor.mouth === "smile"}
      <path d="M 23 46 Q 30 52 37 46" stroke="#332" stroke-width="1.6" fill="none" stroke-linecap="round" />
    {:else if investor.mouth === "smirk"}
      <path d="M 23 47 Q 30 50 37 44" stroke="#332" stroke-width="1.6" fill="none" stroke-linecap="round" />
    {:else if investor.mouth === "frown"}
      <path d="M 23 48 Q 30 44 37 48" stroke="#332" stroke-width="1.6" fill="none" stroke-linecap="round" />
    {:else if investor.mouth === "open"}
      <ellipse cx="30" cy="47" rx="3" ry="2" fill="#222" />
    {:else}
      <line x1="25" y1="47" x2="35" y2="47" stroke="#332" stroke-width="1.6" stroke-linecap="round" />
    {/if}

    <!-- Akzent-Symbol ------------------------------------------------- -->
    {#if investor.accessory}
      <text x="48" y="68" font-size="12">{investor.accessory}</text>
    {/if}
  </svg>
  <span class="name">{investor.short}</span>
</div>

<style>
  .wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.1rem;
    padding: 0.25rem 0.15rem;
    cursor: help;
    border-radius: 6px;
    transition: background 100ms, transform 150ms;
  }
  .wrap:hover {
    background: var(--bg-hover);
    transform: translateY(-1px);
  }
  .ava {
    width: 100%;
    aspect-ratio: 3 / 4;
    max-width: 60px;
    display: block;
  }
  .name {
    font-size: 0.62rem;
    color: var(--text);
    text-align: center;
    font-weight: 500;
    letter-spacing: 0.02em;
  }
</style>
