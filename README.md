# Caucasus University Parking System

AI course project: a smart parking assistant. It is currently in the **mock data phase**. See `CLAUDE.md` for goals and rules.

## Quick start

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), Node 20+, GNU make..


```bash
cp .env.example .env    # optional; defaults work out of the box
make install            # backend (uv) + frontend (npm) deps
make dev                # DB + migrations + backend :8000 + frontend :5173
```

Run `make seed` to fill the database with synthetic data (it replaces whatever is there), then
`make occupancy` to see one weekday hour by hour. The data covers 2026-09-20 to 2026-12-19, so in dev mode the
clock starts on Friday 2026-12-18 at 09:45 each time the backend starts. Move the
virtual clock anywhere in that window (`speed` 0 freezes time, `{"reset": true}` returns to the start):

```bash
curl -X POST localhost:8000/api/dev/clock -H "Content-Type: application/json" \
  -d '{"set": "2026-12-16T09:45:00+04:00", "speed": 60}'
```

API documentation: http://localhost:8000/docs. To try it, get a token from `POST /api/auth/login`
(for example `student@cu.example` / `student123`) and paste it under "Authorize".

Open http://localhost:5173. The page calls `GET /api/health` and shows the result.

Without make: `docker compose up -d`, then `cd backend && uv run alembic upgrade head && uv run uvicorn app.main:app --reload`
and `cd frontend && npm run dev`.
