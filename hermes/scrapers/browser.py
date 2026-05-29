"""Playwright-based browser scraper for sites with anti-bot protection."""

from __future__ import annotations

import logging
import random
import time
from abc import abstractmethod
from typing import Optional

from hermes.config import HermesConfig, Settings
from hermes.models import ListingSource, SearchResult, YachtListing

logger = logging.getLogger(__name__)

# Realistic viewport sizes for randomization
VIEWPORTS = [
    {"width": 1920, "height": 1080},
    {"width": 1440, "height": 900},
    {"width": 1536, "height": 864},
    {"width": 1366, "height": 768},
    {"width": 2560, "height": 1440},
]

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
]


class BrowserScraper:
    """
    Base class for Playwright-based scraping.
    Handles browser lifecycle, stealth, and anti-detection.
    """

    source: ListingSource

    def __init__(self, config: HermesConfig, settings: Settings):
        self.config = config
        self.settings = settings
        self._browser = None
        self._context = None
        self._page = None

    def __enter__(self):
        self._start_browser()
        return self

    def __exit__(self, *args):
        self._stop_browser()

    def _start_browser(self):
        """Launch browser with stealth settings."""
        try:
            from playwright.sync_api import sync_playwright

            self._playwright = sync_playwright().start()

            viewport = random.choice(VIEWPORTS)
            user_agent = random.choice(USER_AGENTS)

            self._browser = self._playwright.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-infobars",
                    "--window-position=0,0",
                    f"--window-size={viewport['width']},{viewport['height']}",
                ],
            )

            self._context = self._browser.new_context(
                viewport=viewport,
                user_agent=user_agent,
                locale="en-US",
                timezone_id="Europe/Berlin",
                geolocation={"latitude": 48.8566, "longitude": 2.3522},
                permissions=["geolocation"],
            )

            # Add stealth scripts to evade detection
            self._context.add_init_script("""
                // Override navigator.webdriver
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                
                // Override chrome runtime
                window.chrome = { runtime: {} };
                
                // Override permissions
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
                );
                
                // Override plugins
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5],
                });
                
                // Override languages
                Object.defineProperty(navigator, 'languages', {
                    get: () => ['en-US', 'en', 'de'],
                });
            """)

            self._page = self._context.new_page()
            logger.info("Browser started with stealth configuration")

        except ImportError:
            logger.error(
                "Playwright not installed. Run: pip install playwright && playwright install chromium"
            )
            raise
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            raise

    def _stop_browser(self):
        """Clean up browser resources."""
        try:
            if self._page:
                self._page.close()
            if self._context:
                self._context.close()
            if self._browser:
                self._browser.close()
            if hasattr(self, "_playwright") and self._playwright:
                self._playwright.stop()
            logger.debug("Browser stopped")
        except Exception as e:
            logger.debug(f"Error stopping browser: {e}")

    def _navigate(self, url: str, wait_for: str = "networkidle", timeout: int = 30000):
        """Navigate to URL with human-like behavior."""
        logger.debug(f"Navigating to: {url}")

        # Random delay before navigation (human-like)
        time.sleep(random.uniform(1.0, 3.0))

        self._page.goto(url, wait_until="domcontentloaded", timeout=timeout)

        # Wait for page to be fully loaded
        try:
            self._page.wait_for_load_state(wait_for, timeout=timeout)
        except Exception:
            logger.debug(f"Timeout waiting for {wait_for}, continuing anyway")

        # Random scroll to appear human
        self._human_scroll()

    def _human_scroll(self):
        """Simulate human scrolling behavior."""
        try:
            scroll_amount = random.randint(200, 600)
            self._page.evaluate(f"window.scrollBy(0, {scroll_amount})")
            time.sleep(random.uniform(0.5, 1.5))
        except Exception:
            pass

    def _wait_random(self, min_sec: float = 1.0, max_sec: float = 3.0):
        """Wait a random time between actions."""
        time.sleep(random.uniform(min_sec, max_sec))

    def _get_page_html(self) -> str:
        """Get the current page HTML content."""
        return self._page.content()

    def _screenshot(self, path: str = "debug_screenshot.png"):
        """Take a screenshot for debugging."""
        try:
            self._page.screenshot(path=path)
            logger.debug(f"Screenshot saved: {path}")
        except Exception as e:
            logger.debug(f"Screenshot failed: {e}")

    def _accept_cookies(self):
        """Try to accept cookie consent banners."""
        cookie_selectors = [
            "button:has-text('Accept')",
            "button:has-text('Accept All')",
            "button:has-text('Accept all')",
            "button:has-text('Agree')",
            "button:has-text('OK')",
            "button:has-text('Akzeptieren')",
            "[id*='accept']",
            "[class*='accept']",
            "[data-testid*='accept']",
        ]

        for selector in cookie_selectors:
            try:
                btn = self._page.locator(selector).first
                if btn.is_visible(timeout=2000):
                    btn.click()
                    self._wait_random(0.5, 1.5)
                    logger.debug("Cookie banner accepted")
                    return
            except Exception:
                continue

    @abstractmethod
    def search(self) -> SearchResult:
        """Execute search and return results."""
        ...

    @abstractmethod
    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse raw listing data into YachtListing model."""
        ...


class BrowserYachtWorldScraper(BrowserScraper):
    """Playwright-based YachtWorld scraper that bypasses Cloudflare protection."""

    source = ListingSource.YACHTWORLD
    BASE_URL = "https://www.yachtworld.com"

    def search(self) -> SearchResult:
        """Search YachtWorld using browser automation."""
        result = SearchResult(source=self.source)

        try:
            url = self._build_search_url()
            logger.info(f"Browser-scraping YachtWorld: {url}")

            self._navigate(url)
            self._accept_cookies()
            self._wait_random(2.0, 4.0)

            # Scroll down to load lazy content
            for _ in range(3):
                self._human_scroll()
                self._wait_random(1.0, 2.0)

            html = self._get_page_html()
            listings = self._extract_from_html(html)

            for raw in listings:
                listing = self.parse_listing(raw)
                if listing:
                    result.listings.append(listing)

            result.total_found = len(result.listings)
            logger.info(f"YachtWorld (browser): found {result.total_found} listings")

        except Exception as e:
            logger.error(f"YachtWorld browser scrape error: {e}")
            result.errors.append(str(e))

        return result

    def _build_search_url(self) -> str:
        """Build YachtWorld search URL."""
        min_ft = int(self.config.min_length_m * 3.28084)
        max_ft = int(self.config.max_length_m * 3.28084)
        return (
            f"{self.BASE_URL}/boats-for-sale"
            f"?type=sail&hullMaterial=fiberglass&hullShape=catamaran"
            f"&condition=used"
            f"&minLength={min_ft}&maxLength={max_ft}&lengthUnit=feet"
            f"&minYear={self.config.hard_criteria.min_build_year}"
            f"&maxPrice={int(self.config.budget.purchase_max_eur)}"
            f"&currency=EUR"
        )

    def _extract_from_html(self, html: str) -> list[dict]:
        """Extract listings from rendered HTML."""
        from bs4 import BeautifulSoup
        import re

        soup = BeautifulSoup(html, "lxml")
        listings = []

        # YachtWorld listing cards
        cards = soup.find_all("a", href=re.compile(r"/yacht/"))
        if not cards:
            cards = soup.find_all("div", class_=re.compile(r"listing|boat-card|search-result"))

        for card in cards:
            try:
                href = card.get("href", "")
                if not href:
                    link = card.find("a", href=True)
                    href = link["href"] if link else ""

                title_el = card.find(re.compile(r"h[2-4]")) or card.find(class_=re.compile(r"title|name"))
                price_el = card.find(class_=re.compile(r"price"))
                location_el = card.find(class_=re.compile(r"location"))

                listing_data = {
                    "url": href if href.startswith("http") else f"{self.BASE_URL}{href}",
                    "title": title_el.get_text(strip=True) if title_el else "",
                    "price": price_el.get_text(strip=True) if price_el else "",
                    "location": location_el.get_text(strip=True) if location_el else "",
                }

                if listing_data["title"] or listing_data["url"]:
                    listings.append(listing_data)
            except Exception as e:
                logger.debug(f"Error extracting YW card: {e}")
                continue

        return listings

    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse listing from browser-extracted data."""
        import re

        title = raw_data.get("title", "")
        url = raw_data.get("url", "")
        if not title and not url:
            return None

        # Parse make/model
        known_makes = [
            "Bali", "Nautitech", "Fountaine Pajot", "Lagoon", "Leopard",
            "Catana", "Outremer", "Privilège", "Seawind",
        ]
        make, model = "", ""
        for m in known_makes:
            if m.lower() in title.lower():
                make = m
                model = title.lower().replace(m.lower(), "").strip()
                break
        if not make:
            parts = title.split(" ", 1)
            make = parts[0] if parts else ""
            model = parts[1] if len(parts) > 1 else ""

        # Parse price
        price = None
        price_str = raw_data.get("price", "")
        if price_str:
            cleaned = re.sub(r"[^\d]", "", price_str)
            if cleaned:
                price = float(cleaned)

        # Check exclusion
        combined = f"{title} {make} {model}".lower()
        for excluded in self.config.excluded_boats:
            if excluded.pattern.lower() in combined:
                return None

        listing_id = f"yw_br_{url.split('/')[-1]}" if url else f"yw_br_{hash(title)}"

        return YachtListing(
            id=listing_id,
            source=self.source,
            url=url,
            title=title,
            make=make,
            model=model,
            price_eur=price,
            price_currency="EUR",
            location_city=raw_data.get("location", ""),
            hull_type="catamaran",
        )


