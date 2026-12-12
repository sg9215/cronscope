"""Report rendering: markdown and JSON."""

from __future__ import annotations

import json

from .audit import Assessment
from .multijob import MultiJobReport

_SEV_ORDER = {"high": 0, "warn": 1, "info": 2}


def _md(text: str) -> str:
    """Escape dynamic text for markdown table cells and code spans:
    pipes cannot break out of a table cell, backticks cannot break out
    of a code span."""
    return str(text).replace("|", "\\|").replace("`", "'")


def render_markdown(a: Assessment) -> str:
    lines = []
    lines.append("# CronScope schedule audit")
    lines.append("")
    lines.append("- Expression: `%s`" % _md(a.raw))
    lines.append("- Dialect detected: **%s**" % a.dialect)
    lines.append("- Timezone: **%s**" % a.tz_name)
    if a.schedule_description:
        lines.append("- Meaning: %s" % _md(a.schedule_description))
    lines.append("- Verdict: **%s**" % a.verdict)
    if a.peak_per_day or a.total_in_horizon:
        lines.append("- Volume: peak %d fires/day, %d fires in the audit horizon"
                     % (a.peak_per_day, a.total_in_horizon))
    lines.append("")
    if a.error is not None:
        lines.append("## Parse error")
        lines.append("")
        lines.append("`%s: %s`" % (a.error.code, _md(a.error.message)))
        lines.append("")
    if a.next_fires:
        lines.append("## Next fires")
        lines.append("")
        lines.append("| # | UTC instant | Local wall clock | Note |")
        lines.append("|---|---|---|---|")
        for i, fire in enumerate(a.next_fires, 1):
            note = "wall clock repeated (DST fold)" if fire["fold_duplicate"] else ""
            lines.append("| %d | %s | %s | %s |"
                         % (i, fire["instant"], fire["local"], note))
        lines.append("")
    lines.append("## Findings (%d)" % len(a.findings))
    lines.append("")
    if not a.findings:
        lines.append("No findings - schedule looks clean for this horizon.")
        lines.append("")
        return "\n".join(lines)
    ordered = sorted(a.findings, key=lambda f: _SEV_ORDER.get(f.severity, 3))
    lines.append("| Code | Severity | Finding |")
    lines.append("|---|---|---|")
    for f in ordered:
        lines.append("| %s | %s | %s |" % (f.code, f.severity, _md(f.title)))
    lines.append("")
    for f in ordered:
        lines.append("### %s - %s (%s)" % (f.code, _md(f.title), f.severity))
        lines.append("")
        lines.append("%s" % _md(f.detail))
        lines.append("")
        if f.evidence:
            lines.append("Evidence: %s" % _md(f.evidence))
        if f.fix:
            lines.append("Fix: %s" % _md(f.fix))
        lines.append("")
    return "\n".join(lines)


def render_markdown_multi(r: MultiJobReport) -> str:
    lines = []
    lines.append("# CronScope multi-job audit")
    lines.append("")
    lines.append("- File: `%s`" % r.path)
    lines.append("- Default timezone: **%s**" % r.default_tz)
    lines.append("- Jobs: %d" % len(r.jobs))
    lines.append("- Verdict: **%s**" % r.verdict)
    lines.append("")
    lines.append("| Job | Expression | TZ | Verdict | Findings |")
    lines.append("|---|---|---|---|---|")
    for a in r.jobs:
        lines.append("| %s | `%s` | %s | %s | %d |"
                     % (_md(a.job_name or "-"), _md(a.raw), a.tz_name,
                        a.verdict, len(a.findings)))
    lines.append("")
    lines.append("## Cross-job findings (%d)" % len(r.findings))
    lines.append("")
    for f in r.findings:
        lines.append("- **%s** (%s): %s. Evidence: %s. Fix: %s"
                     % (f.code, f.severity, _md(f.title), _md(f.evidence),
                        _md(f.fix)))
    if not r.findings:
        lines.append("No cross-job findings.")
    lines.append("")
    lines.append("## Per-job detail")
    lines.append("")
    for a in r.jobs:
        lines.append(render_markdown(a))
        lines.append("")
    return "\n".join(lines)


def render_json(a: Assessment) -> str:
    return json.dumps(a.as_dict(), indent=2, sort_keys=True, default=str)


def render_json_multi(r: MultiJobReport) -> str:
    return json.dumps(r.as_dict(), indent=2, sort_keys=True, default=str)
