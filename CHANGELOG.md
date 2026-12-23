# Changelog

## [Step 12.7] Payment before check-in, week grid and UI polish (2026-12-24)

### Added
- **Pay before check-in:** the button of an unpaid booking is "Pay and check in". It opens the payment screen, and the
  check-in follows by itself. If the check-in is refused, the booking stays paid. `due` of a booking that waits for its
  check-in is now the estimate minus what was paid, and `POST /api/bookings/{id}/pay` accepts it. No new migration.
- **Checkout:** amount and costs, a card that shows what is typed and turns around for the CVC, checks with a message at
  each field, and a receipt (spot, time, amount, payment ID). The card never leaves the form.
- **Number plate** on the profile page, drawn as a Georgian plate.
- **Week grid** on the Schedule page: days as columns on laptops, one day at a time on phones and tablets. Today is
  highlighted, cancelled lectures are grey and struck through, and a tap on a lecture changes or deletes it.

### Changed
- The Map page ends with a footer, with free space between it and the map.
- The login page fits the screen without scrolling; on very small screens only the form scrolls.
- The virtual clock has a date and a time field, and fits phones in both languages.
- Shorter texts everywhere. The list "Next 7 days" is part of the week grid, and the plate page no longer explains
  its reader.

### Removed
- The "Simulated" badges. What is left: "Demo payment — no real charge" on the payment screen and a "Demo" tag in
  Admin → System.

### Fixed
- "Check in" of the assistant led to a page that no longer exists; it opens "My bookings".
- Hidden texts for screen readers could make the whole page scroll on phones.

### Good to know
- Only the button asks for the payment first. Check-in by plate, at the station or by an admin works without it, and the
  booking is then paid after check-out, as before.

## [Step 12.6] Fullscreen map, list view and admin analytics (2026-12-23)

No AI logic changed. The only change to the API: `/api/forecast/zones`, `/api/ml/metrics` and `/api/ml/clusters` now need
the admin role (401 without a login, 403 for everybody else).

### Added
- **Fullscreen map:** a button in the top-right corner opens the map over the whole screen, with the load of each lot,
  zoom, "Find me the best spot" and a legend that folds away. Searches and spot details open on top of it. Esc or the
  button closes it. Where the browser has no Fullscreen API (iPhone), the map covers the page instead.
- **List view, redesigned:** spots by lot (sections fold, with a load ring and the free count) and section, with type, status,
  the chance that the spot is free or the minutes until it is, price per hour, walk and "Book". Search by code, filter by
  status, type and lot, sort by nearest, cheapest or most likely free. A table on laptops, cards on phones and tablets.
  It starts with the free spots and those that become free soon.
- **Profile page** and a new user menu: avatar, role, VIP membership and the trust score as a bar, always up to date.
- **Depth on the map:** lots are thin slabs, buildings cast a soft shadow, and the middle lines of the roads are clearer.
- The recommendation shows the chance that its spot is free as an animated ring, on a soft blue gradient.

### Changed
- **Forecast is for admins only:** the charts, model metrics and driver clusters moved to Admin → Analytics. Drivers have
  "Profile" in the navigation instead, and keep the chance of a spot and "Recommended for you".
- Search results, typed requests and spot details float over the map like glass, and the campus moves out of their way.
- The login page no longer lists the AI areas; the drawing of the campus fills the space.
- Toggles and switches slide, toasts slide in, and buttons react more clearly to hover and press.

## [Step 12.5] Visual design pass (2026-12-23)

After pulling: `npm install` in `frontend` (new: `lucide-react`). Only the look changed: no logic, API calls or data.

### Added
- **University look:** the emblem of Caucasus University (top bar, login page, tab icon) and a blue scale from its color
  (`#2d71a4`). All colors, radii, shadows, font sizes and animations are tokens in `frontend/src/theme.css`.
- **Depth:** page, cards and floating elements are three levels: shadows by day, lighter navy surfaces by night. The top
  bar is translucent while content scrolls under it.
