"""Tiny local verified nutrition database.

The "hybrid" idea: AI vision is good at *recognizing* foods and estimating
*how much* is on the plate, but its calorie numbers are guesses. So when the
AI says "apple", we look up the real, verified nutrition data for an apple
instead of trusting the AI's guess.

Values below are per 100 grams (standard nutrition-label style). Sources are
approximate USDA-style values — good enough for a starter project.
"""

import difflib

# --- Verified nutrition data, per 100 g -------------------------------------
# Format: "food name": {"calories": kcal, "protein": g, "carbs": g, "fat": g}
FOOD_DB: dict[str, dict[str, float]] = {
    "apple": {"calories": 52, "protein": 0.3, "carbs": 14, "fat": 0.2},
    "banana": {"calories": 89, "protein": 1.1, "carbs": 23, "fat": 0.3},
    "orange": {"calories": 47, "protein": 0.9, "carbs": 12, "fat": 0.1},
    "white rice": {"calories": 130, "protein": 2.7, "carbs": 28, "fat": 0.3},
    "brown rice": {"calories": 112, "protein": 2.6, "carbs": 24, "fat": 0.9},
    "grilled chicken breast": {"calories": 165, "protein": 31, "carbs": 0, "fat": 3.6},
    "salmon": {"calories": 208, "protein": 20, "carbs": 0, "fat": 13},
    "egg": {"calories": 155, "protein": 13, "carbs": 1.1, "fat": 11},
    "broccoli": {"calories": 34, "protein": 2.8, "carbs": 6.6, "fat": 0.4},
    "avocado": {"calories": 160, "protein": 2, "carbs": 9, "fat": 15},
    "whole wheat bread": {"calories": 247, "protein": 13, "carbs": 41, "fat": 4.2},
    "pasta": {"calories": 131, "protein": 5, "carbs": 25, "fat": 1.1},
    "greek yogurt": {"calories": 59, "protein": 10, "carbs": 3.6, "fat": 0.4},
    "peanut butter": {"calories": 588, "protein": 25, "carbs": 20, "fat": 50},
    "oatmeal": {"calories": 68, "protein": 2.4, "carbs": 12, "fat": 1.4},
    "cheddar cheese": {"calories": 402, "protein": 25, "carbs": 1.3, "fat": 33},
}

# How close the AI's detected name must be to a database entry (0.0 - 1.0).
MATCH_CUTOFF = 0.9


def _normalize(name: str) -> str:
    """Lowercase and strip extra spaces so matching is forgiving."""
    return " ".join(name.lower().split())


def get_verified(name: str) -> dict[str, float] | None:
    """Look up verified per-100g nutrition for a detected food name.

    Two ways to match:
    1. difflib fuzzy matching above MATCH_CUTOFF (0.9) — handles typos and
       small wording differences, e.g. "grilled chiken breast".
    2. Exact token-set matching — handles word order only, e.g. the AI says
       "chicken breast grilled" but the database entry is "grilled chicken
       breast". The word sets must be identical: a subset in either
       direction is NOT a match, because "apple pie" is not an apple and
       "rice" is not "white rice" — subset matches used to mark both
       "verified" with the wrong food's numbers.

    Returns None when nothing matches.
    """
    normalized = _normalize(name)
    candidates = list(FOOD_DB.keys())

    # 1. Fuzzy match for typos / close phrasings.
    matches = difflib.get_close_matches(normalized, candidates, n=1, cutoff=MATCH_CUTOFF)
    if matches:
        return FOOD_DB[matches[0]]

    # 2. Same words, any order — nothing more, nothing less.
    name_tokens = set(normalized.split())
    for candidate in candidates:
        if name_tokens == set(candidate.split()):
            return FOOD_DB[candidate]

    return None
