"""«اسأل البوصلة»: a question in Arabic -> an answer from the guides, every statement cited (guide, clause, page).

Steps, each recorded in the trail:
1. Scope guard (no model): platform-usage questions get a fixed answer (platform_faq.yaml); questions with no
   urban-planning word whose words the guides do not carry either are out of scope.
2. Retrieval: the hybrid search of app/rag/hybrid.py over the current versions only (app/rag/versions.py:
   superseded versions are left out, except those the rule engine still uses), or over the guides in scope.
3. Support check: if no passage carries at least half of the question's words, the answer is «not found»:
   never a guess.
4. Conflicts: when the question is about a numeric requirement and two current guides give different values
   for it in their verified requirement tables (data/guides/requirements), both are shown side by side and
   referred to the issuing authority. No winner is picked.
5. Generation: with an available LLM provider, it sees ONLY the question (and the user's last questions) and
   the retrieved passages, never a parcel, a location or a project. Its output is checked: every sentence must
   cite passages that exist, and every number must appear in a passage it cites (or in the question). Any
   failure, or no provider (OFFLINE=true, no key), gives the extractive answer: a short lead sentence and the
   guides' own sentences, quoted.

Nothing is stored: no question, answer or history is written to disk, a log or a cache.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from app.rag.chunking import is_toc, tokens

MAX_QUESTION = 500
MAX_HISTORY = 6
SEARCH_K = 10
LLM_PASSAGES = 5
QUOTED = 3  # passages quoted in the extractive answer
SUPPORT_MIN = 0.5  # share of the question's words the best passage must carry
PASSAGE_CHARS = 900  # per passage, in the prompt
LLM_TIMEOUT_S = 25

OUT_OF_SCOPE = ("أجاوب فقط عن الأدلة والاشتراطات العمرانية وطريقة استخدام المنصة. "
                "جرّب سؤالاً مثل: «كم الارتداد الأمامي للعمارة السكنية؟»")
NOT_FOUND = ("لم أجد هذا في الأدلة المتاحة. لا أجيب بالتخمين: جرّب صياغة أخرى، أو اختر دليلاً بعينه من النطاق، "
             "أو راجع الجهة المختصة.")
GREETING = ("أهلاً بك. أنا «اسأل البوصلة»: أجيب عن أسئلة الأدلة والاشتراطات العمرانية في الرياض، "
            "وكل إجابة موثقة بالدليل والمادة والصفحة.")
REFER = "القرار في هذا الاختلاف للجهة المختصة المصدرة للدليل، والمنصة لا ترجّح بين الأدلة."

# --- scope guard -----------------------------------------------------------------------------------

# word stems of the field (folded as tokens() gives words): a question with one of them is about the guides
DOMAIN_STEMS = (
    "ارتداد", "ارتدا", "بناء", "مبن", "مبان", "دور", "ادوار", "طابق", "طوابق", "ارتفاع", "موقف", "مواقف", "رخص",
    "اشتراط", "شروط", "ضوابط", "دليل", "ادله", "كود", "قطع", "ارض", "سكن", "تجار", "عمار", "فيل", "تغطي", "واجه",
    "ملحق", "سور", "اسوار", "شارع", "مساح", "استخدام", "تنظيم", "بلدي", "امان", "منسوب", "قبو", "بدروم", "سطح",
    "درج", "مصعد", "حريق", "محل", "محطه", "مصنع", "مستودع", "مطعم", "صيدلي", "ورش", "مدرس", "مسجد", "فندق",
    "مستشف", "لوح", "اعاق", "بقال", "زباين", "يوقف", "باركن", "بيت", "شقه", "شقق", "وادي", "حنيف", "مخطط",
    "تقسيم", "فرز", "ترخيص", "رصيف", "ارصف", "نسبه", "عرض", "ممر", "مدخل", "مظل", "تشجير", "اشغال", "هيئه",
    "مسبح", "مسابح", "اضاء", "تهوي", "حديق", "حدائق", "منتزه", "مرافق", "طرق", "جسر", "لائح", "نظام", "مخالف",
    "غرام", "عقوب", "رسوم", "تصميم", "مواصف", "معايير", "متطلب", "عمران", "حضري", "تخطيط", "سياج", "خزان",
    "صرف", "ملاجئ", "مستشف", "عياد", "حضان", "روض", "سوق", "اسواق", "مول", "معرض", "صاله", "قاعه", "استراح",
)
NO_DOMAIN_SUPPORT = 0.9  # a question with no word of the field is answered only if a passage carries nearly all its words
PLATFORM_MARKERS = {"منصه", "بوصله", "موقع", "صفحه", "تطبيق", "استخدم", "بوت", "اسال"}
GREETINGS = {"مرحبا", "هلا", "السلام", "سلام", "اهلا", "هاي", "صباح", "مساء"}


def _content(question: str) -> list[str]:
    from app.rag.query import FILLER
    return [t for t in tokens(question) if t not in FILLER and len(t) >= 2 and not t.isdigit()]


def has_domain_word(question: str) -> bool:
    from app.rag.query import SYNONYMS
    return any(t in SYNONYMS or any(s in t for s in DOMAIN_STEMS) for t in tokens(question))


@lru_cache(maxsize=1)
def _faq() -> list[dict]:
    data = yaml.safe_load((Path(__file__).with_name("platform_faq.yaml")).read_text(encoding="utf-8"))
    return data["entries"]


def platform_answer(question: str) -> dict | None:
    """The fixed answer to a question about using the platform, or None.
    Chosen when the question carries enough of an entry's words, and either names the platform or has no
    urban-planning word (so «هل الارتداد ملزم؟» still goes to the guides)."""
    toks = set(tokens(question))
    domain = has_domain_word(question)
    if domain and not toks & PLATFORM_MARKERS:
        return None
    best, best_hits = None, 0
    for e in _faq():
        hits = sum(1 for k in e["keywords"] if k in toks or (len(k) >= 4 and any(k in t for t in toks)))
        need = e.get("min_with_domain", e.get("min", 1)) if domain else e.get("min", 1)
        if hits >= need and hits > best_hits:
            best, best_hits = e, hits
    return best


def support(question_terms: list[str], text: str) -> float:
    """Share of the question's words a passage carries (a word counts with its formal synonym, or as a
    part of a longer word when it has at least 3 letters: «ارتداد» in «الارتدادات»)."""
    from app.rag.query import SYNONYMS
    if not question_terms:
        return 0.0
    bag = set(tokens(text))
    squeezed = " ".join(bag)
    hit = 0
    for t in question_terms:
        syn = set(tokens(SYNONYMS[t])) if t in SYNONYMS else set()
        if t in bag or syn & bag or (len(t) >= 3 and t in squeezed):
            hit += 1
    return hit / len(question_terms)


# --- numbers -----------------------------------------------------------------------------------------

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")


def numbers(text: str) -> set[float]:
    """Every number in a text as a float: Arabic-Indic digits read, «١,٥» and «1٫5» read as 1.5."""
    t = text.translate(_DIGITS)
    t = re.sub(r"(?<=\d)[,،٬](?=\d)", ".", t)
    out = set()
    for m in re.findall(r"\d+(?:\.\d+)?", t):
        try:
            out.add(float(m))
        except ValueError:
            pass
    return out


# --- requirement conflicts --------------------------------------------------------------------------

# metric -> (Arabic topic, stems that name it: every group must have one word of the question)
TOPICS = {
    "coverage_ratio": ("نسبة البناء (التغطية)", [("تغطي", "نسبه", "مساحه بناء"), ("بناء", "تغطي", "مبن")]),
    "setback_front_m": ("الارتداد الأمامي", [("ارتداد", "ارتدا", "ابعد", "مسافه"), ("امام", "شارع", "واجه")]),
    "setback_side_m": ("الارتداد الجانبي / من المجاورين", [("ارتداد", "ارتدا"), ("جانب", "مجاور", "جار", "جيران")]),
    "setback_rear_m": ("الارتداد الخلفي", [("ارتداد", "ارتدا"), ("خلف",)]),
    "parking_per_unit": ("عدد مواقف السيارات لكل وحدة", [("موقف", "مواقف", "يوقف", "باركن", "وقوف")]),
    "parking_spaces": ("إجمالي مواقف السيارات", [("موقف", "مواقف", "يوقف", "باركن", "وقوف")]),
    "floors": ("عدد الأدوار", [("دور", "ادوار", "طابق", "طوابق")]),
    "height_m": ("ارتفاع المبنى", [("ارتفاع",), ("مبن", "فيل", "فلل", "عمار", "عمائر", "بناء")]),
    "parcel_area_m2": ("الحد الأدنى لمساحة الأرض", [("مساحه",), ("ارض", "قطعه", "موقع")]),
    "activity_area_m2": ("الحد الأدنى لمساحة النشاط", [("مساحه",), ("محل", "نشاط", "صاله", "مركز", "معرض")]),
    "ground_floor_level_m": ("منسوب أرضية الدور الأرضي", [("منسوب", "ارضيه", "ارتفاع", "يرتفع"), ("ارض", "منسوب", "رصيف"), ("ارضيه", "منسوب", "رصيف")]),
}
UNITS = {"coverage_ratio": "٪", "setback_front_m": " م", "setback_side_m": " م", "setback_rear_m": " م",
         "parking_per_unit": " موقف", "parking_spaces": " موقف", "floors": " دور", "ground_floor_level_m": " م", "height_m": " م",
         "parcel_area_m2": " م²", "activity_area_m2": " م²"}
OPS = {"<=": "لا يزيد عن", ">=": "لا يقل عن", "==": ""}


def topics_of(question: str) -> list[str]:
    toks = tokens(question)
    folded = " ".join(toks)
    out = []
    for metric, (_, groups) in TOPICS.items():
        text = folded.replace("دور ارضي", " ") if metric == "floors" else folded  # «الدور الأرضي» is one floor
        if all(any(s in text for s in g) for g in groups):
            out.append(metric)
    # «للمباني أكثر من خمسة أدوار» is a condition of a setback or a parking rule, not a floors question
    if "floors" in out and len(out) > 1:
        out.remove("floors")
    # «ارتداد» alone, with no side named: all three setbacks
    if not out and any("ارتداد" in t or "ارتدا" in t for t in toks):
        out = ["setback_front_m", "setback_side_m", "setback_rear_m"]
    return out


def _fmt(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def _records(guide_id: str) -> list[dict]:
    from app.core.config import settings
    path = settings.requirements_dir / f"{guide_id}.yaml"
    if not path.exists():
        return []
    return yaml.safe_load(path.read_text(encoding="utf-8")).get("requirements", [])


_FLOOR_WORDS = {"دور": 1, "دورين": 2, "دوران": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
                "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10}


def question_inputs(question: str) -> dict:
    """The project facts a question states, for the `when` conditions of the requirement tables:
    floors («فيلا من دورين»، «5 أدوار»، «أكثر من خمسة أدوار»), a courtyard, a unit area, a street width, a villa or a
    block of flats. Only what is written in the question; nothing is guessed."""
    t = " ".join(tokens(question.translate(_DIGITS)))
    out: dict = {}
    m = re.search(r"(اكثر من|اكبر من|يزيد عن|يزيد علي|تزيد علي|تزيد عن|فوق)?\s*(\d+|" + "|".join(_FLOOR_WORDS) + r")\s*(ادوار|دور|طوابق|طابق)", t)
    if m:
        n = int(m.group(2)) if m.group(2).isdigit() else _FLOOR_WORDS[m.group(2)]
        out["floors"] = n + 1 if m.group(1) else n
    elif re.search(r"\bدورين\b|\bدوران\b", t):
        out["floors"] = 2
    named = categories(question)
    if ("الفلل" in named) != bool(named & {"العمائر"} or "شقه" in t or "شقق" in t):
        out["building_type"] = "villa" if "الفلل" in named else "apartment"
    if "فناء" in t or "حوش" in t:
        out["has_courtyard"] = not re.search(r"(بدون|بلا|ما فيه|ليس به) (فناء|حوش)", t)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(م2|متر مربع|م٢)", question.translate(_DIGITS))
    if m and any(w in t for w in ("وحده", "شقه")):
        out["unit_area_m2"] = float(m.group(1))
    m = re.search(r"شارع\s*(?:عرضه|بعرض)?\s*(\d+(?:\.\d+)?)", t)
    if m:
        out["street_width_m"] = float(m.group(1))
    return out


def _applies(rec: dict, inputs: dict) -> bool | None:
    """True / False when the record's condition can be decided from the question's facts, None when not."""
    from app.ingest.requirements_store import MissingInput, evaluate
    if not rec.get("when"):
        return True
    try:
        return bool(evaluate(rec["when"], inputs))
    except MissingInput:
        return None


_AREA_COMMON = {"مخططات", "برنامج", "منطقه", "الرياض", "مدينه", "محاور", "العام", "الطرق", "الرئيسيه", "الطراز"}


# words of the activity names that say nothing about which activity it is
_ACTIVITY_COMMON = {"مركز", "مكان", "موقع", "منطقه", "مواد", "خدمات", "خدمه", "محطه", "مجمع", "عامه", "تجاري", "تجاريه", "مناسبات",
                    "بناء", "مساند", "مسانده", "معتمد", "مخطط", "مياه", "يوميه", "يوم", "واحد", "متوسط", "متوسطه", "عاليه", "خاصه",
                    "ذوي", "فقط", "غير", "نادي", "مكتب", "محل"}


_HOUSING = ("سكن", "شقه", "شقق", "فيل", "فلل", "عمار", "عمائر", "بيت")


def tables_for(question: str, guide_ids: list[str], guides: dict, found: set[str], best: list[str] = ()) -> list[str]:
    """The guides whose tables may answer a question that names no guide. General guides always. A special code
    only when the question names its area («وادي حنيفة»، T3.1), or, with no area named, when the search itself
    found it. A guide of one activity only when the question names the activity or the search found it.
    `best`: the guides of the best results. When one of them governs an activity that the question names, guides
    of other activities and of housing are about something else: a shop's least area is not in conflict
    with a restaurant's. A special code then takes part only when its area is named."""
    from app.ingest.activities import labels
    names = labels()
    folded = " ".join(tokens(question))
    codes = {c.upper() for c in re.findall(r"[Tt]\d(?:\.\d)?", question)}
    model = re.search(r"نموذج\s*([A-Da-d])(?![A-Za-z])", question)  # the villa models of the Riyadh code

    def in_area(g) -> bool:
        words = [w for w in tokens(g.area or "") if len(w) >= 4 and w not in _AREA_COMMON]
        return bool(words) and all(w.removeprefix("ال") in folded for w in words)

    special = [guides[i] for i in guide_ids if i in guides and guides[i].scope.value == "special"]
    chosen = [g for g in special if in_area(g)]
    if codes:
        chosen = [g for g in chosen or special
                  if any(re.search(re.escape(c) + r"(?![.\d])", g.guide_id.upper()) for c in codes)]
    if model:
        chosen = [g for g in chosen or special if g.guide_id.upper().endswith(f"-{model.group(1).upper()}")] or chosen
    chosen = {g.guide_id for g in chosen}

    def named(g) -> bool:
        words = [w.removeprefix("ال") for label in (names[k] for k in g.activities) for w in tokens(label)
                 if len(w) >= 4 and w.removeprefix("ال") not in _ACTIVITY_COMMON]
        return any(w in folded for w in words)

    only = next((set(guides[i].activities) for i in best if i in guides and guides[i].activities and named(guides[i])), None)
    housing = any(w in folded for w in _HOUSING)
    out = []
    for i in guide_ids:
        g = guides.get(i)
        if g is None:
            continue
        if g.activities:
            keep = bool(only & set(g.activities)) if only else i in found or named(g)
        elif g.scope.value == "special":
            keep = i in chosen if chosen else i in found and not only
        else:
            keep = housing or not only
        if keep:
            out.append(i)
    return out


