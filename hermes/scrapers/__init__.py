"""Yacht marketplace scrapers."""

from hermes.scrapers.base import BaseScraper
from hermes.scrapers.yachtworld import YachtWorldScraper
from hermes.scrapers.boat24 import Boat24Scraper
from hermes.scrapers.multihull import MultihullNetScraper

__all__ = ["BaseScraper", "YachtWorldScraper", "Boat24Scraper", "MultihullNetScraper"]
