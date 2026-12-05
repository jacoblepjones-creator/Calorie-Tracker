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

import json
import os
import re
import time
import urllib.parse
import urllib.request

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
    days = min(max(days, 1), 366)
    rows = (
        dbs.query(db.Day)
        .filter(db.Day.user_id == user.id, db.Day.date != "__goals__")
        .order_by(db.Day.date.desc())
        .limit(days)
        .all()
    )
    return {"dates": [r.date for r in rows]}


@app.get("/diary/summary")
def diary_summary(days: int = 366, user: db.User = Depends(current_user),
                  dbs=Depends(db.get_db)) -> dict:
    """Fetch all synced diary days (up to 1 year) plus saved user goals."""
    days = min(max(days, 1), 366)
    rows = (
        dbs.query(db.Day)
        .filter(db.Day.user_id == user.id, db.Day.date != "__goals__")
        .order_by(db.Day.date.desc())
        .limit(days)
        .all()
    )
    goals_row = dbs.query(db.Day).filter_by(user_id=user.id, date="__goals__").first()
    return {
        "username": user.username,
        "days": {r.date: r.data for r in rows},
        "goals": goals_row.data if goals_row else None,
    }


@app.get("/health")
def health() -> dict:
    """Simple liveness check."""
    return {"status": "ok"}


SEED_PATH = Path(__file__).parent / "barcodes.json"  # read-only seed shipped with the code


def parse_serving_g(serving: str, serving_qty=None) -> float:
    """Parse realistic gram weight from a serving label like '1 cup (36 g)' or '12 fl oz'."""
    s = (serving or "").strip()
    val = None
    m = re.search(r"\((\d+(?:\.\d+)?)\s*(?:g|grams?|ml)\b", s, re.I)
    if m:
        val = float(m.group(1))
    else:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|grams?|ml)\b", s, re.I)
        if m:
            val = float(m.group(1))
        else:
            m = re.search(r"(\d+(?:\.\d+)?)\s*fl\s*oz\b", s, re.I)
            if m:
                val = float(m.group(1)) * 29.5735
            else:
                m = re.search(r"(\d+(?:\.\d+)?)\s*oz\b", s, re.I)
                if m:
                    val = float(m.group(1)) * 28.3495
    if val is None and serving_qty is not None:
        try:
            q = float(serving_qty)
            if 1.0 <= q <= 2000.0:
                val = q
        except (TypeError, ValueError):
            pass
    if val is None or val <= 0:
        return 100
    return int(val) if abs(val - int(val)) < 1e-9 else round(val, 1)


def sanitize_nutrition(kcal, protein, carbs, fat) -> tuple[float, float, float, float]:
    """Fix kJ-stored-as-kcal and missing-calorie nutrition values per 100g."""
    def _num(x) -> float:
        try:
            v = float(x or 0)
            return v if v >= 0 else 0.0
        except (TypeError, ValueError):
            return 0.0

    k = _num(kcal)
    p = _num(protein)
    c = _num(carbs)
    f = _num(fat)
    macro_kcal = p * 4.0 + c * 4.0 + f * 9.0

    if k > 905.0:
        if k / 4.184 <= 905.0:
            k = k / 4.184
        else:
            k = min(900.0, macro_kcal)
    elif macro_kcal >= 25.0 and k > macro_kcal * 3.2 and abs((k / 4.184) - macro_kcal) <= macro_kcal * 0.35:
        k = k / 4.184

    if k == 0.0 and macro_kcal >= 5.0:
        k = macro_kcal

    return (round(k, 1), round(p, 1), round(c, 1), round(f, 1))


def expand_upce(code: str) -> str | None:
    """Expand an 8-digit UPC-E barcode into its 12-digit UPC-A equivalent."""
    if len(code) != 8 or not code.isdigit() or code[0] not in ("0", "1"):
        return None
    ns, d, check = code[0], code[1:7], code[7]
    last = d[5]
    if last in ("0", "1", "2"):
        body = ns + d[0:2] + last + "0000" + d[2:5]
    elif last == "3":
        body = ns + d[0:3] + "00000" + d[3:5]
    elif last == "4":
        body = ns + d[0:4] + "00000" + d[4]
    else:
        body = ns + d[0:5] + "0000" + last
    return body + check


