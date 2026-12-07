"""Every expected number below was calculated by hand first (see comments)."""
from decimal import Decimal as D

import pytest

from app.schemas.quote import QuoteRequest
from app.services.pricing import price_quote, scenario_grid


def req(price="36000", fx="55", inc="0.10"):
    return QuoteRequest(price_usd=D(price), fx_rate=D(fx), payroll_increase=D(inc))


def test_default_quote(cfg):
    # revenue 36000*55 = 1,980,000 ; labour 800,000*1.10 = 880,000 ; overhead 15% = 297,000
    # margin = 1,980,000 - 1,177,000 = 803,000 (40.56%) ; target 35% = 693,000
    # surplus 110,000 ; pool 30% = 33,000 ; per engineer = 33,000 / (4*4) = 2,062.50
    r = price_quote(req(), cfg)
    assert r.revenue_egp == D("1980000.00")
    assert r.labour_cost_egp == D("880000.00")
    assert r.overhead_egp == D("297000.00")
    assert r.margin_egp == D("803000.00")
    assert r.margin_pct == D("0.4056")
    assert r.target_met is True
    assert r.surplus_egp == D("110000.00")
    assert r.retention_pool_egp == D("33000.00")
    assert r.per_engineer_monthly_egp == D("2062.50")


def test_weaker_dollar_shrinks_pool(cfg):
    # fx 50: revenue 1,800,000 ; cost 880,000 + 270,000 ; margin 650,000 (36.11%)
    # surplus 650,000 - 630,000 = 20,000 ; pool 6,000 ; per engineer 375
    r = price_quote(req(fx="50"), cfg)
    assert r.margin_egp == D("650000.00")
    assert r.margin_pct == D("0.3611")
    assert r.retention_pool_egp == D("6000.00")
    assert r.per_engineer_monthly_egp == D("375.00")


def test_below_target_has_no_pool(cfg):
    # fx 45, payroll +30%: revenue 1,620,000 ; labour 1,040,000 ; overhead 243,000
    # margin 337,000 (20.80%) -> below the 35% target
    r = price_quote(req(fx="45", inc="0.30"), cfg)
    assert r.margin_egp == D("337000.00")
    assert r.margin_pct == D("0.2080")
    assert r.target_met is False
    assert r.retention_pool_egp == D("0.00")


def test_loss_making_quote_is_handled(cfg):
    # price 25000, fx 45, +30%: revenue 1,125,000 ; cost 1,040,000 + 168,750 = 1,208,750
    r = price_quote(req(price="25000", fx="45", inc="0.30"), cfg)
    assert r.margin_egp == D("-83750.00")
    assert r.margin_pct < 0
    assert r.retention_pool_egp == D("0.00")
    assert r.bar.kept_margin == D("0.0000")  # bar never shows a negative width


def test_bar_shares_add_up_to_one(cfg):
    for args in [req(), req(fx="50"), req(fx="45", inc="0.30"), req(price="25000", fx="45", inc="0.30")]:
        b = price_quote(args, cfg).bar
        total = b.payroll + b.overhead + b.retention_pool + b.kept_margin
        assert abs(total - 1) <= D("0.0003")  # rounding to 4 decimals


def test_scenario_grid_shape_and_centre(cfg):
    base = req(inc="0.15")
    grid = scenario_grid(base, cfg)
    assert len(grid) == 9
    centre = next(c for c in grid if c.payroll_increase == D("0.15") and c.fx_rate == D("55.00"))
    assert centre.margin_pct == price_quote(base, cfg).margin_pct


def test_more_payroll_never_raises_margin(cfg):
    margins = [price_quote(req(inc=i), cfg).margin_pct for i in ("0", "0.10", "0.20", "0.30")]
    assert margins == sorted(margins, reverse=True)


@pytest.mark.parametrize("bad", [dict(price="0"), dict(price="-5"), dict(fx="0"), dict(inc="1.5"), dict(inc="-0.1")])
def test_invalid_inputs_rejected(bad):
    with pytest.raises(Exception):
        req(**bad)
