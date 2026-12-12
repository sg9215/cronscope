# CronScope multi-job audit

- File: `/home/z/my-project/cronscope/demo-output/demo-schedule.yaml`
- Default timezone: **Asia/Calcutta**
- Jobs: 8
- Verdict: **BROKEN**

| Job | Expression | TZ | Verdict | Findings |
|---|---|---|---|---|
| etl-nightly | `30 2 * * *` | Europe/Berlin | CAUTION | 2 |
| monthly-invoices | `0 9 31 * *` | Asia/Calcutta | CAUTION | 1 |
| quartz-refresh | `0 0 0/12 * * ?` | Asia/Calcutta | HEALTHY | 1 |
| morning-digest | `0 9 * * *` | Asia/Calcutta | HEALTHY | 0 |
| friday-13th | `0 9 13 * 5` | Asia/Calcutta | CAUTION | 2 |
| weekday-digest | `0 9 * * 1-5` | Asia/Calcutta | HEALTHY | 1 |
| leap-task | `0 3 29 2 *` | Asia/Calcutta | BROKEN | 2 |
| minute-cleanup | `* * * * *` | Asia/Calcutta | CAUTION | 1 |

## Cross-job findings (2)

- **S11** (warn): Jobs use mixed timezones. Evidence: timezones in use: Asia/Calcutta, Europe/Berlin. Fix: If jobs belong to one pipeline, align them on one timezone.
- **S10** (info): Jobs fire at the same instant. Evidence: first shared instant 2026-01-15T01:30:00+00:00 (UTC) between: * * * * *, 30 2 * * *. Fix: Stagger the minute fields (e.g. :00 vs :15) to smooth load.

## Per-job detail

# CronScope schedule audit

- Expression: `30 2 * * *`
- Dialect detected: **posix**
- Timezone: **Europe/Berlin**
- Meaning: At minute 30 past hour 2, on every day of the month, in every month, on every day of the week. POSIX/Vixie dialect.
- Verdict: **CAUTION**
- Volume: peak 1 fires/day, 366 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-15T01:30:00+00:00 | 2026-01-15T02:30:00 |  |
| 2 | 2026-01-16T01:30:00+00:00 | 2026-01-16T02:30:00 |  |
| 3 | 2026-01-17T01:30:00+00:00 | 2026-01-17T02:30:00 |  |

## Findings (2)

| Code | Severity | Finding |
|---|---|---|
| S03 | warn | DST spring-forward skips a scheduled fire |
| S04 | warn | DST fall-back can double-fire |

### S03 - DST spring-forward skips a scheduled fire (warn)

On the spring-forward day the wall clock jumps ahead; scheduled times inside the gap never occur. Depending on the scheduler the run is skipped or executed late (behaviours differ: Vixie cron skips, some platforms reschedule).

Evidence: 2026-03-29 02:30 in Europe/Berlin does not exist (gap window 02:00-03:00)
Fix: Schedule outside the gap window, or pin the job to UTC.

### S04 - DST fall-back can double-fire (warn)

On the fall-back day the wall clock repeats an hour; jobs scheduled inside the repeated window can run twice (this has bitten Kubernetes CronJob users).

Evidence: 2026-10-25 02:30 occurs twice in Europe/Berlin (fold window 02:00-03:00)
Fix: Make the job idempotent, or schedule outside the fold window, or pin to UTC.


# CronScope schedule audit

- Expression: `0 9 31 * *`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 9, on 31, in every month, on every day of the week. POSIX/Vixie dialect.
- Verdict: **CAUTION**
- Volume: peak 1 fires/day, 7 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-31T03:30:00+00:00 | 2026-01-31T09:00:00 |  |
| 2 | 2026-03-31T03:30:00+00:00 | 2026-03-31T09:00:00 |  |
| 3 | 2026-05-31T03:30:00+00:00 | 2026-05-31T09:00:00 |  |

## Findings (1)

| Code | Severity | Finding |
|---|---|---|
| S08 | warn | Day-of-month does not exist in some months |

### S08 - Day-of-month does not exist in some months (warn)

The schedule silently skips the months where the requested day does not exist (in any year).

Evidence: dom 31 never matches in: February, April, June, September, November (fires in 7 of 12 months)
Fix: If monthly cadence matters, add L (last day) or clamp the day.


# CronScope schedule audit

- Expression: `0 0 0/12 * * ?`
- Dialect detected: **quartz**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 0, 12 (every 12th from 0), at second 0, on every day of the month, in every month, on every day of the week. Quartz dialect.
- Verdict: **HEALTHY**
- Volume: peak 2 fires/day, 732 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-15T06:30:00+00:00 | 2026-01-15T12:00:00 |  |
| 2 | 2026-01-15T18:30:00+00:00 | 2026-01-16T00:00:00 |  |
| 3 | 2026-01-16T06:30:00+00:00 | 2026-01-16T12:00:00 |  |

## Findings (1)

| Code | Severity | Finding |
|---|---|---|
| S01 | info | Seconds granularity in use |

### S01 - Seconds granularity in use (info)

The expression carries a seconds field (Quartz 6/7-field form).

Evidence: Many 'cron' services - Vixie crontab, systemd timers, Kubernetes CronJob - only support minute granularity and reject seconds fields.
Fix: Confirm the target scheduler supports seconds, or drop the field.


