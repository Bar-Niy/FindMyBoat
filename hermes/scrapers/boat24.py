"""Boat24 marketplace scraper."""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from hermes.config import HermesConfig, Settings
from hermes.models import ListingSource, SearchResult, YachtListing
from hermes.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

BASE_URL = "https://www.boat24.com"
SEARCH_URL = f"{BASE_URL}/en/sailboats"


class Boat24Scraper(BaseScraper):
    """Scraper for Boat24.com listings (strong European coverage)."""

    source = ListingSource.BOAT24

    def __init__(self, config: HermesConfig, settings: Settings):
        super().__init__(config, settings)

    def search(self) -> SearchResult:
        """Search Boat24 for matching catamarans."""
        result = SearchResult(source=self.source)

        try:
            params = self._build_params()
            url = f"{SEARCH_URL}?{urlencode(params)}"
            logger.info(f"Searching Boat24: {url}")

            response = self.client.get(url)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")
            listings = self._extract_listings(soup)

            for raw in listings:
                listing = self.parse_listing(raw)
                if listing and not self._is_excluded(listing.title, listing.make, listing.model):
                    result.listings.append(listing)

            result.total_found = len(result.listings)
            logger.info(f"Boat24: found {result.total_found} listings")

        except Exception as e:
            logger.error(f"Boat24 search error: {e}")
            result.errors.append(str(e))

        return result

    def _build_params(self) -> dict:
        """Build Boat24 search parameters."""
        return {
            "cat": "catamaran",
            "cond": "used",
            "lmin": self.config.min_length_m,
            "lmax": self.config.max_length_m,
            "ymin": self.config.hard_criteria.min_build_year,
            "pmax": int(self.config.budget.purchase_max_eur),
            "cur": "EUR",
        }

    def _extract_listings(self, soup: BeautifulSoup) -> list[dict]:
        """Extract listing cards from Boat24 results page."""
        listings = []

        cards = soup.find_all("article", class_=re.compile(r"boat|listing|result"))
        if not cards:
            cards = soup.find_all("div", class_=re.compile(r"boat-item|search-result"))

        for card in cards:
            try:
                link = card.find("a", href=True)
                listing_data = {
                    "url": link["href"] if link else "",
                    "title": self._get_text(card, "h2, h3, .title, .boat-title"),
                    "price": self._get_text(card, ".price, .boat-price"),
                    "year": self._get_text(card, ".year, .boat-year"),
                    "length": self._get_text(card, ".length, .boat-length"),
                    "location": self._get_text(card, ".location, .boat-location"),
                    "cabins": self._get_text(card, ".cabins"),
                    "engines": self._get_text(card, ".engines, .engine"),
                }
                if listing_data["title"]:
                    listings.append(listing_data)
            except Exception as e:
                logger.debug(f"Error parsing Boat24 card: {e}")
                continue

        return listings

    def _get_text(self, element, selector: str) -> str:
        """Get text from first matching CSS selector."""
        for sel in selector.split(", "):
            found = element.select_one(sel.strip())
            if found:
                return found.get_text(strip=True)
        return ""

    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse raw Boat24 listing."""
        try:
            title = raw_data.get("title", "")
            if not title:
                return None

            url = raw_data.get("url", "")
            if url and not url.startswith("http"):
                url = f"{BASE_URL}{url}"

            make, model = self._parse_make_model(title)
            price = self._parse_price(raw_data.get("price", ""))
            year = self._safe_int(raw_data.get("year"))
            length_m = self._parse_length(raw_data.get("length", ""))
            cabins = self._safe_int(raw_data.get("cabins"))

            listing_id = f"b24_{url.split('/')[-1]}" if url else f"b24_{hash(title)}"

            return YachtListing(
                id=listing_id,
                source=self.source,
                url=url,
                title=title,
                make=make,
                model=model,
                year=year,
                length_m=length_m,
                cabins=cabins,
                price_eur=price,
                price_currency="EUR",
                location_city=raw_data.get("location", ""),
                hull_type="catamaran",
            )

        except Exception as e:
            logger.debug(f"Error parsing Boat24 listing: {e}")
            return None

    def _parse_make_model(self, title: str) -> tuple[str, str]:
        """Extract make and model from title."""
        known_makes = [
            "Bali", "Nautitech", "Fountaine Pajot", "Lagoon", "Leopard",
            "Catana", "Outremer", "Privilège", "Seawind",
        ]
        for make in known_makes:
            if make.lower() in title.lower():
                model = title.lower().replace(make.lower(), "").strip()
                return make, model
        parts = title.split(" ", 1)
        return parts[0], parts[1] if len(parts) > 1 else ""

    def _parse_price(self, price_str: str) -> Optional[float]:
        """Parse price to EUR."""
        if not price_str:
            return None
        cleaned = re.sub(r"[^\d.]", "", price_str.replace(",", ""))
        return self._safe_float(cleaned)

    def _parse_length(self, length_str: str) -> Optional[float]:
        """Parse length to meters."""
        if not length_str:
            return None
        num = re.search(r"[\d.,]+", length_str)
        if num:
            val = float(num.group().replace(",", "."))
            # If > 30, probably in feet
            if val > 30:
                return round(val * 0.3048, 1)
            return val
        return None
