"""Test the predictions on days they were not trained on: ``make evaluate``.

The last two weeks of the seeded history are held out; the models learn from the rest. The
models of Step 7.1 (spot types, punctuality on arrival) are compared with those of Step 7,
trained on the same days.

AI area: Uncertainty
"""

from collections import defaultdict
from datetime import timedelta

from app.ai.probability.chance import SpotModels, chance_free
from app.ai.probability.evaluation import Report, evaluate
from app.ai.probability.free_soon import (
    FREED_FEATURES,
    HORIZONS,
    STEP_7_FREED_FEATURES,
    STEP_7_TAKEN_FEATURES,
    TAKEN_FEATURES,
    freed_samples,
    taken_samples,
)
from app.ai.probability.history import days_between
from app.ai.probability.spot_hmm import (
    FREE,
    LEAVING_SOON,
    STATES,
    day_steps,
    observe,
    true_state,
)
from app.core.clock import TBILISI
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.datasources.mock.config import DEFAULT_CONFIG
from app.services.history import load_history
from app.services.predictions import midnight, train_until

HELD_OUT_DAYS = 14
CHANCE_MINUTES = (15, 30, 60)
#: Each of them is trained on the same days, and tested on the same held-out days.
VARIANTS = {
    "Step 7.1": {},
    "no arrival": {"freed_features": [f for f in FREED_FEATURES if f != "arrival"]},
    "no spot type": {
        "freed_features": [f for f in FREED_FEATURES if f != "spot_type"],
        "taken_features": [f for f in TAKEN_FEATURES if f != "spot_type"],
    },
    "Step 7": {
        "freed_features": STEP_7_FREED_FEATURES,
        "taken_features": STEP_7_TAKEN_FEATURES,
    },
}
Predictions = list[tuple[float, bool, int]]


def show(title: str, report: Report) -> None:
    print(f"\n{title}")
    print(f"  {report.count} predictions, it happened in {report.base_rate:.1%} of them")
    print(f"  accuracy           {report.accuracy:.1%}  (always the usual answer:", end=" ")
    print(f"{report.baseline_accuracy:.1%})")
    print(f"  Brier score       {report.brier:.4f}  (always the average:", end=" ")
    print(f"{report.baseline_brier:.4f}; lower is better)")
    print(f"  calibration error  {report.calibration_error:.1%}")
    print("  predicted    mean  observed    count")
    for b in report.bins:
        print(f"  {b.low:>4.0%}-{b.high:<4.0%} {b.predicted:>6.1%} {b.observed:>9.1%} {b.count:>8}")


def predictions(models: SpotModels, histories, days) -> dict[str, Predictions]:
    """Every kind of prediction on the held-out days, by name."""
    tolerance, timetable = models.tolerance, models.timetable
    found: dict[str, Predictions] = defaultdict(list)
    freed = freed_samples(histories, days, timetable, TBILISI, tolerance)
    taken = taken_samples(histories, days, timetable, TBILISI)
    for horizon in HORIZONS:
        found[f"freed {horizon}"] = [
            (models.freed.probability(conditions, horizon), left, times)
            for (conditions, left), times in freed[horizon].items()
        ]
        found[f"taken {horizon}"] = [
            (models.taken.probability(conditions, horizon), was_taken, times)
            for (conditions, was_taken), times in taken[horizon].items()
        ]

    workdays = [d for d in days if not timetable.is_day_off(d)]
    grace = timedelta(minutes=get_settings().no_show_grace_minutes)
    leaving = STATES.index(LEAVING_SOON)
    right = total = 0
    for history in histories:
        hmm = models.hmm
        for day, today in history.by_day(workdays):
            moments = day_steps(day, TBILISI)
            observations = [observe(today, m) for m in moments]
            truth = [true_state(today, m) for m in moments]
            path = hmm.viterbi(observations)
            right += sum(a == b for a, b in zip(path, truth, strict=True))
            total += len(truth)
            found["hmm"] += [
                (belief[leaving], state == LEAVING_SOON, 1)
                for belief, state in zip(hmm.forward(observations), truth, strict=True)
                if state != FREE
            ]
            for now in moments[11::12]:
                for minutes in CHANCE_MINUTES:
                    at = now + timedelta(minutes=minutes)
                    chance = chance_free(models, today, now, at, grace=grace)
                    result = (chance.probability, today.is_free_at(at), 1)
                    found[f"chance {minutes}"].append(result)
                    found[f"chance {minutes} {history.spot_type}"].append(result)
    found["viterbi"] = [(right / total, True, 1)]
    return found


TITLES = {
    **{f"freed {h}": f"Bayes: a taken spot becomes free within {h} minutes" for h in HORIZONS},
    **{f"taken {h}": f"Bayes: a free spot is taken within {h} minutes" for h in HORIZONS},
    "hmm": "HMM: a parked car leaves within 15 minutes (forward algorithm)",
    **{f"chance {m}": f"Chance shown to drivers: free in {m} minutes" for m in CHANCE_MINUTES},
}


def compare(results: dict[str, dict[str, Predictions]]) -> None:
    """Brier score and calibration error of every variant, side by side."""
    names = list(results)
    print("\nCompared with Step 7 (Brier score / calibration error; lower is better)")
    print(f"  {'':<26}" + "".join(f"{name:>20}" for name in names))
    rows = [*TITLES, *sorted(k for k in results[names[0]] if k.count(" ") == 2)]
    for row in rows:
        cells = []
        for name in names:
            found = results[name].get(row)
            if not found:
                cells.append(f"{'-':>20}")
                continue
            report = evaluate(found)
            cells.append(f"{report.brier:>12.4f} / {report.calibration_error:>4.1%}")
        print(f"  {row:<26}" + "".join(cells))
    viterbi = "".join(f"{results[n]['viterbi'][0][0]:>20.1%}" for n in names)
    print(f"  {'Viterbi right':<26}{viterbi}")


def main() -> None:
    end = DEFAULT_CONFIG.history_end
    start = end - timedelta(days=HELD_OUT_DAYS)
    tolerance = get_settings().punctuality_tolerance_minutes
    with SessionLocal() as session:
        trained = {
            name: train_until(session, start, **options) for name, options in VARIANTS.items()
        }
        histories = load_history(session, midnight(start), midnight(end))
    if not any(h.visits for h in histories):
        raise SystemExit("No history in the database. Run `make seed` first.")
    days = days_between(start, end)
    print(f"Trained before {start}, tested on {start} to {end - timedelta(days=1)}")
    print(f"Arrivals within {tolerance} minutes of the booked start count as on time")

    results = {name: predictions(models, histories, days) for name, models in trained.items()}
    newest = results["Step 7.1"]
    for key, title in TITLES.items():
        show(title, evaluate(newest[key]))
        if key == "hmm":
            print(f"  Viterbi finds the right state in {newest['viterbi'][0][0]:.1%} of all steps")
    compare(results)


if __name__ == "__main__":
    main()