# CronScope schedule audit

- Expression: `0 9 * * *`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 9, on every day of the month, in every month, on every day of the week. POSIX/Vixie dialect.
- Verdict: **HEALTHY**
- Volume: peak 1 fires/day, 366 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-15T03:30:00+00:00 | 2026-01-15T09:00:00 |  |
| 2 | 2026-01-16T03:30:00+00:00 | 2026-01-16T09:00:00 |  |
| 3 | 2026-01-17T03:30:00+00:00 | 2026-01-17T09:00:00 |  |

## Findings (0)

No findings - schedule looks clean for this horizon.


# CronScope schedule audit

- Expression: `0 9 13 * 5`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 9, on 13, in every month, on Friday. POSIX/Vixie dialect.
- Verdict: **CAUTION**
- Volume: peak 1 fires/day, 62 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-16T03:30:00+00:00 | 2026-01-16T09:00:00 |  |
| 2 | 2026-01-23T03:30:00+00:00 | 2026-01-23T09:00:00 |  |
| 3 | 2026-01-30T03:30:00+00:00 | 2026-01-30T09:00:00 |  |

## Findings (2)

| Code | Severity | Finding |
|---|---|---|
| S02 | warn | POSIX dom+dow use OR semantics |
| S07 | info | Numeric day-of-week is dialect-dependent |

### S02 - POSIX dom+dow use OR semantics (warn)

In Vixie cron, when BOTH day-of-month and day-of-week are restricted (and neither starts with '*'), the job fires when EITHER matches (OR), not both.

Evidence: raw: '0 9 13 * 5'
Fix: If you meant AND, split into separate schedules or restrict only one of the two fields.

### S07 - Numeric day-of-week is dialect-dependent (info)

The same numbers mean different weekdays in POSIX and Quartz.

Evidence: POSIX: 0/7=Sun 1=Mon..6=Sat; Quartz: 1=Sun..7=Sat. Your dow field: 5 (posix dialect)
Fix: Use weekday names (MON-FRI) to make the intent dialect-proof.


# CronScope schedule audit

- Expression: `0 9 * * 1-5`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 9, on every day of the month, in every month, on Monday, Tuesday, Wednesday, Thursday, Friday. POSIX/Vixie dialect.
- Verdict: **HEALTHY**
- Volume: peak 1 fires/day, 262 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-15T03:30:00+00:00 | 2026-01-15T09:00:00 |  |
| 2 | 2026-01-16T03:30:00+00:00 | 2026-01-16T09:00:00 |  |
| 3 | 2026-01-19T03:30:00+00:00 | 2026-01-19T09:00:00 |  |

## Findings (1)

| Code | Severity | Finding |
|---|---|---|
| S07 | info | Numeric day-of-week is dialect-dependent |

### S07 - Numeric day-of-week is dialect-dependent (info)

The same numbers mean different weekdays in POSIX and Quartz.

Evidence: POSIX: 0/7=Sun 1=Mon..6=Sat; Quartz: 1=Sun..7=Sat. Your dow field: 1-5 (posix dialect)
Fix: Use weekday names (MON-FRI) to make the intent dialect-proof.


# CronScope schedule audit

- Expression: `0 3 29 2 *`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At minute 0 past hour 3, on 29, in February, on every day of the week. POSIX/Vixie dialect.
- Verdict: **BROKEN**

## Findings (2)

| Code | Severity | Finding |
|---|---|---|
| S09 | high | Schedule never fires in the horizon window |
| S12 | info | Fires only on Feb 29 |

### S09 - Schedule never fires in the horizon window (high)

Zero matching wall-clock moments were found between 2026-01-15 and 2027-01-15 (inclusive) - the job will not run at all.

Evidence: total fires in 366-day horizon: 0
Fix: Re-check day-of-month, month and year fields.

### S12 - Fires only on Feb 29 (info)

This schedule matches only 29 February - it fires once every four years (2028, 2032, ...), skipping century years not divisible by 400 (2100).

Evidence: raw: '0 3 29 2 *'
Fix: Confirm the four-year cadence is intentional.


# CronScope schedule audit

- Expression: `* * * * *`
- Dialect detected: **posix**
- Timezone: **Asia/Calcutta**
- Meaning: At every minute, on every day of the month, in every month, on every day of the week. POSIX/Vixie dialect.
- Verdict: **CAUTION**
- Volume: peak 1440 fires/day, 527040 fires in the audit horizon

## Next fires

| # | UTC instant | Local wall clock | Note |
|---|---|---|---|
| 1 | 2026-01-15T00:00:00+00:00 | 2026-01-15T05:30:00 |  |
| 2 | 2026-01-15T00:01:00+00:00 | 2026-01-15T05:31:00 |  |
| 3 | 2026-01-15T00:02:00+00:00 | 2026-01-15T05:32:00 |  |

## Findings (1)

| Code | Severity | Finding |
|---|---|---|
| S05 | warn | Very high fire frequency |

### S05 - Very high fire frequency (warn)

The schedule can fire every minute of the day.

Evidence: peak 1440 fires/day (>= 1440)
Fix: Confirm the workload is meant to run continuously; consider long-lived workers instead of cron.

