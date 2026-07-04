"""
Driller — fetches URLs, classifies them, extracts RawListings or follows child links.

Runs as an async semaphore-limited pool. Each URL is an independent unit of work.
Forum/index pages recurse up to max_depth. Listing pages are extracted immediately.
"""

import asyncio
import re
from urllib.parse import urljoin, urlparse

import httpx
from playwright.async_api import async_playwright

from src.config import SearchConfig
from src.crawler.classifier import classify
from src.models import RawListing

_DEFAULT_CONCURRENCY = 20
_DEFAULT_MAX_DEPTH = 2


async def drill(
    seed_urls: list[str],
    config: SearchConfig,
    concurrency: int = _DEFAULT_CONCURRENCY,
    max_depth: int = _DEFAULT_MAX_DEPTH,
) -> list[RawListing]:
    """
    Drill all seed URLs. Returns all extracted RawListings.
    Follows child links up to max_depth levels.
    """
    sem = asyncio.Semaphore(concurrency)
    visited: set[str] = set()
    results: list[RawListing] = []
    queue: asyncio.Queue[tuple[str, int]] = asyncio.Queue()

    for url in seed_urls:
        await queue.put((url, 0))

    async def worker() -> None:
        while True:
            try:
                url, depth = queue.get_nowait()
            except asyncio.QueueEmpty:
                break

            if url in visited:
                queue.task_done()
                continue
            visited.add(url)

            async with sem:
                kind = classify(url)
                try:
                    if kind == "listing":
                        listing = await _extract_listing(url, config)
                        if listing:
                            results.append(listing)
                    elif kind in ("index", "forum") and depth < max_depth:
                        child_urls = await _extract_links(url)
                        for child in child_urls:
                            if child not in visited:
                                await queue.put((child, depth + 1))
                    else:
                        # unknown — try to extract anything listing-like
                        listing = await _extract_listing(url, config)
                        if listing:
                            results.append(listing)
                except Exception:
                    pass

            queue.task_done()

    # Drain the queue with concurrent workers
    workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
    await queue.join()
    for w in workers:
        w.cancel()

    return results


async def _extract_listing(url: str, config: SearchConfig) -> RawListing | None:
    """Generic listing extractor — tries to pull price, description, images from any page."""
    try:
        async with httpx.AsyncClient(
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
            timeout=20,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            html = resp.text
    except Exception:
        return None

    title = _extract_title(html)
    price = _extract_price(html)
    description = _extract_description(html)
    image_urls = _extract_images(html, url)
    year = _parse_year(title + " " + description)
    miles = _parse_miles(description)
    location = _extract_location(html)

    if not price and not description:
        return None

    return RawListing(
        url=url,
        source=urlparse(url).netloc.replace("www.", ""),
        title=title,
        price=price,
        description=description,
        image_urls=image_urls[:15],
        year=year,
        miles=miles,
        location=location,
    )


async def _extract_links(url: str) -> list[str]:
    """Extract all href links from a page that look like they could be listings."""
    try:
        async with httpx.AsyncClient(
            headers={"User-Agent": "Mozilla/5.0"},
            follow_redirects=True,
            timeout=20,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            html = resp.text
    except Exception:
        return []

    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    links = []
    for m in re.finditer(r'href="([^"]+)"', html):
        href = m.group(1)
        if href.startswith("http"):
            links.append(href)
        elif href.startswith("/"):
            links.append(urljoin(base, href))

    # Filter to plausibly item-like URLs
    return [l for l in links if _looks_like_listing(l)][:50]


def _looks_like_listing(url: str) -> bool:
    parsed = urlparse(url.lower())
    path = parsed.path
    # Has a numeric segment (item ID) or known listing path
    return bool(re.search(r"/\d{5,}|/listing/|/for-sale/|/classified/|/motorcycles/", path))


# --- Generic HTML extractors ---

def _extract_title(html: str) -> str:
    m = re.search(r"<title>([^<]+)</title>", html, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def _extract_price(html: str) -> int:
    m = re.search(r'\$\s*([\d,]+)', html)
    if m:
        return int(m.group(1).replace(",", ""))
    return 0


def _extract_description(html: str) -> str:
    # Try common description containers
    for pattern in [
        r'<[^>]+(?:description|postingbody|listing-desc)[^>]*>(.*?)</(?:div|section|p)>',
        r'<p[^>]*class="[^"]*desc[^"]*"[^>]*>(.*?)</p>',
    ]:
        m = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        if m:
            return re.sub(r"<[^>]+>", " ", m.group(1)).strip()[:2000]
    return ""


def _extract_images(html: str, base_url: str) -> list[str]:
    urls = []
    for m in re.finditer(r'<img[^>]+src="(https?://[^"]+\.(?:jpg|jpeg|png|webp))"', html, re.IGNORECASE):
        urls.append(m.group(1))
    return urls


def _extract_location(html: str) -> str | None:
    m = re.search(r'(?:location|city)["\s:]+([A-Z][a-zA-Z\s,]+(?:AL|GA|NC|SC|TN|VA|KY)[^"<]{0,20})', html)
    return m.group(1).strip() if m else None


def _parse_year(text: str) -> int | None:
    m = re.search(r"\b(20\d{2})\b", text)
    return int(m.group(1)) if m else None


def _parse_miles(text: str) -> int | None:
    m = re.search(r"([\d,]+)\s*(?:miles?|mi\b)", text, re.IGNORECASE)
    return int(m.group(1).replace(",", "")) if m else None
