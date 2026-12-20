import pytest
from pydantic import ValidationError

from app.core.explanation import Explanation


def test_requires_both_languages():
    Explanation(ka="ადგილი თავისუფალია", en="The spot is free")
    with pytest.raises(ValidationError):
        Explanation(ka="", en="x")
    with pytest.raises(ValidationError):
        Explanation(en="only english")
