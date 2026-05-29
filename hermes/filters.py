"""Filtering engine for yacht listings based on hard and soft criteria."""

from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from hermes.config import HermesConfig
from hermes.models import YachtListing

logger = logging.getLogger(__name__)


class FilterEngine:
    """Applies hard exclusion criteria and soft scoring to listings."""

    def __init__(self, config: HermesConfig):
        self.config = config
        self.hard = config.hard_criteria
        self.soft = config.soft_criteria

    def apply_hard_filters(self, listing: YachtListing) -> tuple[bool, list[str]]:
        """
        Apply hard exclusion criteria.
        Returns (passes, list of failure reasons).
        """
        failures = []

        # Age / build year
        if listing.year:
            current_year = date.today().year
            age = current_year - listing.year
            if age > self.hard.max_age_years:
                failures.append(f"Too old: {listing.year} ({age} years)")
            if listing.year < self.hard.min_build_year:
                failures.append(f"Built before {self.hard.min_build_year}")

        # Hull material
        if listing.hull_material:
            if listing.hull_material.value not in self.hard.allowed_hull_materials:
                failures.append(f"Hull material: {listing.hull_material.value}")

        # Engines
        if listing.engine_count is not None:
            if listing.engine_count < self.hard.min_engines:
                failures.append(f"Only {listing.engine_count} engine(s), need {self.hard.min_engines}")
        if listing.engine_type:
            if listing.engine_type.value not in self.hard.allowed_engine_types:
                failures.append(f"Engine type: {listing.engine_type.value}")

        # Cabins
        if listing.cabins is not None:
            if listing.cabins < self.hard.min_cabins:
                failures.append(f"Only {listing.cabins} cabins, need {self.hard.min_cabins}")

        # Solar
        if listing.solar_watts is not None:
            if listing.solar_watts < self.hard.min_solar_watts:
                failures.append(
                    f"Solar: {listing.solar_watts}W < {self.hard.min_solar_watts}W"
                )

        # Battery
        if listing.battery_ah is not None:
            if listing.battery_ah < self.hard.min_battery_ah:
                failures.append(
                    f"Battery: {listing.battery_ah}Ah < {self.hard.min_battery_ah}Ah"
                )

        # Inverter
        if listing.inverter_watts is not None:
            if listing.inverter_watts < self.hard.min_inverter_watts:
                failures.append(
                    f"Inverter: {listing.inverter_watts}W < {self.hard.min_inverter_watts}W"
                )

        # Starlink
        if self.hard.requires_starlink_or_ready:
            if listing.has_starlink is False and listing.starlink_ready is False:
                failures.append("No Starlink / not Starlink-ready")

        # Watermaker
        if self.hard.requires_watermaker:
            if listing.has_watermaker is False:
                failures.append("No watermaker")
            elif listing.watermaker_lph is not None:
                if listing.watermaker_lph < self.hard.min_watermaker_lph:
                    failures.append(
                        f"Watermaker: {listing.watermaker_lph}L/h < {self.hard.min_watermaker_lph}L/h"
                    )

        # Safety equipment
        if self.hard.requires_liferaft and listing.has_liferaft is False:
            failures.append("No liferaft")
        if self.hard.requires_epirb and listing.has_epirb is False:
            failures.append("No EPIRB")
        if self.hard.requires_ais_transceiver and listing.has_ais_transceiver is False:
            failures.append("No AIS transceiver")

        # Length limit
        if listing.length_m:
            if listing.length_m > self.config.max_length_m:
                failures.append(f"Too long: {listing.length_m}m > {self.config.max_length_m}m")

        # Budget hard cap
        if listing.price_eur:
            if listing.price_eur > self.config.budget.purchase_max_eur:
                failures.append(
                    f"Over budget: €{listing.price_eur:,.0f} > €{self.config.budget.purchase_max_eur:,.0f}"
                )

        # Exclusion patterns (make/model)
        combined = f"{listing.title} {listing.make} {listing.model}".lower()
        for excluded in self.config.excluded_boats:
            if excluded.pattern.lower() in combined:
                failures.append(f"Excluded model: {excluded.pattern} ({excluded.reason})")

        passes = len(failures) == 0
        listing.hard_criteria_pass = passes

        if failures:
            logger.debug(f"FAIL [{listing.title}]: {', '.join(failures)}")

        return passes, failures

    def check_potential(self, listing: YachtListing) -> bool:
        """
        Check if a listing has potential even with incomplete data.
        Used for listings where not all specs are known yet.
        Fails only on confirmed exclusion criteria.
        """
        # If we have confirmed failures, exclude
        passes, failures = self.apply_hard_filters(listing)

        # But if the only issues are with None values (unknown data), keep it
        confirmed_failures = [
            f for f in failures
            if "Too old" in f
            or "Built before" in f
            or "Hull material" in f
            or "Engine type" in f
            or "Excluded model" in f
            or "Over budget" in f
            or "Too long" in f
        ]
        return len(confirmed_failures) == 0

    def filter_batch(
        self, listings: list[YachtListing], strict: bool = False
    ) -> tuple[list[YachtListing], list[YachtListing]]:
        """
        Filter a batch of listings.
        Returns (passed, failed) lists.
        If strict=False, keeps listings with potential (unknown data treated as possible pass).
        """
        passed = []
        failed = []

        for listing in listings:
            if strict:
                passes, _ = self.apply_hard_filters(listing)
                if passes:
                    passed.append(listing)
                else:
                    failed.append(listing)
            else:
                if self.check_potential(listing):
                    passed.append(listing)
                else:
                    failed.append(listing)

        logger.info(
            f"Filter results: {len(passed)} passed, {len(failed)} failed "
            f"(strict={strict})"
        )
        return passed, failed
