"""Shared data contracts. No user data is persisted: requests live only in memory."""
from datetime import date
from typing import Literal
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
    short_name: str | None = None
    article: str  # article / clause number, or section heading when the guide has no numbering
    page: int  # PDF page index (1-based)
    printed_page: int | None = None  # page number printed on the page, when it differs


class GuideStatus(str, Enum):
    verified = "verified"    # requirements extracted and checked page by page; used in analysis
    collected = "collected"  # official file downloaded and registered; not yet extracted, not used in analysis
    unavailable = "unavailable"  # listed, but the official file could not be fetched


class Guide(BaseModel):
    guide_id: str
    name: str
    short_name: str | None = None
    version: str
    effective_date: date | None = None  # None = not yet confirmed from the document itself
    supersedes: str | None = None
    issuing_authority: str
    scope: GuideScope = GuideScope.general
    applies_to: list[ProjectType]
    zone_ids: list[str] = Field(default_factory=list, description="GIS zones the guide covers; empty = city-wide")
    file: str | None = None
    source_url: str | None = None
    notes: str | None = None
    precedence_clause: dict | None = None  # the guide's own statement on precedence {text, article, page}; shown, never applied
    status: GuideStatus = GuideStatus.verified
    area: str | None = None  # where a special guide applies, in words (until its GIS zone exists)
    pages: int | None = None
    related_versions: list[str] = Field(default_factory=list, description="other files of the same guide; link only, not supersession")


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
    # A parcel the user drew on the map: GeoJSON Polygon in WGS84. Used for this request only, never stored.
    parcel_geometry: dict | None = None
    front_side: Literal["N", "E", "S", "W"] | None = None  # side of the parcel that faces the street
    project_type: ProjectType
    # Optional project inputs used by conditional requirements. Kept in memory only.
    street_width_m: float | None = None  # overrides the parcel layer value
    unit_area_m2: float | None = None
    has_courtyard: bool | None = None
