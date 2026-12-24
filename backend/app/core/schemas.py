"""Shared data contracts. No user data is persisted: requests live only in memory."""
from datetime import date
from typing import Literal
from enum import Enum
from pydantic import BaseModel, Field, field_validator, model_validator


class ProjectType(str, Enum):
    residential = "residential"
    commercial = "commercial"
    mixed = "mixed"


BuildingType = Literal["villa", "apartment"]  # residential only; the guides set different numbers for each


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


# Land-use tags of the library, in display order: stable key -> Arabic label (the frontend keeps the same list,
# frontend/src/components/ui.jsx LAND_TYPES). Some have no official guide yet (e.g. heritage of a single site,
# mosques): they stay unused rather than invented.
LAND_TYPES: dict[str, str] = {
    "residential": "سكني",
    "commercial": "تجاري",
    "mixed": "مختلط",
    "offices": "مكاتب",
    "industrial": "صناعي",
    "warehouses": "مستودعات",
    "agricultural": "زراعي",
    "education": "تعليمي",
    "health": "صحي",
    "religious": "ديني (مساجد ومقابر)",
    "government": "حكومي",
    "recreation": "ترفيهي وحدائق",
    "tourism": "سياحي وفندقي",
    "events": "قاعات ومناسبات",
    "fuel": "محطات وقود",
    "vehicles": "خدمات المركبات",
    "utilities": "مرافق وبنية تحتية",
    "heritage": "تراثي",
    "general": "عام (كل الأراضي)",
}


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
    activities: list[str] = Field(default_factory=list, description="keys of data/guides/activities.json; a guide with "
                                  "activities is used only when the project is one of them")
    area: str | None = None  # where a special guide applies, in words (until its GIS zone exists)
    pages: int | None = None
    related_versions: list[str] = Field(default_factory=list, description="other files of the same guide; link only, not supersession")
    # library tags, keys of LAND_TYPES (fixed vocabulary). residential/commercial/mixed/general also drive
    # applies_to for catalogue guides (scripts/collect_catalog.py); the finer ones are for the library only.
    land_types: list[str] = Field(default_factory=list, description="land types / activities the guide concerns")
    shelf: Literal["land", "reference"] = "land"  # reference = official text shown in the library, not used in parcel analysis
    published: str | None = None  # YYYY-MM the official file was published (from its URL), when known

    @field_validator("land_types")
    @classmethod
    def _known_land_types(cls, v: list[str]) -> list[str]:
        unknown = [t for t in v if t not in LAND_TYPES]
        if unknown:
            raise ValueError(f"unknown land_types {unknown}; allowed: {list(LAND_TYPES)}")
        return v


class Requirement(BaseModel):
    metric: str  # key from rules.yaml
    value: float | None = None  # None = text exists but no clear number
    operator: str | None = None  # "<=", ">=", "="; None -> derived from the metric kind
    scope: GuideScope = GuideScope.general
    issuing_authority: str | None = None
    ambiguous: bool = False  # set by extraction when the wording is conditional or unclear
    note: str | None = None
    citation: Citation
    version: str | None = None  # version of the guide the record comes from
    applies_to: list[ProjectType] | None = None  # land uses the record covers (None = all)
    exception: str | None = None  # the guide itself allows going beyond the value in this case: referred, not a violation
    overrides_area: bool = False  # the general guide says the value holds even where the area's rules allow less
    condition: str | None = None  # the record's condition as written in the table (`when` / `value_expr`)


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


class ParcelInfoRequest(BaseModel):
    # GeoJSON Polygon in WGS84 (EPSG:4326). Used for this request only, never stored.
    parcel_geometry: dict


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
    floors: int | None = Field(None, gt=0, le=80)  # the building's floors (some setbacks depend on it)
    building_type: BuildingType | None = None
    activity: str | None = Field(None, max_length=60)
    area_code: str | None = Field(None, max_length=60)  # the special area the user says the parcel is in
    units_count: int | None = Field(None, gt=0, le=2000)
    total_floor_area_m2: float | None = Field(None, gt=0, le=1_000_000)
    activity_area_m2: float | None = Field(None, gt=0, le=1_000_000)


# --- the user's project (what they intend to build) ------------------------------------------
# Kept in memory for one request only. The limits only catch typing mistakes; whether a value is
# allowed on a parcel is for the rule engine and the guides, never for this model.

LIMITS = {"building_height_m": 300, "floors": 80, "setback_m": 50, "area_m2": 1_000_000,
          "units_count": 2000, "parking_spaces": 10_000, "street_width_m": 200, "unit_area_m2": 10_000,
          "ground_floor_level_m": 5}


def _check(value: float | None, label: str, *, high: float, allow_zero: bool = False) -> float | None:
    if value is None:
        return None
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{label} يجب أن يكون {'صفراً أو أكثر' if allow_zero else 'أكبر من صفر'}")
    if value > high:
        raise ValueError(f"{label} لا يمكن أن يزيد على {high:g}؛ تأكد من القيمة")
    return value


class Setbacks(BaseModel):
    front: float = Field(description="الارتداد الأمامي (م)")
    side: float = Field(description="الارتداد الجانبي (م)")
    rear: float = Field(description="الارتداد الخلفي (م)")

    @field_validator("front", "side", "rear")
    @classmethod
    def _sane(cls, v: float, info) -> float:
        label = {"front": "الارتداد الأمامي", "side": "الارتداد الجانبي", "rear": "الارتداد الخلفي"}[info.field_name]
        return _check(v, label, high=LIMITS["setback_m"], allow_zero=True)


