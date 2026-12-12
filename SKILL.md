---
name: cronscope
version: 1.0.0
description: Use when the user creates, edits, debugs or reviews cron schedules or scheduled jobs - auditing cron expressions in POSIX (Vixie) or Quartz dialect, predicting the next fire times in a named timezone, checking daylight-saving-time gaps and double-fires, reviewing a multi-job schedule file for overlaps and timezone mixing, or explaining what a cron expression actually means. Triggers include "audit this cron", "when does this cron run", "why does my job skip or run twice", "cron expression explained", "is my schedule DST safe", "review my crontab/schedule file", "what time does this fire in Asia/Calcutta". Pure offline auditor - it never edits crontabs, Kubernetes manifests or any scheduler, and every fire time and finding comes from the tested engine with evidence, never from guesswork.
---

# CronScope

See every cron fire before it happens. CronScope parses POSIX (Vixie,
5-field) and Quartz (6/7-field) cron expressions, simulates the next
fires in any IANA timezone with exact daylight-saving classification,
and emits an evidence-backed audit with finding codes and a verdict.

## Non-negotiable rules (read first)

1. **Read-only auditor.** CronScope never edits a crontab, a Kubernetes
   CronJob, a systemd timer or any other scheduler. Findings are advice
   for the human; applying them is always a separate, explicit action.
2. **Every claim is computed.** Fire times, DST gaps, overlap instants
   and volumes come from the engine. Never invent or approximate fire
   times, and never quote a number that is not in the report.
3. **Timezone intent must be explicit.** If the user has not said which
   timezone a job runs in, surface finding S06 (UTC assumed) and ask -
   do not silently pick one for them.
4. **Dialect before blame.** The same expression means different things
   in POSIX and Quartz (day-of-week numbering, seconds field, `?`).
   Report the detected dialect and verify it against the target
   scheduler before recommending fixes.
5. **Advisory, not verdicts on people.** Verdicts (HEALTHY / CAUTION /
   RISKY / BROKEN) grade the schedule, not the operator. Never present
   a finding as proof that an incident happened; it is a risk computed
   from the expression plus timezone data.

## Setup (once)

```
# zero runtime dependencies - pure Python 3.10+ standard library
python3 scripts/cronscope.py doctor      # tz database + version check
python3 scripts/cronscope.py selfcheck   # 16 engine invariants
```

Optional: `pip install pytest` only for the test suite (development).

## Commands

Run everything via `python3 scripts/cronscope.py` (or `cronscope` after
installing on PATH). Global flags `--tz --dialect --now --next
--horizon-days --json --out` work before OR after the subcommand.

| Command | What it does |
|---|---|
| `audit "EXPR"` | Full evidence-backed audit: meaning, next fires, findings, verdict. Exit code = verdict (0 ok / 1 RISKY / 2 BROKEN) |
| `next "EXPR"` | List the next N fire instants in the timezone, DST fold annotated |
| `explain "EXPR"` | One-paragraph human translation + detected dialect |
| `check FILE` | Audit a multi-job YAML schedule file; adds cross-job findings S10 (overlap/duplicate) and S11 (mixed timezones) |
| `demo` | Offline demo on a fictional 8-job fleet with planted problems |
| `selfcheck` | 16 engine invariants, all offline |
| `doctor` | Version, Python, tz database health |

Flags that matter:
- `--tz Asia/Calcutta` - IANA zone the schedule runs in (default UTC, flagged S06)
- `--dialect posix|quartz|auto` - force or detect the dialect
- `--now 2026-01-15T00:00:00Z` - freeze the clock (tests, reproducible demos)
- `--next 10` - more fire predictions (cap 1000)
- `--horizon-days 366` - audit window (cap 366)
- `--json` / `--out report.md` - machine-readable output / save report

## Workflow recipes

**A. "Why did my job skip/double-run?"** Run `audit` with the user's
expression and timezone. S03 (spring-forward gap) and S04 (fall-back
fold) findings carry the exact date and wall-clock window as evidence -
show them, then propose the fix from the finding (move the time, pin to
UTC, or make the job idempotent). Never claim an incident occurred;
present computed risk only.

**B. "Review this crontab / schedule file"** Save the jobs to the
schedule-file shape (see `examples/demo-schedule.yaml`) and run `check`.
Report cross-job findings first (S10 overlap, S11 mixed timezones), then
per-job verdicts. A BROKEN job (unreachable schedule, S09) is the top
priority to surface.

**C. "When will this fire?"** Use `next` with the explicit timezone.
If the user expected a different hour, the mismatch itself is diagnostic:
re-run `explain` and compare dialects (S07 numeric day-of-week
ambiguity is the classic cause).

**D. CI gate.** `audit`/`check` exit codes (0/1/2) make schedules
testable in CI: treat exit 2 as a build failure, exit 1 as a warning.
`explain`/`next` exit 2 when the expression cannot be parsed; exit 3
always means usage error (bad flag, unknown timezone, unsafe --out).

## Interpreting findings

Codes are documented in `references/finding-codes.md` (S01-S13 schedule
findings, P01-P08 parse errors). Severity order: high > warn > info.
Verdict rules: BROKEN = parse failure or never fires (S09); RISKY = any
high finding; CAUTION = any warn; HEALTHY = clean. Present at most the
top three findings in conversation; link the full report for the rest.

## Safety and limits

Offline, standard-library only, no eval/exec, no network, no shell.
Input caps: expression ≤ 120 chars, ≤ 40 atoms/field, next-runs ≤ 1000,
horizon ≤ 366 days, schedule files ≤ 64 KB and ≤ 50 jobs. Timezones are
resolved against the IANA database only - path-like names are rejected.
The simulator models wall-clock semantics via `zoneinfo` with fold/gap
classification; scheduler-specific behaviours (Vixie skips gap fires,
Kubernetes may double-fire folds) are named in finding text, not
simulated per-product.
