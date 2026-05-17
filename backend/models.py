from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class Holding(BaseModel):
    stock_id: str
    quantity: float = 0.0
    avg_cost_eur: Optional[float] = None
    note: Optional[str] = None


class Batch(BaseModel):
    id: str
    name: str
    color: str = "#6b7280"
    holdings: List[Holding] = Field(default_factory=list)


class Portfolio(BaseModel):
    name: str = "Mein Portfolio"
    display_currency: str = "EUR"
    batches: List[Batch] = Field(default_factory=list)
