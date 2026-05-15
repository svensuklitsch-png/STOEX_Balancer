from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import fundamentals, market, portfolio, portfolios, prices, scenarios, sim, stocks

app = FastAPI(title="stoex_balancer", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(portfolio.router)
app.include_router(portfolios.router)
app.include_router(prices.router)
app.include_router(sim.router)
app.include_router(scenarios.router)
app.include_router(fundamentals.router)
app.include_router(market.router)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}
