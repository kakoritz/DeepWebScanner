# Release Notes

## v0.1.0 — Initial Scaffold
*2026-07-04*

### Added
- **Project framework** — CLAUDE.md, README, DESIGN, CLAUDE_REVIEW per framework standard
- **CRF300L search config** — first search project: Honda CRF300L used motorcycle buyer with full mod weights and negative flags
- **Core data models** — `RawListing`, `DetectedMod`, `ScoredListing` in `src/models.py`
- **Config loader** — YAML search config load + validation in `src/config.py`
- **Base scraper** — abstract `BaseScraper` class with shared fetch utilities
- **CycleTrader scraper** — Playwright-based scraper for cycletrader.com
- **Craigslist scraper** — httpx-based regional multi-city scraper
- **Text analyzer** — keyword-based mod and flag detection from listing descriptions
- **Image analyzer** — Claude Vision (haiku) batch image analysis for visible mods
- **Scoring engine** — weighted value score + estimated upgrade value calculation
- **HTML report** — Jinja2 ranked report with mod badges and score breakdown
- **JSON export** — structured results.json for downstream use
- **CLI entry point** — `python main.py run <config>` pipeline runner
- **.searchresults/ convention** — gitignored per-project results storage
