# Finding codes

Every finding has a stable code, severity (`info` < `warn` < `high`),
title, detail, computed evidence and a suggested fix. Codes are part of
the public interface - never renumber them.

Verdict rules: **BROKEN** = parse failure (P-codes) or a schedule that
never fires in the horizon (S09). **RISKY** = any `high` finding.
**CAUTION** = any `warn`. **HEALTHY** = clean.

## Schedule findings (S01-S13)

| Code | Severity | Meaning |
|---|---|---|
| S01 | info | Seconds field present (Quartz 6/7-field form). Many schedulers only support minute granularity. |
| S02 | warn | POSIX (Vixie) dom+dow both restricted: fires on EITHER match (OR). Does not apply to `*/N`-style fields (those are plain bitsets, ANDed). |
| S03 | warn | DST spring-forward gap: the scheduled wall time does not exist on a transition day; the run is skipped or delayed depending on the scheduler. Evidence names the exact date and gap window. |
| S04 | warn | DST fall-back fold: the scheduled wall time occurs twice on a transition day; the job can really run twice (documented Kubernetes CronJob behaviour). |
| S05 | info ≥ 288/day, warn ≥ 1440/day | High fire frequency at peak. |
| S06 | info | No explicit timezone given; UTC assumed. |
| S07 | info | Numeric day-of-week is dialect-dependent (POSIX 0/7=Sun 1=Mon..; Quartz 1=Sun..7=Sat). Use names to be dialect-proof. |
| S08 | warn | Day-of-month does not exist in some months (e.g. 31 in February); the schedule silently skips those months. Evidence lists them. |
| S09 | high | Schedule never fires inside the horizon window (e.g. `0 0 31 2 *`). Verdict becomes BROKEN. |
| S10 | info/warn | Jobs fire at the same instant (info) or are exact duplicates (warn) in a multi-job file. |
| S11 | warn | Jobs in one file use mixed timezones. |
| S12 | info | Schedule matches only 29 February - fires once every four years. |
| S13 | info/warn | Strict-Quartz day-field convention: dom/dow both restricted or both `?` (warn, strict engines reject); one day field `*` next to a value in the other (info, `?` is the portable spelling). |

## Parse errors (P01-P08)

| Code | Meaning |
|---|---|
| P01 | Unsupported token for this dialect/field (e.g. `?` in POSIX). |
| P02 | Bad range (start > end). Wrapping ranges are not supported - list values instead. |
| P03 | Value out of range for the field. |
| P04 | Wrong number of fields for the dialect. |
| P05 | Empty list atom / no usable values. |
| P06 | Invalid step. |
| P07 | Input exceeds caps (expression ≤ 120 chars, ≤ 40 atoms per field, step ≤ 1000). |
| P08 | Unknown name token (JAN-DEC, SUN-SAT). |

Parse failures are reported as a `high` finding plus a `BROKEN` verdict;
the audit never crashes on bad input.
