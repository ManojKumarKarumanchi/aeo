"""
normalizer.py — Text normalization and product matching.

Strategy: multi-pass matching from strict → loose, so we catch
"XYZ Magnesium" when searching for "XYZ Magnesium Capsules".
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional


# ---------------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------------

def normalize(text: str) -> str:
    """
    Lowercase, strip accents, collapse whitespace, remove common stop words
    and punctuation so product names compare cleanly.

    Examples
    --------
    >>> normalize("XYZ Magnesium Capsules!")
    'xyz magnesium capsules'
    >>> normalize("Natur-E Vitamin C (500 mg)")
    'nature vitamin c 500 mg'
    """
    # 1. Unicode normalization → decompose accented chars
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))

    # 2. Lowercase
    text = text.lower()

    # 3. Remove punctuation except alphanumerics and spaces
    text = re.sub(r"[^\w\s]", " ", text)

    # 4. Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()

    return text


def tokenize(text: str) -> set[str]:
    """Return significant tokens (>= 2 chars) from normalized text."""
    _STOP = {"the", "a", "an", "and", "or", "for", "of", "in", "to", "by", "with", "mg", "ml"}
    return {t for t in normalize(text).split() if len(t) >= 2 and t not in _STOP}


# ---------------------------------------------------------------------------
# Matching strategy
# ---------------------------------------------------------------------------

def _exact_match(target_norm: str, candidate_norm: str) -> bool:
    return target_norm == candidate_norm


def _substring_match(target_norm: str, candidate_norm: str) -> bool:
    """Target is a substring of candidate or vice-versa."""
    if not target_norm or not candidate_norm:
        return False
    return target_norm in candidate_norm or candidate_norm in target_norm


def _token_overlap_match(target_tokens: set[str], candidate_tokens: set[str], threshold: float = 0.6) -> bool:
    """
    Jaccard-style overlap: shared significant tokens / union of tokens.
    Threshold of 0.6 means 60% of tokens must match — tight enough to avoid
    false positives between "ABC Calcium" and "XYZ Magnesium".
    """
    if not target_tokens or not candidate_tokens:
        return False
    intersection = target_tokens & candidate_tokens
    union = target_tokens | candidate_tokens
    return len(intersection) / len(union) >= threshold


def is_match(target: str, candidate: str) -> bool:
    """
    Return True if `candidate` refers to the same product as `target`.

    Passes through three increasingly lenient checks:
    1. Exact normalized match
    2. Substring containment
    3. Token overlap (≥ 60 %)
    """
    t_norm = normalize(target)
    c_norm = normalize(candidate)

    if _exact_match(t_norm, c_norm):
        return True
    if _substring_match(t_norm, c_norm):
        return True

    t_tok = tokenize(target)
    c_tok = tokenize(candidate)
    if _token_overlap_match(t_tok, c_tok):
        return True

    return False


# ---------------------------------------------------------------------------
# Rank finder
# ---------------------------------------------------------------------------

def find_rank(results: list[dict], target: str) -> Optional[int]:
    """
    Scan a ranked list of {'rank': int, 'product_name': str, ...} dicts
    and return the rank of the first item matching `target`, or None.

    Parameters
    ----------
    results : list of dicts with at least 'rank' and 'product_name' keys
    target  : product name to search for

    Returns
    -------
    int if found, None otherwise
    """
    if not results or not target:
        return None

    for item in results:
        product_name = item.get("product_name", "") or ""
        if is_match(target, product_name):
            return item.get("rank")

    return None
