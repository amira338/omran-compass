"""«اسأل البوصلة» (app/rag/ask.py, POST /api/ask): scope guard, «not found», checked citations, conflicts
between guides, and nothing kept. No model is downloaded and no LLM is called: a fake embedder and a fake
provider stand in."""
import hashlib
import logging
import os

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import ROOT
from app.main import app
from app.rag import ask as ask_mod
from app.rag.ask import _LLMAnswer, _Sentence, answer, check_llm, numbers, topics_of
from app.rag.chunking import chunk_page, tokens
from app.rag.store import GuideIndex

client = TestClient(app)


class FakeEmbedder:
    name = "fake"

    def _vec(self, text):
        v = np.zeros(64, np.float32)
        for w in tokens(text):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        n = np.linalg.norm(v)
        return v / n if n else v + 1 / 8

    def embed_queries(self, texts):
        return np.array([self._vec(t) for t in texts])

    embed_passages = embed_queries


class FakeProvider:
    """Answers with whatever the test gives it; counts its calls."""
    name, model = "fake-llm", "fake-1"
    last_usage = None
    last_model = None

    def __init__(self, reply):
        self.reply, self.calls, self.prompts = reply, 0, []

    def is_available(self):
        return True

    def generate_structured(self, system, prompt, schema, **kw):
        self.calls += 1
        self.prompts.append(prompt)
        return self.reply


MOMAH_PAGE = """21
اشتراطات إنشاء المباني السكنية
٢-٤ العمائر السكنية/ السكنية التجارية:
١. نسبة البناء بالدور الارضي لا تزيد عن ٦٥٪ من مساحة قطعة الارض.
٤. الارتداد الأمامي خمس عرض الشارع، ولا يقل عن (٣م)، والارتداد من المجاورين لا يقل عن (٣م) للمباني أكثر من خمس أدوار، و (٢م) للمباني خمس أدوار فأقل.
٦. توفير عدد (١,٥) موقف سيارة داخل حدود الملكية لكل وحدة سكنية (شقة).
"""
WADI_PAGE = """الكود العمراني لمنطقة وادي حنيفة | رقم الصفحة 9
الارتدادات: ارتداد أمامي 6 متر ارتداد خلفي 2 متر ارتداد جانبي 2 متر
يجب الالتزام بالاشتراطات والضوابط التالية: عدد الأدوار المسموح بها دوران وملاحق علوية بنسبة 50%.
"""


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    idx = GuideIndex(tmp_path_factory.mktemp("chroma_ask"), "fake")
    chunks = (chunk_page(MOMAH_PAGE, guide_id="MOMAH-RES-2024", version="2024", page=22, url="https://m/r.pdf")
              + chunk_page(WADI_PAGE, guide_id="RCRC-WH-T5.2-2024", version="2.3 (2024)", page=9, url="https://r/t52.pdf"))
    idx.add(chunks, FakeEmbedder().embed_passages([c.text for c in chunks]))
    return idx


def run(q, index, provider=None, **kw):
    return answer(q, index=index, embedder=FakeEmbedder(), provider=provider, **kw)


# --- scope guard -----------------------------------------------------------------------------------

def test_off_topic_question_is_out_of_scope(index):
    for q in ("ما عاصمة فرنسا؟", "اكتب لي قصيدة عن البحر", "كم سعر الدولار اليوم؟"):
        r = run(q, index)
        assert r["status"] == "out_of_scope", q
        assert "أجاوب فقط عن الأدلة" in r["answer_md"] and not r["citations"]


def test_platform_question_is_answered_from_the_fixed_faq_without_search(index):
    class NoIndex:
        def __getattr__(self, name):
            raise AssertionError("the index must not be searched for a platform question")
    r = answer("كيف أطبع التقرير في المنصة؟", index=NoIndex(), provider=None)
    assert r["status"] == "answered" and r["source"] == "faq" and "التقرير" in r["answer_md"]
    assert not r["citations"]
    # a field word without a platform word goes to the guides, not the FAQ
    assert run("هل الارتداد ملزم؟", index)["source"] != "faq"