- **Toasts** for bookings, check-in, check-out, payments (with the Simulated badge) and errors: at the top on laptops, at
  the bottom on phones. A booking or payment that worked shows a check mark that draws itself.
- **Spot details** are a bottom sheet on phones (swipe down to close) and a side panel on larger screens.
- **Skeletons** instead of "Loading…", and line drawings on empty screens.
- **Map:** progress rings with the load of each lot, a route that draws itself, a glow around the recommended spot, a
  pulsing frame around spots that become free soon, and a slower zoom into a lot.
- **Motion:** cards come in one after the other, pages fade, numbers count up, buttons and cards react to hover and
  press. Nothing moves if the system asks for reduced motion.

### Changed
- "Leaving soon" is bright cyan instead of blue, so that it does not look like a button.
- Icons come from lucide. Each of the 7 AI areas has its own, and statuses are chips with a dot and a label.
- The login page has a drawing of the campus in its background, and the admin dashboard a header with the load of the lots.
- On laptops the search stands beside the recommendation, so the map gets more space.

## [Step 13.0] Login page (2026-12-23)

After pulling: `make migrate` (0010: `users.password_hash`), then `make seed`, or only add the demo accounts and keep
all data: `cd backend && uv run python -m app.datasources.mock.seed --demo-users`.

### Added
- **Login page** (`/login`): email and password, language and Day/Night switches, and four demo accounts (Student,
  Staff, VIP member, Admin) that log in with one tap. On laptops the headline and the 7 AI areas stand beside the
  form. "Forgot password?" and "Register" only say that they are not available in the demo (Simulated badge).
- **`POST /api/auth/login`**: email and password for the same JWT as before; passwords are stored as bcrypt hashes.
- Four demo users in the seed (`demo_users` in `mock/config.py`), without bookings or lectures.

### Changed
- Without a login every page leads to `/login`. After it admins see the dashboard, everybody else the map.

### Removed
- The user picker with `/api/auth/dev-users` and `/api/auth/dev-login`.
- The QR scanner (`/scan`, the package `html5-qrcode`, the simulated scan): the parking station scans the driver's QR
  code. A booking has only the "Check in" button and its code; the plate reader moved to its own page, `/plate`.

## [Unreleased]

After pulling: `npm install` in `frontend` (new dev dependencies: Vitest, Testing Library, jsdom, Playwright).

### Added
- **The map on the campus picture:** the lots, their spots, live statuses, routes and the selected spot are drawn on
  the picture instead of the drawn streets and buildings. Tapping a lot zooms in on it, as before. The corners of
  the lots and the gate are in percent in `frontend/src/map/pictureLayout.ts`. Every spot fills a stall painted in the
  picture: its exact four corners between two white lines (`STALLS`, measured from the painted lines), so the lines
  show between the spots; a route ends in that stall. The lot outlines follow the painted green ones.
- **A spot for every painted stall:** 132 spots instead of 82 (West 52, Central 14, North-east 66, with the rows at
  both ends of the North-east lot and on both sides of its middle line). The mock data places them at the painted stalls
  (`app/datasources/mock/stalls.py`); 163 drivers instead of 106 keep the same demand per spot. **Run `make seed` and
  `make train` again.**
- **Minimax in the simulator:** at peak hours, a contested section makes Minimax/Alpha-Beta choose where to try; the
  decision goes into the log.
- **Frontend tests:** `npm test` (Vitest + Testing Library): the booking form, the language switch and the campus
  projection onto the picture. `make test` runs them.

### Changed
- Buttons and other controls are at least 44 × 44 px.
- Live statuses redraw the map at most four times a second, and a section whose spots did not change is not redrawn.
- On phones the Map page scrolls, so the map keeps at least 70% of the screen height.

### Removed
- The Simulation page and its navigation entry. The simulator stays available through `/api/sim`.

## [Step 11] Presentation simulator and admin panel (2026-12-23)

After pulling: `make migrate` (0009: tables `app_settings` and `audit_log`, check-in method `admin`). `make seed`
now also empties both tables.

