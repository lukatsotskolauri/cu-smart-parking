# Changelog

## [Step 6.5] VIP spots, tariffs, simulated payment and punctuality (2026-12-22)

After pulling: run `make seed` (it **replaces all data**). It also needs `make migrate` (migration 0006, which
`make seed` and `make dev` run).

### Added
- **VIP spots:** 25 spots (5%), right after the disabled and EV spots in the two zones nearest an entrance (A and D).
  About 4% of users (21) are VIP members. The map draws a violet frame and a crown around them in both themes, and
  the legend explains it.
- **VIP access in the knowledge base:** `VIP(spot) ∧ ¬VIPMember(user) ∧ ¬Staff(user) ∧ ¬Prepaid(booking) →
  ¬CanBook(user, spot)`. Members and staff book VIP spots like any other; anybody else pays the VIP tariff in advance.
  The refusal is `errors.vip_prepay_required`, with its proof.
- **Tariffs** (table `tariffs`): spot type, weekdays, time band, GEL per hour, free minutes. Default: regular
  peak 08–12 2.00, day 12–17 1.50, evening 17–22 1.00, night 22–08 0.50, weekend 1.00 / 0.50, first 15 minutes free;
  VIP 5.00 / 4.00 / 3.00 / 1.50, weekend 3.00 / 1.50, nothing free. Other types pay the regular price.
- **Prices** (`app/services/pricing.py`): every started 15-minute unit (`BILLING_UNIT_MINUTES`) costs the price of
  the band in which it begins. Units after the booked end also cost `OVERTIME_SURCHARGE_PER_HOUR` (1.00). A no-show
  costs `NO_SHOW_FEE` (3.00); a cancellation costs nothing.
