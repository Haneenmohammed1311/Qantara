"""Settings and business assumptions.

Two different things live here on purpose:
- Settings: machine/environment values (API keys, folders). Come from env vars or .env.
- PricingConfig: business assumptions (overhead, target margin...). Come from data/config.json,
  so a non-programmer can change them without touching code.
"""
from __future__ import annotations

import json
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = ROOT / "data"
    gemini_api_key: str | None = None  # needed for live scoping, not for pricing
    gemini_model: str = "gemini-3.6-flash"  # check the current free-tier name in Google AI Studio
    retriever: Literal["chroma", "keyword"] = "chroma"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    # ^ 50+ languages including Arabic, 384 dimensions, small enough for a laptop CPU

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"


Level = Literal["junior", "mid", "senior"]


class RateCard(BaseModel):
    """What an hour of delivery work costs the agency. The defaults are placeholders, not facts."""

    confirmed: bool = False
    note: str = ""
    monthly_gross_egp: dict[Level, Decimal] = {"junior": Decimal(16000), "mid": Decimal(30000), "senior": Decimal(52000)}
    team_mix: dict[Level, Decimal] = {"junior": Decimal("0.3"), "mid": Decimal("0.5"), "senior": Decimal("0.2")}
    employer_load: Decimal = Field(default=Decimal("1.20"), ge=1)  # social insurance, benefits, etc.
    billable_hours_per_month: Decimal = Field(default=Decimal(120), gt=0)
    tools_and_cloud_egp: Decimal = Field(default=Decimal(24000), ge=0)

    @model_validator(mode="after")
    def _mix_is_complete(self) -> "RateCard":
        if set(self.team_mix) != {"junior", "mid", "senior"} or set(self.monthly_gross_egp) != set(self.team_mix):
            raise ValueError("rate card needs junior, mid and senior in both pay and team mix")
        if abs(sum(self.team_mix.values()) - 1) > Decimal("0.001"):
            raise ValueError("team mix must add up to 1")
        return self


class PricingConfig(BaseModel):
    """Assumptions for the demo. They are not market facts."""

    default_price_usd: Decimal = Field(gt=0)
    default_fx: Decimal = Field(gt=0)
    labour_and_tools_base_egp: Decimal = Field(gt=0)
    default_payroll_increase: Decimal = Field(ge=0, le=1)
    overhead_pct_of_revenue: Decimal = Field(ge=0, lt=1)
    target_margin: Decimal = Field(ge=0, lt=1)
    retention_pool_share: Decimal = Field(ge=0, le=1)
    engineers: int = Field(gt=0)
    duration_months: int = Field(gt=0)
    hours_per_engineer_week: Decimal = Field(default=Decimal(40), gt=0)
    confidence_gate: Decimal = Field(default=Decimal("0.70"), ge=0, le=1)
    rate_card: RateCard = Field(default_factory=RateCard)


def load_pricing_config(path: Path) -> PricingConfig:
    # parse_float=Decimal keeps 0.10 exactly 0.10 (no binary float noise).
    raw = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    return PricingConfig(
        default_fx=raw["usd_egp"]["value"],
        confidence_gate=raw.get("confidence_gate", Decimal("0.70")),
        rate_card=raw.get("rate_card", {}),
        **raw["pricing"],
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_pricing_config() -> PricingConfig:
    return load_pricing_config(get_settings().data_dir / "config.json")
