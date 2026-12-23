"""Train the regression, the LSTM and the driver clusters: ``make train``.

The models learn from the seeded history except its last two weeks, which test them. They are
written to ``ML_MODELS_DIR`` (``backend/models``) with their metrics; the API reads them there.

AI area: Machine Learning
"""

import time

from app.core.clock import get_clock
from app.core.db import SessionLocal
from app.services.ml_store import models_dir
from app.services.ml_training import train_all

TARGET_UNITS = {"occupancy": ("percentage points", 100), "revenue": ("GEL per zone and hour", 1)}


def main() -> None:
    started = time.perf_counter()
    with SessionLocal() as session:
        metadata = train_all(session, get_clock().now(), log=lambda text: print(f"  {text}"))
    print(
        f"Trained on {metadata['trained_until'][:10]} and before, "
        f"tested on {metadata['test_from'][:10]} to {metadata['test_until'][:10]}"
    )

    for target, models in metadata["regression"].items():
        unit, scale = TARGET_UNITS[target]
        print(f"\nRegression of {target}: mean absolute error in {unit} (all hours / 08-20)")
        for name, m in models.items():
            print(f"  {name:<12} {m['mae'] * scale:>8.2f} {m['mae_day_hours'] * scale:>8.2f}")

    lstm = metadata["lstm"]
    comparison = lstm["comparison"]
    print(f"\nLSTM: {lstm['weights']} weights, {lstm['epochs']} epochs (best {lstm['best_epoch']})")
    print(f"Occupancy 1-{comparison['horizon']} hours ahead on {comparison['windows']} forecasts:")
    print("  model         MAE, points  08-20   by hours ahead")
    for name, m in comparison["models"].items():
        ahead = " ".join(f"{v * 100:4.1f}" for v in m["mae_by_hours_ahead"])
        print(f"  {name:<12} {m['mae'] * 100:>8.2f} {m['mae_day_hours'] * 100:>8.2f}   {ahead}")

    clusters = metadata["clusters"]
    print(f"\nDriver clusters: k = {clusters['k']} for {clusters['drivers']} drivers")
    for c in clusters["choices"]:
        print(f"  k={c['k']}  inertia {c['inertia']:8.1f}  silhouette {c['silhouette']:.3f}")
    for c in clusters["clusters"]:
        print(f"  {c['index']}: {c['name']['en']:<22} {c['size']:>3}  {c['description']['en']}")

    seconds = " ".join(f"{k} {v:.1f}s" for k, v in metadata["seconds"].items())
    print(f"\nSaved to {models_dir()} in {time.perf_counter() - started:.0f} s ({seconds})")


if __name__ == "__main__":
    main()