### Added
- **Simulator** (`app/simulation`, simulated): five scenarios (Normal day, Peak hour, Traffic surge ×2, Lecture ends
  with W1 emptying, Zone closed with C1 under maintenance) on a day after the seeded history. Simulated drivers book,
  pay in advance (VIP), check in early, on time or late, don't show up, announce that they're leaving and leave, all
  through the normal services, so the rules, the knowledge base, the CSP, the background jobs, the payments and
  `/ws/occupancy` really run.
- **`/api/sim`**: `GET` (state, live metrics, new log entries), `POST /start {scenario, speed, policy}`, `/pause`,
  `/reset` (back to the state before the first run, also after a restart), `POST/GET /compare`.
- **Live metrics:** load per section, bookings per minute, average driving distance from the gate and walk to the
  main building, no-shows, on-time share, simulated revenue, CSP balance score and forecast accuracy (regression
  against what happened).
- **Decision log** with explanations: "CSP moved 2 requests from W1 to NE1", "A* chose W2-007 for …", knowledge-base
  refusals and no-show penalties, forecast errors, scenario events.
- **With AI vs without AI:** both policies on the same drivers in rolled-back transactions. Peak hour: 40.5 m against
  48.0 m average walk, 140 m against 147 m driving.
- **Simulation page** (`/simulation`, with the Simulated badge): scenario, policy, speed slider, start/pause/reset,
  the live map, metrics, decision log and the comparison table. For admins, and for everyone signed in with
  `DEMO_MODE` (default: dev mode; `GET /api/health` reports `demo_mode`).
- **Admin page** with tabs: Dashboard (lot and sections now, today's simulated revenue, punctuality from
  `/api/stats/punctuality`, VIP use, check-in/out, cancel, close a spot), Spots (open/close spots and sections, change
  the type), Users (trust scores, clusters, no-shows; trust change with a reason), Rules (booking settings and
  knowledge-base parameters, points and rules, at runtime), Tariffs (band editor), Audit log, System.
- **`/api/admin`**: `dashboard`, `bookings` + `POST bookings/{id}/check-in|check-out|cancel`, `spots`,
  `PATCH spots/{id}`, `PATCH zones/{id}`, `users`, `POST users/{id}/trust`, `GET/PUT/DELETE settings`,
  `GET/PUT knowledge`, `audit`. Tariff changes are audited too.
- `DataSource.within(session_factory)`: the same source reading through other sessions.

## [Step 10] Lecture schedule and the parking assistant (2026-12-22)

After pulling: `make migrate` (0008: notification type `lecture_cancelled` and `notifications.meta`).

### Added
- **My schedule page** (`/schedule`): add, change and delete weekly lectures, or load the university timetable
  (simulated: the schedule the seed generated). The next 7 days show each lecture as booked, cancelled or open; in
  dev mode each one can be cancelled or restored (simulated).
- **Suggested bookings:** each lecture day without a booking gets one from 20 minutes before to 10 minutes after the
  lecture; lectures close together share one up to the 6-hour limit. One tap books it.
- **Timetable adapter:** `DataSource.get_timetable`, `get_cancellations` and `set_cancelled`, with the mock in
  `MockDataSource`. `POST /api/dev/lectures/{id}/cancel` cancels a lecture on a day and notifies at once; the
  background job also checks every round.
- **Notification "Your lecture … was cancelled. Release spot …?"** with a Release button.
- **Parking assistant** (`app/ai/agent.py`): an agent with percepts (occupancy, forecast, schedule, bookings, trust
  score, cancellations), actions (release, check in, book, park now) and a utility as its performance measure. Its
  plans use Minimax, the regression forecast, A*, the knowledge base and Bayes/HMM; every recommendation names them
  and carries the estimated price. `GET /api/agent/recommendations`.
- **Map page:** the card "Recommended for you" above the search, with one-tap actions and "How it was decided".
- `/api/schedule`: `GET/POST /lectures`, `PUT/DELETE /lectures/{id}`, `POST /load-timetable`, `GET /upcoming`.

## [Step 9] NLP booking requests and plate recognition (2026-12-22)

