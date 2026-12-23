"""An LSTM that forecasts the next 6 hours of a zone's occupancy from the previous 48 hours.

Every hour of the past is one step: its occupancy and its calendar (time of day and weekday as
points on a circle, the holiday flag, lectures starting and ending). The LSTM reads the 48 steps
one after the other and keeps a memory (its hidden state) of what matters. Its last hidden state,
the calendar of the 6 hours ahead (known in advance) and the zone go through a small dense layer
to 6 outputs between 0 and 1: the occupancy of each hour ahead.

Small on purpose: one LSTM layer of 32 units, about 10 000 weights, trained on the CPU in less
than a minute.

AI area: Neural Networks
"""

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
import torch
from torch import nn

from app.ai.ml.features import Calendar

LOOKBACK = 48
HORIZON = 6
#: Numbers per hour in ``calendar_matrix``.
CALENDAR_SIZE = 7


@dataclass(frozen=True)
class LstmConfig:
    zones: tuple[str, ...]
    #: Lecture counts are divided by this, so that they are about 0 to 1.
    lecture_scale: float
    hidden: int = 32
    lookback: int = LOOKBACK
    horizon: int = HORIZON

    def to_json(self) -> dict:
        return asdict(self) | {"zones": list(self.zones)}

    @classmethod
    def from_json(cls, data: dict) -> "LstmConfig":
        return cls(**(data | {"zones": tuple(data["zones"])}))


def calendar_matrix(calendars: Sequence[Calendar], lecture_scale: float) -> np.ndarray:
    rows = []
    for c in calendars:
        hour, day = 2 * math.pi * c.hour / 24, 2 * math.pi * c.weekday / 7
        rows.append(
            [
                math.sin(hour),
                math.cos(hour),
                math.sin(day),
                math.cos(day),
                float(c.holiday),
                c.lectures_starting / lecture_scale,
                c.lectures_ending / lecture_scale,
            ]
        )
    return np.asarray(rows, dtype=np.float32).reshape(-1, CALENDAR_SIZE)


class OccupancyLSTM(nn.Module):
    def __init__(self, config: LstmConfig) -> None:
        super().__init__()
        self.config = config
        self.lstm = nn.LSTM(1 + CALENDAR_SIZE, config.hidden, batch_first=True)
        ahead = config.horizon * CALENDAR_SIZE + len(config.zones)
        self.head = nn.Sequential(
            nn.Linear(config.hidden + ahead, 64), nn.ReLU(), nn.Linear(64, config.horizon)
        )

    def forward(self, past: torch.Tensor, ahead: torch.Tensor, zone: torch.Tensor) -> torch.Tensor:
        """past: (batch, lookback, 1 + calendar), ahead: (batch, horizon, calendar),
        zone: (batch, zones) one-hot."""
        _, (hidden, _) = self.lstm(past)
        joined = torch.cat([hidden[-1], ahead.flatten(1), zone], dim=1)
        return torch.sigmoid(self.head(joined))


@dataclass
class Windows:
    """Inputs and targets of many forecasts, as tensors."""

    past: torch.Tensor
    ahead: torch.Tensor
    zone: torch.Tensor
    target: torch.Tensor
    #: (zone, index of the first hour ahead) of every window.
    origins: list[tuple[str, int]]

    def __len__(self) -> int:
        return len(self.origins)

    def take(self, index) -> "Windows":
        return Windows(
            self.past[index],
            self.ahead[index],
            self.zone[index],
            self.target[index],
            [self.origins[i] for i in torch.as_tensor(index).tolist()],
        )


def windows(
    config: LstmConfig,
    occupancy: dict[str, np.ndarray],
    calendar: np.ndarray,
    starts: Sequence[int],
) -> Windows:
    """A forecast for every zone and every index in ``starts`` (the first hour ahead), which
    needs ``lookback`` hours before it. Hours ahead that are unknown are taken as 0."""
    lookback, horizon = config.lookback, config.horizon
    past, ahead, zone, target, origins = [], [], [], [], []
    for z, code in enumerate(config.zones):
        series = occupancy[code].astype(np.float32)
        one_hot = np.eye(len(config.zones), dtype=np.float32)[z]
        for t in starts:
            if t < lookback or t + horizon > len(calendar):
                continue
            past.append(np.column_stack([series[t - lookback : t], calendar[t - lookback : t]]))
            ahead.append(calendar[t : t + horizon])
            zone.append(one_hot)
            later = series[t : t + horizon]
            target.append(np.pad(later, (0, horizon - len(later))))
            origins.append((code, t))
    count = len(origins)
    return Windows(
        _tensor(past, (count, lookback, 1 + CALENDAR_SIZE)),
        _tensor(ahead, (count, horizon, CALENDAR_SIZE)),
        _tensor(zone, (count, len(config.zones))),
        _tensor(target, (count, horizon)),
        origins,
    )


def _tensor(rows: list, shape: tuple[int, ...]) -> torch.Tensor:
    return torch.from_numpy(np.asarray(rows, dtype=np.float32).reshape(shape))


@dataclass(frozen=True)
class TrainingLog:
    epochs: int
    best_epoch: int
    train_loss: list[float]
    validation_loss: list[float]


def train(
    config: LstmConfig,
    data: Windows,
    *,
    epochs: int = 40,
    batch: int = 128,
    validation_share: float = 0.15,
    patience: int = 6,
    seed: int = 0,
) -> tuple[OccupancyLSTM, TrainingLog]:
    """Adam on the mean squared error. The last windows in time check the model after every
    epoch; training stops when they have not improved for ``patience`` epochs, and the best
    weights are kept."""
    torch.manual_seed(seed)
    order = sorted(range(len(data)), key=lambda i: data.origins[i][1])
    cut = int(len(order) * (1 - validation_share))
    learn, check = data.take(order[:cut]), data.take(order[cut:])
    model = OccupancyLSTM(config)
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-3)
    loss_of = nn.MSELoss()
    best, best_state, best_epoch, waited = math.inf, None, 0, 0
    train_losses, check_losses = [], []
    generator = torch.Generator().manual_seed(seed)
    for epoch in range(1, epochs + 1):
        model.train()
        total = 0.0
        for index in torch.randperm(len(learn), generator=generator).split(batch):
            part = learn.take(index)
            optimizer.zero_grad()
            loss = loss_of(model(part.past, part.ahead, part.zone), part.target)
            loss.backward()
            optimizer.step()
            total += loss.item() * len(index)
        train_losses.append(total / max(len(learn), 1))
        check_loss = mse(model, check) if len(check) else train_losses[-1]
        check_losses.append(check_loss)
        if check_loss < best - 1e-6:
            best, best_epoch, waited = check_loss, epoch, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            waited += 1
            if waited >= patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    return model, TrainingLog(len(train_losses), best_epoch, train_losses, check_losses)


def predict(model: OccupancyLSTM, data: Windows) -> np.ndarray:
    """(windows, horizon) occupancies."""
    model.eval()
    with torch.no_grad():
        return model(data.past, data.ahead, data.zone).numpy()


def mse(model: OccupancyLSTM, data: Windows) -> float:
    return float(np.mean((predict(model, data) - data.target.numpy()) ** 2))


def weight_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
