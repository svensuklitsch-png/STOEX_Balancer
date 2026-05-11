from fastapi import APIRouter

from backend.core import storage

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


@router.get("")
def get_stocks() -> dict:
    return storage.read_json("stocks.json", default={"tree": []})
