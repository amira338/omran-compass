"""Where exactly the answer is on a page: the guide's own sentence(s), and their boxes on the page image.

Extractive only: the answer is one to three units of the page text exactly as extracted (a sentence, or a
table row), never generated or rephrased. Each page is read word by word (PyMuPDF), so every character of
the shown text belongs to a word with a known rectangle on the page; the boxes drawn on the image are the
rectangles of the words of the answer.
"""
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.ingest.normalize import normalize
from app.rag.chunking import page_status, printed_page, tokens

MAX_UNIT = 220  # characters: a unit is closed here even without sentence punctuation
ANSWER_MAX = 3
ANSWER_SHARE = 0.6  # a further unit joins the answer when it scores at least this share of the best one
NUMBER_BONUS = 1.25  # requirements are numbers: units with a figure rank a little higher
TABLE_BONUS = 1.5  # a table row states its figure without repeating the table's subject, so it matches
# fewer query words than a sentence saying the same thing
_END = re.compile(r"[.:؛!؟]\s*$|^\s*[.:؛!؟]")  # sentence end (RTL extraction can put the full stop first)


# --- folding and marks (shared with the guide page) ------------------------------------------------

_DIACRITICS = re.compile(r"[ً-ٰٟـ]")
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})


def fold_with_map(text: str) -> tuple[str, list[int]]:
    """Text folded for matching (no diacritics or tatweel, one alef / ya / ha form, lower case),
    with the position in `text` of every folded character, so matches map back onto the shown text."""
    chars, where = [], []
    for i, ch in enumerate(text):
        if _DIACRITICS.match(ch):
            continue
        chars.append(ch.translate(_FOLD).lower())
        where.append(i)
    return "".join(chars), where


def query_terms(q: str, expand_dialect: bool = False) -> list[str]:
    """Words to look for: folded, the article «ال» and a leading «و» dropped, so «والارتدادات» finds «ارتدادات».
    With expand_dialect, question words go and the formal words of dialect words are added (app/rag/query.py)."""
    if expand_dialect:
        from app.rag.query import FILLER, expand
        q = " ".join(w for w in expand(q).split() if tokens(w) and not all(t in FILLER for t in tokens(w)))
    folded, _ = fold_with_map(normalize(q))
    out = []
    for w in re.findall(r"[ء-ي]+|[A-Za-z0-9.]+", folded):
        for pre in ("وال", "بال", "لل", "ال"):
            if w.startswith(pre) and len(w) - len(pre) >= 3:
                w = w[len(pre):]
                break
        if len(w) >= 2 and w not in out:
            out.append(w)
    return out