After pulling: `make install` (new: Pillow, SciPy, python-multipart; extra `ocr` with EasyOCR, whose models download
on first use), then `make train` (now also the plate CNN, about 2.5 minutes in all).

### Added
- **NLP parser** (`ai/nlp`, NLP): booking and price requests in Georgian and English, rule-based, with the language
  detected from the script. Relative days (დღეს/ხვალ/ზეგ, today/tomorrow/day after tomorrow), weekdays with
  "next"/მომავალ, calendar dates, Georgian number words with their case endings (თერთმეტზე, ცხრიდან, ნახევარი,
  ორნახევარი), ათის ნახევარზე = 9:30, დილის/საღამოს/ღამის and am/pm, ranges (9-დან 11-მდე, from 10 to 2), sections
  and lots, spot types (VIP, შშმ, EV, staff) and price questions (რა ღირს?, how much for 2 hours?). It returns the
  fields, the missing ones, its assumptions and a confidence. 49 test cases (25 ka, 24 en) plus language, numbers
  and confidence tests.
- **`POST /api/nlp/parse-booking`**: the parsed request with the section resolved, the price from the tariffs, the
  free spot nearest the main building, a problem key when it cannot be booked (past, too long, spot type not
  allowed, nothing free) and an explanation. It books nothing.
- **Optional LLM fallback** (off by default; `NLP_LLM_FALLBACK=true`, extra `llm`, credentials with `ant auth login`
  or `ANTHROPIC_API_KEY`): when the confidence is below `NLP_LLM_THRESHOLD`, Claude fills the fields the rules
  missed. Any failure keeps the rules' answer.
- **Map page:** "Type your request…" under the search button. The card shows what was understood, the confidence,
  the explanation (NLP), the price and the spot; it asks for a missing field and parses the answer with the request.
  "Book" books directly; VIP spots of non-members and "Change the details" open the spot with the form filled in.
- **Synthetic plates** (`make plates`): 200 Georgian plates AA-123-BB as photos (blue GE band, tilt, perspective,
  blur, noise, car background) in `app/datasources/mock/plates`, 9.6 MB of JPEGs with the plate in the file comment.
- **Plate reading** (`ai/vision`, Neural Networks): preprocessing for phone photos (EXIF turn, resize, gray,
  contrast, plate search by vertical edges, deskew), then EasyOCR, or our own character CNN (3 conv blocks, 60 292
  weights), or a simulated reader when neither is available. On 200 unseen synthetic plates the CNN is right on 96%
  of the characters and 78% of the plates; 85% of the plates are cut into 7 characters. Real photos depend mostly on
  EasyOCR; put your own in `backend/tests/plates_real/` (named after the plate) to test them.
- **`POST /api/vision/recognize-plate`** (photo upload): the plate, the confidence, the reader and the place of the
  plate; it checks in the caller's waiting booking with method `plate` (an admin: any car). `GET /api/vision/status`
  and `GET /api/vision/sample-plate` (a synthetic photo of your own plate, simulated).
- **Scan page:** tabs "QR code" and "Recognize plate" with the camera on phones, the gallery, the found plate
  marked on the photo, the result with its area badge (or the Simulated badge), and a test photo of your plate.

## [Step 8] Machine learning: regression, driver clusters and an LSTM (2026-12-22)

After pulling: `make install` (new: scikit-learn, PyTorch for the CPU), then `make train`. Run `make train` again after
every `make seed`. Without trained models the Forecast page and the endpoints say "The models are not trained yet".

### Added
- **Regression** (`ai/ml/regression.py`, Machine Learning): occupancy and tariff revenue of every section and hour,
  from the weekday, the hour, the lectures starting and ending in that hour, and the holiday flag. Linear regression
  first, then gradient boosting (scikit-learn `HistGradientBoostingRegressor`). Revenue is the stored `final_cost` of
  the bookings that ended in that hour (check-out, no-show or cancellation); no price is computed again.
- **Driver clusters** (`ai/ml/clustering.py`, Machine Learning): K-means on arrival time, length of stay, days per
  week, no-show rate, share of VIP spots and minutes late on arrival, standardized. k from 2 to 8 is chosen by the
  silhouette score; the inertia of every k is kept for the elbow. Each cluster is named in ka/en after its most
  telling feature ("Morning regulars", "Occasional", "VIP drivers", …) and described with its center. Stored in
  `users.driver_cluster`.
