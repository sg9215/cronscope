"""Simulation tests: DST-exact next fires, wall classification, volumes."""

import datetime as _dt

from cronscope.audit import resolve_tz
from cronscope.parser import parse
from cronscope.simulate import classify_local, next_runs, per_day_counts

UTC = _dt.timezone.utc


def test_next_runs_minute_alignment(fixed_now):
    tz, _ = resolve_tz("Asia/Calcutta")
    runs = next_runs(parse("*/15 * * * *"), tz, now=fixed_now, n=3)
    assert [r.local.replace(tzinfo=None) for r in runs] == [
        _dt.datetime(2026, 1, 15, 15, 45),
        _dt.datetime(2026, 1, 15, 16, 0),
        _dt.datetime(2026, 1, 15, 16, 15),
    ]
    assert all(r.instant.second == 0 for r in runs)


def test_next_runs_exact_time(fixed_now):
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("0 12 15 6 *"), tz, now=fixed_now, n=1,
                     horizon_days=366)
    assert runs[0].instant == _dt.datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


def test_next_runs_quartz_third_friday(fixed_now):
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("0 0 12 ? * 6#3"), tz, now=fixed_now, n=1)
    assert runs[0].instant == _dt.datetime(2026, 1, 16, 12, 0, tzinfo=UTC)


def test_next_runs_dom_31_skips_short_months(fixed_now):
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("0 9 31 * *"), tz, now=fixed_now, n=2,
                     horizon_days=366)
    assert [r.local.replace(tzinfo=None) for r in runs] == [
        _dt.datetime(2026, 1, 31, 9, 0),
        _dt.datetime(2026, 3, 31, 9, 0),   # February skipped silently
    ]


def test_next_runs_respects_year_field(fixed_now):
    tz, _ = resolve_tz("UTC")
    expr = parse("0 0 0 1 1 ? 2031")
    runs = next_runs(expr, tz, now=fixed_now, n=1, horizon_days=366)
    # 2031 is outside the 366-day horizon -> nothing found
    assert runs == []


def test_next_runs_never_fires_empty(fixed_now):
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("0 0 31 2 *"), tz, now=fixed_now, n=3,
                     horizon_days=366)
    assert runs == []


def test_next_runs_caps_n(fixed_now):
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("* * * * *"), tz, now=fixed_now, n=10_000,
                     horizon_days=2)
    assert len(runs) <= 1000


def test_next_runs_naive_now_treated_as_utc(fixed_now):
    naive = _dt.datetime(2026, 1, 15, 10, 7, 30)
    tz, _ = resolve_tz("UTC")
    runs = next_runs(parse("*/15 * * * *"), tz, now=naive, n=1)
    assert runs[0].instant == _dt.datetime(2026, 1, 15, 10, 15, tzinfo=UTC)


def test_next_runs_fold_emits_double_fire():
    # On Berlin's fall-back day 02:30 really occurs twice
    tz, _ = resolve_tz("Europe/Berlin")
    now = _dt.datetime(2026, 10, 25, 0, 0, tzinfo=UTC)
    runs = next_runs(parse("30 2 * * *"), tz, now=now, n=5)
    same_wall = [r for r in runs if r.local.replace(tzinfo=None)
                 == _dt.datetime(2026, 10, 25, 2, 30)]
    assert len(same_wall) == 2
    assert same_wall[1].fold_duplicate
    # and they are one hour apart in UTC
    delta = same_wall[1].instant - same_wall[0].instant
    assert delta == _dt.timedelta(hours=1)


# --- DST classification -------------------------------------------------

def test_classify_normal():
    tz, _ = resolve_tz("Europe/Berlin")
    assert classify_local(_dt.datetime(2026, 1, 15, 2, 30), tz) == "normal"


def test_classify_gap_spring_forward():
    tz, _ = resolve_tz("Europe/Berlin")
    assert classify_local(_dt.datetime(2026, 3, 29, 2, 30), tz) == "gap"


def test_classify_fold_fall_back():
    tz, _ = resolve_tz("Europe/Berlin")
    assert classify_local(_dt.datetime(2026, 10, 25, 2, 30), tz) == "fold"


def test_calcutta_has_no_dst():
    tz, _ = resolve_tz("Asia/Calcutta")
    for month, day in ((3, 29), (10, 25), (6, 15)):
        assert classify_local(_dt.datetime(2026, month, day, 2, 30), tz) == "normal"


# --- per-day volume ------------------------------------------------------

def test_per_day_counts_every_minute(fixed_now):
    tz, _ = resolve_tz("UTC")
    counts = per_day_counts(parse("* * * * *"), tz, now=fixed_now,
                            horizon_days=10)
    assert len(counts) == 10
    assert max(counts) == 1440


def test_per_day_counts_every_5_min(fixed_now):
    tz, _ = resolve_tz("UTC")
    counts = per_day_counts(parse("*/5 * * * *"), tz, now=fixed_now,
                            horizon_days=10)
    assert max(counts) == 288


def test_per_day_counts_dow_restricted(fixed_now):
    tz, _ = resolve_tz("UTC")
    counts = per_day_counts(parse("0 9 * * SAT,SUN"), tz, now=fixed_now,
                            horizon_days=14)
    assert max(counts) == 1
    # weekend days only: 4 in a 14-day window starting Thu 2026-01-15
    assert sum(counts) == 4


def test_per_day_counts_month_field_respected(fixed_now):
    tz, _ = resolve_tz("UTC")
    counts = per_day_counts(parse("0 9 31 * *"), tz, now=fixed_now,
                            horizon_days=366)
    # only the months with a 31st, one fire each
    assert max(counts) == 1
    assert sum(counts) == 7  # Jan, Mar, May, Jul, Aug, Oct, Dec of 2026


def test_per_day_counts_unreachable(fixed_now):
    tz, _ = resolve_tz("UTC")
    counts = per_day_counts(parse("0 0 31 2 *"), tz, now=fixed_now,
                            horizon_days=366)
    assert sum(counts) == 0


def test_next_runs_fold_with_seconds_field():
    tz, _ = resolve_tz("Europe/Berlin")
    now = _dt.datetime(2026, 10, 25, 0, 0, tzinfo=UTC)
    runs = next_runs(parse("0,30 30 2 25 10 ?"), tz, now=now, n=10)
    wall = [r for r in runs if r.local.replace(tzinfo=None).hour == 2
            and r.local.replace(tzinfo=None).minute == 30
            and r.local.replace(tzinfo=None).day == 25]
    assert len(wall) == 4            # :00 and :30, each occurring twice
    assert sum(r.fold_duplicate for r in wall) == 2
