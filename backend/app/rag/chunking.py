"""Split guide pages into chunks that keep where they came from (guide, version, page, clause).

Pure functions, no model and no I/O, so they are cheap to test.
"""
import re
from dataclasses import asdict, dataclass

from app.ingest.normalize import garbled_ratio, normalize
from app.rag.letters import repair

MIN_CHARS, MAX_CHARS, OVERLAP = 150, 800, 120
TARGET = 650  # window size when a page has no clause headings
EMPTY_PAGE_CHARS = 40  # fewer extractable characters than this: the page is an image (scanned) or blank
GARBLED = 0.8  # garbled_ratio above this: the PDF font map is broken, the text is not readable as is

# clause / article headings, checked on normalized lines (Arabic-Indic digits already folded to 0-9)
_HEADINGS = [
    re.compile(r"^\s*(المادة\s+(?:\d+|[؀-ۿ]+))"),  # المادة 12 / المادة الثالثة
    re.compile(r"^\s*(البند\s+\d+(?:[-.]\d+)*)"),           # البند 2-4
    re.compile(r"^\s*(\d+(?:-\d+){1,3})\s+[؀-ۿ]"),  # 2-4 العمائر السكنية ...
]
_PRINTED = [re.compile(r"رقم الصفحة\s*(\d{1,3})"), re.compile(r"صفحة\s*(\d{1,3})")]


@dataclass
class Chunk:
    guide_id: str
    version: str
    page: int  # PDF page index, 1-based
    printed_page: int | None
    clause: str | None
    text: str
    n: int  # position on the page
    text_quality: str  # "ok" or "garbled"
    url: str | None = None

    @property
    def id(self) -> str:
        return f"{self.guide_id}:{self.page}:{self.n}"

    def metadata(self) -> dict:
        """Chroma metadata: no None values allowed."""
        return {k: v for k, v in asdict(self).items() if k != "text" and v is not None}


def printed_page(raw: str, pdf_page: int) -> int | None:
    """The page number printed on the page, when it can be read and is close to the PDF index."""
    t = normalize(raw)
    for rx in _PRINTED:
        m = rx.search(t)
        if m:
            return int(m.group(1))
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    for line in lines[:2] + lines[-2:]:
        if re.fullmatch(r"\d{1,3}", line) and abs(int(line) - pdf_page) <= 6:
            return int(line)
    return None


def clause_of(line: str) -> str | None:
    for rx in _HEADINGS:
        m = rx.match(line)
        if m:
            h = m.group(1).strip()
            return h if not h[0].isdigit() else f"البند {h}"
    return None


def _windows(text: str) -> list[str]:
    out, i = [], 0
    while i < len(text):
        end = min(len(text), i + TARGET)
        if end < len(text):  # end at a sentence or word break when possible
            cut = max(text.rfind(".", i + TARGET // 2, end), text.rfind("\n", i + TARGET // 2, end))
            end = cut + 1 if cut > 0 else (text.rfind(" ", i + TARGET // 2, end) + 1 or end)
        out.append(text[i:end].strip())
        if end >= len(text):
            break
        i = max(end - OVERLAP, i + 1)
    return [w for w in out if w]


def page_status(raw: str) -> str:
    """ok / empty (no text layer: scanned image or blank) / garbled (broken font map)."""
    if len(re.sub(r"\s+", "", raw)) < EMPTY_PAGE_CHARS:
        return "empty"
    return "garbled" if garbled_ratio(raw) > GARBLED else "ok"


def chunk_page(raw: str, *, guide_id: str, version: str, page: int, url: str | None = None) -> list[Chunk]:
    """Chunks of one page: by clause heading when the page has some, else overlapping windows."""
    status = page_status(raw)
    if status == "empty":
        return []
    text = normalize(raw)
    printed = printed_page(raw, page)
    sections: list[tuple[str | None, str]] = []
    current, buf = None, []
    for line in text.splitlines():
        c = clause_of(line)
        if c and buf:
            sections.append((current, "\n".join(buf)))
            buf = []
        if c:
            current = c
        if line.strip():
            buf.append(line.strip())
    if buf:
        sections.append((current, "\n".join(buf)))

    # merge sections too short to stand alone into the next one
    merged: list[tuple[str | None, str]] = []
    for clause, body in sections:
        if merged and len(merged[-1][1]) < MIN_CHARS:
            pc, pb = merged.pop()
            merged.append((pc or clause, pb + "\n" + body))
        else:
            merged.append((clause, body))

    pieces = [(clause, w) for clause, body in merged
              for w in (_windows(body) if len(body) > MAX_CHARS else [body])]
    return [Chunk(guide_id=guide_id, version=version, page=page, printed_page=printed, clause=clause,
                  text=body, n=i, text_quality=status, url=url) for i, (clause, body) in enumerate(pieces)]


def embedding_text(title: str, text: str) -> str:
    """What is embedded for a passage: its guide's title first, so a rule that never repeats the activity
    («المساحة لا تقل عن 24 م2») is still near a question naming it, then the text with reversed letters repaired."""
    return f"{title}\n{repair(text)}"


# --- table of contents ------------------------------------------------------------------------
_LEADER = re.compile(r"[\ufffd.…·_\u0640-]{4,}")  # dot leaders (or the unreadable glyphs some PDFs give for them)
_TOC_WORDS = ("المحتويات", "الفهرس", "فهرس")


def is_toc(text: str) -> bool:
    """A table-of-contents chunk: several dot-leader runs, or a contents heading over mostly page-number lines.
    Such chunks name every topic in the guide, so they match many queries without answering any."""
    if len(_LEADER.findall(text)) >= 3:
        return True
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines or not any(w in text for w in _TOC_WORDS):
        return False
    numeric = sum(1 for l in lines if re.fullmatch(r"[\d\s.\-]{1,8}", l) or re.search(r"\s\d{1,3}$", l))
    return numeric / len(lines) >= 0.4


# --- words for BM25 --------------------------------------------------------------------------

_DIACRITICS = re.compile(r"[ً-ْٰ]")
_STOP = {"في", "من", "على", "إلى", "الى", "عن", "أن", "ان", "أو", "او", "و", "ما", "لا", "مع", "هذا", "هذه",
         "التي", "الذي", "كل", "أي", "اي", "ذلك", "تلك", "هو", "هي", "يجب", "يتم", "عند", "بعد", "قبل", "ثم"}


def tokens(text: str) -> list[str]:
    """Normalized word forms: reversed ligatures repaired (letters.py), no diacritics, unified alef/ya/ta marbuta, the article «ال» and «و» stripped."""
    t = repair(_DIACRITICS.sub("", normalize(text)))
    t = re.sub("[إأآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = re.sub("[\u060C\u061B\u061F\u066A-\u066D\u06D4]", " ", t)  # Arabic comma, semicolon, question mark, etc.:
    # they sit inside the Arabic block, so without this «المحل؟» would be the word «محل؟»
    out = []
    for w in re.findall(r"[؀-ۿ]+|\d+(?:\.\d+)?|[A-Za-z]+\d*(?:\.\d+)?", t.lower()):
        if w in _STOP:
            continue
        for pre in ("وال", "بال", "كال", "فال", "لل", "ال"):
            if w.startswith(pre) and len(w) - len(pre) >= 3:
                w = w[len(pre):]
                break
        out.append(w)
    return out
