"""Strict parser for the small YAML subset used by schedule files.

Supported shape (2-space indent, no anchors, no flow style):

    # comment
    timezone: Europe/Berlin     # optional default for all jobs
    horizon_days: 90            # optional audit horizon
    jobs:
      - name: nightly-etl
        expr: "30 2 * * *"
        tz: Europe/Berlin

Deliberately strict: unknown keys, tabs, duplicate job names and
missing expressions are hard errors - an ambiguous schedule file is
itself a finding.
"""

from __future__ import annotations

from typing import Dict, List

from .dialect import MAX_JOBS

TOP_KEYS = ("timezone", "horizon_days", "jobs")
JOB_KEYS = ("name", "expr", "tz")


class ScheduleError(ValueError):
    pass


def _strip_comment(line: str) -> str:
    out = []
    in_quote = None
    for ch in line:
        if in_quote:
            out.append(ch)
            if ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            out.append(ch)
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out).rstrip()


def _scalar(text: str):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    if text and all(c.isdigit() for c in text):
        return int(text)
    return text


def parse_schedule_text(text: str) -> Dict:
    if "\t" in text:
        raise ScheduleError("tabs are not allowed in schedule files")
    doc: Dict = {"jobs": []}
    current_job: Dict = {}
    in_jobs = False
    seen_top_keys = set()
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        if indent == 0:
            if ":" not in content:
                raise ScheduleError("line %d: expected 'key: value'" % lineno)
            key, _, value = content.partition(":")
            key = key.strip()
            if key not in TOP_KEYS:
                raise ScheduleError("line %d: unknown top-level key %r" % (lineno, key))
            if key in seen_top_keys:
                raise ScheduleError(
                    "line %d: duplicate top-level key %r" % (lineno, key))
            seen_top_keys.add(key)
            if key == "jobs":
                if value.strip():
                    raise ScheduleError("line %d: 'jobs:' takes no value" % lineno)
                in_jobs = True
                current_job = {}
                continue
            doc[key] = _scalar(value)
        else:
            if not in_jobs:
                raise ScheduleError(
                    "line %d: indented line outside 'jobs:' block" % lineno)
            if content.startswith("- "):
                if current_job:
                    doc["jobs"].append(current_job)
                current_job = {}
                content = content[2:].strip()
                if ":" not in content:
                    raise ScheduleError(
                        "line %d: job item must start with 'name: ...'" % lineno)
                key, _, value = content.partition(":")
                key = key.strip()
                if key != "name":
                    raise ScheduleError(
                        "line %d: first key of a job must be 'name'" % lineno)
                current_job["name"] = _scalar(value)
                continue
            if ":" not in content:
                raise ScheduleError("line %d: expected 'key: value'" % lineno)
            key, _, value = content.partition(":")
            key = key.strip()
            if key not in JOB_KEYS:
                raise ScheduleError("line %d: unknown job key %r" % (lineno, key))
            current_job[key] = _scalar(value)
    if current_job:
        doc["jobs"].append(current_job)

    if not doc.get("jobs"):
        raise ScheduleError("no jobs defined under 'jobs:'")
    if len(doc["jobs"]) > MAX_JOBS:
        raise ScheduleError("too many jobs (cap %d)" % MAX_JOBS)
    names = set()
    for job in doc["jobs"]:
        if "name" not in job or not str(job.get("name", "")).strip():
            raise ScheduleError("every job needs a 'name'")
        if "expr" not in job or not str(job["expr"]).strip():
            raise ScheduleError("job %r is missing 'expr'" % job["name"])
        if job["name"] in names:
            raise ScheduleError("duplicate job name %r" % job["name"])
        names.add(job["name"])
    hd = doc.get("horizon_days")
    if hd is not None and not isinstance(hd, int):
        raise ScheduleError("horizon_days must be an integer")
    return doc
