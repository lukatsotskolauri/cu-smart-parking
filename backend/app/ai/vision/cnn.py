"""A small convolutional network that classifies single plate characters (A-Z, 0-9), trained
on the synthetic plates. A plate is read character by character, letters only where the
format has letters and digits only where it has digits.

AI area: Neural Networks
"""

import random
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from app.ai.vision.plates import DIGIT_POSITIONS, DIGITS, LETTERS, format_plate
from app.ai.vision.preprocess import CHAR_SIZE

CLASSES = DIGITS + LETTERS
_LETTER_MASK = torch.tensor([c in LETTERS for c in CLASSES])


class CharCNN(nn.Module):
    """Three convolution blocks and one dense layer: 32×32 gray in, 36 classes out."""

    def __init__(self) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(),
            nn.MaxPool2d(2),  # 16
            nn.Conv2d(16, 32, 3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d(2),  # 8
            nn.Conv2d(32, 64, 3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),  # 4
        )
        self.head = nn.Sequential(
            nn.Flatten(), nn.Dropout(0.3), nn.Linear(64 * 4 * 4, len(CLASSES))
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.features(x))


def weight_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())


def _batch(chars: list[np.ndarray]) -> torch.Tensor:
    return torch.from_numpy(np.stack(chars)).float().reshape(-1, 1, CHAR_SIZE, CHAR_SIZE)


@dataclass(frozen=True)
class TrainingLog:
    epochs: int
    train_accuracy: float
    seconds: float


def train(
    chars: list[np.ndarray], labels: list[str], epochs: int = 12, batch: int = 128, seed: int = 0
) -> tuple[CharCNN, TrainingLog]:
    import time

    started = time.perf_counter()
    torch.manual_seed(seed)
    random.seed(seed)
    x = _batch(chars)
    y = torch.tensor([CLASSES.index(c) for c in labels])
    model = CharCNN()
    optimizer = torch.optim.Adam(model.parameters(), lr=2e-3)
    loss_fn = nn.CrossEntropyLoss()
    generator = torch.Generator().manual_seed(seed)
    for _ in range(epochs):
        model.train()
        order = torch.randperm(len(x), generator=generator)
        for start in range(0, len(x), batch):
            index = order[start : start + batch]
            # A pixel or two of shift: the cut is never exactly centered.
            shift = tuple(int(v) for v in torch.randint(-2, 3, (2,), generator=generator))
            inputs = torch.roll(x[index], shifts=shift, dims=(2, 3))
            optimizer.zero_grad()
            loss_fn(model(inputs), y[index]).backward()
            optimizer.step()
    accuracy = float((predict_chars(model, chars)[0] == y.numpy()).mean())
    return model, TrainingLog(epochs, accuracy, time.perf_counter() - started)


@torch.no_grad()
def predict_chars(model: CharCNN, chars: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Class indices and their probabilities, without the format."""
    model.eval()
    probabilities = torch.softmax(model(_batch(chars)), dim=1)
    best = probabilities.max(dim=1)
    return best.indices.numpy(), best.values.numpy()


@torch.no_grad()
def read_plate(model: CharCNN, chars: list[np.ndarray]) -> tuple[str, float]:
    """The 7 characters as a plate, and the geometric mean of their probabilities."""
    model.eval()
    probabilities = torch.softmax(model(_batch(chars)), dim=1)
    text, confidence = [], 1.0
    for position, row in enumerate(probabilities):
        allowed = ~_LETTER_MASK if position in DIGIT_POSITIONS else _LETTER_MASK
        row = torch.where(allowed, row, torch.zeros_like(row))
        index = int(row.argmax())
        text.append(CLASSES[index])
        confidence *= float(row[index])
    return format_plate("".join(text)), confidence ** (1 / len(chars))