def conflicts_for(metrics: list[str], guide_ids: list[str], guides: dict, inputs: dict | None = None) -> list[dict]:
    """For each metric: the values the verified requirement tables of `guide_ids` give, when they really differ.
    Records whose condition the question rules out («فيلا من دورين»: not the «> 5 floors» record) are left out.
    With every condition decided, the guides conflict when their values differ; while a condition is still open,
    only when the guides share no value at all (2 m for ≤5 floors vs 2 m is not a conflict: it depends on the
    floors). Every item keeps its clause and page; none is preferred."""
    from app.ingest.requirements_store import MissingInput, evaluate
    inputs = inputs or {}
    out = []
    for metric in metrics:
        per_guide: dict[str, list[dict]] = {}
        open_condition = False
        for gid in guide_ids:
            g = guides.get(gid)
            for rec in _records(gid):
                if rec.get("metric") != metric:
                    continue
                applies = _applies(rec, inputs)
                if applies is False:
                    continue
                open_condition |= applies is None
                if "value" in rec and rec["value"] is None:
                    value, key = rec.get("note") or "", rec.get("note")
                elif "value" in rec:
                    value = f"{OPS.get(rec.get('operator', ''), '')} {_fmt(rec['value'])}{UNITS.get(metric, '')}".strip()
                    key = f"{rec.get('operator')}{rec['value']}"
                else:
                    value = rec.get("note") or rec.get("value_expr", "")
                    key = rec.get("value_expr", value)
                    try:  # «max(street_width_m / 5, 3)» with the street width given: a number
                        v = evaluate(rec["value_expr"], inputs)
                        value = f"{OPS.get(rec.get('operator', ''), '')} {_fmt(v)}{UNITS.get(metric, '')}".strip()
                        key = f"{rec.get('operator')}{v}"
                    except (MissingInput, KeyError, ValueError):
                        open_condition = True
                c = rec.get("citation", {})
                per_guide.setdefault(gid, []).append({
                    "guide_id": gid, "guide_title": (g.short_name or g.name) if g else gid,
                    "version": g.version if g else None, "scope": g.scope.value if g else None,
                    "issuing_authority": g.issuing_authority if g else None,
                    "value": value, "condition": rec.get("when"), "note": rec.get("note"), "_key": key,
                    "clause": c.get("article"), "page": c.get("page"), "printed_page": c.get("printed_page")})
        if len(per_guide) < 2:
            continue
        keysets = [frozenset(i["_key"] for i in items) for items in per_guide.values()]
        if len(set(keysets)) < 2:
            continue
        if open_condition and frozenset.intersection(*keysets):
            continue  # a value common to all guides: the difference depends on a fact the question does not give
        items = [{k: v for k, v in i.items() if k != "_key"} for its in per_guide.values() for i in its]
        out.append({"metric": metric, "topic": TOPICS[metric][0], "items": items,
                    "authorities": sorted({i["issuing_authority"] for i in items if i["issuing_authority"]}),
                    "status": "يحتاج تفسير من الجهة المختصة", "note": REFER})
    return out


