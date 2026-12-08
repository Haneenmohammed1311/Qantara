from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import finance, quotes, rfps

app = FastAPI(title="Export Deal Desk API", version="0.1.0")
app.include_router(quotes.router, prefix="/api/v1")
app.include_router(rfps.router, prefix="/api/v1")
app.include_router(finance.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/app/")


app.mount("/app", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="app")
