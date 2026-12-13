"""Guide registry with version management (version, effective_date, supersedes, issuing_authority)."""
import json
from datetime import date

from app.core.config import settings
from app.core.schemas import Guide, GuideStatus, ProjectType


def load_registry() -> list[Guide]:
    data = json.loads(settings.guides_registry.read_text(encoding="utf-8"))
    return [Guide(**g) for g in data]


def save_registry(guides: list[Guide]) -> None:
    payload = [g.model_dump(mode="json") for g in guides]
    settings.guides_registry.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def active_guides(zone_ids: list[str], project_type: ProjectType, on: date | None = None) -> list[Guide]:
    """Latest approved version per guide lineage, effective on the given date.
    Only verified guides (requirements extracted and checked) take part in the analysis."""
    on = on or date.today()
    guides = [g for g in load_registry() if g.status == GuideStatus.verified
              and g.effective_date is not None and g.effective_date <= on]
    superseded = {g.supersedes for g in guides if g.supersedes}
    return [
        g for g in guides
        if g.guide_id not in superseded
        and project_type in g.applies_to
        and (not g.zone_ids or set(g.zone_ids) & set(zone_ids))
    ]