def find_marks(text: str, terms: list[str]) -> list[tuple[int, int]]:
    """[start, end) spans in `text` where any term occurs, sorted and non-overlapping."""
    if not terms:
        return []
    folded, where = fold_with_map(text)
    spans = []
    for t in terms:
        for m in re.finditer(re.escape(t), folded):
            spans.append((where[m.start()], where[m.end() - 1] + 1))
    spans.sort()
    merged: list[tuple[int, int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    return merged


# --- a page, word by word ------------------------------------------------------------------------

@dataclass
class Word:
    start: int
    end: int
    box: tuple[float, float, float, float]  # x0, y0, x1, y1 as fractions of the page width / height
    line: int


@dataclass
class Page:
    text: str
    words: list[Word] = field(default_factory=list)
    lines: list[tuple[int, int]] = field(default_factory=list)  # [start, end) of every line in text
    blocks: list[tuple[int, int]] = field(default_factory=list)  # [start, end) of every PDF text block (a paragraph, a table row)
    quality: str = "ok"  # ok / empty / garbled
    printed: int | None = None


_PRESENTATION = re.compile(r"[\uFB50-\uFDFF\uFE70-\uFEFF]")
_DIGITS_ONLY = re.compile(r"^[0-9\u0660-\u0669\u06F0-\u06F9]{2,}$")


def visual_order(raw_words: list[tuple]) -> bool:
    """Older PDFs store Arabic as presentation-form glyphs in visual order; their numbers come out reversed."""
    sample = "".join(w[4] for w in raw_words[:200])
    letters = len(re.findall(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]", sample))
    return letters > 0 and len(_PRESENTATION.findall(sample)) / letters > 0.5


def page_from_words(raw_words: list[tuple], width: float, height: float, raw_text: str = "", n: int = 1) -> Page:
    """Build the shown text from PyMuPDF words (x0, y0, x1, y1, word, block, line, n), normalized word by
    word, one text line per PDF line, keeping each word's span in the text and its box on the page."""
    parts: list[str] = []
    words: list[Word] = []
    lines: list[tuple[int, int]] = []
    blocks: list[tuple[int, int]] = []
    flip = visual_order(raw_words)
    at, key, line_start, block, block_start = 0, None, 0, None, 0
    for w in raw_words:
        word = w[4][::-1] if flip and _DIGITS_ONLY.match(w[4]) else w[4]  # ٠٠٠٣ -> ٣٠٠٠
        t = normalize(word).strip()
        if not t:
            continue
        k = (w[5], w[6])
        if key is not None:
            sep = " " if k == key else "\n"
            if sep == "\n":
                lines.append((line_start, at))
                line_start = at + 1
            if w[5] != block:
                blocks.append((block_start, at))
                block_start = at + 1
            parts.append(sep)
            at += 1
        key, block = k, w[5]
        box = (max(0.0, w[0] / width), max(0.0, w[1] / height), min(1.0, w[2] / width), min(1.0, w[3] / height))
        words.append(Word(at, at + len(t), box, len(lines)))
        parts.append(t)
        at += len(t)
    if key is not None:
        lines.append((line_start, at))
        blocks.append((block_start, at))
    text = "".join(parts)
    return Page(text=text, words=words, lines=lines, blocks=blocks, quality=page_status(raw_text or text),
                printed=printed_page(raw_text or text, n))


def page_from_text(text: str) -> Page:
    """A page from plain text (no PDF at hand): one PDF-like line per text line, one block per paragraph
    (blank line), word boxes laid out right to left. Used when only the indexed passage is available."""
    raw, block, line_no = [], 0, 0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if not line.strip():
            block += 1
            continue
        x = 0.95
        y = 0.1 + 0.8 * i / max(1, len(lines))
        for w in line.split():
            width = 0.012 * len(w)
            raw.append((x - width, y, x, y + 0.02, w, block, line_no, 0))
            x -= width + 0.005
        line_no += 1
    return page_from_words(raw, 1.0, 1.0, text)


@lru_cache(maxsize=256)
def read_page(path: str, signature: str, n: int) -> Page:
    """Page n of a PDF, word by word. Cached per file version and page."""
    import fitz

    with fitz.open(path) as doc:
        page = doc[n - 1]
        m = page.rotation_matrix
        raw = []
        for w in page.get_text("words", sort=False):
            r = fitz.Rect(w[:4]) * m  # word boxes are given unrotated
            raw.append((r.x0, r.y0, r.x1, r.y1, *w[4:]))
        return page_from_words(raw, page.rect.width, page.rect.height, page.get_text("text"), n)


def read_pdf_page(pdf: Path, n: int) -> Page:
    st = pdf.stat()
    return read_page(str(pdf), f"{st.st_size}:{int(st.st_mtime)}", n)


# --- the answer ----------------------------------------------------------------------------------

MARGIN = 0.07  # a unit entirely in the top or bottom 7% of the page is a running header / footer
CELL_GAP = 0.04  # a horizontal gap wider than this share of the page between two words of one line: table cells


def _is_table_row(page: Page, bs: int, be: int) -> bool:
    """A block whose words, projected on the horizontal axis, leave a hole wider than CELL_GAP: cells of a table
    row (the label and its figures may even sit on different lines of the block). Prose lines leave no hole."""
    spans = sorted((w.box[0], w.box[2]) for w in page.words if w.start >= bs and w.end <= be)
    if len(spans) < 2:
        return False
    reach = spans[0][1]
    for x0, x1 in spans[1:]:
        if x0 - reach > CELL_GAP:
            return True
        reach = max(reach, x1)
    return False


def units(page: Page) -> list[tuple[int, int]]:
    """Answer candidates: a table row on its own; prose blocks (a paragraph, or one line when the PDF makes
    each line a block) joined until sentence punctuation; a long block cut at its sentence ends."""
    out: list[tuple[int, int]] = []
    cur = None

    def margin(s: int, e: int) -> bool:
        ys = [(w.box[1], w.box[3]) for w in page.words if w.start >= s and w.end <= e]
        return bool(ys) and (max(y1 for _, y1 in ys) < MARGIN or min(y0 for y0, _ in ys) > 1 - MARGIN)

    def close():
        nonlocal cur
        if cur and page.text[cur[0]:cur[1]].strip() and not margin(*cur):
            out.append(cur)
        cur = None

    for bs, be in page.blocks or [(0, len(page.text))]:
        if not page.text[bs:be].strip():
            continue
        if _is_table_row(page, bs, be) and be - bs <= MAX_UNIT:
            close()
            if not margin(bs, be):
                out.append((bs, be))
            continue
        for s, e in page.lines:  # prose: line by line inside the block
            if s < bs or e > be or not page.text[s:e].strip():
                continue
            cur = (cur[0], e) if cur else (s, e)
            if _END.search(page.text[s:e]) or cur[1] - cur[0] >= MAX_UNIT:
                close()
    close()
    return out


def _squeezed(text: str) -> str:
    """Folded text without spaces: some PDFs split words with spaces («وق وف», «لك ل»)."""
    folded, _ = fold_with_map(normalize(text))
    return re.sub(r"\s+", "", folded)


def _matches(term: str, words: set[str], squeezed: str) -> bool:
    if term in words:
        return True
    return len(term) >= 3 and term in squeezed


def answer_spans(page: Page, query: str) -> list[dict]:
    """The 1-3 units of the page that best answer the query, in page order, each with a score."""
    from app.rag.query import FILLER, expand

    original = [t for t in tokens(query) if t not in FILLER]
    extra = [t for t in tokens(expand(query)) if t not in FILLER and t not in original]
    if not original and not extra:
        return []
    spans = units(page)
    bags = [set(tokens(page.text[s:e])) for s, e in spans]
    flat = [_squeezed(page.text[s:e]) for s, e in spans]
    n = len(spans) or 1

    def idf(t: str) -> float:
        df = sum(1 for b, f in zip(bags, flat) if _matches(t, b, f))
        return math.log(1 + n / (1 + df))

    weights = {t: idf(t) for t in original} | {t: 0.8 * idf(t) for t in extra}
    scored = []
    for (s, e), bag, sq in zip(spans, bags, flat):
        score = sum(w for t, w in weights.items() if _matches(t, bag, sq))
        if score <= 0:
            continue
        if re.search(r"\d", page.text[s:e]):
            score *= NUMBER_BONUS
        if _is_table_row(page, s, e):
            score *= TABLE_BONUS
        score /= 1 + max(0, len(bag) - 25) / 50
        scored.append((score, s, e))
    if not scored:
        return []
    scored.sort(key=lambda x: -x[0])
    best = scored[0][0]
    keep = [x for x in scored[:ANSWER_MAX] if x[0] >= ANSWER_SHARE * best]
    return [{"start": s, "end": e, "score": round(sc, 3)} for sc, s, e in sorted(keep, key=lambda x: x[1])]


def boxes(page: Page, spans: list[dict]) -> list[list[float]]:
    """One box per line of each answer span: the union of the boxes of its words, as page fractions."""
    out = []
    for sp in spans:
        by_line: dict[int, list[float]] = {}
        for w in page.words:
            if w.end > sp["start"] and w.start < sp["end"]:
                b = by_line.get(w.line)
                by_line[w.line] = list(w.box) if b is None else [min(b[0], w.box[0]), min(b[1], w.box[1]),
                                                                  max(b[2], w.box[2]), max(b[3], w.box[3])]
        out += [b for _, b in sorted(by_line.items())]
    return [[round(v, 4) for v in b] for b in merge_boxes(out)]


ROW_GAP = 0.02  # boxes on one visual row closer than this (share of the page width) become one box


def merge_boxes(bs: list[list[float]]) -> list[list[float]]:
    """Join boxes that sit on the same visual row (mostly overlapping vertically) and touch or nearly touch."""
    out: list[list[float]] = []
    for b in sorted(bs, key=lambda b: (round((b[1] + b[3]) / 2, 3), b[0])):
        for o in out:
            overlap = min(o[3], b[3]) - max(o[1], b[1])
            if overlap > 0.5 * min(o[3] - o[1], b[3] - b[1]) and b[0] - o[2] < ROW_GAP and o[0] - b[2] < ROW_GAP:
                o[:] = [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
                break
        else:
            out.append(list(b))
    return out


def answer(page: Page, query: str) -> dict:
    """Everything a result needs: the answer units (text and span), their boxes, and the query words."""
    spans = answer_spans(page, query)
    terms = query_terms(query, expand_dialect=True)
    return {
        "answer": [{**sp, "text": page.text[sp["start"]:sp["end"]],
                    "marks": find_marks(page.text[sp["start"]:sp["end"]], terms)}
                   for sp in spans],
        "boxes": boxes(page, spans),
        "terms": terms,
    }
