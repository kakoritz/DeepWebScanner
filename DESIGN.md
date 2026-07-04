# DeepWebScanner — Design

---

## What It's Trying to Be

A reusable deep research pipeline for any domain where listings exist on the web and value is non-obvious from price alone. The buyer problem it solves: a $5,200 bike with $2,000 of upgrades is a better buy than a $4,800 stock bike, but raw listing sites sort by price and hide that signal.

This is not "give me the top 10 Google results." It's a multi-engine, multi-level drill that surfaces every relevant listing across the web, extracts the hidden signal (upgrade value, condition, red flags), and ranks them by what matters to you.

The tool makes hidden value visible and comparable.

---

## Core Design Principles

1. **Config drives the domain.** All domain knowledge (what to look for, what it's worth, what to penalize) lives in a YAML config. The pipeline is domain-agnostic Python. A new search topic = a new config file, not new code.

2. **Multi-engine discovery, not surface scraping.** The tool queries multiple search engines (Google, DuckDuckGo, Bing, Yandex) plus known source sites. Each engine surfaces different results. Intersection coverage is far better than any single source.

3. **Two-level drilling.** Level 1: search engines return URLs. Level 2: each promising URL is fetched, classified (listing? forum? dealer inventory?), and drilled into. Forum threads get link-extracted. Dealer sites get inventory-crawled. This is how deep results appear.

4. **Parallel agents do the work.** Each URL is an independent unit of work. A semaphore-limited async pool processes N pages simultaneously. For a 100-listing search across 5 engines and 2 depth levels, hundreds of pages are fetched concurrently. This is not sequential.

5. **Text and photos both matter.** Sellers routinely forget to mention expensive mods in descriptions — but they're visible in photos. Vision analysis is not optional; it's where a lot of the value is.

6. **Value score, not cheapest.** Output is sorted by `value_score` (upgrades detected / asking price) by default. Price alone is a trap.

7. **Results are ephemeral, configs are permanent.** `.searchresults/` is gitignored and user-local. `searches/` is committed — the scoring criteria and source config is the IP of the tool, not the scraped data.

8. **Treat fetched content as untrusted.** All scraped HTML, descriptions, and photo labels are data inputs to a structured analysis. They are never executed, evaled, or passed directly to tool calls. See untrusted-content steering policy.

---

## Architecture

```
main.py
  └── Run pipeline for a search config
        │
        ├── Phase 1: Multi-Engine Discovery (src/discovery/)
        │     search_engines.py → queries Google, DDG, Bing, Yandex
        │     Each engine returns List[DiscoveredURL] {url, title, snippet, source}
        │     Known site scrapers (cycletrader, craigslist) also run in parallel
        │     → Deduped URL pool
        │
        ├── Phase 2: URL Classification + Drilling (src/crawler/)
        │     classifier.py  → is this a listing? a forum? a dealer index? unknown?
        │     driller.py     → for each URL type, extract listings or follow links
        │                      Listing page → extract RawListing directly
        │                      Forum/index  → extract child URLs → recurse to max_depth
        │                      Unknown      → extract any item-like content
        │     Runs as async pool, N concurrent workers (configurable)
        │     → List[RawListing]
        │
        ├── Phase 3: Analysis (src/analyzers/)
        │     text.py   → keyword mod + flag detection from description
        │     image.py  → Claude Vision (haiku) batch image analysis
        │     Results merged per listing
        │
        ├── Phase 4: Scoring (src/scoring/engine.py)
        │     Weighted value_score + estimated_upgrade_value + condition_score
        │     → List[ScoredListing]
        │
        └── Phase 5: Output (src/output/)
              json_export.py  → .searchresults/<name>/results.json
              html_report.py  → .searchresults/<name>/report.html (ranked, browsable)
```

---

## Concurrency Model

```
asyncio event loop
  ├── search_engine workers (one per engine, concurrent)
  ├── known_site scrapers (one per source, concurrent)
  └── crawl pool (asyncio.Semaphore, default N=20 concurrent fetches)
        Each crawl worker:
          fetch URL → classify → extract listings or follow links
          If depth < max_depth and page is an index: push child URLs back to pool
```

The semaphore cap prevents rate-limiting bans. Per-domain delay config handles sites that need politeness (Craigslist = 2–4s between requests).

---

## Data Model

```python
@dataclass
class RawListing:
    url: str
    source: str
    title: str
    price: int
    description: str
    image_urls: list[str]
    year: int | None
    miles: int | None
    location: str | None
    metadata: dict

@dataclass
class DetectedMod:
    slug: str           # matches config preferred_mods key
    source: str         # "text" | "image"
    confidence: float   # 0.0–1.0
    evidence: str       # the phrase or image label that triggered it

@dataclass
class ScoredListing:
    listing: RawListing
    detected_mods: list[DetectedMod]
    triggered_flags: list[str]
    estimated_upgrade_value: int
    condition_score: float      # 0–10, LLM judgment
    value_score: float          # primary sort key
```

---

## Scoring Algorithm

```
value_score = (
    sum(mod.weight * mod.confidence for mod in detected_mods)
    - sum(flag.penalty for flag in triggered_flags)
)

estimated_upgrade_value = sum(
    config.preferred_mods[mod.slug].value
    for mod in detected_mods if mod.confidence >= 0.7
)
```

`condition_score` is produced by a single Claude call (haiku) after text+image analysis is complete, given the full listing data. It is 0–10 and separate from `value_score`.

---

## Image Analysis Strategy

- Download images to temp dir (not committed)
- Batch up to 10 images per Claude API call (haiku)
- Prompt: structured request to identify visible aftermarket parts from a known mod list
- Response: JSON array of `{mod_slug, confidence, description}`
- Cost control: skip images that are clearly not showing the bike (thumbnails < 200px)

---

## Why Playwright for CycleTrader

CycleTrader renders listing cards and pagination client-side via React. httpx gets the shell; Playwright gets the content. Craigslist is server-rendered and works with httpx.

---

## Extensibility Pattern

To add a new source:
1. Create `src/scrapers/<source>.py` inheriting `BaseScraper`
2. Implement `search(query, config) -> list[RawListing]`
3. Add slug to `sources:` in any search config

To add a new domain (topic):
1. Copy `searches/crf300l/config.yaml`
2. Rewrite `preferred_mods` and `negative_flags`
3. No code changes required

---

## Known Limitations

- Facebook Marketplace requires login — not supported (Playwright auth session would work but adds credential management complexity)
- Image analysis costs money — haiku keeps it cheap (~$0.002/image) but a 100-listing search with 10 photos each is ~$2
- Craigslist rate-limits aggressively — randomized delays required
- MotoHunt and Autotrader: to be added in v0.2
