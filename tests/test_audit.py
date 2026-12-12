"""Audit tests: finding codes, severities, verdicts, evidence."""

import pytest

from cronscope.audit import audit_expression, verdict_of
from cronscope.parser import ParseError


def codes(a):
    return {f.code for f in a.findings}


# --- verdicts ------------------------------------------------------------

def test_healthy_clean_yearly(fixed_now):
    a = audit_expression("0 12 15 6 *", tz_name="UTC", now=fixed_now)
    assert a.verdict == "HEALTHY"
    assert a.ok


def test_broken_parse_error(fixed_now):
    a = audit_expression("0 25 * * *", tz_name="UTC", now=fixed_now)
    assert a.verdict == "BROKEN"
    assert not a.ok
    assert a.error.code == "P03"
    assert codes(a) == {"P03"}


def test_broken_never_fires(fixed_now):
    a = audit_expression("0 0 31 2 *", tz_name="UTC", now=fixed_now)
    assert a.verdict == "BROKEN"
    assert "S09" in codes(a)
    sev = next(f for f in a.findings if f.code == "S09").severity
    assert sev == "high"


def test_verdict_mapping_includes_risky():
    from cronscope.audit import Finding
    f = Finding("S99", "high", "t", "d", "e", "f")
    assert verdict_of([f], ok=True) == "RISKY"
    w = Finding("S98", "warn", "t", "d", "e", "f")
    assert verdict_of([w], ok=True) == "CAUTION"
    i = Finding("S97", "info", "t", "d", "e", "f")
    assert verdict_of([i], ok=True) == "HEALTHY"


# --- S01 / S02 -----------------------------------------------------------

def test_s01_seconds_portability(fixed_now):
    a = audit_expression("30 0 12 ? * MON", tz_name="UTC", now=fixed_now)
    assert "S01" in codes(a)


def test_s02_posix_or_semantics(fixed_now):
    a = audit_expression("0 9 13 * 5", tz_name="UTC", now=fixed_now)
    assert "S02" in codes(a)
    f = next(f for f in a.findings if f.code == "S02")
    assert "OR" in f.title or "OR" in f.detail


def test_s02_quartz_cases_moved_to_s13(fixed_now):
    # Quartz strictness is S13 now; S02 is the POSIX OR quirk only
    a = audit_expression("0 0 12 15 * MON", tz_name="UTC", now=fixed_now)
    assert "S13" in codes(a) and "S02" not in codes(a)


def test_s13_quartz_star_next_to_value(fixed_now):
    a = audit_expression("0 0 12 15 * *", tz_name="UTC", now=fixed_now)
    assert "S13" in codes(a)
    f = next(f for f in a.findings if f.code == "S13")
    assert f.severity == "info"


def test_s02_quartz_both_placeholder(fixed_now):
    a = audit_expression("0 0 12 ? * ?", tz_name="UTC", now=fixed_now)
    assert "S13" in codes(a) and "S02" not in codes(a)


def test_s13_no_flag_for_standard_quartz(fixed_now):
    a = audit_expression("0 0 12 * * ?", tz_name="UTC", now=fixed_now)
    assert "S13" not in codes(a)
    assert "S02" not in codes(a)


# --- S03 / S04 DST -------------------------------------------------------

def test_s03_s04_berlin_nightly(fixed_now):
    a = audit_expression("30 2 * * *", tz_name="Europe/Berlin",
                         now=fixed_now)
    assert {"S03", "S04"} <= codes(a)
    gap = next(f for f in a.findings if f.code == "S03")
    assert "2026-03-29" in gap.evidence and "02:30" in gap.evidence
    fold = next(f for f in a.findings if f.code == "S04")
    assert "2026-10-25" in fold.evidence


def test_no_dst_findings_in_calcutta(fixed_now):
    a = audit_expression("30 2 * * *", tz_name="Asia/Calcutta",
                         now=fixed_now)
    assert "S03" not in codes(a)
    assert "S04" not in codes(a)


def test_dst_not_flagged_for_noon(fixed_now):
    # 12:00 is never inside the 02:00-03:00 transition window
    a = audit_expression("0 12 * * *", tz_name="Europe/Berlin",
                         now=fixed_now)
    assert "S03" not in codes(a)
    assert "S04" not in codes(a)


# --- S05 frequency --------------------------------------------------------

def test_s05_warn_every_minute(fixed_now):
    a = audit_expression("* * * * *", tz_name="UTC", now=fixed_now)
    assert "S05" in codes(a)
    f = next(f for f in a.findings if f.code == "S05")
    assert f.severity == "warn"


