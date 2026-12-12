"""Multi-job schedule file tests: strict YAML subset + cross findings."""

import pytest

from cronscope.mini_yaml import ScheduleError, parse_schedule_text
from cronscope.multijob import audit_file

BASE = """\
timezone: Asia/Calcutta
horizon_days: 90
jobs:
  - name: morning
    expr: "0 9 * * *"
  - name: evening
    expr: "0 18 * * *"
"""


def test_parse_valid_schedule():
    doc = parse_schedule_text(BASE)
    assert doc["timezone"] == "Asia/Calcutta"
    assert doc["horizon_days"] == 90
    assert [j["name"] for j in doc["jobs"]] == ["morning", "evening"]


def test_parse_rejects_tabs():
    with pytest.raises(ScheduleError):
        parse_schedule_text(BASE.replace("jobs:", "jobs:\n\t# tab"))


def test_parse_rejects_unknown_top_key():
    with pytest.raises(ScheduleError):
        parse_schedule_text("foo: bar\n" + BASE)


def test_parse_rejects_unknown_job_key():
    with pytest.raises(ScheduleError):
        parse_schedule_text(BASE + "  - name: x\n    expr: '0 0 * * *'\n    secret: 1\n")


def test_parse_rejects_missing_expr():
    with pytest.raises(ScheduleError):
        parse_schedule_text("jobs:\n  - name: only-name\n")


def test_parse_rejects_duplicate_names():
    doc = BASE + "  - name: morning\n    expr: '0 0 * * *'\n"
    with pytest.raises(ScheduleError):
        parse_schedule_text(doc)


def test_parse_rejects_first_key_not_name():
    with pytest.raises(ScheduleError):
        parse_schedule_text("jobs:\n  - expr: '0 0 * * *'\n")


def test_parse_rejects_empty_jobs():
    with pytest.raises(ScheduleError):
        parse_schedule_text("timezone: UTC\n")


def test_parse_rejects_too_many_jobs():
    lines = ["jobs:"]
    for i in range(51):
        lines.append("  - name: j%d" % i)
        lines.append("    expr: '0 0 * * *'")
    with pytest.raises(ScheduleError):
        parse_schedule_text("\n".join(lines))


def test_quoted_expressions_preserved():
    doc = parse_schedule_text('jobs:\n  - name: a\n    expr: "0  0  * * *"\n')
    assert doc["jobs"][0]["expr"] == "0  0  * * *"


def test_comments_and_blanks_ignored():
    doc = parse_schedule_text("# lead comment\n\n" + BASE + "\n# tail\n")
    assert len(doc["jobs"]) == 2


# --- cross-job findings -----------------------------------------------------

def test_overlap_detected(fixed_now, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: UTC\njobs:\n"
        "  - name: daily\n    expr: '0 9 * * *'\n"
        "  - name: weekdays\n    expr: '0 9 * * MON-FRI'\n")
    report = audit_file(str(f), now=fixed_now)
    cross = {x.code for x in report.findings}
    assert "S10" in cross
    overlap = next(x for x in report.findings if x.code == "S10")
    assert overlap.severity == "info"


def test_duplicate_detected(fixed_now, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: UTC\njobs:\n"
        "  - name: one\n    expr: '0 9 * * *'\n"
        "  - name: two\n    expr: '0 9 * * *'\n")
    report = audit_file(str(f), now=fixed_now)
    dups = [x for x in report.findings if x.code == "S10"
            and x.severity == "warn"]
    assert dups


def test_mixed_timezones_detected(fixed_now, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: UTC\njobs:\n"
        "  - name: a\n    expr: '0 9 * * *'\n    tz: Asia/Calcutta\n"
        "  - name: b\n    expr: '0 9 * * *'\n    tz: Europe/Berlin\n")
    report = audit_file(str(f), now=fixed_now)
    assert any(x.code == "S11" for x in report.findings)


def test_broken_job_breaks_file_verdict(fixed_now, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: UTC\njobs:\n"
        "  - name: good\n    expr: '0 9 * * *'\n"
        "  - name: never\n    expr: '0 0 31 2 *'\n")
    report = audit_file(str(f), now=fixed_now)
    assert report.verdict == "BROKEN"


def test_verdict_healthy_file(fixed_now, tmp_path):
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: Asia/Calcutta\njobs:\n"
        "  - name: noon\n    expr: '0 12 * * *'\n"
        "  - name: six\n    expr: '30 18 * * *'\n")
    report = audit_file(str(f), now=fixed_now)
    assert report.verdict == "HEALTHY"
    assert all(j.verdict == "HEALTHY" for j in report.jobs)


def test_duplicate_top_level_key():
    with pytest.raises(ScheduleError):
        parse_schedule_text("timezone: UTC\ntimezone: Europe/Berlin\n" + BASE)


def test_report_includes_job_names(fixed_now, tmp_path):
    import json
    from cronscope.report import render_json_multi, render_markdown_multi
    f = tmp_path / "s.yaml"
    f.write_text("timezone: UTC\njobs:\n  - name: nightly\n    expr: '0 2 * * *'\n")
    report = audit_file(str(f), now=fixed_now)
    md = render_markdown_multi(report)
    assert "| nightly |" in md
    payload = json.loads(render_json_multi(report))
    assert payload["jobs"][0]["name"] == "nightly"
