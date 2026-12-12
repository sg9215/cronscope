"""Hand-rolled cron expression parser (no eval, no regex, no recursion).

The parser is deliberately conservative and capped: it accepts the
POSIX (Vixie) 5-field dialect and the Quartz 6/7-field dialect, and
turns every other input into a precise ParseError with a code.

Finding codes produced here (P-codes):
  P01 unsupported token for this dialect/field
  P02 bad range (start > end)
  P03 value out of range
  P04 wrong number of fields for the dialect
  P05 empty list atom
  P06 invalid step
  P07 input exceeds caps (length / atoms / step size)
  P08 invalid name token
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Dict, Tuple

from .dialect import (
    MAX_ATOMS,
    MAX_EXPR_LEN,
    MAX_STEP,
    MONTH_NAMES,
    PLACEHOLDER,
    POSIX,
    QUARTZ,
    detect_dialect,
    dow_name_map,
    field_order,
    field_spec,
)


class ParseError(ValueError):
    """Parse failure with a stable code (P01..P08)."""

    def __init__(self, code: str, message: str):
        super().__init__("%s: %s" % (code, message))
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Special:
    """Quartz day specials.

    kind 'L'    : last day of month            (a unused)
    kind 'L-n'  : n days before the last day   (a = n)
    kind 'LW'   : last weekday of the month    (a unused)
    kind 'W'    : weekday nearest to dom a
    kind 'NTH'  : the b-th weekday a (1..5), a in dialect dow numbering
    """

    kind: str
    a: int = 0
    b: int = 0


@dataclass(frozen=True)
class Field:
    name: str
    raw: str
    star: bool            # '*' (or quartz '?') - unrestricted
    numbers: Tuple[int, ...]
    has_step: bool
    specials: Tuple[Special, ...]
    restricted: bool      # False only when star
    star_prefix: bool = False   # raw token STARTS with '*' (e.g. '*/2')

    def __contains__(self, value: int) -> bool:
        return value in self.numbers


@dataclass
class CronExpr:
    raw: str
    dialect: str
    fields: Dict[str, Field]
    seconds_enabled: bool = False
    year_enabled: bool = False
    # POSIX quirk: when both dom and dow are restricted, Vixie cron
    # fires on EITHER match (OR), not both (AND).
    posix_dom_dow_or: bool = False

    def field(self, name: str) -> Field:
        return self.fields[name]


def _is_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _is_name_char(ch: str) -> bool:
    return ("A" <= ch <= "Z") or ("a" <= ch <= "z")


def _read_int(text: str, lo: int, hi: int, code_ctx: str,
              range_code: str = "P03") -> int:
    """Parse a non-negative integer token with range validation."""
    if not text or len(text) > 4 or not all(_is_digit(c) for c in text):
        raise ParseError("P01", "invalid number %r in %s" % (text, code_ctx))
    value = int(text)
    if value < lo or value > hi:
        raise ParseError(
            range_code, "value %d out of range %d-%d in %s"
            % (value, lo, hi, code_ctx))
    return value


def _read_name(text: str, ctx_name: str, dialect: str) -> int:
    """Resolve JAN/MON-style names; case-insensitive."""
    key = text.upper()
    if ctx_name == "month":
        if key in MONTH_NAMES:
            return MONTH_NAMES[key]
        raise ParseError("P08", "unknown month name %r" % text)
    if ctx_name == "dow":
        table = dow_name_map(dialect)
        if key in table:
            return table[key]
        raise ParseError("P08", "unknown weekday name %r" % text)
    raise ParseError("P01", "names are not allowed in the %s field" % ctx_name)


def _parse_value(
    text: str, name: str, lo: int, hi: int, allow_names: bool, dialect: str
) -> int:
    if text and all(_is_digit(c) for c in text):
        return _read_int(text, lo, hi, name)
    if allow_names:
        return _read_name(text, name, dialect)
    raise ParseError(
        "P01", "unsupported token %r in the %s field" % (text, name))


def _parse_atom(atom: str, name: str, dialect: str) -> Tuple[Field, bool]:
    """Parse one comma-free atom; returns (Field, star_seen)."""
    spec = field_spec(dialect, name)
    _, lo, hi, allow_names, allow_specials = spec
    quartz = dialect == QUARTZ
    raw_atom = atom

    if not atom:
        raise ParseError("P05", "empty atom in %s" % name)

    # Quartz placeholder
    if atom == PLACEHOLDER:
        if not quartz or name not in ("dom", "dow"):
            raise ParseError(
                "P01",
                "'?' is a Quartz-only placeholder for dom/dow, not for %s" % name)
        return Field(name, raw_atom, True, (), False, (), False), True

    # Star / step-from-star
    if atom == "*":
        return Field(name, raw_atom, True, tuple(range(lo, hi + 1)), False, (),
                     False), True

    # Quartz-only tokens in a POSIX dom/dow field get a precise hint
    if not quartz and name in ("dom", "dow"):
        upper = atom.upper()
        if upper in ("L", "LW") or upper.endswith("W") or "#" in atom:
            raise ParseError(
                "P01",
                "token %r is Quartz-only syntax; this looks like a POSIX "
                "crontab - remove it or use --dialect quartz" % atom)

    # Dom specials (Quartz only)
    if name == "dom" and quartz and allow_specials:
        upper = atom.upper()
        if upper == "L":
            return Field(name, raw_atom, False, (), False, (Special("L"),),
                         True), False
        if upper == "LW":
            return Field(name, raw_atom, False, (), False, (Special("LW"),),
                         True), False
        if upper.startswith("L-"):
            n = _read_int(atom[2:], 0, 30, "%s L-n" % name)
            return Field(name, raw_atom, False, (), False,
                         (Special("L-n", a=n),), True), False
        if atom.endswith("W"):
            base = atom[:-1]
            if base and all(_is_digit(c) for c in base):
                n = _read_int(base, 1, 31, "%s W" % name)
                return Field(name, raw_atom, False, (), False,
                             (Special("W", a=n),), True), False

    # Dow nth special (Quartz only): d#n
    if name == "dow" and quartz and "#" in atom:
        head, _, nth = atom.partition("#")
        if not nth or "#" in nth:
            raise ParseError("P01", "bad weekday-nth %r (use d#n, 1<=n<=5)" % atom)
        dnum = _parse_value(head, name, lo, hi, allow_names, dialect)
        nthn = _read_int(nth, 1, 5, "%s #n" % name)
        return Field(name, raw_atom, False, (), False,
                     (Special("NTH", a=dnum, b=nthn),), True), False

    # base[/step]
    step = None
    base_text = atom
    if "/" in atom:
        base_text, _, step_text = atom.partition("/")
        if not step_text or "/" in step_text:
            raise ParseError("P06", "bad step in %s (%r)" % (name, atom))
        step = _read_int(step_text, 1, MAX_STEP, "%s step" % name,
                         range_code="P06")

    numbers = []
    star = False
    single_base = False
    if base_text == "*":
        star = True
        numbers = list(range(lo, hi + 1))
    elif base_text:
        if "-" in base_text:
            head, _, tail = base_text.partition("-")
            if not head or not tail or "-" in tail:
                raise ParseError("P02", "bad range %r in %s" % (atom, name))
            a = _parse_value(head, name, lo, hi, allow_names, dialect)
            b = _parse_value(tail, name, lo, hi, allow_names, dialect)
            if a > b:
                raise ParseError(
                    "P02",
                    "range start %d > end %d in %s (wrapping ranges are not "
                    "supported; list the values instead)" % (a, b, name))
            numbers = list(range(a, b + 1))
        else:
            a = _parse_value(base_text, name, lo, hi, allow_names, dialect)
            numbers = [a]
            single_base = True
    else:
        raise ParseError("P05", "empty base in %s (%r)" % (name, atom))

    if step is not None:
        if single_base:
            # '10/15' means: start at 10, then every 15 (Vixie semantics)
            numbers = list(range(numbers[0], hi + 1))
        picked = numbers[::step]
        if not picked:
            raise ParseError("P06", "step %d yields no values in %s" % (step, name))
        numbers = picked

    if name == "dow" and dialect == POSIX:
        # normalise 7 -> 0 (both mean Sunday in Vixie cron)
        numbers = sorted({0 if n == 7 else n for n in numbers})
    else:
        numbers = sorted(set(numbers))

    return Field(
        name, raw_atom, star, tuple(numbers), step is not None, (), not star,
        star_prefix=raw_atom.startswith("*")
    ), False


def _parse_field(text: str, name: str, dialect: str) -> Field:
    if len(text) > MAX_EXPR_LEN:
        raise ParseError(
            "P07", "%s field too long (%d chars, cap %d)"
            % (name, len(text), MAX_EXPR_LEN))
    atoms = text.split(",")
    if len(atoms) > MAX_ATOMS:
        raise ParseError(
            "P07", "too many atoms in %s (%d, cap %d)"
            % (name, len(atoms), MAX_ATOMS))

    fields = []
    star_seen = False
    for atom in atoms:
        parsed, star = _parse_atom(atom, name, dialect)
        if star:
            star_seen = True
        fields.append(parsed)

    if star_seen:
        # a list containing '*' is just '*'
        return Field(name, text, True, tuple(range(*_range_for(name, dialect))),
                     False, (), False)
    numbers = []
    specials = []
    has_step = False
    star_prefix = False
    for f in fields:
        numbers.extend(f.numbers)
        specials.extend(f.specials)
        has_step = has_step or f.has_step
        star_prefix = star_prefix or f.star_prefix
    numbers = sorted(set(numbers))
    # a restricted dom/dow with no numbers and no specials can never match
    if not numbers and not specials:
        raise ParseError("P05", "%s has no usable values (%r)" % (name, text))
    return Field(name, text, False, tuple(numbers), has_step,
                 tuple(specials), True, star_prefix=star_prefix)


def _range_for(name: str, dialect: str) -> Tuple[int, int]:
    _, lo, hi, _, _ = field_spec(dialect, name)
    return lo, hi + 1


def parse(expr: str, dialect: str = "auto") -> CronExpr:
    """Parse a cron expression into a CronExpr.

    dialect: 'posix', 'quartz' or 'auto' (default: detect).
    """
    if not isinstance(expr, str):
        raise ParseError("P01", "expression must be a string")
    text = expr.strip()
    if not text:
        raise ParseError("P01", "empty expression")
    if len(text) > MAX_EXPR_LEN:
        raise ParseError(
            "P07", "expression too long (%d chars, cap %d)"
            % (len(text), MAX_EXPR_LEN))
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise ParseError("P01", "control characters are not allowed")

    if dialect in ("auto", None, ""):
        dialect = detect_dialect(text)
    if dialect not in (POSIX, QUARTZ):
        raise ParseError("P01", "unknown dialect %r (use posix or quartz)" % dialect)

    tokens = text.split()
    order = field_order(dialect)
    quartz = dialect == QUARTZ

    if quartz and len(tokens) not in (6, 7):
        raise ParseError(
            "P04",
            "quartz expects 6 or 7 fields (sec min hour dom mon dow [year]), "
            "got %d; for classic crontab use 5 fields or --dialect posix" % len(tokens))
    if not quartz and len(tokens) != 5:
        raise ParseError(
            "P04",
            "posix crontab expects exactly 5 fields (min hour dom mon dow), "
            "got %d; for Quartz syntax use --dialect quartz" % len(tokens))

    if quartz:
        names = order[: len(tokens)]
    else:
        names = order

    fields: Dict[str, Field] = {}
    for raw_token, name in zip(tokens, names):
        fields[name] = _parse_field(raw_token, name, dialect)

    seconds_enabled = "second" in fields
    year_enabled = "year" in fields

    posix_dom_dow_or = False
    if not quartz:
        dom = fields["dom"]
        dow = fields["dow"]
        # Vixie/cronie rule: the OR quirk applies only when BOTH fields
        # carry a real constraint that does not START with '*'. A field
        # like '*/2' counts as a plain bitset constraint (AND) - see
        # cronie's DOM_STAR/DOW_STAR handling.
        posix_dom_dow_or = (dom.restricted and dow.restricted
                            and not dom.star_prefix and not dow.star_prefix)

    return CronExpr(
        raw=text,
        dialect=dialect,
        fields=fields,
        seconds_enabled=seconds_enabled,
        year_enabled=year_enabled,
        posix_dom_dow_or=posix_dom_dow_or,
    )


# ---- day-candidate helpers (used by simulate/audit; live here to keep
# ---- the specials knowledge next to the parser) -----------------------


def month_length(year: int, month: int) -> int:
    if month == 2:
        leap = (year % 4 == 0 and year % 100 != 0) or year % 400 == 0
        return 29 if leap else 28
    if month in (4, 6, 9, 11):
        return 30
    return 31


def weekday_of(year: int, month: int, day: int) -> int:
    """POSIX weekday number (0=Sunday..6=Saturday) via datetime."""
    import datetime as _dt
    return _dt.date(year, month, day).weekday()  # 0=Mon..6=Sun


def posix_dow(year: int, month: int, day: int) -> int:
    return (weekday_of(year, month, day) + 1) % 7  # 0=Sun..6=Sat


def nearest_weekday(year: int, month: int, day: int) -> int:
    """Quartz 'W': nearest weekday (Mon-Fri) to the given day, within
    the month. Returns the adjusted day-of-month."""
    length = month_length(year, month)
    day = min(max(day, 1), length)
    wd = weekday_of(year, month, day)  # 0=Mon..6=Sun
    if wd <= 4:  # Mon..Fri
        return day
    if wd == 5:  # Saturday
        return day - 1 if day > 1 else day + 2
    # Sunday
    return day + 1 if day < length else day - 2


def last_weekday(year: int, month: int) -> int:
    length = month_length(year, month)
    wd = weekday_of(year, month, length)
    if wd == 5:
        return length - 1
    if wd == 6:
        return length - 2
    return length


def nth_weekday_day(year: int, month: int, posix_target: int, nth: int) -> int:
    """Day-of-month of the nth given weekday (posix numbering 0=Sun).
    Returns 0 if the month has no nth occurrence."""
    import calendar as _cal
    # calendar.weekday -> 0=Mon; convert posix target (0=Sun)
    mon_target = (posix_target - 1) % 7
    days = [
        d for d in range(1, month_length(year, month) + 1)
        if _cal.weekday(year, month, d) == mon_target
    ]
    if nth <= len(days):
        return days[nth - 1]
    return 0


def dom_matches(expr: CronExpr, year: int, month: int, day: int) -> bool:
    """Does the day match the dom field (ignoring dow)?"""
    dom = expr.field("dom")
    if dom.star:
        return True
    if day in dom.numbers:
        return True
    length = month_length(year, month)
    for sp in dom.specials:
        if sp.kind == "L" and day == length:
            return True
        if sp.kind == "L-n" and day == length - sp.a and length - sp.a >= 1:
            return True
        if sp.kind == "LW" and day == last_weekday(year, month):
            return True
        if sp.kind == "W" and day == nearest_weekday(year, month, sp.a):
            return True
    return False


def dow_matches(expr: CronExpr, year: int, month: int, day: int) -> bool:
    """Does the day match the dow field (ignoring dom)?"""
    dow = expr.field("dow")
    if dow.star:
        return True
    pdow = posix_dow(year, month, day)
    if expr.dialect == POSIX:
        return pdow in dow.numbers
    # quartz numbering 1=Sun..7=Sat
    qnum = pdow + 1
    if qnum in dow.numbers:
        return True
    for sp in dow.specials:
        if sp.kind == "NTH":
            target_day = nth_weekday_day(year, month, sp.a - 1, sp.b)
            if target_day == day:
                return True
    return False


def day_matches(expr: CronExpr, year: int, month: int, day: int) -> bool:
    """Combine dom and dow per dialect semantics."""
    dom_restricted = not expr.field("dom").star
    dow_restricted = not expr.field("dow").star
    if not dom_restricted and not dow_restricted:
        return True
    if expr.dialect == POSIX and expr.posix_dom_dow_or:
        return dom_matches(expr, year, month, day) or dow_matches(
            expr, year, month, day)
    if not dom_restricted:
        return dow_matches(expr, year, month, day)
    if not dow_restricted:
        return dom_matches(expr, year, month, day)
    return dom_matches(expr, year, month, day) and dow_matches(
        expr, year, month, day)