LAND = {"residential": "سكني", "commercial": "تجاري", "mixed": "مختلط"}
TABLE_PASSAGES = 3


def table_passages(metrics: list[str], guide_ids: list[str], guides: dict, inputs: dict | None = None,
                   hits: list[dict] | None = None, question: str = "") -> list[dict]:
    """The verified requirement records (data/guides/requirements) of the asked metric, as passages: read from
    the guide page by page, with clause and page, so they are cited like any passage. Often the only readable
    source, when the PDF page itself has a broken text layer (MOMAH-RES-2024).
    Records on the pages the search ranked first (`hits`) come first; on one page, the records whose own words
    carry more of the question («السوبر ماركت» before «الفنادق»)."""
    asked = _content(question)
    order = {(h["guide_id"], h["page"]): n for n, h in enumerate(hits or [])}
    out = []
    for gid in guide_ids:
        g = guides.get(gid)
        for rec in _records(gid):
            if rec.get("metric") not in metrics or _applies(rec, inputs or {}) is False:
                continue
            c = rec.get("citation", {})
            if rec.get("value") is not None:
                value = f"{OPS.get(rec.get('operator', ''), '')} {_fmt(rec['value'])}{UNITS.get(rec['metric'], '')}"
            else:
                value = ""
            land = "، ".join(LAND.get(a, a) for a in rec.get("applies_to", []))
            text = " ".join(x for x in (f"{TOPICS[rec['metric']][0]}: {rec.get('note') or ''}".strip(),
                                        value.strip() and f"({value.strip()})",
                                        land and f"يسري على: {land}.") if x)
            out.append({"guide_id": gid, "guide_title": (g.short_name or g.name) if g else gid,
                        "version": g.version if g else None, "scope": g.scope.value if g else None,
                        "area": g.area if g else None, "clause": c.get("article"), "page": c.get("page"),
                        "printed_page": c.get("printed_page"), "text": text, "kind": "table",
                        "support": 1.0, "score": 1.0, "text_quality": "ok"})
    out.sort(key=lambda p: (order.get((p["guide_id"], p["page"]), len(order)), -support(asked, p["text"])))
    return out[:TABLE_PASSAGES * max(1, len(metrics))]


