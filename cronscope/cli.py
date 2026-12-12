"""CronScope command-line interface.

Global flags (--tz, --dialect, --now, --next, --horizon-days, --json,
--out) work both BEFORE and AFTER the subcommand, e.g.:

    cronscope --tz Asia/Calcutta audit "0 9 * * 1-5"
    cronscope audit "0 9 * * 1-5" --tz Asia/Calcutta

Exit codes: 0 HEALTHY/CAUTION (or informational commands), 1 RISKY,
2 BROKEN, 3 usage error. Documented in SKILL.md and README.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

from . import __version__
from .audit import Assessment, audit_expression, resolve_tz
from .dialect import MAX_HORIZON_DAYS, MAX_RUNS
from .demo import run_demo
from .explain import explain
from .multijob import MultiJobReport, audit_file
from .parser import CronExpr, ParseError, parse
from .report import (render_json, render_json_multi, render_markdown,
                     render_markdown_multi)
from .selfcheck import run_selfcheck
from .simulate import UTC, next_runs

EXIT_OK, EXIT_RISKY, EXIT_BROKEN, EXIT_USAGE = 0, 1, 2, 3


class _ScopeParser(argparse.ArgumentParser):
    """argparse exits with code 2 on usage errors by default, which
    collides with the BROKEN exit code. CronScope's documented usage
    error code is 3."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print("error: %s" % message, file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def _common(parser: argparse.ArgumentParser, prefix: str) -> None:
    parser.add_argument("--tz", dest=prefix + "tz", default=None, metavar="ZONE",
                        help="IANA timezone, e.g. Asia/Calcutta (default UTC)")
    parser.add_argument("--dialect", dest=prefix + "dialect", default=None,
                        choices=("auto", "posix", "quartz"),
                        help="force a dialect (default: auto-detect)")
    parser.add_argument("--now", dest=prefix + "now", default=None, metavar="ISO",
                        help="override the clock (ISO timestamp; naive = UTC)")
    parser.add_argument("--next", dest=prefix + "next", type=int, default=None,
                        metavar="N", help="how many next fires to list (cap %d)" % MAX_RUNS)
    parser.add_argument("--horizon-days", dest=prefix + "horizon", type=int,
                        default=None, metavar="D",
                        help="audit horizon in days (cap %d)" % MAX_HORIZON_DAYS)
    parser.add_argument("--json", dest=prefix + "json", action="store_true",
                        default=False, help="machine-readable JSON output")
    parser.add_argument("--out", dest=prefix + "out", default=None, metavar="PATH",
                        help="also write the report to PATH (.md or .json)")


def _effective(args: argparse.Namespace, key: str):
    sub = getattr(args, "sub_" + key, None)
    if sub is not None:
        return sub
    root = getattr(args, "root_" + key, None)
    if root is not None:
        return root
    return None


