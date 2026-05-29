"""Hermes CLI - FindMyBoat agent command-line interface."""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler
from rich.panel import Panel

from hermes.config import HermesConfig, Settings, load_config
from hermes.enrichment import ListingEnricher
from hermes.filters import FilterEngine
from hermes.models import YachtListing
from hermes.reports import ReportGenerator
from hermes.scoring import ScoringEngine
from hermes.storage import ListingStore

console = Console()
logger = logging.getLogger("hermes")


def setup_logging(verbose: bool = False):
    """Configure logging with rich handler."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


def print_banner():
    """Print the Hermes banner."""
    console.print(Panel.fit(
        "[bold cyan]HERMES[/bold cyan] - FindMyBoat Agent\n"
        "[dim]AI-powered yacht market monitoring[/dim]\n"
        "[dim]Family cruiser with remote-work focus[/dim]",
        border_style="cyan",
    ))


class HermesAgent:
    """Main orchestrator for the Hermes boat-finding agent."""

    def __init__(self, config_path: Path | None = None):
        self.config = load_config(config_path)
        self.settings = Settings()
        self.store = ListingStore(Path(self.settings.data_dir))
        self.filter_engine = FilterEngine(self.config)
        self.scoring_engine = ScoringEngine(self.config)
        self.enricher = ListingEnricher(self.config, self.settings)
        self.reporter = ReportGenerator(self.config)

    @property
    def _telegram_enabled(self) -> bool:
        """Check if Telegram is configured."""
        return bool(self.settings.telegram_bot_token and self.settings.telegram_chat_id)

    def scan(self, sources: list[str] | None = None, use_browser: bool = False):
        """Run a full market scan across all sources."""
        console.print("\n[bold]Starting market scan...[/bold]")

        if use_browser:
            return self._scan_browser(sources)

        from hermes.scrapers import Boat24Scraper, MultihullNetScraper, YachtWorldScraper

        all_scrapers = {
            "yachtworld": YachtWorldScraper,
            "boat24": Boat24Scraper,
            "multihull": MultihullNetScraper,
        }

        if sources:
            scrapers = {k: v for k, v in all_scrapers.items() if k in sources}
        else:
            scrapers = all_scrapers

        new_count = 0
        total_found = 0

        for name, scraper_cls in scrapers.items():
            console.print(f"  Scanning [cyan]{name}[/cyan]...")
            try:
                with scraper_cls(self.config, self.settings) as scraper:
                    result = scraper.search()
                    total_found += result.total_found

                    for listing in result.listings:
                        listing = self.enricher.enrich(listing)
                        is_new = self.store.upsert(listing)
                        if is_new:
                            new_count += 1
                            # Notify on Telegram for high-interest new listings
                            self._notify_new_listing(listing)

                    if result.errors:
                        for err in result.errors:
                            console.print(f"    [yellow]Warning: {err}[/yellow]")

            except Exception as e:
                console.print(f"    [red]Error: {e}[/red]")

        self.store.save()
        console.print(
            f"\n[green]Scan complete:[/green] "
            f"{total_found} found, {new_count} new, "
            f"{self.store.count()} total tracked"
        )

    def _scan_browser(self, sources: list[str] | None = None):
        """Scan using Playwright browser automation (bypasses anti-bot)."""
        try:
            from hermes.scrapers.browser import BrowserBoat24Scraper, BrowserYachtWorldScraper
        except ImportError:
            console.print("[red]Playwright not installed. Run: pip install playwright && playwright install chromium[/red]")
            return

        all_scrapers = {
            "yachtworld": BrowserYachtWorldScraper,
            "boat24": BrowserBoat24Scraper,
        }

        if sources:
            scrapers = {k: v for k, v in all_scrapers.items() if k in sources}
        else:
            scrapers = all_scrapers

        new_count = 0
        total_found = 0

        for name, scraper_cls in scrapers.items():
            console.print(f"  Browser-scraping [cyan]{name}[/cyan]...")
            try:
                with scraper_cls(self.config, self.settings) as scraper:
                    result = scraper.search()
                    total_found += result.total_found

                    for listing in result.listings:
                        listing = self.enricher.enrich(listing)
                        is_new = self.store.upsert(listing)
                        if is_new:
                            new_count += 1
                            self._notify_new_listing(listing)

                    if result.errors:
                        for err in result.errors:
                            console.print(f"    [yellow]Warning: {err}[/yellow]")

            except Exception as e:
                console.print(f"    [red]Error: {e}[/red]")

        self.store.save()
        console.print(
            f"\n[green]Browser scan complete:[/green] "
            f"{total_found} found, {new_count} new, "
            f"{self.store.count()} total tracked"
        )

    def filter_and_score(self):
        """Apply filters and scoring to all tracked listings."""
        console.print("\n[bold]Filtering and scoring...[/bold]")

        listings = self.store.get_all()
        passed, failed = self.filter_engine.filter_batch(listings, strict=False)

        console.print(
            f"  Filter: {len(passed)} potential / {len(failed)} excluded"
        )

        ranked = self.scoring_engine.rank_listings(passed)
        self.store.save()

        console.print(f"  Scored {len(ranked)} listings")
        if ranked:
            top = ranked[0]
            price_str = f"€{top.price_eur:,.0f}" if top.price_eur else "N/A"
            console.print(
                f"  Top: [bold]{top.title}[/bold] "
                f"(Score: {top.overall_score}/100, {price_str})"
            )

        return ranked

    def analyze_images(self, top_n: int = 20):
        """Run OpenAI Vision analysis on top listings."""
        console.print("\n[bold]Running vision analysis...[/bold]")

        if not self.settings.openai_api_key:
            console.print("[red]HERMES_OPENAI_API_KEY not set. Skipping vision analysis.[/red]")
            return

        from hermes.vision import BatchVisionAnalyzer

        analyzer = BatchVisionAnalyzer(self.config, self.settings)
        listings = self.store.get_all()

        # Only analyze listings with images
        with_images = [l for l in listings if l.images]
        console.print(f"  Listings with images: {len(with_images)}")

        if not with_images:
            console.print("  [yellow]No listings have images to analyze.[/yellow]")
            return

        analyzer.analyze_batch(with_images, max_per_run=top_n)
        self.store.save()

        console.print(f"  [green]Vision analysis complete. Cost: ${analyzer.total_cost:.2f}[/green]")

    def report_weekly(self, notify: bool = False):
        """Generate weekly update report."""
        one_week_ago = datetime.now() - timedelta(days=7)
        all_listings = self.store.get_all()
        new_listings = self.store.get_new_since(one_week_ago)
        self.reporter.weekly_update(all_listings, new_listings)

        # Send via Telegram
        if notify and self._telegram_enabled:
            from hermes.telegram import send_weekly_digest_sync

            price_drops = self.store.get_price_drops()
            passed, _ = self.filter_engine.filter_batch(all_listings, strict=False)
            ranked = self.scoring_engine.rank_listings(passed)

            threshold = self.config.alerts.bargain_max_price_eur
            bargain_models = [m.lower() for m in self.config.alerts.bargain_models]
            bargains = [
                l for l in all_listings
                if l.price_eur
                and any(bm in f"{l.make} {l.model}".lower() for bm in bargain_models)
                and l.price_eur <= threshold
            ]

            send_weekly_digest_sync(
                total=len(all_listings),
                new_count=len(new_listings),
                price_drops=len(price_drops),
                top_listings=ranked[:5],
                bargains=bargains,
                settings=self.settings,
            )
            console.print("  [green]Weekly digest sent via Telegram[/green]")

    def report_monthly(self, notify: bool = False):
        """Generate monthly summary."""
        all_listings = self.store.get_all()
        self.reporter.monthly_summary(all_listings)

        if notify and self._telegram_enabled:
            # For monthly, reuse weekly digest format with full month data
            from hermes.telegram import send_weekly_digest_sync

            one_month_ago = datetime.now() - timedelta(days=30)
            new_listings = self.store.get_new_since(one_month_ago)
            price_drops = self.store.get_price_drops()
            passed, _ = self.filter_engine.filter_batch(all_listings, strict=False)
            ranked = self.scoring_engine.rank_listings(passed)

            send_weekly_digest_sync(
                total=len(all_listings),
                new_count=len(new_listings),
                price_drops=len(price_drops),
                top_listings=ranked[:5],
                bargains=[],
                settings=self.settings,
            )
            console.print("  [green]Monthly summary sent via Telegram[/green]")

    def check_bargains(self):
        """Check for exceptional bargains requiring immediate notification."""
        threshold = self.config.alerts.bargain_max_price_eur
        bargain_models = [m.lower() for m in self.config.alerts.bargain_models]

        for listing in self.store.get_all():
            if not listing.price_eur:
                continue

            model_str = f"{listing.make} {listing.model}".lower()
            is_target_model = any(bm in model_str for bm in bargain_models)

            if is_target_model and listing.price_eur <= threshold:
                self.reporter.bargain_alert(listing)

                # Send Telegram alert
                if self._telegram_enabled:
                    from hermes.telegram import send_bargain_alert_sync
                    send_bargain_alert_sync(listing, self.settings)

    def shortlist(self, top_n: int = 10):
        """Generate top-N shortlist with analysis."""
        from hermes.models import ShortlistEntry

        ranked = self.filter_and_score()
        entries = []

        for i, listing in enumerate(ranked[:top_n], 1):
            price_assessment = self.scoring_engine.get_price_assessment(listing)
            pros = self._get_pros(listing)
            cons = self._get_cons(listing)

            if listing.overall_score and listing.overall_score >= 75:
                action = "inquire"
            elif listing.overall_score and listing.overall_score >= 60:
                action = "watch"
            else:
                action = "monitor"

            if (
                listing.price_eur
                and listing.price_eur <= self.config.budget.bargain_alert_threshold_eur
            ):
                action = "urgent"

            entries.append(ShortlistEntry(
                listing=listing,
                rank=i,
                pros=pros,
                cons=cons,
                price_assessment=price_assessment,
                recommended_action=action,
            ))

        self.reporter.shortlist(entries)
        return entries

    def _notify_new_listing(self, listing: YachtListing):
        """Send Telegram notification for interesting new listings."""
        if not self._telegram_enabled:
            return

        # Only notify for high-scoring or bargain listings
        if listing.overall_score and listing.overall_score >= 65:
            from hermes.telegram import send_bargain_alert_sync
            send_bargain_alert_sync(listing, self.settings)

    def _get_pros(self, listing: YachtListing) -> list[str]:
        """Generate list of pros for a listing."""
        pros = []
        if listing.solar_watts and listing.solar_watts >= 1500:
            pros.append(f"Excellent solar ({listing.solar_watts}W)")
        if listing.battery_type == "lithium":
            pros.append("Lithium batteries")
        if listing.has_watermaker:
            pros.append("Watermaker installed")
        if listing.has_starlink:
            pros.append("Starlink installed")
        if listing.documented_passages:
            pros.append(f"Offshore proven ({len(listing.documented_passages)} passages)")
        if listing.is_owners_version:
            pros.append("Owner's version (3 cabin)")
        if listing.wife_factor_score and listing.wife_factor_score >= 70:
            pros.append("High wife-factor score")
        if listing.price_eur and listing.price_eur <= self.config.budget.purchase_ideal_eur:
            pros.append("Under ideal budget")

        model = f"{listing.make} {listing.model}".lower()
        if "bali" in model:
            pros.append("Modern design, great indoor-outdoor flow")
        if "nautitech" in model:
            pros.append("Excellent sailing performance")

        return pros[:5]

    def _get_cons(self, listing: YachtListing) -> list[str]:
        """Generate list of cons for a listing."""
        cons = []
        if listing.charter_history:
            cons.append("Charter history")
        if listing.battery_type == "agm":
            cons.append("AGM batteries (upgrade needed)")
        if not listing.has_watermaker:
            cons.append("No watermaker")
        if not listing.has_starlink and not listing.starlink_ready:
            cons.append("Not Starlink-ready")
        if listing.solar_watts and listing.solar_watts < 1000:
            cons.append(f"Low solar ({listing.solar_watts}W)")
        if listing.days_on_market > 180:
            cons.append(f"Long time on market ({listing.days_on_market} days)")
        if listing.wife_factor_score and listing.wife_factor_score < 50:
            cons.append("Low wife-factor score")
        if listing.price_eur and listing.price_eur > self.config.budget.purchase_ideal_eur:
            cons.append("Above ideal budget")
        return cons[:5]

    def status(self):
        """Print current agent status."""
        console.print("\n[bold]Hermes Status:[/bold]")
        console.print(f"  Tracked listings: {self.store.count()}")

        price_drops = self.store.get_price_drops()
        if price_drops:
            console.print(f"  Price drops detected: {len(price_drops)}")

        one_week = datetime.now() - timedelta(days=7)
        new_this_week = self.store.get_new_since(one_week)
        console.print(f"  New this week: {len(new_this_week)}")

        # Show config status
        console.print(f"\n[bold]Configuration:[/bold]")
        console.print(f"  Telegram: {'[green]configured[/green]' if self._telegram_enabled else '[yellow]not configured[/yellow]'}")
        console.print(f"  OpenAI Vision: {'[green]configured[/green]' if self.settings.openai_api_key else '[yellow]not configured[/yellow]'}")

        try:
            import playwright
            console.print(f"  Playwright: [green]installed[/green]")
        except ImportError:
            console.print(f"  Playwright: [yellow]not installed[/yellow] (pip install playwright)")

        console.print(f"  Budget: €{self.config.budget.purchase_min_eur:,.0f} - €{self.config.budget.purchase_max_eur:,.0f}")
        console.print(f"  Bargain threshold: €{self.config.budget.bargain_alert_threshold_eur:,.0f}")


def main():
    """Main CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="hermes",
        description="Hermes - FindMyBoat Agent: AI-powered yacht market monitoring",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    parser.add_argument(
        "-c", "--config", type=Path, default=None, help="Path to config YAML"
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Scan command
    scan_parser = subparsers.add_parser("scan", help="Scan yacht marketplaces")
    scan_parser.add_argument(
        "--source",
        nargs="*",
        choices=["yachtworld", "boat24", "multihull"],
        help="Specific sources to scan",
    )
    scan_parser.add_argument(
        "--browser",
        action="store_true",
        help="Use Playwright browser automation (bypasses anti-bot)",
    )

    # Score command
    subparsers.add_parser("score", help="Filter and score all tracked listings")

    # Vision command
    vision_parser = subparsers.add_parser("vision", help="Run AI vision analysis on listing images")
    vision_parser.add_argument(
        "-n", "--top", type=int, default=20, help="Max listings to analyze"
    )

    # Report commands
    weekly_parser = subparsers.add_parser("weekly", help="Generate weekly market update")
    weekly_parser.add_argument("--notify", action="store_true", help="Send via Telegram")

    monthly_parser = subparsers.add_parser("monthly", help="Generate monthly market summary")
    monthly_parser.add_argument("--notify", action="store_true", help="Send via Telegram")

    subparsers.add_parser("bargains", help="Check for exceptional bargains")

    # Shortlist command
    shortlist_parser = subparsers.add_parser(
        "shortlist", help="Generate top-N shortlist"
    )
    shortlist_parser.add_argument(
        "-n", "--top", type=int, default=10, help="Number of boats in shortlist"
    )

    # Status command
    subparsers.add_parser("status", help="Show agent status")

    # Run command (continuous monitoring)
    run_parser = subparsers.add_parser("run", help="Run continuous monitoring")
    run_parser.add_argument(
        "--interval",
        type=int,
        default=6,
        help="Scan interval in hours (default: 6)",
    )
    run_parser.add_argument(
        "--browser",
        action="store_true",
        help="Use Playwright browser for scraping",
    )

    # Telegram bot command
    subparsers.add_parser("telegram", help="Start Telegram bot (interactive mode)")

    args = parser.parse_args()
    setup_logging(args.verbose)
    print_banner()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    agent = HermesAgent(config_path=args.config)

    if args.command == "scan":
        agent.scan(sources=args.source, use_browser=args.browser)
    elif args.command == "score":
        agent.filter_and_score()
    elif args.command == "vision":
        agent.analyze_images(top_n=args.top)
    elif args.command == "weekly":
        agent.report_weekly(notify=args.notify)
    elif args.command == "monthly":
        agent.report_monthly(notify=args.notify)
    elif args.command == "bargains":
        agent.check_bargains()
    elif args.command == "shortlist":
        agent.shortlist(top_n=args.top)
    elif args.command == "status":
        agent.status()
    elif args.command == "telegram":
        run_telegram_bot(agent)
    elif args.command == "run":
        run_continuous(agent, interval_hours=args.interval, use_browser=args.browser)


def run_telegram_bot(agent: HermesAgent):
    """Start the Telegram bot in interactive mode."""
    from hermes.telegram import run_telegram_bot as _run_bot

    if not agent._telegram_enabled:
        console.print(
            "[red]Telegram not configured.[/red]\n"
            "Set HERMES_TELEGRAM_BOT_TOKEN and HERMES_TELEGRAM_CHAT_ID in .env"
        )
        sys.exit(1)

    console.print("\n[bold]Starting Telegram bot...[/bold]")
    console.print(f"  Chat ID: {agent.settings.telegram_chat_id}")
    console.print("  Press Ctrl+C to stop.\n")

    _run_bot(config=agent.config, settings=agent.settings)


def run_continuous(agent: HermesAgent, interval_hours: int = 6, use_browser: bool = False):
    """Run continuous market monitoring with Telegram notifications."""
    import schedule
    import time

    console.print(
        f"\n[bold]Starting continuous monitoring[/bold] "
        f"(every {interval_hours}h)\n"
        f"  Browser mode: {'enabled' if use_browser else 'disabled'}\n"
        f"  Telegram: {'enabled' if agent._telegram_enabled else 'disabled'}\n"
        f"Press Ctrl+C to stop.\n"
    )

    def scan_job():
        agent.scan(use_browser=use_browser)
        agent.filter_and_score()
        agent.check_bargains()

    # Run immediately
    scan_job()

    # Schedule periodic scans
    schedule.every(interval_hours).hours.do(scan_job)

    # Weekly report on Mondays (with Telegram notification)
    schedule.every().monday.at("09:00").do(lambda: agent.report_weekly(notify=True))

    # Monthly report on 1st
    schedule.every(30).days.do(lambda: agent.report_monthly(notify=True))

    try:
        while True:
            schedule.run_pending()
            time.sleep(60)
    except KeyboardInterrupt:
        console.print("\n[yellow]Monitoring stopped.[/yellow]")


if __name__ == "__main__":
    main()
