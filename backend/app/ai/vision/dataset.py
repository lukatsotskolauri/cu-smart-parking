"""Synthetic plates cut into characters, for training and testing the character CNN. No
PyTorch here: these functions run in worker processes.

AI area: Neural Networks
"""

from pathlib import Path
from random import Random

from PIL import Image

from app.ai.vision.preprocess import crop, deskew, find_plates, prepare, segment
from app.ai.vision.synthetic import render_scene


def characters(image: Image.Image):
    """The 7 characters of the likeliest plate region, or None."""
    prepared = prepare(image)
    for box in find_plates(prepared.gray):
        if chars := segment(deskew(crop(prepared.gray, box))):
            return chars
    return None


def rendered(job: tuple[str, int]):
    """A training plate, rendered from its seed and cut."""
    plate, seed = job
    return plate, characters(render_scene(plate, Random(seed)))


def from_file(path: Path):
    """A saved plate photo, cut; the plate is in the file name (``007_AB-123-CD.jpg``)."""
    with Image.open(path) as image:
        return path.stem.split("_", 1)[1], characters(image.convert("RGB"))