- **API:** `GET /api/bookings/quote`, `POST /api/bookings/{id}/pay`, `prepay` when booking, `GET /api/tariffs`,
  `PUT /api/tariffs/{spot_type}` (admins; the bands must cover the week exactly once), `GET /api/stats/punctuality`
  (today's arrivals, on-time %, average lateness, late arrivals, no-shows).
- **Booking form:** "Estimated cost: 3.50 ₾" with the bands, "Pay now", and "Pay and book" for VIP spots.
- **Payment screen** with the "Simulated" badge: cost, a fake card form and "Pay", which always succeeds after
  1.2 s. Card fields are never sent or stored. It opens after a check-out when something is due and from the history.
- **Table `payments`** (`simulated_paid`, `simulated_refunded`). An advance payment beyond the final cost is
  refunded at once. The history shows the cost, what was paid and refunded, and a "Pay" button.
- **Punctuality:** check-in against the booked start ("Arrived 12 min early / 8 min late", on time within
  `PUNCTUALITY_TOLERANCE_MINUTES` = 5) and check-out against the booked end ("Left early", "Overstayed"), on the
  booking card and in the history.
- **Seeded history** has the punctuality values, final costs and payments: about 73% of arrivals are on time.

### Changed
- **Staff may book VIP spots** (before only members could).
- **Generator:** drivers book from 20 minutes before their first lecture until 15 minutes after the last (was 30 / 30)
  and arrive against the booked start: 12% early, 15% late, the rest within ±5 minutes. The history is therefore
  different. The peak is still about 90%.
- Most generator tests use one month of history; only the occupancy and trust score tests use three.
- `/api/auth/me` returns `is_vip_member`.

### Good to know
- No admin screen for tariffs and no dashboard for the statistics yet; the endpoints are there.
- Free minutes come from the band in which the stay begins. A unit that begins before the booked end is not
  overtime, even if it lasts past it.
- The automatic check-out (15 minutes after the end) counts as overstaying and costs overtime.
- Changing tariffs does not change bookings that are already over: their cost is stored with its breakdown.
- `make seed` resets the tariffs to the defaults, because the seeded costs were computed with them.
- The VIP rule cannot use "¬VIPAccess(user)" from a rule of its own: the knowledge base refuses the opposite of a
  concluded predicate. Its three exceptions are basic facts instead.

## [Step 6.1] Knowledge base (2026-12-21)

After pulling: run `make migrate` (or `make dev`), because users have a new column.

### Added
- **`ai/knowledge`:** facts and rules as logical implications, for example
  `LowTrust(user) ∧ Peak(time) → MaxAdvance(user, 1h)`. The rules, their limits and all words (ka/en) are data in
  `rules.json`; the file is checked when it is loaded.
- **Two inference engines, written from scratch:** forward chaining, and propositional model checking for "can user X
  book spot Y at time T?". Tests compare them for every combination of facts and on random rules.
- **Proofs:** every decision says which facts and rules led to it. A permission says why no rule forbids it.
- **API:** `POST /api/knowledge/can-book`, `GET /api/knowledge/trust`, `GET /api/knowledge/rules`.
- **VIP:** spot type `vip`, `users.is_vip_member` and the rule that only members can book VIP spots (migration 0005).
- **Algorithms page:** the tab "Knowledge base" replaces "Rules": facts, fired rules in order, conclusion.

### Changed
- The rules engine of step 6 is gone; the trust rules moved to the knowledge base too. `/api/rules/evaluate` and the
  403/409 answers to bookings are the same, plus `proof` and the VIP rule. A denied booking shows the proof.

### Good to know
- Whether a spot is free is not a rule; the page says it separately.
- Model checking needs the closed-world assumption: a conclusion is true only if a rule gives a reason for it.
- The mock data has no VIP spots or members yet. The "What if" fields on the page show the rule.
- `ai/logic` still offers the old names, so that the tests of step 6 run unchanged.

## [Step 1.2] Official course requirements (2026-12-21)

Numbered 1.2 because it extends the project rules of step 1; it was made after step 7.

### Added
- **`CLAUDE.md`:** the 7 required AI areas (Search, Knowledge, Uncertainty, Optimization, Machine Learning, Neural
  Networks, NLP), the rule to separate simulated from real, the spot types and the 8-minute limit for the demo.
- **AI area tags:** every AI module, service and router names its area in the docstring
  (`tests/test_ai_areas.py` checks it), and every AI explanation in the app shows it as a badge.
- **"Simulated / სიმულირებული" badge** on the map (mock data source), the Algorithms page (generated data, invented
  CSP requests), "Simulate scan", the demo login, the virtual clock, generated bookings in the history and the
  system health page. The real camera scan and bookings made in the app have no badge.

### Good to know
- Minimax counts as Search (adversarial search).
- The "nearest free spot" offered when a spot is taken has no area badge: it only compares distances.
- Still missing: the spot type `vip`, and the areas Machine Learning, Neural Networks and NLP. Payment, OCR and a
  simulation engine do not exist yet either; they need the badge when they are added.

## [Step 7] Probability: Bayes, HMM and leaving soon (2026-12-21)

### Added
- **`ai/probability`:** Naive Bayes with Laplace smoothing (will a taken spot become free within 15 or 30
  minutes?) and an HMM per spot (free, occupied, leaving soon) with the forward algorithm and Viterbi.
- **API:** `GET /api/predict/free-soon`, `GET /api/predict/chance`, `GET /api/predict/hmm`.
- **"98% chance it will be free for you at 10:00"** in the spot panel and in the search result.
- **"I am leaving soon"** (`POST /api/bookings/{id}/leaving-soon`, 5, 10, 15 or 20 minutes): the spot turns blue
  with a countdown on every map. Pressing again changes the time; extending the booking takes it back.
- **Algorithms page:** tabs for Bayes (calculator with the counts) and HMM (timeline of a spot).
- **`make evaluate`:** accuracy and calibration on the last two weeks, which the models have not seen.

### Changed
- `/ws/occupancy` messages have a new field `leaving`: the expected time by spot id.

### Good to know
- The server trains when it starts, in the background, for about 10 seconds. The first prediction may wait for it.
- If the driver of a parked car has a booking or pressed the button, the chance uses how punctual drivers were
  in the past. On held-out weeks this was better than any mix with Bayes and the HMM, which are used otherwise.
- HMM observations are reported once, when they happen. Repeating them in every step made it far too sure.
- Bayes treats the conditions as independent. At unusual times it is too low even after the button was pressed.

## [Step 6] Rules, zone balancing and Minimax (2026-12-21)

After pulling: run `make seed` to get varied trust scores (it **replaces all data**). Without it
everything works, but every user has 100 points.

### Added
- **`ai/logic`:** a rule engine with the booking rules (spot types, one active booking,
  `BOOKING_MAX_PER_DAY`, low trust in peak hours) and the trust rules. A denied booking returns all
  rules that fired, and the booking form shows them. `POST /api/rules/evaluate` tries the rules.
- **Trust score:** no-show -10, check-in on time +2, late cancellation -5, always between 0 and 150.
  Events store the change as `trust_change`.
- **`ai/csp`:** backtracking with MRV and forward checking. `POST /api/csp/assign` plans spots for up to
  60 requests and keeps zones below 90% (`ZONE_LOAD_LIMIT`) while others have space. In peak hours
  (`PEAK_START`, `PEAK_END`) higher trust scores choose first where demand exceeds supply.
- **`ai/adversarial`:** Minimax and Alpha-Beta. `POST /api/adversarial/recommend-zone` returns the zone,
  the worst-case risk and the game tree with the pruned branches.
- **Algorithms page:** tabs for Search, Rules, CSP and Minimax.

### Changed
- Staff spots are only for the role `staff`; admins can no longer book them.
- The generator computes trust scores from the history with the same rules.

### Good to know
- The rules did not say what a late cancellation costs. -5 is our choice: half of a no-show.
- Cancelled bookings do not count for the daily limit.
- The 90% limit never costs anybody a spot: if all other zones are full, a zone may exceed it.
- Alpha-Beta cannot prune if only one or two zones have space and the depth is small.
- `/api/csp/assign` takes the requests in its body, because the app has no pending bookings.

## [Step 5] Spot search (2026-12-21)

### Added
- **`ai/search`:** BFS, DFS, Greedy best-first and A* with one interface. A* cost = distance + a
  penalty for driving through or parking in zones that are more than half full
  (`SEARCH_CONGESTION_WEIGHT`, default 0.5; 0 turns it off).
- **API:** `POST /api/search/best-spot`, `POST /api/search/compare`, `GET /api/search/graph`. They work
  without a login, then with the rights of a student.
- **Map:** "Find me the best spot" draws the route from the chosen entrance and explains the choice.
- **Algorithms page:** replays how each algorithm expands nodes, and compares all four.

### Fixed
- `/ws/occupancy` could end with an error when a client disconnected.

### Good to know
- A spot is a match only if it stays free for the next 2 hours (`preferences.duration_hours`), so
  many spots that look free on the map are left out.
- A* expands fewer nodes than BFS overall, but not in every single search: with many free spots,
  BFS sometimes meets one early. The cheapest route is guaranteed only by A*.
- Costs are driving distances; the walk from the spot to the building is not included.

## [Step 4] Bookings in the app and live updates (2026-12-21)

After pulling: run `make install` (new npm package `html5-qrcode`) and `make migrate` (migration
0004; `make dev` runs it too). If you copied `.env.example` before, check that `DATA_SOURCE=mock` and
`TIMEZONE=Asia/Tbilisi` are on separate lines in your `.env`.

### Added
- **Live map:** `/ws/occupancy` sends every spot status once and then only the changes, checked
  every 0.4 s while somebody is watching. The map reconnects by itself and asks every 10 s meanwhile.
- **Booking form:** date, start time and duration, checked before sending. If somebody was faster, it
  says so and offers the nearest spot that is free for the same time
  (`GET /api/spots/{id}/alternative`, with an `explanation`).
- **My bookings:** QR code, check-in, check-out, extend, cancel, and the history.
- **QR check-in** at `/scan` with the camera; "Simulate scan" in mock mode.
- **Notifications:** bell with the unread count; "Extend" and "Release" work right there.
- `GET /api/bookings/rules`, `GET /api/bookings/{id}/qr-token`, `POST /api/notifications/me/read`.

### Changed
- Each browser tab remembers its own login, so two windows can be two users. A new tab starts with
  the last login.
- A reminder loses its buttons once the booking was extended; the next reminder has new ones.
- `DataSource.find_available_spots()` checks many spots at once.

### Good to know
- Phones allow the camera only on https pages (or localhost).
- "This spot was just booked" also appears when a simulated car needs the spot during the requested
  time, although the map still shows it as free.
- "Nearest" is the straight-line distance from the spot that was taken.

## [Step 3] Frontend foundation and parking map (2026-12-20)

After pulling: run `make install` (new npm packages for the fonts).

### Added
- **Layout:** top bar with clock, language, theme and user menu; bottom navigation on phones, side
  navigation from 768px. Pages: Map, My bookings, Forecast, Algorithms, Admin (admins only), Login.
  All except Map and Login are placeholders.
- **Map:** SVG drawn from the coordinates in the API. Zoom and pan with mouse, wheel or pinch; tap a
  zone to zoom in, tap a spot for details and booking. Statuses refresh every 10 seconds.
- **List view:** the same zones and free spots as text, for keyboards and screen readers.
- **Clock controls** in the top bar (dev mode only): jump, advance, speed, reset.
- `/api/health` returns `dev_mode`.

### Changed
- Translations moved to `frontend/src/locales/`, and the check is now `npm run i18n:check`.
- Fonts are part of the app instead of being loaded from Google.
- The theme follows the system until the user chooses one.

### Good to know
- Zone load counts occupied and booked spots.
- Status is never shown by color alone: zoomed-in spots also have a symbol.
- Use `formatDay` and `formatTime` (`src/lib/time.ts`) for dates. Chrome has no Georgian month names.
- "My bookings" is not built yet, so a booking can only be cancelled through the API.

## [Step 2] Core booking API (2026-12-20)

After pulling: run `make install` (new packages `pyjwt`, `segno`) and `make migrate` (migration
0003; `make dev` runs it too).

### Added
- **Login:** JWT tokens. In dev mode the `/login` page lets you pick any user without a password
  (`/api/auth/dev-users`, `/api/auth/dev-login`; both missing when `APP_ENV=prod`). Production
  refuses to start without its own `JWT_SECRET`.
- **API:** zones with counts, spots at a given time, bookings (create, list, cancel, check in,
  check out, extend, QR code) and notifications. See http://localhost:8000/docs.
- **Double booking** returns 409 `errors.spot_taken`. Tested with 10 simultaneous requests.
- **Background jobs** on the virtual clock: reminder 10 min after the start, no-show after 15 min,
  automatic check-out 15 min after the end. All numbers are in `app/core/config.py`.
- **Errors are i18n keys:** `{"detail": "errors.spot_taken", "params": {}}`. A test checks that
  every key has a Georgian and an English text.

### Good to know
- "Extend" before check-in also restarts the 15 minutes to check in; otherwise the reminder's
  button would not save the spot.
- Simulated cars do not know about app bookings. A spot that looks free now is refused if the
  simulation needs it during the requested time.
- EV spots are open to everyone, because users have no "electric car" field yet.

## [Step 1.1] Busier parking lot and demo clock (2026-12-20)

### Changed
- **Demand:** the weekday peak (10:30) now fills about 90% of the 500 spots, up from 44%. Main
  settings in `mock/config.py`: `user_count` 300 → 610 and more first lectures at 09:00
  (`first_slot_weights`).
- **Uneven zones:** zones near an entrance fill first (about 95-100% at the peak) and the farthest
  one (E) reaches about 60-70%. Settings: `spots_compared`, `spot_choice_noise_m`,
  `favourite_zone_bonus_m`. Entrance 2 moved from x = 260 to 240, so that E is clearly the farthest.
- **Released spots are reused:** cancellations, no-shows and early departures no longer block a
  spot for the rest of the booked period. Only someone who books or arrives after the release can
  take it, so the history never contains two live bookings for one spot.
- **Default clock:** in dev mode the virtual clock starts at 09:45 on the last workday of the
  history (Friday 2026-12-18; setting `demo_time`). `{"reset": true}` on `/api/dev/clock` returns
  to that moment instead of the real time. Outside dev mode the clock follows real time.
- `make occupancy` shows every zone, nearest first, in 30-minute steps (`--step` to change).
- After updating, run `make seed` to load the new data.

### Added
- `DataSource.get_demo_start()`: lets a data source choose where the dev clock starts.
- Tests for peak occupancy, zone order, reuse of released spots and the default clock.
