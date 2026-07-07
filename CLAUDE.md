# DeepWebScanner — Claude Context

Load this before every session. Read DESIGN.md for architecture decisions. Read the relevant search config before touching scraper or scoring logic.

---

## What This Is

**DeepWebScanner v0.1.0** — config-driven deep research pipeline. Scrapes multiple web sources, parses listing descriptions, analyzes photos via Claude Vision, scores listings by weighted user criteria, and produces a ranked HTML/JSON report.

Reusable across any research domain: motorcycles today, tractors tomorrow, real estate, hiring, anything with listings.

---

## Running

```bash
# venv lives on local disk (NAS doesn't support symlinks)
source /home/kakoritz/.venvs/deepwebscanner/bin/activate
python main.py run searches/crf300l/config.yaml
```

## Stack

- **Python 3.11+**
- **playwright** — JS-heavy site scraping (CycleTrader, Autotrader)
- **httpx** — simple HTTP fetches (Craigslist, dealer pages)
- **anthropic** — vision image analysis + description parsing (haiku for bulk, sonnet for judgment)
- **pyyaml** — search project config
- **jinja2** — HTML report generation
- **rich** — CLI output
- **pydantic v2** — data models

---

## Branch Protocol

- All work on `development` — never commit to `main`
- Open PR to `main` only when CI is green
- Release = squash and merge

---

## File Map

| Path | Purpose |
|------|---------|
| `main.py` | CLI entry point: `python main.py run <config>` |
| `src/models.py` | `Listing`, `Mod`, `ScoredListing` dataclasses |
| `src/config.py` | Load + validate YAML search config |
| `src/scrapers/base.py` | `BaseScraper` abstract class |
| `src/scrapers/cycletrader.py` | CycleTrader scraper (Playwright) |
| `src/scrapers/craigslist.py` | Craigslist regional scraper (httpx) |
| `src/analyzers/text.py` | Description parser — keyword mod detection |
| `src/analyzers/image.py` | Claude Vision — identify mods from photos |
| `src/scoring/engine.py` | Weighted scoring engine |
| `src/output/html_report.py` | Jinja2 HTML report |
| `src/output/json_export.py` | JSON results export |
| `searches/<name>/config.yaml` | Per-project search config (committed) |
| `.searchresults/<name>/` | Raw + analyzed results (gitignored, never committed) |
| `templates/report.html.j2` | HTML report template |

---

## .searchresults/ Convention

```
.searchresults/
└── crf300l/
    ├── raw/           # scraped listing HTML/JSON, one file per listing
    ├── analyzed/      # per-listing analysis JSON
    ├── results.json   # all scored listings
    └── report.html    # final ranked report
```

Never committed. Always at repo root. One subdirectory per search project name (matches config `search.name`).

---

## Search Config Schema (searches/<name>/config.yaml)

```yaml
search:
  name: string          # slug — used as .searchresults/ subdir
  description: string
  query: string
  year_range: [int, int]
  price_max: int
  radius_miles: int
  center: string        # "City, ST"

sources: [cycletrader, craigslist]   # facebook requires auth — not supported

preferred_mods:
  <slug>:
    keywords: [list]    # matched case-insensitively in description + image labels
    value: int          # estimated $ value
    weight: int         # 1–10, importance to buyer

negative_flags:
  <slug>:
    keywords: [list]
    penalty: int        # points deducted from score
```

---

## Scoring

`value_score = sum(mod.weight for detected mods) - sum(flag.penalty for triggered flags)`

Displayed alongside `estimated_upgrade_value` (sum of mod.value) and `condition_score` (LLM judgment 0–10).

---

## Model Selection

- `claude-haiku-4-5-20251001` — bulk image analysis, description parsing (cost)
- `claude-sonnet-4-6` — final condition score judgment, ambiguous cases

---

## Key Constants

- `RESULTS_DIR = ".searchresults"` — never change, gitignore targets it
- `CONFIG_DIR = "searches"` — committed search project configs live here
- Image batch size for Vision API: 10 per call max

---

## Five-Doc Rule

Before every PR: README.md, RELEASE_NOTES.md, DESIGN.md, CLAUDE_REVIEW.md, and this file must all be updated.
