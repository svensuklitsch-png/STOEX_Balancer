from fastapi import APIRouter, HTTPException

from backend.core import portfolios as portfolios_store
from backend.models import Portfolio

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("")
def get_portfolio() -> dict:
    """Lädt das aktive Portfolio (aus dem Multi-Portfolio-Index)."""
    return portfolios_store.read_active()


@router.put("")
def put_portfolio(portfolio: Portfolio) -> dict:
    """Schreibt das aktive Portfolio."""
    _validate_unique_stock_ids(portfolio)
    portfolios_store.write_active(portfolio.model_dump())
    return portfolio.model_dump()


def _validate_unique_stock_ids(portfolio: Portfolio) -> None:
    """Move-Semantik: jedes stock_id darf nur in genau einem Batch sein."""
    seen: dict[str, str] = {}
    for batch in portfolio.batches:
        for h in batch.holdings:
            if h.stock_id in seen:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"stock_id '{h.stock_id}' ist in mehreren Batches "
                        f"('{seen[h.stock_id]}' und '{batch.id}') — Move-Semantik verletzt."
                    ),
                )
            seen[h.stock_id] = batch.id
