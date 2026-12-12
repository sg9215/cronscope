# Changelog

All notable changes to this project are documented here. The format
follows Keep a Changelog and the project uses semantic versioning.

## [1.0.0] - 2026-12-13

### Added

- Dual-dialect parser (POSIX/Vixie 5-field, Quartz 6/7-field) with a
  hand-written scanner: no eval, no regex, hard input caps, precise
  P01-P08 error codes.
- DST-exact simulator: next-N fires in any IANA timezone, minute
  alignment for minute-granularity jobs, fold (double-fire)
  annotation; gap/fold classification of wall-clock times.
- Evidence-backed audit with finding codes S01-S13 (seconds
  portability, dom/dow semantics, DST gaps and folds, frequency,
  missing timezone, numeric dow ambiguity, short-month dom, never-fires,
  overlap/duplicate jobs, mixed timezones, leap-day-only, Quartz `?`
  convention) and verdicts HEALTHY / CAUTION / RISKY / BROKEN.
- Multi-job schedule files (strict YAML subset): per-job audits plus
  cross-job overlap and timezone-mixing findings.
- Human explanations of expressions (`explain`), markdown and JSON
  reports, exit codes 0/1/2 for CI gates.
- Offline demo on a fictional 8-job ops fleet with planted problems
  (DST trap, short-month dom, Quartz dialect confusion, POSIX OR
  semantics, overlap, leap-day-only, every-minute job).
- `selfcheck` with 16 engine invariants including a source scan that
  fails if network or eval primitives appear; `doctor` environment
  check.
- 189 tests including an adversarial security suite (caps, control
  characters, injection-shaped inputs, invalid timezones, fuzzed
  expressions, path safety), all offline and deterministic via frozen
  clocks.

### Fixed (pre-release hardening)

- Legacy IANA timezone names (Asia/Calcutta, Europe/Kiev, US/Pacific,
  ~50 common backward-file spellings) resolve via a built-in alias
  table; slim tzdata installations (including GitHub Actions runners)
  omit those links, which broke resolution on CI.
- Markdown report escaping: hostile expressions cannot break out of
  code spans or table cells; multi-job reports now include job names.
- `--now` accepts Z-suffixed ISO timestamps on Python 3.10 as well
  (`fromisoformat` gained 'Z' support only in 3.11).
