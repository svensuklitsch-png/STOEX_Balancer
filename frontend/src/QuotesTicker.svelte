<script lang="ts">
  /** Statische Sammlung von Finanz-Zitaten: Klassiker, Anekdoten, Warnungen, Motivationen.
   *  Hover oder Klick pausiert die Animation, damit man lesen kann. */
  const QUOTES = [
    // --- Buffett ---
    `„Sei ängstlich, wenn andere gierig sind, und gierig, wenn andere ängstlich sind." — Warren Buffett`,
    `„Der Aktienmarkt überträgt Geld von den Ungeduldigen zu den Geduldigen." — Warren Buffett`,
    `„Risiko entsteht, wenn man nicht weiß, was man tut." — Warren Buffett`,
    `„Preis ist, was du zahlst. Wert ist, was du bekommst." — Warren Buffett`,
    `„Es ist viel besser, ein wundervolles Unternehmen zu einem fairen Preis zu kaufen, als ein faires Unternehmen zu einem wundervollen Preis." — Warren Buffett`,
    `„Diversifikation ist Schutz gegen Unwissenheit. Sie ergibt wenig Sinn für jemanden, der weiß, was er tut." — Warren Buffett`,

    // --- Munger ---
    `„Das große Geld liegt nicht im Kaufen oder Verkaufen, sondern im Warten." — Charlie Munger`,
    `„Sage mir, wo ich sterben werde — und ich werde nie dorthin gehen." — Charlie Munger`,

    // --- Keynes ---
    `„Märkte können länger irrational bleiben als du solvent." — John Maynard Keynes`,

    // --- Templeton ---
    `„Die vier gefährlichsten Worte beim Investieren sind: ‚Diesmal ist es anders.'" — Sir John Templeton`,
    `„Bullenmärkte werden im Pessimismus geboren, wachsen in der Skepsis, reifen im Optimismus und sterben in der Euphorie." — Sir John Templeton`,

    // --- Bogle ---
    `„Suche nicht die Nadel im Heuhaufen — kaufe einfach den ganzen Heuhaufen." — John C. Bogle`,

    // --- Kostolany ---
    `„An der Börse sind 2 × 2 niemals 4, sondern 5 minus 1. Man muss nur die Nerven haben, das ‚minus 1' auszuhalten." — André Kostolany`,
    `„Spekulieren kann jeder, gewinnen nur wenige." — André Kostolany`,
    `„Politische Börsen haben kurze Beine." — André Kostolany`,

    // --- Markowitz / Samuelson / Franklin ---
    `„Diversifikation ist das einzige Free Lunch in der Wirtschaft." — Harry Markowitz`,
    `„Investieren sollte so spannend sein wie beim Trocknen von Wandfarbe zuzuschauen. Wenn du Action willst, fahr ins Casino." — Paul Samuelson`,
    `„Eine Investition in Wissen zahlt die besten Zinsen." — Benjamin Franklin`,

    // --- Mark Twain ---
    `„Oktober ist einer der besonders gefährlichen Monate für Aktienspekulation. Die anderen sind Juli, Januar, September, April, November, Mai, März, Juni, Dezember, August und Februar." — Mark Twain`,

    // --- Newton ---
    `„Ich kann die Bewegung der Himmelskörper berechnen, aber nicht den Wahnsinn der Menschen." — Isaac Newton, nachdem er 1720 in der Südseeblase ein Vermögen verlor`,

    // --- Anekdoten / Warnungen ---
    `Tulpenmanie 1637: Eine einzelne Tulpenzwiebel war so viel wert wie ein Amsterdamer Stadthaus. Wochen später: wertlos.`,
    `South Sea Bubble 1720: Isaac Newton verkaufte rechtzeitig — kaufte ein zweites Mal und verlor 20.000 £ (heute ~3 Mio. €).`,
    `1929: Joseph Kennedy verkaufte seine Aktien, nachdem ein Schuhputzjunge ihm Anlagetipps gab. Er überlebte den Crash.`,
    `LTCM 1998: Zwei Nobelpreisträger im Vorstand. Verlor in vier Monaten 4,6 Mrd. $. Risikorechnung ist nur so gut wie ihre Annahmen.`,
    `Enron 2001: Vom siebtgrößten US-Konzern zur größten Pleite der Geschichte — innerhalb eines Jahres.`,
    `Lehman Brothers, gegründet 1850, überlebte zwei Weltkriege und die Große Depression. 2008 in 90 Tagen pleite.`,
    `Nikkei 1989: Stand bei 38.957. Im Januar 2024 — 35 Jahre später — wurde dieser Wert erstmals wieder erreicht.`,
    `Wirecard 2020: 1,9 Mrd. € auf philippinischen Treuhandkonten, die nie existierten. DAX-Konzern in 7 Tagen pleite.`,
    `GameStop Januar 2021: Eine vergessene Videospielkette stieg in 3 Wochen um 1.700 %. Wer am Hoch kaufte, verlor 80 %.`,

    // --- Deutsche Börsenweisheiten ---
    `„Hin und her macht Taschen leer." — Börsenweisheit`,
    `„Greife nie in ein fallendes Messer." — Börsensprichwort`,
    `„Bullen verdienen Geld, Bären verdienen Geld, Schweine werden geschlachtet." — Wall Street`,
    `„Bäume wachsen nicht in den Himmel." — Börsensprichwort`,
    `„Sell in May and go away — but remember to come back in September." — englische Börsenweisheit`,
    `„Wenn der Taxifahrer Aktientipps gibt, ist es Zeit zu verkaufen." — Börsenweisheit`,
    `„The trend is your friend — bis er endet." — Trader-Weisheit`,
    `„Kaufe billig, verkaufe teuer." — der älteste Börsenspruch überhaupt`,
    `„Wer streut, rutscht nicht aus." — deutsche Börsenweisheit zur Diversifikation`,
    `„Gewinne laufen lassen, Verluste begrenzen." — Trader-Disziplin`,
    `„Die Hausse nährt die Hausse — und die Baisse nährt die Baisse." — Börsenweisheit`,
    `„An der Börse ist alles möglich, auch das Gegenteil." — André Kostolany`,
    `„Aktien kaufen, Schlaftabletten nehmen, in zehn Jahren reich aufwachen." — André Kostolany`,
    `„Wer ohne Geld an die Börse geht, kommt mit Erfahrung zurück. Wer mit Erfahrung an die Börse geht, kommt mit Geld zurück." — André Kostolany`,
    `„Ein Aktionär muss zwei Eigenschaften haben: rechnen können und schweigen können." — André Kostolany`,
    `„Mehr Geld wurde mit Sitzen verdient als mit Handeln." — André Kostolany`,
    `„Wer den Pfennig nicht ehrt, ist des Talers nicht wert." — altes deutsches Sprichwort`,
    `„Wenn die Kanonen donnern, soll man kaufen — wenn die Geigen klingen, verkaufen." — Nathan Rothschild zugeschrieben`,
    `„Der Markt hat immer recht. Auch wenn er irrational ist." — Trader-Weisheit`,
    `„Buy the rumor, sell the news." — Wall-Street-Spruch`,
    `„Don't fight the Fed." — Wall-Street-Spruch`,
    `„Cash is King — vor allem in der Krise." — Börsenweisheit`,
    `„Wer Aktien hat, hat Sorgen. Wer keine hat, hat noch mehr Sorgen." — deutsche Börsenweisheit`,
    `„Aktien sind wie Busse — es kommt immer der nächste." — Antidot gegen FOMO`,
    `„Geduld ist die wertvollste Aktie an der Börse." — Sprichwort`,
    `„Was nichts kostet, ist nichts wert — außer einem Free Lunch namens Diversifikation." — abgeleitet von Markowitz`,
    `„Sparen ist Verzicht auf Konsum heute zugunsten von Konsum morgen." — Wirtschaftsweise`,
    `„Geld kommt zu Geld." — altes deutsches Sprichwort`,
    `„Auch eine kaputte Uhr zeigt zweimal am Tag die richtige Zeit — und manch ein Analyst hat zweimal pro Zyklus recht." — Trader-Spott`,
    `„Aktien sind langfristig die zweitbeste Anlage. Die beste ist ein gut bezahlter Job." — Sprichwort unter Praktikern`,

    // --- Motivation ---
    `„Zinseszins ist das achte Weltwunder. Wer ihn versteht, verdient daran; wer nicht, zahlt." — Albert Einstein (zugeschrieben)`,
    `„Zeit im Markt schlägt das Timing des Marktes." — Investmentweisheit`,
    `„Wohlstand besteht nicht aus großem Besitz, sondern aus wenigen Bedürfnissen." — Epiktet`,
    `„Reichtum ist die Frucht von Geduld und nüchternem Urteil." — Sprichwort`,
    `„Eine Aktie ist ein Anteil an einem realen Unternehmen, nicht nur ein Ticker." — Value-Investing-Mantra`,
    `„Wer keine Geduld hat, hat an der Börse nichts zu suchen." — Börsenweisheit`,
  ];

  /** Sekunden pro vollständige Rotation. Bei ~65 Zitaten = ~7 s pro Zitat
   *  durchschnittlich — entspannt lesbar ohne anstrengend zu sein. */
  const DURATION_SEC = 480;

  let paused = $state(false);
