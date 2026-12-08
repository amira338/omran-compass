"""Arabic normalization for text extracted from the guide PDFs.

Known extraction defects:
- RCRC (Wadi Hanifa) PDFs: lam-alef ligatures come out reversed ("اال" for "الا", "اإل" for "الإ"),
  "الم" as "امل", tatweel padding, digits glued to words ("متر6").
- MoMAH PDF: the font's character map is broken (letters substituted). Normalization cannot repair
  it; those pages must be read from the page image (see extract_llm.py).
"""
import re
import unicodedata

_TATWEEL = "\u0640"
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٪", "0123456789.%")
_FIXES = [("اإل", "الإ"), ("األ", "الأ"), ("اآل", "الآ"), ("اال", "الا")]


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).replace(_TATWEEL, "").translate(_AR_DIGITS)
    for bad, good in _FIXES:
        t = t.replace(bad, good)
    t = re.sub(r"(?<![\u0600-\u06FF])امل", "الم", t)  # word-initial "امل" -> "الم"
    t = re.sub(r"(?<=[\u0600-\u06FF])(?=\d)|(?<=\d)(?=[\u0600-\u06FF])", " ", t)  # split glued digits
    t = re.sub(r"[ \t]+", " ", t)
    return t


def garbled_ratio(text: str) -> float:
    """Share of very common Arabic words missing: a cheap signal for a broken font map."""
    words = re.findall(r"[\u0600-\u06FF]+", text)
    if len(words) < 30:
        return 0.0
    common = {"في", "من", "على", "أن", "لا", "عن", "إلى", "يجب", "التي", "الذي"}
    return 1.0 - min(1.0, sum(w in common for w in words) / (0.08 * len(words)))