# --- not found ----------------------------------------------------------------------------------------

def test_question_the_guides_do_not_answer_is_not_found_and_not_guessed(index):
    llm = FakeProvider(_LLMAnswer(found=True, sentences=[_Sentence(text="اللوحات حتى 4 م", cites=[1])]))
    r = run("ما اشتراطات اللوحات الإعلانية على الأبراج؟", index, provider=llm)
    assert r["status"] == "not_found" and "لم أجد" in r["answer_md"]
    assert not r["citations"] and llm.calls == 0  # no passage: the model is not even asked


def test_model_saying_not_found_gives_not_found(index):
    llm = FakeProvider(_LLMAnswer(found=False, sentences=[]))
    r = run("ما نسبة البناء بالدور الأرضي للعمائر السكنية؟", index, provider=llm, scope_guide_ids=["RCRC-WH-T5.2-2024"])
    assert llm.calls == 1 and r["status"] == "not_found" and not r["citations"]


# --- checked generation ----------------------------------------------------------------------------

def test_valid_llm_answer_is_used_with_its_citations(index):
    llm = FakeProvider(_LLMAnswer(found=True, sentences=[
        _Sentence(text="يجب توفير 1.5 موقف سيارة لكل شقة في العمائر السكنية.", cites=[1])]))
    r = run("كم موقف سيارة لكل شقة في العمائر السكنية؟", index, provider=llm, scope_guide_ids=["MOMAH-RES-2024"])
    assert r["status"] == "answered" and r["source"] == "llm", r["trail"]
    assert "[1]" in r["answer_md"] and r["citations"][0]["guide_id"] == "MOMAH-RES-2024"
    assert r["citations"][0]["page"] == 22 and r["citations"][0]["clause"]


def test_hallucinated_number_is_rejected_and_the_guide_text_is_shown(index):
    llm = FakeProvider(_LLMAnswer(found=True, sentences=[
        _Sentence(text="يجب توفير 3 مواقف لكل شقة.", cites=[1])]))  # the guide says 1.5
    r = run("كم موقف سيارة لكل شقة في العمائر السكنية؟", index, provider=llm, scope_guide_ids=["MOMAH-RES-2024"])
    assert r["source"] == "extractive" and r["status"] == "answered"
    assert any("رقم غير موجود" in s for s in r["trail"]["steps"])
    assert "3 مواقف" not in r["answer_md"] and r["citations"]


def test_check_llm_rules():
    passages = [{"text": "نسبة البناء لا تزيد عن ٦٥٪", "guide_title": "دليل", "clause": "البند 2-4"},
                {"text": "ارتداد أمامي 6 متر", "guide_title": "وادي حنيفة T5.2", "clause": None}]
    ok = _LLMAnswer(found=True, sentences=[_Sentence(text="الحد 65% من مساحة الأرض.", cites=[1])])
    assert check_llm(ok, passages, "سؤال") is None  # Arabic-Indic digits in the guide, Latin in the answer
    wrong_cite = _LLMAnswer(found=True, sentences=[_Sentence(text="الحد 65%.", cites=[2])])
    assert "رقم غير موجود" in check_llm(wrong_cite, passages, "سؤال")  # 65 is not in passage 2
    missing = _LLMAnswer(found=True, sentences=[_Sentence(text="الحد 65%.", cites=[7])])
    assert "غير موجود" in check_llm(missing, passages, "سؤال")
    uncited = _LLMAnswer(found=True, sentences=[_Sentence(text="الحد كبير.", cites=[])])
    assert check_llm(uncited, passages, "سؤال") == "جملة بلا استشهاد"
    winner = _LLMAnswer(found=True, sentences=[_Sentence(text="الأرجح تطبيق الكود الخاص.", cites=[2])])
    assert check_llm(winner, passages, "سؤال") == "ترجيح بين الأدلة"
    assert check_llm(None, passages, "سؤال")
    in_words = _LLMAnswer(found=True, sentences=[_Sentence(text="الارتداد سبعة أمتار.", cites=[2])])
    assert "بالحروف" in check_llm(in_words, passages, "سؤال")  # «سبعة» would escape the digit check
    six = _LLMAnswer(found=True, sentences=[_Sentence(text="الارتداد ستة أمتار.", cites=[2])])
    assert check_llm(six, passages, "سؤال") is None  # 6 is in the passage, in digits
    titled = _LLMAnswer(found=True, sentences=[_Sentence(text="في وادي حنيفة T5.2 الارتداد 6 م.", cites=[2])])
    assert check_llm(titled, passages, "سؤال") is None  # a number of the guide's own name is not invented


