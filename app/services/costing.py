"""From hours to money. Plain arithmetic on the rate card, no AI.

    blended hourly cost = sum(level pay x team mix) x employer load / billable hours per month
    labour cost         = hours x blended hourly cost
    minimum price       = (labour x (1 + payroll increase) + tools) / (1 - overhead % - target margin) / fx

All rates are placeholders until the agency confirms them (see rate_card.confirmed in config.json).
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import PricingConfig, RateCard
from app.schemas.costing import HoursQuote, HoursQuoteRequest, MinimumPrices
from app.schemas.quote import QuoteRequest
from app.services.pricing import ONE, ZERO, price_quote

WEEKS_PER_MONTH = Decimal("4.33")
CENT = Decimal("0.01")


def _money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def blended_hourly_cost(rc: RateCard) -> Decimal:
    monthly = sum(rc.monthly_gross_egp[level] * rc.team_mix[level] for level in rc.team_mix)
    return monthly * rc.employer_load / rc.billable_hours_per_month


def duration_weeks(hours: Decimal, engineers: int, hours_per_week: Decimal) -> int:
    return max(1, math.ceil(hours / (engineers * hours_per_week)))


def engineers_needed(hours: Decimal, weeks: int, hours_per_week: Decimal) -> int:
    return max(1, math.ceil(hours / (weeks * hours_per_week)))


def minimum_price_usd(
    hours: Decimal, payroll_increase: Decimal, fx: Decimal, cfg: PricingConfig, target_margin: Decimal
) -> Decimal | None:
    """Smallest USD price that still reaches `target_margin`. None if overhead + target leave nothing."""
    denominator = ONE - cfg.overhead_pct_of_revenue - target_margin
    if denominator <= 0:
        return None
    rc = cfg.rate_card
    cost = hours * blended_hourly_cost(rc) * (ONE + payroll_increase) + rc.tools_and_cloud_egp
    return cost / denominator / fx


def _round_up_100(x: Decimal | None) -> Decimal | None:
    return None if x is None else Decimal(math.ceil(x / 100) * 100)


def quote_from_hours(req: HoursQuoteRequest, cfg: PricingConfig) -> HoursQuote:
    rc = cfg.rate_card
    fx = req.fx_rate if req.fx_rate is not None else cfg.default_fx
    increase = req.payroll_increase if req.payroll_increase is not None else cfg.default_payroll_increase
    hpw = cfg.hours_per_engineer_week

    if req.duration_weeks is not None:
        weeks = req.duration_weeks
        engineers = engineers_needed(req.hours, weeks, hpw)
    else:
        engineers = req.engineers or cfg.engineers
        weeks = duration_weeks(req.hours, engineers, hpw)
    months = Decimal(weeks) / WEEKS_PER_MONTH

    hourly = blended_hourly_cost(rc)
    labour = req.hours * hourly

    def minimum(hours: Decimal | None, margin: Decimal) -> Decimal | None:
        return None if hours is None else minimum_price_usd(hours, increase, fx, cfg, margin)

    def prices(margin: Decimal) -> dict[str, Decimal | None]:
        return {"low": minimum(req.hours_low, margin), "expected": minimum(req.hours, margin), "high": minimum(req.hours_high, margin)}

    target = prices(cfg.target_margin)
    breakeven = prices(ZERO)
    warnings: list[str] = []
    if not rc.confirmed:
        warnings.append("The rate card is a placeholder. Replace it with your agency's real pay, load and billable hours.")
    if target["expected"] is None:
        warnings.append("Overhead plus the target margin leave nothing for costs, so no minimum price exists.")

    quote = None
    if req.price_usd is not None:
        quote = price_quote(
            QuoteRequest(price_usd=req.price_usd, fx_rate=fx, payroll_increase=increase), cfg,
            labour_egp=labour, tools_egp=rc.tools_and_cloud_egp, engineers=engineers, months=months,
        )
        if target["expected"] is not None and req.price_usd < target["expected"]:
            warnings.append("The price is below the minimum needed for the target margin.")
        if quote.margin_pct > Decimal("0.6"):
            warnings.append("Margin above 60% suggests the hours or rates are too low, or the price is much higher than the scope needs. Check both.")

    return HoursQuote(
        hours=req.hours, engineers=engineers, duration_weeks=weeks, duration_months=_money(months),
        blended_hourly_cost_egp=_money(hourly), labour_cost_egp=_money(labour), tools_cost_egp=_money(rc.tools_and_cloud_egp),
        fx_rate=fx, payroll_increase=increase, target_margin=cfg.target_margin,
        minimum_price_usd=MinimumPrices(**{k: _round_up_100(v) for k, v in target.items()}),
        breakeven_price_usd=MinimumPrices(**{k: _round_up_100(v) for k, v in breakeven.items()}),
        quote=quote, rate_card_confirmed=rc.confirmed, warnings=warnings,
    )
