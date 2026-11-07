"""Calorie-tracking AI app — FastAPI backend.

Endpoints:
- GET  /health        -> {"status": "ok"} (quick check the server is alive)
- POST /analyze-meal  -> upload a meal photo, get back structured nutrition
- GET  /foods         -> searchable preloaded food database (for manual logging)
- GET  /barcode/{code}-> packaged-food lookup via Open Food Facts (free, no key)

The "hybrid" pipeline:
1. The photo goes to the AI vision model, which detects each food item and
   estimates its weight in grams.
2. Each detected name is fuzzy-matched against the local verified food
   database (food_db.py).
3. MATCH (>90% similar): ignore the AI's calorie guess; use the database's
   verified per-gram values × the AI's estimated weight. Marked "verified".
4. NO MATCH: fall back to the AI's estimated calories/macros, scaled to the
   estimated weight. Marked "ai_estimated".

Run locally:  uvicorn main:app --reload   (from this folder, venv activated)
Production:   uvicorn main:app --host 0.0.0.0 --port $PORT
              (Render/HuggingFace set PORT; see render.yaml / Dockerfile)
"""

import os
import time

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pathlib import Path
from pydantic import BaseModel

import ai_service
import auth
import db
import food_db
import foods
from models import FoodItem, MealAnalysis

app = FastAPI(title="Calorie Tracking AI", version="0.1.0")

