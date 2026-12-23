"""Prepares a photo for reading the plate: upright and smaller, gray with the plate's blue
band and red flag washed out, stretched contrast, the plate region found by its dense
vertical edges, straightened, and the characters cut apart.

Plain NumPy and SciPy, so it works on phone photos without OpenCV.

AI area: Neural Networks
"""

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy import ndimage

#: Longer side after resizing: plates stay readable, the search stays fast.
MAX_SIDE = 1024
CHAR_SIZE = 32
#: Local thresholds to try (window as a share of the height, offset): plates differ.
THRESHOLDS = ((0.2, 0.1), (0.5, 0.06), (0.3, 0.15), (0.5, 0.1), (0.2, 0.04))


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    width: int
    height: int

    def scaled(self, factor: float) -> "Box":
        return Box(*(round(v * factor) for v in (self.x, self.y, self.width, self.height)))


@dataclass(frozen=True)
class Prepared:
    image: Image.Image
    #: Gray values from 0 (black) to 1 (white).
    gray: np.ndarray
    #: Original pixels per prepared pixel.
    scale: float


def load_image(data: bytes) -> Image.Image:
    """Raises ValueError for anything that is not an image."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("not an image") from error
    info = dict(image.info)
    image = ImageOps.exif_transpose(image).convert("RGB")  # phones store the rotation apart
    image.info.update({k: v for k, v in info.items() if k in ("plate", "comment")})
    return image


def to_gray(image: Image.Image) -> np.ndarray:
    """Gray, with the blue band and red flag of the plate turned white: they are not text."""
    rgb = np.asarray(image, dtype=np.float32) / 255
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    gray = 0.299 * r + 0.587 * g + 0.114 * b
    colored = (b - np.maximum(r, g) > 0.18) | (r - np.maximum(g, b) > 0.3)
    return np.where(colored, 1.0, gray)


def stretch(gray: np.ndarray) -> np.ndarray:
    low, high = np.percentile(gray, (2, 98))
    return np.clip((gray - low) / max(high - low, 1e-3), 0, 1)


def prepare(image: Image.Image) -> Prepared:
    scale = max(image.size) / MAX_SIDE
    if scale > 1:
        size = (round(image.width / scale), round(image.height / scale))
        image = image.resize(size, Image.Resampling.LANCZOS)
    else:
        scale = 1.0
    return Prepared(image=image, gray=stretch(to_gray(image)), scale=scale)


def otsu(values: np.ndarray) -> float:
    histogram, edges = np.histogram(values, bins=64, range=(0, 1))
    weights = histogram.cumsum()
    means = (histogram * edges[:-1]).cumsum()
    total, mean = weights[-1], means[-1]
    between = (mean * weights - means * total) ** 2 / np.maximum(weights * (total - weights), 1)
    return float(edges[int(np.argmax(between))])


def find_plates(gray: np.ndarray, limit: int = 3) -> list[Box]:
    """Candidate plate regions, the likeliest first: a row of dark characters on a light,
    wide rectangle makes many vertical edges close together."""
    height, width = gray.shape
    edges = np.abs(ndimage.sobel(gray, axis=1))
    mask = edges > max(edges.mean() + 1.5 * edges.std(), 0.15)
    scored: list[tuple[float, Box]] = []
    # The dashes leave gaps between groups of characters; the right closing size depends on
    # how big the plate is in the photo, so try a few.
    for gap in (width // 60, width // 32, width // 18):
        _candidates(gray, mask, max(gap, 3), scored)
    scored.sort(key=lambda item: -item[0])
    kept: list[Box] = []
    for _, box in scored:
        if all(_overlap(box, other) < 0.6 for other in kept):
            kept.append(box)
    return kept[:limit]


def _overlap(a: Box, b: Box) -> float:
    """Intersection over union."""
    w = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    h = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / (a.width * a.height + b.width * b.height - inter)


def _candidates(
    gray: np.ndarray, edges: np.ndarray, gap: int, scored: list[tuple[float, Box]]
) -> None:
    height, width = gray.shape
    mask = ndimage.binary_closing(edges, structure=np.ones((3, gap)))
    mask = ndimage.binary_opening(mask, structure=np.ones((3, 3)))
    labels, _ = ndimage.label(mask)
    for index, region in enumerate(ndimage.find_objects(labels), start=1):
        if region is None:
            continue
        ys, xs = region
        h, w = ys.stop - ys.start, xs.stop - xs.start
        if h < 8 or w < 40 or not 1.8 <= w / h <= 12 or w * h < 0.001 * width * height:
            continue
        fill = (labels[region] == index).mean()
        patch = gray[region]
        contrast = patch.std()
        aspect = np.exp(-((((w / h) - 4.5) / 3) ** 2))
        score = fill * contrast * aspect * np.sqrt(w * h)
        if fill < 0.3 or contrast < 0.15:
            continue
        # Room for the band on the left and for the frame around the characters.
        box = Box(
            max(0, round(xs.start - 0.15 * w)),
            max(0, round(ys.start - 0.3 * h)),
            0,
            0,
        )
        box = Box(
            box.x,
            box.y,
            min(width, round(xs.stop + 0.06 * w)) - box.x,
            min(height, round(ys.stop + 0.3 * h)) - box.y,
        )
        scored.append((score, box))


def crop(gray: np.ndarray, box: Box) -> np.ndarray:
    return gray[box.y : box.y + box.height, box.x : box.x + box.width]


def deskew(plate: np.ndarray) -> np.ndarray:
    """Turns the plate so that its rows of ink are level: the angle with the sharpest
    profile of dark pixels per row."""
    # The angle is found on a small copy: 21 rotations of the full crop would be slow.
    small = ndimage.zoom(plate, min(1.0, 48 / plate.shape[0]), order=1)
    dark = (small < otsu(small)).astype(np.float32)
    best, best_angle = -1.0, 0.0
    for angle in np.arange(-10, 10.5, 1.0):
        rows = ndimage.rotate(dark, angle, reshape=False, order=0).sum(axis=1)
        if (spread := float(rows.var())) > best:
            best, best_angle = spread, float(angle)
    if best_angle == 0:
        return plate
    return ndimage.rotate(plate, best_angle, reshape=False, order=1, mode="nearest")


def segment(plate: np.ndarray, count: int = 7) -> list[np.ndarray] | None:
    """The characters of the plate from left to right, each a CHAR_SIZE square with ink as 1;
    None unless exactly ``count`` were found."""
    for window, offset in THRESHOLDS:
        found = char_boxes(plate, window, offset)
        if found is None:
            return None
        chars = _pick(*found, count)
        if chars is not None:
            return chars
    return None


def _pick(
    plate: np.ndarray, boxes: list[tuple[int, int, int, int]], count: int
) -> list[np.ndarray] | None:
    if len(boxes) < count:
        return None
    median = float(np.median([b[3] - b[2] for b in boxes]))
    boxes = [b for b in boxes if abs((b[3] - b[2]) - median) <= 0.25 * median]
    if len(boxes) > count:  # specks of the same height: keep the biggest
        boxes = sorted(boxes, key=lambda b: -(b[1] - b[0]) * (b[3] - b[2]))[:count]
    if len(boxes) != count:
        return None
    boxes.sort()
    ink = 1 - plate
    return [_square(ink[y0:y1, x0:x1]) for x0, x1, y0, y1 in boxes]


def char_boxes(
    plate: np.ndarray, window: float = 0.2, offset: float = 0.1
) -> tuple[np.ndarray, list[tuple[int, int, int, int]]] | None:
    """The plate as it was cut, and boxes (x0, x1, y0, y1) of what looks like a character."""
    if plate.shape[0] < 12 or plate.shape[1] < 40:
        return None
    if plate.shape[0] < 120:  # a small plate in the photo: more pixels for the thresholds
        plate = ndimage.zoom(plate, 120 / plate.shape[0], order=1)
    plate = stretch(plate)
    height, width = plate.shape
    # Ink is darker than its surroundings: a car body around the plate is not.
    local = ndimage.uniform_filter(plate, size=max(15, int(height * window)))
    dark = (plate < local - offset) & (plate < otsu(plate) + 0.15)
    # The frame of the plate: lines far longer than a character, which would join them all.
    frame = ndimage.binary_opening(dark, structure=np.ones((1, width // 3))) | (
        ndimage.binary_opening(dark, structure=np.ones((int(height * 0.55), 1)))
    )
    dark &= ~ndimage.binary_dilation(frame, iterations=2)
    labels, _ = ndimage.label(dark, structure=np.ones((3, 3)))
    boxes = []
    for index, region in enumerate(ndimage.find_objects(labels), start=1):
        if region is None:
            continue
        ys, xs = region
        h, w = ys.stop - ys.start, xs.stop - xs.start
        fill = (labels[region] == index).mean()
        # Characters are tall, not as wide as the frame, not touching both edges.
        if not 0.2 * height <= h <= 0.95 * height or w > 0.2 * width or h < 0.6 * w:
            continue
        if fill < 0.12 or (ys.start == 0 and ys.stop == height):
            continue
        boxes.append((xs.start, xs.stop, ys.start, ys.stop))
    return plate, boxes


def _square(char: np.ndarray) -> np.ndarray:
    """Pads a character to a square with a margin and scales it to CHAR_SIZE."""
    h, w = char.shape
    side = int(max(h, w) * 1.15) + 2
    canvas = np.zeros((side, side), dtype=np.float32)
    top, left = (side - h) // 2, (side - w) // 2
    canvas[top : top + h, left : left + w] = char
    canvas = (canvas - canvas.min()) / max(float(canvas.max() - canvas.min()), 1e-3)
    image = Image.fromarray((canvas * 255).astype(np.uint8)).resize(
        (CHAR_SIZE, CHAR_SIZE), Image.Resampling.BILINEAR
    )
    return np.asarray(image, dtype=np.float32) / 255
