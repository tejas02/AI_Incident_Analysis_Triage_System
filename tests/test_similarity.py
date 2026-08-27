import pytest

from app.similarity import cosine_tf, jaccard, tokenize


def test_jaccard_partial_overlap():
    assert jaccard({"a", "b"}, {"b", "c"}) == 1 / 3


def test_jaccard_empty_sets():
    assert jaccard(set(), set()) == 0.0


def test_jaccard_disjoint():
    assert jaccard({"a"}, {"b"}) == 0.0


def test_cosine_identical_is_one():
    toks = tokenize("matching engine crashed on malformed order")
    assert cosine_tf(toks, toks) == pytest.approx(1.0)


def test_cosine_disjoint_is_zero():
    a = tokenize("auth service certificate expired")
    b = tokenize("matching engine heap exhausted")
    assert cosine_tf(a, b) == 0.0


def test_cosine_empty_is_zero():
    assert cosine_tf([], ["anything"]) == 0.0


def test_tokenize_drops_stopwords_and_folds_plural():
    toks = tokenize("The orders were rejected")
    # stopwords "the"/"were" removed; "orders" -> "order"; "rejected" kept.
    assert "the" not in toks and "were" not in toks
    assert "order" in toks
    assert "rejected" in toks
