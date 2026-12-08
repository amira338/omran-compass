from app.core.schemas import Citation, GuideScope, Requirement, Verdict
from app.rules.engine import classify


def req(metric, value, guide="G1", op=None, scope=GuideScope.general, ambiguous=False):
    return Requirement(metric=metric, value=value, operator=op, scope=scope, ambiguous=ambiguous,
                       citation=Citation(guide_id=guide, guide_name=guide, article="5", page=3))


def one(*reqs):
    [f] = classify(list(reqs))
    return f


def test_same_value_is_consistent():
    f = one(req("floors", 4), req("floors", 4, "G2"))
    assert f.verdict == Verdict.consistent and f.governing_value == 4


def test_stricter_max_applies():
    f = one(req("height_m", 16), req("height_m", 12, "G2"))
    assert f.verdict == Verdict.consistent
    assert f.governing_value == 12 and f.governing_citation.guide_id == "G2"


def test_stricter_min_applies_for_setbacks():
    f = one(req("setback_front_m", 2), req("setback_front_m", 5, "G2"))
    assert f.verdict == Verdict.consistent and f.governing_value == 5


def test_special_stricter_than_general_is_consistent():
    f = one(req("floors", 4), req("floors", 2, "WADI", scope=GuideScope.special))
    assert f.verdict == Verdict.consistent and f.governing_value == 2


def test_special_more_permissive_needs_interpretation():
    f = one(req("floors", 4), req("floors", 6, "WADI", scope=GuideScope.special))
    assert f.verdict == Verdict.needs_interpretation
    assert f.governing_value == 4  # stricter shown as advisory


def test_lower_above_upper_is_conflict():
    f = one(req("floors", 3, op=">="), req("floors", 2, "G2", op="<="))
    assert f.verdict == Verdict.conflicting


def test_different_exact_values_conflict():
    f = one(req("parking_per_unit", 1, op="="), req("parking_per_unit", 2, "G2", op="="))
    assert f.verdict == Verdict.conflicting


def test_compatible_range():
    f = one(req("floors", 2, op=">="), req("floors", 4, "G2", op="<="))
    assert f.verdict == Verdict.consistent and (f.allowed_min, f.allowed_max) == (2, 4)


def test_missing_or_ambiguous_needs_interpretation():
    assert one(req("floors", None), req("floors", 4, "G2")).verdict == Verdict.needs_interpretation
    assert one(req("floors", 4, ambiguous=True)).verdict == Verdict.needs_interpretation
