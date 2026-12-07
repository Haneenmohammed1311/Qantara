"""Hand-calculated with the placeholder rate card in data/config.json:
blended monthly pay = 0.3*16000 + 0.5*30000 + 0.2*52000 = 30,200 ; x 1.20 load = 36,240 ; / 120 h = 302.00 EGP per hour.
"""
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.schemas.costing import HoursQuoteRequest
from app.schemas.quote import QuoteRequest
from app.services.costing import (
    blended_hourly_cost, duration_weeks, engineers_needed, minimum_price_usd, quote_from_hours,
)
from app.services.pricing import price_quote


def req(**kw):
    base = dict(hours=D(1000), fx_rate=D(55), payroll_increase=D("0.10"))
    base.update(kw)
    return HoursQuoteRequest(**base)


def test_blended_hourly_cost(cfg):
    assert blended_hourly_cost(cfg.rate_card) == D("302")


def test_duration_and_team_size_are_computed_not_guessed(cfg):
    assert duration_weeks(D(1000), 4, D(40)) == 7  # 1000 / 160 = 6.25 -> 7
    assert engineers_needed(D(1000), 16, D(40)) == 2  # 1000 / 640 = 1.56 -> 2


def test_labour_and_minimum_prices(cfg):
    # labour 302,000 ; with +10% payroll 332,200 ; + tools 24,000 = 356,200
    # target 35% + overhead 15% -> revenue = 356,200 / 0.50 = 712,400 EGP = 12,952.73 USD -> 13,000
    # break-even -> 356,200 / 0.85 = 419,058.82 EGP = 7,619.25 USD -> 7,700
    r = quote_from_hours(req(), cfg)
    assert r.labour_cost_egp == D("302000.00") and r.tools_cost_egp == D("24000.00")
    assert r.minimum_price_usd.expected == D(13000)
    assert r.breakeven_price_usd.expected == D(7700)
    assert r.minimum_price_usd.low is None and r.minimum_price_usd.high is None


def test_price_range_from_optimistic_and_pessimistic_hours(cfg):
    # 800 h -> 289,760 / 0.5 / 55 = 10,536.7 -> 10,600 ; 1400 h -> 489,080 / 0.5 / 55 = 17,784.7 -> 17,800
    r = quote_from_hours(req(hours_low=D(800), hours_high=D(1400)), cfg)
    assert (r.minimum_price_usd.low, r.minimum_price_usd.expected, r.minimum_price_usd.high) == (D(10600), D(13000), D(17800))


def test_the_minimum_price_really_reaches_the_target_margin(cfg):
    r = quote_from_hours(req(), cfg)
    exact = minimum_price_usd(D(1000), D("0.10"), D(55), cfg, cfg.target_margin)
    q = price_quote(QuoteRequest(price_usd=exact, fx_rate=D(55), payroll_increase=D("0.10")), cfg,
                    labour_egp=D(302000), tools_egp=D(24000))
    assert abs(q.margin_pct - cfg.target_margin) <= D("0.0001")
    assert r.minimum_price_usd.expected >= exact  # rounding only goes up


def test_default_team_gives_duration(cfg):
    r = quote_from_hours(req(), cfg)  # 4 engineers from the config
    assert (r.engineers, r.duration_weeks) == (4, 7)


def test_target_duration_sets_the_team(cfg):
    r = quote_from_hours(req(duration_weeks=16), cfg)
    assert (r.engineers, r.duration_weeks) == (2, 16)


def test_explicit_team_sets_the_duration(cfg):
    r = quote_from_hours(req(engineers=2), cfg)
    assert (r.engineers, r.duration_weeks) == (2, 13)


def test_full_quote_at_a_price(cfg):
    # revenue 36,000 x 55 = 1,980,000 ; labour 332,200 ; tools 24,000 ; overhead 297,000 ; total 653,200
    # margin 1,326,800 (67.01%) ; surplus over 35% (693,000) = 633,800 ; pool 30% = 190,140
    r = quote_from_hours(req(price_usd=D(36000)), cfg)
    q = r.quote
    assert q.revenue_egp == D("1980000.00") and q.tools_cost_egp == D("24000.00")
    assert q.total_cost_egp == D("653200.00") and q.margin_egp == D("1326800.00")
    assert q.margin_pct == D("0.6701") and q.retention_pool_egp == D("190140.00")
    assert any("Margin above 60%" in w for w in r.warnings)
    b = q.bar
    assert abs(b.payroll + b.overhead + b.retention_pool + b.kept_margin - 1) <= D("0.0003")


def test_price_below_the_minimum_is_flagged(cfg):
    r = quote_from_hours(req(price_usd=D(9000)), cfg)
    assert any("below the minimum" in w for w in r.warnings)
    assert r.quote.margin_pct < cfg.target_margin


def test_placeholder_rate_card_is_always_flagged(cfg):
    r = quote_from_hours(req(), cfg)
    assert r.rate_card_confirmed is False and any("placeholder" in w for w in r.warnings)


def test_more_hours_never_lowers_the_minimum_price(cfg):
    prices = [quote_from_hours(req(hours=D(h)), cfg).minimum_price_usd.expected for h in (200, 600, 1000, 3000)]
    assert prices == sorted(prices)


def test_no_minimum_when_overhead_and_target_use_up_the_revenue(cfg):
    greedy = cfg.model_copy(update={"target_margin": D("0.90")})
    r = quote_from_hours(req(), greedy)
    assert r.minimum_price_usd.expected is None and any("no minimum price" in w for w in r.warnings)


@pytest.mark.parametrize("bad", [dict(hours=D(0)), dict(hours=D(-5)), dict(fx_rate=D(0)), dict(payroll_increase=D(2)), dict(engineers=0)])
def test_invalid_requests_are_rejected(bad):
    with pytest.raises(ValidationError):
        req(**bad)


def test_engineers_and_duration_cannot_both_be_given():
    with pytest.raises(ValidationError):
        req(engineers=2, duration_weeks=10)


def test_old_quote_path_is_unchanged(cfg):
    q = price_quote(QuoteRequest(price_usd=D(36000), fx_rate=D(55), payroll_increase=D("0.10")), cfg)
    assert q.margin_egp == D("803000.00") and q.tools_cost_egp == D("0.00")