def test_s05_info_every_five_minutes(fixed_now):
    a = audit_expression("*/5 * * * *", tz_name="UTC", now=fixed_now)
    assert "S05" in codes(a)
    f = next(f for f in a.findings if f.code == "S05")
    assert f.severity == "info"


def test_no_s05_for_daily(fixed_now):
    a = audit_expression("0 9 * * *", tz_name="UTC", now=fixed_now)
    assert "S05" not in codes(a)


# --- S06 timezone ----------------------------------------------------------

def test_s06_missing_timezone(fixed_now):
    a = audit_expression("0 9 * * *", tz_name=None, now=fixed_now)
    assert "S06" in codes(a)
    assert a.tz_name == "UTC"


def test_no_s06_when_timezone_given(fixed_now):
    a = audit_expression("0 9 * * *", tz_name="Asia/Calcutta", now=fixed_now)
    assert "S06" not in codes(a)


def test_unknown_timezone_raises_value_error(fixed_now):
    with pytest.raises(ValueError):
        audit_expression("0 9 * * *", tz_name="Mars/Olympus", now=fixed_now)


# --- S07 numeric dow --------------------------------------------------------

def test_s07_numeric_dow(fixed_now):
    a = audit_expression("0 9 * * 1-5", tz_name="UTC", now=fixed_now)
    assert "S07" in codes(a)


def test_no_s07_for_named_dow(fixed_now):
    a = audit_expression("0 9 * * MON-FRI", tz_name="UTC", now=fixed_now)
    assert "S07" not in codes(a)


# --- S08 / S12 ---------------------------------------------------------------

def test_s08_short_month_dom(fixed_now):
    a = audit_expression("0 9 31 * *", tz_name="UTC", now=fixed_now)
    assert "S08" in codes(a)
    f = next(f for f in a.findings if f.code == "S08")
    assert "February" in f.evidence


def test_s08_dom_29_not_flagged_leap_aware(fixed_now):
    # 29 February exists in leap years (2028), so S08 must NOT list it;
    # the four-year cadence is S12's job
    a = audit_expression("0 9 29 2 *", tz_name="UTC", now=fixed_now)
    assert "S12" in codes(a)
    assert "S08" not in codes(a)


def test_s08_dom_30_flags_feb_only(fixed_now):
    a = audit_expression("0 9 30 * *", tz_name="UTC", now=fixed_now)
    assert "S08" in codes(a)
    f = next(f for f in a.findings if f.code == "S08")
    assert f.evidence.count("February") == 1 and "March" not in f.evidence


def test_no_s08_for_dom_15(fixed_now):
    a = audit_expression("0 9 15 * *", tz_name="UTC", now=fixed_now)
    assert "S08" not in codes(a)


def test_s12_leap_only(fixed_now):
    a = audit_expression("0 3 29 2 *", tz_name="UTC", now=fixed_now)
    assert "S12" in codes(a)


def test_s12_without_s09_near_leap_day():
    now = __import__("datetime").datetime(2027, 12, 1, tzinfo=__import__(
        "datetime").timezone.utc)
    a = audit_expression("0 3 29 2 *", tz_name="UTC", now=now)
    # 2028-02-29 is inside the 366-day horizon
    assert "S12" in codes(a)
    assert "S09" not in codes(a)


# --- structure ----------------------------------------------------------------

def test_next_fires_shape(fixed_now):
    a = audit_expression("*/10 * * * *", tz_name="UTC", now=fixed_now, n_next=3)
    assert len(a.next_fires) == 3
    for fire in a.next_fires:
        assert {"instant", "local", "tz", "fold_duplicate"} <= set(fire)


def test_description_present(fixed_now):
    a = audit_expression("0 9 * * MON", tz_name="UTC", now=fixed_now)
    assert "Monday" in a.schedule_description
    assert a.dialect == "posix"


def test_dialect_detection_recorded(fixed_now):
    a = audit_expression("0 0 12 ? * MON", tz_name="UTC", now=fixed_now)
    assert a.dialect == "quartz"


def test_horizon_window_is_consistent(fixed_now):
    # 2027-01-16 is exactly horizon_days (366) after 2026-01-15 -> just
    # outside the window: S09 BROKEN with NO contradictory next fire
    a = audit_expression("0 0 0 16 1 ? 2027", tz_name="UTC", now=fixed_now)
    assert a.verdict == "BROKEN"
    assert "S09" in codes(a)
    assert a.next_fires == []


def test_parse_error_assessment_has_no_next_fires(fixed_now):
    a = audit_expression("61 * * * *", tz_name="UTC", now=fixed_now)
    assert a.next_fires == []
    assert a.expr is None
