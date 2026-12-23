"""Plates: the format, the synthetic photos, finding and cutting the plate, and the CNN."""

import io
from random import Random

import numpy as np
import pytest
import torch

from app.ai.vision.cnn import CLASSES, CharCNN, read_plate, train, weight_count
from app.ai.vision.dataset import characters, rendered
from app.ai.vision.plates import PLATE, normalize_plate
from app.ai.vision.preprocess import find_plates, load_image, prepare, to_gray
from app.ai.vision.recognizers import read_mock
from app.ai.vision.synthetic import draw_plate, random_plate, render_scene, save_scene
from app.services.plate_recognition import load_cnn, save_cnn
from app.services.plate_training import PLATES_DIR, samples, test_files


@pytest.mark.parametrize(
    ("text", "plate", "fixes"),
    [
        ("AA-123-BB", "AA-123-BB", 0),
        ("aa 123 bb", "AA-123-BB", 0),
        ("GE AA123BB", "AA-123-BB", 0),
        ("GEAA-123-BB", "AA-123-BB", 0),
        ("A4-1O3-BB", "AA-103-BB", 2),  # what OCRs confuse, fixed by position
        ("| TR-0S7-KL |", "TR-057-KL", 1),
    ],
)
def test_normalize_plate(text, plate, fixes):
    assert normalize_plate(text) == (plate, fixes)


@pytest.mark.parametrize("text", ["", "AB-12-CD", "HELLO", "12-345-67"])
def test_not_a_plate(text):
    assert normalize_plate(text) is None


def test_synthetic_plates():
    rng = Random(0)
    plates = {random_plate(rng) for _ in range(50)}
    assert all(PLATE.match(p) for p in plates) and len(plates) == 50
    assert draw_plate("AA-123-BB").size == (1040, 224)


def test_a_saved_scene_keeps_its_plate_for_the_mock(tmp_path):
    scene = render_scene("XY-321-ZQ", Random(1))
    path = tmp_path / "plate.jpg"
    save_scene(scene, path)
    image = load_image(path.read_bytes())
    assert read_mock(image, None).plate == "XY-321-ZQ"
    assert read_mock(load_image(_jpeg(draw_plate("AA-111-AA"))), "BB-222-BB").plate == "BB-222-BB"


def _jpeg(image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_load_image_refuses_other_files():
    with pytest.raises(ValueError):
        load_image(b"not an image")


def test_the_blue_band_is_not_ink():
    gray = to_gray(draw_plate("AA-123-BB"))
    assert gray[100, 60] == 1.0  # inside the band
    assert gray[112, 600] < 0.5 or gray.min() < 0.2  # the black characters stay dark


def test_big_phone_photos_are_made_smaller():
    from PIL import Image

    prepared = prepare(Image.new("RGB", (4000, 3000), "gray"))
    assert prepared.gray.shape == (768, 1024) and prepared.scale == pytest.approx(4000 / 1024)


def test_the_plate_is_found_and_cut_into_seven_characters():
    found = sum(rendered((random_plate(Random(i)), i))[1] is not None for i in range(20))
    assert found >= 14  # most synthetic photos; the rest are left to EasyOCR or the mock
    scene = render_scene("AB-123-CD", Random(3))
    box = find_plates(prepare(scene).gray)[0]
    assert box.width > 3 * box.height


def test_the_dataset_has_200_plates():
    files = test_files()
    assert len(files) == 200 and files[0].parent == PLATES_DIR
    assert all(PLATE.match(f.stem.split("_", 1)[1]) for f in files)


def test_cnn_shapes_and_format():
    model = CharCNN()
    assert model(torch.zeros(5, 1, 32, 32)).shape == (5, len(CLASSES))
    assert 10_000 < weight_count(model) < 100_000
    plate, confidence = read_plate(model, [np.zeros((32, 32), np.float32)] * 7)
    assert PLATE.match(plate) and 0 < confidence <= 1  # letters and digits by position


def test_cnn_learns_characters_and_round_trips(tmp_path):
    chars, labels, cut, total = samples(rendered((random_plate(Random(i)), i)) for i in range(40))
    assert cut >= 25 and len(chars) == 7 * cut
    model, log = train(chars, labels, epochs=25)
    assert log.train_accuracy > 0.5
    save_cnn(tmp_path, model, {"weights": weight_count(model)})
    loaded, metadata = load_cnn(tmp_path)
    assert metadata["weights"] == weight_count(model)
    sample = characters(render_scene("AB-123-CD", Random(3)))
    if sample:
        assert read_plate(loaded, sample) == read_plate(model, sample)


def test_load_cnn_without_files(tmp_path):
    assert load_cnn(tmp_path) is None
    (tmp_path / "plate_cnn.pt").write_bytes(b"broken")
    assert load_cnn(tmp_path) is None
