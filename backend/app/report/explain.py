"""Short plain-Arabic explanations of check results (2-3 sentences each).

Two ways, the verdict is never touched by either:
  template  fixed sentences built from the result itself (default, and the fallback that always works)
  llm       the configured provider (app/llm) rewrites the same facts more naturally

Privacy: the LLM sees only metric names, numbers, statuses, guide names/articles/pages and the public
clause text. Never the parcel geometry, coordinates, district or anything about the user.
Every LLM sentence is checked: if it contradicts the status, carries a number that is not in its input,
or is too long, it is thrown away and the template is used.
"""
from __future__ import annotations

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from pydantic import BaseModel

from app.llm.usage import cache_key, explanation_cache, metered_structured, meter

SOURCE_TEMPLATE, SOURCE_LLM = "template", "llm"
SOURCE_AR = {SOURCE_TEMPLATE: "شرح من قالب", SOURCE_LLM: "شرح آلي"}
MAX_CHARS = 420
LLM_TIMEOUT_S = 40  # the main model may answer 503/504 after ~15 s; the lite fallback then needs time too
CLAUSE_CHARS = 600

# what may stand before a verdict word without it stating a verdict: a negation («لا يتجاوز»), or a
# purpose or condition («حتى يحقق الحد»، «لكي يستوفي»، «يجب ألا يتجاوز») as in advice
_NOT_A_VERDICT = "".join(f"(?<!{w} )" for w in ("لا", "ألا", "غير", "حتى", "لكي", "كي", "أن", "لم"))

# words that would state a different verdict than the one the rules gave
_CONTRADICTS = {
    "compliant": ["متعارض", "يخالف", "مخالف", "مخالفة", "تجاوز", "يتجاوز", "غير مؤكد", "لا يحقق", "لا يستوفي"],
    "conflict": ["متوافق", "مطابق", "يستوفي", "يحقق", "غير مؤكد", "لا توجد مخالفة"],
    "uncertain": ["متوافق", "متعارض", "مطابق", "يستوفي"],
}


def fmt(v) -> str:
    return "—" if v is None else f"{round(float(v), 2):g}"


def _limit_words(op: str | None, value, unit: str) -> str:
    word = {"<=": "لا يزيد على", ">=": "لا يقل عن"}.get(op or "", "يساوي")
    return f"{word} {fmt(value)}{(' ' + unit) if unit else ''}"


def _cite(s: dict) -> str:
    return f"{s['guide_name']} ({s['article']}، ص{s.get('printed_page') or s['page']})"


def _authorities(r: dict) -> str:
    names = list(dict.fromkeys(s.get("issuing_authority") for s in r["sources"] if s.get("issuing_authority")))
    return "، ".join(names) or "الجهة المختصة"


# --- templates -------------------------------------------------------------------------------

def template(r: dict) -> str:
    """Two or three fixed sentences from the result's own fields."""
    unit = r["unit"] or ""
    u = f" {unit}" if unit else ""
    label, v = r["label"], r["project_value"]
    srcs = [s for s in r["sources"] if s.get("value") is not None] or r["sources"]
    bind = next((s for s in srcs if s.get("value") == r["limit"]), srcs[0] if srcs else None)
    rule = (f"يشترط {_cite(bind)} أن يكون {label} {_limit_words(r['operator'], r['limit'], unit)}."
            if bind and r["limit"] is not None else f"لا يحدد الدليل قيمة رقمية مباشرة لـ{label} هنا.")

    if r["status"] == "compliant":
        return f"{rule} قيمة مشروعك {fmt(v)}{u} تحقق ذلك بهامش {fmt(r['margin'])}{u}. لا يلزم أي إجراء في هذا البند."
    if r["status"] == "conflict":
        gap = {">=": "أقل من الحد الأدنى", "<=": "أعلى من الحد الأقصى"}.get(r["operator"] or "", "خارج هذا الحد")
        return (f"{rule} قيمة مشروعك {fmt(v)}{u} {gap} بفارق {fmt(abs(r['margin'] or 0))}{u}. "
                f"عدّل {label} في التصميم، أو راجع {_authorities(r)} إن كان لديك استثناء.")
    # uncertain
    if v is None:
        return (f"{rule} لم تُدخل قيمة {label} في بيانات مشروعك، فلا يمكن الحكم على هذا البند. "
                f"أضف القيمة ثم أعد الفحص.")
    return (f"{rule} قيمة مشروعك {fmt(v)}{u}، لكن الحكم هنا غير محسوم: الأدلة تختلف أو انطباقها على قطعتك غير مؤكد. "
            f"يُحال للجهة المختصة ({_authorities(r)}) ولا يختار التقرير بين الأدلة.")


