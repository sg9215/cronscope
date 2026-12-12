# POSIX vs Quartz: the dialect field guide

The same words mean different things. CronScope auto-detects the
dialect, shows its choice in every report, and lets you force one with
`--dialect`. When in doubt, verify against the target scheduler before
applying any fix.

## Structure

| | POSIX (Vixie crontab) | Quartz Scheduler |
|---|---|---|
| Fields | 5: min hour dom month dow | 6 or 7: sec min hour dom month dow [year] |
| Seconds | not supported | first field |
| Placeholder | none - use `*` | `?` in dom or dow (strictly one of the two) |
| dom specials | none | `L` last day, `L-3` last minus 3, `LW` last weekday, `15W` nearest weekday to the 15th |
| dow specials | none | `6#3` = third Friday |
| Year field | no | optional 7th field |

## Day-of-week numbering - the classic trap

| Number | POSIX | Quartz |
|---|---|---|
| 0 | Sunday | (invalid) |
| 1 | **Monday** | **Sunday** |
| 5 | Friday | Thursday |
| 6 | Saturday | Friday |
| 7 | Sunday (alias of 0) | Saturday |

`0 9 * * 1` in POSIX is Monday 9:00. The same digits in Quartz are
Sunday 9:00. CronScope finding **S07** fires whenever numeric dow
tokens are used and suggests weekday names (`MON-FRI`) as the
dialect-proof spelling.

## dom + dow combination semantics

- POSIX: if BOTH dom and dow are restricted, Vixie cron fires when
  **EITHER** matches (OR). `0 9 13 * 5` = 9:00 on the 13th **or** any
  Friday - a common surprise (finding **S02**).
- Quartz: dom and dow are ANDed, and strict engines require one of the
  two fields to be `?`. Both restricted, or both `?`, may be rejected
  outright by strict engines (finding **S13**).

## Steps are portable, lists with `?` are not

`0/12` in the hour field means "starting at 0, every 12 hours" in both
dialects. `?`, `L`, `W` and `#` are Quartz-only tokens: using them in a
POSIX field is a `P01` parse error with a hint to add `--dialect quartz`
- or to remove them when the target really is a Vixie crontab.
Detection only treats a token as Quartz-shaped when the WHOLE token is
`?`, `L`, `LW`, `L-n`, `nW` or contains `#` - so classic name-using
crontabs like `0 12 * * WED` or `0 0 1 JUL *` stay POSIX. A field like
`*/2` that starts with `*` is a plain bitset constraint in Vixie cron
(cronie's DOM_STAR/DOW_STAR rule): the dom+dow OR quirk applies only
when both fields carry real constraints.

## What CronScope does with them

| Input | Detection | Result |
|---|---|---|
| `*/10 * * * *` | posix | minute set 0,10,...,50 |
| `0 0 12 ? * 6#3` | quartz | 12:00 on the 3rd Friday |
| `30 2 * * *` (Europe/Berlin) | posix | S03 + S04 at the 2026 transitions |
| `0 9 * * 1-5` in a 5-field file | posix | numeric dow -> S07 info |
| `0 0 12 15 * *` forced posix | - | `P04` field-count error with hint |
