"""Clusters of drivers by their habits, stored in ``users.driver_cluster``.

AI area: Machine Learning
"""

from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.ai.ml.clustering import DriverClusters, Habits, fit, habits
from app.models import User
from app.services.ml_data import load_driver_bookings

WEEK = timedelta(days=7)


def train_clusters(
    session: Session, start: datetime, until: datetime
) -> tuple[DriverClusters, list[Habits], list[int]]:
    points = habits(load_driver_bookings(session, until), (until - start) / WEEK)
    clusters = fit(points)
    return clusters, points, clusters.assign(points)


def store(session: Session, points: list[Habits], labels: list[int]) -> None:
    """Drivers without enough bookings get None."""
    session.execute(update(User).values(driver_cluster=None))
    for point, label in zip(points, labels, strict=True):
        session.execute(update(User).where(User.id == point.user_id).values(driver_cluster=label))
    session.commit()


def as_json(clusters: DriverClusters, points: list[Habits], labels: list[int]) -> dict:
    """What the API shows; user ids stay in ``clusters.joblib``, never in the metadata."""
    return {
        "k": len(clusters.clusters),
        "choices": [vars(c) for c in clusters.choices],
        "drivers": len(points),
        "clusters": [
            {
                "index": c.index,
                "key": c.key,
                "name": vars(c.name),
                "description": vars(c.description),
                "size": c.size,
                "center": c.center,
            }
            for c in clusters.clusters
        ],
    }


def bundle(clusters: DriverClusters, points: list[Habits], labels: list[int]) -> dict:
    return {
        "model": clusters,
        "points": [(vars(p), label) for p, label in zip(points, labels, strict=True)],
    }
