# stoex_balancer — Plan

Webapp zur Analyse eines Aktienportfolios mit Drag&Drop, Batch-Stresstests und Simulationen (historisch / Szenario / Monte Carlo).

## 1. Stack

| Schicht          | Wahl                                         | Warum                                                                                       |
| ---------------- | -------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Backend          | **Python 3.11+, FastAPI, Uvicorn**           | yfinance ist Python; FastAPI ist mobil-tauglich, async, hat OpenAPI-Schema gratis.          |
| Markt-Daten      | **yfinance** (Tickers, Historie, FX)         | Kostenlos, deckt US/EU/DE und FX-Paare (`EURUSD=X`).                                        |
| Numerik          | **NumPy, Pandas, SciPy**                     | Monte Carlo (Cholesky-Korrelationen), historische Replays, Statistik.                       |
| Frontend         | **Svelte + Vite** (oder React, s. Punkt 9)   | Klein, schnell, gutes DX, mobil-responsiv. Single-Page-App.                                 |
| Drag & Drop      | **@dnd-kit/core** (Touch- & Maus-fähig)      | Funktioniert auf Desktop **und** Smartphone — entscheidend für deinen Anwendungsfall.       |
| Charts           | **uPlot** oder **Plotly.js**                 | uPlot ist leichter & schneller für viele Kurslinien; Plotly hat fertige Verteilungs-Plots.  |
| Persistenz       | **JSON-Dateien** neben der App (`/data/*.json`) | Wie gewünscht, kein DB-Overhead. Atomares Schreiben (`tmp + rename`) gegen korrupte Files. |
| Cache            | **SQLite** (`prices.db`) **nur für Kurse**   | Historische Kurse einmal ziehen, nicht bei jeder MC-Simulation. JSON bleibt User-Daten.     |
| Auth             | **HTTP Basic** + HTTPS (Reverse Proxy)       | Single-User, einfach. Details unter §10.                                                    |
| Deployment       | **uvicorn hinter Caddy/Nginx**               | Caddy macht HTTPS automatisch (Let's Encrypt).                                              |

**Open für deine Bestätigung:** Frontend Svelte vs. React (§9), Hosting-Detail (§10).

## 2. Datenmodell (JSON-Schemas)

Alle persistenten Daten liegen in `E:\stoex_balancer\data\`:

### `stocks.json` — Stamm-Liste (der "Featurebaum" links)
```json
{
  "tree": [
    {
      "id": "grp_tech",
      "type": "group",
      "name": "Tech",
      "children": [
        {
          "id": "stk_nvda",
          "type": "stock",
          "ticker": "NVDA",
          "name": "NVIDIA",
          "currency": "USD",
          "asset_class": "stock",
          "analyst_estimates": [
            {"date": "2026-04-15", "growth_pct": 18.5, "source": "Goldman Sachs Q2-Report"},
            {"date": "2026-04-22", "growth_pct": 15.0, "source": "Morningstar"}
          ]
        }
      ]
    }
  ]
}
```
- `type: "group"` erlaubt verschachtelte Ordner (echter Baum, wie Featurebaum).
- `analyst_estimates[].date` wird beim Hinzufügen automatisch gesetzt, vom User nicht eingegeben.
- Avg wird **nicht** persistiert, sondern on-the-fly berechnet.

### `portfolio.json` — der "Space" mit Batches
```json
{
  "name": "Mein Portfolio",
  "display_currency": "EUR",
  "batches": [
    {
      "id": "batch_ki",
      "name": "KI-Aktien",
      "color": "#ff6b6b",
      "holdings": [
        {"stock_id": "stk_nvda", "quantity": 30, "avg_cost_eur": 95.40}
      ]
    }
  ]
}
```
- `quantity` (Stückzahl) statt fixem Betrag — Wert ergibt sich aus Live-Kurs × FX.
- `avg_cost_eur` optional, für P/L-Anzeige.

### `scenarios.json` — gespeicherte Stress-Definitionen
```json
{
  "scenarios": [
    {"id": "sc_bear_ki", "name": "KI-Crash", "shocks": [{"batch_id": "batch_ki", "pct": -50}]}
  ]
}
```

### `settings.json`
```json
{
  "data_source": "yfinance",
  "price_cache_ttl_minutes": 15,
  "mc_default_n_paths": 5000,
  "mc_default_horizon_days": 252,
  "history_window_years": 5
}
```

**Schreibmuster:** Jeder API-Call, der schreibt → `data/portfolio.json.tmp` schreiben → `os.replace()` → atomar. Backup-Rotation: letzten 5 Versionen unter `data/backups/portfolio_YYYYMMDD_HHMMSS.json` (gegen versehentliches Überschreiben).

## 3. Backend-API (FastAPI)

Alle Pfade liefern/empfangen JSON, mit OpenAPI-Doku unter `/docs`.

```
# Stamm-Liste / Featurebaum
GET    /api/stocks                       → tree
POST   /api/stocks                       → neuen Stock/Gruppe anlegen
PATCH  /api/stocks/{id}                  → umbenennen, verschieben
DELETE /api/stocks/{id}

POST   /api/stocks/{id}/estimates        → Analystenschätzung hinzufügen
DELETE /api/stocks/{id}/estimates/{eid}

# Portfolio
GET    /api/portfolio                    → portfolio.json + ausgerechnete EUR-Werte
PUT    /api/portfolio                    → komplettes Speichern (nach DnD-Operationen)
POST   /api/portfolio/batches            → Batch anlegen
PATCH  /api/portfolio/batches/{id}       → umbenennen, Farbe ändern
DELETE /api/portfolio/batches/{id}

# Live-Daten
POST   /api/prices/refresh               → zieht aktuelle Kurse + FX, schreibt Cache, returnt {ticker: {price, currency, eur}}
GET    /api/prices                       → letzter gecachter Stand

# Simulationen
POST   /api/sim/historical               body: {selection, window_years} → Equity-Kurve
POST   /api/sim/scenario                 body: {selection, shocks: [{stock_id|batch_id, pct}]}
POST   /api/sim/montecarlo               body: {selection, n_paths, horizon_days, percentiles} → Bänder
POST   /api/sim/combined                 body: {selection, components: [historical, scenario, mc]}
```

**Selection-Schema** (überall gleich, deshalb wiederverwendet):
```json
{"scope": "portfolio"}
{"scope": "batches", "ids": ["batch_ki", "batch_value"]}
{"scope": "stocks",  "ids": ["stk_nvda", "stk_msft"]}
```

## 4. Live-Kurse & FX

**yfinance-Pattern:**
- Einzeltitel: `yf.Ticker("NVDA").fast_info["last_price"]`
- Batch-Fetch (alle auf einmal): `yf.download(tickers="NVDA MSFT SAP.DE", period="1d")` — viel schneller bei vielen Titeln.
- FX-Paare: `EURUSD=X`, `EURCHF=X` etc. → liefern Wechselkurse als "Kurs".
- Historie: `yf.download(tickers, period="5y", interval="1d")["Adj Close"]`.

**EUR-Umrechnung:**
- Jeder Titel hat `currency` (im stocks.json). Bei Preisabruf: native Preis × `fx_rate(currency → EUR)`.
- FX-Kurse werden im selben Refresh-Call mitgezogen, einmal pro Sitzung.

**Cache:** SQLite-Tabelle `prices(ticker, ts, price, currency)`. Bei Refresh: einfügen + alten Eintrag stehenlassen → historische Reihe baut sich nebenbei auf. TTL: 15 min, konfigurierbar.

## 5. Simulationen — Mathe

### 5.1 Historisch
- Heutige Portfolio-Zusammensetzung (Mengen × Kurse_t) auf jeden Tag der letzten N Jahre rückprojizieren.
- Liefert Equity-Kurve, Drawdown, max. Verlust, Volatilität.

### 5.2 Szenario (Bär / Bulle / individuell)
- User definiert Shocks pro Stock oder pro Batch: z.B. `{batch_ki: -50%, batch_defensiv: -10%}`.
- Ergebnis: hypothetischer Portfolio-Wert + Beitrag jedes Batches zum Gesamtverlust.
- Vordefinierte Szenarien: "Bär = -30% alle Aktien, +5% Bonds/Gold", "Bull = +25% alles".

### 5.3 Monte Carlo
- **μ, σ, Korrelations-Matrix** aus Tages-Log-Returns der letzten 5 Jahre.
- **Geometric Brownian Motion** mit Cholesky-zerlegter Kovarianz:
  ```
  L = cholesky(Σ)
  Z_t ~ N(0, I)
  r_t = μ·dt + L·Z_t·√dt
  S_t+1 = S_t · exp(r_t)
  ```
- N Pfade (Default 5000), Horizont (Default 252 Trading-Tage = 1 Jahr).
- Output: P5/P25/P50/P75/P95-Bänder + VaR/CVaR auf Portfolio-Ebene.
- Berücksichtigt Korrelationen → "alle Tech-Titel fallen gemeinsam" wird realistisch modelliert.

### 5.4 Kombiniert
- Beispiel: Start mit aktuellem Stand → Szenario-Schock anwenden → von dort aus MC-Simulation für die Erholungs-Verteilung.
- Order der Komponenten ist Teil des API-Body.

## 6. UI — Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Header:  [Mein Portfolio ▾]   [↻ Kurse aktualisieren]   [⚙]              │
├──────────────┬───────────────────────────────────────────────────────────────┤
│ Featurebaum  │  SPACE                                                       │
│ (drag from)  │  ┌─────────────────────────────────────────────────────────┐ │
│              │  │ Batch: KI-Aktien                    Σ 12.450 €  ▼ -23%  │ │
│ ▼ Tech       │  │  ☐ NVDA  30 × 98€ = 2.940€   Analystenø: +16.7%        │ │
│   • NVDA  ⠿  │  │  ☐ MSFT  ...                                            │ │
│   • MSFT  ⠿  │  └─────────────────────────────────────────────────────────┘ │
│ ▼ Defensiv   │  ┌─────────────────────────────────────────────────────────┐ │
│   • SAP.DE⠿  │  │ Batch: Defensiv                                          │ │
│   • ...      │  │  ...                                                     │ │
│              │  └─────────────────────────────────────────────────────────┘ │
│ + Stock      │  [+ Neuer Batch]                                              │
├──────────────┴───────────────────────────────────────────────────────────────┤
│ Sim-Panel:  Auswahl: [✓ Alle | Batches… | Einzeltitel…]                     │
│             Typ: [Historisch] [Szenario] [Monte Carlo] [Kombiniert]          │
│             [▶ Simulieren]   →  Chart + Kennzahlen                           │
└──────────────────────────────────────────────────────────────────────────────┘
```

- Checkboxen pro Batch und pro Einzeltitel für Sim-Auswahl.
- Klick auf Aktie öffnet Drawer/Modal: Analystenschätzungen verwalten, Historie-Mini-Chart.
- Stresstest-Schieberegler **am Batch** direkt: schiebst auf -50% → Σ rechnet sofort live um (kein Server-Call nötig für Stress-Preview).
- Mobile: Featurebaum wird kollabierbares Bottom-Sheet, DnD via Long-Press + Drag.

## 7. Projekt-Struktur

```
E:\stoex_balancer\
├── PLAN.md                          (dieses Dokument)
├── README.md
├── pyproject.toml                   (uv / pip)
├── data\
│   ├── stocks.json
│   ├── portfolio.json
│   ├── scenarios.json
│   ├── settings.json
│   ├── prices.db                    (SQLite-Cache)
│   └── backups\
├── backend\
│   ├── app.py                       (FastAPI-Einstieg)
│   ├── api\                         (Router pro Domäne)
│   │   ├── stocks.py
│   │   ├── portfolio.py
│   │   ├── prices.py
│   │   └── sim.py
│   ├── core\
│   │   ├── storage.py               (atomares JSON-Read/Write, Backups)
│   │   ├── pricing.py               (yfinance-Wrapper, FX, Cache)
│   │   └── selection.py             (Selection-Schema → Holdings auflösen)
│   ├── sim\
│   │   ├── historical.py
│   │   ├── scenario.py
│   │   ├── montecarlo.py
│   │   └── combined.py
│   └── tests\
└── frontend\
    ├── package.json
    ├── vite.config.ts
    └── src\
        ├── lib\components\           (FeatureTree, Batch, StockCard, …)
        ├── lib\stores\               (svelte stores: portfolio, prices, selection)
        ├── lib\api.ts                (typed fetch wrappers)
        ├── routes\
        └── app.html
```

## 8. Roadmap — in Phasen, jede Phase ist sichtbar lauffähig

**Phase 1 — Skeleton & Daten (½ Tag)**
- Repo-Init (git), pyproject.toml, FastAPI-Skeleton, Vite-Skeleton.
- `storage.py` mit atomarem JSON-IO + Tests.
- Statisches `stocks.json` mit Beispieltiteln, GET-Endpoint, Frontend rendert simple Liste.
- *Demo:* Browser zeigt Stock-Liste aus JSON.

**Phase 2 — Featurebaum + Space + DnD (1 Tag)**
- Tree-Komponente links, Batch-Container rechts, @dnd-kit, PUT /portfolio.
- Mobile-Test (Smartphone im LAN).
- *Demo:* Aktien per DnD in Batches; nach Reload sind sie noch da.

**Phase 3 — Live-Kurse + FX → EUR (½ Tag)**
- yfinance-Wrapper, Refresh-Button, Cache, FX-Umrechnung.
- *Demo:* Knopfdruck → aktuelle EUR-Werte erscheinen, Σ pro Batch + Total.

**Phase 4 — Analystenschätzungen (¼ Tag)**
- Modal pro Aktie, Liste mit Quelle/Datum, Avg-Anzeige.
- *Demo:* Wachstumswerte eingeben, Durchschnitt erscheint.

**Phase 5 — Stresstest pro Batch (¼ Tag)**
- Slider/Input am Batch, live Recalc Portfolio-Wert, farbliche Hervorhebung.
- *Demo:* "Was, wenn KI-Batch -50% macht?"

**Phase 6 — Simulationen (1–2 Tage)**
- Historische Replay zuerst (einfachster Fall).
- Dann Szenarien (im Wesentlichen erweiterter Stresstest mit Speicherung).
- Dann Monte Carlo (μ, σ, Σ aus Historie, Cholesky, GBM).
- Charts mit Konfidenz-Bändern.
- *Demo:* Sim-Panel funktioniert für alle 3 Typen.

**Phase 7 — Kombinierte Simulation & Polish (½ Tag)**
- Komponenten-Reihenfolge im UI, Export von Resultaten (CSV/PNG).

**Phase 8 — Deployment & Mobile (½ Tag)**
- Caddy/Nginx + HTTPS + Basic Auth, lokaler PC oder VPS.
- DDNS oder Tailscale für mobilen Zugriff von außen.

**Gesamt: ~5 Arbeitstage** für ein vollständig nutzbares Tool.

## 9. Offene Entscheidungen

1. **Frontend-Framework**
   - Svelte (Empfehlung: kleiner, weniger Boilerplate)
   - React (mehr Komponenten-Ökosystem, aber mehr Code)
   - → entscheide vor Phase 1

2. **Hosting & Zugriff**
   - Variante A: Lokaler PC + Caddy + DynDNS-Eintrag + Portfreigabe → von überall via HTTPS.
   - Variante B: **Tailscale** (privates Mesh-VPN, gratis bis 3 Geräte) → Smartphone hat direkten Zugriff ohne Portfreigabe. **Sicherheits-mäßig deutlich angenehmer.**
   - Variante C: Kleiner VPS (Hetzner ~4€/Mo).
   - → entscheide vor Phase 8

3. **Auth**
   - HTTP Basic genügt bei Tailscale (Netz ist privat).
   - Bei öffentlicher Erreichbarkeit (Variante A/C): zusätzlich Rate-Limiting, evtl. Cloudflare Tunnel vorschalten.

4. **Portfolio-Versionierung?**
   - Nur Backup-Rotation, oder echte Snapshot-Funktion mit Namen ("Stand vor KI-Verkauf")?

## 10. Risiken & Workarounds

| Risiko                                                        | Workaround                                                              |
| ------------------------------------------------------------- | ----------------------------------------------------------------------- |
| yfinance ändert internes API / Yahoo dichtet ab               | Adapter-Schicht `pricing.py`, austauschbar gegen Alpha Vantage/Finnhub. |
| Mobile DnD ist ungewohnt / fummelig                           | Alternative: Tap-to-select + Tap-to-place-Mode neben Drag&Drop.         |
| MC mit 50+ Titeln × 5000 Pfade × 252 Tage = Speicher          | NumPy in float32, Streaming-Statistik statt alle Pfade halten.          |
| JSON-Schreib-Crash mitten in Update korrumpiert File          | tmp+rename + 5er-Backup-Rotation (s. §2).                               |
| Kurs-Currency in yfinance manchmal falsch                     | `currency` manuell im stocks.json, nicht aus yfinance ziehen.           |

---

**Nächster Schritt:** Du entscheidest §9.1 (Svelte oder React) und §9.2 (Hosting). Dann starte ich mit Phase 1.
