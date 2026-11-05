"""TF-IDF in pure Python: tokenising, weighting and cosine similarity on sparse vectors.

Used by B0 (job posting against CV) and by the B3 retrieval over the local knowledge base. The
weighting follows scikit-learn's defaults so the numbers are familiar: raw term counts, a smoothed
idf of ln((1 + n) / (1 + df)) + 1, and vectors normalised to unit length.
"""

from __future__ import annotations

import math
import re
from collections import Counter

Vector = dict[str, float]

_TOKEN = re.compile(r"[a-z0-9]+(?:[+#][a-z0-9+#]*)?")
STOPWORDS = frozenset(
    """a about above after again all also am an and any are as at be been before being below
    between both but by can could did do does doing down during each few for from further had
    has have having he her here hers him his how i if in into is it its itself just me more most
    my no nor not now of off on once only or other our ours out over own same she should so some
    such than that the their theirs them then there these they this those through to too under
    until up very was we were what when where which while who whom why will with would you your
    yours""".split()
)


def tokenize(text: str) -> list[str]:
    """Lower-case words and numbers, without stop words and single letters."""
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 1 and t not in STOPWORDS]


def cosine(a: Vector, b: Vector) -> float:
    """Cosine similarity of two sparse vectors; 0.0 when either is empty."""
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


class TfidfIndex:
    """Idf weights learnt from a corpus; turns any text into a unit-length tf-idf vector."""

    def __init__(self, documents: list[str]):
        self.n = len(documents)
        df: Counter[str] = Counter()
        for doc in documents:
            df.update(set(tokenize(doc)))
        self.idf = {t: math.log((1 + self.n) / (1 + c)) + 1 for t, c in df.items()}
        self.vectors = [self.vector(doc) for doc in documents]

    def vector(self, text: str) -> Vector:
        """Unit-length tf-idf vector. Words the corpus never saw get the largest idf."""
        unseen = math.log(1 + self.n) + 1
        counts = Counter(tokenize(text))
        raw = {t: c * self.idf.get(t, unseen) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in raw.values()))
        return {t: v / norm for t, v in raw.items()} if norm else {}

    def top_k(self, query: str, k: int) -> list[tuple[int, float]]:
        """(document index, similarity) of the k corpus documents closest to the query, best
        first; ties keep corpus order. Documents with no word in common are left out."""
        q = self.vector(query)
        scored = [(i, cosine(q, v)) for i, v in enumerate(self.vectors)]
        scored = [(i, s) for i, s in scored if s > 0]
        scored.sort(key=lambda item: (-item[1], item[0]))
        return scored[:k]
