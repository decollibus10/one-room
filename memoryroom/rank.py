"""Word-based ranking for Shared Memory search. Standard library only.

The caller passes one pilot's notes, so word statistics never cross pilots.
"""

from __future__ import annotations

import math
import re
from collections import Counter

K1 = 1.2
B = 0.75
PREFIX_MIN = 4
PREFIX_WEIGHT = 0.5

STOPWORDS = frozenset(
    """a about after all am an and any are as at be been before being but by can could
    did do does doing for from had has have having he her here his how i if in into is
    it its me my no not of on or our over she should so some than that the their them
    then there these they this those to too up us was we were what when where which
    who whom why will with would you your s t d ll m re ve don""".split()
)

_TOKEN = re.compile(r"[^\W_]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


def stem(word: str) -> str:
    """Fold common English endings so 'boxes' finds 'box' and 'baking' finds 'bake'."""
    if len(word) <= 3 or not word.isalpha():
        return word
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sses", "ches", "shes", "xes", "zes")):
        word = word[:-2]
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    for ending in ("ing", "ed"):
        base = word[: -len(ending)]
        if word.endswith(ending) and len(base) >= 3:
            if base[-1] == base[-2] and base[-1] not in "lsz":
                base = base[:-1]
            word = base
            break
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    return word


def rank(query: str, texts: list[str]) -> list[int]:
    """Return indexes of matching texts, best first. Ties keep the given order.

    A text matches if it holds every query word as typed, or shares at least one
    meaningful word (or the start of one) with the query. Texts holding every
    typed word come first.
    """
    typed = query.casefold().split()
    if not typed:
        return list(range(len(texts)))

    terms = {}
    for word in tokenize(query):
        if word not in STOPWORDS:
            terms.setdefault(stem(word), set()).add(word)

    docs = [[w for w in tokenize(text) if w not in STOPWORDS] for text in texts]
    stemmed = [Counter(stem(w) for w in words) for words in docs]
    average = sum(len(words) for words in docs) / max(1, len(docs)) or 1.0

    scores = [0.0] * len(texts)
    for term, forms in terms.items():
        counts = []
        for words, stems in zip(docs, stemmed):
            count = float(stems[term])
            if not count:
                count = PREFIX_WEIGHT * sum(
                    any(len(f) >= PREFIX_MIN and w.startswith(f) for f in forms)
                    for w in words
                )
            counts.append(count)
        found = sum(1 for count in counts if count)
        if not found:
            continue
        idf = math.log(1 + (len(texts) - found + 0.5) / (found + 0.5))
        for i, count in enumerate(counts):
            if count:
                norm = K1 * (1 - B + B * len(docs[i]) / average)
                scores[i] += idf * count * (K1 + 1) / (count + norm)

    literal = [all(word in text.casefold() for word in typed) for text in texts]
    matches = [i for i in range(len(texts)) if literal[i] or scores[i] > 0]
    matches.sort(key=lambda i: (not literal[i], -scores[i]))
    return matches
