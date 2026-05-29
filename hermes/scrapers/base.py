"""Base scraper interface for yacht marketplaces."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Optional

import httpx

from hermes.config import HermesConfig, Settings
from hermes.models import ListingSource, SearchResult, YachtListing

logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """Base class for all yacht marketplace scrapers."""

    source: ListingSource

    def __init__(self, config: HermesConfig, settings: Settings):
        self.config = config
        self.settings = settings
        self.client = httpx.Client(
            headers={"User-Agent": settings.user_agent},
            timeout=30.0,
            follow_redirects=True,
        )

    def close(self):
        """Close HTTP client."""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    @abstractmethod
    def search(self) -> SearchResult:
        """Execute search and return results."""
        ...

    @abstractmethod
    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse raw listing data into YachtListing model."""
        ...

    def _build_search_params(self) -> dict:
        """Build common search parameters from config."""
        return {
            "hull_type": "catamaran",
            "min_length": self.config.min_length_m,
            "max_length": self.config.max_length_m,
            "min_year": self.config.hard_criteria.min_build_year,
            "max_price": self.config.budget.purchase_max_eur,
            "min_cabins": self.config.hard_criteria.min_cabins,
        }

    def _is_excluded(self, title: str, make: str, model: str) -> bool:
        """Check if a listing matches any exclusion pattern."""
        combined = f"{title} {make} {model}".lower()
        for excluded in self.config.excluded_boats:
            if excluded.pattern.lower() in combined:
                logger.debug(f"Excluded: {title} (matched: {excluded.pattern})")
                return True

        # Length exclusion
        # Checked elsewhere, but double-check here
        return False

    def _safe_float(self, value) -> Optional[float]:
        """Safely convert to float."""
        if value is None:
            return None
        try:
            return float(str(value).replace(",", ".").replace(" ", ""))
        except (ValueError, TypeError):
            return None

    def _safe_int(self, value) -> Optional[int]:
        """Safely convert to int."""
        if value is None:
            return None
        try:
            return int(float(str(value).replace(",", ".").replace(" ", "")))
        except (ValueError, TypeError):
            return None
