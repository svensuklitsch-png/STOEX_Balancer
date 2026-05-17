<script lang="ts">
  interface Props {
    value: number;
    onChange: (v: number) => void;
    ariaLabel?: string;
  }
  let { value, onChange, ariaLabel = "Stückzahl" }: Props = $props();

  /** Formatiert die externe Zahl für die Anzeige (DE-Komma, bis zu 2 NK).
   * Ganzzahlen ohne Nachkommastellen — z.B. 30, nicht "30,00". */
  function fmt(n: number): string {
    if (!isFinite(n)) return "";
    if (n === 0) return "0";
    if (n === Math.trunc(n)) return n.toString();
    return n.toLocaleString("de-DE", {
      maximumFractionDigits: 2,
      useGrouping: false,
    });
  }

  /** Akzeptiert "2,5" und "2.5". Leerer Input → 0. Negativ/NaN → null (ignorieren). */
  function parse(raw: string): number | null {
    const cleaned = raw.trim().replace(",", ".");
    if (cleaned === "") return 0;
    const n = parseFloat(cleaned);
    if (Number.isNaN(n) || n < 0) return null;
    return n;
  }

  let text = $state(fmt(value));
  let lastExternal = value;
  // Wenn der Store den Wert von außen ändert (z.B. Reset, oder DnD verschiebt
  // ein Holding), die Anzeige neu setzen — aber nicht überschreiben, während
  // der User gerade tippt und sein Eingabewert numerisch demselben Wert entspricht.
  $effect(() => {
    if (value !== lastExternal) {
      const localParsed = parse(text);
      if (localParsed === null || localParsed !== value) {
        text = fmt(value);
      }
      lastExternal = value;
    }
  });

  function onInput(e: Event) {
    const raw = (e.target as HTMLInputElement).value;
    text = raw;
    const n = parse(raw);
    if (n !== null) onChange(n);
  }

  function onBlur() {
    // Beim Verlassen Eingabe normalisieren — leere/ungültige Eingabe → 0
    const n = parse(text);
    text = fmt(n ?? 0);
    if (n === null) onChange(0);
  }
</script>

<input
  type="text"
  inputmode="decimal"
  pattern="[0-9]*[.,]?[0-9]*"
  class="qty"
  value={text}
  oninput={onInput}
  onblur={onBlur}
  aria-label={ariaLabel}
/>

<style>
  .qty {
    background: var(--bg-pane);
    border: 1px solid var(--border);
    color: var(--text-bright);
    border-radius: 3px;
    padding: 0.15rem 0.35rem;
    font-size: 0.85rem;
    width: 100%;
    text-align: right;
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
  }
  .qty:focus {
    outline: none;
    border-color: #3b82f6;
  }
</style>
