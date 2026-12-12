"""Dialect definitions, field specs and input caps for CronScope.

Two supported dialects:

posix   - classic Vixie crontab: 5 fields
          minute hour dom month dow; dow 0 and 7 = Sunday.
quartz  - Quartz Scheduler: 6 or 7 fields
          second minute hour dom month dow [year];
          dow 1 = Sunday .. 7 = Saturday; '?' placeholder in dom/dow;
          specials L, W, #; optional year field.

Quartz syntax details that trip people up are documented in
references/dialect-guide.md.
"""

from __future__ import annotations

# Hard input caps (security model: references/security-model.md)
MAX_EXPR_LEN = 120        # characters in the expression
MAX_ATOMS = 40            # comma-separated atoms per field
MAX_STEP = 1000           # step denominator
MAX_RUNS = 1000           # next_runs limit
MAX_HORIZON_DAYS = 366    # simulation / audit horizon
MAX_JOBS = 50             # jobs per schedule file
MAX_FILE_BYTES = 65536    # schedule file size

POSIX = "posix"
QUARTZ = "quartz"

MONTH_NAMES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

# POSIX: 0 and 7 are Sunday; Quartz: 1 = Sunday .. 7 = Saturday.
DOW_NAMES_POSIX = {"SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4,
                   "FRI": 5, "SAT": 6}
DOW_NAMES_QUARTZ = {"SUN": 1, "MON": 2, "TUE": 3, "WED": 4, "THU": 5,
                    "FRI": 6, "SAT": 7}

# name, min, max, names allowed, specials allowed
FIELD_SPECS_POSIX = {
    "minute": ("minute", 0, 59, False, False),
    "hour": ("hour", 0, 23, False, False),
    "dom": ("dom", 1, 31, False, False),
    "month": ("month", 1, 12, True, False),
    "dow": ("dow", 0, 7, True, False),      # 7 accepted, normalised to 0
}

FIELD_SPECS_QUARTZ = {
    "second": ("second", 0, 59, False, False),
    "minute": ("minute", 0, 59, False, False),
    "hour": ("hour", 0, 23, False, False),
    "dom": ("dom", 1, 31, False, True),     # L, L-n, LW, nW, ?
    "month": ("month", 1, 12, True, False),
    "dow": ("dow", 1, 7, True, True),       # ? and d#n; 1 = Sunday
    "year": ("year", 1970, 2099, False, False),
}

POSIX_FIELD_ORDER = ("minute", "hour", "dom", "month", "dow")
QUARTZ_FIELD_ORDER = ("second", "minute", "hour", "dom", "month", "dow", "year")

# Quartz dom/dow use '?' for "no specific value" (at least one of the two).
PLACEHOLDER = "?"


def field_order(dialect: str) -> tuple:
    if dialect == POSIX:
        return POSIX_FIELD_ORDER
    if dialect == QUARTZ:
        return QUARTZ_FIELD_ORDER
    raise ValueError("unknown dialect: %r" % (dialect,))


def field_spec(dialect: str, name: str) -> tuple:
    table = FIELD_SPECS_POSIX if dialect == POSIX else FIELD_SPECS_QUARTZ
    return table[name]


