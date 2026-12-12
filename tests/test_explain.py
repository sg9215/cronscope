"""explain() output tests."""

from cronscope.explain import explain, _ordinal
from cronscope.parser import parse


def test_every_minute_every_hour():
    assert explain(parse("* * * * *")) == (
        "At every minute, on every day of the month, in every month, "
        "on every day of the week. POSIX/Vixie dialect.")


def test_daily_nine():
    text = explain(parse("30 9 * * *"))
    assert text.startswith("At minute 30 past hour 9,")
    assert "POSIX/Vixie dialect." in text


def test_weekday_names_rendered():
    text = explain(parse("0 9 * * MON-FRI"))
    assert "Monday" in text and "Friday" in text


def test_quartz_third_friday():
    text = explain(parse("0 0 12 ? * 6#3"))
    assert "the 3rd Friday of the month" in text
    assert "Quartz dialect." in text


def test_quartz_last_day():
    text = explain(parse("0 0 12 L * ?"))
    assert "last day of the month" in text


def test_month_names():
    text = explain(parse("0 0 1 JAN,MAR *"))
    assert "January" in text and "March" in text


def test_year_field():
    text = explain(parse("0 0 0 1 1 ? 2030"))
    assert "2030" in text


def test_step_annotation():
    text = explain(parse("0/15 * * * *"))
    assert "(every 15th from 0)" in text


def test_ordinal_helper():
    assert _ordinal(1) == "1st"
    assert _ordinal(2) == "2nd"
    assert _ordinal(3) == "3rd"
    assert _ordinal(4) == "4th"
    assert _ordinal(21) == "21st"
