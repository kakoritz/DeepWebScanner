import base64
import json
from pathlib import Path

import httpx

from src.config import SearchConfig
from src.models import DetectedMod

# Uses claude-haiku-4-5-20251001 for cost efficiency on bulk image analysis.
# Batches up to 10 images per API call.

_MODEL = "claude-haiku-4-5-20251001"
_BATCH_SIZE = 10


async def analyze_images(
    image_urls: list[str],
    config: SearchConfig,
    api_key: str,
) -> list[DetectedMod]:
    if not image_urls:
        return []

    mod_names = list(config.preferred_mods.keys())
    all_keywords = {slug: mod.keywords for slug, mod in config.preferred_mods.items()}
    detected: list[DetectedMod] = []

    async with httpx.AsyncClient() as client:
        for i in range(0, len(image_urls), _BATCH_SIZE):
            batch = image_urls[i : i + _BATCH_SIZE]
            batch_results = await _analyze_batch(batch, mod_names, all_keywords, api_key, client)
            detected.extend(batch_results)

    # Deduplicate by slug — keep highest confidence
    by_slug: dict[str, DetectedMod] = {}
    for mod in detected:
        if mod.slug not in by_slug or mod.confidence > by_slug[mod.slug].confidence:
            by_slug[mod.slug] = mod

    return list(by_slug.values())


async def _analyze_batch(
    urls: list[str],
    mod_slugs: list[str],
    all_keywords: dict[str, list[str]],
    api_key: str,
    client: httpx.AsyncClient,
) -> list[DetectedMod]:
    keyword_summary = "\n".join(
        f"- {slug}: {', '.join(kws[:5])}" for slug, kws in all_keywords.items()
    )
    system = (
        "You analyze motorcycle listing photos to identify visible aftermarket parts. "
        "Respond only with valid JSON."
    )
    prompt = (
        f"Look at these listing photos. Identify any visible aftermarket or upgraded parts. "
        f"Match against these mod categories and their keywords:\n{keyword_summary}\n\n"
        f"Return a JSON array of objects with fields: "
        f'slug (one of: {", ".join(mod_slugs)}), confidence (0.0-1.0), description (what you see). '
        f"Only include mods you can actually see. Return [] if nothing is visible."
    )

    content: list[dict] = []
    for url in urls:
        try:
            r = await client.get(url, timeout=15)
            if r.status_code == 200 and len(r.content) > 5000:
                b64 = base64.standard_b64encode(r.content).decode()
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
        except Exception:
            continue

    if not content:
        return []

    content.append({"type": "text", "text": prompt})

    resp = await client.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": _MODEL,
            "max_tokens": 1024,
            "system": system,
            "messages": [{"role": "user", "content": content}],
        },
        timeout=60,
    )
    resp.raise_for_status()

    try:
        text = resp.json()["content"][0]["text"]
        items = json.loads(text)
        return [
            DetectedMod(
                slug=item["slug"],
                source="image",
                confidence=float(item.get("confidence", 0.8)),
                evidence=item.get("description", ""),
            )
            for item in items
            if item.get("slug") in mod_slugs
        ]
    except Exception:
        return []
