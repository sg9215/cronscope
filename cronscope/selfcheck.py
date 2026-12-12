"""Offline engine self-check: invariants that must always hold.

No network, no accounts, no writes. Exits non-zero on any failure.
"""

from __future__ import annotations

import datetime as _dt
import os
import sys

from .audit import audit_expression, resolve_tz
from .dialect import MAX_EXPR_LEN
from .explain import explain
from .parser import ParseError, parse
from .simulate import UTC, classify_local, next_runs


def _check(results: list, ok: bool, label: str) -> None:
    results.append((ok, label))


def run_selfcheck() -> int:
    results = []

    # 1. parsing invariants
    e = parse("*/10 * * * *")
    _check(results, e.dialect == "posix", "posix dialect detected for 5-field")
    _check(results, len(e.field("minute").numbers) == 6,
           "*/10 minute set has 6 values")
    q = parse("0 0 12 ? * 6#3")
    _check(results, q.dialect == "quartz", "quartz dialect detected for 6-field")
    _check(results, q.field("dow").specials[0].kind == "NTH",
           "6#3 parsed as NTH special")

    # 2. known next runs (fixed clock, deterministic)
    now = _dt.datetime(2026, 1, 15, 10, 7, 30, tzinfo=UTC)
    tz, _ = resolve_tz("Asia/Calcutta")
    runs = next_runs(parse("*/15 * * * *"), tz, now=now, n=3)
    locals_ = [r.local.replace(tzinfo=None) for r in runs]
    _check(results, locals_[0] == _dt.datetime(2026, 1, 15, 15, 45),
           "next */15 run in Calcutta is 15:45 local (10:45 UTC)")
    _check(results, locals_[1] == _dt.datetime(2026, 1, 15, 16, 0),
           "second */15 run is 16:00 local")

    # 3. DST classification (Europe/Berlin, 2026 transitions)
    berlin, _ = resolve_tz("Europe/Berlin")
    gap = classify_local(_dt.datetime(2026, 3, 29, 2, 30), berlin)
    fold = classify_local(_dt.datetime(2026, 10, 25, 2, 30), berlin)
    _check(results, gap == "gap", "Berlin 2026-03-29 02:30 is a spring-forward gap")
    _check(results, fold == "fold", "Berlin 2026-10-25 02:30 is a fall-back fold")

    # 4. audit verdicts
    broken = audit_expression("0 0 31 2 *", tz_name="UTC", now=now,
                              horizon_days=366)
    _check(results, broken.verdict == "BROKEN" and broken.ok and
           any(f.code == "S09" for f in broken.findings),
           "'0 0 31 2 *' parses and never fires -> BROKEN via S09")
    risky = audit_expression("30 2 * * *", tz_name="Europe/Berlin", now=now,
                             horizon_days=366)
    _check(results, any(f.code == "S03" for f in risky.findings) and
           any(f.code == "S04" for f in risky.findings),
           "Berlin nightly 02:30 triggers S03 (gap) and S04 (fold)")
    healthy = audit_expression("0 12 15 6 *", tz_name="UTC", now=now,
                               horizon_days=366)
    _check(results, healthy.verdict in ("HEALTHY", "CAUTION"),
           "clean yearly schedule verdicts HEALTHY/CAUTION")

    # 5. caps enforced
    try:
        parse("a" * (MAX_EXPR_LEN + 1))
        _check(results, False, "oversized expression must fail")
    except ParseError as err:
        _check(results, err.code == "P07", "oversized expression -> P07")

    # 6. timezone traversal rejected
    try:
        resolve_tz("/etc/passwd")
        _check(results, False, "path-like tz must be rejected")
    except ValueError:
        _check(results, True, "path-like tz rejected")
    try:
        resolve_tz("No/Such/Zone")
        _check(results, False, "unknown tz must be rejected")
    except Exception:  # noqa: BLE001 - ZoneInfoNotFoundError subclasses KeyError
        _check(results, True, "unknown tz rejected")

    # 6b. legacy tz aliases resolve (slim tzdata omits backward links)
    tz_a, _ = resolve_tz("Asia/Calcutta")
    probe = _dt.datetime(2026, 1, 15, 12, 0, tzinfo=tz_a)
    _check(results, probe.utcoffset() == _dt.timedelta(hours=5, minutes=30),
           "legacy tz alias Asia/Calcutta resolves to +05:30")

    # 7. no network imports in the engine (selfcheck.py excluded: it
    # contains the banned-token literals themselves)
    engine_dir = os.path.dirname(os.path.abspath(__file__))
    banned = ("import socket", "import urllib", "import http", "import requests",
              "import subprocess", "eval(", "exec(", "__import__")
    violations = []
    for fname in sorted(os.listdir(engine_dir)):
        if not fname.endswith(".py") or fname == "selfcheck.py":
            continue
        with open(os.path.join(engine_dir, fname), encoding="utf-8") as fh:
            body = fh.read()
        for token in banned:
            if token in body:
                violations.append("%s contains %r" % (fname, token))
    _check(results, not violations,
           "engine modules contain no network/eval primitives" +
           ("; VIOLATIONS: " + "; ".join(violations) if violations else ""))

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print("  %s %s" % ("PASS" if ok else "FAIL", label))
    if failed:
        print("selfcheck: %d/%d FAILED" % (len(failed), len(results)),
              file=sys.stderr)
        return 1
    print("selfcheck: %d/%d PASS" % (len(results), len(results)))
    return 0
