"""
scorer.py — AEO scoring logic.

Score formula (0–100):
  visibility  = (models that found product / total models) * 100
  rank_score  = (max_rank - avg_rank + 1) / max_rank * 100   [higher rank → better]
  score       = visibility * 0.6 + rank_score * 0.4

If product was never found: score = 0.
"""

from __future__ import annotations

from typing import Optional

from models import FinalScore

# Scoring weights — change here to tune without touching other modules
VISIBILITY_WEIGHT: float = 0.6
RANK_WEIGHT: float = 0.4
MAX_RANK: int = 5  # we ask LLMs for top-5


def compute_score(
    ranks: list[Optional[int]],
    max_rank: int = MAX_RANK,
    visibility_weight: float = VISIBILITY_WEIGHT,
    rank_weight: float = RANK_WEIGHT,
) -> FinalScore:
    """
    Given a list of per-model rank results (None = not found), compute
    the composite AEO FinalScore.

    Parameters
    ----------
    ranks            : list of Optional[int], one per LLM queried
    max_rank         : the maximum rank position asked from LLMs (default 5)
    visibility_weight: weight for the visibility component (default 0.6)
    rank_weight      : weight for the rank component (default 0.4)

    Returns
    -------
    FinalScore with visibility, avg_rank, score
    """
    if not ranks:
        return FinalScore(visibility=0.0, avg_rank=None, score=0.0)

    found = [r for r in ranks if r is not None]

    # --- Visibility (0–100): what fraction of models mentioned the product?
    visibility = (len(found) / len(ranks)) * 100.0

    if not found:
        return FinalScore(visibility=0.0, avg_rank=None, score=0.0)

    # --- Average rank: lower number = better (rank 1 is top)
    avg_rank = sum(found) / len(found)

    # --- Rank score (0–100): rank 1 → 100, rank max_rank → scores least well
    #     Formula: (max_rank - avg_rank) / (max_rank - 1) * 100
    #     Handles edge case where max_rank == 1.
    if max_rank <= 1:
        rank_score = 100.0
    else:
        rank_score = max(0.0, (max_rank - avg_rank) / (max_rank - 1) * 100.0)

    # --- Composite
    score = visibility * visibility_weight + rank_score * rank_weight

    return FinalScore(
        visibility=round(visibility, 2),
        avg_rank=round(avg_rank, 2),
        score=round(min(score, 100.0), 2),
    )


def interpret_score(score: float) -> tuple[str, str]:
    """
    Human-readable label + explanation for a given AEO score.

    Returns (label, description)
    """
    if score >= 80:
        return "🏆 Excellent", "Your product is prominently recommended by AI systems."
    elif score >= 60:
        return "✅ Good", "Your product appears in AI recommendations but not always at the top."
    elif score >= 40:
        return "⚠️ Fair", "AI systems mention your product inconsistently. Optimize your content."
    elif score > 0:
        return "🔴 Poor", "Your product rarely surfaces in AI recommendations."
    else:
        return "❌ Invisible", "AI systems do not recommend your product for this query."