# --- the guides' own sentences -----------------------------------------------------------------------

def best_sentences(text: str, question: str, n: int = 2) -> str:
    """The 1-n units of a passage that best answer the question (app/rag/answer.py), as the guide's own text."""
    from app.rag.answer import answer_spans, page_from_text
    page = page_from_text(text)
    spans = answer_spans(page, question)[:n]
    if spans:
        return " … ".join(re.sub(r"\s+", " ", page.text[s["start"]:s["end"]]).strip() for s in spans)
    flat = re.sub(r"\s+", " ", text).strip()
    return flat if len(flat) <= 280 else flat[:280].rsplit(" ", 1)[0] + " …"


# --- the LLM --------------------------------------------------------------------------------------

class _Sentence(BaseModel):
    text: str
    cites: list[int]


class _LLMAnswer(BaseModel):
    found: bool
    sentences: list[_Sentence]


SYSTEM = (
    "أنت «اسأل البوصلة»، مساعد يجيب عن الأدلة والاشتراطات العمرانية في الرياض. "
    "أجب فقط من المقاطع المرقمة المعطاة، بالعربية الفصحى المبسطة، في جملتين إلى أربع جمل قصيرة. "
    "كل جملة يجب أن تذكر أرقام المقاطع التي أخذت منها في الحقل cites. "
    "اكتب كل الأرقام بالأرقام لا بالحروف (6 م وليس ستة أمتار). "
    "لا تذكر أي رقم غير موجود حرفياً في المقاطع التي تستشهد بها. لا تضف معلومات من خارج المقاطع. "
    "إذا لم تجب المقاطع عن السؤال فاجعل found=false واترك sentences فارغة. "
    "إذا اختلفت الأدلة في قيمة فاذكر كل قيمة مع دليلها، ولا ترجّح بينها، وقل إن القرار للجهة المختصة. "
    "إذا كان المقطع من كود خاص بمنطقة فاذكر المنطقة، ولا تقدّمه كحكم عام. "
    "إذا كان المقطع يخص فئة مبانٍ (مثل العمائر السكنية) والسؤال عن فئة أخرى (مثل الفلل) فلا تعمّم: "
    "اذكر الفئة التي يغطيها النص كما وردت، ولا تقل إنه يشمل فئة السؤال. "
    "لا تذكر أرقام المقاطع داخل النص نفسه."
)