# --- LLM -------------------------------------------------------------------------------------

SYSTEM = """أنت تكتب شرحًا قصيرًا بالعربية البسيطة لنتائج فحص مشروع بناء مقابل اشتراطات عمرانية في الرياض.
القواعد إلزامية:
- الحكم (الحالة) محسوم مسبقًا بقواعد ثابتة. لا تغيّره ولا تشكك فيه ولا تقترح حكمًا آخر.
- لا تخترع اشتراطًا ولا رقمًا. استعمل فقط الأرقام الموجودة في بيانات البند وفي نص المادة.
- لكل بند جملتان أو ثلاث: ماذا يشترط الدليل، كيف يقارن مشروعك به، وماذا يفعل المستخدم أو لمن يُحال.
- إذا كانت الحالة «غير مؤكد» فقل إنه يُحال للجهة المختصة، ولا تحسم بين الأدلة.
- اكتب الأرقام بالأرقام اللاتينية كما وردت. لا تكتب مقدمات ولا خاتمة.
أعد JSON فقط بالشكل: {"items": [{"metric": "...", "text": "..."}]}"""


class _Item(BaseModel):
    metric: str
    text: str


class _Answer(BaseModel):
    items: list[_Item]


# results about the parcel itself: worded by the templates only, the model never sees them
_PARCEL = {"parcel_area_m2"}

# the project's own entries a result is computed from (the LLM may mention them: «8 مواقف لـ6 وحدات»)
_INPUTS = {"parking_per_unit": {"parking_spaces": "عدد المواقف", "units_count": "عدد الوحدات"}}


def project_inputs(metric: str, project) -> dict | None:
    """The entries of `project` (ProjectInput or dict) that `metric` is computed from, or None."""
    keys = _INPUTS.get(metric)
    if not keys or project is None:
        return None
    get = project.get if isinstance(project, dict) else lambda k: getattr(project, k, None)
    vals = {k: get(k) for k in keys}
    return vals if all(v is not None for v in vals.values()) else None


def llm_facts(r: dict, quote: dict | None, inputs: dict | None = None) -> dict:
    """Exactly what the LLM may see about one result. Nothing about the parcel or the user's identity:
    only the project's own numbers this result is about."""
    clause = None
    if quote and quote.get("text_quality", "ok") == "ok":
        clause = quote["text"][:CLAUSE_CHARS]
    extra = {"project_inputs": inputs} if inputs else {}
    return {**extra,
        "metric": r["metric"], "label": r["label"], "unit": r["unit"],
        "status": r["status_ar"], "project_value": r["project_value"], "limit": r["limit"],
        "operator": r["operator"], "margin": r["margin"],
        "requirements": [{"guide": s["guide_name"], "article": s["article"], "page": s.get("printed_page") or s["page"],
                          "value": s["value"], "operator": s["operator"], "applies_certainly": s["applies_certainly"]}
                         for s in r["sources"]],
        "clause_text": clause,
    }


_NUM = re.compile(r"\d+(?:[.,٫]\d+)?")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _numbers(text: str) -> set[str]:
    out = set()
    for n in _NUM.findall(text.translate(_AR_DIGITS)):
        n = n.replace(",", ".").replace("٫", ".")
        out.add(f"{float(n):g}")
    return out


def _variants(v: float) -> set[str]:
    """The ways a writer may put one computed number: as is, rounded to 0-2 decimals, or a ratio as a percent."""
    v = abs(float(v))
    out = {f"{round(v, d):g}" for d in (0, 1, 2)}
    if v <= 1:  # 0.11 -> «11%»
        out |= {f"{round(100 * v, d):g}" for d in (0, 1)}
    return out


def allowed_numbers(r: dict, facts: dict) -> set[str]:
    """Every number a correct explanation may contain: those in the facts as given, plus what follows from
    them by plain arithmetic (the project value rounded, the difference, the difference as a share of the
    limit, and for counts the total the limit asks for and the shortfall). The guide's limit is taken only
    as written, never rounded («1.5» must not become «2»), so a guide value not in the facts stays refused."""
    allowed = _numbers(json.dumps(facts, ensure_ascii=False))
    v, lim, m = r.get("project_value"), r.get("limit"), r.get("margin")
    nums = [x for x in (v, m) if x is not None]
    if v is not None and lim is not None:
        nums.append(v - lim)
        if lim:
            nums.append((v - lim) / lim)  # «أقل بنسبة 11%»
    inputs = facts.get("project_inputs") or {}
    units, spaces = inputs.get("units_count"), inputs.get("parking_spaces")
    if units and spaces is not None and lim is not None:  # 1.5 x 6 units = 9 spaces, 1 short
        need = lim * units
        nums += [need, math.ceil(need) - spaces, need - spaces]
    for x in nums:
        allowed |= _variants(x)
    return allowed


