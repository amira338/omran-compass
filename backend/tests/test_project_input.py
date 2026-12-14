import pytest
from pydantic import ValidationError

from app.core.schemas import ProjectInput, ProjectType

OK = {"land_use": "residential", "building_height_m": 12, "floors": 3,
      "setbacks_m": {"front": 6, "side": 2, "rear": 2}, "built_footprint_m2": 250,
      "units_count": 4, "parking_spaces": 6}


def make(**kw):
    return ProjectInput(**{**OK, **kw})


def errors(**kw) -> str:
    with pytest.raises(ValidationError) as e:
        make(**kw)
    return " | ".join(err["msg"] for err in e.value.errors())


def test_valid_project_and_default_total_area():
    p = make()
    assert p.land_use is ProjectType.residential
    assert p.total_floor_area_m2 == 750  # footprint x floors


def test_explicit_total_area_is_kept():
    assert make(total_floor_area_m2=800).total_floor_area_m2 == 800


@pytest.mark.parametrize("use", ["residential", "commercial", "mixed"])
def test_all_land_uses(use):
    assert make(land_use=use).land_use.value == use


def test_unknown_land_use_rejected():
    with pytest.raises(ValidationError):
        make(land_use="industrial")


@pytest.mark.parametrize("field, value, text", [
    ("building_height_m", 0, "ارتفاع المبنى يجب أن يكون أكبر من صفر"),
    ("building_height_m", 301, "ارتفاع المبنى لا يمكن أن يزيد على 300"),
    ("floors", 0, "عدد الأدوار يجب أن يكون أكبر من صفر"),
    ("floors", 81, "عدد الأدوار لا يمكن أن يزيد على 80"),
    ("built_footprint_m2", -5, "مساحة الدور الأرضي يجب أن يكون أكبر من صفر"),
    ("units_count", 0, "عدد الوحدات يجب أن يكون أكبر من صفر"),
    ("units_count", 2001, "عدد الوحدات لا يمكن أن يزيد على 2000"),
    ("parking_spaces", -1, "عدد المواقف يجب أن يكون صفراً أو أكثر"),
    ("parking_spaces", 10001, "عدد المواقف لا يمكن أن يزيد على 10000"),
])
def test_out_of_range_values_get_arabic_messages(field, value, text):
    assert text in errors(**{field: value})


def test_setbacks_allow_zero_but_not_negative_or_huge():
    assert make(setbacks_m={"front": 6, "side": 0, "rear": 0}).setbacks_m.side == 0
    assert "الارتداد الجانبي يجب أن يكون صفراً أو أكثر" in errors(setbacks_m={"front": 6, "side": -1, "rear": 2})
    assert "الارتداد الخلفي لا يمكن أن يزيد على 50" in errors(setbacks_m={"front": 6, "side": 2, "rear": 60})


def test_total_area_below_footprint_rejected():
    assert "لا يمكن أن يكون أقل من مساحة الدور الأرضي" in errors(total_floor_area_m2=100)


def test_fractional_floors_rejected():
    with pytest.raises(ValidationError):
        make(floors=2.5)


def test_parking_per_unit_and_zero_parking_allowed():
    assert make().parking_per_unit == 1.5
    assert make(parking_spaces=0).parking_per_unit == 0


def test_units_and_parking_are_required_whole_numbers():
    assert "units_count" in str(pytest.raises(ValidationError, ProjectInput, **{k: v for k, v in OK.items() if k != "units_count"}).value)
    with pytest.raises(ValidationError):
        make(units_count=1.5)
