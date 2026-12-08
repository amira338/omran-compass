from app.core.schemas import Citation, Requirement, Verdict
from app.rules.engine import classify


def req(value, guide="G1", op="<="):
    return Requirement(metric="floors", value=value, operator=op,
                       citation=Citation(guide_id=guide, guide_name=guide, article="5", page=3))


def test_consistent():
    assert classify([req(4), req(4, "G2")])[0].verdict == Verdict.consistent


def test_conflict():
    assert classify([req(4), req(6, "G2")])[0].verdict == Verdict.conflicting


def test_needs_interpretation():
    assert classify([req(4), req(4, "G2", ">=")])[0].verdict == Verdict.needs_interpretation
