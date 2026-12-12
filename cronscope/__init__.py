"""CronScope: see every fire before it happens.

A zero-dependency cron schedule auditor for AI agents: parse POSIX and
Quartz dialects, simulate the next fires in any named timezone with
daylight-saving classification, and emit an evidence-backed health
report with finding codes and a verdict.
"""

__version__ = "1.0.0"

from .parser import CronExpr, ParseError, parse
from .audit import Finding, audit_expression, verdict_of
from .simulate import classify_local, next_runs, per_day_counts

__all__ = [
    "__version__",
    "CronExpr",
    "ParseError",
    "parse",
    "Finding",
    "audit_expression",
    "verdict_of",
    "classify_local",
    "next_runs",
    "per_day_counts",
]
