import json
from dataclasses import asdict
from pathlib import Path

from src.models import ScoredListing


def export(listings: list[ScoredListing], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "results.json"
    data = [_serialize(s) for s in sorted(listings, key=lambda x: x.value_score, reverse=True)]
    path.write_text(json.dumps(data, indent=2))
    return path


def _serialize(s: ScoredListing) -> dict:
    return {
        "rank": None,  # filled in by caller
        "url": s.listing.url,
        "source": s.listing.source,
        "title": s.listing.title,
        "price": s.listing.price,
        "year": s.listing.year,
        "miles": s.listing.miles,
        "location": s.listing.location,
        "value_score": s.value_score,
        "condition_score": s.condition_score,
        "estimated_upgrade_value": s.estimated_upgrade_value,
        "mods": [
            {"slug": m.slug, "source": m.source, "confidence": m.confidence, "evidence": m.evidence}
            for m in s.detected_mods
        ],
        "flags": s.triggered_flags,
    }
