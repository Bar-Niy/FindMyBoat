"""YachtWorld marketplace scraper."""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from hermes.config import HermesConfig, Settings
from hermes.models import (
    EngineType,
    HullMaterial,
    ListingSource,
    SearchResult,
    YachtListing,
)
from hermes.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.yachtworld.com"
SEARCH_URL = f"{BASE_URL}/boats-for-sale"


class YachtWorldScraper(BaseScraper):
    """Scraper for YachtWorld listings."""

    source = ListingSource.YACHTWORLD

    def __init__(self, config: HermesConfig, settings: Settings):
        super().__init__(config, settings)

    def search(self) -> SearchResult:
        """Search YachtWorld for matching catamarans."""
        result = SearchResult(source=self.source)

        try:
            params = self._build_yw_params()
            url = f"{SEARCH_URL}?{urlencode(params)}"
            logger.info(f"Searching YachtWorld: {url}")

            response = self.client.get(url)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")
            listings = self._extract_listings(soup)

            for raw in listings:
                listing = self.parse_listing(raw)
                if listing and not self._is_excluded(listing.title, listing.make, listing.model):
                    result.listings.append(listing)

            result.total_found = len(result.listings)
            logger.info(f"YachtWorld: found {result.total_found} listings")

        except Exception as e:
            logger.error(f"YachtWorld search error: {e}")
            result.errors.append(str(e))

        return result

    def _build_yw_params(self) -> dict:
        """Build YachtWorld search parameters."""
        return {
            "makemodel": "catamaran",
            "type": "sail",
            "condition": "used",
            "minlength": int(self.config.min_length_m * 3.28084),  # Convert to feet
            "maxlength": int(self.config.max_length_m * 3.28084),
            "minyear": self.config.hard_criteria.min_build_year,
            "maxprice": int(self.config.budget.purchase_max_eur),
            "currency": "EUR",
            "numbercabins": self.config.hard_criteria.min_cabins,
        }

    def _extract_listings(self, soup: BeautifulSoup) -> list[dict]:
        """Extract listing data from search results page."""
        listings = []

        # YachtWorld uses card-based listing layout
        cards = soup.find_all("a", class_=re.compile(r"listing-card|boat-card"))
        if not cards:
            # Fallback: look for JSON-LD or structured data
            cards = soup.find_all("div", attrs={"data-listing-id": True})

        for card in cards:
            try:
                listing_data = {
                    "url": card.get("href", ""),
                    "title": self._extract_text(card, "h2, .listing-title, .boat-name"),
                    "price": self._extract_text(card, ".price, .listing-price"),
                    "year": self._extract_text(card, ".year, .listing-year"),
                    "length": self._extract_text(card, ".length, .listing-length"),
                    "location": self._extract_text(card, ".location, .listing-location"),
                    "make": self._extract_text(card, ".make, .listing-make"),
                    "model": self._extract_text(card, ".model, .listing-model"),
                }
                if listing_data["title"]:
                    listings.append(listing_data)
            except Exception as e:
                logger.debug(f"Error parsing YW card: {e}")
                continue

        return listings

    def _extract_text(self, element, selector: str) -> str:
        """Extract text from first matching selector."""
        for sel in selector.split(", "):
            found = element.select_one(sel.strip())
            if found:
                return found.get_text(strip=True)
        return ""

    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse raw YachtWorld listing data."""
        try:
            url = raw_data.get("url", "")
            if url and not url.startswith("http"):
                url = f"{BASE_URL}{url}"

            title = raw_data.get("title", "")
            if not title:
                return None

            # Parse make/model from title
            make, model = self._parse_make_model(title)

            # Parse price
            price = self._parse_price(raw_data.get("price", ""))

            # Parse year
            year = self._safe_int(raw_data.get("year", ""))

            # Parse length (usually in feet from YW)
            length_m = self._parse_length(raw_data.get("length", ""))

            listing_id = f"yw_{url.split('/')[-1]}" if url else f"yw_{hash(title)}"

            return YachtListing(
                id=listing_id,
                source=self.source,
                url=url,
                title=title,
                make=make,
                model=model,
                year=year,
                length_m=length_m,
                price_eur=price,
                price_currency="EUR",
                location_city=raw_data.get("location", ""),
                hull_type="catamaran",
            )

        except Exception as e:
            logger.debug(f"Error parsing YW listing: {e}")
            return None

    def _parse_make_model(self, title: str) -> tuple[str, str]:
        """Extract make and model from listing title."""
        # Common patterns: "Bali 4.0", "Nautitech 40 Open", "Lagoon 42"
        known_makes = [
            "Bali", "Nautitech", "Fountaine Pajot", "Lagoon", "Leopard",
            "Catana", "Outremer", "Privilège", "Seawind", "Aventura",
        ]
        for make in known_makes:
            if make.lower() in title.lower():
                model = title.replace(make, "").strip()
                return make, model

        parts = title.split(" ", 1)
        return parts[0] if parts else "", parts[1] if len(parts) > 1 else ""

    def _parse_price(self, price_str: str) -> Optional[float]:
        """Parse price string to EUR float."""
        if not price_str:
            return None
        # Remove currency symbols and commas
        cleaned = re.sub(r"[^\d.]", "", price_str.replace(",", ""))
        return self._safe_float(cleaned)

    def _parse_length(self, length_str: str) -> Optional[float]:
        """Parse length string, converting from feet if necessary."""
        if not length_str:
            return None

        # Check if in meters
        if "m" in length_str.lower():
            num = re.search(r"[\d.]+", length_str)
            return float(num.group()) if num else None

        # Assume feet, convert
        num = re.search(r"[\d.]+", length_str)
        if num:
            feet = float(num.group())
            return round(feet * 0.3048, 1)
        return None
