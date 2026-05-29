"""Reporting and notification system."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from hermes.config import HermesConfig
from hermes.models import ShortlistEntry, YachtListing

logger = logging.getLogger(__name__)
console = Console()


class ReportGenerator:
    """Generate reports for yacht search results."""

    def __init__(self, config: HermesConfig, output_dir: Path = Path("./data/reports")):
        self.config = config
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def weekly_update(self, listings: list[YachtListing], new_since_last: list[YachtListing]):
        """Generate weekly market update."""
        console.print()
        console.print(Panel.fit(
            f"[bold cyan]HERMES Weekly Update[/bold cyan]\n"
            f"[dim]{datetime.now().strftime('%Y-%m-%d %H:%M')}[/dim]",
            border_style="cyan",
        ))

        # Summary stats
        console.print(f"\n[bold]Market Overview:[/bold]")
        console.print(f"  Total tracked listings: {len(listings)}")
        console.print(f"  New this week: {len(new_since_last)}")

        if listings:
            prices = [l.price_eur for l in listings if l.price_eur]
            if prices:
                console.print(f"  Price range: €{min(prices):,.0f} - €{max(prices):,.0f}")
                console.print(f"  Average price: €{sum(prices)/len(prices):,.0f}")

        # New listings table
        if new_since_last:
            console.print(f"\n[bold green]New Listings This Week ({len(new_since_last)}):[/bold green]")
            self._print_listings_table(new_since_last[:10])

        # Top ranked
        scored = [l for l in listings if l.overall_score is not None]
        if scored:
            top = sorted(scored, key=lambda x: x.overall_score or 0, reverse=True)[:5]
            console.print(f"\n[bold yellow]Top 5 Ranked:[/bold yellow]")
            self._print_ranked_table(top)

        # Bargain alerts
        bargains = [
            l for l in listings
            if l.price_eur and l.price_eur <= self.config.budget.bargain_alert_threshold_eur
        ]
        if bargains:
            console.print(f"\n[bold red]BARGAIN ALERTS ({len(bargains)}):[/bold red]")
            self._print_listings_table(bargains)

        # Save to file
        self._save_report("weekly", listings, new_since_last)

    def monthly_summary(self, listings: list[YachtListing]):
        """Generate monthly market trend summary."""
        console.print()
        console.print(Panel.fit(
            f"[bold magenta]HERMES Monthly Summary[/bold magenta]\n"
            f"[dim]{datetime.now().strftime('%B %Y')}[/dim]",
            border_style="magenta",
        ))

        # Market trends
        prices = [l.price_eur for l in listings if l.price_eur]
        if prices:
            console.print(f"\n[bold]Market Trends:[/bold]")
            console.print(f"  Active listings: {len(listings)}")
            console.print(f"  Median price: €{sorted(prices)[len(prices)//2]:,.0f}")
            console.print(f"  Average days on market: {sum(l.days_on_market for l in listings) / max(len(listings), 1):.0f}")

        # By model type
        by_make: dict[str, list[YachtListing]] = {}
        for l in listings:
            key = l.make or "Unknown"
            by_make.setdefault(key, []).append(l)

        if by_make:
            console.print(f"\n[bold]By Manufacturer:[/bold]")
            table = Table(show_header=True)
            table.add_column("Make")
            table.add_column("Count", justify="right")
            table.add_column("Avg Price", justify="right")
            table.add_column("Price Range", justify="right")

            for make, boats in sorted(by_make.items(), key=lambda x: len(x[1]), reverse=True):
                make_prices = [b.price_eur for b in boats if b.price_eur]
                if make_prices:
                    table.add_row(
                        make,
                        str(len(boats)),
                        f"€{sum(make_prices)/len(make_prices):,.0f}",
                        f"€{min(make_prices):,.0f} - €{max(make_prices):,.0f}",
                    )
            console.print(table)

        # Recommendations
        scored = [l for l in listings if l.overall_score and l.overall_score >= 60]
        if scored:
            console.print(f"\n[bold green]Recommended ({len(scored)} boats score >= 60):[/bold green]")
            self._print_ranked_table(sorted(scored, key=lambda x: x.overall_score or 0, reverse=True)[:10])

    def bargain_alert(self, listing: YachtListing):
        """Immediate alert for exceptional bargain."""
        console.print()
        console.print(Panel(
            f"[bold red blink]BARGAIN ALERT[/bold red blink]\n\n"
            f"[bold]{listing.title}[/bold]\n"
            f"Price: [green]€{listing.price_eur:,.0f}[/green]\n"
            f"Year: {listing.year}\n"
            f"Location: {listing.location_city} {listing.location_country}\n"
            f"Score: {listing.overall_score}/100\n\n"
            f"[link={listing.url}]{listing.url}[/link]",
            title="IMMEDIATE ACTION REQUIRED",
            border_style="red",
        ))

    def shortlist(self, entries: list[ShortlistEntry]):
        """Generate the final shortlist report."""
        console.print()
        console.print(Panel.fit(
            f"[bold gold1]HERMES SHORTLIST[/bold gold1]\n"
            f"[dim]Top {len(entries)} boats • Generated {datetime.now().strftime('%Y-%m-%d')}[/dim]",
            border_style="gold1",
        ))

        for entry in entries:
            l = entry.listing
            score_color = "green" if (l.overall_score or 0) >= 70 else "yellow" if (l.overall_score or 0) >= 50 else "red"

            console.print(f"\n[bold]#{entry.rank}. {l.title}[/bold]")
            console.print(f"  Score: [{score_color}]{l.overall_score}/100[/{score_color}] | "
                         f"Price: €{l.price_eur:,.0f} ({entry.price_assessment}) | "
                         f"Year: {l.year} | Location: {l.location_city}")
            console.print(f"  Action: [bold]{entry.recommended_action}[/bold]")

            if entry.pros:
                console.print(f"  [green]Pros:[/green] {', '.join(entry.pros)}")
            if entry.cons:
                console.print(f"  [red]Cons:[/red] {', '.join(entry.cons)}")
            if entry.notes:
                console.print(f"  [dim]Notes: {entry.notes}[/dim]")

            console.print(f"  [link={l.url}]View listing →[/link]")

    def _print_listings_table(self, listings: list[YachtListing]):
        """Print a table of listings."""
        table = Table(show_header=True, header_style="bold")
        table.add_column("Model", min_width=20)
        table.add_column("Year", justify="center")
        table.add_column("Price", justify="right")
        table.add_column("Location")
        table.add_column("Source")

        for l in listings:
            price_str = f"€{l.price_eur:,.0f}" if l.price_eur else "N/A"
            table.add_row(
                f"{l.make} {l.model}",
                str(l.year or "?"),
                price_str,
                l.location_city or l.location_country or "?",
                l.source.value,
            )

        console.print(table)

    def _print_ranked_table(self, listings: list[YachtListing]):
        """Print a ranked table with scores."""
        table = Table(show_header=True, header_style="bold")
        table.add_column("#", justify="center", width=3)
        table.add_column("Model", min_width=20)
        table.add_column("Year", justify="center")
        table.add_column("Price", justify="right")
        table.add_column("Score", justify="center")
        table.add_column("Wife", justify="center")
        table.add_column("Location")

        for i, l in enumerate(listings, 1):
            price_str = f"€{l.price_eur:,.0f}" if l.price_eur else "N/A"
            score = l.overall_score or 0
            wife = l.wife_factor_score or 0
            score_str = f"[green]{score:.0f}[/green]" if score >= 70 else f"[yellow]{score:.0f}[/yellow]" if score >= 50 else f"[red]{score:.0f}[/red]"
            wife_str = f"[green]{wife:.0f}[/green]" if wife >= 70 else f"[yellow]{wife:.0f}[/yellow]" if wife >= 50 else f"[red]{wife:.0f}[/red]"

            table.add_row(
                str(i), f"{l.make} {l.model}", str(l.year or "?"),
                price_str, score_str, wife_str,
                l.location_city or "?",
            )

        console.print(table)

    def _save_report(self, report_type: str, listings: list[YachtListing], extra: Optional[list] = None):
        """Save report data to JSON."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        filepath = self.output_dir / f"{report_type}_{timestamp}.json"

        data = {
            "type": report_type,
            "generated_at": datetime.now().isoformat(),
            "total_listings": len(listings),
            "listings": [l.model_dump(mode="json") for l in listings[:50]],  # Limit size
        }
        if extra:
            data["new_listings"] = [l.model_dump(mode="json") for l in extra[:20]]

        filepath.write_text(json.dumps(data, indent=2, default=str))
        logger.info(f"Report saved: {filepath}")
