"""The activities a non-residential project may be (data/guides/activities.json: key -> Arabic label,
group in the form, and sometimes a kind).

A guide of one activity lists its keys in the registry (`activities`); a table may also depend on the activity
(`when: "activity == 'office'"`). Both use these keys only. `kind` is the broader
activity it counts as in the area codes (a dental clinic is a 'clinic' there): they read `activity_kind`.
"""
import json
import re

import yaml

from app.core.config import settings
from app.core.schemas import GuideStatus


def _all() -> dict[str, dict]:
    return json.loads((settings.guides_registry.parent / "activities.json").read_text(encoding="utf-8"))


def labels() -> dict[str, str]:
    return {k: a["label"] for k, a in _all().items()}


def kind_of(key: str | None) -> str | None:
    return _all().get(key, {}).get("kind", key) if key else None


def named_in(expr: str | None) -> set[str]:
    """The activity keys a condition names."""
    return set(re.findall(r"'([a-z0-9_]+)'", expr)) & set(labels()) if expr and "activity" in expr else set()


def in_use(guides) -> list[dict]:
    """The activities the analysis can tell apart: those with a checked guide of their own, and those a checked
    table depends on."""
    keys: set[str] = set()
    for g in guides:
        if g.status != GuideStatus.verified:
            continue
        keys |= set(g.activities)
        path = settings.requirements_dir / f"{g.guide_id}.yaml"
        if path.exists() and "activity" in (text := path.read_text(encoding="utf-8")):
            for r in yaml.safe_load(text).get("requirements") or []:
                keys |= named_in(r.get("when"))
    return [{"key": k, "label": a["label"], "group": a["group"]} for k, a in _all().items() if k in keys]
