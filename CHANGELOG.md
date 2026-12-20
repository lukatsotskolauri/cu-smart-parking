# Changelog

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