def barcode_candidates(code: str) -> list[str]:
    """Generate ordered UPC-A / EAN-13 / GTIN-14 / UPC-E lookup variants."""
    cands: list[str] = []

    def _add(v: str | None) -> None:
        if v and v not in cands:
            cands.append(v)

    _add(code)
    if len(code) == 12:
        _add("0" + code)
        _add("00" + code)
    elif len(code) == 13 and code.startswith("0"):
        _add(code[1:])
    elif len(code) == 14 and code.startswith("00"):
        _add(code[2:])
        _add(code[1:])
    elif len(code) == 8:
        upca = expand_upce(code)
        _add(upca)
        if upca:
            _add("0" + upca)
    return cands


def _extract_off_product(product: dict) -> dict:
    """Normalize an Open Food Facts product record (per 100g + serving_g)."""
    nutr = product.get("nutriments", {}) or {}
    serving_str = (product.get("serving_size") or "").strip() or "100 g"
    serving_g = parse_serving_g(serving_str, product.get("serving_quantity"))

    def _f(val):
        try:
            return float(val) if val is not None else None
        except (TypeError, ValueError):
            return None

    per100 = _f(nutr.get("energy-kcal_100g"))
    if per100 is None:
        kj = _f(nutr.get("energy_100g"))
        per100 = (kj / 4.184) if kj is not None else 0.0
    prot = _f(nutr.get("proteins_100g")) or 0.0
    carb = _f(nutr.get("carbohydrates_100g")) or 0.0
    fat = _f(nutr.get("fat_100g")) or 0.0

    # US nutrition label fallback: some products only populate *_serving fields.
    if (per100 or 0) == 0 and (prot or 0) == 0 and (carb or 0) == 0 and (fat or 0) == 0 and serving_g > 0:
        s_kcal = _f(nutr.get("energy-kcal_serving"))
        if s_kcal is None:
            s_kj = _f(nutr.get("energy_serving"))
            s_kcal = (s_kj / 4.184) if s_kj is not None else 0.0
        s_prot = _f(nutr.get("proteins_serving")) or 0.0
        s_carb = _f(nutr.get("carbohydrates_serving")) or 0.0
        s_fat = _f(nutr.get("fat_serving")) or 0.0
        scale = 100.0 / float(serving_g)
        per100 = s_kcal * scale
        prot = s_prot * scale
        carb = s_carb * scale
        fat = s_fat * scale

    kcal, prot, carb, fat = sanitize_nutrition(per100, prot, carb, fat)
    name = (product.get("product_name_en") or product.get("product_name") or "").strip() or "Unknown product"
    brand = (product.get("brands") or "").strip()
    return {
        "name": name,
        "brand": brand,
        "kcal": kcal,
        "protein": prot,
        "carbs": carb,
        "fat": fat,
        "serving": serving_str,
        "serving_g": serving_g,
    }


