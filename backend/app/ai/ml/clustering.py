"""K-means clustering of drivers by their habits.

Every driver becomes a point: when they arrive, how long they stay, how many days a week they
come, how often they do not show up, how often they park on VIP spots, and how punctual they are.
The features are standardized (mean 0, standard deviation 1), so that hours and shares count
alike. K-means then puts every point into the cluster with the nearest center and moves every
center to the mean of its points, until nothing changes.

The number of clusters k is chosen with the silhouette score (how much closer a point is to its
own cluster than to the next one, from -1 to 1); the inertia of every k is kept for the elbow
plot. Each cluster gets a name from its center, in Georgian and English.

AI area: Machine Learning
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import mean

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

FEATURES = (
    "arrival_hour",
    "stay_hours",
    "days_per_week",
    "no_show_rate",
    "vip_share",
    "minutes_late",
)
#: Fewer bookings say too little about a driver.
MIN_BOOKINGS = 3
K_RANGE = range(2, 9)


@dataclass(frozen=True)
class DriverBooking:
    """One booking of a driver, as far as it is known."""

    user_id: int
    start: datetime
    #: None for no-shows and cancellations.
    checked_in_at: datetime | None
    checked_out_at: datetime | None
    was_no_show: bool
    on_vip_spot: bool
    #: Check-in minus the booked start; negative = early.
    arrival_delta_minutes: int | None


@dataclass(frozen=True)
class Habits:
    user_id: int
    arrival_hour: float
    stay_hours: float
    days_per_week: float
    no_show_rate: float
    vip_share: float
    minutes_late: float

    def vector(self) -> list[float]:
        return [getattr(self, name) for name in FEATURES]


def habits(bookings: Sequence[DriverBooking], weeks: float) -> list[Habits]:
    """One point per driver with enough bookings and at least one arrival."""
    by_user: dict[int, list[DriverBooking]] = {}
    for booking in bookings:
        by_user.setdefault(booking.user_id, []).append(booking)
    found = []
    for user_id, own in sorted(by_user.items()):
        arrived = [b for b in own if b.checked_in_at is not None]
        if len(own) < MIN_BOOKINGS or not arrived:
            continue
        stays = [
            (b.checked_out_at - b.checked_in_at).total_seconds() / 3600
            for b in arrived
            if b.checked_out_at is not None
        ]
        deltas = [b.arrival_delta_minutes for b in arrived if b.arrival_delta_minutes is not None]
        days = {b.checked_in_at.date() for b in arrived}
        found.append(
            Habits(
                user_id=user_id,
                arrival_hour=mean(
                    b.checked_in_at.hour + b.checked_in_at.minute / 60 for b in arrived
                ),
                stay_hours=mean(stays) if stays else 0.0,
                days_per_week=len(days) / max(weeks, 1 / 7),
                no_show_rate=sum(b.was_no_show for b in own) / len(own),
                vip_share=sum(b.on_vip_spot for b in arrived) / len(arrived),
                minutes_late=mean(deltas) if deltas else 0.0,
            )
        )
    return found


@dataclass(frozen=True)
class KChoice:
    k: int
    inertia: float
    silhouette: float


def choose_k(x: np.ndarray, ks: range = K_RANGE) -> tuple[int, list[KChoice]]:
    """The k with the best silhouette score, and the scores of all of them."""
    choices = []
    for k in ks:
        if k >= len(x):
            break
        model = KMeans(n_clusters=k, n_init=10, random_state=0).fit(x)
        choices.append(KChoice(k, float(model.inertia_), float(silhouette_score(x, model.labels_))))
    if not choices:
        raise ValueError("too few drivers to cluster")
    best = max(choices, key=lambda c: c.silhouette)
    return best.k, choices


@dataclass(frozen=True)
class Text:
    ka: str
    en: str


@dataclass(frozen=True)
class ClusterInfo:
    index: int
    key: str
    name: Text
    description: Text
    size: int
    #: The center in the original units, by feature.
    center: dict[str, float]


@dataclass
class DriverClusters:
    scaler: StandardScaler
    model: KMeans
    clusters: list[ClusterInfo]
    choices: list[KChoice]

    def assign(self, points: Sequence[Habits]) -> list[int]:
        if not points:
            return []
        x = self.scaler.transform(np.array([p.vector() for p in points]))
        return [int(label) for label in self.model.predict(x)]


def fit(points: Sequence[Habits], k: int | None = None) -> DriverClusters:
    raw = np.array([p.vector() for p in points])
    scaler = StandardScaler().fit(raw)
    x = scaler.transform(raw)
    best, choices = choose_k(x)
    model = KMeans(n_clusters=k or best, n_init=10, random_state=0).fit(x)
    centers = scaler.inverse_transform(model.cluster_centers_)
    sizes = np.bincount(model.labels_, minlength=model.n_clusters)
    keys = name_clusters(
        [dict(zip(FEATURES, c, strict=True)) for c in model.cluster_centers_],
        [dict(zip(FEATURES, c, strict=True)) for c in centers],
    )
    clusters = [
        ClusterInfo(
            index=i,
            key=keys[i],
            name=text_of(keys[i]),
            description=describe(dict(zip(FEATURES, centers[i], strict=True))),
            size=int(sizes[i]),
            center={f: float(v) for f, v in zip(FEATURES, centers[i], strict=True)},
        )
        for i in range(model.n_clusters)
    ]
    return DriverClusters(scaler, model, clusters, choices)


# --- names ---

NAMES = {
    "morning_regulars": Text("დილის მუდმივი მძღოლები", "Morning regulars"),
    "afternoon_regulars": Text("შუადღის მუდმივი მძღოლები", "Afternoon regulars"),
    "occasional": Text("იშვიათი მძღოლები", "Occasional"),
    "afternoon": Text("შუადღის მძღოლები", "Afternoon drivers"),
    "later_arrivals": Text("გვიან მოსულები", "Later arrivals"),
    "early_birds": Text("ადრე მოსულები", "Early birds"),
    "long_stays": Text("დიდხანს მდგომები", "Long stays"),
    "short_stays": Text("მოკლე ვიზიტები", "Short visits"),
    "no_shows": Text("ხშირად არ მოდიან", "Frequent no-shows"),
    "reliable": Text("საიმედო მძღოლები", "Reliable drivers"),
    "vip_regulars": Text("VIP მძღოლები", "VIP drivers"),
    "latecomers": Text("დამგვიანებლები", "Latecomers"),
    "punctual": Text("პუნქტუალური მძღოლები", "Punctual drivers"),
}
#: The name of a cluster whose center lies far above (+1) or below (-1) the average driver.
TRAITS = {
    ("days_per_week", 1): "regulars",
    ("days_per_week", -1): "occasional",
    ("arrival_hour", 1): "afternoon",
    ("arrival_hour", -1): "early_birds",
    ("stay_hours", 1): "long_stays",
    ("stay_hours", -1): "short_stays",
    ("no_show_rate", 1): "no_shows",
    ("no_show_rate", -1): "reliable",
    ("vip_share", 1): "vip_regulars",
    ("minutes_late", 1): "latecomers",
    ("minutes_late", -1): "punctual",
}


def _traits(standardized: dict[str, float], raw: dict[str, float]) -> list[tuple[float, str]]:
    """(how telling, name) of every trait of a center, in standard deviations from the mean."""
    found = []
    for feature, z in standardized.items():
        trait = TRAITS.get((feature, 1 if z > 0 else -1))
        if trait == "regulars":
            trait = "morning_regulars" if raw["arrival_hour"] < 12 else "afternoon_regulars"
        if trait == "afternoon" and raw["arrival_hour"] < 12:
            trait = "later_arrivals"
        if trait is not None:
            found.append((abs(z), trait))
    return sorted(found, reverse=True)


def name_clusters(
    standardized: Sequence[dict[str, float]], raw: Sequence[dict[str, float]]
) -> list[str]:
    """A different name for every cluster, from its most telling trait. Clusters that stand out
    most choose first; one without a free trait gets a number."""
    traits = [_traits(s, r) for s, r in zip(standardized, raw, strict=True)]
    order = sorted(range(len(traits)), key=lambda i: -max((t[0] for t in traits[i]), default=0))
    keys: dict[int, str] = {}
    for i in order:
        free = [name for _, name in traits[i] if name not in keys.values()]
        keys[i] = free[0] if free else f"group_{i + 1}"
    return [keys[i] for i in range(len(traits))]


def text_of(key: str) -> Text:
    if key in NAMES:
        return NAMES[key]
    number = key.removeprefix("group_")
    return Text(f"ჯგუფი {number}", f"Group {number}")


def _clock(hours: float) -> str:
    whole = int(hours)
    return f"{whole:02d}:{round((hours - whole) * 60) % 60:02d}"


def describe(center: dict[str, float]) -> Text:
    # A center is a mean of standardized points: shares can come out a hair below 0.
    arrive, stay = _clock(center["arrival_hour"]), max(center["stay_hours"], 0)
    days, no_show = max(center["days_per_week"], 0), max(center["no_show_rate"], 0)
    vip, late = max(center["vip_share"], 0), center["minutes_late"]
    ka_late = f"{late:.0f} წთ-ით გვიან" if late >= 0 else f"{-late:.0f} წთ-ით ადრე"
    en_late = f"{late:.0f} min late" if late >= 0 else f"{-late:.0f} min early"
    return Text(
        ka=f"მოდიან დაახლოებით {arrive}-ზე, რჩებიან {stay:.1f} სთ, კვირაში {days:.1f} დღე; "
        f"არმოსვლა {no_show:.0%}, VIP ადგილზე {vip:.0%}, საშუალოდ {ka_late}.",
        en=f"Arrive around {arrive}, stay {stay:.1f} h, {days:.1f} days a week; "
        f"{no_show:.0%} no-shows, {vip:.0%} on VIP spots, on average {en_late}.",
    )