class ProjectInput(BaseModel):
    land_use: ProjectType
    building_height_m: float = Field(description="ارتفاع المبنى (م)")
    floors: int = Field(description="عدد الأدوار")
    setbacks_m: Setbacks
    built_footprint_m2: float = Field(description="مساحة الدور الأرضي المبنية (م²)")
    total_floor_area_m2: float | None = Field(None, description="إجمالي مسطحات البناء (م²)؛ افتراضياً الأرضي × الأدوار")
    units_count: int = Field(description="عدد الوحدات")
    parking_spaces: int = Field(description="عدد المواقف")
    # Optional facts some requirements depend on. Left empty, those checks stay «غير مؤكد».
    street_width_m: float | None = Field(None, description="عرض الشارع الأمامي (م)")
    avg_unit_area_m2: float | None = Field(None, description="متوسط مساحة الوحدة السكنية (م²)")
    ground_floor_level_m: float | None = Field(None, description="منسوب الدور الأرضي فوق الرصيف (م)")
    has_courtyard: bool | None = Field(None, description="وجود فناء داخلي")
    building_type: BuildingType | None = Field(None, description="فيلا أو عمارة (للسكني)")
    activity: str | None = Field(None, max_length=60, description="نوع النشاط (لغير السكني)")
    activity_area_m2: float | None = Field(None, description="مساحة النشاط (م²)")
    area_code: str | None = Field(None, max_length=60, description="المنطقة الخاصة التي يذكر المستخدم أن أرضه فيها")

    @field_validator("activity_area_m2")
    @classmethod
    def _activity_area(cls, v: float | None) -> float | None:
        return _check(v, "مساحة النشاط", high=LIMITS["area_m2"])

    @field_validator("street_width_m")
    @classmethod
    def _street(cls, v: float | None) -> float | None:
        return _check(v, "عرض الشارع", high=LIMITS["street_width_m"])

    @field_validator("avg_unit_area_m2")
    @classmethod
    def _unit_area(cls, v: float | None) -> float | None:
        return _check(v, "متوسط مساحة الوحدة", high=LIMITS["unit_area_m2"])

    @field_validator("ground_floor_level_m")
    @classmethod
    def _gf_level(cls, v: float | None) -> float | None:
        return _check(v, "منسوب الدور الأرضي", high=LIMITS["ground_floor_level_m"], allow_zero=True)

    @field_validator("building_height_m")
    @classmethod
    def _height(cls, v: float) -> float:
        return _check(v, "ارتفاع المبنى", high=LIMITS["building_height_m"])

    @field_validator("floors")
    @classmethod
    def _floors(cls, v: int) -> int:
        return _check(v, "عدد الأدوار", high=LIMITS["floors"])

    @field_validator("built_footprint_m2")
    @classmethod
    def _footprint(cls, v: float) -> float:
        return _check(v, "مساحة الدور الأرضي", high=LIMITS["area_m2"])

    @field_validator("total_floor_area_m2")
    @classmethod
    def _total(cls, v: float | None) -> float | None:
        return _check(v, "إجمالي مسطحات البناء", high=LIMITS["area_m2"])

    @field_validator("units_count")
    @classmethod
    def _units(cls, v: int) -> int:
        return _check(v, "عدد الوحدات", high=LIMITS["units_count"])

    @field_validator("parking_spaces")
    @classmethod
    def _parking(cls, v: int) -> int:
        return _check(v, "عدد المواقف", high=LIMITS["parking_spaces"], allow_zero=True)

    @property
    def parking_per_unit(self) -> float:
        return self.parking_spaces / self.units_count

    @model_validator(mode="after")
    def _derive_total(self):
        if self.total_floor_area_m2 is None:
            self.total_floor_area_m2 = self.built_footprint_m2 * self.floors
        elif self.total_floor_area_m2 < self.built_footprint_m2:
            raise ValueError("إجمالي مسطحات البناء لا يمكن أن يكون أقل من مساحة الدور الأرضي")
        return self


class SiteConditions(BaseModel):
    """Facts some requirements depend on. Optional: a requirement whose condition is missing is reported
    as «غير مؤكد», never guessed."""
    street_width_m: float | None = Field(None, gt=0, le=200, description="عرض الشارع الأمامي (م)")
    unit_area_m2: float | None = Field(None, gt=0, le=10_000, description="مساحة الوحدة السكنية (م²)")
    has_courtyard: bool | None = Field(None, description="وجود فناء داخلي")


class CheckRequest(BaseModel):
    # GeoJSON Polygon in WGS84. Used for this request only, never stored.
    parcel_geometry: dict
    project: ProjectInput
    conditions: SiteConditions = Field(default_factory=SiteConditions)


class WhatIfRequest(BaseModel):
    """Two versions of the same project on the same parcel. Used for this request only, never stored."""
    parcel_geometry: dict
    base: ProjectInput
    variant: ProjectInput
    conditions: SiteConditions = Field(default_factory=SiteConditions)
    front_side: Literal["N", "E", "S", "W"] | None = None  # for drawing the scenario building on the map
