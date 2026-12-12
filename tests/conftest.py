import datetime as _dt

import pytest

UTC = _dt.timezone.utc
FIXED_NOW = _dt.datetime(2026, 1, 15, 10, 7, 30, tzinfo=UTC)


@pytest.fixture
def fixed_now():
    return FIXED_NOW
