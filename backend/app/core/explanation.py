"""Bilingual explanation attached to every AI decision."""

from pydantic import BaseModel, Field


class Explanation(BaseModel):
    """Short human-readable reason for a decision, in Georgian and English."""

    ka: str = Field(..., min_length=1, description="Georgian explanation")
    en: str = Field(..., min_length=1, description="English explanation")