- **LSTM** (`ai/neural/lstm.py`, Neural Networks, a new package): the next 6 hours of a section's occupancy from the
  previous 48 hours and the known calendar of the hours ahead. One LSTM layer of 32 units, 10 886 weights, Adam with
  early stopping on the latest training weeks; about 20 seconds on a laptop CPU.
- **`make train`** trains everything, prints the metrics and writes `backend/models` (`metadata.json` with the date,
  the test weeks and every metric; `regression.joblib`, `clusters.joblib`, `lstm.pt`). It takes about 30 seconds.
- **Endpoints:** `GET /api/forecast/zones?hours=6&model=linear|boosting|lstm&target=occupancy|revenue` (12 past
  hours with the actual values and the next hours; the LSTM also shows its forecast from 6 hours ago), `GET
  /api/ml/metrics`, `GET /api/ml/clusters` (the points without user ids; the logged-in driver sees their own point and
  cluster). Missing or broken model files give `errors.models_not_trained` (503), never a crash. Every answer has an
  explanation; the forecast names its area.
- **Forecast page:** a chart per section (forecast and actual values, crosshair and tooltip, a table view), toggles
  for the model and for occupancy or revenue; the metrics table with its area badges; the scatter plot of drivers
  colored and shaped by cluster, the cluster cards, "your cluster", and why k was chosen. Both themes, both languages,
  phone to laptop. Chart colors are new theme tokens `--series-1..3`, checked for colorblind readers in both themes.

### Good to know
- Test on the last two weeks (2026-12-06 to 2026-12-19), which the models had not seen. Mean absolute error:

  | Model | Occupancy, every hour | Occupancy 1–6 h ahead | same, 08–20 | Revenue per hour |
  |---|---|---|---|---|
  | Linear regression | 4.4 pts | 4.4 pts | 7.7 pts | 3.82 ₾ |
  | Gradient boosting | **2.1 pts** | **2.2 pts** | **4.1 pts** | **2.18 ₾** |
  | LSTM | – | 2.3 pts | 4.4 pts | – |
  | Nothing changes (baseline) | – | 16.2 pts | 30.3 pts | – |
  | Always the average (baseline) | 19.6 pts | – | – | 5.86 ₾ |

- **The LSTM does not beat gradient boosting here, and that is honest:** the seeded parking follows the timetable
  almost exactly, so the calendar alone predicts it, and the last 48 hours add little. Its error hardly grows from 1 to
  6 hours ahead, which shows that it learned the calendar too. With real sensors, where today can differ from the
  timetable (an event, rain, a closed road), the recent hours should matter more.
- Clusters on the seed: k = 3 for 106 drivers (silhouette 0.25): Morning regulars 69, Occasional 32, VIP drivers 5.
  The seeded drivers have no afternoon habit and no punctuality habit, so no such clusters appear; the names would.
- `ai/vision` stays for the CNN of the cameras; the LSTM has its own package because each package has one AI area.

## [Step 7.1] Probability with spot types and punctuality; no Algorithms page (2026-12-22)

Nothing to run after pulling: the models are trained on the seeded history when the server starts (`make seed`
from Step 1.3 is enough).

### Added
- **Spot types in the Bayes models:** both models (a taken spot becomes free; a free spot is taken) have the type of
  the spot (`regular`, `vip`, `disabled`, `staff`, `ev`) as a feature. VIP, disabled and EV spots are taken far less
  often, which the model now knows instead of averaging them with regular spots.
- **Punctuality as a feature:** the "free soon" model knows how the parked car arrived against its booked start:
  `early`, `on_time` or `late` (within `PUNCTUALITY_TOLERANCE_MINUTES`, as in the punctuality stats), or `no_booking`
  for walk-ins. The history now keeps the booked start of every visit and the type of every spot.