# number words: a number written in letters would escape the digit check, so it must be in a cited passage too
NUMBER_WORDS = {"واحد": 1, "اثنان": 2, "اثنين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
                "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثماني": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9,
                "عشر": 10, "عشره": 10, "عشرين": 20, "عشرون": 20, "ثلاثين": 30, "ثلاثون": 30, "اربعين": 40,
                "اربعون": 40, "خمسين": 50, "خمسون": 50, "مائه": 100, "ميه": 100, "الف": 1000}


def word_numbers(text: str) -> set[float]:
    return {float(NUMBER_WORDS[t]) for t in tokens(text) if t in NUMBER_WORDS}


# building categories: a clause about one (العمائر) must not be stated for another (الفلل)
CATEGORIES = {
    "الفلل": ("فيلا", "فلل", "فيله", "فله", "فيلات", "فلتي"), "العمائر": ("عماره", "عمائر", "عمارات"),
    "الأبراج": ("برج", "ابراج"), "المستودعات": ("مستودع", "مستودعات"), "المصانع": ("مصنع", "مصانع"),
    "الاستراحات": ("استراحه", "استراحات"), "القصور": ("قصر", "قصور"), "المجمعات التجارية": ("مجمع", "مجمعات"),
}
_NEGATED = re.compile(r"لا يذكر|لم يرد|لا ينص|لا يتناول|لم يذكر|لا تذكر|لم أجد|لا يشمل|لم ينص")


