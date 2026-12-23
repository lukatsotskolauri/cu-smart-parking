# Caucasus University Parking System

University course project for the **Artificial Intelligence** course.

> **Mock phase.** No real sensors, cameras or university systems exist yet. All external
> data comes from `MockDataSource` (`backend/app/datasources/mock/`), accessed only
> through the `DataSource` interface. Real adapters (sensors, cameras, timetable API) come later.

## 1. Project goal

In a large parking area, show drivers:
- **where** the free spots are,
- **how long** they will stay free,
- **which spot is most convenient** for them.

### The 7 required AI areas

The course requires all of them. Every AI feature belongs to **exactly one** area.

| Area (docstring tag) | UI key | Content | Module in `backend/app/ai` |
|---|---|---|---|
| Search | `search` | BFS, DFS, Greedy best-first, A*, Minimax / Alpha-Beta | `search`, `adversarial` |
| Knowledge | `knowledge` | knowledge representation, knowledge base: facts and rules, forward chaining, model checking | `knowledge` (`logic`: old names) |
| Uncertainty | `uncertainty` | Bayes, HMM | `probability` |
| Optimization | `optimization` | CSP, zone balancing | `csp` |
| Machine Learning | `machine_learning` | regression, clustering | `ml` |
| Neural Networks | `neural_networks` | CNN, RNN/LSTM | `neural` (LSTM), `vision` (plate CNN, EasyOCR) |
| NLP | `nlp` | Georgian and English booking and price requests | `nlp` |

The parking assistant as an agent (perceive → decide → act) connects the areas; it is not an area itself.

### Defense

The defense takes **10 minutes, so the demo script must fit in 8**. Check that a new feature can be shown
within that time.

## 2. Rules

- **i18n:** every UI string goes through an i18n key, never hardcoded. Georgian (`ka`) and
  English (`en`) must both be complete (`frontend/src/locales/*.json`).
  `npm run i18n:check` fails if the key sets differ. Default language: `ka`.
- **Day/Night mode everywhere.** Use theme tokens (`bg-surface`, `text-fg`, `bg-status-*`, …
  defined in `frontend/src/theme.css`, the only file with raw colors), not raw colors that only work in one theme.
- **Mobile-first and responsive** (phone, tablet, laptop). Write base styles for phones and
  add `sm:`/`md:`/`lg:` breakpoints on top.
- **Time zone: `Asia/Tbilisi`** for display, DB session (`PGTZ`) and formatting.
- **Every AI decision returns an `explanation`** — `app.core.explanation.Explanation`
  `{ka, en}`, a short human-readable reason, so the UI can show why the algorithm chose something.
- **AI area tag:** every module of an AI feature (in `app/ai`, and its service and router) has one line
  `AI area: <area>` in its docstring, and its explanations in the UI show the same area: use `AiExplanation` or
  `AreaBadge` (`src/components/badges.tsx`). New packages and features go into `tests/test_ai_areas.py`.
- **Simulated or real:** no "Simulated" badges. Only two places say it: the line `payment.demo` under the pay button,
  and the small `DemoTag` in the admin panel (System; also for a simulation panel, if one is built).
- **Short texts:** the UI says only what a user needs to act; no intros or hints that repeat the obvious.
- **Spot types:** `regular | vip | disabled | staff | ev`. VIP members (`is_vip_member`) and staff book `vip` spots
  like any other; anybody else only with a prepaid booking (rule `vip_spots`). VIP spots show a violet frame and a
  crown (`--vip` / `stroke-vip`, `VipMark`), never a status color.
- **Check-in:** the driver presses "Check in" or shows the QR code of the booking at the parking station, which scans
  it (`check-in` with method `qr`); the app itself has no QR scanner. `/plate` checks in with a photo of the plate.
