"""Shared data contracts. No user data is persisted: requests live only in memory."""
from datetime import date
from enum import Enum
from pydantic import BaseModel, Field


class ProjectType(str, Enum):
    residential = "residential"
    commercial = "commercial"
    mixed = "mixed"


class GuideScope(str, Enum):
    general = "general"   # city-wide / national guide
    special = "special"   # area-specific code (e.g. Wadi Hanifa)


class Verdict(str, Enum):
    consistent = "متكامل"
    conflicting = "متعارض"
    needs_interpretation = "يحتاج تفسير من الجهة المختصة"


class Citation(BaseModel):
    guide_id: str
    guide_name: str
    article: str
    page: int


class Guide(BaseModel):
    guide_id: str
    name: str
    version: str
    effective_date: date
    supersedes: str | None = None
    issuing_authority: str
    scope: GuideScope = GuideScope.general
    applies_to: list[ProjectType]
    zone_ids: list[str] = Field(default_factory=list, description="GIS zones the guide covers; empty = city-wide")
    file: str | None = None


class Requirement(BaseModel):
    metric: str  # key from rules.yaml
    value: float | None = None  # None = text exists but no clear number
    operator: str | None = None  # "<=", ">=", "="; None -> derived from the metric kind
    scope: GuideScope = GuideScope.general
    issuing_authority: str | None = None
    ambiguous: bool = False  # set by extraction when the wording is conditional or unclear
    note: str | None = None
    citation: Citation


class Finding(BaseModel):
    metric: str
    label: str
    verdict: Verdict
    governing_value: float | None = None  # value that applies (advisory), when one can be determined
    governing_citation: Citation | None = None
    allowed_min: float | None = None
    allowed_max: float | None = None
    requirements: list[Requirement]
    reason: str  # audit-trail explanation


class AnalyzeRequest(BaseModel):
    parcel_id: str | None = None
    lon: float | None = None
    lat: float | None = None
    project_type: ProjectType
