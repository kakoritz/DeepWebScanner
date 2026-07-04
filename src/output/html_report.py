from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from src.models import ScoredListing

_TEMPLATE = "report.html.j2"


def render(listings: list[ScoredListing], config_name: str, out_dir: Path, template_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    ranked = sorted(listings, key=lambda x: x.value_score, reverse=True)

    env = Environment(loader=FileSystemLoader(str(template_dir)), autoescape=True)
    tmpl = env.get_template(_TEMPLATE)
    html = tmpl.render(listings=ranked, config_name=config_name)

    path = out_dir / "report.html"
    path.write_text(html)
    return path
