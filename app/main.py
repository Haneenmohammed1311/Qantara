from fastapi import FastAPI

from app.api import quotes, rfps

app = FastAPI(title="Export Deal Desk API", version="0.1.0")
app.include_router(quotes.router, prefix="/api/v1")
app.include_router(rfps.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
