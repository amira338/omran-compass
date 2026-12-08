"""Shared data contracts. No user data is persisted: requests live only in memory."""
from datetime import date
from enum import Enum
from pydantic import BaseModel, Field


class ProjectType(str, Enum):
    residential = "residential"
    commercial = "commercial"
    mixed = "mixed"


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
    applies_to: list[ProjectType]
    zone_ids: list[str] = Field(default_factory=list, description="GIS zones the guide covers")
    file: str | None = None


class Requirement(BaseModel):
    metric: str  # floors | height_m | coverage_ratio | setback_front_m | setback_side_m | setback_rear_m | parking_per_unit
    value: float
    operator: str = "<="  # <=, >=, =
    citation: Citation


class Finding(BaseModel):
    metric: str
    verdict: Verdict
    requirements: list[Requirement]
    reason: str  # audit-trail explanation


class AnalyzeRequest(BaseModel):
    parcel_id: str | None = None
    lon: float | None = None
    lat: float | None = None
    project_type: ProjectType
