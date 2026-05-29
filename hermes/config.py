"""Configuration and yacht specification definitions."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class HardCriteria(BaseModel):
    """Hard exclusion criteria - boat MUST meet all of these."""

    max_age_years: int = 25
    min_build_year: int = 2000
    allowed_hull_materials: list[str] = Field(
        default_factory=lambda: ["grp", "aluminium"]
    )
    min_engines: int = 2
    allowed_engine_types: list[str] = Field(
        default_factory=lambda: ["diesel", "electric", "diesel_electric"]
    )
    min_cabins: int = 3
    min_solar_watts: int = 1000
    min_battery_ah: int = 400
    preferred_battery_type: str = "lithium"
    min_inverter_watts: int = 2000
    requires_starlink_or_ready: bool = True
    requires_watermaker: bool = True
    min_watermaker_lph: float = 15.0
    requires_liferaft: bool = True
    requires_epirb: bool = True
    requires_ais_transceiver: bool = True


class SoftCriteria(BaseModel):
    """Soft criteria with priority weights."""

    # Sailing performance (High priority)
    min_sa_d_ratio: float = 16.0
    sailing_performance_weight: float = 0.20

    # Offshore proven (High priority)
    offshore_proven_weight: float = 0.15

    # Rig type (Medium priority)
    preferred_rig_types: list[str] = Field(
        default_factory=lambda: ["sloop", "cutter"]
    )
    rig_weight: float = 0.10

    # Drivetrain (Medium priority)
    preferred_drivetrains: list[str] = Field(
        default_factory=lambda: ["saildrive", "shaft"]
    )
    drivetrain_weight: float = 0.05

    # A/C (Low priority)
    ac_weight: float = 0.05

    # Washing machine (Low priority)
    washing_machine_weight: float = 0.03

    # Generator (Low priority)
    generator_weight: float = 0.02

    # Price vs budget (High priority)
    price_weight: float = 0.20

    # Wife factor / interior (Critical)
    wife_factor_weight: float = 0.20


class WifeFactorCriteria(BaseModel):
    """Interior & design criteria - the 'wife factor'."""

    likes: list[str] = Field(default_factory=lambda: [
        "bright", "airy", "open",
        "large windows", "natural light",
        "integrated cockpit-saloon", "indoor-outdoor flow",
        "modern", "minimalist", "scandinavian",
        "white", "grey", "light blue", "light wood",
        "spacious",
    ])
    dislikes: list[str] = Field(default_factory=lambda: [
        "dark", "enclosed", "small portholes",
        "compartmentalized", "separated spaces",
        "marine look", "80s", "90s", "dark wood", "beige", "green",
        "dark brown", "cherry wood", "gold fittings", "kitschy",
        "retiree interior", "overloaded", "too much decor",
    ])


class TargetBoat(BaseModel):
    """Target boat type in the search matrix."""

    rank: int
    types: list[str]
    description: str
    price_min_eur: float
    price_max_eur: float
    priority: str = "high"


class ExcludedBoat(BaseModel):
    """Boat type to explicitly exclude."""

    pattern: str
    reason: str


class BudgetConfig(BaseModel):
    """Budget framework."""

    purchase_min_eur: float = 100_000
    purchase_max_eur: float = 250_000
    purchase_ideal_eur: float = 220_000
    ancillary_costs_eur: float = 15_000
    cruising_budget_year1_eur: float = 35_000
    repair_reserve_eur: float = 25_000
    total_available_eur: float = 400_000
    min_etf_remainder_eur: float = 150_000
    bargain_alert_threshold_eur: float = 180_000


class AlertConfig(BaseModel):
    """Notification and alert configuration."""

    weekly_update: bool = True
    monthly_summary: bool = True
    bargain_alert: bool = True
    bargain_models: list[str] = Field(
        default_factory=lambda: ["Bali 4.0", "Bali 4.1", "Nautitech 40"]
    )
    bargain_max_price_eur: float = 180_000
    email_to: Optional[str] = None
    telegram_chat_id: Optional[str] = None


class HermesConfig(BaseModel):
    """Master configuration for the Hermes agent."""

    hard_criteria: HardCriteria = Field(default_factory=HardCriteria)
    soft_criteria: SoftCriteria = Field(default_factory=SoftCriteria)
    wife_factor: WifeFactorCriteria = Field(default_factory=WifeFactorCriteria)
    budget: BudgetConfig = Field(default_factory=BudgetConfig)
    alerts: AlertConfig = Field(default_factory=AlertConfig)

    target_boats: list[TargetBoat] = Field(default_factory=lambda: [
        TargetBoat(
            rank=1,
            types=["Bali 4.0", "Bali 4.1", "Bali 4.3"],
            description="Best reference: modern, bright, equipped, Catana DNA, Pacific-proven",
            price_min_eur=200_000,
            price_max_eur=250_000,
            priority="high",
        ),
        TargetBoat(
            rank=2,
            types=["Nautitech 40", "Nautitech 435", "Nautitech 46"],
            description="Performance + family, if equipped and interior modernized",
            price_min_eur=200_000,
            price_max_eur=300_000,
            priority="high",
        ),
        TargetBoat(
            rank=3,
            types=["Fountaine Pajot Lucia 40", "Fountaine Pajot Astrea 42", "Fountaine Pajot Elba 45"],
            description="Modern, good compromise, Med start possible, check charter history",
            price_min_eur=180_000,
            price_max_eur=250_000,
            priority="medium",
        ),
        TargetBoat(
            rank=4,
            types=["Leopard 40", "Leopard 42", "Leopard 45"],
            description="Honest sailing, M&M design, interior variable - only if wife test passed",
            price_min_eur=200_000,
            price_max_eur=280_000,
            priority="medium",
        ),
        TargetBoat(
            rank=5,
            types=["Lagoon 42"],
            description="If cheap and clean, as Med-start option with resale value",
            price_min_eur=250_000,
            price_max_eur=320_000,
            priority="low",
        ),
    ])

    excluded_boats: list[ExcludedBoat] = Field(default_factory=lambda: [
        ExcludedBoat(pattern="Lagoon 450", reason="Too heavy, too much motor"),
        ExcludedBoat(pattern="Lagoon 46", reason="Too heavy, too much motor"),
        ExcludedBoat(pattern="Lagoon 50", reason="Too heavy, too much motor"),
        ExcludedBoat(pattern="Lagoon 52", reason="Too heavy, too much motor"),
        ExcludedBoat(pattern="Lagoon 55", reason="Too heavy, too much motor"),
        ExcludedBoat(pattern="trimaran", reason="Too little space, not family-friendly"),
        ExcludedBoat(pattern="Wharram", reason="No enclosed saloon, no comfort"),
    ])

    # Search parameters
    max_length_m: float = 15.0
    min_length_m: float = 11.0
    hull_types: list[str] = Field(default_factory=lambda: ["catamaran"])
    search_regions: list[str] = Field(
        default_factory=lambda: ["mediterranean", "caribbean", "pacific", "atlantic"]
    )


class Settings(BaseSettings):
    """Environment-based settings."""

    # API keys
    openai_api_key: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Scraping
    scrape_interval_hours: int = 6
    user_agent: str = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

    # Data storage
    data_dir: str = "./data"
    db_path: str = "./data/hermes.db"

    # Notifications
    email_smtp_host: str = ""
    email_smtp_port: int = 587
    email_from: str = ""
    email_password: str = ""

    class Config:
        env_prefix = "HERMES_"
        env_file = ".env"


def load_config(config_path: Optional[Path] = None) -> HermesConfig:
    """Load configuration from YAML file or use defaults."""
    if config_path and config_path.exists():
        with open(config_path) as f:
            data = yaml.safe_load(f)
        return HermesConfig(**data)
    return HermesConfig()
