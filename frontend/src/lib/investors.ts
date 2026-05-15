/**
 * Datenmodell für die Investoren-Karikaturen in den schmalen Aussen-Säulen.
 *
 * Links = "Vernunft"  (Value, Defensive, Contrarian): Buffett, Burry, Munger, Bogle, Lynch
 * Rechts = "Spekulation" (High-Risk, Macro-Plays, Pump):                Belfort, Livermore, Soros, Icahn, Hwang
 *
 * Avatare sind keine realistischen Portraits — bewusst generic gehaltene
 * Strichmännchen-Karikaturen aus wenigen SVG-Primitiven, damit Persönlichkeits-
 * rechte/Likeness-Rights respektiert bleiben.
 */

export type HairStyle =
  | "white-thin"
  | "gray-thin"
  | "wild-dark"
  | "slicked-back"
  | "bald"
  | "side-gray";

export type GlassesStyle = "none" | "rim" | "thick";
export type MouthStyle = "smile" | "smirk" | "neutral" | "frown" | "open";
export type BrowsStyle = "normal" | "raised" | "furrowed";

export interface Investor {
  id: string;
  name: string;
  short: string;
  title: string;
  side: "left" | "right";
  quote: string;
  hair: HairStyle;
  hairColor: string;
  glasses: GlassesStyle;
  mouth: MouthStyle;
  brows: BrowsStyle;
  bgColor: string;
  suitColor: string;
  skinColor: string;
  accessory: string; // Emoji unten rechts
}

export const INVESTORS: Investor[] = [
  // ---- LINKS — Vernunft / Value / Contrarian ----
  {
    id: "buffett",
    name: "Warren Buffett",
    short: "Buffett",
    title: "Berkshire Hathaway · Value Investor",
    side: "left",
    quote:
      "Sei ängstlich, wenn andere gierig sind. Sei gierig, wenn andere ängstlich sind.",
    hair: "white-thin",
    hairColor: "#e8e8e8",
    glasses: "rim",
    mouth: "smile",
    brows: "raised",
    bgColor: "#1e3a2e",
    suitColor: "#1f2a36",
    skinColor: "#f0d3b1",
    accessory: "🥤",
  },
  {
    id: "burry",
    name: "Michael Burry",
    short: "Burry",
    title: "Scion Capital · The Big Short",
    side: "left",
    quote:
      "Die meisten Leute sehen Crashs nicht kommen, weil sie sie nicht sehen wollen.",
    hair: "wild-dark",
    hairColor: "#3a2820",
    glasses: "none",
    mouth: "neutral",
    brows: "furrowed",
    bgColor: "#2a3a2e",
    suitColor: "#222",
    skinColor: "#e8c8a8",
    accessory: "🩺",
  },
  {
    id: "munger",
    name: "Charlie Munger",
    short: "Munger",
    title: "Berkshire Hathaway · Sit-on-your-ass-Investing",
    side: "left",
    quote: "Umkehr — denke immer rückwärts.",
    hair: "side-gray",
    hairColor: "#bbb",
    glasses: "thick",
    mouth: "smirk",
    brows: "furrowed",
    bgColor: "#1e3a2e",
    suitColor: "#2a2f38",
    skinColor: "#eccfa8",
    accessory: "🧐",
  },
  {
    id: "bogle",
    name: "John Bogle",
    short: "Bogle",
    title: "Vanguard · Index-Fund-Pionier",
    side: "left",
    quote:
      "Such nicht die Nadel im Heuhaufen — kauf einfach den ganzen Heuhaufen.",
    hair: "white-thin",
    hairColor: "#dcdcdc",
    glasses: "rim",
    mouth: "neutral",
    brows: "normal",
    bgColor: "#1e3a2e",
    suitColor: "#1a2230",
    skinColor: "#f0d3b1",
    accessory: "📊",
  },
  {
    id: "lynch",
    name: "Peter Lynch",
    short: "Lynch",
    title: "Magellan Fund · Buy What You Know",
    side: "left",
    quote:
      "Wisse, was du besitzt, und wisse, warum du es besitzt.",
    hair: "gray-thin",
    hairColor: "#cccccc",
    glasses: "rim",
    mouth: "smile",
    brows: "raised",
    bgColor: "#1e3a2e",
    suitColor: "#243348",
    skinColor: "#f0d3b1",
    accessory: "🌱",
  },

  // ---- RECHTS — Spekulation / High Risk / Macro ----
  {
    id: "belfort",
    name: "Jordan Belfort",
    short: "Belfort",
    title: "Stratton Oakmont · The Wolf of Wall Street",
    side: "right",
    quote:
      "Das Einzige zwischen dir und deinem Ziel ist die Geschichte, die du dir erzählst.",
    hair: "slicked-back",
    hairColor: "#1a1a1a",
    glasses: "none",
    mouth: "smirk",
    brows: "raised",
    bgColor: "#3a1e1e",
    suitColor: "#0a0a0a",
    skinColor: "#f4d5b3",
    accessory: "🐺",
  },
  {
    id: "livermore",
    name: "Jesse Livermore",
    short: "Livermore",
    title: "Boy Plunger · Speculator",
    side: "right",
    quote:
      "Es gibt nichts Neues an der Wall Street. Kann es auch nicht geben.",
    hair: "bald",
    hairColor: "#000",
    glasses: "none",
    mouth: "neutral",
    brows: "furrowed",
    bgColor: "#3a1e1e",
    suitColor: "#1f1818",
    skinColor: "#ecd0a8",
    accessory: "📉",
  },
  {
    id: "soros",
    name: "George Soros",
    short: "Soros",
    title: "Quantum Fund · Reflexivität",
    side: "right",
    quote:
      "Es zählt nicht, ob du recht hast — sondern wieviel du verdienst, wenn du recht hast.",
    hair: "white-thin",
    hairColor: "#e0e0e0",
    glasses: "rim",
    mouth: "smirk",
    brows: "raised",
    bgColor: "#3a2a1e",
    suitColor: "#28242a",
    skinColor: "#eccfa8",
    accessory: "🌐",
  },
  {
    id: "icahn",
    name: "Carl Icahn",
    short: "Icahn",
    title: "Icahn Enterprises · Aktivist",
    side: "right",
    quote:
      "Wenn alle Investoren gleich denken, liegen sie meistens falsch.",
    hair: "white-thin",
    hairColor: "#e8e8e8",
    glasses: "rim",
    mouth: "smirk",
    brows: "furrowed",
    bgColor: "#3a1e2a",
    suitColor: "#1a1a24",
    skinColor: "#f0d3b1",
    accessory: "🦈",
  },
  {
    id: "hwang",
    name: "Bill Hwang",
    short: "Hwang",
    title: "Archegos · 36-Milliarden-Implosion",
    side: "right",
    quote:
      "Mit zehnfachem Hebel werden gute Wetten zu existenzbedrohenden Wetten.",
    hair: "gray-thin",
    hairColor: "#aaa",
    glasses: "rim",
    mouth: "frown",
    brows: "furrowed",
    bgColor: "#3a1e1e",
    suitColor: "#1a1d24",
    skinColor: "#eccfa8",
    accessory: "🎢",
  },
];
