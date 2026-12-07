"""HTTP routes. Thin on purpose: validate input, call the service, return the result."""
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import PricingConfig, get_pricing_config
from app.schemas.costing import HoursQuote, HoursQuoteRequest
from app.schemas.quote import QuoteRequest, QuoteResult, ScenarioCell
from app.services.costing import quote_from_hours
from app.services.pricing import price_quote, scenario_grid

router = APIRouter(tags=["quotes"])
Config = Annotated[PricingConfig, Depends(get_pricing_config)]


@router.get("/defaults")
def defaults(cfg: Config) -> dict[str, float]:
    """Starting values for the page's sliders."""
    return {
        "price_usd": float(cfg.default_price_usd),
        "fx_rate": float(cfg.default_fx),
        "payroll_increase": float(cfg.default_payroll_increase),
        "target_margin": float(cfg.target_margin),
    }


@router.post("/quotes")
def create_quote(req: QuoteRequest, cfg: Config) -> QuoteResult:
    return price_quote(req, cfg)


@router.post("/quotes/scenarios")
def quote_scenarios(req: QuoteRequest, cfg: Config) -> list[ScenarioCell]:
    return scenario_grid(req, cfg)


@router.post("/quotes/from-hours")
def quote_from_scope_hours(req: HoursQuoteRequest, cfg: Config) -> HoursQuote:
    """Scoped hours in; labour cost, minimum price, and (if a price is sent) the full quote out."""
    return quote_from_hours(req, cfg)
