# Contributing to CronScope

Thanks for improving CronScope. Keep these rules in mind:

## Ground rules

1. **Zero runtime dependencies.** The engine uses the Python standard
   library only (Python >= 3.10). `pytest` is a development-only
   dependency.
2. **Deterministic everything.** Tests freeze the clock with `--now`
   or explicit `now=` arguments. A CI run must produce identical
   reports on every machine with the same tz database.
3. **Finding codes are a public interface.** Never renumber S/P codes;
   add new ones at the end with a row in `references/finding-codes.md`.
4. **Evidence or silence.** Every finding must carry computed evidence
   (dates, windows, counts). If a rule cannot name its evidence, it is
   not a finding yet.

## Workflow

```
pip install pytest
python3 -m pytest tests/ -q          # all green, offline
python3 scripts/cronscope.py selfcheck
python3 scripts/cronscope.py demo    # inspect demo-output/
```

5. **Adversarial duty.** New input-parsing behaviour needs a matching
   adversarial test in `tests/test_security.py` (caps, malformed
   tokens, injection-shaped strings).
6. **No network.** The engine must not import `socket`, `urllib`,
   `http` or `requests`; `selfcheck` enforces this by scanning sources.

## Commit style

Short imperative subjects, one logical change per commit, e.g.
`feat(audit): S13 strict-Quartz '?' convention` or
`test: fuzz corpus for multi-job files`.
