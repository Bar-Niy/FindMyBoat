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

    def scan(self, sources: list[str] | None = None):
        """Run a full market scan across all sources."""
        from hermes.scrapers import Boat24Scraper, MultihullNetScraper, YachtWorldScraper

        console.print("\n[bold]Starting market scan...[/bold]")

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
                        # Enrich from description
                        listing = self.enricher.enrich(listing)
                        # Store (tracks new vs existing)
                        is_new = self.store.upsert(listing)
                        if is_new:
                            new_count += 1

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

    def filter_and_score(self):
        """Apply filters and scoring to all tracked listings."""
        console.print("\n[bold]Filtering and scoring...[/bold]")

        listings = self.store.get_all()
        passed, failed = self.filter_engine.filter_batch(listings, strict=False)

        console.print(
            f"  Filter: {len(passed)} potential / {len(failed)} excluded"
        )

        # Score passed listings
        ranked = self.scoring_engine.rank_listings(passed)
        self.store.save()

        console.print(f"  Scored {len(ranked)} listings")
        if ranked:
            top = ranked[0]
            console.print(
                f"  Top: [bold]{top.title}[/bold] "
                f"(Score: {top.overall_score}/100, €{top.price_eur:,.0f})"
            )

        return ranked

    def report_weekly(self):
        """Generate weekly update report."""
        one_week_ago = datetime.now() - timedelta(days=7)
        all_listings = self.store.get_all()
        new_listings = self.store.get_new_since(one_week_ago)
        self.reporter.weekly_update(all_listings, new_listings)

    def report_monthly(self):
        """Generate monthly summary."""
        all_listings = self.store.get_all()
        self.reporter.monthly_summary(all_listings)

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

    def shortlist(self, top_n: int = 10):
        """Generate top-N shortlist with analysis."""
        from hermes.models import ShortlistEntry

        ranked = self.filter_and_score()
        entries = []

        for i, listing in enumerate(ranked[:top_n], 1):
            price_assessment = self.scoring_engine.get_price_assessment(listing)

            # Determine pros/cons
            pros = self._get_pros(listing)
            cons = self._get_cons(listing)

            # Recommended action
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

        # Model-specific pros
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

    # Score command
    subparsers.add_parser("score", help="Filter and score all tracked listings")

    # Report commands
    subparsers.add_parser("weekly", help="Generate weekly market update")
    subparsers.add_parser("monthly", help="Generate monthly market summary")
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

    args = parser.parse_args()
    setup_logging(args.verbose)
    print_banner()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    agent = HermesAgent(config_path=args.config)

    if args.command == "scan":
        agent.scan(sources=args.source)
    elif args.command == "score":
        agent.filter_and_score()
    elif args.command == "weekly":
        agent.report_weekly()
    elif args.command == "monthly":
        agent.report_monthly()
    elif args.command == "bargains":
        agent.check_bargains()
    elif args.command == "shortlist":
        agent.shortlist(top_n=args.top)
    elif args.command == "status":
        agent.status()
    elif args.command == "run":
        run_continuous(agent, interval_hours=args.interval)


def run_continuous(agent: HermesAgent, interval_hours: int = 6):
    """Run continuous market monitoring."""
    import schedule
    import time

    console.print(
        f"\n[bold]Starting continuous monitoring[/bold] "
        f"(every {interval_hours}h)\n"
        f"Press Ctrl+C to stop.\n"
    )

    def scan_job():
        agent.scan()
        agent.filter_and_score()
        agent.check_bargains()

    # Run immediately
    scan_job()

    # Schedule periodic scans
    schedule.every(interval_hours).hours.do(scan_job)

    # Weekly report on Mondays
    schedule.every().monday.at("09:00").do(agent.report_weekly)

    # Monthly report on 1st
    schedule.every(30).days.do(agent.report_monthly)

    try:
        while True:
            schedule.run_pending()
            time.sleep(60)
    except KeyboardInterrupt:
        console.print("\n[yellow]Monitoring stopped.[/yellow]")


if __name__ == "__main__":
    main()