def test_numbers_reads_arabic_digits_and_decimal_comma():
    assert numbers("(١,٥) موقف و ٦٥٪ و 3م و 1٫2") == {1.5, 65.0, 3.0, 1.2}


def test_prompt_carries_only_the_question_and_passages(index):
    llm = FakeProvider(_LLMAnswer(found=False, sentences=[]))
    run("كم الارتداد الأمامي للعمارة السكنية؟", index, provider=llm, history=["سؤال سابق عن المواقف"])
    p = llm.prompts[0]
    assert "السؤال: كم الارتداد الأمامي" in p and "[1]" in p
    for private in ("parcel", "P-001", "geometry", "حي "):
        assert private not in p


# --- conflicts -------------------------------------------------------------------------------------

def test_conflict_between_guides_is_shown_side_by_side_and_referred(index):
    r = run("كم الارتداد الأمامي للعمارة السكنية؟", index)
    assert r["status"] == "answered"
    [c] = r["conflicts"]
    assert c["metric"] == "setback_front_m" and c["status"] == "يحتاج تفسير من الجهة المختصة"
    guides = {i["guide_id"] for i in c["items"]}
    assert guides == {"MOMAH-RES-2024", "RCRC-WH-T5.2-2024"}
    assert all(i["clause"] and i["page"] for i in c["items"])
    assert "للجهة المختصة" in c["note"] and "للجهة المختصة" in r["answer_md"]


def test_no_conflict_within_one_guide_or_on_agreeing_values(index):
    r = run("كم الارتداد الأمامي للعمارة السكنية؟", index, scope_guide_ids=["MOMAH-RES-2024"])
    assert r["conflicts"] == []


def test_topics():
    assert topics_of("ما نسبة البناء في الدور الأرضي؟") == ["coverage_ratio"]
    assert topics_of("كم الارتداد من الجيران للمباني أكثر من خمس أدوار؟") == ["setback_side_m"]
    assert topics_of("كم عدد الأدوار المسموح؟") == ["floors"]
    assert topics_of("كم الارتداد؟") == ["setback_front_m", "setback_side_m", "setback_rear_m"]


# --- the endpoint, and nothing kept ------------------------------------------------------------------

@pytest.fixture
def api(index, monkeypatch):
    import app.rag.embedder as embedder
    import app.rag.store as store
    import app.api.ask as route
    monkeypatch.setattr(store, "get_index", lambda: index)
    monkeypatch.setattr(embedder, "get_embedder", lambda: FakeEmbedder())
    monkeypatch.setattr(ask_mod, "_provider", lambda: None)
    route._calls.clear()
    return route


def _files(root):
    out = {}
    for d in ("data", "logs"):
        for base, _, names in os.walk(root / d):
            for n in names:
                p = os.path.join(base, n)
                out[p] = os.stat(p).st_mtime_ns
    return out


