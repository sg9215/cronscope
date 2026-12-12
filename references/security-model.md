# Security model

CronScope is an offline auditor. This document states exactly what it
can and cannot do, and which invariants are enforced in code and
covered by tests (`tests/test_security.py`).

## Capabilities

- Reads: cron expression strings, one schedule file passed explicitly
  on the command line, and the operating system IANA timezone database
  (via the standard library `zoneinfo`).
- Writes: only the report path(s) the user passes via `--out`, or the
  demo output directory. Nothing else on disk is touched.

## Non-capabilities (enforced)

- No network. No `socket`, `urllib`, `http` or `requests` imports
  anywhere in the engine; `selfcheck` scans the package source for
  these tokens and fails if one appears.
- No code execution. Expressions are parsed by a hand-written scanner;
  there is no `eval`, `exec` or `__import__` anywhere, and no regular
  expressions are driven by user input.
- No scheduler mutation. CronScope never edits crontabs, Kubernetes
  manifests, systemd units or any other scheduler state.
- No secrets. The tool reads no credential files and emits no secrets.

## Input handling

| Surface | Cap | Behaviour on violation |
|---|---|---|
| Expression length | 120 chars | `P07` parse error |
| Atoms per field | 40 | `P07` |
| Step denominator | 1000 | `P06` (a step token longer than 4 digits is `P01`) |
| Next-runs request | 1000 | silently clamped |
| Audit horizon | 366 days | silently clamped |
| Schedule file size | 64 KB | `ScheduleError` |
| Jobs per file | 50 | `ScheduleError` |
| Timezone name | 64 chars, no `/` or `..`, must exist in the IANA database | `ValueError` |

Adversarial inputs (control characters, huge lists, unicode, injection
attempts like `__import__('os')`, fuzzed garbage) never crash the CLI:
they surface as `P01`-`P08` findings and a `BROKEN` verdict. A
deterministic fuzz test (seeded, 500 random expressions) asserts this.

## Path safety

`--out` paths are resolved to absolute form; empty paths and the
filesystem root are refused; parent directories are created as needed.
The demo refuses an `--out` that is the filesystem root or an existing
file. Timezone names cannot traverse the filesystem because `zoneinfo`
keys are validated against the installed database.

## Determinism

With `--now` frozen, every output (fire times, findings, verdicts,
report bytes) is deterministic given the same timezone database version.
This makes reports reproducible and diffable in CI.
