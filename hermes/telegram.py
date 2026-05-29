"""Telegram bot integration for Hermes notifications and interactive commands."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from hermes.config import HermesConfig, Settings, load_config
from hermes.models import YachtListing

logger = logging.getLogger(__name__)


# --- Formatting Helpers ---

def format_price(price: Optional[float]) -> str:
    """Format price for Telegram display."""
    if price is None:
        return "N/A"
    return f"€{price:,.0f}"


def format_listing_card(listing: YachtListing, rank: Optional[int] = None) -> str:
    """Format a single listing as a Telegram message card."""
    rank_str = f"#{rank} " if rank else ""
    score_str = f"Score: {listing.overall_score:.0f}/100" if listing.overall_score else ""
    wife_str = f" | Wife: {listing.wife_factor_score:.0f}" if listing.wife_factor_score else ""

    lines = [
        f"{'⚓'} {rank_str}*{_escape_md(listing.title)}*",
        f"💰 {format_price(listing.price_eur)}",
    ]

    if listing.year:
        lines.append(f"📅 {listing.year}")
    if listing.location_city or listing.location_country:
        loc = listing.location_city or listing.location_country
        lines.append(f"📍 {_escape_md(loc)}")
    if score_str:
        lines.append(f"📊 {score_str}{wife_str}")
    if listing.days_on_market > 0:
        lines.append(f"⏱ {listing.days_on_market} days on market")

    # Key features
    features = []
    if listing.solar_watts:
        features.append(f"☀️{listing.solar_watts}W")
    if listing.battery_type == "lithium":
        features.append("🔋Li")
    elif listing.battery_ah:
        features.append(f"🔋{listing.battery_ah}Ah")
    if listing.has_watermaker:
        features.append("💧WM")
    if listing.has_starlink:
        features.append("📡SL")
    if listing.is_owners_version:
        features.append("👑Owner")

    if features:
        lines.append(f"✅ {' | '.join(features)}")

    lines.append(f"\n[View listing]({listing.url})")

    return "\n".join(lines)


def format_bargain_alert(listing: YachtListing) -> str:
    """Format an urgent bargain alert message."""
    lines = [
        "🚨🚨🚨 *BARGAIN ALERT* 🚨🚨🚨",
        "",
        f"*{_escape_md(listing.title)}*",
        f"💰 *{format_price(listing.price_eur)}*",
        "",
    ]

    if listing.year:
        lines.append(f"📅 Year: {listing.year}")
    if listing.location_city or listing.location_country:
        loc = listing.location_city or listing.location_country
        lines.append(f"📍 Location: {_escape_md(loc)}")
    if listing.overall_score:
        lines.append(f"📊 Score: {listing.overall_score:.0f}/100")

    lines.extend([
        "",
        "⚡ *This matches your bargain criteria\\!*",
        "Consider immediate inquiry\\.",
        "",
        f"[View listing →]({listing.url})",
    ])

    return "\n".join(lines)


def format_weekly_digest(
    total: int,
    new_count: int,
    price_drops: int,
    top_listings: list[YachtListing],
    bargains: list[YachtListing],
) -> str:
    """Format the weekly digest message."""
    lines = [
        "📋 *HERMES Weekly Digest*",
        f"_{_escape_md(datetime.now().strftime('%B %d, %Y'))}_",
        "",
        "📊 *Market Overview:*",
        f"  • Total tracked: {total}",
        f"  • New this week: {new_count}",
        f"  • Price drops: {price_drops}",
        "",
    ]

    if bargains:
        lines.append(f"🚨 *Bargain Alerts \\({len(bargains)}\\):*")
        for b in bargains[:3]:
            lines.append(f"  • {_escape_md(b.title)} \\- {format_price(b.price_eur)}")
        lines.append("")

    if top_listings:
        lines.append("🏆 *Top Ranked:*")
        for i, l in enumerate(top_listings[:5], 1):
            score = f"{l.overall_score:.0f}" if l.overall_score else "?"
            lines.append(
                f"  {i}\\. {_escape_md(l.make)} {_escape_md(l.model)} "
                f"\\- {format_price(l.price_eur)} \\(Score: {score}\\)"
            )
        lines.append("")

    lines.append("_Use /shortlist for full details_")

    return "\n".join(lines)


def format_price_drop_alert(listing: YachtListing, old_price: float, new_price: float) -> str:
    """Format a price drop notification."""
    drop_pct = ((old_price - new_price) / old_price) * 100
    drop_amount = old_price - new_price

    lines = [
        "📉 *Price Drop Detected*",
        "",
        f"*{_escape_md(listing.title)}*",
        f"~~{format_price(old_price)}~~ → *{format_price(new_price)}*",
        f"💸 \\-€{drop_amount:,.0f} \\(\\-{drop_pct:.1f}%\\)",
        "",
    ]

    if listing.overall_score:
        lines.append(f"📊 Score: {listing.overall_score:.0f}/100")
    if listing.days_on_market:
        lines.append(f"⏱ On market: {listing.days_on_market} days")

    lines.extend([
        "",
        f"[View listing →]({listing.url})",
    ])

    return "\n".join(lines)


def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    if not text:
        return ""
    special_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in special_chars:
        text = text.replace(char, f"\\{char}")
    return text


# --- Telegram Bot Class ---

class HermesTelegramBot:
    """
    Telegram bot for Hermes yacht monitoring agent.
    
    Features:
    - /start - Welcome message and help
    - /status - Current monitoring status
    - /shortlist - View top-ranked boats
    - /bargains - Check current bargains
    - /scan - Trigger a market scan
    - /weekly - Get weekly digest now
    - /pricedrops - View recent price drops
    - /details <id> - Detailed view of a listing
    - Automatic bargain alerts
    - Weekly digest delivery
    - Price drop notifications
    """

    def __init__(
        self,
        token: str,
        chat_id: str,
        config: Optional[HermesConfig] = None,
        settings: Optional[Settings] = None,
    ):
        self.token = token
        self.chat_id = chat_id
        self.config = config or load_config()
        self.settings = settings or Settings()
        self._app = None

    async def start(self):
        """Start the Telegram bot (polling mode)."""
        from telegram import Update
        from telegram.ext import (
            Application,
            CommandHandler,
            ContextTypes,
        )

        logger.info("Starting Hermes Telegram bot...")

        self._app = Application.builder().token(self.token).build()

        # Register handlers
        self._app.add_handler(CommandHandler("start", self._cmd_start))
        self._app.add_handler(CommandHandler("help", self._cmd_help))
        self._app.add_handler(CommandHandler("status", self._cmd_status))
        self._app.add_handler(CommandHandler("shortlist", self._cmd_shortlist))
        self._app.add_handler(CommandHandler("bargains", self._cmd_bargains))
        self._app.add_handler(CommandHandler("scan", self._cmd_scan))
        self._app.add_handler(CommandHandler("weekly", self._cmd_weekly))
        self._app.add_handler(CommandHandler("pricedrops", self._cmd_pricedrops))
        self._app.add_handler(CommandHandler("details", self._cmd_details))

        # Start polling
        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling()

        logger.info(f"Telegram bot started. Chat ID: {self.chat_id}")

    async def stop(self):
        """Stop the Telegram bot."""
        if self._app:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
            logger.info("Telegram bot stopped")

    # --- Send Methods (for external use by the agent) ---

    async def send_bargain_alert(self, listing: YachtListing):
        """Send an immediate bargain alert to the configured chat."""
        msg = format_bargain_alert(listing)
        await self._send_message(msg)

    async def send_weekly_digest(
        self,
        total: int,
        new_count: int,
        price_drops: int,
        top_listings: list[YachtListing],
        bargains: list[YachtListing],
    ):
        """Send the weekly digest."""
        msg = format_weekly_digest(total, new_count, price_drops, top_listings, bargains)
        await self._send_message(msg)

    async def send_price_drop(self, listing: YachtListing, old_price: float, new_price: float):
        """Send a price drop notification."""
        msg = format_price_drop_alert(listing, old_price, new_price)
        await self._send_message(msg)

    async def send_new_listing(self, listing: YachtListing):
        """Notify about a new interesting listing."""
        msg = "🆕 *New Listing Found*\n\n" + format_listing_card(listing)
        await self._send_message(msg)

    async def _send_message(self, text: str, chat_id: Optional[str] = None):
        """Send a message via Telegram."""
        from telegram import Bot

        target = chat_id or self.chat_id
        bot = Bot(token=self.token)

        try:
            await bot.send_message(
                chat_id=target,
                text=text,
                parse_mode="MarkdownV2",
                disable_web_page_preview=False,
            )
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            # Fallback: try without markdown
            try:
                plain_text = text.replace("\\", "").replace("*", "").replace("_", "").replace("~", "")
                await bot.send_message(chat_id=target, text=plain_text)
            except Exception as e2:
                logger.error(f"Fallback send also failed: {e2}")

    # --- Command Handlers ---

    async def _cmd_start(self, update, context):
        """Handle /start command."""
        welcome = (
            "⚓ *Welcome to HERMES* ⚓\n\n"
            "I'm your yacht market monitoring agent\\.\n"
            "I scan multiple marketplaces to find your perfect family cruiser\\.\n\n"
            "*What I do:*\n"
            "• Monitor YachtWorld, Boat24, Multihulls\\-World\n"
            "• Filter by your hard criteria \\(solar, lithium, watermaker, etc\\.\\)\n"
            "• Score boats on sailing performance, price, and wife\\-factor\n"
            "• Alert you immediately on bargains\n"
            "• Weekly digest with market trends\n\n"
            "Use /help for all commands\\."
        )
        await update.message.reply_text(welcome, parse_mode="MarkdownV2")

    async def _cmd_help(self, update, context):
        """Handle /help command."""
        help_text = (
            "📖 *Available Commands:*\n\n"
            "/status \\- Current monitoring status\n"
            "/shortlist \\- Top 10 ranked boats\n"
            "/bargains \\- Current bargain alerts\n"
            "/scan \\- Trigger a market scan now\n"
            "/weekly \\- Get weekly digest\n"
            "/pricedrops \\- Recent price reductions\n"
            "/details \\<id\\> \\- Full details for a listing\n"
            "/help \\- This message"
        )
        await update.message.reply_text(help_text, parse_mode="MarkdownV2")

    async def _cmd_status(self, update, context):
        """Handle /status command."""
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        total = store.count()
        one_week_ago = datetime.now() - timedelta(days=7)
        new_this_week = len(store.get_new_since(one_week_ago))
        price_drops = len(store.get_price_drops())

        msg = (
            "📊 *Hermes Status*\n\n"
            f"Total tracked: {total}\n"
            f"New this week: {new_this_week}\n"
            f"Price drops: {price_drops}\n"
            f"Last updated: {_escape_md(datetime.now().strftime('%Y-%m-%d %H:%M'))}"
        )
        await update.message.reply_text(msg, parse_mode="MarkdownV2")

    async def _cmd_shortlist(self, update, context):
        """Handle /shortlist command."""
        from hermes.filters import FilterEngine
        from hermes.scoring import ScoringEngine
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        filter_engine = FilterEngine(self.config)
        scoring_engine = ScoringEngine(self.config)

        listings = store.get_all()
        passed, _ = filter_engine.filter_batch(listings, strict=False)
        ranked = scoring_engine.rank_listings(passed)

        if not ranked:
            await update.message.reply_text("No listings tracked yet\\. Run /scan first\\.", parse_mode="MarkdownV2")
            return

        top = ranked[:10]
        lines = ["🏆 *Top 10 Shortlist*\n"]

        for i, listing in enumerate(top, 1):
            lines.append(format_listing_card(listing, rank=i))
            lines.append("")  # Spacer

        # Split into multiple messages if too long
        full_msg = "\n".join(lines)
        if len(full_msg) > 4000:
            # Send in chunks
            for i, listing in enumerate(top, 1):
                card = format_listing_card(listing, rank=i)
                await self._send_message(card, chat_id=str(update.effective_chat.id))
        else:
            await update.message.reply_text(full_msg, parse_mode="MarkdownV2")

    async def _cmd_bargains(self, update, context):
        """Handle /bargains command."""
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        threshold = self.config.alerts.bargain_max_price_eur
        bargain_models = [m.lower() for m in self.config.alerts.bargain_models]

        bargains = []
        for listing in store.get_all():
            if not listing.price_eur:
                continue
            model_str = f"{listing.make} {listing.model}".lower()
            is_target = any(bm in model_str for bm in bargain_models)
            if is_target and listing.price_eur <= threshold:
                bargains.append(listing)

        if not bargains:
            await update.message.reply_text(
                "No bargains detected at the moment\\.\n"
                f"Watching for target models under €{threshold:,.0f}\\.",
                parse_mode="MarkdownV2",
            )
            return

        lines = [f"🚨 *{len(bargains)} Bargain\\(s\\) Found\\!*\n"]
        for b in bargains:
            lines.append(format_listing_card(b))
            lines.append("")

        await update.message.reply_text("\n".join(lines), parse_mode="MarkdownV2")

    async def _cmd_scan(self, update, context):
        """Handle /scan command - trigger immediate market scan."""
        await update.message.reply_text("🔍 Starting market scan\\.\\.\\. This may take a few minutes\\.", parse_mode="MarkdownV2")

        # Run scan in background
        from hermes.enrichment import ListingEnricher
        from hermes.scrapers import Boat24Scraper, MultihullNetScraper, YachtWorldScraper
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        enricher = ListingEnricher(self.config, self.settings)

        scrapers = [
            ("YachtWorld", YachtWorldScraper),
            ("Boat24", Boat24Scraper),
            ("Multihulls", MultihullNetScraper),
        ]

        new_count = 0
        total_found = 0

        for name, scraper_cls in scrapers:
            try:
                with scraper_cls(self.config, self.settings) as scraper:
                    result = scraper.search()
                    total_found += result.total_found
                    for listing in result.listings:
                        listing = enricher.enrich(listing)
                        is_new = store.upsert(listing)
                        if is_new:
                            new_count += 1
            except Exception as e:
                logger.error(f"Scan error ({name}): {e}")

        store.save()

        msg = (
            f"✅ *Scan Complete*\n\n"
            f"Found: {total_found}\n"
            f"New: {new_count}\n"
            f"Total tracked: {store.count()}"
        )
        await update.message.reply_text(msg, parse_mode="MarkdownV2")

    async def _cmd_weekly(self, update, context):
        """Handle /weekly command."""
        from hermes.filters import FilterEngine
        from hermes.scoring import ScoringEngine
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        filter_engine = FilterEngine(self.config)
        scoring_engine = ScoringEngine(self.config)

        all_listings = store.get_all()
        one_week_ago = datetime.now() - timedelta(days=7)
        new_this_week = store.get_new_since(one_week_ago)
        price_drops_list = store.get_price_drops()

        passed, _ = filter_engine.filter_batch(all_listings, strict=False)
        ranked = scoring_engine.rank_listings(passed)

        # Find bargains
        threshold = self.config.alerts.bargain_max_price_eur
        bargain_models = [m.lower() for m in self.config.alerts.bargain_models]
        bargains = [
            l for l in all_listings
            if l.price_eur
            and any(bm in f"{l.make} {l.model}".lower() for bm in bargain_models)
            and l.price_eur <= threshold
        ]

        msg = format_weekly_digest(
            total=len(all_listings),
            new_count=len(new_this_week),
            price_drops=len(price_drops_list),
            top_listings=ranked[:5],
            bargains=bargains,
        )
        await update.message.reply_text(msg, parse_mode="MarkdownV2")

    async def _cmd_pricedrops(self, update, context):
        """Handle /pricedrops command."""
        from hermes.storage import ListingStore

        store = ListingStore(Path(self.settings.data_dir))
        drops = store.get_price_drops()

        if not drops:
            await update.message.reply_text("No price drops detected yet\\.", parse_mode="MarkdownV2")
            return

        lines = [f"📉 *{len(drops)} Price Drop\\(s\\) Detected*\n"]
        for listing in drops[:10]:
            if len(listing.price_history) >= 2:
                old = listing.price_history[-2].price_eur
                new = listing.price_history[-1].price_eur
                lines.append(format_price_drop_alert(listing, old, new))
                lines.append("")

        await update.message.reply_text("\n".join(lines), parse_mode="MarkdownV2")

    async def _cmd_details(self, update, context):
        """Handle /details <id> command."""
        from hermes.storage import ListingStore

        if not context.args:
            await update.message.reply_text("Usage: /details \\<listing\\_id\\>", parse_mode="MarkdownV2")
            return

        listing_id = context.args[0]
        store = ListingStore(Path(self.settings.data_dir))
        listing = store.get_by_id(listing_id)

        if not listing:
            await update.message.reply_text(f"Listing not found: {_escape_md(listing_id)}", parse_mode="MarkdownV2")
            return

        lines = [
            f"⚓ *{_escape_md(listing.title)}*\n",
            f"*ID:* `{_escape_md(listing.id)}`",
            f"*Source:* {_escape_md(listing.source.value)}",
            f"*Price:* {format_price(listing.price_eur)}",
            f"*Year:* {listing.year or '?'}",
            f"*Length:* {listing.length_m or '?'}m",
            f"*Cabins:* {listing.cabins or '?'}",
            f"*Location:* {_escape_md(listing.location_city or listing.location_country or '?')}",
            "",
            "*Equipment:*",
            f"  ☀️ Solar: {listing.solar_watts or '?'}W",
            f"  🔋 Battery: {listing.battery_ah or '?'}Ah {_escape_md(listing.battery_type)}",
            f"  ⚡ Inverter: {listing.inverter_watts or '?'}W",
            f"  💧 Watermaker: {'✅' if listing.has_watermaker else '❌'}",
            f"  📡 Starlink: {'✅' if listing.has_starlink else '❌'}",
            f"  🛟 Liferaft: {'✅' if listing.has_liferaft else '❌'}",
            f"  📻 AIS: {'✅' if listing.has_ais_transceiver else '❌'}",
            "",
            "*Scores:*",
            f"  Overall: {listing.overall_score or '?'}/100",
            f"  Wife Factor: {listing.wife_factor_score or '?'}/100",
            f"  Days on market: {listing.days_on_market}",
            "",
            f"[View listing →]({listing.url})",
        ]

        await update.message.reply_text("\n".join(lines), parse_mode="MarkdownV2")


# --- Sync wrappers for CLI integration ---

def send_bargain_alert_sync(listing: YachtListing, settings: Settings):
    """Synchronous wrapper to send a bargain alert."""
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        logger.warning("Telegram not configured, skipping alert")
        return

    bot = HermesTelegramBot(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )
    asyncio.run(bot.send_bargain_alert(listing))


def send_weekly_digest_sync(
    total: int,
    new_count: int,
    price_drops: int,
    top_listings: list[YachtListing],
    bargains: list[YachtListing],
    settings: Settings,
):
    """Synchronous wrapper to send weekly digest."""
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        logger.warning("Telegram not configured, skipping digest")
        return

    bot = HermesTelegramBot(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )
    asyncio.run(bot.send_weekly_digest(total, new_count, price_drops, top_listings, bargains))


def send_price_drop_sync(listing: YachtListing, old_price: float, new_price: float, settings: Settings):
    """Synchronous wrapper to send price drop alert."""
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        logger.warning("Telegram not configured, skipping price drop")
        return

    bot = HermesTelegramBot(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
    )
    asyncio.run(bot.send_price_drop(listing, old_price, new_price))


def run_telegram_bot(config: Optional[HermesConfig] = None, settings: Optional[Settings] = None):
    """Run the Telegram bot in polling mode (blocking)."""
    settings = settings or Settings()

    if not settings.telegram_bot_token:
        logger.error("HERMES_TELEGRAM_BOT_TOKEN not set")
        return
    if not settings.telegram_chat_id:
        logger.error("HERMES_TELEGRAM_CHAT_ID not set")
        return

    bot = HermesTelegramBot(
        token=settings.telegram_bot_token,
        chat_id=settings.telegram_chat_id,
        config=config,
        settings=settings,
    )

    async def _run():
        await bot.start()
        logger.info("Bot running. Press Ctrl+C to stop.")
        try:
            # Keep running until interrupted
            while True:
                await asyncio.sleep(1)
        except (KeyboardInterrupt, asyncio.CancelledError):
            await bot.stop()

    asyncio.run(_run())
