"""Report rendering tests."""

import json

from cronscope.audit import audit_expression
from cronscope.report import (render_json, render_json_multi,
                              render_markdown, render_markdown_multi)


def test_markdown_contains_core_blocks(fixed_now):
    a = audit_expression("30 2 * * *", tz_name="Europe/Berlin", now=fixed_now)
    md = render_markdown(a)
    assert "# CronScope schedule audit" in md
    assert "**CAUTION**" in md
    assert "S03" in md and "S04" in md
    assert "## Next fires" in md
    assert "| Code | Severity | Finding |" in md


def test_markdown_broken_reports_parse_error(fixed_now):
    a = audit_expression("0 25 * * *", tz_name="UTC", now=fixed_now)
    md = render_markdown(a)
    assert "## Parse error" in md
    assert "P03" in md


def test_json_shape(fixed_now):
    a = audit_expression("*/5 * * * *", tz_name="UTC", now=fixed_now)
    payload = json.loads(render_json(a))
    for key in ("raw", "dialect", "tz", "ok", "verdict", "findings",
                "next_fires", "peak_per_day", "total_in_horizon",
                "description"):
        assert key in payload
    assert payload["verdict"] == "HEALTHY"   # S05 is info-only here
    assert payload["peak_per_day"] == 288


def test_markdown_multi(fixed_now, tmp_path):
    from cronscope.multijob import audit_file
    f = tmp_path / "s.yaml"
    f.write_text(
        "timezone: UTC\njobs:\n"
        "  - name: daily\n    expr: '0 9 * * *'\n"
        "  - name: weekdays\n    expr: '0 9 * * MON-FRI'\n")
    report = audit_file(str(f), now=fixed_now)
    md = render_markdown_multi(report)
    assert "# CronScope multi-job audit" in md
    assert "## Cross-job findings" in md
    assert "S10" in md
    assert "## Per-job detail" in md


def test_json_multi_shape(fixed_now, tmp_path):
    from cronscope.multijob import audit_file
    f = tmp_path / "s.yaml"
    f.write_text("timezone: UTC\njobs:\n  - name: a\n    expr: '0 9 * * *'\n")
    report = audit_file(str(f), now=fixed_now)
    payload = json.loads(render_json_multi(report))
    for key in ("path", "default_tz", "verdict", "cross_findings", "jobs"):
        assert key in payload


def test_markdown_escapes_hostile_expression(fixed_now):
    a = audit_expression("0 9 * * MON|x|`z`", tz_name="UTC", now=fixed_now)
    md = render_markdown(a)
    assert "`z`" not in md          # backticks neutralized
    assert "MON\\|x" in md          # pipes escaped in table/evidence text
