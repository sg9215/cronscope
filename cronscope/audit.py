"""Evidence-backed schedule audit: findings, severities, verdict.

Finding codes (see references/finding-codes.md):
  S01 seconds granularity (portability info)
  S02 POSIX dom+dow both restricted -> OR semantics (Vixie quirk)
  S03 DST spring-forward gap: scheduled wall time does not exist
  S04 DST fall-back fold: scheduled wall time occurs twice
  S05 high frequency
  S06 no explicit timezone (UTC assumed)
  S07 numeric day-of-week ambiguity between dialects
  S08 day-of-month missing in some months
  S09 schedule never fires in the horizon window
  S10 overlapping or duplicate jobs (multi-job files)
  S11 mixed timezones across jobs
  S12 fires only on Feb 29
  S13 strict-Quartz day-field '?' convention violated
Parse failures carry P01..P08 codes (see parser.py) and force BROKEN.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field as dc_field
from typing import List, Optional

from .dialect import MAX_HORIZON_DAYS, POSIX, QUARTZ
from .explain import explain as explain_expr
from .parser import CronExpr, ParseError, day_matches, month_length, parse
from .simulate import UTC, classify_local, next_runs, per_day_counts

_MONTH_NAMES = ("January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November",
                "December")


@dataclass
class Finding:
    code: str
    severity: str            # 'info' | 'warn' | 'high'
    title: str
    detail: str
    evidence: str
    fix: str

    def as_dict(self) -> dict:
        return {
            "code": self.code, "severity": self.severity, "title": self.title,
            "detail": self.detail, "evidence": self.evidence, "fix": self.fix,
        }


@dataclass
class Assessment:
    raw: str
    dialect: str
    tz_name: str
    ok: bool
    verdict: str = "BROKEN"
    error: Optional[ParseError] = None
    expr: Optional[CronExpr] = None
    findings: List[Finding] = dc_field(default_factory=list)
    next_fires: List[dict] = dc_field(default_factory=list)
    peak_per_day: int = 0
    total_in_horizon: int = 0
    schedule_description: str = ""
    job_name: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "name": self.job_name,
            "raw": self.raw, "dialect": self.dialect, "tz": self.tz_name,
            "ok": self.ok, "verdict": self.verdict,
            "error": {"code": self.error.code, "message": self.error.message}
            if self.error else None,
            "findings": [f.as_dict() for f in self.findings],
            "next_fires": self.next_fires,
            "peak_per_day": self.peak_per_day,
            "total_in_horizon": self.total_in_horizon,
            "description": self.schedule_description,
        }


def verdict_of(findings: List[Finding], ok: bool) -> str:
    if not ok:
        return "BROKEN"
    if any(f.code == "S09" for f in findings):
        return "BROKEN"   # a schedule that never fires is broken
    severities = {f.severity for f in findings}
    if "high" in severities:
        return "RISKY"
    if "warn" in severities:
        return "CAUTION"
    return "HEALTHY"


def resolve_tz(tz_name: Optional[str]):
    """Resolve an IANA timezone name safely (no filesystem traversal).

    Legacy tz names from the 'backward' file (e.g. Asia/Calcutta) are
    mapped to their canonical names via a built-in alias table, because
    slim tzdata installations (including GitHub runners) omit them.
    The caller's original spelling is preserved for reporting.
    """
    import zoneinfo
    from .dialect import canonical_zone_name
    if tz_name in (None, "", "UTC"):
        return _dt.timezone.utc, (tz_name or "UTC")
    if not isinstance(tz_name, str) or len(tz_name) > 64:
        raise ValueError("invalid timezone name: %r" % (tz_name,))
    if tz_name.startswith("/") or ".." in tz_name:
        raise ValueError("invalid timezone name: %r" % (tz_name,))
    try:
        tz = zoneinfo.ZoneInfo(canonical_zone_name(tz_name))
    except Exception as err:  # ZoneInfoNotFoundError is a KeyError subclass
        raise ValueError("unknown timezone: %r" % (tz_name,)) from err
    return tz, tz_name


def _transition_dates(tz, first_day: _dt.date, horizon_days: int):
    out = []
    prev = _offset_at(tz, first_day)
    for i in range(1, max(1, horizon_days)):
        d = first_day + _dt.timedelta(days=i)
        off = _offset_at(tz, d)
        if off != prev:
            out.append(d)
        prev = off
    return out


def _offset_at(tz, day: _dt.date) -> _dt.timedelta:
    naive = _dt.datetime(day.year, day.month, day.day, 12, 0)
    return naive.replace(tzinfo=tz).utcoffset()


def _gap_fold_minutes(tz, day: _dt.date):
    gaps, folds = [], []
    base = _dt.datetime(day.year, day.month, day.day)
    for minute in range(1440):
        h, m = divmod(minute, 60)
        naive = base + _dt.timedelta(hours=h, minutes=m)
        cls = classify_local(naive, tz)
        if cls == "gap":
            gaps.append((h, m))
        elif cls == "fold":
            folds.append((h, m))
    return gaps, folds


def _window_label(minutes: List) -> str:
    if not minutes:
        return ""
    lo = min(minutes)
    hi = max(minutes)
    return "%02d:%02d-%02d:%02d" % (lo[0], lo[1], (hi[0] + (hi[1] + 1) // 60) % 24, (hi[1] + 1) % 60)


def _scheduled_pairs(expr: CronExpr, day: _dt.date):
    """(hour, minute) wall pairs that match the given day, using the
    unified dom/dow semantics (POSIX OR included)."""
    f = expr.fields
    if expr.year_enabled and day.year not in f["year"].numbers:
        return []
    if day.month not in f["month"].numbers:
        return []
    if not day_matches(expr, day.year, day.month, day.day):
        return []
    return [(h, m) for h in f["hour"].numbers for m in f["minute"].numbers]


def _static_findings(expr: CronExpr, tz_name: Optional[str]) -> List[Finding]:
    findings: List[Finding] = []
    quartz = expr.dialect == QUARTZ

    if expr.seconds_enabled:
        findings.append(Finding(
            "S01", "info", "Seconds granularity in use",
            "The expression carries a seconds field (Quartz 6/7-field form).",
            "Many 'cron' services - Vixie crontab, systemd timers, Kubernetes "
            "CronJob - only support minute granularity and reject seconds fields.",
            "Confirm the target scheduler supports seconds, or drop the field."))

    dom = expr.field("dom")
    dow = expr.field("dow")
    if expr.dialect == POSIX and expr.posix_dom_dow_or:
        findings.append(Finding(
            "S02", "warn", "POSIX dom+dow use OR semantics",
            "In Vixie cron, when BOTH day-of-month and day-of-week are "
            "restricted (and neither starts with '*'), the job fires when "
            "EITHER matches (OR), not both.",
            "raw: %r" % expr.raw,
            "If you meant AND, split into separate schedules or restrict only "
            "one of the two fields."))
    if quartz:
        dom_r = dom.restricted and not dom.star_prefix
        dow_r = dow.restricted and not dow.star_prefix
        if dom.raw == "?" and dow.raw == "?":
            findings.append(Finding(
                "S13", "warn", "Quartz dom and dow both '?'",
                "Strict Quartz engines reject a day-of-month and a "
                "day-of-week that are both '?'; exactly one of the two "
                "must carry a real value.",
                "raw: %r" % expr.raw,
                "Replace one '?' with '*' or a value list."))
        elif dom_r and dow_r:
            findings.append(Finding(
                "S13", "warn", "Quartz dom+dow both restricted",
                "Strict Quartz engines require one of dom/dow to be '?'; "
                "with both carrying values some engines reject the "
                "expression outright, others use AND semantics.",
                "raw: %r" % expr.raw,
                "Replace one of dom/dow with '?' so the intent is unambiguous."))
        elif (dom.restricted or dow.restricted) and (
                dom.raw == "*" or dow.raw == "*"):
            findings.append(Finding(
                "S13", "info", "Quartz day field uses '*' next to a value",
                "Strict Quartz convention writes '?' in the unrestricted "
                "day field; '*' next to a value in the other day field is "
                "accepted by most engines but rejected by some strict ones.",
                "raw: %r" % expr.raw,
                "For maximum portability, write '?' in the unrestricted "
                "day field."))

    raw_dow = dow.raw
    if dow.restricted and any(c.isdigit() for c in raw_dow) and not any(
            c.isalpha() for c in raw_dow):
        findings.append(Finding(
            "S07", "info", "Numeric day-of-week is dialect-dependent",
            "The same numbers mean different weekdays in POSIX and Quartz.",
            "POSIX: 0/7=Sun 1=Mon..6=Sat; Quartz: 1=Sun..7=Sat. "
            "Your dow field: %s (%s dialect)" % (raw_dow, expr.dialect),
            "Use weekday names (MON-FRI) to make the intent dialect-proof."))

    if dom.restricted and not dom.specials and dom.numbers:
        missing = []
        for m in range(1, 13):
            # longest February across 2026-2029 (2028 is a leap year) so
            # '29 February in leap years' is not falsely reported missing
            longest = max(month_length(y, m) for y in (2026, 2027, 2028, 2029))
            if all(n > longest for n in dom.numbers):
                missing.append(_MONTH_NAMES[m - 1])
        if missing:
            findings.append(Finding(
                "S08", "warn", "Day-of-month does not exist in some months",
                "The schedule silently skips the months where the requested "
                "day does not exist (in any year).",
                "dom %s never matches in: %s (fires in %d of 12 months)"
                % (dom.raw, ", ".join(missing), 12 - len(missing)),
                "If monthly cadence matters, add L (last day) or clamp the day."))

    if (dom.restricted and dom.numbers == (29,) and not dom.specials
            and expr.field("month").restricted
            and expr.field("month").numbers == (2,)):
        findings.append(Finding(
            "S12", "info", "Fires only on Feb 29",
            "This schedule matches only 29 February - it fires once every "
            "four years (2028, 2032, ...), skipping century years not "
            "divisible by 400 (2100).",
            "raw: %r" % expr.raw,
            "Confirm the four-year cadence is intentional."))

    return findings


def _frequency_findings(peak: int) -> List[Finding]:
    out = []
    if peak >= 1440:
        out.append(Finding(
            "S05", "warn", "Very high fire frequency",
            "The schedule can fire every minute of the day.",
            "peak %d fires/day (>= 1440)" % peak,
            "Confirm the workload is meant to run continuously; consider "
            "long-lived workers instead of cron."))
    elif peak >= 288:
        out.append(Finding(
            "S05", "info", "High fire frequency",
            "The schedule fires at least every 5 minutes at peak.",
            "peak %d fires/day (>= 288)" % peak,
            "Check downstream rate limits and cost per run."))
    return out


def _dst_findings(expr: CronExpr, tz, tz_name: str, first_day: _dt.date,
                  horizon_days: int) -> List[Finding]:
    findings = []
    for day in _transition_dates(tz, first_day, horizon_days):
        gaps, folds = _gap_fold_minutes(tz, day)
        if not gaps and not folds:
            continue
        pairs = _scheduled_pairs(expr, day)
        gap_hits = sorted({p for p in pairs if p in set(gaps)})
        fold_hits = sorted({p for p in pairs if p in set(folds)})
        if gap_hits:
            shown = ", ".join("%02d:%02d" % p for p in gap_hits[:4])
            findings.append(Finding(
                "S03", "warn", "DST spring-forward skips a scheduled fire",
                "On the spring-forward day the wall clock jumps ahead; "
                "scheduled times inside the gap never occur. Depending on "
                "the scheduler the run is skipped or executed late "
                "(behaviours differ: Vixie cron skips, some platforms "
                "reschedule).",
                "%s %s in %s does not exist (gap window %s)"
                % (day.isoformat(), shown, tz_name, _window_label(gaps)),
                "Schedule outside the gap window, or pin the job to UTC."))
        if fold_hits:
            shown = ", ".join("%02d:%02d" % p for p in fold_hits[:4])
            findings.append(Finding(
                "S04", "warn", "DST fall-back can double-fire",
                "On the fall-back day the wall clock repeats an hour; jobs "
                "scheduled inside the repeated window can run twice (this "
                "has bitten Kubernetes CronJob users).",
                "%s %s occurs twice in %s (fold window %s)"
                % (day.isoformat(), shown, tz_name, _window_label(folds)),
                "Make the job idempotent, or schedule outside the fold "
                "window, or pin to UTC."))
    return findings


def audit_expression(
    expr_str: str,
    tz_name: Optional[str] = None,
    now: Optional[_dt.datetime] = None,
    n_next: int = 5,
    horizon_days: int = 366,
    dialect: str = "auto",
) -> Assessment:
    """Full audit of one expression. Never raises for bad expressions:
    parse errors are reported as BROKEN with a P-code finding."""
    horizon_days = max(1, min(int(horizon_days), MAX_HORIZON_DAYS))
    assessment = Assessment(raw=expr_str, dialect=dialect, tz_name=tz_name or "UTC",
                            ok=False)

    try:
        expr = parse(expr_str, dialect=dialect)
    except ParseError as err:
        assessment.error = err
        assessment.dialect = dialect if dialect != "auto" else "auto"
        assessment.findings.append(Finding(
            err.code, "high", "Expression failed to parse",
            err.message, "raw: %r" % expr_str,
            "Fix the syntax error reported above."))
        assessment.verdict = verdict_of(assessment.findings, ok=False)
        return assessment

    assessment.expr = expr
    assessment.dialect = expr.dialect
    assessment.ok = True
    assessment.schedule_description = explain_expr(expr)

    tz, resolved_name = resolve_tz(tz_name)
    assessment.tz_name = resolved_name

    findings: List[Finding] = []
    if tz_name in (None, ""):
        findings.append(Finding(
            "S06", "info", "No timezone given - UTC assumed",
            "Without an explicit timezone the schedule is evaluated in UTC, "
            "which is the classic source of 'it ran at the wrong hour' bugs.",
            "tz resolved to UTC",
            "Pass --tz (e.g. Asia/Calcutta) so intent is explicit."))
    findings.extend(_static_findings(expr, tz_name))

    if now is None:
        now = _dt.datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    counts = per_day_counts(expr, tz, now=now, horizon_days=horizon_days)
    peak = max(counts) if counts else 0
    total = sum(counts)
    assessment.peak_per_day = peak
    assessment.total_in_horizon = total

    findings.extend(_frequency_findings(peak))

    if total == 0:
        findings.append(Finding(
            "S09", "high", "Schedule never fires in the horizon window",
            "Zero matching wall-clock moments were found between %s and "
            "%s (inclusive) - the job will not run at all."
            % (now.astimezone(tz).date().isoformat(),
               (now.astimezone(tz).date()
                + _dt.timedelta(days=horizon_days - 1)).isoformat()),
            "total fires in %d-day horizon: 0" % horizon_days,
            "Re-check day-of-month, month and year fields."))
    else:
        findings.extend(_dst_findings(expr, tz, resolved_name,
                                      now.astimezone(tz).date(), horizon_days))

    runs = next_runs(expr, tz, now=now, n=n_next, horizon_days=horizon_days)
    assessment.next_fires = [
        {"instant": r.instant.isoformat(),
         "local": r.local.replace(tzinfo=None).isoformat(),
         "tz": resolved_name,
         "fold_duplicate": r.fold_duplicate}
        for r in runs
    ]
    if any(r.fold_duplicate for r in runs):
        seen = {f.code for f in findings}
        if "S04" not in seen:
            findings.append(Finding(
                "S04", "warn", "Wall clock repeated in the horizon window",
                "Two consecutive fires share the same local wall time - "
                "the timezone fell back between them and the job really "
                "does run twice.",
                "next-fire window",
                "Make the job idempotent or pin to UTC."))

    assessment.findings = findings
    assessment.verdict = verdict_of(findings, ok=True)
    return assessment