def categories(text: str) -> set[str]:
    toks = set(tokens(text))  # «لفيلا»: a short prefix stays on the word, so longer stems match inside words
    return {name for name, words in CATEGORIES.items()
            if any(t == w or (len(w) >= 4 and w in t) for t in toks for w in words)}


def coverage_note(question: str, passages: list[dict]) -> str | None:
    """When the question names a building category that none of the cited passages names: say what they cover."""
    asked = categories(question)
    if not asked or not passages:
        return None
    found = set().union(*(categories(f"{p['text']} {p['guide_title']}") for p in passages))
    missing = asked - found
    if not missing:
        return None
    covers = f"تخص {'، '.join(sorted(found))}" if found else "لا تذكر فئة مبانٍ بعينها"
    return (f"تنبيه: النصوص التي وجدتها {covers}، ولم أجد نصاً يذكر {'، '.join(sorted(missing))} صراحة؛ "
            "تطبيقها عليها يحتاج تفسير من الجهة المختصة.")


_WINNER = re.compile(r"الأرجح|يرجح|يُرجّح|الأصح|الأولى بالتطبيق|يقدم على|يُقدَّم على|يلغي|يُلغي|يسود|هو المعتمد")


def _prompt(question: str, passages: list[dict], history: list[str]) -> str:
    parts = []
    if history:
        parts.append("أسئلة المستخدم السابقة (لفهم السؤال فقط):\n" + "\n".join(f"- {h}" for h in history))
    parts.append(f"السؤال: {question}")
    parts.append("المقاطع:")
    for i, p in enumerate(passages, start=1):
        text = re.sub(r"\s+", " ", p["text"]).strip()[:PASSAGE_CHARS]
        where = "دليل عام" if p.get("scope") != "special" else f"كود خاص بمنطقة {p.get('area') or 'محددة'}"
        kind = " · من جدول الاشتراطات الموثق" if p.get("kind") == "table" else ""
        parts.append(f"[{i}] {p['guide_title']} ({where}{kind}) · {p.get('clause') or 'بدون رقم مادة'} · ص{p['page']}\n{text}")
    return "\n\n".join(parts)


def check_llm(ans: _LLMAnswer | None, passages: list[dict], question: str) -> str | None:
    """Why the model's answer is rejected, or None when every sentence is cited and every number is sourced."""
    if ans is None:
        return "لم يُرجع النموذج إجابة صالحة"
    if not ans.found:
        return None
    if not ans.sentences:
        return "إجابة بلا جمل"
    allowed_q = numbers(question)
    for s in ans.sentences:
        if not s.cites:
            return "جملة بلا استشهاد"
        bad = [c for c in s.cites if not 1 <= c <= len(passages)]
        if bad:
            return f"استشهاد بمقطع غير موجود ({bad[0]})"
        cited = set().union(*(numbers(" ".join(str(passages[c - 1].get(k) or "") for k in
                                               ("text", "guide_title", "clause"))) for c in s.cites)) | allowed_q
        extra = [n for n in numbers(s.text) if n not in cited]
        if extra:
            return f"رقم غير موجود في المقطع المستشهد به ({_fmt(extra[0])})"
        sourced = cited | set().union(*(word_numbers(passages[c - 1]["text"]) for c in s.cites)) | word_numbers(question)
        words = [w for w in tokens(s.text) if w in NUMBER_WORDS and NUMBER_WORDS[w] not in sourced]
        if words:
            return f"عدد مكتوب بالحروف غير موجود في المقطع المستشهد به ({words[0]})"
        if _WINNER.search(s.text):
            return "ترجيح بين الأدلة"
        # a category none of the passages names (the question's «فيلا» stated for a clause on «العمائر»)
        stated = categories(s.text) - set().union(*(categories(p["text"]) for p in passages))
        if stated and not _NEGATED.search(s.text):
            return f"تعميم على فئة لا يذكرها المقطع ({'، '.join(sorted(stated))})"
    return None


def _llm(provider, question: str, passages: list[dict], history: list[str]):
    from app.llm.usage import metered_structured
    return metered_structured(provider, "ask", SYSTEM, _prompt(question, passages, history), _LLMAnswer,
                              max_tokens=900)


def _provider():
    try:
        from app.llm import get_provider
        p = get_provider()
        return p if p.is_available() else None
    except Exception:
        return None


# --- the answer -------------------------------------------------------------------------------------

