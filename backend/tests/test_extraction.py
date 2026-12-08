from types import SimpleNamespace

from app.ingest import extract_llm
from app.ingest.extract_rules import extract_page
from app.ingest.normalize import normalize


def test_normalize_fixes_known_defects():
    assert normalize("االرتداد") == "الارتداد"
    assert normalize("اإلصدار") == "الإصدار"
    assert normalize("املركزي") == "المركزي"
    assert normalize("متر6") == "متر 6"
    assert normalize("نسبة ٦٥٪") == "نسبة 65%"


def test_rules_extractor_finds_setback_with_page():
    cands = extract_page("ارتداد أمامي\n6 متر كحد أدنى", page=9)
    assert {"metric": "setback_front_m", "value": 6.0, "operator": ">=", "page": 9} \
        .items() <= cands[0].items()


def test_llm_extractor_maps_structured_output():
    req = extract_llm.ExtractedRequirement(metric="coverage_ratio", value=60, operator="<=",
                                           condition="بدون فناء", building_type=None,
                                           article="ضوابط نسبة تغطية الأرض", printed_page=9, quote="60% حد أقصى")
    calls = {}

    class FakeMessages:
        def parse(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="end_turn", parsed_output=extract_llm.PageExtraction(requirements=[req]))

    out = extract_llm.extract_page(SimpleNamespace(messages=FakeMessages()), b"png", "نص", page=9)
    assert out[0]["value"] == 60 and out[0]["page"] == 9 and out[0]["method"] == "llm"
    assert calls["model"] == "claude-opus-5-5" and calls["output_format"] is extract_llm.PageExtraction