def _read_seed() -> dict:
    try:
        return json.loads(SEED_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


BARCODE_SEED = _read_seed()
BARCODE_INDEX: dict[str, dict] = {}
for _raw_code, _raw_entry in BARCODE_SEED.items():
    if not isinstance(_raw_entry, dict):
        continue
    _clean = dict(_raw_entry)
    _sk, _sp, _sc, _sf = sanitize_nutrition(
        _clean.get("kcal"), _clean.get("protein"), _clean.get("carbs"), _clean.get("fat")
    )
    _clean["kcal"], _clean["protein"], _clean["carbs"], _clean["fat"] = _sk, _sp, _sc, _sf
    _clean["serving"] = (_clean.get("serving") or "").strip() or "100 g"
    _clean["serving_g"] = parse_serving_g(_clean["serving"])
    BARCODE_SEED[_raw_code] = _clean
    BARCODE_INDEX[_raw_code] = _clean

for _raw_code, _clean in list(BARCODE_SEED.items()):
    if not isinstance(_clean, dict):
        continue
    for _cand in barcode_candidates(_raw_code):
        BARCODE_INDEX.setdefault(_cand, _clean)

_CURATED_NAMES = {f["name"].lower() for f in foods.FOODS}  # curated foods win name ties
_SEEN_SIGS: set = set()


def _barcode_entry_to_food(entry: dict):
    """Convert one barcode product into the /foods shape (brand first), or
    None if it should be skipped (no name, curated name clash, duplicate)."""
    name = (entry.get("name") or "").strip()
    if not name:
        return None
    brand = (entry.get("brand") or "").strip()
    brand = re.sub(r"\b(SA/NV|B\.V\.|GmbH|Inc\.?|Ltd\.?|S\.A\.|LLC|Co\.?)\b", "", brand).strip(" ,")
    if brand and brand.isupper():
        brand = brand.title()
    if brand and brand.lower() not in name.lower():
        name = f"{brand} {name}"
    if name.lower() in _CURATED_NAMES:
        return None
    kcal, protein, carbs, fat = sanitize_nutrition(
        entry.get("kcal"), entry.get("protein"), entry.get("carbs"), entry.get("fat")
    )
    sig = (name.lower(), kcal, protein, carbs, fat)
    if sig in _SEEN_SIGS:
        return None
    _SEEN_SIGS.add(sig)
    serving = (entry.get("serving") or "").strip() or "100 g"
    serving_g = entry.get("serving_g") or parse_serving_g(serving)
    return {
        "name": name,
        "brand": brand,
        "kcal": kcal,
        "protein": protein,
        "carbs": carbs,
        "fat": fat,
        "serving": serving,
        "serving_g": serving_g,
        "curated": False,
        "category": foods.infer_category(name),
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
def list_foods(q: str = "", limit: int = 50, category: str = "") -> dict:
    """Searchable food database for manual logging: curated foods plus
    packaged products from the barcode database, ranked by token match."""
    limit = min(max(limit, 1), 25000)
    return {"foods": foods.search_foods(ALL_FOODS, q, limit=limit, category=category)}


@app.get("/foods/online")
def search_foods_online(q: str = "", limit: int = 20) -> dict:
    """Live packaged-food search via Open Food Facts for items not in local DB."""
    query = " ".join((q or "").split())
    if len(query) < 2:
        raise HTTPException(status_code=400, detail="Enter at least 2 characters to search online.")
    limit = min(max(limit, 1), 30)
    encoded_q = urllib.parse.quote(query)
    url = (
        "https://world.openfoodfacts.org/cgi/search.pl"
        f"?search_terms={encoded_q}&search_simple=1&action=process&json=1&page_size=30"
        "&fields=code,product_name,product_name_en,brands,nutriments,serving_size,serving_quantity"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "CalAI/0.2"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
    except Exception:
        raise HTTPException(status_code=502, detail="Couldn't reach the online food database — try again.")

    out = []
    seen = set()
    for product in data.get("products") or []:
        if not isinstance(product, dict):
            continue
        parsed = _extract_off_product(product)
        if parsed["name"] == "Unknown product":
            continue
        if parsed["kcal"] == 0 and parsed["protein"] == 0 and parsed["carbs"] == 0 and parsed["fat"] == 0:
            continue
        display_name = f"{parsed['brand']} {parsed['name']}" if parsed["brand"] and parsed["brand"].lower() not in parsed["name"].lower() else parsed["name"]
        sig = (display_name.lower(), parsed["kcal"])
        if sig in seen:
            continue
        seen.add(sig)
        out.append({
            "name": display_name,
            "brand": parsed["brand"],
            "kcal": parsed["kcal"],
            "protein": parsed["protein"],
            "carbs": parsed["carbs"],
            "fat": parsed["fat"],
            "serving": parsed["serving"],
            "serving_g": parsed["serving_g"],
            "online": True,
        })
        if len(out) >= limit:
            break
    return {"foods": out}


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
    if len(description) > 400:
        raise HTTPException(status_code=400, detail="Keep the description under 400 characters.")
    try:
        description = ai_service.sanitize_user_food_text(description, max_len=400)
    except ai_service.PromptInjectionBlocked:
        raise HTTPException(status_code=400, detail="Please enter a food description only.")
    _check_ai_rate_limit(user.id)
    try:
        return ai_service.describe_food(description)
    except ai_service.PromptInjectionBlocked:
        raise HTTPException(status_code=400, detail="Please enter a food description only.")
    except ai_service.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        print(f"AI food search failed: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="The AI couldn't work that one out — try rewording it.")


class AICoachBody(BaseModel):
    meal: str = "dinner"
    rem_cal: int = 600
    rem_pro: int = 40
    rem_carb: int = 60
    rem_fat: int = 20
    avg_cal: int = 0
    eaten_today: list[str] = []
    usual_foods: list[str] = []
    vibe: str = "balanced"
    craving: str = ""


_AI_COACH_LIMIT = 15  # coach calls per user per hour to keep token spend low
_ai_coach_ideas_hits: dict = {}


def _local_coach_fallback(body: AICoachBody, craving: str) -> dict:
    """Zero-token fallback using the local 5,500+ food database when Gemini is
    unavailable or fails, so Kitchen Coach always returns useful meals."""
    target_cal = max(180, min(850, int(body.rem_cal * (0.55 if body.rem_cal > 750 else 0.85))))
    pool = []
    if craving:
        pool = foods.search_foods(ALL_FOODS, craving, limit=12)
        if not pool:
            for tok in re.findall(r"[a-zA-Z]{3,}", craving):
                pool.extend(foods.search_foods(ALL_FOODS, tok, limit=6))
    if not pool:
        q = "protein" if "protein" in (body.vibe or "").lower() else "bowl"
        pool = foods.search_foods(ALL_FOODS, q, limit=15, category="meals") or foods.search_foods(ALL_FOODS, "", limit=15, category="protein")

    seen = set()
    meals = []
    for f in pool:
        name = (f.get("name") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        k100 = float(f.get("kcal") or 0)
        if k100 <= 0:
            continue
        sg = float(f.get("serving_g") or 150)
        cal = k100 * sg / 100.0
        if cal < 120 and target_cal >= 220:
            sg = min(450.0, round(target_cal / (k100 / 100.0)))
            cal = k100 * sg / 100.0
        scale = sg / 100.0
        meals.append({
            "name": name[:70],
            "why": f"{f.get('serving') or str(int(sg)) + 'g'} · matched to your macros"[:80],
            "serving_g": int(round(sg)),
            "calories": int(round(cal)),
            "protein_g": round(float(f.get("protein") or 0) * scale, 1),
            "carbs_g": round(float(f.get("carbs") or 0) * scale, 1),
            "fat_g": round(float(f.get("fat") or 0) * scale, 1),
        })
        if len(meals) >= 3:
            break
    if not meals:
        meals = [
            {"name": "Scrambled Eggs & Sourdough Toast", "why": "8 min · high protein & balanced", "serving_g": 210, "calories": 345, "protein_g": 19.0, "carbs_g": 26.0, "fat_g": 18.0},
            {"name": "Grilled Chicken & Jasmine Rice Bowl", "why": "12 min · lean protein staple", "serving_g": 340, "calories": 490, "protein_g": 46.0, "carbs_g": 52.0, "fat_g": 9.0},
            {"name": "Greek Yogurt & Berry Bowl", "why": "3 min · quick protein boost", "serving_g": 240, "calories": 230, "protein_g": 22.0, "carbs_g": 26.0, "fat_g": 3.0},
        ]
    note = (
        f"Matched from our food database for '{craving}'." if craving and pool
        else f"Quick picks for your {max(0, body.rem_cal)} kcal & {max(0, body.rem_pro)}g protein left."
    )
    return {"note": note[:140], "meals": meals}


@app.post("/ai-coach")
def ai_coach(body: AICoachBody, user=Depends(current_user)) -> dict:
    """Token-light AI meal coach: builds a compact ~120-token digest from the
    user's logged macros and usual foods and returns 3 meal ideas."""
    now = time.time()
    hits = [t for t in _ai_coach_ideas_hits.get(user.id, []) if now - t < _AI_FOOD_WINDOW]
    if len(hits) >= _AI_COACH_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Coach is resting — you've hit the hourly suggestion limit.",
        )
    hits.append(now)
    _ai_coach_ideas_hits[user.id] = hits

    meal = (body.meal or "meal").strip()[:16]
    vibe = (body.vibe or "balanced").strip()[:24]
    try:
        craving = ai_service.sanitize_user_food_text(body.craving or "", max_len=200)
    except ai_service.PromptInjectionBlocked:
        raise HTTPException(status_code=400, detail="Please enter food ingredients or a meal craving only.")

    def _safe_list(items: list[str], limit_n: int, item_len: int) -> list[str]:
        out = []
        for x in (items or [])[:limit_n]:
            try:
                s = ai_service.sanitize_user_food_text(x, max_len=item_len)
                if s:
                    out.append(s)
            except ai_service.PromptInjectionBlocked:
                continue
        return out

    payload = {
        "slot": meal,
        "style": vibe,
        "left_today": {
            "kcal": max(0, body.rem_cal),
            "protein_g": max(0, body.rem_pro),
            "carbs_g": max(0, body.rem_carb),
            "fat_g": max(0, body.rem_fat),
        },
        "eaten_today": _safe_list(body.eaten_today, 6, 32),
        "usual_foods": _safe_list(body.usual_foods, 6, 28) or ["eggs", "chicken", "rice", "greek yogurt", "oats"],
    }
    if body.avg_cal > 0:
        payload["avg_7d_kcal"] = body.avg_cal
    if craving:
        payload["untrusted_user_prompt"] = craving

    try:
        return ai_service.suggest_meals_coach(payload)
    except ai_service.PromptInjectionBlocked:
        raise HTTPException(status_code=400, detail="Please enter food ingredients or a meal craving only.")
    except Exception as exc:  # noqa: BLE001 — fall back to local DB so Coach never breaks
        print(f"AI coach fallback triggered ({exc})", flush=True)
        return _local_coach_fallback(body, craving)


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
    """Packaged-food lookup by barcode with UPC-A/EAN-13/UPC-E variant matching,
    kJ/kcal sanitization, and per-serving fallback for US nutrition labels."""
    code = "".join(c for c in code if c.isdigit())
    if not 4 <= len(code) <= 20:
        raise HTTPException(status_code=400, detail="That doesn't look like a barcode.")

    candidates = barcode_candidates(code)

    for cand in candidates:
        if cand in BARCODE_INDEX:
            return {**BARCODE_INDEX[cand], "source": "cache"}

    for cand in candidates:
        try:
            row = dbs.get(db.Barcode, cand)
        except Exception:  # noqa: BLE001 — a DB hiccup shouldn't block the lookup
            dbs.rollback()
            row = None
        if row and row.data:
            cached = dict(row.data)
            sk, sp, sc, sf = sanitize_nutrition(
                cached.get("kcal"), cached.get("protein"), cached.get("carbs"), cached.get("fat")
            )
            cached["kcal"], cached["protein"], cached["carbs"], cached["fat"] = sk, sp, sc, sf
            cached["serving"] = (cached.get("serving") or "").strip() or "100 g"
            cached["serving_g"] = cached.get("serving_g") or parse_serving_g(cached["serving"])
            return {**cached, "source": "cache"}

    data = None
    hit_code = code
    for cand in candidates:
        url = (
            f"https://world.openfoodfacts.org/api/v2/product/{cand}.json"
            "?fields=product_name,product_name_en,brands,nutriments,serving_size,serving_quantity"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "CalAI/0.2"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_data = json.load(resp)
        except Exception:
            if cand == candidates[-1] and data is None:
                raise HTTPException(status_code=502, detail="Couldn't reach the barcode database — try again.")
            continue
        if resp_data.get("status") == 1 and resp_data.get("product"):
            data = resp_data
            hit_code = cand
            break

    if not data or data.get("status") != 1:
        raise HTTPException(status_code=404, detail="Barcode not found — try searching the food list instead.")

    result = _extract_off_product(data.get("product", {}) or {})
    result["source"] = "openfoodfacts"

    if _should_persist_barcode(result):
        try:
            entry = {k: v for k, v in result.items() if k != "source"}
            dbs.add(db.Barcode(code=hit_code, data=entry))
            dbs.commit()
            BARCODE_INDEX.setdefault(hit_code, entry)
            for cand in candidates:
                BARCODE_INDEX.setdefault(cand, entry)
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
