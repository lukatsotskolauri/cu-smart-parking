"""Writes the 200 synthetic plate photos to app/datasources/mock/plates (make plates).

AI area: Neural Networks
"""

from random import Random

from app.ai.vision.synthetic import random_plate, render_scene, save_scene
from app.services.plate_training import PLATES_DIR

COUNT = 200
SEED = 0


def main() -> None:
    PLATES_DIR.mkdir(parents=True, exist_ok=True)
    for old in PLATES_DIR.glob("*.jpg"):
        old.unlink()
    rng = Random(SEED)
    for i in range(COUNT):
        plate = random_plate(rng)
        save_scene(render_scene(plate, rng), PLATES_DIR / f"{i:03d}_{plate}.jpg")
    print(f"{COUNT} plates in {PLATES_DIR}")


if __name__ == "__main__":
    main()
