# Security Policy

CronScope is an offline, read-only auditor. It does not touch
schedulers, does not open network connections and does not execute
anything from its inputs (see `references/security-model.md`).

## Reporting

Report vulnerabilities privately by opening a GitHub security advisory
on this repository (Security tab) rather than a public issue. Include
the exact input that triggers the problem and the observed output.

## Scope

- In scope: parser crashes on crafted input, cap bypasses, path or
  timezone resolution escapes, report injection (markdown/JSON) via
  crafted expressions or schedule files, any network or file access
  beyond the documented surfaces.
- Out of scope: issues in the underlying `zoneinfo` timezone database
  itself, or scheduler products' own DST behaviour (we document
  differences, we do not simulate third-party products).

## Hard guarantees worth re-reading

1. No `eval`/`exec`/`__import__` and no user-input-driven regex - the
   expression parser is a hand-written scanner with hard caps.
2. No network imports anywhere in the engine; `selfcheck` fails the
   build if one appears.
3. Timezone names are resolved against the IANA database only;
   path-like names (`/etc/...`, `..`) are rejected.
4. All adversarial inputs surface as `P01`-`P08` findings and a
   `BROKEN` verdict, never as crashes.