def test_endpoint_answers_and_keeps_nothing(api, caplog):
    from app.llm.usage import explanation_cache, meter
    q = "كم موقف سيارة لكل شقة في العمائر السكنية؟ سؤال-خاص-123"
    before = _files(ROOT)
    with caplog.at_level(logging.DEBUG):
        r = client.post("/api/ask", json={"question": q, "history": [{"role": "user", "text": "سؤال قبله"}]})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["status"] == "answered" and b["citations"] and {"answer_md", "conflicts", "trail"} <= set(b)
    assert {"guides_searched", "passages_found", "latest_version_checked"} <= set(b["trail"])
    assert "سؤال-خاص-123" not in caplog.text
    assert "سؤال-خاص-123" not in str(meter.summary()) and len(explanation_cache) == 0
    assert _files(ROOT) == before  # no file written or changed
    assert not any(k in b for k in ("id", "session", "conversation_id"))


def test_endpoint_validates_length_and_empty(api):
    assert client.post("/api/ask", json={"question": "  "}).status_code == 422
    r = client.post("/api/ask", json={"question": "ارتداد " * 100})
    assert r.status_code == 422 and "500" in r.json()["detail"]


def test_endpoint_rate_limit(api, monkeypatch):
    monkeypatch.setattr(api, "RATE_LIMIT", 2)
    codes = [client.post("/api/ask", json={"question": "ما عاصمة فرنسا؟"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# --- conditions and building categories ---------------------------------------------------------------

def test_question_facts_for_table_conditions():
    from app.rag.ask import question_inputs
    assert question_inputs("كم الارتداد الجانبي لفيلا من دورين؟") == {"floors": 2, "building_type": "villa"}
    assert question_inputs("للمباني التي تزيد على خمسة أدوار")["floors"] == 6
    assert question_inputs("عمارة 4 أدوار على شارع عرضه 20 م") == {"floors": 4, "street_width_m": 20.0, "building_type": "apartment"}
    assert question_inputs("ما نسبة البناء؟") == {}


def test_conflict_only_when_applicable_values_differ():
    from app.ingest.versioning import load_registry
    from app.rag.ask import conflicts_for
    guides = {g.guide_id: g for g in load_registry()}
    both = ["MOMAH-RES-2024", "RCRC-WH-T5.2-2024"]
    # side setback: the ministry guide says 2 m (≤5 floors) or 3 m (>5), the Wadi Hanifa code 2 m
    assert conflicts_for(["setback_side_m"], both, guides, {"floors": 2}) == []  # both 2 m: no conflict
    assert conflicts_for(["setback_side_m"], both, guides, {}) == []  # floors not given: 2 m is common
    [c] = conflicts_for(["setback_side_m"], both, guides, {"floors": 7, "building_type": "apartment"})  # 3 m vs 2 m
    assert {i["value"] for i in c["items"]} == {"لا يقل عن 3 م", "لا يقل عن 2 م"}
    assert all("floors <= 5" not in (i["condition"] or "") for i in c["items"])  # the record ruled out is not shown
    # coverage 65% vs 60/75%: no value in common, a conflict even with the courtyard unknown
    assert conflicts_for(["coverage_ratio"], both, guides, {"building_type": "apartment"})
    # front setback on a 20 m street: max(20/5, 3) = 4 m vs 6 m, evaluated
    [f] = conflicts_for(["setback_front_m"], both, guides, {"street_width_m": 20, "building_type": "apartment"})
    assert "لا يقل عن 4 م" in {i["value"] for i in f["items"]}


def test_villa_question_uses_the_villa_clause(index):
    r = run("كم الارتداد الجانبي لفيلا من دورين؟", index)
    [c] = r["conflicts"]  # 1.5 m for villas in the ministry guide, 2 m in the Wadi Hanifa code: shown, not settled
    assert {(i["guide_id"], i["value"]) for i in c["items"]} == {
        ("MOMAH-RES-2024", "لا يقل عن 1.5 م"), ("RCRC-WH-T5.2-2024", "لا يقل عن 2 م")}


def test_special_and_activity_tables_enter_only_when_relevant():
    from app.ingest.versioning import load_registry
    from app.rag.ask import tables_for
    guides = {g.guide_id: g for g in load_registry()}
    ids = ["MOMAH-RES-2024", "RCRC-WH-T3.1-2025", "RCRC-WH-T3.2-2025", "SBD-T3.1-v1.3", "RCRC-RUC-VILLA-A"]
    assert tables_for("كم نسبة البناء للفيلا؟", ids, guides, set()) == ["MOMAH-RES-2024"]
    assert tables_for("كم نسبة البناء في وادي حنيفة؟", ids, guides, {"SBD-T3.1-v1.3"}) == ids[:3]
    assert tables_for("كم نسبة البناء في المسار الرياضي T3.1؟", ids, guides, set()) == [ids[0], ids[3]]
    assert tables_for("كم نسبة البناء في T3.1؟", ids, guides, set()) == [ids[0], ids[1], ids[3]]
    villas = ["RCRC-RUC-VILLA-A", "RCRC-RUC-VILLA-B"]
    assert tables_for("كم نسبة البناء في فيلا نموذج B؟", villas, guides, set(villas)) == [villas[1]]


def test_a_question_on_one_activity_is_not_compared_with_other_activities():
    from app.ingest.versioning import load_registry
    from app.rag.ask import tables_for
    guides = {g.guide_id: g for g in load_registry()}
    ids = ["MOMAH-RES-2024", "SBD-T4.2-v1.3", "MOMAH-SPARE-PARTS", "MOMAH-VEHICLE-SHOWROOMS", "MOMAH-SPORTS"]
    found = {"SBD-T4.2-v1.3", "MOMAH-SPARE-PARTS"}
    q = "كم مساحة محل قطع غيار سيارات"
    assert tables_for(q, ids, guides, found, ["MOMAH-SPARE-PARTS"]) == ["MOMAH-SPARE-PARTS"]
    assert tables_for(f"{q} في T4.2", ids, guides, found, ["MOMAH-SPARE-PARTS"]) == ids[1:3]


def test_table_records_on_the_asked_words_come_first():
    from app.ingest.versioning import load_registry
    from app.rag.ask import table_passages
    guides = {g.guide_id: g for g in load_registry()}
    q = "كم موقف للسوبر ماركت في T4.2"
    top = table_passages(["parking_spaces"], ["SBD-T4.2-v1.3"], guides, {}, [], q)[0]
    assert "السوبر ماركت" in top["text"]


def test_another_platform_in_the_question_is_not_a_question_about_this_one():
    from app.rag.ask import platform_answer
    assert platform_answer("هل أستأجر من البلدية موقع لفعالية غير معلن في المنصة؟") is None
    assert platform_answer("وش هي منصة بوصلة العمران؟")["id"] == "what"


def test_answer_does_not_generalize_a_clause_to_another_building_category(index):
    from app.rag.ask import coverage_note
    passages = [{"text": "العمائر السكنية: الارتداد من المجاورين لا يقل عن (٢م) للمباني خمس أدوار فأقل.",
                 "guide_title": "دليل", "clause": "البند 2-4"}]
    general = _LLMAnswer(found=True, sentences=[
        _Sentence(text="الارتداد 2 م للمباني خمسة أدوار فأقل، ويشمل ذلك الفلل.", cites=[1])])
    assert "تعميم" in check_llm(general, passages, "كم الارتداد لفيلا من دورين؟")
    careful = _LLMAnswer(found=True, sentences=[
        _Sentence(text="ينص الدليل على 2 م للعمائر السكنية خمسة أدوار فأقل، ولا يذكر الفلل صراحة.", cites=[1])])
    assert check_llm(careful, passages, "كم الارتداد لفيلا من دورين؟") is None
    note = coverage_note("كم الارتداد لفيلا من دورين؟", passages)
    assert note and "العمائر" in note and "الفلل" in note and "الجهة المختصة" in note
    assert coverage_note("كم الارتداد للعمائر؟", passages) is None


def test_villa_answer_cites_the_villa_clause(index):
    r = run("كم الارتداد من المجاورين لفيلا من دورين؟", index, scope_guide_ids=["MOMAH-RES-2024"])
    assert r["status"] == "answered" and "الفلل" in r["answer_md"] and "1.5 م" in r["answer_md"]
