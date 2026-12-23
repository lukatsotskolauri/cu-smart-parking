"""Synthetic photos of Georgian plates: a white plate with the blue "GE" band and black
AA-123-BB, in a scene with noise, blur, rotation and perspective. For the CNN and for tests.

AI area: Neural Networks
"""

from functools import lru_cache
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.ai.vision.plates import DIGITS, LETTERS

#: A Georgian plate is 520 × 112 mm; drawn at 2 px per mm.
PLATE_SIZE = (1040, 224)
SCENE_SIZE = (640, 400)
_FONTS = ("arialbd.ttf", "verdanab.ttf", "tahomabd.ttf", "calibrib.ttf", "DejaVuSans-Bold.ttf")
BAND_BLUE = (0, 51, 153)


@lru_cache
def fonts(size: int) -> tuple[ImageFont.FreeTypeFont, ...]:
    """The bold fonts of this computer, and Pillow's own, so that the set is never empty."""
    found = []
    for name in _FONTS:
        try:
            found.append(ImageFont.truetype(name, size))
        except OSError:
            pass
    return (*found, ImageFont.load_default(size))


def random_plate(rng: Random) -> str:
    letters = "".join(rng.choice(LETTERS) for _ in range(4))
    return f"{letters[:2]}-{''.join(rng.choice(DIGITS) for _ in range(3))}-{letters[2:]}"


def draw_plate(plate: str, font_index: int = 0) -> Image.Image:
    """The plate itself, straight on."""
    width, height = PLATE_SIZE
    image = Image.new("RGB", PLATE_SIZE, "white")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=18, outline="black", width=7)
    band = 120
    draw.rounded_rectangle((7, 7, band, height - 8), radius=10, fill=BAND_BLUE)
    # The flag: white with the red cross, above "GE".
    fx, fy, fw, fh = 26, 30, 76, 52
    draw.rectangle((fx, fy, fx + fw, fy + fh), fill="white")
    draw.rectangle((fx + fw // 2 - 5, fy, fx + fw // 2 + 5, fy + fh), fill=(218, 0, 18))
    draw.rectangle((fx, fy + fh // 2 - 5, fx + fw, fy + fh // 2 + 5), fill=(218, 0, 18))
    draw.text((band // 2 + 4, 160), "GE", fill="white", font=fonts(48)[0], anchor="mm")

    text_box = (band + 24, 30, width - 30, height - 30)
    size = 160
    while True:  # the largest size that fits: real plates fill the white part
        font = fonts(size)[font_index % len(fonts(size))]
        left, top, right, bottom = draw.textbbox((0, 0), plate, font=font, anchor="mm")
        if right - left <= text_box[2] - text_box[0] and bottom - top <= text_box[3] - text_box[1]:
            break
        size -= 4
    draw.text(
        ((text_box[0] + text_box[2]) / 2, (text_box[1] + text_box[3]) / 2),
        plate,
        fill="black",
        font=font,
        anchor="mm",
    )
    return image


def _perspective(image: Image.Image, rng: Random, amount: float) -> Image.Image:
    """Tilts the plate a little, as a camera that is not straight in front of it."""
    w, h = image.size
    d = [rng.uniform(-amount, amount) * w for _ in range(8)]
    corners = [(d[0], d[1]), (w + d[2], d[3]), (w + d[4], h + d[5]), (d[6], h + d[7])]
    target = [(0, 0), (w, 0), (w, h), (0, h)]
    matrix = []
    for (x, y), (u, v) in zip(target, corners, strict=True):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    rhs = np.array([c for corner in corners for c in corner])
    coefficients = np.linalg.solve(np.array(matrix, dtype=float), rhs)
    return image.transform(
        (w, h),
        Image.Transform.PERSPECTIVE,
        tuple(coefficients),
        Image.Resampling.BICUBIC,
        fillcolor=(0, 0, 0, 0),
    )


def render_scene(plate: str, rng: Random) -> Image.Image:
    """A photo-like picture of the plate on a car, with the plate number in its PNG text."""
    drawn = draw_plate(plate, rng.randrange(len(fonts(150)))).convert("RGBA")
    # A transparent margin, so that tilting does not cut the plate's corners.
    flat = Image.new("RGBA", (drawn.width + 120, drawn.height + 60), (0, 0, 0, 0))
    flat.paste(drawn, (60, 30))
    flat = _perspective(flat, rng, 0.03)
    plate_width = rng.randint(260, 520)
    flat = flat.resize((plate_width, round(plate_width * flat.height / flat.width)))
    flat = flat.rotate(rng.uniform(-7, 7), expand=True, resample=Image.Resampling.BICUBIC)

    car = tuple(rng.randint(20, 230) for _ in range(3))
    scene = Image.new("RGB", SCENE_SIZE, car)
    draw = ImageDraw.Draw(scene)
    for _ in range(rng.randint(2, 6)):  # bumper, lights, the grille
        x, y = rng.randint(0, 600), rng.randint(0, 380)
        shade = tuple(min(255, max(0, c + rng.randint(-60, 60))) for c in car)
        draw.rectangle((x, y, x + rng.randint(30, 260), y + rng.randint(8, 60)), fill=shade)
    x = rng.randint(0, max(SCENE_SIZE[0] - flat.width, 0))
    y = rng.randint(0, max(SCENE_SIZE[1] - flat.height, 0))
    scene.paste(flat, (x, y), flat)

    scene = scene.filter(ImageFilter.GaussianBlur(rng.uniform(0, 1.4)))
    pixels = np.asarray(scene, dtype=np.float32)
    pixels = pixels * rng.uniform(0.65, 1.15) + rng.uniform(-25, 25)
    noise = np.random.default_rng(rng.randrange(2**32)).normal(0, rng.uniform(2, 14), pixels.shape)
    scene = Image.fromarray(np.clip(pixels + noise, 0, 255).astype(np.uint8))
    scene.info["plate"] = plate
    return scene


def save_scene(image: Image.Image, path) -> None:
    """As a JPEG, like a phone photo, with the plate in the JPEG comment."""
    image.save(path, quality=85, comment=image.info["plate"].encode())
