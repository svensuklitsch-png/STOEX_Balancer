# stoex_balancer

Webapp zur Analyse eines Aktienportfolios mit Drag&Drop, Batches, Stresstest und Simulationen (historisch, Szenario, Monte Carlo).

Siehe [PLAN.md](PLAN.md) für Architektur und Roadmap.

## Stand

- Phase 1: ✅ Skeleton (FastAPI + Svelte, Stamm-Liste aus JSON)
- Phase 2–8: offen

## Setup

Einmalig:

```powershell
# Backend
py -3.9 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Frontend
cd frontend
npm install
cd ..
```

## Starten

Zwei Terminals, oder das mitgelieferte Skript:

**Terminal 1 — Backend** (Port 8765):
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8765
```

**Terminal 2 — Frontend** (Port 5173, proxied auf Backend):
```powershell
cd frontend
npm run dev
```

Browser: <http://localhost:5173>

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Projektstruktur

```
backend/    FastAPI-App
  api/      Router pro Domäne (stocks, portfolio, prices, sim)
  core/     Storage, Pricing, Selection
  sim/      Simulations-Module (Phase 6)
  tests/    pytest
frontend/   Svelte 5 + Vite
  src/      Komponenten, Stores, Types
data/       JSON-Dateien + SQLite-Cache (lokal, nicht im Repo)
  backups/  Auto-Rotation der letzten 5 Versionen
```
