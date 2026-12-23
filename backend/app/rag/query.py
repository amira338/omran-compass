"""From an everyday question to search words, and from search words to the guides named after them.

People ask in Saudi dialect («وين يوقف الزباين عند المحل؟»); the guides are written in formal Arabic
(«مواقف السيارات للمحلات التجارية»). Two small, explicit steps bridge that gap, with no language model:

- expand(): drop question and filler words, and add the formal word next to a dialect or singular word
  (the original word stays, so nothing the user typed is lost).
- title_matches(): the guides whose title carries the search words. Municipal guides are named after the
  activity they govern (المصانع، محطات الوقود، البقالات), so a title match is a strong signal even when the
  guide's pages are scanned images with no text to search.
"""
import re
from functools import lru_cache

from app.rag.chunking import tokens

# question words and fillers that carry no subject
FILLER = {
    "وين", "فين", "كيف", "كم", "وش", "ايش", "شو", "ليش", "متى", "هل", "ابي", "ابغى", "ابغي", "ابغا", "اقدر",
    "عشان", "علشان", "ممكن", "يعني", "لازم", "ابى", "نبي", "ودي", "المطلوب", "مطلوب", "عند", "شي", "حق",
}

# dialect or singular word (folded, as tokens() gives it) -> formal words the guides use
SYNONYMS = {
    "يوقف": "مواقف السيارات وقوف", "يوقفون": "مواقف السيارات وقوف", "اوقف": "مواقف السيارات وقوف",
    "وقوف": "مواقف السيارات",
    "باركن": "مواقف السيارات", "موقف": "مواقف",
    "زباين": "العملاء المرتادين", "زبائن": "العملاء المرتادين", "زبون": "العملاء",
    "محل": "المحلات التجارية", "دكان": "المحلات التجارية",
    "بيت": "المسكن سكني", "فلتي": "فيلا سكنية", "فله": "فيلا", "فيله": "فيلا", "شقه": "الشقق سكنية",
    "دور": "الأدوار الطوابق", "طابق": "الأدوار الطوابق",
    "دخان": "التبغ", "سجاير": "التبغ", "سجائر": "التبغ",
    "بنزين": "الوقود", "محطه": "محطات",
    "شارع": "الارتداد الشارع",
    "مقاس": "أبعاد", "مقاسها": "أبعاد", "مقاسه": "أبعاد",
    "افتح": "ترخيص", "فتح": "ترخيص",
    "برج": "الأبراج", "مصنع": "المصانع", "مطعم": "المطاعم", "مستودع": "المستودعات", "مخزن": "المستودعات",
    "بقاله": "البقالات التموينات", "صيدليه": "الصيدليات", "ورشه": "الورش", "مدرسه": "المدارس",
    "مسجد": "المساجد", "فندق": "الفنادق", "مستشفى": "المستشفيات", "لوحه": "اللوحات",
    "معاق": "ذوي الإعاقة", "اعاقه": "الإعاقة",
}

TITLE_MIN = 0.5  # share of the search words a title must carry to count as a match


def expand(query: str) -> str:
    """The query without question / filler words, each dialect or singular word followed by its formal form."""
    out = []
    for raw in re.findall(r"\S+", query):
        toks = tokens(raw)
        if toks and all(t in FILLER for t in toks):
            continue
        out.append(raw.strip("؟?!.,،"))
        out += [SYNONYMS[t] for t in toks if t in SYNONYMS]
    return " ".join(w for w in out if w) or query


@lru_cache(maxsize=4)
def _titles(registry_signature: str) -> dict[str, set[str]]:
    from app.ingest.versioning import load_registry
    return {g.guide_id: set(tokens(f"{g.name} {g.short_name or ''}")) for g in load_registry()}


def _signature() -> str:
    from app.core.config import settings
    st = settings.guides_registry.stat()
    return f"{st.st_size}:{st.st_mtime_ns}"


def title_words() -> dict[str, set[str]]:
    """guide -> the words of its title."""
    return _titles(_signature())


def title_matches(query: str, guide_ids: list[str] | None = None, top: int = 3) -> list[tuple[str, float]]:
    """Guides whose title carries at least half of the (expanded) query words, best first."""
    original = [t for t in tokens(query) if t not in FILLER]
    if not original:
        return []
    expanded = set(tokens(expand(query)))
    allowed = set(guide_ids) if guide_ids else None
    scored = []
    for gid, title in _titles(_signature()).items():
        if allowed is not None and gid not in allowed:
            continue
        # a query word counts when the title has it or one of the formal words it expands to
        hit = sum(1 for t in original if t in title or (t in SYNONYMS and set(tokens(SYNONYMS[t])) & title))
        score = hit / len(original)
        if score >= TITLE_MIN and expanded & title:
            scored.append((gid, round(score, 3)))
    scored.sort(key=lambda x: (-x[1], len(_titles(_signature())[x[0]]), x[0]))  # shorter title = more specific
    return scored[:top]
