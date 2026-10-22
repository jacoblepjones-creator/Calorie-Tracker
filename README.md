# Cal AI — calorie-tracking app

Snap a meal photo, get its nutrition breakdown. A vision AI detects each food
and estimates its weight; a local verified food database supplies trusted
calorie numbers when the food is recognized (the "hybrid" pipeline). The web
UI is a Calo-style diary: calorie ring, macro goals, meal logging, barcode
scanning, searchable food database with a portion editor, water + weight
tracking — no accounts, no paywalls.

## Setup

```bash
cd app
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
# from the app/ folder, with the venv activated
uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API page.

## The web UI

The app serves a phone-friendly diary at `/` — no extra setup:

1. Start the server as above (`uvicorn main:app --reload`).
2. Open http://127.0.0.1:8000/ (on your phone's browser use your computer's
   local IP instead of `127.0.0.1`, same Wi-Fi).
3. Tap the green **+** → take a photo, search 70+ foods, or scan a barcode.

Everything is stored on-device (localStorage). Photo analysis needs the
server; the diary, food search, and barcode lookup work through it.

## Your diary, on the server (accounts + sync)

The app has real accounts now. Sign up in the app (username + password —
passwords are salted + hashed, never stored raw), and your diary syncs to
the server database:

- Every change saves instantly on your phone, then syncs in the background.
- Log in on another device and your diary is there — last 7 days included.
- Works offline: changes queue and sync when you're back online.

The database is chosen by `DATABASE_URL`:
- Local dev: SQLite file `calai.db`, zero setup (created automatically).
- Production: set `DATABASE_URL` to a Postgres URL (Render's free Postgres
  is wired in `render.yaml` — the Blueprint creates it for you).

API: `POST /auth/signup`, `POST /auth/login`, `POST /auth/logout`,
`GET /auth/me`, `GET /diary?date=YYYY-MM-DD`, `PUT /diary?date=...`,
`GET /diary/dates?days=7`. Diary calls need `Authorization: Bearer <token>`.

## Install as an app (iPhone)

It's a PWA — put it on your home screen and launch full-screen:

1. Start the server, find your computer's local IP
   (Mac: System Settings → Wi-Fi → Details, looks like `192.168.1.x`).
2. On your iPhone (same Wi-Fi), open Safari → `http://192.168.1.x:8000/`.
3. **Share** → **Add to Home Screen** → **Add** → launch **Cal AI**.

## Use the real AI (free)

Without a key the app runs in **mock mode** (clearly labeled). For real photo
analysis, get a free key at https://aistudio.google.com/apikey and set it as
an environment variable — never paste it into code:

```bash
export GOOGLE_API_KEY="your-key-here"
uvicorn main:app --reload
```

## Going production (public URL, always on)

The dev server above only lives on your computer. For a real deployment:

**Option A — Render (recommended, free):**
1. Push this `app/` folder to a GitHub repo.
2. Render dashboard → New → Blueprint → select the repo (`render.yaml` is included).
3. Dashboard → Environment → add `GOOGLE_API_KEY` and paste your Gemini key.
4. Open the public URL Render gives you. Add it to your iPhone home screen.

**Option B — Hugging Face Spaces (free, Docker):**
1. Create a Space with the Docker SDK, upload this folder (`Dockerfile` included).
2. Space Settings → Variables → add `GOOGLE_API_KEY` as a secret.
3. Open the Space URL on your phone.

**Option C — any Docker host (Fly.io, VPS):**
```bash
docker build -t cal-ai .
docker run -e GOOGLE_API_KEY="your-key" -e PORT=8000 -p 8000:8000 cal-ai
```

Notes:
- Hosts set `PORT` themselves; the app reads it automatically.
- Barcode lookup uses Open Food Facts (free, no key needed).
- Render's free tier sleeps after inactivity — first load takes ~30s to wake.

## Try it

```bash
# health check
curl http://127.0.0.1:8000/health

# analyze a meal photo (mock mode works with any image file)
curl -X POST http://127.0.0.1:8000/analyze-meal \
  -F "image=@/path/to/meal-photo.jpg"

# search the food database
curl "http://127.0.0.1:8000/foods?q=rice"

# barcode lookup (Coca-Cola)
curl http://127.0.0.1:8000/barcode/5449000000996
```

## Project layout

- `main.py` — FastAPI app: `/health`, `/analyze-meal`, `/foods`, `/barcode/{code}`
- `models.py` — Pydantic models (`FoodItem`, `MealAnalysis`)
- `ai_service.py` — vision AI (env key → SDK, else skill CLI, else mock)
- `food_db.py` — verified nutrition database with fuzzy matching (hybrid pipeline)
- `foods.py` — 70+ searchable foods with servings (manual logging + portion editor)
- `static/index.html` — Calo-style diary web UI (served at `/`, no build step)
- `render.yaml` / `Dockerfile` — one-click production deploys