- **VIP spots in the chance:** a driver who may book a VIP spot only by paying in advance (rule `vip_spots`) now gets
  the real chance, with "you can use it only with a booking paid in advance"; before, it was always 0%. Which types
  need prepayment comes from the knowledge base (`bookable_types(user, prepaid=True)`).
- **Explanations** name the arrival of the parked car and the type of a free spot: "The booking of the parked car ends
  at 16:35 (it arrived early for its booking) …", "… at times like this a VIP spot is taken with a chance of 3%."
- `GET /api/predict/free-soon` takes `spot_type` and `arrival`; its `zone_now` counts every car with its own spot type.
- **`make evaluate`** also tests the "taken soon" model, breaks the chance down by spot type, and trains the models of
  Step 7 on the same days to compare.

### Removed
- **The Algorithms page** (`/algorithms`: the tabs for Search, Knowledge, CSP, Minimax, Bayes and HMM), with its
  components, API hooks and 174 texts. The AI is shown where drivers use it: the route of the best spot (Search), the
  proof of a refused booking (Knowledge) and the chance on every spot (Uncertainty). The endpoints behind the page
  stay in the API and in `/docs`: `/api/search/compare`, `/api/csp/assign`, `/api/adversarial/recommend-zone`,
  `/api/rules/evaluate`, `/api/predict/free-soon`, `/api/predict/hmm`.

### Changed
- All Bayes and HMM explanations carry the Uncertainty badge (`AiExplanation area="uncertainty"`); after removing the
  page that is the chance on the map and in the search result.
- The HMM learns from all 82 spots on the last 20 workdays (was every second spot of 250, 10 workdays).

### Good to know
- `make evaluate` on the held-out two weeks, Step 7.1 against Step 7 (Brier score, lower is better):

  | Prediction | Step 7.1 | Step 7 |
  |---|---|---|
  | Bayes: free within 15 / 30 min | 0.0402 / 0.0779 | 0.0398 / 0.0774 |
  | Bayes: taken within 30 min | 0.0047 | 0.0048 |
  | Chance shown, free in 15 / 30 / 60 min | 0.0136 / 0.0251 / 0.0365 | 0.0136 / 0.0251 / 0.0371 |

  Calibration error of the chance in 60 minutes on EV / disabled / staff spots: 0.6% / 0.8% / 1.1% (Step 7: 1.5% /
  1.2% / 1.5%). Viterbi: 98.7% of steps; HMM Brier 0.0457.
- **Punctuality hardly helps on this data, and that is honest:** the seed draws a booked car's arrival and departure
  independently and gives drivers no punctuality habit, so early, on-time and late arrivals overstay about equally
  (4–7%). The feature mainly tells booked cars from walk-ins. "Free within 15 minutes" is 0.0005 worse with it; the
  60-minute chance is slightly better. With real check-ins, where late drivers may also leave late, the model would
  learn that without changes.
- The chance for a parked car with a booking still comes from how late drivers left after their booked end, which was
  better on held-out weeks than any mix with Bayes and the HMM; the Bayes model decides for walk-ins and as a fallback.
- An HMM per spot type was tried and dropped: it was not better (Viterbi 98.6% against 98.7%).

## [Step 1.3] The real campus: three lots, one gate (2026-12-22)

After pulling: run `make seed` (it **replaces all data**: the old zones A–F are gone). It also needs migration 0007,
which `make seed` and `make dev` run.

### Added
- **Lots above zones:** lot → sections → spots. Table `lots` (code, names, outline); `zones` are now the sections
  of a lot (`lot_id`, `outline`, codes like `W1`); `spots.walk_m` is the walking distance to the main building.
  Table `campus_features` holds the roads, buildings and the entrance for the map. Migration 0007.
