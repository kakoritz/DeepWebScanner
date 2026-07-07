"""
DeepWebScanner — CLI entry point

Usage:
    python main.py run searches/crf300l/config.yaml
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from src import config as cfg
from src.analyzers import image as img_analyzer
from src.analyzers import text as txt_analyzer
from src.crawler.driller import drill
from src.discovery.search_engines import discover
from src.models import DetectedMod, RawListing
from src.output import html_report, json_export
from src.scoring import engine
from src.scrapers.craigslist import CraigslistScraper
from src.scrapers.cycletrader import CycleTraderScraper
from src.scrapers.facebook import FacebookScraper
from src.scrapers.motohunt import MotoHuntScraper

console = Console()

RESULTS_DIR = Path(".searchresults")
TEMPLATES_DIR = Path("templates")

SCRAPER_MAP = {
    "motohunt": MotoHuntScraper,
    "cycletrader": CycleTraderScraper,
    "craigslist": CraigslistScraper,
    "facebook": FacebookScraper,
}


async def run(config_path: str) -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        console.print("[red]ANTHROPIC_API_KEY not set — image analysis disabled[/red]")

    search_config = cfg.load(config_path)
    run_ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = RESULTS_DIR / search_config.name / run_ts
    out_dir.mkdir(parents=True, exist_ok=True)

    console.print(f"[bold]DeepWebScanner[/bold] — {search_config.description}")

    all_listings: list[RawListing] = []

    # ── Phase 1: Known-site scrapers + search engine discovery ────────────────
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:

        # Known site scrapers run in parallel
        scraper_tasks = []
        for source in search_config.sources:
            cls = SCRAPER_MAP.get(source)
            if cls:
                scraper_tasks.append(cls(search_config).search())

        # Search engine discovery runs in parallel with scrapers
        if search_config.search_engines:
            scraper_tasks.append(discover(search_config, search_config.search_engines))

        task_id = p.add_task(
            f"Phase 1: scraping {len(search_config.sources)} sources + "
            f"{len(search_config.search_engines)} engines...",
            total=None,
        )
        phase1_results = await asyncio.gather(*scraper_tasks, return_exceptions=True)
        p.update(task_id, description="Phase 1 complete")

    discovered_urls: list[str] = []
    for r in phase1_results:
        if isinstance(r, list):
            for item in r:
                if isinstance(item, RawListing):
                    all_listings.append(item)
                else:
                    # DiscoveredURL from search engines
                    discovered_urls.append(item.url)

    console.print(
        f"Phase 1: [green]{len(all_listings)} direct listings[/green], "
        f"[cyan]{len(discovered_urls)} URLs to drill[/cyan]"
    )

    # ── Phase 2: Deep drill discovered URLs ───────────────────────────────────
    if discovered_urls:
        with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
            task_id = p.add_task(
                f"Phase 2: drilling {len(discovered_urls)} URLs "
                f"({search_config.crawl.concurrency} concurrent, depth {search_config.crawl.max_depth})...",
                total=None,
            )
            drilled = await drill(
                discovered_urls,
                search_config,
                concurrency=search_config.crawl.concurrency,
                max_depth=search_config.crawl.max_depth,
            )
            p.update(task_id, description=f"Phase 2 complete — {len(drilled)} additional listings")

        all_listings.extend(drilled)

    # Deduplicate by URL
    seen_urls: set[str] = set()
    deduped: list[RawListing] = []
    for listing in all_listings:
        if listing.url not in seen_urls:
            seen_urls.add(listing.url)
            deduped.append(listing)
    all_listings = deduped

    console.print(f"\n[green]{len(all_listings)} total listings (deduped)[/green]")

    # ── Phase 3 + 4: Analyze and score ────────────────────────────────────────
    scored = []
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console) as p:
        task_id = p.add_task("Phase 3/4: analyzing and scoring...", total=len(all_listings))
        for listing in all_listings:
            text_mods, text_flags = txt_analyzer.analyze(listing, search_config)

            image_mods: list[DetectedMod] = []
            if api_key and listing.image_urls:
                image_mods = await img_analyzer.analyze_images(listing.image_urls, search_config, api_key)

            merged: dict[str, DetectedMod] = {}
            for mod in text_mods + image_mods:
                if mod.slug not in merged or mod.confidence > merged[mod.slug].confidence:
                    merged[mod.slug] = mod

            scored_listing = engine.score(listing, list(merged.values()), text_flags, search_config)
            scored.append(scored_listing)
            p.advance(task_id)

    # ── Phase 5: Output ────────────────────────────────────────────────────────
    ranked = sorted(scored, key=lambda x: x.value_score, reverse=True)
    json_path = json_export.export(ranked, out_dir)
    html_path = html_report.render(ranked, search_config.name, out_dir, TEMPLATES_DIR)

    console.print(f"\n[bold green]Done.[/bold green]")
    console.print(f"Results: {json_path}")
    console.print(f"Report:  {html_path}")
    _print_summary(ranked[:10])


def _print_summary(listings) -> None:
    table = Table(title="Top 10 by Value Score", show_lines=True)
    table.add_column("Rank", style="bold")
    table.add_column("Title", max_width=35)
    table.add_column("Price", justify="right")
    table.add_column("Upgrades $", justify="right")
    table.add_column("Score", justify="right")
    table.add_column("Location")

    for i, s in enumerate(listings, 1):
        table.add_row(
            str(i),
            s.listing.title[:35],
            f"${s.listing.price:,}",
            f"${s.estimated_upgrade_value:,}",
            f"{s.value_score:.1f}",
            s.listing.location or "—",
        )

    console.print(table)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "run":
        console.print("Usage: python main.py run <config_path>")
        sys.exit(1)

    asyncio.run(run(sys.argv[2]))
