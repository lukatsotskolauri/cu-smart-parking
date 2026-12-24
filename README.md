# Caucasus University Parking System

A smart parking assistant for the Caucasus University campus. It shows drivers **where** the free spots are,
**how long** they will stay free, and **which one suits them best**, and explains every AI decision in Georgian and
English.

Built as the course project for **Artificial Intelligence**.

> **Mock phase:** there are no real sensors, cameras or university systems yet. All external data is synthetic, and
> payments are always simulated.

![The campus picture with its three parking lots](frontend/src/map/campus-picture.jpg)

## Features

- **Live campus map:** 132 spots in three lots (West 52, Central 14, North-east 66), with statuses updated over a
  WebSocket and a route from the gate to the chosen spot
- **Booking:** prices by tariff, check-in with a button, a QR code or a photo of the license plate
- **Requests in plain language**, in Georgian or English
- **Recommendations** that combine search, rules, predictions and forecasts
- **Lecture schedule:** suggests bookings around lectures and notifies drivers when a lecture is cancelled
- **Forecasts** of occupancy and revenue
- **Admin panel:** dashboard, bookings, spots, tariffs, users, rules and an audit log
- Georgian and English, day and night mode, phone to laptop

## AI areas

| Area | Methods | Used for | Code in `backend/app/ai` |
|---|---|---|---|
| Search | BFS, DFS, Greedy, A*, Minimax / Alpha-Beta | Route to the best spot, choosing a section at peak hours | `search`, `adversarial` |
| Knowledge | Facts and rules, forward chaining, model checking | Who may book which spot, with a proof | `knowledge` |
| Uncertainty | Naive Bayes, HMM | Chance that a spot is free, or soon will be | `probability` |
| Optimization | CSP | Assigning drivers and balancing the load of sections | `csp` |
| Machine Learning | Regression, K-means | Occupancy and revenue forecasts, driver groups | `ml` |
| Neural Networks | LSTM, CNN | Occupancy forecasts, reading license plates | `neural`, `vision` |
| NLP | Rule-based parser (Georgian, English) | Booking and price requests | `nlp` |

The parking assistant (`agent.py`) connects these areas as an agent: perceive → decide → act.

## Quick start

You need Docker, [uv](https://docs.astral.sh/uv/), Node 20+ and GNU make.

```bash
make install    # backend and frontend dependencies
make seed       # start the DB and fill it with synthetic data (replaces all data in it)
make train      # train the models, a few minutes; without them the forecasts are unavailable
make dev        # backend on :8000, frontend on :5173
```

Open http://localhost:5173 and log in with a demo account. `make seed` creates them:

| Account | Email | Password |
|---|---|---|
| Student | `student@cu.example` | `student123` |
| Staff | `staff@cu.example` | `staff123` |
| VIP member | `vip@cu.example` | `vip123` |
| Admin | `admin@cu.example` | `admin123` |

The defaults work without configuration. To change them, copy `.env.example` to `.env`.

<details>
<summary>Without make</summary>

```bash
docker compose up -d --wait db

cd backend
uv sync --extra ocr
uv run alembic upgrade head
uv run python -m app.datasources.mock.seed    # replaces all data in the DB
uv run python -m scripts.train_models
uv run python -m scripts.train_plate_cnn
uv run uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

</details>

## Commands

| Command | What it does |
|---|---|
| `make dev` | Starts the DB, applies migrations, runs backend and frontend |
| `make test` | Runs pytest, the translation check and the frontend tests |
| `make lint` / `make fmt` | Checks / formats the code |
| `make seed` | **Replaces all data** in the DB with synthetic data |
| `make train` | Trains the models and prints their metrics; run it again after `make seed` |
| `make evaluate` | Tests the predictions on the last two weeks of the history, which they have not seen |
| `make occupancy` | Prints the occupancy of one weekday, hour by hour |
| `make down` | Stops the DB |

## API and virtual clock

The API documentation is at http://localhost:8000/docs. To try it, get a token from `POST /api/auth/login` and paste
it under "Authorize".

The app runs on a virtual clock. The synthetic history covers 2026-09-20 to 2026-12-19, so in dev mode the clock starts
on Friday 2026-12-18 at 09:45 each time the backend starts. You can move it within that period and change its speed:

```bash
curl -X POST localhost:8000/api/dev/clock -H "Content-Type: application/json" \
  -d '{"set": "2026-12-16T09:45:00+04:00", "speed": 60}'
```

`"speed": 0` freezes the time, and `{"reset": true}` returns to the start.

## Project structure

```
backend/                FastAPI, SQLAlchemy, Alembic, PostgreSQL 16
  app/ai/               the AI algorithms
  app/api/              HTTP and WebSocket endpoints
  app/services/         business logic
  app/datasources/      DataSource interface and the synthetic data
  app/simulation/       simulator that compares AI with random spot choice (API only)
  scripts/              training, evaluation and reports
  tests/                pytest
frontend/               React, TypeScript, Vite, Tailwind CSS
  src/pages/            the screens
  src/map/              the campus map
  src/locales/          Georgian and English texts
```

[CLAUDE.md](CLAUDE.md) has the project rules and design decisions, [CHANGELOG.md](CHANGELOG.md) the history.
