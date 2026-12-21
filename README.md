# Caucasus University Parking System

AI course project: a smart parking assistant. It is currently in the **mock data phase**. See `CLAUDE.md` for goals and rules.

## Quick start

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), Node 20+, GNU make..


```bash
cp .env.example .env    # optional; defaults work out of the box
make install            # backend (uv) + frontend (npm) deps
make dev                # DB + migrations + backend :8000 + frontend :5173
```

Open http://localhost:5173. The page calls `GET /api/health` and shows the result.

Without make: `docker compose up -d`, then `cd backend && uv run alembic upgrade head && uv run uvicorn app.main:app --reload`
and `cd frontend && npm run dev`.
