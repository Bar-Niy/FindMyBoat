"""Scoring and ranking engine for yacht listings."""

from __future__ import annotations

import logging
from typing import Optional

from hermes.config import HermesConfig
from hermes.models import YachtListing

logger = logging.getLogger(__name__)


class ScoringEngine:
    """Composite scoring algorithm for ranking yacht listings."""

    def __init__(self, config: HermesConfig):
        self.config = config
        self.soft = config.soft_criteria
        self.budget = config.budget
        self.wife = config.wife_factor

    def score(self, listing: YachtListing) -> float:
        """
        Calculate overall score (0-100) for a listing.
        Higher is better.
        """
        scores = {}

        # 1. Sailing performance (weight: 0.20)
        scores["sailing_performance"] = self._score_sailing_performance(listing)

        # 2. Offshore proven (weight: 0.15)
        scores["offshore_proven"] = self._score_offshore(listing)

        # 3. Rig type (weight: 0.10)
        scores["rig_type"] = self._score_rig(listing)

        # 4. Drivetrain (weight: 0.05)
        scores["drivetrain"] = self._score_drivetrain(listing)

        # 5. A/C (weight: 0.05)
        scores["ac"] = 100.0 if listing.has_ac else 0.0

        # 6. Washing machine (weight: 0.03)
        scores["washing_machine"] = 100.0 if listing.has_washing_machine else 0.0

        # 7. Generator (weight: 0.02)
        scores["generator"] = 100.0 if listing.has_generator else 0.0

        # 8. Price vs budget (weight: 0.20)
        scores["price_value"] = self._score_price(listing)

        # 9. Wife factor / interior (weight: 0.20)
        scores["wife_factor"] = self._score_wife_factor(listing)

        # 10. Model preference bonus
        scores["model_bonus"] = self._score_model_preference(listing)

        # Calculate weighted total
        weights = {
            "sailing_performance": self.soft.sailing_performance_weight,
            "offshore_proven": self.soft.offshore_proven_weight,
            "rig_type": self.soft.rig_weight,
            "drivetrain": self.soft.drivetrain_weight,
            "ac": self.soft.ac_weight,
            "washing_machine": self.soft.washing_machine_weight,
            "generator": self.soft.generator_weight,
            "price_value": self.soft.price_weight,
            "wife_factor": self.soft.wife_factor_weight,
            "model_bonus": 0.0,  # Additive bonus, not weighted
        }

        weighted_total = sum(
            scores[k] * weights.get(k, 0) for k in scores if k != "model_bonus"
        )

        # Add model bonus (up to 10 extra points)
        overall = weighted_total + scores["model_bonus"] * 0.10

        # Clamp to 0-100
        overall = max(0, min(100, overall))

        # Store breakdown
        listing.score_breakdown = scores
        listing.soft_score = weighted_total
        listing.wife_factor_score = scores["wife_factor"]
        listing.overall_score = round(overall, 1)

        return overall

    def _score_sailing_performance(self, listing: YachtListing) -> float:
        """Score based on SA/D ratio and general sailing capability."""
        if listing.sail_area_sqm and listing.displacement_kg:
            # Calculate SA/D ratio
            sa_d = listing.sail_area_sqm / (listing.displacement_kg / 1000) ** (2/3)
            if sa_d >= 18:
                return 100.0
            elif sa_d >= self.soft.min_sa_d_ratio:
                return 80.0
            elif sa_d >= 14:
                return 50.0
            else:
                return 20.0

        # Heuristic based on known models
        model_lower = f"{listing.make} {listing.model}".lower()
        performance_boats = ["nautitech", "catana", "outremer", "bali 4.0", "bali 4.1"]
        heavy_boats = ["lagoon 45", "lagoon 46", "lagoon 50"]

        if any(b in model_lower for b in performance_boats):
            return 80.0
        elif any(b in model_lower for b in heavy_boats):
            return 30.0
        else:
            return 50.0  # Unknown - neutral score

    def _score_offshore(self, listing: YachtListing) -> float:
        """Score based on offshore capability and documented passages."""
        score = 50.0  # Base score

        if listing.documented_passages:
            num_passages = len(listing.documented_passages)
            passage_text = " ".join(listing.documented_passages).lower()

            if "circumnavigation" in passage_text:
                score = 100.0
            elif "pacific" in passage_text or "atlantic" in passage_text:
                score = 90.0
            elif num_passages > 0:
                score = 70.0

        # Bonus for safety equipment (offshore-ready indicators)
        if listing.has_liferaft:
            score += 5
        if listing.has_epirb:
            score += 5
        if listing.has_ais_transceiver:
            score += 5

        return min(100.0, score)

    def _score_rig(self, listing: YachtListing) -> float:
        """Score based on rig type preference."""
        if listing.rig_type is None:
            return 50.0  # Unknown

        if listing.rig_type.value in self.soft.preferred_rig_types:
            return 100.0
        elif listing.rig_type.value == "ketch":
            return 60.0
        elif listing.rig_type.value == "gaff":
            return 30.0
        else:
            return 20.0

    def _score_drivetrain(self, listing: YachtListing) -> float:
        """Score based on drivetrain type."""
        # Based on listing description analysis
        desc = listing.listing_description.lower()
        if "saildrive" in desc:
            return 100.0
        elif "shaft" in desc:
            return 80.0
        return 50.0  # Unknown

    def _score_price(self, listing: YachtListing) -> float:
        """Score based on price vs budget (lower is better)."""
        if not listing.price_eur:
            return 50.0

        price = listing.price_eur
        ideal = self.budget.purchase_ideal_eur
        max_budget = self.budget.purchase_max_eur

        if price <= self.budget.bargain_alert_threshold_eur:
            return 100.0  # Bargain territory
        elif price <= ideal:
            # Linear from 100 to 80 within bargain to ideal range
            ratio = (price - self.budget.bargain_alert_threshold_eur) / (
                ideal - self.budget.bargain_alert_threshold_eur
            )
            return 100 - (ratio * 20)
        elif price <= max_budget:
            # Linear from 80 to 40 within ideal to max range
            ratio = (price - ideal) / (max_budget - ideal)
            return 80 - (ratio * 40)
        else:
            # Over budget - score drops rapidly
            over_ratio = (price - max_budget) / max_budget
            return max(0, 40 - over_ratio * 100)

    def _score_wife_factor(self, listing: YachtListing) -> float:
        """
        Score based on interior/design criteria.
        Uses text analysis of description and known model characteristics.
        """
        score = 50.0  # Base neutral score

        # Analyze description for likes/dislikes
        desc = listing.listing_description.lower()
        title = listing.title.lower()
        combined = f"{desc} {title}"

        # Check for liked features
        likes_found = 0
        for feature in self.wife.likes:
            if feature.lower() in combined:
                likes_found += 1

        # Check for disliked features
        dislikes_found = 0
        for feature in self.wife.dislikes:
            if feature.lower() in combined:
                dislikes_found += 1

        # Adjust score based on matches
        if likes_found > 0:
            score += min(likes_found * 8, 40)
        if dislikes_found > 0:
            score -= min(dislikes_found * 10, 50)

        # Known model bonuses/penalties for wife factor
        model_lower = f"{listing.make} {listing.model}".lower()
        wife_approved_models = {
            "bali 4.0": 25, "bali 4.1": 25, "bali 4.3": 25, "bali 4.5": 25,
            "fountaine pajot lucia": 20, "fountaine pajot astrea": 20,
            "fountaine pajot elba": 20,
            "nautitech 40 open": 15,
            "nautitech 46 open": 15,
        }
        wife_rejected_models = {
            "lagoon 450": -20, "lagoon 46": -15,
            "leopard 40": -5,  # Variable, needs wife test
        }

        for model_key, bonus in wife_approved_models.items():
            if model_key in model_lower:
                score += bonus
                break

        for model_key, penalty in wife_rejected_models.items():
            if model_key in model_lower:
                score += penalty
                break

        return max(0, min(100, score))

    def _score_model_preference(self, listing: YachtListing) -> float:
        """Bonus score based on target boat preferences."""
        model_lower = f"{listing.make} {listing.model}".lower()

        for target in self.config.target_boats:
            for t in target.types:
                if t.lower() in model_lower:
                    # Higher rank = higher bonus
                    return 100.0 - (target.rank - 1) * 15

        return 0.0  # No preference match

    def rank_listings(self, listings: list[YachtListing]) -> list[YachtListing]:
        """Score and rank a list of listings."""
        for listing in listings:
            self.score(listing)

        # Sort by overall score descending
        ranked = sorted(listings, key=lambda x: x.overall_score or 0, reverse=True)

        logger.info(
            f"Ranked {len(ranked)} listings. "
            f"Top score: {ranked[0].overall_score if ranked else 'N/A'}"
        )
        return ranked

    def get_price_assessment(self, listing: YachtListing) -> str:
        """Assess if price is fair for the model/year/condition."""
        if not listing.price_eur:
            return "unknown"

        price = listing.price_eur

        # Check against target boat price ranges
        model_lower = f"{listing.make} {listing.model}".lower()
        for target in self.config.target_boats:
            for t in target.types:
                if t.lower() in model_lower:
                    mid_price = (target.price_min_eur + target.price_max_eur) / 2
                    if price < target.price_min_eur * 0.9:
                        return "underpriced"
                    elif price <= mid_price:
                        return "fair"
                    elif price <= target.price_max_eur:
                        return "fair-high"
                    else:
                        return "overpriced"

        # Generic assessment based on budget
        if price <= self.budget.bargain_alert_threshold_eur:
            return "bargain"
        elif price <= self.budget.purchase_ideal_eur:
            return "good-value"
        elif price <= self.budget.purchase_max_eur:
            return "within-budget"
        else:
            return "over-budget"
