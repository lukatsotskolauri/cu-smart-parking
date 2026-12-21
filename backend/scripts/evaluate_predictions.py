"""Test the predictions on days they were not trained on: ``make evaluate``.

The last two weeks of the seeded history are held out; the models learn from the rest.

AI area: Uncertainty
"""

import random
from datetime import timedelta

from app.ai.probability.chance import chance_free
from app.ai.probability.evaluation import Report, evaluate
from app.ai.probability.free_soon import HORIZONS, freed_samples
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
#: The HMM and the chance take longer to compute, so they are tested on some of the spots.
SAMPLED_SPOTS = 100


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


def main() -> None:
    end = DEFAULT_CONFIG.history_end
    start = end - timedelta(days=HELD_OUT_DAYS)
    with SessionLocal() as session:
        models = train_until(session, start)
        histories = load_history(session, midnight(start), midnight(end))
    if not any(h.visits for h in histories):
        raise SystemExit("No history in the database. Run `make seed` first.")
    days = days_between(start, end)
    print(f"Trained before {start}, tested on {start} to {end - timedelta(days=1)}")

    samples = freed_samples(histories, days, models.timetable, TBILISI)
    for horizon in HORIZONS:
        predictions = [
            (models.freed.probability(conditions, horizon), left, times)
            for (conditions, left), times in samples[horizon].items()
        ]
        show(f"Bayes: a taken spot becomes free within {horizon} minutes", evaluate(predictions))

    workdays = [d for d in days if not models.timetable.is_day_off(d)]
    some = random.Random(1).sample(histories, min(SAMPLED_SPOTS, len(histories)))
    grace = timedelta(minutes=get_settings().no_show_grace_minutes)
    leaving = STATES.index(LEAVING_SOON)
    beliefs: list[tuple[float, bool, int]] = []
    chances: dict[int, list[tuple[float, bool, int]]] = {15: [], 30: [], 60: []}
    right = total = 0
    for history in some:
        for day, today in history.by_day(workdays):
            moments = day_steps(day, TBILISI)
            observations = [observe(today, m) for m in moments]
            truth = [true_state(today, m) for m in moments]
            path = models.hmm.viterbi(observations)
            right += sum(a == b for a, b in zip(path, truth, strict=True))
            total += len(truth)
            beliefs += [
                (belief[leaving], state == LEAVING_SOON, 1)
                for belief, state in zip(models.hmm.forward(observations), truth, strict=True)
                if state != FREE
            ]
            for now in moments[11::12]:
                for minutes, results in chances.items():
                    at = now + timedelta(minutes=minutes)
                    found = chance_free(models, today, now, at, grace=grace)
                    results.append((found.probability, today.is_free_at(at), 1))
    show("HMM: a parked car leaves within 15 minutes (forward algorithm)", evaluate(beliefs))
    print(f"  Viterbi finds the right state in {right / total:.1%} of all steps")
    for minutes, results in chances.items():
        show(f"Chance shown to drivers: free in {minutes} minutes", evaluate(results))


if __name__ == "__main__":
    main()