- **The campus as traced from the map** (`app/datasources/mock/campus.py`): traced in pixels of the wider map
  `frontend/src/map/docs/img_6.png` and turned into meters with its scale bar (50 m = 144 px, **0.347 m per pixel**),
  origin at the image's top-left. The layout of the West and Central lots follows street-level photos (`img_1.png`
  to `img_5.png`); the counts live in `config.py`, **82 spots** in all.
  - **Gate** on Pata Saakadze street, just west of Aspindza Turn: the only way in and out.
  - **West lot** (W1, W2), 40 spots: a strip between the main building and Aspindza Turn, fenced off from the road.
    Cars enter through the barrier with the guard booth in its middle; from there the spots are on the left (W1,
    north) and on the right (W2, south), two rows of 10 on each aisle. Nothing is parked in the middle.
  - **Central lot** (C1), 16 spots: the yard behind a barrier next to the shop, one aisle straight in from Aspindza
    Turn with a row of 8 on either side. The campus road ends here; there is no exit to the south.
  - **North-east lot** (NE1, NE2), 26 spots: along the side road, joined to it at both ends; estimated from the map
    (2.5 × 5 m spots, an aisle of about 33 m with a row on each side).
  - The wider map also gives the streets around the campus (Pata Saakadze street, Aspindza Turn to the south and the
    north-east, Akhalarsenali I St). They are drawn, but the map's overview is the campus itself.
- **`GET /api/campus`:** the lots with their live load and sections, the roads, buildings, the gate and the bounds.
  `/api/zones` returns `lot_id` and `outline`, the spots `walk_m`.
- **Campus map:** roads, buildings and the gate; the lots are colored by load (green below 50%, yellow up to 85%,
  red above, with the matching text color). Tapping a lot zooms into it and shows its spots, turned along their
  aisle. On phones the labels are shorter. The list view groups the sections by lot. The spot panel shows the lot
  and the walk to the main building.
- **Punctuality by lot:** `GET /api/stats/punctuality` has `by_lot` (arrivals, on-time %, late arrivals, no-shows).
- **CSP balances lots and sections:** a spot counts towards its section and its lot, and nobody is put in a lot or a
  section above the load limit while another one has room. `/api/csp/assign` returns `lots` next to `zones`.

### Changed
- **Search cost:** driving distance + congestion penalty in busy sections + **walk to the main building** (weight
  `SEARCH_WALKING_WEIGHT` = 2) + **two-way traffic on the campus roads**: since cars come in and leave through the
  same gate, the roads cost more when the whole campus is busy. All of it only adds to the road length.
- **A* heuristic:** the straight line to a spot plus that spot's weighted walk (still admissible and consistent),
  which halves the nodes A* expands. On this small graph BFS can expand fewer nodes, because it stops at the spot
  with the fewest road segments; but that spot is often not the cheapest. The tests check that A* is always the
  cheapest and expands fewer nodes than DFS, and fewer than BFS in the West lot.
- **Edge lengths are rounded up**, so no road is shorter than the straight line on the diagonal North-east lot.
- **Explanations** name the lot and the walk. At 09:47 on the demo day, with West and Central nearly full: "Chose
  NE1-002 (North-east lot): 178 m from the entrance, 88 m on foot to the main building. The lot is 65% full, section
  NE1 69%."
- **Seeded history**, smaller for the smaller campus: 106 users, 4 994 bookings (was 610 and about 30 800). At the
  weekday peak the campus is about 89% full; the West lot fills most (96%), then Central (90%), the North-east lot
  least (78%). Single days range from 77% to 95%: with 82 spots one car is more than 1%. 4 VIP spots (5%), the best
  by drive plus walk, all in the West lot by the guard booth; 8 VIP members. One EV charger per section.
- Texts say "section" instead of "zone"; the entrance select shows "Gate on Pata Saakadze street".

### Good to know
- The knowledge base rules and the tariffs did not need changes: none of them depends on the layout.
- Minimax and the Bayes / HMM models still work per section.
- `make evaluate` on the new history (the models did not change, only the data). Chance shown to drivers, free in
  15 / 30 / 60 minutes: Brier score 0.014 / 0.025 / 0.037, calibration error 0.6% / 0.6% / 1.3%. Bayes alone, free
  within 15 / 30 minutes: 0.040 / 0.077, calibration 0.7% / 1.3%. Viterbi finds the right state in 98.7% of steps.
- The North-east count is the least certain: no photo of it yet.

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