# Legacy IANA zone names (the tz database 'backward' file) that slim
# tzdata installations omit - GitHub runners ship one. Keys are lowercase
# spellings; values are the canonical names zoneinfo can always find.
TZ_ALIASES = {
    "asia/calcutta": "Asia/Kolkata",
    "asia/dacca": "Asia/Dhaka",
    "asia/istanbul": "Europe/Istanbul",
    "asia/katmandu": "Asia/Kathmandu",
    "asia/macao": "Asia/Macau",          # inverse link
    "asia/rangoon": "Asia/Yangon",
    "asia/saigon": "Asia/Ho_Chi_Minh",
    "asia/tel_aviv": "Asia/Jerusalem",
    "asia/thimbu": "Asia/Thimphu",
    "asia/ulan_bator": "Asia/Ulaanbaatar",
    "asia/ujung_pandang": "Asia/Makassar",
    "atlantic/faeroe": "Atlantic/Faroe",
    "america/buenos_aires": "America/Argentina/Buenos_Aires",
    "america/catamarca": "America/Argentina/Catamarca",
    "america/cordoba": "America/Argentina/Cordoba",
    "america/godthab": "America/Nuuk",
    "america/indianapolis": "America/Indiana/Indianapolis",
    "america/fort_wayne": "America/Indiana/Indianapolis",
    "america/knox_in": "America/Indiana/Knox",
    "america/louisville": "America/Kentucky/Louisville",
    "america/montreal": "America/Toronto",
    "america/porto_acre": "America/Rio_Branco",
    "america/santa_isabel": "America/Tijuana",
    "america/ensenada": "America/Tijuana",
    "america/shiprock": "America/Denver",
    "australia/act": "Australia/Sydney",
    "australia/canberra": "Australia/Sydney",
    "australia/nsw": "Australia/Sydney",
    "australia/north": "Australia/Darwin",
    "australia/queensland": "Australia/Brisbane",
    "australia/south": "Australia/Adelaide",
    "australia/tasmania": "Australia/Hobart",
    "australia/victoria": "Australia/Melbourne",
    "australia/west": "Australia/Perth",
    "australia/yancowinna": "Australia/Broken_Hill",
    "europe/kiev": "Europe/Kyiv",
    "europe/uzhgorod": "Europe/Uzhhorod",
    "europe/zaporozhye": "Europe/Zaporizhzhia",
    "gb": "Europe/London",
    "gb-eire": "Europe/Dublin",
    "eire": "Europe/Dublin",
    "us/eastern": "America/New_York",
    "us/central": "America/Chicago",
    "us/mountain": "America/Denver",
    "us/pacific": "America/Los_Angeles",
    "us/alaska": "America/Anchorage",
    "us/arizona": "America/Phoenix",
    "us/hawaii": "Pacific/Honolulu",
    "us/east-indiana": "America/Indiana/Indianapolis",
    "us/samoa": "Pacific/Pago_Pago",
    "pacific/johnston": "Pacific/Honolulu",
    "pacific/ponape": "Pacific/Pohnpei",
    "pacific/samoa": "Pacific/Pago_Pago",
    "pacific/truk": "Pacific/Chuuk",
}


def canonical_zone_name(name: str) -> str:
    """Map a legacy zone spelling to its canonical IANA name
    (case-insensitive); unknown names pass through unchanged."""
    return TZ_ALIASES.get(name.strip().lower(), name)


def dow_name_map(dialect: str) -> dict:
    return DOW_NAMES_POSIX if dialect == POSIX else DOW_NAMES_QUARTZ


def _quartz_shaped_token(tok: str) -> bool:
    """True for tokens that can only be Quartz syntax: L, LW, L-n,
    nW, d#n. Field names like WED/JUL never match (exact-token shape)."""
    u = tok.upper()
    if u in ("L", "LW"):
        return True
    if u.startswith("L-") and u[2:].isdigit():
        return True
    if u.endswith("W") and u[:-1].isdigit():
        return True
    if "#" in tok:
        return True
    return False


def detect_dialect(expr: str) -> str:
    """Best-effort dialect detection from the raw expression.

    Rules (documented in references/dialect-guide.md):
    - '?' or '#' anywhere, or a Quartz-shaped special token (L, LW,
      L-n, nW, d#n as a whole field token) -> quartz
    - 6 or 7 space-separated fields -> quartz
    - otherwise posix (field-count checks produce precise P04 errors
      naming both dialects when the guess is wrong)

    Field names such as WED or JUL are never treated as special
    tokens, so classic name-using crontabs stay POSIX.
    """
    text = expr.strip()
    fields = [f for f in text.split() if f]
    if "?" in text or "#" in text:
        return QUARTZ
    if any(_quartz_shaped_token(f) for f in fields):
        return QUARTZ
    if len(fields) >= 6:
        return QUARTZ
    return POSIX
