"""Local verified nutrition database for AI photo verification.

The "hybrid" idea: AI vision is good at *recognizing* foods and estimating
*how much* is on the plate, but its calorie numbers are guesses. So when the
AI says "grilled chicken breast", we look up the real, verified nutrition data
instead of trusting the AI's guess.

Values below are per 100 grams (standard nutrition-label style), populated from
both core defaults and the full curated foods.FOODS catalog.
"""

import difflib
import functools

import foods

# --- Verified nutrition data, per 100 g -------------------------------------
# Format: "food name": {"calories": kcal, "protein": g, "carbs": g, "fat": g}
_BASE_VERIFIED: dict[str, dict[str, float]] = {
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


def _normalize(name: str) -> str:
    """Lowercase and strip extra spaces so matching is forgiving."""
    return " ".join((name or "").lower().replace("'", "").replace("\u2019", "").split())


def _build_food_db() -> dict[str, dict[str, float]]:
    db_map: dict[str, dict[str, float]] = dict(_BASE_VERIFIED)
    for item in foods.FOODS:
        vals = {
            "calories": float(item["kcal"]),
            "protein": float(item["protein"]),
            "carbs": float(item["carbs"]),
            "fat": float(item["fat"]),
        }
        raw_name = item["name"]
        norm = _normalize(raw_name)
        db_map.setdefault(norm, vals)
        # Also index comma-flipped forms like "Chicken breast, grilled" -> "grilled chicken breast"
        if "," in raw_name:
            parts = [p.strip() for p in raw_name.split(",", 1)]
            if len(parts) == 2 and parts[0] and parts[1]:
                flipped = _normalize(f"{parts[1]} {parts[0]}")
                db_map.setdefault(flipped, vals)
    return db_map


FOOD_DB: dict[str, dict[str, float]] = _build_food_db()
_CANDIDATES: list[str] = list(FOOD_DB.keys())
_CANDIDATE_TOKENS: list[tuple[str, frozenset[str], str]] = [
    (c, frozenset(c.split()), c.split(",", 1)[0].strip()) for c in _CANDIDATES
]

# How close the AI's detected name must be to a database entry (0.0 - 1.0).
MATCH_CUTOFF = 0.88


@functools.lru_cache(maxsize=512)
def get_verified(name: str) -> dict[str, float] | None:
    """Look up verified per-100g nutrition for a detected food name.

    1. Exact normalized match.
    2. difflib fuzzy matching above MATCH_CUTOFF (0.88) — handles typos and
       small wording differences, e.g. "grilled chiken breast".
    3. Safe token-subset matching — handles shorter/longer phrasings without
       false positives on generic single words like "oil" or "milk".

    Returns None when nothing matches.
    """
    normalized = _normalize(name)
    if not normalized:
        return None

    # 1. Exact O(1) lookup.
    if normalized in FOOD_DB:
        return FOOD_DB[normalized]

    # 2. Fuzzy match for typos / close phrasings.
    matches = difflib.get_close_matches(normalized, _CANDIDATES, n=1, cutoff=MATCH_CUTOFF)
    if matches:
        return FOOD_DB[matches[0]]

    # 3. Safe token-subset match for multi-word or specific head-noun phrasings.
    name_tokens = frozenset(normalized.split())
    name_len = len(name_tokens)
    for candidate, cand_tokens, head in _CANDIDATE_TOKENS:
        smaller = min(name_len, len(cand_tokens))
        if smaller >= 2 and (name_tokens <= cand_tokens or cand_tokens <= name_tokens):
            return FOOD_DB[candidate]
        if smaller == 1:
            single = next(iter(name_tokens if name_len == 1 else cand_tokens))
            if len(single) >= 5 and single == head and (name_tokens <= cand_tokens or cand_tokens <= name_tokens):
                return FOOD_DB[candidate]

    return None
