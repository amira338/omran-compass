"""The register of differences between guides (rules/register.py): the whole library, the agent's own verdicts."""
import json

from fastapi.testclient import TestClient

from app.core.config import settings
from app.ingest.activities import labels
from app.ingest.versioning import guides_in_force, load_registry
from app.main import app
from app.rules.register import BUILDINGS, METRICS, register

REG = register()
USES = json.loads((settings.guides_registry.parent / "area_uses.json").read_text(encoding="utf-8"))


def rows(**want):
    return [r for r in REG["rows"] if all(r[k] == v for k, v in want.items())]


def areas(found):
    return {a["guide_id"] for r in found for a in r["areas"]}


def test_every_guide_with_a_table_is_read():
    tables = {p.stem for p in settings.requirements_dir.glob("*.yaml")}
    assert REG["guides_read"] == len([g for g in guides_in_force() if g.guide_id in tables]) >= 60


def test_every_area_code_in_force_has_its_allowed_uses_with_a_page():
    in_force = {g.guide_id: g for g in guides_in_force() if g.zone_ids and not g.activities and "FENCES" not in g.guide_id}
    assert set(in_force) == set(USES)
    for i, u in USES.items():
        assert u["uses"] and set(u["uses"]) <= set(BUILDINGS) | set(labels())
        assert u["article"] and 1 <= u["page"] <= (in_force[i].pages or 999)


def test_every_row_is_cited_on_both_sides_and_names_an_authority():
    assert REG["rows"] and sum(REG["counts"].values()) == len(REG["rows"])
    for r in REG["rows"]:
        assert r["metric"] in METRICS and r["authority"] and r["uses"] and r["areas"]
        for limits in [r["general"]["limits"], *(a["limits"] for a in r["areas"])]:
            assert limits and all(x["article"] and x["page"] and x["value"] is not None for x in limits)


def test_ground_floor_level_in_the_wadi_is_a_real_conflict_with_both_sides_words_on_precedence():
    found = rows(cls="ref", metric="ground_floor_level_m")
    assert areas(found) == {"RCRC-WH-T4.1-2025", "RCRC-WH-T4.2-2025", "RCRC-WH-T5.1-MAHDIYA", "RCRC-WH-T5.2-2024"}
    for g in areas(found):
        assert "إلغاء أية ضوابط واشتراطات سابقة" in REG["clauses"][g]["text"] and REG["clauses"][g]["page"] == 3
        assert REG["clauses"][g]["date_stated"] is False  # «سابقة» cannot be settled from the code itself
    assert "تفسير بنود هذه الاشتراطات" in REG["clauses"]["MOMAH-RES-2024"]["text"]


def test_a_use_the_area_code_does_not_name_is_not_compared():
    # a villa in the Sports Boulevard towers, or a fuel station there, would look like a conflict
    assert not any("فيلا" in r["uses"] and "SBD-T6-v1.3" in areas([r]) for r in REG["rows"])
    assert not any(r["general"]["guide_id"] == "MOMAH-FUEL-STATIONS" and r["program"] == "المسار الرياضي" for r in REG["rows"])


def test_school_floors_that_hold_whatever_the_area_says_are_referred():
    # ministry: four floors «even if» the area allows less. Wadi Hanifa T4: service activities stop at two
    found = [r for r in rows(cls="warn", metric="floors", program="وادي حنيفة") if "مجمع تعليمي" in r["uses"]]
    assert areas(found) == {"RCRC-WH-T4.1-2025", "RCRC-WH-T4.2-2025"} and "حتى لو كان نظام المنطقة أقل" in found[0]["reason"]
    # a kindergarten: two floors on both sides, so there is no difference to refer
    assert not any("حضانة أو روضة أطفال" in r["uses"] for r in rows(cls="warn"))


def test_every_area_code_states_its_precedence_and_the_endpoint_serves_the_register():
    codes = {g.guide_id: g for g in load_registry()}
    assert all(codes[i].precedence_clause and codes[i].precedence_clause["article"] for i in USES)
    r = TestClient(app).get("/api/conflicts")
    assert r.status_code == 200 and r.json()["counts"] == REG["counts"]
