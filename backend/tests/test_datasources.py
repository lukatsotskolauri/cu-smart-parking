import pytest

from app.datasources import DataSource, get_data_source
from app.datasources.factory import build_data_source


def test_default_is_mock():
    ds = get_data_source()
    assert isinstance(ds, DataSource)
    assert ds.name == "mock"
    assert ds.is_available()


def test_unknown_source_rejected():
    with pytest.raises(ValueError):
        build_data_source("does-not-exist")
