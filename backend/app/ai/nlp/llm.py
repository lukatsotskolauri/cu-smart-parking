"""An optional second opinion from Claude, when the rule parser is unsure.

Off by default (``nlp_llm_fallback``). Needs the ``llm`` extra (``uv sync --extra llm``) and
credentials (``ant auth login`` or ``ANTHROPIC_API_KEY``). Any failure means "no answer": the
rule parser's result stands.

AI area: NLP
"""

import datetime as dt
import logging
from typing import Literal

from pydantic import BaseModel, Field

log = logging.getLogger(__name__)


class LlmFields(BaseModel):
    """What the model may fill in. Empty fields stay to the rule parser."""

    intent: Literal["book", "price"] = "book"
    date: dt.date | None = Field(None, description="The day of the stay")
    start_time: dt.time | None = Field(None, description="Local start time, 24-hour")
    duration_minutes: int | None = Field(None, ge=15, le=24 * 60)
    zone: str | None = Field(None, description="Section code or letter as written, e.g. W1, C")
    spot_type: Literal["regular", "vip", "disabled", "staff", "ev"] | None = None


_SYSTEM = (
    "You read requests for a university parking lot in Tbilisi, written in Georgian or "
    "English, and extract the booking they ask for. Today is {today} ({weekday}). Times are "
    "local; a bare hour from 1 to 6 means the afternoon. Leave a field empty when the request "
    "does not say it; never guess a date or a duration."
)


def ask_llm(text: str, today: dt.date, model: str) -> LlmFields | None:
    try:
        import anthropic
    except ImportError:
        log.warning("nlp_llm_fallback is on, but the anthropic package is not installed")
        return None
    try:
        client = anthropic.Anthropic()
        response = client.messages.parse(
            model=model,
            max_tokens=1024,
            system=_SYSTEM.format(today=today.isoformat(), weekday=today.strftime("%A")),
            messages=[{"role": "user", "content": text}],
            output_format=LlmFields,
        )
    except anthropic.APIError as error:
        log.warning("LLM fallback failed: %s", error)
        return None
    except Exception:  # missing credentials and the like: the rules still answer
        log.exception("LLM fallback failed")
        return None
    if response.stop_reason == "refusal":
        return None
    return response.parsed_output