# Serve the web UI: static/index.html is available at "/".
STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def web_ui() -> FileResponse:
    """The phone-friendly web frontend (static/index.html)."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    """Serve the service worker from the site root so its scope covers the
    whole app (/), not just /static/ — a worker registered from
    /static/sw.js can only control /static/*, so the page at / was never
    covered and offline mode never worked."""
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    _load_learned_barcodes()


# ---------------------------------------------------------------------------
# Auth + diary sync: the server stores each user's diary so it survives phone
# swaps and works across devices. Days are stored as JSON blobs (same shape
# the web UI keeps locally); last write wins per day.
# ---------------------------------------------------------------------------

class AuthBody(BaseModel):
    username: str
    password: str


def _bearer_token(authorization: str = Header(default="")) -> str:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Log in first.")
    return authorization[7:]


def current_user(token: str = Depends(_bearer_token), dbs=Depends(db.get_db)) -> db.User:
    sess = dbs.query(db.LoginSession).filter_by(token=token).first()
    if not sess:
        raise HTTPException(status_code=401, detail="Session expired — log in again.")
    user = dbs.query(db.User).filter_by(id=sess.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Session expired — log in again.")
    return user


def _issue_token(dbs, user: db.User) -> str:
    token = auth.make_token()
    dbs.add(db.LoginSession(token=token, user_id=user.id))
    dbs.commit()
    return token


@app.post("/auth/signup")
def signup(body: AuthBody, dbs=Depends(db.get_db)) -> dict:
    username = (body.username or "").strip().lower()
    if not auth.valid_username(username):
        raise HTTPException(status_code=400, detail="Username: 3–20 letters, numbers or _.")
    if not auth.valid_password(body.password):
        raise HTTPException(status_code=400, detail="Password needs at least 4 characters.")
    # One login only: once any account exists, signups are closed for good.
    # (Checked after validation so bad input still gets its own error.)
    if dbs.query(db.User).count() > 0:
        raise HTTPException(status_code=403, detail="This app allows only one account — signups are closed.")
    if dbs.query(db.User).filter_by(username=username).first():
        raise HTTPException(status_code=400, detail="That username is taken.")
    user = db.User(username=username, pw_hash=auth.hash_password(body.password))
    dbs.add(user)
    dbs.commit()
    dbs.refresh(user)
    return {"token": _issue_token(dbs, user), "username": username}


@app.post("/auth/login")
def login(body: AuthBody, dbs=Depends(db.get_db)) -> dict:
    username = (body.username or "").strip().lower()
    user = dbs.query(db.User).filter_by(username=username).first()
    if not user or not auth.verify_password(body.password, user.pw_hash):
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    return {"token": _issue_token(dbs, user), "username": username}


@app.post("/auth/logout")
def logout(token: str = Depends(_bearer_token), dbs=Depends(db.get_db)) -> dict:
    dbs.query(db.LoginSession).filter_by(token=token).delete()
    dbs.commit()
    return {"ok": True}


@app.get("/auth/me")
def me(user: db.User = Depends(current_user)) -> dict:
    return {"username": user.username}


class DayBody(BaseModel):
    data: dict


@app.get("/diary")
def get_diary(date: str, user: db.User = Depends(current_user), dbs=Depends(db.get_db)) -> dict:
    day = dbs.query(db.Day).filter_by(user_id=user.id, date=date).first()
    return {"date": date, "data": day.data if day else None}


@app.put("/diary")
def put_diary(date: str, body: DayBody, user: db.User = Depends(current_user),
              dbs=Depends(db.get_db)) -> dict:
    if not isinstance(body.data, dict):
        raise HTTPException(status_code=400, detail="Bad day data.")
    day = dbs.query(db.Day).filter_by(user_id=user.id, date=date).first()
    if day:
        day.data = body.data
    else:
        dbs.add(db.Day(user_id=user.id, date=date, data=body.data))
    dbs.commit()
    return {"ok": True}


@app.get("/diary/dates")
def diary_dates(days: int = 7, user: db.User = Depends(current_user),
                dbs=Depends(db.get_db)) -> dict:
    days = min(max(days, 1), 31)
    rows = (
        dbs.query(db.Day)
        .filter_by(user_id=user.id)
        .order_by(db.Day.date.desc())
        .limit(days)
        .all()
    )
    return {"dates": [r.date for r in rows]}


@app.get("/health")
def health() -> dict:
    """Simple liveness check."""
    return {"status": "ok"}


SEED_PATH = Path(__file__).parent / "barcodes.json"  # read-only seed shipped with the code


def _read_seed() -> dict:
    import json

    try:
        return json.loads(SEED_PATH.read_text())
    except Exception:
        return {}


BARCODE_SEED = _read_seed()
_CURATED_NAMES = {f["name"].lower() for f in foods.FOODS}  # curated foods win name ties
_SEEN_SIGS: set = set()


def _is_plausible(entry: dict) -> bool:
    """Reject impossible per-100g nutrition: nothing exceeds ~900 kcal/100g
    (pure fat), macros can't sum far past 100g per 100g, and no value is
    negative. The macro line sits at 102, not 100, because real labels round
    a hair over (olive oil 100.1, ghee 100.2) — the junk sits far higher
    (125, 142, 510). Seed data past these lines is bad data (e.g. 1470
    kcal/100g), not a real product."""
    kcal = entry.get("kcal", 0) or 0
    protein = entry.get("protein", 0) or 0
    carbs = entry.get("carbs", 0) or 0
    fat = entry.get("fat", 0) or 0
    if kcal < 0 or protein < 0 or carbs < 0 or fat < 0:
        return False
    if kcal > 905 or protein + carbs + fat > 102:
        return False
    return True


# Open Food Facts product names come in the product's own language, so a
# French-market product shows up as e.g. "CHOMPS PAËLLA DE POULET" (chicken
# paella). Prefer the English name when the product has one recorded, and
# keep a manual override for products that don't.
_EN_NAME_OVERRIDES = {
    "chomps paëlla de poulet": "Chomps Chicken Paella",
}


def _english_name(name: str) -> str:
    """Map a barcode product name to American English when we know better."""
    return _EN_NAME_OVERRIDES.get((name or "").strip().lower(), (name or "").strip())


def _barcode_entry_to_food(entry: dict):
    """Convert one barcode product into the /foods shape (brand first), or
    None if it should be skipped (no name, implausible nutrition, curated
    name clash, duplicate)."""
    import re

    name = (entry.get("name") or "").strip()
    if not name:
        return None
    name = _english_name(name)
    if not _is_plausible(entry):
        return None
    brand = (entry.get("brand") or "").strip()
    brand = re.sub(r"\b(SA/NV|B\.V\.|GmbH|Inc\.?|Ltd\.?|S\.A\.|LLC|Co\.?)\b", "", brand).strip(" ,")
    if brand and brand.isupper():
        brand = brand.title()
    if brand and brand.lower() not in name.lower():
        name = f"{brand} {name}"
    if name.lower() in _CURATED_NAMES:
        return None
    sig = (name.lower(), entry.get("kcal", 0) or 0, entry.get("protein", 0) or 0,
           entry.get("carbs", 0) or 0, entry.get("fat", 0) or 0)
    if sig in _SEEN_SIGS:
        return None
    _SEEN_SIGS.add(sig)
    serving = entry.get("serving") or "100 g"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|ml)\b", serving)
    serving_g = float(m.group(1)) if m else 100.0
    return {
        "name": name,
        "kcal": entry.get("kcal", 0) or 0,
        "protein": entry.get("protein", 0) or 0,
        "carbs": entry.get("carbs", 0) or 0,
        "fat": entry.get("fat", 0) or 0,
        "serving": serving,
        "serving_g": int(serving_g) if serving_g == int(serving_g) else serving_g,
    }


def _load_barcode_foods() -> list:
    """Every product in the seed file, converted into the /foods shape, so
    every scannable product is also searchable by name."""
    out = []
    for entry in BARCODE_SEED.values():
        food = _barcode_entry_to_food(entry)
        if food:
            out.append(food)
    return out


BARCODE_FOODS = _load_barcode_foods()
ALL_FOODS = foods.FOODS + BARCODE_FOODS


def _load_learned_barcodes() -> None:
    """At startup, add products learned from past online lookups (stored in
    the database) to the searchable food list."""
    dbs = db.SessionLocal()
    try:
        for row in dbs.query(db.Barcode).all():
            food = _barcode_entry_to_food(row.data or {})
            if food:
                ALL_FOODS.append(food)
    except Exception as exc:  # noqa: BLE001 — search still works without them
        print(f"Couldn't load learned barcodes: {exc}", flush=True)
    finally:
        dbs.close()


@app.get("/foods")
def list_foods(q: str = "", limit: int = 50) -> dict:
    """Searchable food database for manual logging: the curated foods plus
    every packaged product from the barcode database.

    Query params: q (substring search, empty = all), limit (max results).
    Values are per-100g macros plus typical serving info for the portion editor.
    """
    limit = min(max(limit, 1), 25000)
    query = q.strip().lower()
    if not query:
        return {"foods": ALL_FOODS[:limit]}
    return {"foods": [f for f in ALL_FOODS if query in f["name"].lower()][:limit]}


class AIFoodBody(BaseModel):
    description: str


# AI food search costs Gemini quota, so it is login-only and capped per user
# (the app allows only one account, and signup closes after the first one —
# the cap is defense in depth). Single worker process, so an in-memory window
# is enough; a restart just resets the counters.
_AI_FOOD_LIMIT = 30  # searches per user per hour
_AI_FOOD_WINDOW = 3600  # seconds
_ai_food_hits: dict = {}
_ai_coach_hits: dict = {}
_ai_edit_hits: dict = {}


def _check_ai_rate_limit(user_id: int, what: str = "search", bucket: dict | None = None) -> None:
    """Record one AI call for this user; 429 when over the hourly cap.

    One shared hourly bucket covers searches and scans alike — both burn
    the same Gemini quota, and the app has a single account anyway. Coach
    questions get their own bucket so chatting can't starve scans/searches."""
    if bucket is None:
        bucket = _ai_food_hits
    now = time.time()
    hits = [t for t in bucket.get(user_id, []) if now - t < _AI_FOOD_WINDOW]
    if len(hits) >= _AI_FOOD_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Slow down — you've hit the AI {what} limit for this hour.",
        )
    hits.append(now)
    bucket[user_id] = hits


@app.post("/ai-food")
def ai_food(body: AIFoodBody, user=Depends(current_user)) -> dict:
    """AI food search: describe a food (e.g. a branded product) in words and
    get back its nutrition in the same shape as /foods, using exactly that
    description. Errors are explicit — there is no fake fallback."""
    description = " ".join((body.description or "").split())
    if len(description) < 3:
        raise HTTPException(status_code=400, detail="Describe the food a bit more.")
    if len(description) > 200:
        raise HTTPException(status_code=400, detail="Keep the description under 200 characters.")
    _check_ai_rate_limit(user.id)
    try:
        return ai_service.describe_food(description)
    except ai_service.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        print(f"AI food search failed: {exc}", flush=True)
        # Show the real reason in the app (login-only endpoint, so this
        # stays private): a bare "couldn't work that one out" is useless
        # for diagnosing a dead model, a bad key, or an empty quota.
        raise HTTPException(status_code=502, detail=f"The AI couldn't work that one out ({str(exc)[:200]}).")


class CoachAskBody(BaseModel):
    question: str
    context: dict = {}


@app.post("/coach-ask")
def coach_ask(body: CoachAskBody, user=Depends(current_user)) -> dict:
    """Coach questions the on-device engine can't answer: ask Gemini, grounded
    in the diary context the app sends along. Login-only, own rate bucket
    (30/hour) so chatting can't starve scans or food search."""
    question = " ".join((body.question or "").split())
    if len(question) < 3:
        raise HTTPException(status_code=400, detail="Ask the coach something first.")
    if len(question) > 500:
        raise HTTPException(status_code=400, detail="Keep the question under 500 characters.")
    _check_ai_rate_limit(user.id, "coach question", _ai_coach_hits)
    try:
        return {"answer": ai_service.answer_coach(question, body.context or {})}
    except ai_service.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        print(f"AI coach failed: {exc}", flush=True)
        raise HTTPException(status_code=502, detail=f"The AI couldn't answer that ({str(exc)[:200]}).")


class AIEditBody(BaseModel):
    items: list = []
    text: str = ""
    prior_notes: list = []


def _sanitize_edit_items(raw: list) -> list:
    """Coerce the client's item list into the shape apply_ai_edit expects:
    dicts with a name and non-negative numbers. Raises 400 on an empty or
    unusable list — the AI has nothing to fix then."""
    if not isinstance(raw, list) or not raw:
        raise HTTPException(status_code=400, detail="Nothing to edit yet.")
    if len(raw) > 12:
        raise HTTPException(status_code=400, detail="Too many items to edit at once.")
    out = []
    for it in raw:
        if not isinstance(it, dict) or not (it.get("name") or "").strip():
            continue
        vals = {}
        for key in ("calories", "protein", "carbs", "fat"):
            try:
                vals[key] = max(0.0, float(it.get(key) or 0))
            except (TypeError, ValueError):
                vals[key] = 0.0
        w = it.get("weight_g")
        try:
            weight_g = float(w) if w is not None and float(w) > 0 else None
        except (TypeError, ValueError):
            weight_g = None
        out.append({
            "name": (it.get("name") or "").strip(),
            "weight_g": weight_g,
            "calories": round(vals["calories"], 1),
            "protein": round(vals["protein"], 1),
            "carbs": round(vals["carbs"], 1),
            "fat": round(vals["fat"], 1),
            "quantity_label": (it.get("quantity_label") or "").strip() or None,
        })
    if not out:
        raise HTTPException(status_code=400, detail="Nothing to edit yet.")
    return out


@app.post("/ai-edit")
def ai_edit(body: AIEditBody, user=Depends(current_user)) -> dict:
    """AI Edit: correct a scanned or logged meal in plain words, with the
    real AI (same Gemini tiers as /ai-food). Login-only, own rate bucket
    (30/hour) so edits can't starve scans or food search. When the AI is
    down, the app falls back to its on-device parser instead of failing."""
    text = " ".join((body.text or "").split())
    if len(text) < 3:
        raise HTTPException(status_code=400, detail="Say what to fix first.")
    if len(text) > 300:
        raise HTTPException(status_code=400, detail="Keep the fix under 300 characters.")
    items = _sanitize_edit_items(body.items or [])
    notes = [str(n) for n in (body.prior_notes or []) if str(n).strip()][:10]
    _check_ai_rate_limit(user.id, "AI edit", _ai_edit_hits)
    try:
        return ai_service.apply_ai_edit(items, text, notes)
    except ai_service.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        print(f"AI edit failed: {exc}", flush=True)
        raise HTTPException(status_code=502, detail=f"The AI couldn't apply that fix ({str(exc)[:200]}).")


def _should_persist_barcode(result: dict) -> bool:
    """Only cache lookups worth searching later. A nameless product with no
    nutrition at all ('Unknown product', all zeros) would pollute search with
    a junk 0-calorie entry — still return it for this scan, just don't save
    it. Named products (even 0-calorie ones like water) are always cached, so
    every scannable product stays searchable with matching numbers."""
    if (result.get("name") or "") != "Unknown product":
        return True
    return any((result.get(k) or 0) != 0 for k in ("kcal", "protein", "carbs", "fat"))


@app.get("/barcode/{code}")
def barcode_lookup(code: str, dbs=Depends(db.get_db)) -> dict:
    """Packaged-food lookup by barcode.

    Checks the bundled seed file (barcodes.json) first, then the database
    cache (every successful online lookup is saved there, so repeat scans
    are instant and survive restarts), then falls back to Open Food Facts,
    which covers millions of real products (free, no key).
    Returns the product name and per-100g macros, or 404 when unknown.
    """
    import json
    import urllib.request

    code = "".join(c for c in code if c.isdigit())
    if not 4 <= len(code) <= 20:
        raise HTTPException(status_code=400, detail="That doesn't look like a barcode.")

    if code in BARCODE_SEED:
        return {**BARCODE_SEED[code], "source": "cache"}
    try:
        row = dbs.get(db.Barcode, code)
    except Exception:  # noqa: BLE001 — a DB hiccup shouldn't block the lookup
        dbs.rollback()
        row = None
    if row:
        return {**row.data, "source": "cache"}

    url = f"https://world.openfoodfacts.org/api/v2/product/{code}.json"
    req = urllib.request.Request(url, headers={"User-Agent": "CalAI/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except Exception:
        raise HTTPException(status_code=502, detail="Couldn't reach the barcode database — try again.")
    if data.get("status") != 1:
        raise HTTPException(status_code=404, detail="Barcode not found — try searching the food list instead.")
    product = data.get("product", {}) or {}
    nutr = product.get("nutriments", {}) or {}
    per100 = nutr.get("energy-kcal_100g")
    if per100 is None:
        # fall back to kJ → kcal
        kj = nutr.get("energy_100g")
        per100 = round(kj / 4.184, 1) if kj else 0
    result = {
        "name": _english_name(product.get("product_name_en") or product.get("product_name") or "Unknown product"),
        "brand": product.get("brands") or "",
        "kcal": per100,
        "protein": nutr.get("proteins_100g", 0) or 0,
        "carbs": nutr.get("carbohydrates_100g", 0) or 0,
        "fat": nutr.get("fat_100g", 0) or 0,
        "serving": product.get("serving_size") or "100 g",
        "source": "openfoodfacts",
    }
    # Remember it in the database for repeat scans, and make it searchable now
    # — unless it's a nameless, nutritionless lookup (see _should_persist_barcode)
    # or its numbers are impossible (see _is_plausible).
    if _should_persist_barcode(result) and _is_plausible(result):
        try:
            entry = {k: v for k, v in result.items() if k != "source"}
            dbs.add(db.Barcode(code=code, data=entry))
            dbs.commit()
            food = _barcode_entry_to_food(entry)
            if food:
                ALL_FOODS.append(food)
        except Exception:  # noqa: BLE001 — e.g. a concurrent scan saved it first
            dbs.rollback()
    return result


def _build_food_item(ai_item: dict):
    """Apply the hybrid logic to one AI-detected item, or None to skip it.

    ai_item comes from the AI JSON: name, confidence, weight_g, calories,
    macros{protein, carbs, fat}. The AI's numbers are untrusted: a missing
    or zero weight can't be turned into a FoodItem (weight must be > 0),
    so such items are skipped instead of failing the whole scan; confidence
    is clamped into 0–1 (the model sometimes answers 85 for 85%); negative
    calories/macros/cups are clamped to 0.
    """
    name = ai_item.get("name", "unknown food")
    weight_g = float(ai_item.get("weight_g", 0) or 0)
    if weight_g <= 0:
        return None
    confidence = min(1.0, max(0.0, float(ai_item.get("confidence", 0) or 0)))
    cups = max(0.0, float(ai_item.get("volume_cups", 0) or 0))

    verified = food_db.get_verified(name)
    if verified is not None:
        # MATCH: trust the database, scale its per-100g values to the
        # AI-estimated weight.
        scale = weight_g / 100.0
        return FoodItem(
            detected_name=name,
            estimated_weight_g=weight_g,
            estimated_cups=cups,
            confidence_score=confidence,
            calories=round(verified["calories"] * scale, 1),
            protein_g=round(verified["protein"] * scale, 1),
            carbs_g=round(verified["carbs"] * scale, 1),
            fat_g=round(verified["fat"] * scale, 1),
            verification_status="verified",
        )

    # NO MATCH: use the AI's own estimates, scaled to the estimated weight.
    # (The AI's calories are for the portion it saw; we keep them as-is
    # when weight is missing, otherwise scale proportionally is unnecessary
    # because the AI already estimated for that portion.)
    macros = ai_item.get("macros", {}) or {}
    return FoodItem(
        detected_name=name,
        estimated_weight_g=weight_g,
        estimated_cups=cups,
        confidence_score=confidence,
        calories=max(0.0, float(ai_item.get("calories", 0) or 0)),
        protein_g=max(0.0, float(macros.get("protein", 0) or 0)),
        carbs_g=max(0.0, float(macros.get("carbs", 0) or 0)),
        fat_g=max(0.0, float(macros.get("fat", 0) or 0)),
        verification_status="ai_estimated",
    )


# Photo scans burn the same Gemini quota as AI search, so this endpoint is
# login-only, rate-limited, and size-capped like /ai-food — an open endpoint
# would let anyone with the public URL spend the owner's quota.
_MAX_SCAN_BYTES = 10 * 1024 * 1024  # 10 MB; phone photos are smaller


@app.post("/analyze-meal", response_model=MealAnalysis)
def analyze_meal(image: UploadFile = File(...), user=Depends(current_user)) -> MealAnalysis:
    """Upload a meal photo and get back its nutrition breakdown.

    Plain def (not async): FastAPI runs sync endpoints in a threadpool, so
    the blocking multi-model scan can't freeze the single Render worker for
    every other request meanwhile.
    """
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image file.")
    _check_ai_rate_limit(user.id, "scan")

    image_bytes = image.file.read(_MAX_SCAN_BYTES + 1)
    if len(image_bytes) > _MAX_SCAN_BYTES:
        raise HTTPException(status_code=413, detail="That photo is over 10 MB — try a smaller one.")
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        ai_result = ai_service.analyze_meal_image(image_bytes)
    except Exception as exc:  # noqa: BLE001 — every AI tier failed
        # Never silently log a fake meal: a dead AI is a 503, not a result.
        print(f"Meal scan failed on all AI tiers: {exc}", flush=True)
        raise HTTPException(status_code=503, detail="The AI couldn't analyze this photo right now — try again.")

    raw_items = ai_result.get("items", [])
    items = [item for item in (_build_food_item(i) for i in raw_items) if item is not None]

    # No food visible: say so plainly instead of returning an empty breakdown.
    # (Only when the AI itself saw nothing — items skipped for bad numbers
    # keep the AI's title rather than claiming no food was there.)
    meal_title = ai_result.get("meal_title", "Meal")
    if not raw_items:
        meal_title = "No food detected"

    return MealAnalysis(
        meal_title=meal_title,
        items=items,
        total_calories=round(sum(i.calories for i in items), 1),
        total_protein_g=round(sum(i.protein_g for i in items), 1),
        total_carbs_g=round(sum(i.carbs_g for i in items), 1),
        total_fat_g=round(sum(i.fat_g for i in items), 1),
    )


if __name__ == "__main__":
    # Production entry point: hosts like Render set PORT; default to 8000.
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