</script>

<div
  class="ticker"
  class:paused
  onmouseenter={() => (paused = true)}
  onmouseleave={() => (paused = false)}
  onclick={() => (paused = !paused)}
  role="presentation"
>
  <div class="track" style="animation-duration: {DURATION_SEC}s">
    {#each QUOTES as q (q)}
      <span class="q">{q}</span>
      <span class="sep">✦</span>
    {/each}
    <!-- Duplikat für nahtloses Looping (translateX(-50%)) -->
    {#each QUOTES as q (q + "_dup")}
      <span class="q">{q}</span>
      <span class="sep">✦</span>
    {/each}
  </div>
</div>

<style>
  .ticker {
    overflow: hidden;
    white-space: nowrap;
    background: linear-gradient(180deg, #0a0c10 0%, #0c0f15 100%);
    border-bottom: 1px solid var(--border);
    padding: 0.35rem 0;
    cursor: pointer;
    position: relative;
  }
  /* Sanftes Fade an den Rändern, damit Zitate nicht hart abgeschnitten wirken */
  .ticker::before,
  .ticker::after {
    content: "";
    position: absolute;
    top: 0;
    bottom: 0;
    width: 3rem;
    pointer-events: none;
    z-index: 1;
  }
  .ticker::before {
    left: 0;
    background: linear-gradient(90deg, #0a0c10, transparent);
  }
  .ticker::after {
    right: 0;
    background: linear-gradient(-90deg, #0a0c10, transparent);
  }
  .track {
    display: inline-block;
    animation-name: scroll;
    animation-timing-function: linear;
    animation-iteration-count: infinite;
  }
  .ticker.paused .track {
    animation-play-state: paused;
  }
  .q {
    color: #c8ccd2;
    font-size: 0.82rem;
    font-style: italic;
    padding: 0 0.4rem;
  }
  .sep {
    color: #4a5160;
    padding: 0 0.6rem;
    font-size: 0.85rem;
  }
  @keyframes scroll {
    from {
      transform: translate3d(0, 0, 0);
    }
    to {
      transform: translate3d(-50%, 0, 0);
    }
  }
  @media (max-width: 720px) {
    .q { font-size: 0.75rem; }
    .ticker { padding: 0.25rem 0; }
  }
  @media (prefers-reduced-motion: reduce) {
    .track { animation-play-state: paused; }
  }
</style>
