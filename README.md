# DeepWebScanner

Config-driven deep research pipeline. Define what you're hunting, point it at the web, get a ranked buy sheet.

**Current version: v0.1.0** — scaffold + CRF300L search config

---

## What It Does

1. **Scrapes** listing sites (CycleTrader, Craigslist, dealer pages) for your search query
2. **Parses** every listing description — detects upgrades, flags red flags
3. **Analyzes** every photo via Claude Vision — identifies visible aftermarket parts the seller forgot to mention
4. **Scores** each listing by your weighted criteria (value of upgrades vs. asking price)
5. **Ranks** results and produces a `report.html` you can browse locally

---

## Quick Start

```bash
# Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Install Playwright browsers
playwright install chromium

# Run a search
python main.py run searches/crf300l/config.yaml

# Open results
open .searchresults/crf300l/report.html
```

---

## Creating a New Search

1. Copy `searches/crf300l/config.yaml` to `searches/<your-topic>/config.yaml`
2. Edit the query, sources, `preferred_mods`, and `negative_flags`
3. `python main.py run searches/<your-topic>/config.yaml`

Results land in `.searchresults/<your-topic>/` — never committed to git.

---

## Results Structure

```
.searchresults/<name>/
├── raw/           # scraped source data per listing
├── analyzed/      # per-listing analysis JSON
├── results.json   # all scored listings
└── report.html    # ranked report — open in browser
```

---

## Config Reference

See `searches/crf300l/config.yaml` for a fully annotated example.

Full schema documented in `CLAUDE.md`.

---

## Supported Sources

| Source | Method | Notes |
|--------|--------|-------|
| CycleTrader | Playwright | Full JS render |
| Craigslist | httpx | Regional multi-city search |
| Facebook Marketplace | — | Requires login — not supported |

---

## Requirements

- Python 3.11+
- Anthropic API key in `.env`: `ANTHROPIC_API_KEY=...`
