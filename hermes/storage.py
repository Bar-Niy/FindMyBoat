"""Persistent storage for listings and tracking."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from hermes.models import PricePoint, YachtListing

logger = logging.getLogger(__name__)


class ListingStore:
    """JSON-file-based storage for yacht listings."""

    def __init__(self, data_dir: Path = Path("./data")):
        self.data_dir = data_dir
        self.listings_file = data_dir / "listings.json"
        self.archive_file = data_dir / "archive.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._listings: dict[str, YachtListing] = {}
        self._load()

    def _load(self):
        """Load listings from disk."""
        if self.listings_file.exists():
            try:
                data = json.loads(self.listings_file.read_text())
                for item in data:
                    listing = YachtListing(**item)
                    self._listings[listing.id] = listing
                logger.info(f"Loaded {len(self._listings)} listings")
            except Exception as e:
                logger.error(f"Error loading listings: {e}")

    def save(self):
        """Persist listings to disk."""
        data = [l.model_dump(mode="json") for l in self._listings.values()]
        self.listings_file.write_text(json.dumps(data, indent=2, default=str))
        logger.info(f"Saved {len(self._listings)} listings")


    def upsert(self, listing: YachtListing) -> bool:
        """
        Insert or update a listing.
        Returns True if listing is new.
        """
        existing = self._listings.get(listing.id)

        if existing:
            # Update last_seen
            listing.first_seen = existing.first_seen
            listing.price_history = existing.price_history

            # Track price changes
            if (
                listing.price_eur
                and existing.price_eur
                and listing.price_eur != existing.price_eur
            ):
                listing.price_history.append(
                    PricePoint(
                        date=date.today(),
                        price_eur=listing.price_eur,
                        currency=listing.price_currency,
                    )
                )
                logger.info(
                    f"Price change [{listing.title}]: "
                    f"€{existing.price_eur:,.0f} -> €{listing.price_eur:,.0f}"
                )

            # Calculate days on market
            listing.days_on_market = (
                datetime.now() - listing.first_seen
            ).days

            self._listings[listing.id] = listing
            return False
        else:
            # New listing
            listing.first_seen = datetime.now()
            listing.last_seen = datetime.now()
            if listing.price_eur:
                listing.price_history = [
                    PricePoint(
                        date=date.today(),
                        price_eur=listing.price_eur,
                        currency=listing.price_currency,
                    )
                ]
            self._listings[listing.id] = listing
            return True

    def get_all(self) -> list[YachtListing]:
        """Get all tracked listings."""
        return list(self._listings.values())

    def get_new_since(self, since: datetime) -> list[YachtListing]:
        """Get listings first seen after given datetime."""
        return [
            l for l in self._listings.values()
            if l.first_seen >= since
        ]

    def get_by_id(self, listing_id: str) -> Optional[YachtListing]:
        """Get a specific listing by ID."""
        return self._listings.get(listing_id)

    def get_price_drops(self) -> list[YachtListing]:
        """Get listings that have had price reductions."""
        drops = []
        for listing in self._listings.values():
            if len(listing.price_history) >= 2:
                latest = listing.price_history[-1].price_eur
                previous = listing.price_history[-2].price_eur
                if latest < previous:
                    drops.append(listing)
        return drops

    def count(self) -> int:
        """Return total number of tracked listings."""
        return len(self._listings)

    def remove(self, listing_id: str):
        """Remove a listing (e.g., sold)."""
        if listing_id in self._listings:
            del self._listings[listing_id]
