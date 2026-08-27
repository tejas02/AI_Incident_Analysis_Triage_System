"""Text and set similarity helpers used by triage and root-cause ranking.

Deterministic, stdlib-only. Kept tiny and pure so scores are reproducible and
tests can assert exact values. This is the "AI" behind incident matching.
"""

from __future__ import annotations

import math
import re
from collections import Counter

# Common English + log-domain filler that adds no signal to similarity.
STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "on", "and", "or", "for", "with", "at", "by", "from",
        "as", "this", "that", "it", "its", "we", "our", "us", "not", "no",
        "error", "errors", "issue", "issues", "problem", "problems",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase, split to alphanumeric tokens, drop stopwords/short tokens.

    A single trailing 's' is stripped as a cheap plural fold so "rejection" and
    "rejections" match without a full stemmer.
    """
    tokens = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if len(raw) < 2 or raw in STOPWORDS:
            continue
        if len(raw) > 3 and raw.endswith("s"):
            raw = raw[:-1]
        tokens.append(raw)
    return tokens


def jaccard(a: set[str], b: set[str]) -> float:
    """Set overlap: |a ∩ b| / |a ∪ b|. Empty/empty is 0.0 (no signal)."""
    if not a and not b:
        return 0.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def cosine_tf(tokens_a: list[str], tokens_b: list[str]) -> float:
    """Cosine similarity over term-frequency vectors. 0.0 if either side empty."""
    if not tokens_a or not tokens_b:
        return 0.0
    va, vb = Counter(tokens_a), Counter(tokens_b)
    shared = set(va) & set(vb)
    dot = sum(va[t] * vb[t] for t in shared)
    if dot == 0:
        return 0.0
    norm_a = math.sqrt(sum(c * c for c in va.values()))
    norm_b = math.sqrt(sum(c * c for c in vb.values()))
    return dot / (norm_a * norm_b)
