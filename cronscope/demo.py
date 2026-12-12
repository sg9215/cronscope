"""Offline demo: a fictional ops schedule with planted problems.

Runs the whole pipeline - parse, simulate, audit, multi-job checks,
markdown + JSON reports - with zero network and zero accounts, on a
clearly fictional fleet ("Orion Analytics nightly ops").
"""

from __future__ import annotations

import os
import sys

DEMO_SCHEDULE = """\
# Orion Analytics nightly ops (fictional demo fleet)
timezone: Asia/Calcutta
horizon_days: 366
jobs:
  - name: etl-nightly
    expr: "30 2 * * *"
    tz: Europe/Berlin
  - name: monthly-invoices
    expr: "0 9 31 * *"
    tz: Asia/Calcutta
  - name: quartz-refresh
    expr: "0 0 0/12 * * ?"
    tz: Asia/Calcutta
  - name: morning-digest
    expr: "0 9 * * *"
    tz: Asia/Calcutta
  - name: friday-13th
    expr: "0 9 13 * 5"
    tz: Asia/Calcutta
  - name: weekday-digest
    expr: "0 9 * * 1-5"
    tz: Asia/Calcutta
  - name: leap-task
    expr: "0 3 29 2 *"
    tz: Asia/Calcutta
  - name: minute-cleanup
    expr: "* * * * *"
    tz: Asia/Calcutta
"""


def run_demo(out_dir: str = "demo-output", now=None, horizon_days: int = 366) -> int:
    from .audit import audit_expression
    from .multijob import audit_file
    from .report import (render_json_multi, render_markdown,
                         render_markdown_multi)

    root = os.path.abspath(out_dir)
    if root in ("/", "") or root == os.path.abspath(os.sep):
        print("refusing unsafe --out path", file=sys.stderr)
        return 3
    if os.path.isfile(root):
        print("--out points to an existing file, expected a directory",
              file=sys.stderr)
        return 3
    os.makedirs(root, exist_ok=True)

    sched_path = os.path.join(root, "demo-schedule.yaml")
    with open(sched_path, "w", encoding="utf-8") as fh:
        fh.write(DEMO_SCHEDULE)

    report = audit_file(sched_path, now=now, horizon_days=horizon_days)
    md_path = os.path.join(root, "demo-report.md")
    json_path = os.path.join(root, "demo-report.json")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(render_markdown_multi(report))
    with open(json_path, "w", encoding="utf-8") as fh:
        fh.write(render_json_multi(report))

    # A single-expression showcase with DST evidence
    single = audit_expression("30 2 * * *", tz_name="Europe/Berlin",
                              now=now, horizon_days=horizon_days)
    with open(os.path.join(root, "demo-single-dst.md"), "w",
              encoding="utf-8") as fh:
        fh.write(render_markdown(single))

    codes = sorted({f.code for j in report.jobs for f in j.findings} |
                   {f.code for f in report.findings})
    print("demo wrote: %s" % root)
    print("jobs audited: %d | verdict: %s" % (len(report.jobs), report.verdict))
    if codes:
        print("finding codes triggered: %s" % ", ".join(codes))
    else:
        print("no findings")
    return 0