def _citation(p: dict, question: str) -> dict:
    return {"guide_id": p["guide_id"], "guide_title": p["guide_title"], "version": p.get("version"),
            "clause": p.get("clause"), "page": p["page"], "printed_page": p.get("printed_page"),
            "quote": p["text"] if p.get("kind") == "table" else best_sentences(p["text"], question),
            "superseded": p.get("superseded", False), "kind": p.get("kind", "text"), "scope": p.get("scope"),
            "area": p.get("area")}


def _result(status: str, answer_md: str, trail: dict, citations=None, conflicts=None, source="none") -> dict:
    return {"status": status, "answer_md": answer_md, "citations": citations or [], "conflicts": conflicts or [],
            "source": source, "trail": trail}


def answer(question: str, scope_guide_ids: list[str] | None = None, history: list[str] | None = None,
           *, index=None, embedder=None, provider=..., timeout_s: float = LLM_TIMEOUT_S) -> dict:
    """{status: answered|not_found|out_of_scope, answer_md, citations, conflicts, source, trail}.
    `history`: the user's previous questions in this conversation (text only, used for this request only).
    `provider`: ... = the configured one when available; None = extractive only."""
    from app.ingest.versioning import load_registry
    from app.rag.hybrid import search
    from app.rag.store import get_index
    from app.rag.versions import searchable_guides, version_info

    question = re.sub(r"\s+", " ", question).strip()
    history = [h.strip()[:MAX_QUESTION] for h in (history or []) if h and h.strip()][-MAX_HISTORY:]
    steps: list[str] = []
    trail = {"guides_searched": 0, "passages_found": 0, "latest_version_checked": False, "steps": steps}

    toks = set(tokens(question))
    if toks and toks <= GREETINGS | {"عليكم", "ورحمه", "الله", "خير", "نور"}:
        steps.append("تحية: لا حاجة للبحث في الأدلة.")
        return _result("answered", GREETING, trail, source="faq")

    faq = platform_answer(question)
    if faq:
        steps.append("سؤال عن استخدام المنصة: الإجابة من دليل الاستخدام الثابت، دون بحث في الأدلة.")
        return _result("answered", faq["answer"].strip(), trail, source="faq")

    guides = {g.guide_id: g for g in load_registry()}
    info = version_info()
    idx = index or get_index()
    indexed = set(idx.guides())
    if scope_guide_ids:
        scope = [g for g in scope_guide_ids if g in guides]
        steps.append(f"النطاق: {len(scope)} دليل اختاره المستخدم.")
    else:
        scope = searchable_guides(info)
        steps.append("النطاق: كل الأدلة بآخر نسخة؛ النسخ المستبدلة مستبعدة إلا ما زال محرك القواعد يعتمده.")
    trail["guides_searched"] = len(set(scope) & indexed)
    trail["latest_version_checked"] = not scope_guide_ids or not any(info.get(g, {}).get("superseded") for g in scope)

    terms = _content(question)
    query = question
    if history and len(terms) < 3:  # a follow-up («وللتجاري؟»): the previous question gives the subject
        query = f"{history[-1]} {question}"
        terms = _content(query)
        steps.append("سؤال متابعة: أُضيف السؤال السابق إلى كلمات البحث.")

    hits = []
    all_hits = search(query, scope or None, k=SEARCH_K, index=idx, embedder=embedder)
    for h in all_hits:
        if h["kind"] == "table" or is_toc(h["text"]):  # a page known only from a table comes in with the tables below
            continue
        g = guides.get(h["guide_id"])
        h["guide_title"] = (g.short_name or g.name) if g else h["guide_id"]
        h["scope"], h["area"] = (g.scope.value, g.area) if g else (None, None)
        h["superseded"] = bool(info.get(h["guide_id"], {}).get("superseded"))
        h["support"] = support(terms, h["text"])
        hits.append(h)
    best = max((h["support"] for h in hits), default=0.0)
    domain = has_domain_word(query)
    steps.append(f"البحث: {len(hits)} مقطعاً مرشحاً؛ أعلى تغطية لكلمات السؤال {best:.0%}.")

    if not domain and best < NO_DOMAIN_SUPPORT:
        steps.append(f"خارج النطاق: لا كلمة عمرانية في السؤال، ولا مقطع يحمل {NO_DOMAIN_SUPPORT:.0%} من كلماته على الأقل.")
        return _result("out_of_scope", OUT_OF_SCOPE, trail)

    passages = sorted([h for h in hits if h["support"] >= SUPPORT_MIN],
                      key=lambda h: (-h["support"], -h["score"]))[:LLM_PASSAGES]

    metrics = topics_of(query)
    current_tables = [g for g in scope if info.get(g, {}).get("in_use")]
    if not scope_guide_ids:
        # «found»: the guide of the best result, and special codes whose own text matched. A guide of another
        # activity further down the results (a fuel station, for a question on flats) is not about the question.
        found = {h["guide_id"] for h in all_hits[:1]} | {
            h["guide_id"] for h in hits if h["scope"] == "special" and (h["bm25_rank"] or h["dense_rank"])}
        current_tables = tables_for(query, current_tables, guides, found, [h["guide_id"] for h in all_hits[:3]])
    facts = question_inputs(query)
    if facts:
        steps.append("معطيات من السؤال لشروط الجداول: " + "، ".join(f"{k}={v}" for k, v in facts.items()) + ".")
    conflicts = conflicts_for(metrics, current_tables, guides, facts) if metrics else []
    tables = table_passages(metrics, current_tables, guides, facts, all_hits, query) if metrics else []
    if tables:
        for t in tables:
            t["superseded"] = bool(info.get(t["guide_id"], {}).get("superseded"))
        steps.append(f"جداول الاشتراطات الموثقة: {len(tables)} من السجلات عن {'، '.join(TOPICS[m][0] for m in metrics)}.")
        passages = tables + passages[:LLM_PASSAGES - min(len(tables), 3)]
    trail["passages_found"] = len(passages)
    newer = sorted({p["guide_title"] for p in passages if p.get("superseded")})
    if newer:
        steps.append("نسخة أحدث مسجلة لـ: " + "، ".join(newer) + "؛ لم تُوثق بعد، فبقيت النسخة المعتمدة في الإجابة.")
    if conflicts:
        steps.append(f"تعارض: {len(conflicts)} اشتراط تختلف قيمته بين الأدلة؛ أُحيل للجهة المختصة دون ترجيح.")

    if not passages and not conflicts:
        steps.append(f"لا يوجد مقطع يحمل نصف كلمات السؤال على الأقل (الحد {SUPPORT_MIN:.0%}): لم أجد، ولا أخمّن.")
        return _result("not_found", NOT_FOUND, trail)

    # --- generation, checked; else extractive
    prov = _provider() if provider is ... else provider
    if prov is not None and passages:
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            ans = pool.submit(_llm, prov, question, passages, history[-2:]).result(timeout=timeout_s)
            why = check_llm(ans, passages, question)
        except FutureTimeout:
            ans, why = None, f"تجاوز النموذج {timeout_s:g} ثانية"
        except Exception as e:  # provider down, quota, bad key
            ans, why = None, f"تعذّر الاتصال بالنموذج ({type(e).__name__})"
        finally:
            pool.shutdown(wait=False)
        name = getattr(prov, "name", "llm")
        if why is None and ans is not None and not ans.found and not conflicts:
            steps.append(f"النموذج ({name}) قرأ المقاطع ولم يجد فيها جواباً: لم أجد، ولا أخمّن.")
            return _result("not_found", NOT_FOUND, trail)
        if why is None and ans is not None and ans.found:
            used = sorted({c for s in ans.sentences for c in s.cites})
            renum = {c: i for i, c in enumerate(used, start=1)}
            citations = [_citation(passages[c - 1], question) for c in used]
            md = " ".join(f"{s.text.strip()} " + "".join(f"[{renum[c]}]" for c in sorted(set(s.cites)))
                          for s in ans.sentences)
            steps.append(f"الصياغة: {name}، من المقاطع المسترجعة فقط؛ تحققت من أن كل جملة موثقة وكل رقم "
                         "موجود في مقطعها.")
            note = coverage_note(question, [passages[c - 1] for c in used])
            if note:
                md = f"{md.strip()}\n\n{note}"
                steps.append("السؤال عن فئة مبانٍ لا تذكرها النصوص الموجودة: أُضيف تنبيه ولم يُعمَّم الحكم.")
            return _result("answered", md.strip(), trail, citations, conflicts, source="llm")
        if why:
            steps.append(f"رُفضت صياغة النموذج ({why})، فعُرضت نصوص الأدلة نفسها.")
    else:
        steps.append("الصياغة: نصوص الأدلة نفسها (لا يوجد نموذج متاح أو الوضع غير متصل).")

    quoted = sorted(passages, key=lambda h: (h.get("text_quality") == "garbled", -h["support"], -h["score"]))[:QUOTED]
    citations = [_citation(p, question) for p in quoted]
    if conflicts:
        lead = "تختلف الأدلة في هذا الاشتراط، والقيم موضحة أدناه مع مصادرها. " + REFER
    else:
        n = len({c["guide_id"] for c in citations})
        where = "الدليل" if n == 1 else "دليلين" if n == 2 else f"{n} أدلة"
        lead = f"هذا ما ورد في {where} حول سؤالك، بنصه:"
    body = "\n\n".join(f"> {c['quote']} [{i}]" for i, c in enumerate(citations, start=1))
    note = coverage_note(question, quoted)
    if note:
        body = f"{body}\n\n{note}"
        steps.append("السؤال عن فئة مبانٍ لا تذكرها النصوص الموجودة: أُضيف تنبيه ولم يُعمَّم الحكم.")
    return _result("answered", f"{lead}\n\n{body}".strip(), trail, citations, conflicts, source="extractive")
