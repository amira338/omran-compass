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


def newer_unverified(active: list[Guide]) -> list[dict]:
    """Official newer versions of guides in use that are collected but not yet extracted.
    The verified version stays in use; the newer one is named so the reader knows."""
    by_id = {g.guide_id: g for g in active}
    out = []
    for g in load_registry():
        old = by_id.get(g.supersedes or "")
        if old and g.status != GuideStatus.verified:
            out.append({"guide_id": old.guide_id, "newer_id": g.guide_id, "newer_version": g.version,
                        "message": f"يوجد إصدار أحدث من «{old.short_name or old.name}» هو {g.version} ({g.guide_id})، "
                                   f"مجموع من مصدره الرسمي ولم تُستخرج اشتراطاته بعد. النتائج مبنية على الإصدار {old.version}."})
    return out
