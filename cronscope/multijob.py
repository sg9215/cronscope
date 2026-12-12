"""Multi-job schedule files: per-job audits plus cross-job findings
(S10 overlap/duplicate, S11 mixed timezones)."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field as dc_field
from typing import Dict, List, Optional

from .audit import Assessment, Finding, audit_expression, verdict_of
from .dialect import MAX_FILE_BYTES
from .mini_yaml import ScheduleError, parse_schedule_text
from .simulate import UTC


@dataclass
class MultiJobReport:
    path: str
    default_tz: str
    jobs: List[Assessment]
    findings: List[Finding]
    verdict: str

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "default_tz": self.default_tz,
            "verdict": self.verdict,
            "cross_findings": [f.as_dict() for f in self.findings],
            "jobs": [a.as_dict() for a in self.jobs],
        }


def audit_file(
    path: str,
    now: Optional[_dt.datetime] = None,
    n_next: int = 3,
    horizon_days: Optional[int] = None,
    tz_override: Optional[str] = None,
) -> MultiJobReport:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_FILE_BYTES + 1)
    except OSError as err:
        raise ScheduleError("cannot read schedule file: %s" % err) from err
    if len(raw) > MAX_FILE_BYTES:
        raise ScheduleError(
            "schedule file too large (%d bytes, cap %d)" % (len(raw), MAX_FILE_BYTES))
    text = raw.decode("utf-8", "replace")
    doc = parse_schedule_text(text)

    default_tz = tz_override or doc.get("timezone")
    horizon = horizon_days or doc.get("horizon_days") or 90
    horizon = max(1, min(int(horizon), 366))

    if now is None:
        now = _dt.datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)

    jobs: List[Assessment] = []
    for job in doc["jobs"]:
        assessment = audit_expression(
            str(job["expr"]),
            tz_name=job.get("tz") or default_tz,
            now=now, n_next=n_next, horizon_days=horizon)
        assessment.job_name = str(job["name"])
        jobs.append(assessment)

    findings = _cross_findings(jobs, now)
    verdict = verdict_of(list(_iter_all(findings, jobs)), ok=True)
    if any(j.verdict == "BROKEN" for j in jobs):
        verdict = "BROKEN"
    return MultiJobReport(
        path=path, default_tz=default_tz or "UTC", jobs=jobs,
        findings=findings, verdict=verdict)


def _iter_all(findings, jobs):
    for f in findings:
        yield f
    for j in jobs:
        for f in j.findings:
            yield f


def _minute_instants(expr, tz, now, days: int) -> set:
    """Set of UTC minute instants (epoch seconds) the job fires at in
    the next `days` days. Bounded window; seconds granularity is
    collapsed to the minute for overlap purposes."""
    from .simulate import next_runs
    from .dialect import MAX_RUNS
    runs = next_runs(expr, tz, now=now, n=MAX_RUNS, horizon_days=days)
    return {r.instant.replace(second=0).timestamp() for r in runs}


def _cross_findings(jobs: List[Assessment], now) -> List[Finding]:
    findings: List[Finding] = []
    parsed = [j for j in jobs if j.expr is not None]

    # S11 mixed timezones
    tzs = sorted({j.tz_name for j in parsed})
    if len(tzs) > 1:
        findings.append(Finding(
            "S11", "warn", "Jobs use mixed timezones",
            "A fleet of jobs spanning timezones is legitimate (follow-the-sun "
            "jobs) but is also the most common root cause of 'the batch ran "
            "at the wrong hour' incidents.",
            "timezones in use: %s" % ", ".join(tzs),
            "If jobs belong to one pipeline, align them on one timezone."))

    # S10 duplicate expressions
    seen: Dict[str, str] = {}
    for j in jobs:
        key = "%s|%s" % (j.raw.strip(), j.tz_name)
        if key in seen:
            findings.append(Finding(
                "S10", "warn", "Duplicate schedule",
                "Two jobs share the same expression and timezone and will "
                "fire at the same instants.",
                "%r and %r both = %s (%s)" % (seen[key], j.raw, j.raw, j.tz_name),
                "Drop one of the jobs, or differentiate the schedules."))
        else:
            seen[key] = j.raw

    # S10 overlap at the same instant
    window_days = 3
    minute_map: Dict[int, List[str]] = {}
    for j in parsed:
        if j.expr is None:
            continue
        try:
            from .audit import resolve_tz
            tz, _ = resolve_tz(j.tz_name)
        except ValueError:
            continue
        for ts in _minute_instants(j.expr, tz, now, window_days):
            minute_map.setdefault(int(ts), []).append(str(j.raw))
    overlaps = {ts: names for ts, names in minute_map.items() if len(names) > 1}
    if overlaps:
        first_ts = min(overlaps)
        names = sorted(set(overlaps[first_ts]))
        when = _dt.datetime.fromtimestamp(first_ts, UTC)
        findings.append(Finding(
            "S10", "info", "Jobs fire at the same instant",
            "Two or more jobs share fire instants inside the next %d days; "
            "if they touch the same data, stagger them." % window_days,
            "first shared instant %s (UTC) between: %s"
            % (when.isoformat(), ", ".join(names[:4])),
            "Stagger the minute fields (e.g. :00 vs :15) to smooth load."))

    return findings
