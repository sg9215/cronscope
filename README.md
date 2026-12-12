<p align="center">
  <img src="assets/banner.png" alt="CronScope" width="880">
</p>

# CronScope

**See every cron fire before it happens.**

CronScope is an offline cron schedule auditor for AI agents: it parses
POSIX (Vixie) and Quartz dialects, simulates the next fires in any IANA
timezone with exact daylight-saving classification, and emits an
evidence-backed audit - 21 finding codes, a verdict, markdown + JSON
reports. Zero runtime dependencies; every fire time, gap window and
count in a report is computed by the tested engine, never guessed.

[![CI](https://github.com/sg9215/cronscope/actions/workflows/ci.yml/badge.svg)](https://github.com/sg9215/cronscope/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-success)](cronscope)
[![Tests](https://img.shields.io/badge/tests-186-brightgreen)](tests/)

## Why it is different

Most cron tools explain syntax. CronScope audits *behaviour* - the way
the schedule will actually unfold on a machine in a named timezone:

- **Dialect-aware.** The same digits mean different weekdays in POSIX
  and Quartz (`1` = Monday vs Sunday), 5 fields vs 6, `?` conventions,
  `L`/`W`/`#` specials. CronScope auto-detects the dialect, states it
  in every report, and flags the ambiguity (S07) when numeric
  day-of-week could bite.
- **DST-exact.** Spring-forward gaps and fall-back folds are
  classified wall-clock by wall-clock via `zoneinfo`. A Berlin job at
  02:30 gets the exact skipped date (2026-03-29, S03) and the exact
  double-fire date (2026-10-25, S04) as evidence - the bug class that
  silently eats nightly jobs once a year.
- **Semantics, not vibes.** POSIX dom+dow OR semantics, short-month
  day-of-month (S08), leap-day-only schedules (S12), never-firing
  expressions (S09) - each finding carries computed evidence and a
  suggested fix, and every claim is reproducible with `--now`.
- **Agent-native.** A `SKILL.md` teaches an agent when and how to run
  each command; `audit`/`check` exit codes (0/1/2) make schedules a CI
  gate; `--json` reports are stable and diffable.
- **Hardened by construction.** Hand-written parser - no `eval`, no
  user-driven regex, no network, hard input caps, path-safe outputs.
  `selfcheck` fails the build if a network or exec primitive ever
  appears in the engine.

## What it does

| Command | What it does |
|---|---|
| `audit "EXPR"` | Full audit: meaning, next fires, findings, verdict. Exit code = verdict |
| `next "EXPR"` | The next N fire instants in the timezone, DST folds annotated |
| `explain "EXPR"` | One-paragraph human translation + detected dialect |
| `check FILE` | Multi-job schedule file: overlaps (S10), mixed timezones (S11), per-job verdicts |
| `demo` | Offline demo: a fictional 8-job fleet with planted problems |
| `selfcheck` | 15 engine invariants, all offline |
| `doctor` | Version, Python, timezone database health |

Global flags (`--tz`, `--dialect`, `--now`, `--next`, `--horizon-days`,
`--json`, `--out`) work before or after any subcommand.

## Install

```bash
git clone https://github.com/sg9215/cronscope
cd cronscope
python3 scripts/cronscope.py doctor      # tz database + version
python3 scripts/cronscope.py selfcheck   # 15 invariants, all offline
```

No runtime dependencies - Python 3.10+ standard library only
(`zoneinfo`; on Windows add `tzdata` via pip if your Python lacks the
IANA database).

## Quick start

```bash
# 0. explore offline - a fictional ops fleet with planted problems:
python3 scripts/cronscope.py demo --out demo-output

# 1. explain an expression:
python3 scripts/cronscope.py explain "0 0 12 ? * 6#3"

# 2. audit a schedule for a Berlin nightly 02:30 job (classic DST trap):
python3 scripts/cronscope.py audit "30 2 * * *" --tz Europe/Berlin

# 3. predict fires in your timezone:
python3 scripts/cronscope.py next "*/15 * * * *" --tz Asia/Calcutta --next 5

# 4. review a whole schedule file:
python3 scripts/cronscope.py check examples/demo-schedule.yaml

# 5. machine-readable + saved report:
python3 scripts/cronscope.py audit "0 9 * * 1-5" --tz Asia/Calcutta \
    --json --out report.json
```

## Verdicts and finding codes

`audit`/`check` grade every schedule: **HEALTHY**, **CAUTION** (warn
findings), **RISKY** (high findings), **BROKEN** (parse failure or a
schedule that never fires). 21 stable codes are documented in
[references/finding-codes.md](references/finding-codes.md): S01-S13
schedule findings, P01-P08 parse errors. Highlights:

| Code | Severity | Meaning |
|---|---|---|
| S03 | warn | DST spring-forward gap - the fire does not exist that day |
| S04 | warn | DST fall-back fold - the job can really run twice |
| S02 | warn | POSIX dom+dow OR semantics / strict-Quartz `?` violations |
| S08 | warn | Day-of-month missing in some months (silent month skips) |
| S09 | high | Schedule never fires in the horizon (verdict BROKEN) |
| S07 | info | Numeric day-of-week is dialect-dependent |

## Safety model

Offline, read-only, zero-dependency. No `eval`/`exec`, no network
imports (enforced by `selfcheck`), no scheduler mutation, hard input
caps, path-safe `--out` handling, IANA-validated timezone names. Full
details in [references/security-model.md](references/security-model.md)
and [SECURITY.md](SECURITY.md).

## Docs

- [SKILL.md](SKILL.md) - the agent-facing manual (when to run what)
- [references/dialect-guide.md](references/dialect-guide.md) - POSIX vs Quartz field guide
- [references/finding-codes.md](references/finding-codes.md) - all 21 codes
- [references/security-model.md](references/security-model.md) - guarantees and caps
- [examples/sample-report.md](examples/sample-report.md) - deterministic demo report
- [CHANGELOG.md](CHANGELOG.md) - release history

## License

MIT - see [LICENSE](LICENSE).
