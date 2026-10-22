"""AI vision service: turn a meal photo into structured nutrition data.

Three tiers, best available wins:
1. PRODUCTION: the GOOGLE_API_KEY environment variable is set (e.g. on
   Render/HuggingFace). The photo goes straight to Gemini 3.8 Flash via
   the google-genai SDK. This is the tier production deployments use —
   paste the key into the host's env dashboard, never into code.
2. SANDBOX: no env key, but the google-gemini skill CLI exists (this dev
   VM). The CLI authenticates through the secure credential store, so the
   raw key never lives in code or environment variables here either.
3. MOCK: clearly-labeled fake response so the endpoint works out of the
   box for testing when neither tier is available.
"""

import json
import os
import re
import subprocess
import tempfile

# The instruction sent to the vision model with every photo.
SYSTEM_INSTRUCTION = (
    "Analyze this meal photo. Output ONLY valid JSON, no markdown. "
    "For every distinct visible food item, estimate: name, weight in grams "
    "(use plate/utensils for scale), calories, macros (protein/carbs/fat in "
    "grams, 0.0 if negligible), and volume in US cups (or null). Include "
    "hidden ingredients implied by cooking method (oils, sauces). List each "
    "component separately — never merge items, never skip a visible one. "
    "Restaurant/takeout portions are generous: when torn between sizes, pick "
    "the LARGER. Sanity-check your total against what's typical for the dish; "
    "if far below, re-estimate upward. "
    "If no food is visible (person, pet, screenshot, scenery, ...), return "
    '{"items": [], "meal_title": "<what you see>"}. Never invent food. '
    "Every item MUST have all fields — never omit one."
)

MODEL = "gemini-3.8-flash"

# Structured-output schema for the production SDK tier, mirroring the
# CLI's responseSchema: every nutrition field is required, so the model
# returns a complete breakdown or a real failure — never a silent partial.
SDK_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "meal_title": {"type": "string"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "confidence": {"type": "number"},
                    "quantity_label": {"type": "string"},
                    "weight_g": {"type": "number"},
                    "calories": {"type": "number"},
                    "volume_cups": {"type": "number"},
                    "macros": {
                        "type": "object",
                        "properties": {
                            "protein": {"type": "number"},
                            "carbs": {"type": "number"},
                            "fat": {"type": "number"},
                        },
                        "required": ["protein", "carbs", "fat"],
                    },
                },
                "required": [
                    "name",
                    "confidence",
                    "quantity_label",
                    "weight_g",
                    "calories",
                    "macros",
                ],
            },
        },
        "total_nutrition": {
            "type": "object",
            "properties": {
                "calories": {"type": "number"},
                "protein": {"type": "number"},
                "carbs": {"type": "number"},
                "fat": {"type": "number"},
            },
            "required": ["calories", "protein", "carbs", "fat"],
        },
    },
    "required": ["meal_title", "items", "total_nutrition"],
}


def _validate_complete(result: dict) -> dict:
    """Reject partial AI output: every item must carry full macros and the
    totals must be complete. An empty items array (no food visible) stays
    valid — it is a real state, not a partial one. Raises ValueError so the
    caller falls through to the next tier or the mock instead of silently
    returning blanks."""
    items = result.get("items")
    if items is None:
        raise ValueError("AI returned no items array")
    total = result.get("total_nutrition") or {}
    for field in ("calories", "protein", "carbs", "fat"):
        if total.get(field) is None:
            raise ValueError(f"AI omitted total_nutrition.{field}")
    for item in items:
        macros = item.get("macros") or {}
        for field in ("protein", "carbs", "fat"):
            if macros.get(field) is None:
                raise ValueError(
                    f"AI omitted macros.{field} for '{item.get('name')}'"
                )
    return result

# A clearly-labeled fake response used when no AI tier is available.
MOCK_RESPONSE = {
    "meal_title": "Mock meal (no AI available)",
    "items": [
        {
            "name": "Grilled Chicken Breast",
            "confidence": 0.95,
            "quantity_label": "1 fillet",
            "weight_g": 150,
            "calories": 248,
            "macros": {"protein": 46.5, "carbs": 0.0, "fat": 5.4},
        },
        {
            "name": "White Rice",
            "confidence": 0.92,
            "quantity_label": "1 cup",
            "weight_g": 180,
            "calories": 234,
            "macros": {"protein": 4.9, "carbs": 50.4, "fat": 0.5},
        },
    ],
    "total_nutrition": {"calories": 482, "protein": 51.4, "carbs": 50.4, "fat": 5.9},
}


def _strip_code_fences(text: str) -> str:
    """Remove ```json ... ``` fences if the model added them anyway."""
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    return match.group(1) if match else text.strip()


def _shrink_image(raw: bytes, max_side: int = 1024) -> bytes:
    """Downscale to max_side on the longest edge as JPEG. Vision tokens scale
    with image size, so a 12MP phone photo costs ~10x a 1024px one for the
    same food-recognition quality. If Pillow is unavailable, return the
    photo unchanged instead of failing the scan — a bigger photo costs more
    tokens but still works. (A missing Pillow once silently forced every
    production scan into the mock fallback; never again.)"""
    try:
        from PIL import Image
    except ImportError:
        return raw
    import io
    img = Image.open(io.BytesIO(raw))
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _call_gemini_sdk(image_bytes: bytes) -> dict:
    """Tier 1: direct SDK call using the GOOGLE_API_KEY env var (production)."""
    from google import genai  # imported here so other tiers need no SDK

    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
    response = client.models.generate_content(
        model=MODEL,
        contents=[
            {"text": SYSTEM_INSTRUCTION},
            {"inline_data": {"mime_type": "image/jpeg", "data": _shrink_image(image_bytes)}},
        ],
        config={
            "response_mime_type": "application/json",
            "response_schema": SDK_RESPONSE_SCHEMA,
            "max_output_tokens": 2000,
        },
    )
    cleaned = _strip_code_fences(response.text or "")
    return _validate_complete(json.loads(cleaned))


# Path to the skill CLI that calls Gemini with the stored credential.
ANALYZE_CLI = os.path.expanduser("~/workspace/skills/google-gemini/bin/analyze_meal.py")


def _call_gemini_cli(image_bytes: bytes) -> dict:
    """Tier 2: skill CLI via the secure credential store (dev sandbox)."""
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = tmp.name
    try:
        proc = subprocess.run(
            ["python3", ANALYZE_CLI, tmp_path],
            capture_output=True,
            text=True,
            timeout=120,
        )
    finally:
        os.unlink(tmp_path)
    if proc.returncode != 0:
        raise RuntimeError(f"analyze_meal CLI failed: {proc.stderr.strip()[:200]}")
    return _validate_complete(json.loads(proc.stdout))


def analyze_meal_image(image_bytes: bytes) -> dict:
    """Analyze a meal photo. Returns the raw AI JSON (mock if no AI tier)."""
    # Tier 1: production env key.
    if os.environ.get("GOOGLE_API_KEY"):
        try:
            return _call_gemini_sdk(image_bytes)
        except Exception as exc:  # noqa: BLE001 — fall through to next tier
            print(f"SDK call failed ({exc}) — trying skill CLI.", flush=True)
    # Tier 2: sandbox skill CLI.
    if os.path.isfile(ANALYZE_CLI):
        try:
            return _call_gemini_cli(image_bytes)
        except Exception as exc:  # noqa: BLE001 — mock fallback is bulletproof
            print(f"Skill CLI failed ({exc}) — returning MOCK response.", flush=True)
    else:
        print("No AI tier available — returning MOCK response.", flush=True)
    return MOCK_RESPONSE
