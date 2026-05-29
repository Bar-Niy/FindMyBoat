"""OpenAI Vision integration for interior/wife-factor image analysis."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Optional

import httpx
from openai import OpenAI

from hermes.config import HermesConfig, Settings
from hermes.models import YachtListing

logger = logging.getLogger(__name__)

# System prompt for the vision model - encodes wife-factor criteria
INTERIOR_ANALYSIS_PROMPT = """You are an expert yacht interior analyst helping a family find their perfect liveaboard catamaran. 

Analyze the yacht interior photo(s) and score based on these specific aesthetic preferences:

LIKES (score higher for these):
- Bright, airy, open spaces
- Large window surfaces, lots of natural light
- Integrated cockpit-saloon (indoor-outdoor flow)
- Modern, minimalist, Scandinavian-inspired design
- White, grey, light blue, light wood tones
- Spacious feeling

DISLIKES (score lower for these):
- Dark, enclosed, small portholes
- Little visibility outside
- Compartmentalized, separated spaces
- "Marine" look from the 80s/90s, lots of dark wood, beige, green
- Dark brown, cherry wood, gold fittings, kitschy details
- "Retiree interior," overloaded, too much decor

ADDITIONAL CONTEXT:
- This is for a family with a toddler and dog
- Remote work capability matters (desk space, good lighting)
- The couple values modern design and natural light above all

Provide your analysis in the following JSON format:
{
    "wife_factor_score": <0-100 integer>,
    "brightness_score": <0-100>,
    "modernity_score": <0-100>,
    "spaciousness_score": <0-100>,
    "natural_light_score": <0-100>,
    "indoor_outdoor_flow": <0-100>,
    "family_friendliness": <0-100>,
    "work_from_boat_score": <0-100>,
    "overall_impression": "<one sentence summary>",
    "likes_detected": ["<list of positive features spotted>"],
    "concerns": ["<list of potential issues>"],
    "style_era": "<modern/contemporary/classic/dated>",
    "dominant_colors": ["<main colors observed>"],
    "recommendation": "<strong_yes/yes/neutral/no/strong_no>"
}

Be honest and critical. A score of 50 is neutral/average. Only give 80+ for truly modern, bright, Scandinavian-style interiors."""


EQUIPMENT_ANALYSIS_PROMPT = """Analyze this yacht photo for visible equipment and technical features.
Look for and report any of the following you can identify:

- Solar panels (estimate wattage based on panel count/size)
- Battery bank type (lithium labels, BMS units)
- Inverter/charger equipment
- Watermaker
- Starlink dish or mounting
- Navigation electronics (chartplotter, radar, AIS)
- Safety equipment (liferaft, EPIRB, flares)
- Generator
- Air conditioning units
- Washing machine
- Davits/dinghy
- Anchor windlass
- Sail condition (new/worn)
- Rig condition

Provide your findings in JSON format:
{
    "solar_panels_visible": <true/false>,
    "estimated_solar_watts": <number or null>,
    "battery_type_visible": "<lithium/agm/gel/unknown/not_visible>",
    "watermaker_visible": <true/false>,
    "starlink_visible": <true/false>,
    "starlink_mount_visible": <true/false>,
    "navigation_equipment": ["<list of identified equipment>"],
    "safety_equipment": ["<list of identified items>"],
    "generator_visible": <true/false>,
    "ac_visible": <true/false>,
    "washing_machine_visible": <true/false>,
    "general_condition": "<excellent/good/fair/poor>",
    "notes": "<any additional observations>"
}