def check_llm_text(text: str, r: dict, facts: dict) -> str | None:
    """None when the text is acceptable, else why it was rejected."""
    t = text.strip()
    if not t:
        return "نص فارغ"
    if len(t) > MAX_CHARS:
        return "أطول من المسموح"
    for w in _CONTRADICTS.get(r["status"], []):
        # a negated word says the same as the verdict («لا يتجاوز» in a compliant item, «غير مطابق» in a conflict)
        neg = "" if w.startswith(("لا ", "غير ")) else _NOT_A_VERDICT
        if re.search(neg + r"(?<![\u0600-\u06FF])" + re.escape(w), t):  # whole word start: «ليحقق» is not «يحقق»
            return f"يناقض الحكم («{w}»)"
    extra = _numbers(t) - allowed_numbers(r, facts)
    if extra:
        return f"أرقام ليست في المدخلات: {sorted(extra)}"
    return None


def _prompt(facts: list[dict]) -> str:
    return "بيانات البنود:\n" + json.dumps(facts, ensure_ascii=False, indent=1)


def _key(provider, prompt: str) -> str:
    return cache_key(getattr(provider, "name", "llm"), str(getattr(provider, "model", "")), SYSTEM, prompt)


def _ask(provider, facts: list[dict]) -> dict[str, str]:
    prompt = _prompt(facts)
    ans = metered_structured(provider, "explain", SYSTEM, prompt, _Answer, max_tokens=1500)
    got = {i.metric: i.text for i in ans.items} if ans else {}
    if got:  # same facts -> same answer: the next identical check costs no tokens
        explanation_cache.put(_key(provider, prompt), got)
    return got


def explain(results: list[dict], quotes: dict[str, dict | None], provider=None,
            timeout_s: float = LLM_TIMEOUT_S, project=None) -> tuple[dict[str, dict], list[str]]:
    """{metric: {"text", "source", "source_ar"}} for every result, and audit lines.
    `provider` None or unavailable: templates only. `project` (ProjectInput or dict) adds the entries a
    result is computed from, so the explanation may name them."""
    out = {r["metric"]: {"text": template(r), "source": SOURCE_TEMPLATE, "source_ar": SOURCE_AR[SOURCE_TEMPLATE]}
           for r in results}
    if provider is None:
        return out, ["الشرح: قوالب ثابتة (لا يوجد مزوّد ذكاء اصطناعي متاح)."]
    facts = {r["metric"]: llm_facts(r, quotes.get(r["metric"]), project_inputs(r["metric"], project))
             for r in results if r["metric"] not in _PARCEL}
    cached = explanation_cache.get(_key(provider, _prompt(list(facts.values()))))
    if cached is not None:
        got = cached
        meter.record(provider=getattr(provider, "name", "llm"), model=getattr(provider, "model", None),
                     purpose="explain", input_tokens=0, output_tokens=0, cached=True)
    else:
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            got = pool.submit(_ask, provider, list(facts.values())).result(timeout=timeout_s)
        except FutureTimeout:
            return out, [f"الشرح الآلي تجاوز {timeout_s:g} ثانية، فاستُخدمت القوالب."]
        except Exception as e:  # provider down, quota, bad key...
            return out, [f"تعذّر الشرح الآلي ({type(e).__name__})، فاستُخدمت القوالب."]
        finally:
            pool.shutdown(wait=False)

    audit, used = [], 0
    for r in results:
        m = r["metric"]
        if m not in facts:
            continue
        text = got.get(m)
        if text is None:
            audit.append(f"{r['label']}: لم يُرجع النموذج شرحًا، فاستُخدم القالب.")
            continue
        why = check_llm_text(text, r, facts[m])
        if why:
            audit.append(f"{r['label']}: رُفض الشرح الآلي ({why})، فاستُخدم القالب.")
            print(f"explain: {m} rejected: {why}", flush=True)  # the reason only, into logs/backend.log
            continue
        out[m] = {"text": text.strip(), "source": SOURCE_LLM, "source_ar": SOURCE_AR[SOURCE_LLM]}
        used += 1
    audit.insert(0, f"الشرح: {getattr(provider, 'name', 'llm')} لـ{used} من {len(results)} بند، والباقي من القوالب."
                    + (" (من الذاكرة المؤقتة، بلا استدعاء جديد للنموذج)" if cached is not None else ""))
    return out, audit
