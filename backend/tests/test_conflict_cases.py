"""The four known cases between the Wadi Hanifa code (T5.2 v2.0) and the MoMAH residential guide,
run end-to-end through the agent graph. Values verified against the PDF pages."""
import json
from pathlib import Path

import pytest

from app.agent.graph import build_graph

CASES = [json.loads(l) for l in
         (Path(__file__).resolve().parents[2] / "eval/conflict_cases.jsonl").read_text(encoding="utf-8").splitlines()
         if l.strip()]
graph = build_graph()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case):
    report = graph.invoke({"request": case["request"], "audit": []})["report"]
    f = next(f for f in report["findings"] if f["metric"] == case["metric"])
    assert f["verdict"] == case["expected_verdict"], f["reason"]
    if case.get("expected_governing") is not None:
        assert f["governing_value"] == pytest.approx(case["expected_governing"])
    cited = {(r["citation"]["guide_id"], r["citation"]["page"]) for r in f["requirements"]}
    assert set(map(tuple, case["expected_citations"])) <= cited


def test_report_quotes_precedence_clause_without_applying_it():
    report = graph.invoke({"request": {"parcel_id": "P-001", "project_type": "residential"}, "audit": []})["report"]
    [clause] = report["precedence_clauses"]
    assert clause["guide_id"] == "RCRC-T5.2-v2.0" and clause["page"] == 3
    level = next(f for f in report["findings"] if f["metric"] == "ground_floor_level_m")
    assert level["verdict"] == "متعارض"  # still referred, not resolved by the clause
