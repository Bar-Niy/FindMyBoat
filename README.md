# HERMES - FindMyBoat Agent

AI-powered yacht market monitoring agent designed to find the perfect family cruiser with remote-work focus.

## Mission

Monitor the catamaran market across multiple platforms to find a 40-50ft sailing catamaran suitable for:
- 1-3 year liveaboard with family (2 adults, 1 toddler, dog)
- Offshore-capable sailing (not just coastal)
- Remote work (reliable power, internet)
- Budget: €100-250k purchase price

## Features

- **Multi-source scraping**: YachtWorld, Boat24, Multihulls-World
- **Browser automation**: Playwright-based scraping to bypass anti-bot protection
- **Hard criteria filtering**: Auto-exclude boats that don't meet requirements
- **Soft scoring**: Weighted scoring on sailing performance, offshore capability, price value
- **Wife Factor scoring**: Interior/design analysis based on aesthetic preferences
- **AI Vision analysis**: GPT-4o powered interior photo scoring and equipment detection
- **Telegram bot**: Real-time bargain alerts, interactive commands, weekly digests
- **Price tracking**: Monitor price changes and days on market
- **Reports**: Weekly updates, monthly market summaries, top-N shortlists
- **Deployment-ready**: systemd services, Docker, docker-compose

## Quick Start

```bash
# Install
pip install -e .

# Configure
cp .env.example .env
# Edit .env with your API keys

# Run a market scan
hermes scan

# Use browser automation (bypasses Cloudflare etc.)
hermes scan --browser

# Filter and score
hermes score

# AI vision analysis of interior photos
hermes vision

# Generate weekly report
hermes weekly --notify

# Get top 10 shortlist
hermes shortlist -n 10

# Start Telegram bot
hermes telegram

# Run continuous monitoring (every 6 hours)
hermes run --interval 6 --browser
```

## Commands

| Command | Description |
|---------|-------------|
| `hermes scan` | Scan all yacht marketplaces |
| `hermes scan --browser` | Scan with Playwright (anti-bot bypass) |
| `hermes scan --source yachtworld` | Scan specific source |
| `hermes score` | Apply filters and scoring |
| `hermes vision` | Run GPT-4o vision analysis on photos |
| `hermes weekly --notify` | Weekly update + Telegram notification |
| `hermes monthly --notify` | Monthly summary + Telegram |
| `hermes bargains` | Check for exceptional bargains |
| `hermes shortlist -n 10` | Top-N shortlist with analysis |
| `hermes status` | Show agent status and config |
| `hermes telegram` | Start interactive Telegram bot |
| `hermes run --interval 6` | Continuous monitoring mode |

## Telegram Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome and introduction |
| `/status` | Current monitoring stats |
| `/shortlist` | View top 10 ranked boats |
| `/bargains` | Check current bargain alerts |
| `/scan` | Trigger immediate market scan |
| `/weekly` | Get weekly digest now |
| `/pricedrops` | View recent price drops |
| `/details <id>` | Full details for a listing |

## Architecture

```
hermes/
├── __init__.py          # Package init
├── cli.py               # CLI entry point & orchestrator
├── config.py            # Configuration models & loading
├── models.py            # Data models (YachtListing, etc.)
├── filters.py           # Hard/soft criteria filtering
├── scoring.py           # Composite scoring algorithm
├── enrichment.py        # Description parsing & data enrichment
├── vision.py            # OpenAI GPT-4o vision analysis
├── telegram.py          # Telegram bot & notifications
├── storage.py           # Persistent listing storage
├── reports.py           # Report generation & display
└── scrapers/
    ├── __init__.py      # Scraper exports
    ├── base.py          # Base scraper interface (httpx)
    ├── browser.py       # Playwright browser scrapers (stealth)
    ├── yachtworld.py    # YachtWorld scraper
    ├── boat24.py        # Boat24 scraper
    └── multihull.py     # Multihulls-World scraper

deploy/
├── install.sh           # Automated Linux installer
├── uninstall.sh         # Uninstaller
├── Dockerfile           # Docker container build
├── docker-compose.yml   # Multi-container deployment
├── hermes-scanner.*     # systemd scan timer (every 6h)
├── hermes-telegram.*    # systemd Telegram bot service
├── hermes-weekly.*      # systemd weekly report timer
└── hermes-monthly.*     # systemd monthly report timer
```

## Scoring System

Each listing receives a score out of 100 based on weighted criteria:

| Criterion | Weight | Description |
|-----------|--------|-------------|
| Sailing Performance | 20% | SA/D ratio, sailing capability |
| Price Value | 20% | Price vs budget (lower = better) |
| Wife Factor | 20% | Interior design & aesthetics (AI vision-enhanced) |
| Offshore Proven | 15% | Documented passages, safety equipment |
| Rig Type | 10% | Preference for sloop/cutter |
| A/C | 5% | Air conditioning available |
| Drivetrain | 5% | Saildrive preferred |
| Washing Machine | 3% | Onboard laundry |
| Generator | 2% | Generator available |

Plus a model preference bonus (up to +10 points) for target boat types.

## AI Vision Analysis

When enabled (requires `HERMES_OPENAI_API_KEY`), the vision module:

1. **Interior scoring**: Analyzes photos for brightness, modernity, spaciousness, natural light, indoor-outdoor flow
2. **Equipment detection**: Identifies solar panels, battery type, watermaker, Starlink dish, safety gear
3. **Cost control**: Budget-limited batch processing (default $5/run max)
4. **Wife-factor override**: Vision score can override text-based wife-factor estimate

## Target Boats (Priority Order)

1. **Bali 4.0 / 4.1 / 4.3** - Modern, bright, Catana DNA
2. **Nautitech 40 / 435 / 46** - Performance + family
3. **Fountaine Pajot Lucia 40 / Astrea 42 / Elba 45** - Good compromise
4. **Leopard 40 / 42 / 45** - Honest sailing, M&M design
5. **Lagoon 42 (2019+)** - If cheap and clean

## Deployment

### Option 1: systemd (bare metal / VPS)
```bash
sudo ./deploy/install.sh
```

### Option 2: Docker Compose
```bash
docker compose -f deploy/docker-compose.yml up -d
```

### Option 3: Single Docker container
```bash
docker build -t hermes -f deploy/Dockerfile .
docker run -d --name hermes --env-file .env -v hermes-data:/opt/hermes/data hermes
```

## Configuration

Edit `config.yaml` to adjust:
- Hard criteria (equipment requirements)
- Soft criteria (scoring weights)
- Wife factor keywords
- Budget parameters
- Alert thresholds
- Target and excluded boat models

Environment variables (`.env`):
- `HERMES_OPENAI_API_KEY` - For AI vision analysis
- `HERMES_TELEGRAM_BOT_TOKEN` - Telegram bot token
- `HERMES_TELEGRAM_CHAT_ID` - Your chat/group ID
- `HERMES_SCRAPE_INTERVAL_HOURS` - Scan frequency

## License

MIT
