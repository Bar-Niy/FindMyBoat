"""Yacht marketplace scrapers."""

from hermes.scrapers.base import BaseScraper
from hermes.scrapers.boat24 import Boat24Scraper
from hermes.scrapers.multihull import MultihullNetScraper
from hermes.scrapers.yachtworld import YachtWorldScraper

__all__ = [
    "BaseScraper",
    "YachtWorldScraper",
    "Boat24Scraper",
    "MultihullNetScraper",
]

# Browser scrapers (optional - require playwright)
try:
    from hermes.scrapers.browser import BrowserBoat24Scraper, BrowserYachtWorldScraper

    __all__.extend(["BrowserYachtWorldScraper", "BrowserBoat24Scraper"])
except ImportError:
    pass
