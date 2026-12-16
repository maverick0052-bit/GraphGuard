from fastapi import FastAPI
from pydantic import BaseModel

from .pricing import quote_amount

app = FastAPI()


class QuoteRequest(BaseModel):
    cartId: str
    amountMinor: int


@app.post("/quote")
def quote(request: QuoteRequest) -> dict[str, int]:
    return {"amountMinor": quote_amount(request.amountMinor)}


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}
