"""DST-aware schedule simulation.

Simulation walks UTC instants and matches them against the LOCAL wall
clock of the requested timezone, so spring-forward gaps and fall-back
folds are modelled exactly as zoneinfo sees them.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from typing import List, Optional

from .dialect import MAX_HORIZON_DAYS, MAX_RUNS
from .parser import CronExpr, day_matches

UTC = _dt.timezone.utc


def classify_local(naive: _dt.datetime, tz) -> str:
    """Classify a naive wall-clock time in a timezone.

    Returns 'normal', 'gap' (never occurs - spring forward) or
    'fold' (occurs twice - fall back).
    """
    a0 = naive.replace(tzinfo=tz, fold=0)
    a1 = naive.replace(tzinfo=tz, fold=1)
    if a0.utcoffset() == a1.utcoffset():
        return "normal"
    rt0 = a0.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    rt1 = a1.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    exists0 = rt0 == naive
    exists1 = rt1 == naive
    if exists0 and exists1:
        return "fold"
    return "gap"


@dataclass
class Run:
    instant: _dt.datetime      # aware UTC instant
    local: _dt.datetime        # aware local wall clock
    fold_duplicate: bool       # same wall time as the previous run (fall back)


def next_runs(
    expr: CronExpr,
    tz,
    now: Optional[_dt.datetime] = None,
    n: int = 5,
    horizon_days: int = 30,
) -> List[Run]:
    """Next n fire instants of the schedule in tz, DST-exact.

    Walks calendar days, expands the matching wall-clock pairs per day,
    and classifies each against the timezone so spring-forward gaps are
    skipped and fall-back folds emit both real instants (the second one
    flagged fold_duplicate).
    """
    n = max(0, min(int(n), MAX_RUNS))
    horizon_days = max(0, min(int(horizon_days), MAX_HORIZON_DAYS))
    if n == 0:
        return []
    if now is None:
        now = _dt.datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    start = now.astimezone(UTC).replace(microsecond=0)
    local_now = start.astimezone(tz)
    local_naive = local_now.replace(tzinfo=None)
    first_day = local_now.date()

    runs: List[Run] = []
    seconds = sorted(expr.field("second").numbers) if expr.seconds_enabled \
        else (0,)
    hour_numbers = expr.field("hour").numbers
    minute_numbers = expr.field("minute").numbers

    for i in range(horizon_days):
        day = first_day + _dt.timedelta(days=i)
        if expr.year_enabled and day.year not in expr.field("year").numbers:
            continue
        if day.month not in expr.field("month").numbers:
            continue
        if not day_matches(expr, day.year, day.month, day.day):
            continue
        for h in hour_numbers:
            for m in minute_numbers:
                naive = _dt.datetime(day.year, day.month, day.day, h, m)
                if naive < local_naive:
                    continue
                cls = classify_local(naive, tz)
                if cls == "gap":
                    continue  # wall time does not exist - no fire
                for s in seconds:
                    naive_s = naive.replace(second=s)
                    if naive_s < local_naive:
                        continue
                    inst = naive_s.replace(tzinfo=tz, fold=0)
                    runs.append(Run(instant=inst.astimezone(UTC), local=inst,
                                    fold_duplicate=False))
                    if len(runs) >= n:
                        return runs
                    if cls == "fold":
                        # fall-back: the same wall clock really happens twice
                        inst2 = naive_s.replace(tzinfo=tz, fold=1)
                        runs.append(Run(instant=inst2.astimezone(UTC),
                                        local=inst2, fold_duplicate=True))
                        if len(runs) >= n:
                            return runs
    return runs


def per_day_counts(expr: CronExpr, tz, now: Optional[_dt.datetime] = None,
                   horizon_days: int = 366) -> List[int]:
    """Matching fires per calendar day across the horizon window.

    Used for frequency findings and unreachable-schedule detection.
    """
    horizon_days = max(1, min(int(horizon_days), MAX_HORIZON_DAYS))
    if now is None:
        now = _dt.datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    local_now = now.astimezone(tz)
    first_day = local_now.date()
    seconds = len(expr.field("second").numbers) if expr.seconds_enabled else 1
    minute_count = len(expr.field("minute").numbers)
    hour_count = len(expr.field("hour").numbers)
    base = minute_count * hour_count * seconds
    counts = []
    for i in range(horizon_days):
        day = first_day + _dt.timedelta(days=i)
        if not _day_in_window(expr, day):
            counts.append(0)
            continue
        if day.month not in expr.field("month").numbers:
            counts.append(0)
            continue
        if day_matches(expr, day.year, day.month, day.day):
            counts.append(base)
        else:
            counts.append(0)
    return counts


def _day_in_window(expr: CronExpr, day: _dt.date) -> bool:
    if expr.year_enabled:
        return day.year in expr.field("year").numbers
    return True


def peak_and_total(counts: List[int]) -> "tuple[int, int]":
    if not counts:
        return 0, 0
    return max(counts), sum(counts)
