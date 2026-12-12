"""Human-readable explanations of parsed cron expressions."""

from __future__ import annotations

from typing import List

from .dialect import POSIX
from .parser import CronExpr, Special

_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")
_DOW_POSIX = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday",
              "Friday", "Saturday")          # index = POSIX number 0-6
_DOW_QUARTZ = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday",
               "Friday", "Saturday")          # index = Quartz number - 1

_ORDINALS = {1: "st", 2: "nd", 3: "rd", 21: "st", 22: "nd", 23: "rd",
             31: "st"}


def _ordinal(n: int) -> str:
    return "%d%s" % (n, _ORDINALS.get(n, "th"))


def _nums_summary(field) -> str:
    nums = field.numbers
    if not nums:
        return ""
    if len(nums) > 8:
        shown = ", ".join(str(n) for n in nums[:8])
        return "%s, ... (%d values)" % (shown, len(nums))
    return ", ".join(str(n) for n in nums)


def _vals(expr: CronExpr, name: str) -> str:
    """Rendered value list for a non-star field."""
    f = expr.field(name)
    parts: List[str] = []
    for sp in f.specials:
        parts.append(_describe_special(sp))
    if f.numbers:
        if name == "month":
            vals = ", ".join(_MONTHS[n - 1] for n in f.numbers)
        elif name == "dow":
            if expr.dialect == POSIX:
                vals = ", ".join(_DOW_POSIX[n] for n in f.numbers)
            else:
                vals = ", ".join(_DOW_QUARTZ[n - 1] for n in f.numbers)
        else:
            vals = _nums_summary(f)
        if f.has_step and len(f.numbers) > 1:
            vals += " (every %dth from %d)" % (
                f.numbers[1] - f.numbers[0], f.numbers[0])
        parts.append(vals)
    return " ".join(parts)


def _describe_special(sp: Special) -> str:
    if sp.kind == "L":
        return "the last day of the month"
    if sp.kind == "L-n":
        return "%d day(s) before the last day of the month" % sp.a
    if sp.kind == "LW":
        return "the last weekday (Mon-Fri) of the month"
    if sp.kind == "W":
        return "the weekday nearest to day %d" % sp.a
    if sp.kind == "NTH":
        wd = _DOW_QUARTZ[sp.a - 1] if 1 <= sp.a <= 7 else str(sp.a)
        return "the %s %s of the month" % (_ordinal(sp.b), wd)
    return sp.kind


def explain(expr: CronExpr) -> str:
    """One-paragraph human description of the schedule."""
    minute = expr.field("minute")
    hour = expr.field("hour")

    if minute.star and hour.star:
        opening = "At every minute"
    elif hour.star:
        opening = "At minute %s past every hour" % _vals(expr, "minute")
    elif minute.star:
        opening = "At every minute past hour %s" % _vals(expr, "hour")
    else:
        opening = "At minute %s past hour %s" % (
            _vals(expr, "minute"), _vals(expr, "hour"))

    bits = [opening]
    if "second" in expr.fields:
        sec = expr.field("second")
        bits.append("at second %s" % ("every second" if sec.star
                                      else _vals(expr, "second")))
    bits.append("on %s" % ("every day of the month" if expr.field("dom").star
                           else _vals(expr, "dom")))
    bits.append("in %s" % ("every month" if expr.field("month").star
                           else _vals(expr, "month")))
    bits.append("on %s" % ("every day of the week" if expr.field("dow").star
                           else _vals(expr, "dow")))
    if "year" in expr.fields:
        yr = expr.field("year")
        bits.append("in %s" % ("every year" if yr.star else _vals(expr, "year")))

    sentence = ", ".join(b for b in bits if b)
    dialect_note = "Quartz" if expr.dialect != POSIX else "POSIX/Vixie"
    return "%s. %s dialect." % (sentence[0].upper() + sentence[1:], dialect_note)