- **Money:** prices come from the table `tariffs` through `app/services/pricing.py` (pure: started 15-minute units,
  band of the unit's start, overtime, no-show fee); never compute a price elsewhere. Amounts are `Decimal` (GEL) and
  strings in the API; show them with `formatMoney()`. A finished booking stores `final_cost` and `cost_breakdown`.
- **Payments are always simulated** (`app/services/payments.py`, statuses `simulated_paid` / `simulated_refunded`):
  no card data is ever sent to the server or stored; the form (`PaymentDialog`, `lib/card.ts`) is dropped once paid.
  `due` is the estimate minus what was paid before the check-in, nothing while parked, the rest of `final_cost` after.
  The check-in button of a booking with something due opens the payment first, then checks in; the server does not
  require it (plate, station and admin check-ins stay possible).
- **Punctuality:** check-in and check-out store `arrival_delta_minutes` / `departure_delta_minutes` against the
  booked start and end; the verdict uses `PUNCTUALITY_TOLERANCE_MINUTES` (`app/services/punctuality.py`).
- **Every new piece of logic gets pytest tests** (`backend/tests`).
- **Virtual clock:** all time-dependent logic uses `app.core.clock.get_clock().now()` (or the
  `get_clock` FastAPI dependency), **never `datetime.now()`** directly. It supports freezing,
  jumping and speeding up time for demos (`GET/POST /api/dev/clock`, only when `APP_ENV=dev`). Ruff's `DTZ` rules enforce this outside `clock.py`.
- **Login:** `POST /api/auth/login` (email, bcrypt password) is the only way in; the app shows nothing but `/login`
  without a session. Only the four `demo_users` of `mock/config.py` have a password; the login page repeats them in
  `DEMO_ACCOUNTS`, so change both. After a login admins go to `/admin`, everybody else to the map.
- **API errors are i18n keys:** raise `AppError(status, ErrorKey.X)` (`app/core/errors.py`), never an
  English sentence, and add the key to both locale files. The frontend shows them with `errorText()`.
- **Background jobs** (`app/services/jobs.py`) use the virtual clock. Tests call `run_due_jobs()` directly
  and create the app with `run_jobs=False`.
- **Data access:** code talks only to `app.datasources.DataSource` via `get_data_source()`,
  never to `MockDataSource` directly.
- **Live spot statuses** come from `/ws/occupancy` (`app/services/live.py`), which compares occupancy
  snapshots. Code that changes a spot does not have to announce it.
- **Changes to bookings in the frontend** go through `useBookingAction` (`src/api/bookings.ts`), and
  buttons use `useBookingBusy` to stay disabled meanwhile. Use `LoadingState`, `EmptyState` and
  `ErrorState` (`src/components/States.tsx`) on every screen.
- **Campus layout:** lot → sections (table `zones`, codes like `W1`) → spots: West 52 (entered through the guard
  booth in its middle, spots to the left and right, none in the middle), Central 14, North-east 66: one for every
  stall painted in the campus picture. The geometry is
  traced in pixels of `frontend/src/map/docs/img_6.png` in `app/datasources/mock/campus.py` and scaled with its
  scale bar (0.347 m/px, origin at the image's top-left); street photos `img_1.png` to `img_5.png` show the West and
  Central lots; spot counts are in `mock/config.py`. The spots stand where the stalls are painted in the picture
  (`mock/stalls.py`: their centers, mapped from the picture's lots onto the traced ones); each one is reached from the
  point of its aisle level with it. One gate (`ENT-1`) on Pata Saakadze street is the only way in
  and out; the campus road ends at the Central lot. The map draws `GET /api/campus` on the campus picture (`docs/blueprint.png`, served
  as `map/campus-picture.jpg`): `map/pictureLayout.ts` has the corners of each lot and the gate in percent of the picture,
  and `map/projection.ts` turns and moves each lot onto them (meters stay meters, so spots keep their size); routes outside
  the lots follow one fit of all corners. `LOT_CORNERS` follow the painted green outlines. `STALLS` there has the four
  corners of every stall painted in the picture, measured from its white lines, per section in spot order: spot N of a
  section fills stall N exactly (drawn, tapped and framed as that shape) and its route ends in it. A new picture needs
  new `LOT_CORNERS`, `GATE` and `STALLS`, and the same stalls in `mock/stalls.py` with the counts in `mock/config.py`.
- **Spot search:** `ai/search` is pure Python; `app/services/spot_search.py` builds the graph and the goals.
  Costs may only add to the length of a road, otherwise A* is no longer optimal: driving + congestion in busy
  sections + two-way traffic on campus roads + the weighted walk to the main building (`spots.walk_m`). The
  heuristic includes the walk of the goal; edge lengths are rounded up.
- **Knowledge base** (`ai/knowledge`): booking and trust rules are logical implications in `rules.json`, never
  `if`s in the services. A new predicate needs words (ka/en) there, and its facts come from `parking.py`. A rule that
  forbids a booking concludes `¬CanBook(user, spot)` and has an `error`. New rules need cases in
  `tests/test_knowledge.py`. Decisions carry a `proof`; show it with `ProofView`. Spot types of a driver come from
  `bookable_types()`. Lock the user before the spot and the booking when a score may change.
- **`ai/logic`** only keeps the old names for `tests/test_rules.py`; do not import it in new code.
- **CSP and Minimax** (`ai/csp`, `ai/adversarial`) are generic solvers plus one parking model each. Their
  endpoints only plan or advise; they book nothing. The CSP keeps both lots and sections below the load limit.
- **Probability** (`ai/probability`): `naive_bayes` and `hmm` are generic; `chance` combines them. The Bayes models
  know the spot type, and "free soon" also the arrival of the parked car (`arrival_of`, with
  `PUNCTUALITY_TOLERANCE_MINUTES`). The mock data contains the future of the demo clock, so predictions read the past
  only through `SpotHistory.as_of(now)`. After changing a model, run `make evaluate`: it compares the Brier score and
  the calibration error with the models of Step 7 (`VARIANTS` in `scripts/evaluate_predictions.py`).
- **Machine learning** (`ai/ml`: regression, K-means; `ai/neural`: the LSTM, area Neural Networks): pure
  scikit-learn and PyTorch on plain data; `services/ml_data.py` reads the history (hidden after `known_until`, like
  `as_of`). `make train` learns from everything but the last two weeks, which test every model on the same cases
  next to two baselines (always the average, nothing changes); metrics go into `metadata.json`. Without model files
  the endpoints answer `errors.models_not_trained` (503). Revenue comes from the stored `final_cost`, never a new
  price. Clusters are stored in `users.driver_cluster`; their names come from the most telling feature of the
  center. User ids stay in `clusters.joblib`, never in an API answer.
- **NLP** (`ai/nlp`): a rule parser (regex + a small grammar, no model) of booking and price requests in ka and en;
  number words become digits first (`numbers.py`), keeping the Georgian case endings (`-ზე`, `-დან`, `-მდე`). It
  returns the fields, what is `missing` (the UI asks for it), what was `assumed` and a confidence. New phrasings get
  cases in `tests/test_nlp.py`. `services/nlp_booking.py` resolves the section, prices with `BookingService.quote`
  and suggests the free spot nearest the main building; it books nothing. The LLM fallback (`ai/nlp/llm.py`,
  `NLP_LLM_FALLBACK`, extra `llm`) is off by default and only fills fields the rules left empty.
- **Plates** (`ai/vision`, area Neural Networks): `preprocess.py` finds and cuts the plate (also in phone photos),
  then EasyOCR (extra `ocr`), our character CNN (`make train`) or, without both, the simulated reader.
  `plates.py` checks the format `AA-123-BB`. A read plate checks in only the caller's own booking (an admin's: any
  car), with method `plate`. Real photos for `tests/test_plates_real.py` go into `tests/plates_real/` (not in git).
- **Lecture schedule** (`services/schedule.py`, `/api/schedule`): weekly `lectures` of a driver; "Load from university
  timetable" replaces them with `DataSource.get_timetable` (mock: the seeded schedule). Cancellations come from
  `get_cancellations` / `set_cancelled` (mock: `lectures.cancelled_dates`; dev: `POST /api/dev/lectures/{id}/cancel`).
  A lecture needs a booking from `lecture_booking_before_minutes` (20) before to `lecture_booking_after_minutes` (10)
  after; lectures of a day share one while it stays within `booking_max_hours`. A lecture counts as booked only if a
  booking spans it. The job `notify_cancellations` sends `lecture_cancelled` once per booking and lecture day, with a
  release action.
- **Agent** (`ai/agent.py`, pure; `services/agent.py` gives it the modules as `Tools`; no area of its own):
  perceive -> decide -> act, documented in PEAS terms. `GET /api/agent/recommendations` returns at most
  `agent_max_recommendations` (3), ranked by utility; each has an explanation, the price from `BookingService.quote`
  and its `contributions` (area, method, finding): Minimax at peak hours, the regression forecast, A*
  (`spot_search.best_spot`), the knowledge base (`decide_booking`, never `ai/logic`) and Bayes/HMM (only within
  `MAX_AHEAD`). It books nothing; a refused booking has no action. The forecast, not the stored future, gives the loads
  (`observed_at=now`). The Map page shows it as "Recommended for you", the Schedule page as suggested bookings
  below the week grid (`src/schedule`).
- **Simulator** (`app/simulation`, `/api/sim`; no area of its own): scenarios (`scenarios.py`) are played on `SIM_DAY`,
  the first workday after the seeded history, so simulated cars never meet seeded ones. `plan.py` draws the drivers
  once (arrival early/late/never, leaving soon, overstays), so both policies serve the same ones; `engine.py` plays
  them minute by minute only through `BookingService`, `payments` and `run_due_jobs` (the job loop is held meanwhile,
  `jobs.held`). Policy `ai`: CSP (`assignment.assign`) per minute, then A* in that section; `random`: any open spot.
  Every decision goes into the log with `{ka, en}` and its area; at peak hours Minimax/Alpha-Beta picks another
  section when the wished one has fewer free spots than cars arrive in 10 minutes. Reset (`runner.Snapshot`, kept in `app_settings`
  key `simulation`, so it survives a restart) deletes rows above the id watermarks and puts back trust scores, spots,
  live bookings and the clock. The comparison runs both policies in rolled-back transactions
  (`DataSource.within(factory)`). Admins, and with `DEMO_MODE` (default: dev mode) every signed-in user. It is
  API-only: the frontend has no Simulation page.
- **Admin panel** (`/api/admin`, `AdminUser`): dashboard (live counts, today's simulated revenue, VIP use), operations
  on app bookings only (with a `check_in_deadline`; check-in method `admin`, same rules as the driver's), spots and
  sections, trust scores with a reason, rule settings and knowledge-base rules, and the audit log
  (`services/audit.py`: booking events, payments and `audit_log` entries). Every admin change writes an `AuditEntry`.
- **Runtime settings** (`services/runtime_config.py`): the `EDITABLE` settings are checked by the `Settings`
  validators, set on the cached `Settings` object and kept in `app_settings` (key `rules`); knowledge-base parameters,
  trust points and disabled rules in key `knowledge` (`KnowledgeChanges`, `change_knowledge_base`). Both are applied
  at startup. Tests that change them must restore them.
- **Analytics are for admins:** `/api/forecast` and `/api/ml` need `AdminUser`; their charts (`src/forecast`) are the tab
  Admin → Analytics. Drivers see only the chance of a spot and "Recommended for you".
- **List view** (`map/SpotList.tsx`): the pure `map/arrange.ts` filters, sorts and groups. Prices per hour come from
  `/bookings/quote` (`useHourPrices`), chances from `/predict/chance`, only for open spots and three at a time
  (`useSpotChances`): each answer takes the server about 0.3 s.
- **No algorithm showcase page:** AI results appear inside the driver's flow (map, search, booking), each with its
  `AiExplanation`. The endpoints that only explain an algorithm stay in the API.

## 3. Status colors

| Status | Color | Tokens |
|---|---|---|
| Free | green | `bg-status-free text-status-free-fg` |
| Booked | yellow | `bg-status-booked text-status-booked-fg` |
| Occupied | red | `bg-status-occupied text-status-occupied-fg` |
| Predicted / leaving soon | cyan (never the brand blue) | `bg-status-predicted text-status-predicted-fg` |

Each fill/foreground pair has a contrast ratio of at least 4.5:1 in both the light and dark themes. Always
use the pair together. Status labels are a `StatusChip` (dot + label on a pale tint, text in `text-fg`).

### Look of the UI

- Brand blue comes from the logo (`brand-600`); buttons and links use `accent`. Surfaces: `bg-surface` (page), `card`,
  `floating` (sheets, popovers, toasts). Radii: `rounded-card`, `rounded-control`, `rounded-chip`, `rounded-sheet`.
  The strong gradient `bg-hero` is only for the login panel and the dashboard header.
- Icons only through `Icon` (lucide), no emoji. `LoadingState` takes the `shape` of the content, `EmptyState` an `art`.
- Over the map: `glass-panel`, and `mapPanel()` for the cards of a search. The map leaves room for them (`Inset` in
  `usePanZoom`). `map/pictureDepth.ts` has the traced buildings and lane lines; a new picture needs new ones.
- Fullscreen (`lib/useFullscreen.ts`): the map covers the page itself, the Fullscreen API only hides the browser. Elements with
  `data-app-chrome` are out of reach meanwhile.
- `Toaster` listens to the booking mutations and shows the toasts; screens do not call it.
- Animations are tokens in `theme.css` and stop with `prefers-reduced-motion`; code that animates asks `lib/motion.ts`.

## 4. Layout and commands

```
backend/            FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, pytest (managed with uv)
  app/api/          HTTP routers (mounted under /api) and the /ws/occupancy WebSocket
  app/core/         config (incl. booking rules), db, virtual clock, errors, JWT, Explanation model
  app/services/     business logic: bookings, alternatives, live statuses, spot search, rules, assignment, zone choice, history, predictions, background jobs, pricing, tariffs, payments, punctuality, schedule, agent, runtime config, audit
  app/simulation/   the presentation simulator: scenarios, drivers, engine, metrics, live runner, comparison
  app/models.py     ORM models (all tables)
  app/datasources/  DataSource interface + MockDataSource (adapter pattern)
    mock/           config.py (all generator parameters), campus.py (traced geometry), generator.py,
                    seed.py, source.py
  scripts/          small command-line reports
  app/ai/           search, knowledge, logic, csp, adversarial, probability, ml, neural, nlp, vision;
                    agent.py (the parking assistant)
  models/           trained models of `make train` (not in git)
  alembic/          migrations (0001 enables btree_gist, 0002 creates the tables, 0003 adds
                    deadlines and notifications, 0004 adds the read state, 0005 adds VIP spots
                    and members, 0006 adds tariffs, payments, punctuality and costs, 0007 adds lots,
                    walking distances and the campus map, 0008 adds lecture-cancelled notifications
                    with their `meta`, 0009 adds `app_settings`, `audit_log` and the check-in method
                    `admin`, 0010 adds the password hash)
frontend/           React + Vite + TS, Tailwind v4, react-router, i18next, TanStack Query, zustand
docker-compose.yml  PostgreSQL 16 (host port 5433 by default; set POSTGRES_PORT in .env)
```

- `make dev`: starts the DB, migrates, and runs the backend (:8000) and frontend (:5173, proxies `/api` and `/ws`)
- `make test`: runs pytest, the i18n parity check and the frontend tests (Vitest + Testing Library, `src/**/*.test.tsx`;
  `npm test` alone). DB tests use a separate `parking_test` database
- `make lint` / `make fmt`: runs ruff, eslint, tsc and prettier
- `make seed`: **replaces all data** in the DB with the synthetic data set, tariffs included. The history covers
  2026-09-20 to 2026-12-19. In dev mode the virtual clock starts at 09:45 on the last workday in it
- `cd backend && uv run python -m app.datasources.mock.seed --demo-users`: only adds the missing demo accounts and
  keeps all data
- `make evaluate`: tests the predictions on the last two weeks of the seeded history (held out)
- `make install`: `uv sync --extra ocr` (EasyOCR) and `npm install`; add `--extra llm` for the LLM fallback
- `make train`: trains the regression, the LSTM, the driver clusters and the plate CNN (about 2.5 min on a
  laptop), prints their metrics and writes them to `backend/models`; run it again after `make seed`
- `make plates`: writes the 200 synthetic plate photos in `app/datasources/mock/plates` again
- `make occupancy`: prints the occupancy of one weekday, overall and per zone
