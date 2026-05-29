"""Listing enrichment via AI-powered description analysis."""

from __future__ import annotations

import logging
import re
from typing import Optional

from hermes.config import HermesConfig, Settings
from hermes.models import YachtListing

logger = logging.getLogger(__name__)


class ListingEnricher:
    """Enrich listings by parsing descriptions for specs."""

    def __init__(self, config: HermesConfig, settings: Settings):
        self.config = config
        self.settings = settings

    def enrich(self, listing: YachtListing) -> YachtListing:
        """Extract additional specs from listing description."""
        desc = listing.listing_description.lower()
        if not desc:
            return listing

        # Solar
        if listing.solar_watts is None:
            listing.solar_watts = self._extract_solar(desc)

        # Battery
        if listing.battery_ah is None:
            listing.battery_ah = self._extract_battery_ah(desc)
            if not listing.battery_type:
                listing.battery_type = self._extract_battery_type(desc)

        # Inverter
        if listing.inverter_watts is None:
            listing.inverter_watts = self._extract_inverter(desc)


        # Watermaker
        if listing.has_watermaker is None:
            listing.has_watermaker = self._check_watermaker(desc)
            if listing.has_watermaker and listing.watermaker_lph is None:
                listing.watermaker_lph = self._extract_watermaker_rate(desc)

        # Starlink
        if listing.has_starlink is None:
            listing.has_starlink = "starlink" in desc
        if listing.starlink_ready is None:
            listing.starlink_ready = listing.has_starlink or "starlink" in desc

        # Safety
        if listing.has_liferaft is None:
            listing.has_liferaft = any(
                kw in desc for kw in ["liferaft", "life raft", "life-raft"]
            )
        if listing.has_epirb is None:
            listing.has_epirb = "epirb" in desc
        if listing.has_ais_transceiver is None:
            listing.has_ais_transceiver = (
                "ais" in desc and "transponder" in desc
            ) or "ais transceiver" in desc

        # Comfort
        if listing.has_ac is None:
            listing.has_ac = any(
                kw in desc for kw in ["air condition", "a/c", "aircon", "climatisation"]
            )
        if listing.has_washing_machine is None:
            listing.has_washing_machine = any(
                kw in desc for kw in ["washing machine", "washer", "waschmaschine"]
            )
        if listing.has_generator is None:
            listing.has_generator = any(
                kw in desc for kw in ["generator", "genset", "fischer panda", "onan"]
            )

        # Charter history
        if listing.charter_history is None:
            listing.charter_history = any(
                kw in desc for kw in ["charter", "rental", "fleet"]
            )

        # Owner's version
        if listing.is_owners_version is None:
            listing.is_owners_version = any(
                kw in desc for kw in ["owner", "owner's", "owners version", "3 cabin"]
            )

        return listing

    def _extract_solar(self, desc: str) -> Optional[int]:
        """Extract solar panel wattage from description."""
        patterns = [
            r"(\d{3,4})\s*w(?:att)?(?:s)?\s*(?:solar|panel)",
            r"solar\s*(?:panel)?s?\s*(\d{3,4})\s*w",
            r"(\d{3,4})\s*wp?\s*solar",
        ]
        for pattern in patterns:
            match = re.search(pattern, desc)
            if match:
                return int(match.group(1))
        return None

    def _extract_battery_ah(self, desc: str) -> Optional[int]:
        """Extract battery capacity from description."""
        patterns = [
            r"(\d{3,4})\s*ah",
            r"battery\s*(?:bank)?\s*(\d{3,4})",
            r"(\d{3,4})\s*amp.?h",
        ]
        for pattern in patterns:
            match = re.search(pattern, desc)
            if match:
                return int(match.group(1))
        return None

    def _extract_battery_type(self, desc: str) -> str:
        """Determine battery chemistry."""
        if any(kw in desc for kw in ["lithium", "lifepo4", "lifep04"]):
            return "lithium"
        elif "agm" in desc:
            return "agm"
        elif "gel" in desc:
            return "gel"
        return ""

    def _extract_inverter(self, desc: str) -> Optional[int]:
        """Extract inverter wattage."""
        patterns = [
            r"inverter\s*(\d{4,5})\s*w",
            r"(\d{4,5})\s*w\s*inverter",
            r"(\d+(?:\.\d+)?)\s*kw\s*inverter",
        ]
        for pattern in patterns:
            match = re.search(pattern, desc)
            if match:
                val = match.group(1)
                if "." in val:
                    return int(float(val) * 1000)
                return int(val)
        return None

    def _check_watermaker(self, desc: str) -> bool:
        """Check if watermaker is mentioned."""
        return any(
            kw in desc
            for kw in ["watermaker", "water maker", "desalinator", "dessalinisateur"]
        )

    def _extract_watermaker_rate(self, desc: str) -> Optional[float]:
        """Extract watermaker production rate."""
        patterns = [
            r"(\d+)\s*l(?:itre)?s?/?h",
            r"(\d+)\s*l/h",
            r"watermaker\s*(\d+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, desc)
            if match:
                return float(match.group(1))
        return None
