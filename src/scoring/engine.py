from src.config import SearchConfig
from src.models import DetectedMod, RawListing, ScoredListing


def score(
    listing: RawListing,
    detected_mods: list[DetectedMod],
    triggered_flags: list[str],
    config: SearchConfig,
    condition_score: float = 7.0,
) -> ScoredListing:
    value_score = 0.0

    for mod in detected_mods:
        mod_config = config.preferred_mods.get(mod.slug)
        if mod_config:
            value_score += mod_config.weight * mod.confidence

    for flag_slug in triggered_flags:
        flag_config = config.negative_flags.get(flag_slug)
        if flag_config:
            value_score -= flag_config.penalty

    estimated_upgrade_value = sum(
        config.preferred_mods[mod.slug].value
        for mod in detected_mods
        if mod.slug in config.preferred_mods and mod.confidence >= 0.7
    )

    return ScoredListing(
        listing=listing,
        detected_mods=detected_mods,
        triggered_flags=triggered_flags,
        estimated_upgrade_value=estimated_upgrade_value,
        condition_score=condition_score,
        value_score=round(value_score, 2),
    )