Only report what you can actually see. Use null/false for items not visible."""


class VisionAnalyzer:
    """
    Analyzes yacht listing images using OpenAI GPT-4o vision.
    
    Provides:
    - Wife-factor scoring based on interior aesthetics
    - Equipment detection from photos
    - Combined analysis for overall listing enrichment
    """

    def __init__(self, config: HermesConfig, settings: Settings):
        self.config = config
        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key)
        self.http_client = httpx.Client(timeout=30.0)
        self.model = "gpt-4o"

    def analyze_interior(
        self, image_urls: list[str], listing: Optional[YachtListing] = None
    ) -> dict:
        """
        Analyze interior photos for wife-factor scoring.
        
        Args:
            image_urls: List of image URLs to analyze
            listing: Optional listing for context (model name, etc.)
            
        Returns:
            Analysis dict with wife_factor_score and detailed breakdown
        """
        if not image_urls:
            logger.warning("No images provided for interior analysis")
            return {"wife_factor_score": None, "error": "no_images"}

        if not self.settings.openai_api_key:
            logger.warning("OpenAI API key not configured")
            return {"wife_factor_score": None, "error": "no_api_key"}

        # Build context message
        context = ""
        if listing:
            context = (
                f"\nContext: This is a {listing.year or ''} {listing.make} {listing.model}. "
                f"Price: €{listing.price_eur:,.0f}. " if listing.price_eur else ""
                f"Location: {listing.location_city or listing.location_country or 'unknown'}."
            )

        try:
            # Prepare image content for the API
            content = [
                {"type": "text", "text": INTERIOR_ANALYSIS_PROMPT + context}
            ]

            for url in image_urls[:5]:  # Limit to 5 images to control cost
                image_content = self._prepare_image(url)
                if image_content:
                    content.append(image_content)

            if len(content) <= 1:
                return {"wife_factor_score": None, "error": "no_valid_images"}

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a yacht interior analyst. Always respond in valid JSON."},
                    {"role": "user", "content": content},
                ],
                max_tokens=1000,
                temperature=0.3,
            )

            result_text = response.choices[0].message.content
            result = self._parse_json_response(result_text)

            logger.info(
                f"Interior analysis complete: wife_factor={result.get('wife_factor_score', '?')}"
            )
            return result

        except Exception as e:
            logger.error(f"Interior analysis failed: {e}")
            return {"wife_factor_score": None, "error": str(e)}

    def analyze_equipment(self, image_urls: list[str]) -> dict:
        """
        Analyze photos for visible equipment.
        
        Args:
            image_urls: List of image URLs to analyze
            
        Returns:
            Equipment detection results
        """
        if not image_urls:
            return {"error": "no_images"}

        if not self.settings.openai_api_key:
            return {"error": "no_api_key"}

        try:
            content = [
                {"type": "text", "text": EQUIPMENT_ANALYSIS_PROMPT}
            ]

            for url in image_urls[:8]:  # More images for equipment detection
                image_content = self._prepare_image(url)
                if image_content:
                    content.append(image_content)

            if len(content) <= 1:
                return {"error": "no_valid_images"}

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a yacht equipment analyst. Always respond in valid JSON."},
                    {"role": "user", "content": content},
                ],
                max_tokens=800,
                temperature=0.2,
            )

            result_text = response.choices[0].message.content
            result = self._parse_json_response(result_text)

            logger.info("Equipment analysis complete")
            return result

        except Exception as e:
            logger.error(f"Equipment analysis failed: {e}")
            return {"error": str(e)}

    def full_analysis(
        self, listing: YachtListing, interior_urls: list[str], equipment_urls: list[str]
    ) -> YachtListing:
        """
        Run full visual analysis and enrich the listing.
        
        Args:
            listing: The yacht listing to enrich
            interior_urls: Interior photo URLs
            equipment_urls: Equipment/exterior photo URLs
            
        Returns:
            Enriched listing with vision-based scores and data
        """
        # Interior / wife-factor analysis
        if interior_urls:
            interior_result = self.analyze_interior(interior_urls, listing)

            if interior_result.get("wife_factor_score") is not None:
                listing.wife_factor_score = float(interior_result["wife_factor_score"])
                listing.score_breakdown["vision_wife_factor"] = listing.wife_factor_score
                listing.score_breakdown["vision_brightness"] = interior_result.get("brightness_score", 0)
                listing.score_breakdown["vision_modernity"] = interior_result.get("modernity_score", 0)
                listing.score_breakdown["vision_spaciousness"] = interior_result.get("spaciousness_score", 0)
                listing.score_breakdown["vision_recommendation"] = interior_result.get("recommendation", "")

        # Equipment detection
        if equipment_urls:
            equip_result = self.analyze_equipment(equipment_urls)

            if "error" not in equip_result:
                # Update listing with detected equipment
                if equip_result.get("solar_panels_visible"):
                    if equip_result.get("estimated_solar_watts"):
                        listing.solar_watts = listing.solar_watts or equip_result["estimated_solar_watts"]

                if equip_result.get("battery_type_visible") and equip_result["battery_type_visible"] != "not_visible":
                    if not listing.battery_type:
                        listing.battery_type = equip_result["battery_type_visible"]

                if equip_result.get("watermaker_visible"):
                    listing.has_watermaker = True

                if equip_result.get("starlink_visible"):
                    listing.has_starlink = True
                elif equip_result.get("starlink_mount_visible"):
                    listing.starlink_ready = True

                if equip_result.get("generator_visible"):
                    listing.has_generator = True

                if equip_result.get("ac_visible"):
                    listing.has_ac = True

                if equip_result.get("washing_machine_visible"):
                    listing.has_washing_machine = True

                # General condition assessment
                condition = equip_result.get("general_condition", "")
                if condition:
                    listing.score_breakdown["vision_condition"] = condition

        return listing

    def _prepare_image(self, url: str) -> Optional[dict]:
        """
        Prepare an image for the OpenAI API.
        Supports both URLs and local file paths.
        """
        try:
            if url.startswith("http://") or url.startswith("https://"):
                # Verify URL is accessible
                response = self.http_client.head(url, follow_redirects=True)
                if response.status_code == 200:
                    return {
                        "type": "image_url",
                        "image_url": {"url": url, "detail": "high"},
                    }
                else:
                    logger.debug(f"Image URL not accessible: {url} ({response.status_code})")
                    return None

            elif Path(url).exists():
                # Local file - encode as base64
                with open(url, "rb") as f:
                    img_data = base64.b64encode(f.read()).decode("utf-8")

                # Detect MIME type from extension
                ext = Path(url).suffix.lower()
                mime_map = {
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".png": "image/png",
                    ".webp": "image/webp",
                    ".gif": "image/gif",
                }
                mime = mime_map.get(ext, "image/jpeg")

                return {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{img_data}", "detail": "high"},
                }
            else:
                logger.debug(f"Image not found: {url}")
                return None

        except Exception as e:
            logger.debug(f"Error preparing image {url}: {e}")
            return None

    def _parse_json_response(self, text: str) -> dict:
        """Parse JSON from GPT response, handling markdown code blocks."""
        import json

        # Strip markdown code blocks if present
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse vision response as JSON: {e}")
            logger.debug(f"Raw response: {text[:500]}")
            return {"error": "json_parse_error", "raw": text[:200]}

    def estimate_cost(self, num_images: int) -> float:
        """Estimate API cost for analyzing N images."""
        # GPT-4o pricing (approximate):
        # ~$0.005 per image at high detail + text tokens
        cost_per_image = 0.005
        base_cost = 0.01  # Text tokens
        return base_cost + (num_images * cost_per_image)


class BatchVisionAnalyzer:
    """
    Batch processing for vision analysis with cost control.
    Analyzes multiple listings with budget tracking.
    """

    def __init__(self, config: HermesConfig, settings: Settings):
        self.config = config
        self.settings = settings
        self.analyzer = VisionAnalyzer(config, settings)
        self.total_cost = 0.0
        self.max_budget_per_run = 5.0  # Max $5 per batch run

    def analyze_batch(
        self, listings: list[YachtListing], max_per_run: int = 20
    ) -> list[YachtListing]:
        """
        Analyze a batch of listings with cost control.
        Only analyzes listings that have images and haven't been analyzed yet.
        """
        to_analyze = [
            l for l in listings
            if l.images
            and l.wife_factor_score is None
            and "vision_wife_factor" not in l.score_breakdown
        ]

        if not to_analyze:
            logger.info("No listings need vision analysis")
            return listings

        logger.info(f"Vision batch: {len(to_analyze)} listings to analyze (max {max_per_run})")

        analyzed = 0
        for listing in to_analyze[:max_per_run]:
            # Cost check
            est_cost = self.analyzer.estimate_cost(min(len(listing.images), 5))
            if self.total_cost + est_cost > self.max_budget_per_run:
                logger.warning(
                    f"Budget limit reached (${self.total_cost:.2f}/{self.max_budget_per_run}). "
                    f"Stopping batch."
                )
                break

            # Classify images (heuristic: first few are usually exterior, rest interior)
            # In practice you'd use image classification or listing structure
            all_images = listing.images
            interior_urls = all_images[1:6]  # Skip first (usually main exterior shot)
            equipment_urls = all_images[:3] + all_images[-3:]  # First and last few

            listing = self.analyzer.full_analysis(listing, interior_urls, equipment_urls)
            self.total_cost += est_cost
            analyzed += 1

            logger.info(
                f"  Analyzed: {listing.title} -> "
                f"Wife: {listing.wife_factor_score}, "
                f"Cost so far: ${self.total_cost:.2f}"
            )

        logger.info(
            f"Vision batch complete: {analyzed} analyzed, "
            f"total cost: ${self.total_cost:.2f}"
        )
        return listings
