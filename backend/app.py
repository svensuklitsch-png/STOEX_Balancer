from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api import correlation, fundamentals, macro, market, portfolio, portfolios, prices, scenarios, sim, stocks

app = FastAPI(title="stoex_balancer", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(portfolio.router)
app.include_router(correlation.router)
app.include_router(portfolios.router)
app.include_router(prices.router)
app.include_router(sim.router)
app.include_router(scenarios.router)
app.include_router(fundamentals.router)
app.include_router(market.router)
app.include_router(macro.router)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


# --- Statisches Frontend ausliefern (Production-Build) ---
_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def _spa(full_path: str = "") -> FileResponse:
        target = _DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(_DIST / "index.html")
