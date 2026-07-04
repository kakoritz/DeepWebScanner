from src.config import SearchConfig
from src.models import DetectedMod, RawListing


def analyze(listing: RawListing, config: SearchConfig) -> tuple[list[DetectedMod], list[str]]:
    """Return (detected_mods, triggered_flag_slugs) from listing text."""
    text = f"{listing.title} {listing.description}".lower()
    detected: list[DetectedMod] = []
    flags: list[str] = []

    for slug, mod in config.preferred_mods.items():
        for kw in mod.keywords:
            if kw.lower() in text:
                detected.append(DetectedMod(
                    slug=slug,
                    source="text",
                    confidence=0.9,
                    evidence=kw,
                ))
                break  # one match per mod slug is enough

    for slug, flag in config.negative_flags.items():
        if flag.miles_threshold and listing.miles and listing.miles > flag.miles_threshold:
            flags.append(slug)
            continue
        for kw in flag.keywords:
            if kw.lower() in text:
                flags.append(slug)
                break

    return detected, flags
