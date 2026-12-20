# Caucasus University Parking System

University course project for the **Artificial Intelligence** course.

> **Mock phase.** No real sensors, cameras or university systems exist yet. All external
> data comes from `MockDataSource` (`backend/app/datasources/mock.py`), accessed only
> through the `DataSource` interface. Real adapters (sensors, cameras, timetable API) come later.

## 1. Project goal

In a large parking area, show drivers:
- **where** the free spots are,
- **how long** they will stay free,
- **which spot is most convenient** for them.

Syllabus topics the project must demonstrate (each lives in `backend/app/ai/<module>`):

| Topic | Module |
|---|---|
| AI agents (the parking assistant as an agent; perceive → decide → act) | across modules |
| Search: BFS, DFS, Greedy best-first, A* | `ai/search` |
| Minimax / Alpha-Beta pruning | `ai/adversarial` |
| Logic and rules | `ai/logic` |
| Probability: Bayes, HMM | `ai/probability` |
| Optimization and CSP | `ai/csp` |
| ML: regression, clustering | `ai/ml` |
| Neural networks: CNN, RNN/LSTM | `ai/vision` |
| NLP (Georgian + English) | `ai/nlp` |

## 2. Rules

- **i18n:** every UI string goes through an i18n key, never hardcoded. Georgian (`ka`) and
  English (`en`) must both be complete (`frontend/src/i18n/locales/*.json`).
  `npm run check:i18n` fails if the key sets differ. Default language: `ka`.
- **Day/Night mode everywhere.** Use theme tokens (`bg-surface`, `text-fg`, `bg-status-*`, …
  defined in `frontend/src/index.css`), not raw colors that only work in one theme.
- **Mobile-first and responsive** (phone, tablet, laptop). Write base styles for phones and
  add `sm:`/`md:`/`lg:` breakpoints on top.
- **Time zone: `Asia/Tbilisi`** for display, DB session (`PGTZ`) and formatting.
- **Every AI decision returns an `explanation`** — `app.core.explanation.Explanation`
  `{ka, en}`, a short human-readable reason, so the UI can show why the algorithm chose something.
- **Every new piece of logic gets pytest tests** (`backend/tests`).
- **Virtual clock:** all time-dependent logic uses `app.core.clock.get_clock().now()` (or the
  `get_clock` FastAPI dependency), **never `datetime.now()`** directly. It supports freezing,
  jumping and speeding up time for demos. Ruff's `DTZ` rules enforce this outside `clock.py`.
- **Data access:** code talks only to `app.datasources.DataSource` via `get_data_source()`,
  never to `MockDataSource` directly.

## 3. Status colors

| Status | Color | Tokens |
|---|---|---|
| Free | green | `bg-status-free text-status-free-fg` |
| Booked | yellow | `bg-status-booked text-status-booked-fg` |
| Occupied | red | `bg-status-occupied text-status-occupied-fg` |
| Predicted / leaving soon | blue | `bg-status-predicted text-status-predicted-fg` |

Each fill/foreground pair has a contrast ratio of at least 4.5:1 in both the light and dark themes. Always
use the pair together.

## 4. Layout and commands

```
backend/            FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, pytest (managed with uv)
  app/api/          HTTP routers (mounted under /api)
  app/core/         config, db, virtual clock, Explanation model
  app/datasources/  DataSource interface + MockDataSource (adapter pattern)
  app/ai/           search, logic, csp, adversarial, probability, ml, nlp, vision
  alembic/          migrations (0001 enables btree_gist)
frontend/           React + Vite + TS, Tailwind v4, react-router, i18next, TanStack Query, zustand
docker-compose.yml  PostgreSQL 16 (host port 5433 by default; set POSTGRES_PORT in .env)
```

- `make dev`: starts the DB, migrates, and runs the backend (:8000) and frontend (:5173, proxies `/api`)
- `make test`: runs pytest and the i18n parity check
- `make lint` / `make fmt`: runs ruff, eslint, tsc and prettier
- `make seed`: loads mock data into the DB (placeholder until models exist)
