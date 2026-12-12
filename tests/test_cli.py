"""CLI tests: subcommands, flag placement, exit codes, output files.

main() is called directly (no subprocess) for speed; exit codes match
the documented contract: 0 HEALTHY/CAUTION/info, 1 RISKY, 2 BROKEN,
3 usage error.
"""

import json

import pytest

from cronscope.cli import main

GOOD = "0 12 15 6 *"          # HEALTHY (yearly)
DSTY = "30 2 * * *"           # CAUTION in Berlin
NEVER = "0 0 31 2 *"          # BROKEN (S09)
BAD = "0 25 * * *"            # BROKEN (P03)


def test_audit_healthy_exit_zero(capsys):
    assert main(["audit", GOOD, "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z"]) == 0
    out = capsys.readouterr().out
    assert "HEALTHY" in out


def test_audit_broken_exit_two(capsys):
    assert main(["audit", NEVER, "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z"]) == 2
    assert "S09" in capsys.readouterr().out


def test_audit_parse_error_exit_two(capsys):
    assert main(["audit", BAD, "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z"]) == 2
    assert "P03" in capsys.readouterr().out


def test_audit_caution_exit_zero(capsys):
    code = main(["audit", DSTY, "--tz", "Europe/Berlin",
                 "--now", "2026-01-15T00:00:00Z"])
    assert code == 0
    assert "S03" in capsys.readouterr().out


def test_flags_before_subcommand(capsys):
    assert main(["--tz", "Europe/Berlin", "--now", "2026-01-15T00:00:00Z",
                 "audit", DSTY]) == 0
    assert "S03" in capsys.readouterr().out


def test_flags_after_subcommand(capsys):
    assert main(["audit", DSTY, "--tz", "Europe/Berlin",
                 "--now", "2026-01-15T00:00:00Z"]) == 0
    assert "S03" in capsys.readouterr().out


def test_json_output(capsys):
    main(["audit", GOOD, "--tz", "UTC",
          "--now", "2026-01-15T00:00:00Z", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["verdict"] == "HEALTHY"


def test_out_writes_report(capsys, tmp_path):
    target = tmp_path / "report.md"
    main(["audit", DSTY, "--tz", "Europe/Berlin",
          "--now", "2026-01-15T00:00:00Z", "--out", str(target)])
    assert target.exists() and "S03" in target.read_text()


def test_out_appends_suffix_when_missing(capsys, tmp_path):
    target = tmp_path / "rep2"
    main(["audit", GOOD, "--tz", "UTC", "--now", "2026-01-15T00:00:00Z",
          "--json", "--out", str(target)])
    assert (tmp_path / "rep2.json").exists()


def test_out_unsafe_path_exit_three(capsys, tmp_path):
    # a directory whose name ends in .md - suffix cannot dodge the check
    unsafe = tmp_path / "exists.md"
    unsafe.mkdir()
    assert main(["audit", GOOD, "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z",
                 "--out", str(unsafe)]) == 3


def test_unknown_timezone_exit_three(capsys):
    assert main(["audit", GOOD, "--tz", "Mars/Olympus",
                 "--now", "2026-01-15T00:00:00Z"]) == 3
    assert "unknown timezone" in capsys.readouterr().err


def test_bad_now_exit_three(capsys):
    assert main(["audit", GOOD, "--tz", "UTC", "--now", "not-a-date"]) == 3


def test_next_command(capsys):
    assert main(["next", "*/15 * * * *", "--tz", "Asia/Calcutta",
                 "--now", "2026-01-15T10:07:30Z", "--next", "2"]) == 0
    out = capsys.readouterr().out
    assert "15:45" in out and "16:00" in out


def test_next_json(capsys):
    main(["next", "*/15 * * * *", "--tz", "UTC",
          "--now", "2026-01-15T10:07:30Z", "--next", "2", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["runs"]) == 2


def test_explain_command(capsys):
    assert main(["explain", "0 9 * * MON-FRI"]) == 0
    out = capsys.readouterr().out
    assert "Monday" in out and "POSIX" in out


def test_explain_broken_exit_two(capsys):
    assert main(["explain", BAD]) == 2


def test_check_command(capsys, tmp_path):
    sched = tmp_path / "s.yaml"
    sched.write_text("timezone: UTC\njobs:\n  - name: a\n    expr: '0 9 * * *'\n")
    assert main(["check", str(sched), "--now", "2026-01-15T00:00:00Z"]) == 0
    assert "multi-job audit" in capsys.readouterr().out


def test_check_broken_file_exit_two(capsys, tmp_path):
    sched = tmp_path / "s.yaml"
    sched.write_text("timezone: UTC\njobs:\n  - name: a\n    expr: '0 0 31 2 *'\n")
    assert main(["check", str(sched), "--now", "2026-01-15T00:00:00Z"]) == 2


def test_check_missing_file_exit_three(capsys, tmp_path):
    assert main(["check", str(tmp_path / "nope.yaml")]) == 3


def test_demo_command(capsys, tmp_path):
    out = tmp_path / "demo"
    assert main(["demo", "--out", str(out),
                 "--now", "2026-01-15T00:00:00Z"]) == 0
    assert (out / "demo-report.md").exists()
    assert (out / "demo-report.json").exists()
    assert "S03" in (out / "demo-single-dst.md").read_text()


def test_demo_unsafe_out_exit_three(capsys, tmp_path):
    target = tmp_path / "afile"
    target.write_text("x")
    assert main(["demo", "--out", str(target)]) == 3


def test_selfcheck_command(capsys):
    assert main(["selfcheck"]) == 0
    assert "15/15 PASS" in capsys.readouterr().out


def test_doctor_command(capsys):
    assert main(["doctor"]) == 0
    assert "timezones available" in capsys.readouterr().out


def test_no_command_prints_help_exit_three(capsys):
    assert main([]) == 3


def test_usage_error_exit_three(capsys):
    with pytest.raises(SystemExit) as e:
        main(["audit", GOOD, "--bogus-flag"])
    assert e.value.code == 3


def test_missing_expr_exit_three():
    with pytest.raises(SystemExit) as e:
        main(["audit"])
    assert e.value.code == 3


def test_bad_next_value_exit_three():
    with pytest.raises(SystemExit) as e:
        main(["audit", GOOD, "--next", "abc"])
    assert e.value.code == 3


def test_out_unwritable_exit_three(capsys, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("I am a file")
    assert main(["audit", GOOD, "--tz", "UTC", "--now", "2026-01-15T00:00:00Z",
                 "--out", str(blocker / "sub" / "r.md")]) == 3


def test_next_horizon_flag_finds_far_fire(capsys):
    assert main(["next", "0 0 15 6 *", "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z",
                 "--horizon-days", "366", "--next", "1"]) == 0
    assert "2026-06-15" in capsys.readouterr().out


def test_next_zero_next_flag(capsys):
    assert main(["next", "*/15 * * * *", "--tz", "UTC",
                 "--now", "2026-01-15T00:00:00Z", "--next", "0"]) == 0
    assert "(no fires inside the horizon window)" in capsys.readouterr().out