class BrowserBoat24Scraper(BrowserScraper):
    """Playwright-based Boat24 scraper."""

    source = ListingSource.BOAT24
    BASE_URL = "https://www.boat24.com"

    def search(self) -> SearchResult:
        """Search Boat24 using browser automation."""
        result = SearchResult(source=self.source)

        try:
            url = self._build_search_url()
            logger.info(f"Browser-scraping Boat24: {url}")

            self._navigate(url)
            self._accept_cookies()
            self._wait_random(2.0, 4.0)

            for _ in range(3):
                self._human_scroll()
                self._wait_random(1.0, 2.0)

            html = self._get_page_html()
            listings = self._extract_from_html(html)

            for raw in listings:
                listing = self.parse_listing(raw)
                if listing:
                    result.listings.append(listing)

            result.total_found = len(result.listings)
            logger.info(f"Boat24 (browser): found {result.total_found} listings")

        except Exception as e:
            logger.error(f"Boat24 browser scrape error: {e}")
            result.errors.append(str(e))

        return result

    def _build_search_url(self) -> str:
        """Build Boat24 search URL."""
        return (
            f"{self.BASE_URL}/en/sailboats"
            f"?cat=catamaran&cond=used"
            f"&lmin={self.config.min_length_m}&lmax={self.config.max_length_m}"
            f"&ymin={self.config.hard_criteria.min_build_year}"
            f"&pmax={int(self.config.budget.purchase_max_eur)}&cur=EUR"
        )

    def _extract_from_html(self, html: str) -> list[dict]:
        """Extract listings from rendered HTML."""
        from bs4 import BeautifulSoup
        import re

        soup = BeautifulSoup(html, "lxml")
        listings = []

        cards = soup.find_all("article", class_=re.compile(r"boat|listing|result"))
        if not cards:
            cards = soup.find_all("div", class_=re.compile(r"boat-item|search-result|ad-"))

        for card in cards:
            try:
                link = card.find("a", href=True)
                title_el = card.find(re.compile(r"h[2-4]")) or card.find(class_=re.compile(r"title|name"))
                price_el = card.find(class_=re.compile(r"price"))
                location_el = card.find(class_=re.compile(r"location"))

                listing_data = {
                    "url": link["href"] if link else "",
                    "title": title_el.get_text(strip=True) if title_el else "",
                    "price": price_el.get_text(strip=True) if price_el else "",
                    "location": location_el.get_text(strip=True) if location_el else "",
                }

                if listing_data["url"] and not listing_data["url"].startswith("http"):
                    listing_data["url"] = f"{self.BASE_URL}{listing_data['url']}"

                if listing_data["title"] or listing_data["url"]:
                    listings.append(listing_data)
            except Exception as e:
                logger.debug(f"Error extracting B24 card: {e}")
                continue

        return listings

    def parse_listing(self, raw_data: dict) -> Optional[YachtListing]:
        """Parse Boat24 listing."""
        import re

        title = raw_data.get("title", "")
        url = raw_data.get("url", "")
        if not title and not url:
            return None

        known_makes = [
            "Bali", "Nautitech", "Fountaine Pajot", "Lagoon", "Leopard",
            "Catana", "Outremer", "Privilège", "Seawind",
        ]
        make, model = "", ""
        for m in known_makes:
            if m.lower() in title.lower():
                make = m
                model = title.lower().replace(m.lower(), "").strip()
                break
        if not make:
            parts = title.split(" ", 1)
            make = parts[0] if parts else ""
            model = parts[1] if len(parts) > 1 else ""

        # Check exclusion
        combined = f"{title} {make} {model}".lower()
        for excluded in self.config.excluded_boats:
            if excluded.pattern.lower() in combined:
                return None

        price = None
        price_str = raw_data.get("price", "")
        if price_str:
            cleaned = re.sub(r"[^\d]", "", price_str)
            if cleaned:
                price = float(cleaned)

        listing_id = f"b24_br_{url.split('/')[-1]}" if url else f"b24_br_{hash(title)}"

        return YachtListing(
            id=listing_id,
            source=self.source,
            url=url,
            title=title,
            make=make,
            model=model,
            price_eur=price,
            price_currency="EUR",
            location_city=raw_data.get("location", ""),
            hull_type="catamaran",
        )
