"""Letters that some PDFs give back in the wrong order.

In about two thirds of the library a two-letter ligature is extracted reversed: «اشرتاطات» for «اشتراطات»,
«عىل» for «على», «املباين» for «المباني». A search for the right word then misses the page. The repair is a word
list (letter_fixes.json) learned from the library itself, with no language model:

- guides whose common words («في»، «على»، «غير») are intact give the vocabulary;
- a word of the other guides that the vocabulary does not know is repaired when swapping neighbouring letters
  gives a word the vocabulary does know, and only for letter pairs seen reversed in many different words.

It is used for matching only (tokens() in chunking.py). The text shown to the user stays as the file gives it.
Rebuilt by scripts/build_index.py.
"""
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path

FIXES = Path(__file__).with_name("letter_fixes.json")
_WORD = re.compile(r"[ء-ي]+")
_INTACT, _BROKEN = ("في", "على", "غير"), ("يف", "عىل", "غري")
KNOWN = 3  # seen this often in intact guides: a real word, never touched
TARGET_MIN = 5  # the repaired word must be at least this common in intact guides
PAIR_MIN = 8  # a letter pair counts as reversed when it repairs at least this many different words


def _swaps(word: str, pairs: set[str] | None):
    """(swapped pairs, new word) for every way to swap one to three separate neighbouring letter pairs."""
    spots = [i for i in range(len(word) - 1) if pairs is None or word[i:i + 2] in pairs]
    for r in (1, 2, 3):
        for at in combinations(spots, r):
            if any(b - a < 2 for a, b in zip(at, at[1:])):
                continue
            letters = list(word)
            for i in at:
                letters[i], letters[i + 1] = letters[i + 1], letters[i]
            yield [word[i:i + 2] for i in at], "".join(letters)


def _learn(broken: Counter, known: Counter, pairs: set[str] | None) -> dict[str, tuple[str, list[str]]]:
    out = {}
    for word in broken:
        if not 2 <= len(word) <= 14 or known[word] >= KNOWN:
            continue
        # fewer swaps first: each extra swap must be paid for by a much more common word
        best = max(((known[w] / 4 ** len(p), w, p) for p, w in _swaps(word, pairs) if known[w] >= TARGET_MIN),
                   default=None)
        if best:
            out[word] = (best[1], best[2])
    return out


def build_fixes(texts: list[tuple[str, str]]) -> dict[str, str]:
    """{word as extracted: repaired word} from (guide_id, text) pairs of the whole library."""
    per_guide: dict[str, Counter] = defaultdict(Counter)
    for gid, text in texts:
        per_guide[gid].update(_WORD.findall(text))
    known, broken = Counter(), Counter()
    for words in per_guide.values():
        ok, bad = sum(words[w] for w in _INTACT), sum(words[w] for w in _BROKEN)
        (known if ok >= 10 and bad <= 0.02 * (ok + bad) else broken).update(words)
    first = _learn(broken, known, None)
    seen = Counter(p[0] for w, (_, p) in first.items() if len(p) == 1 and broken[w] >= 3)
    pairs = {p for p, n in seen.items() if n >= PAIR_MIN}
    return {w: fixed for w, (fixed, _) in sorted(_learn(broken, known, pairs).items())}


@lru_cache(maxsize=1)
def _fixes() -> dict[str, str]:
    return json.loads(FIXES.read_text(encoding="utf-8")) if FIXES.exists() else {}


def write_fixes(texts: list[tuple[str, str]]) -> int:
    fixes = build_fixes(texts)
    FIXES.write_text(json.dumps(fixes, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    _fixes.cache_clear()
    return len(fixes)


def repair(text: str) -> str:
    fixes = _fixes()
    return _WORD.sub(lambda m: fixes.get(m.group(), m.group()), text) if fixes else text
