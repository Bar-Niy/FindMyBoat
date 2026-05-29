"""Data models for yacht listings and specifications."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class HullMaterial(str, Enum):
    GRP = "grp"
    ALUMINIUM = "aluminium"
    CARBON = "carbon"
    WOOD = "wood"
    STEEL = "steel"
    OTHER = "other"


class EngineType(str, Enum):
    DIESEL = "diesel"
    ELECTRIC = "electric"
    DIESEL_ELECTRIC = "diesel_electric"
    PETROL = "petrol"
    OUTBOARD = "outboard"
    OTHER = "other"


class RigType(str, Enum):
    SLOOP = "sloop"
    CUTTER = "cutter"
    KETCH = "ketch"
    GAFF = "gaff"
    WISHBONE = "wishbone"
    OTHER = "other"


class ListingSource(str, Enum):
    YACHTWORLD = "yachtworld"
    BOAT24 = "boat24"
    SCANBOAT = "scanboat"
    CATAMARAN_GURU = "catamaran_guru"
    MULTIHULL_NET = "multihull_net"
    MANUAL = "manual"


class YachtListing(BaseModel):
    """Represents a single yacht listing from any marketplace."""

    # Identity
    id: str = Field(description="Unique listing identifier (source + listing ID)")
    source: ListingSource
    url: str
    title: str

    # Core specs
    make: str = ""
    model: str = ""
    year: Optional[int] = None
    length_m: Optional[float] = None
    beam_m: Optional[float] = None
    draft_m: Optional[float] = None
    displacement_kg: Optional[float] = None

    # Hull & rig
    hull_material: Optional[HullMaterial] = None
    hull_type: str = "catamaran"  # catamaran, monohull
    rig_type: Optional[RigType] = None
    sail_area_sqm: Optional[float] = None

    # Engine
    engine_type: Optional[EngineType] = None
    engine_count: Optional[int] = None
    engine_hp: Optional[float] = None

    # Layout
    cabins: Optional[int] = None
    heads: Optional[int] = None
    berths: Optional[int] = None
    is_owners_version: Optional[bool] = None

    # Electrics
    solar_watts: Optional[int] = None
    battery_ah: Optional[int] = None
    battery_type: str = ""  # lithium, agm, gel
    inverter_watts: Optional[int] = None

    # Systems
    has_watermaker: Optional[bool] = None
    watermaker_lph: Optional[float] = None
    has_starlink: Optional[bool] = None
    starlink_ready: Optional[bool] = None
    has_ac: Optional[bool] = None
    has_washing_machine: Optional[bool] = None
    has_generator: Optional[bool] = None

    # Safety
    has_liferaft: Optional[bool] = None
    has_epirb: Optional[bool] = None
    has_ais_transceiver: Optional[bool] = None

    # History
    charter_history: Optional[bool] = None
    documented_passages: list[str] = Field(default_factory=list)
    service_history_available: Optional[bool] = None

    # Price & location
    price_eur: Optional[float] = None
    price_currency: str = "EUR"
    price_original: Optional[float] = None
    location_country: str = ""
    location_city: str = ""
    location_region: str = ""  # med, caribbean, pacific, atlantic

    # Listing metadata
    first_seen: datetime = Field(default_factory=datetime.now)
    last_seen: datetime = Field(default_factory=datetime.now)
    days_on_market: int = 0
    price_history: list[PricePoint] = Field(default_factory=list)
    listing_description: str = ""
    images: list[str] = Field(default_factory=list)

    # Scores (filled by scoring engine)
    hard_criteria_pass: Optional[bool] = None
    soft_score: Optional[float] = None
    wife_factor_score: Optional[float] = None
    overall_score: Optional[float] = None
    score_breakdown: dict[str, float] = Field(default_factory=dict)


class PricePoint(BaseModel):
    """Price observation at a point in time."""

    date: date
    price_eur: float
    currency: str = "EUR"
    original_price: Optional[float] = None


class SearchResult(BaseModel):
    """Result from a marketplace search."""

    source: ListingSource
    listings: list[YachtListing] = Field(default_factory=list)
    total_found: int = 0
    search_timestamp: datetime = Field(default_factory=datetime.now)
    errors: list[str] = Field(default_factory=list)


class ShortlistEntry(BaseModel):
    """A boat on the shortlist with analysis."""

    listing: YachtListing
    rank: int
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    price_assessment: str = ""  # underpriced, fair, overpriced
    recommended_action: str = ""  # watch, inquire, urgent
    notes: str = ""
