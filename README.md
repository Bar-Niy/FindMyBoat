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
- **Hard criteria filtering**: Auto-exclude boats that don't meet requirements
- **Soft scoring**: Weighted scoring on sailing performance, offshore capability, price value
- **Wife Factor scoring**: Interior/design analysis based on aesthetic preferences
- **Price tracking**: Monitor price changes and days on market
- **Bargain alerts**: Immediate notification for exceptional deals
- **Reports**: Weekly updates, monthly market summaries, top-N shortlists

## Quick Start

```bash
# Install
pip install -e .

# Configure
cp .env.example .env
# Edit .env with your API keys

# Run a market scan
hermes scan

# Filter and score
hermes score

# Generate weekly report
hermes weekly

# Get top 10 shortlist
hermes shortlist -n 10

# Run continuous monitoring (every 6 hours)
hermes run --interval 6
```

## Commands

| Command | Description |
|---------|-------------|
| `hermes scan` | Scan all yacht marketplaces for new listings |
| `hermes scan --source yachtworld` | Scan specific source |
| `hermes score` | Apply filters and scoring to tracked listings |
| `hermes weekly` | Generate weekly market update |
| `hermes monthly` | Generate monthly market summary |
| `hermes bargains` | Check for exceptional bargains |
| `hermes shortlist -n 10` | Generate top-N shortlist with analysis |
| `hermes status` | Show agent status and stats |
| `hermes run` | Continuous monitoring mode |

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
├── storage.py           # Persistent listing storage
├── reports.py           # Report generation & display
└── scrapers/
    ├── __init__.py      # Scraper exports
    ├── base.py          # Base scraper interface
    ├── yachtworld.py    # YachtWorld scraper
    ├── boat24.py        # Boat24 scraper
    └── multihull.py     # Multihulls-World scraper
```

## Scoring System

Each listing receives a score out of 100 based on weighted criteria:

| Criterion | Weight | Description |
|-----------|--------|-------------|
| Sailing Performance | 20% | SA/D ratio, sailing capability |
| Price Value | 20% | Price vs budget (lower = better) |
| Wife Factor | 20% | Interior design & aesthetics |
| Offshore Proven | 15% | Documented passages, safety equipment |
| Rig Type | 10% | Preference for sloop/cutter |
| A/C | 5% | Air conditioning available |
| Drivetrain | 5% | Saildrive preferred |
| Washing Machine | 3% | Onboard laundry |
| Generator | 2% | Generator available |

Plus a model preference bonus (up to +10 points) for target boat types.

## Target Boats (Priority Order)

1. **Bali 4.0 / 4.1 / 4.3** - Modern, bright, Catana DNA
2. **Nautitech 40 / 435 / 46** - Performance + family
3. **Fountaine Pajot Lucia 40 / Astrea 42 / Elba 45** - Good compromise
4. **Leopard 40 / 42 / 45** - Honest sailing, M&M design
5. **Lagoon 42 (2019+)** - If cheap and clean

## Configuration

Edit `config.yaml` to adjust:
- Hard criteria (equipment requirements)
- Soft criteria (scoring weights)
- Wife factor keywords
- Budget parameters
- Alert thresholds
- Target and excluded boat models

## License

MIT
