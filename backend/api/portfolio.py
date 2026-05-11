from fastapi import APIRouter, HTTPException

from backend.core import storage
from backend.models import Portfolio

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])

DEFAULT_PORTFOLIO = Portfolio().model_dump()


@router.get("")
def get_portfolio() -> dict:
    return storage.read_json("portfolio.json", default=DEFAULT_PORTFOLIO)


@router.put("")
def put_portfolio(portfolio: Portfolio) -> dict:
    _validate_unique_stock_ids(portfolio)
    storage.write_json("portfolio.json", portfolio.model_dump())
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