def _parse_now(text):
    if not text:
        return None
    cleaned = text.strip()
    # Python 3.10's fromisoformat does not accept the 'Z' suffix
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        value = _dt.datetime.fromisoformat(cleaned)
    except ValueError:
        raise ValueError("--now expects an ISO timestamp, got %r" % text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value


def _safe_out(path: str) -> str:
    if not path or not path.strip():
        raise ValueError("--out path is empty")
    resolved = os.path.abspath(path)
    if resolved == os.path.abspath(os.sep) or resolved.endswith(":."):
        raise ValueError("--out path is unsafe: %r" % path)
    if os.path.isdir(resolved):
        raise ValueError("--out points to an existing directory: %r" % path)
    parent = os.path.dirname(resolved)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return resolved


def _write_out(path, content: str) -> None:
    target = _safe_out(path)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(content)


def _verdict_exit(a: Assessment) -> int:
    if a.verdict == "BROKEN":
        return EXIT_BROKEN
    if a.verdict == "RISKY":
        return EXIT_RISKY
    return EXIT_OK


def cmd_audit(args) -> int:
    try:
        now = _parse_now(_effective(args, "now"))
        n_next = _effective(args, "next")
        horizon = _effective(args, "horizon")
        a = audit_expression(
            args.expr,
            tz_name=_effective(args, "tz"),
            now=now,
            n_next=5 if n_next is None else n_next,
            horizon_days=366 if horizon is None else horizon,
            dialect=_effective(args, "dialect") or "auto")
    except ValueError as err:
        print("error: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    if _effective(args, "json"):
        out = render_json(a)
    else:
        out = render_markdown(a)
    if _effective(args, "out"):
        suffix = ".json" if _effective(args, "json") else ".md"
        target = _effective(args, "out")
        if not target.lower().endswith((".md", ".json")):
            target = target + suffix
        try:
            _write_out(target, out)
        except (ValueError, OSError) as err:
            print("error: %s" % err, file=sys.stderr)
            return EXIT_USAGE
    print(out)
    return _verdict_exit(a)


def cmd_next(args) -> int:
    try:
        now = _parse_now(_effective(args, "now"))
        tz, tz_name = resolve_tz(_effective(args, "tz"))
        expr = parse(args.expr, dialect=_effective(args, "dialect") or "auto")
        horizon = _effective(args, "horizon")
        runs = next_runs(expr, tz, now=now,
                         n=_effective(args, "next") if _effective(args, "next") is not None else 5,
                         horizon_days=30 if horizon is None else horizon)
    except ParseError as err:
        print("error: %s: %s" % (err.code, err.message), file=sys.stderr)
        return EXIT_BROKEN
    except ValueError as err:
        print("error: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    if _effective(args, "json"):
        payload = {
            "raw": args.expr, "dialect": expr.dialect, "tz": tz_name,
            "runs": [{"instant": r.instant.isoformat(),
                      "local": r.local.replace(tzinfo=None).isoformat(),
                      "fold_duplicate": r.fold_duplicate} for r in runs],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return EXIT_OK
    print("next fires of %r in %s:" % (args.expr, tz_name))
    for i, r in enumerate(runs, 1):
        note = "  (wall clock repeated: DST fold)" if r.fold_duplicate else ""
        print("  %d. UTC %s | local %s%s"
              % (i, r.instant.isoformat(),
                 r.local.replace(tzinfo=None).isoformat(), note))
    if not runs:
        print("  (no fires inside the horizon window)")
    return EXIT_OK


def cmd_explain(args) -> int:
    try:
        expr = parse(args.expr, dialect=_effective(args, "dialect") or "auto")
    except ParseError as err:
        print("error: %s: %s" % (err.code, err.message), file=sys.stderr)
        return EXIT_BROKEN
    print(explain(expr))
    print("dialect: %s | fields: %s"
          % (expr.dialect, ", ".join(expr.fields)))
    return EXIT_OK


def cmd_check(args) -> int:
    try:
        now = _parse_now(_effective(args, "now"))
        n_next = _effective(args, "next")
        report = audit_file(
            args.file,
            now=now,
            n_next=3 if n_next is None else n_next,
            horizon_days=_effective(args, "horizon"),
            tz_override=_effective(args, "tz"))
    except ValueError as err:
        print("error: %s" % err, file=sys.stderr)
        return EXIT_USAGE
    if _effective(args, "json"):
        out = render_json_multi(report)
    else:
        out = render_markdown_multi(report)
    if _effective(args, "out"):
        target = _effective(args, "out")
        if not target.lower().endswith((".md", ".json")):
            target += ".json" if _effective(args, "json") else ".md"
        try:
            _write_out(target, out)
        except (ValueError, OSError) as err:
            print("error: %s" % err, file=sys.stderr)
            return EXIT_USAGE
    print(out)
    if report.verdict == "BROKEN":
        return EXIT_BROKEN
    if report.verdict == "RISKY":
        return EXIT_RISKY
    return EXIT_OK


def cmd_demo(args) -> int:
    out = _effective(args, "out") or "demo-output"
    try:
        now = _parse_now(_effective(args, "now"))
        horizon = _effective(args, "horizon")
        return run_demo(out, now=now,
                        horizon_days=366 if horizon is None else horizon)
    except (ValueError, OSError) as err:
        print("error: %s" % err, file=sys.stderr)
        return EXIT_USAGE


def cmd_selfcheck(_args) -> int:
    return run_selfcheck()


def cmd_doctor(_args) -> int:
    import platform
    import zoneinfo
    zones = zoneinfo.available_timezones()
    print("cronscope %s" % __version__)
    print("python: %s" % platform.python_version())
    print("tz database: %d timezones available" % len(zones))
    print("runtime dependencies: none (standard library only)")
    if not zones:
        print("tz database appears empty; install tzdata", file=sys.stderr)
        return EXIT_BROKEN
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    root = _ScopeParser(
        prog="cronscope",
        description="See every cron fire before it happens: audit, "
                    "simulate and de-risk POSIX and Quartz schedules "
                    "in any timezone.")
    root.add_argument("--version", action="version",
                      version="cronscope " + __version__)
    _common(root, "root_")
    sub = root.add_subparsers(dest="command", metavar="COMMAND")

    p_audit = sub.add_parser("audit", help="full evidence-backed audit of one expression")
    p_audit.add_argument("expr", metavar="EXPR")
    _common(p_audit, "sub_")
    p_audit.set_defaults(func=cmd_audit)

    p_next = sub.add_parser("next", help="list the next fires with DST annotation")
    p_next.add_argument("expr", metavar="EXPR")
    _common(p_next, "sub_")
    p_next.set_defaults(func=cmd_next)

    p_expl = sub.add_parser("explain", help="one-paragraph human explanation")
    p_expl.add_argument("expr", metavar="EXPR")
    _common(p_expl, "sub_")
    p_expl.set_defaults(func=cmd_explain)

    p_check = sub.add_parser("check", help="audit a multi-job schedule file")
    p_check.add_argument("file", metavar="FILE")
    _common(p_check, "sub_")
    p_check.set_defaults(func=cmd_check)

    p_demo = sub.add_parser("demo", help="offline demo with planted problems")
    _common(p_demo, "sub_")
    p_demo.set_defaults(func=cmd_demo)

    p_self = sub.add_parser("selfcheck", help="offline engine invariant check")
    _common(p_self, "sub_")
    p_self.set_defaults(func=cmd_selfcheck)

    p_doc = sub.add_parser("doctor", help="environment and timezone database check")
    _common(p_doc, "sub_")
    p_doc.set_defaults(func=cmd_doctor)

    return root


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_USAGE
    return args.func(args)
