# Backcountry Hub test and acceptance plan

The existing Community Hub baseline is recorded below. New Backcountry feature tests begin in later authorized phases. Use synthetic users and data with normal authorization paths and temporary storage. Use PostgreSQL for concurrency, migration and approved spatial integration tests. Tie browser and performance results to a commit, environment and dataset version.

## Baseline executed in Phase 00

From the DMWAS root, this command used the existing virtual environment, Python 3.14.0 and temporary SQLite databases. The six tests selected out by name invoke migrations or stamp a database.

```powershell
@'
import os
import tempfile
from pathlib import Path

for name in tuple(os.environ):
    if name.startswith(("RAILWAY_", "RESEND_", "SMTP_", "PG", "ACTIVITY_", "MESSAGING_", "PYTEST_")) or name in {
        "ENVIRONMENT", "DATABASE_URL", "SECRET_KEY", "SESSION_COOKIE_SECURE",
        "MEMBER_ACTIVITY_PUBLICATION_ENABLED", "COMMUNITY_MESSAGING_ENABLED",
        "PUBLIC_CONTACT_EMAIL", "PUBLIC_CONTACT_PHONE", "PUBLIC_CONTACT_ADDRESS", "ADMIN_NOTIFICATION_EMAIL",
    }:
        os.environ.pop(name)

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

import pytest

with tempfile.TemporaryDirectory(prefix="dmwas-backcountry-phase00-") as temp:
    raise SystemExit(pytest.main([
        "-q", "-p", "no:cacheprovider", "--basetemp", str(Path(temp) / "pytest"),
        "-k", "not (activity_migration_round_trip or registration_migration_rolls_back or migration_upgrade_downgrade or messaging_migration_roundtrip or migration_erases_highlight or migration_stamp_adopts)",
    ]))
'@ | & .\.venv\Scripts\python.exe -B -
```

Pytest reported **171 passed, 6 deselected in 252.97 seconds** and returned 0. The enclosing shell command exited 1 because Windows held a SQLite file open during cleanup. The temporary directory was removed after the test process exited and its absence verified. In repeat runs, execute pytest in a child process and clean up after it exits. Python 3.12 CI parity remains unverified locally because the installed Python 3.12 environment lacks Flask. PostgreSQL application regression, PostGIS behavior, browser, recovery and deployment tests were not run.

## MAIN checks executed in Phase 00

The scoped read-only PostgreSQL check completed with exit code 0 on November 30, 2026. PostgreSQL 18.6 confirmed `transaction_read_only=on`, no available or installed PostGIS, and Alembic revision `c09f6a7b8c9d`. An earlier attempt returned catalogue results but exited with a shell syntax error. The successful retry sent the same script with Unix line endings. No application data was selected, and the configuration check verified the same-environment database reference without printing values. [Query and procedure](BACKCOUNTRY_DEPLOYMENT.md#main-database-verification)

## Dataset checks executed in Phase 00

Read-only local Python archive and XML inspection checked workbook row structure, KMZ point geometry, coordinate parsing, duplicate names and coordinates, and upstream consistency. The 114 workbook points and 157 KMZ placemarks were tested locally against the government district boundary. All parsed in range. The checks found 39 and 56 outside points, respectively, and one cross-source pair on opposite sides. Use synthetic fixtures derived from those scenarios to test quarantine, alias handling, reviewed source keys and repeat imports after Phase 01 authorization. [Dataset check evidence](EXISTING_SYSTEM_AUDIT.md#regional-mountain-dataset-evidence)

## Phase 01 verification

This work used synthetic local data except for reading and validating the supplied workbook in memory. The application was not deployed to Railway. Real-source accuracy, licencing and editor acceptance remain separate gates.

| Check | Observed result |
| --- | --- |
| Workbook preview | All 114 workbook coordinates parsed. All rows were held pending reviewed stable source IDs. The pinned 25 m band marked 24 for review. Another 26 were outside both the district and review band. The workbook and the live database were unchanged. |
| PostgreSQL migration | A disposable loopback-only PostgreSQL 18.4 cluster passed upgrade from `c09f6a7b8c9d` to `e1bca7604d12`, Alembic schema check, downgrade and re-upgrade. A prior user survived. Two concurrent import confirmations from the same preview version produced one successful apply and one stale response, with a single destination and source record. The cluster was stopped. |
| Desktop and mobile | Playwright with Edge at 1440 × 950 and 390 × 844 verified the public catalogue, live CBMT and shaded relief layers, district outline, cluster, filter, marker callout, permanent profile navigation and no horizontal scrolling. An authenticated editor loaded the first-party outline and picked coordinates. Synthetic restricted data stayed out of the page. |
| Local response timing | Flask test client on SQLite with 2,500 synthetic public points. Over 11 warmed requests per endpoint, median/max milliseconds were 8.42/12.85 for Explore, 13.93/15.71 for viewport, 9.20/11.96 for search and 6.95/9.37 for detail. These measurements exclude network and map provider latency. |
| Regression suite | 187 passed in 293.03 seconds with six existing SQLite expression-index reflection warnings. After the final import-preview read-order adjustment, all 10 geographic tests passed in 26.92 seconds. |

The regression command ran in the repository's virtual environment with a unique temporary directory, SQLite URL and outbound provider settings removed. The first unrestricted collection tried to traverse old Windows `instance` test-output directories. The completed run selected the repository's `tests` directory directly.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp <unique-temp-dir> --tb=short tests
```

The PostgreSQL check ran `initdb` and `pg_ctl` on local loopback, then used Flask-Migrate's `upgrade(revision="c09f6a7b8c9d")`, `upgrade()`, `check()`, `downgrade(revision="c09f6a7b8c9d")`, `upgrade()` and `check()`. The Windows subprocess runner redirected helper output to a file because the detached server kept captured pipes open on the first attempt. The browser check ran against a separate local Flask process with a temporary file-backed SQLite database. MAIN deployment, accessibility acceptance with the owner, full recovery rehearsal and external production checks remain pending.

## Phase 02 verification

- Phase 01 baseline on commit `6f8b9e0` passed all 10 geographic tests before Phase 02 edits.
- The two Backcountry modules reported 19 passing tests in 19.69 seconds. These covered date precision, unique versus total counts, duplicate submission, wishlist precedence, sharing and revocation, cross-account and administrator denials, renewal, export redaction, and record handling on merge and account deletion.
- Disposable loopback PostgreSQL 18 passed migration to `f2bca9921e45`, schema checks, downgrade and re-upgrade. A prior user and mountain survived. Two concurrent copies of one ascent submission both returned success and persisted one ascent.
- Local Edge checks at 1440 px and 390 px used synthetic records. The desktop flow added a wishlist entry, opened the log form from the marker, saved an ascent and returned to the updated Bagged marker. Both viewport sizes showed the correct dashboard counts and downloaded the JSON export. External tile requests were disabled in this run. Phase 01 verified tile delivery separately.
- Full regression result: 196 passed in 226.70 seconds, with six existing SQLite expression-index reflection warnings.

The tests ran from the DMWAS root with a temporary SQLite base directory and outbound configuration cleared. The focused command selected `tests/test_backcountry_personal.py tests/test_backcountry_geography.py` in place of `tests`.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short --basetemp $isolatedTemp tests
```

## Phase 03 verification

Run from the DMWAS root with the isolated environment described above, a new temporary directory for each process and outbound settings cleared. The local suite uses one process per test module, up to four at a time. A focused repeat uses the following command.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --tb=short --basetemp $isolatedTemp tests/test_backcountry_moderation.py
```

The [moderation tests](../tests/test_backcountry_moderation.py) check roles, inactive accounts, CSRF and flag gates, private drafts, reviewer scope, stale decisions, feedback, independent fields, prior revisions, suspension, removal, export redaction, geographic access, permanent member deletion and migration rollback. The first run caught an ambiguous SQL subquery on the restricted list for delegated editors. The corrected query explicitly correlates with the destination.

On a temporary loopback PostgreSQL 18 cluster with SSL, upgrade to `f2bca9921e45`, seed three synthetic users, a mountain and an ascent, then run `upgrade()` and `check()`. Two simultaneous reviewer claims produced HTTP 303 and 409. Two concurrent approvals by the successful reviewer also produced 303 and 409, with one approval event and the correct public overview. Downgrade to `f2bca9921e45` preserved the ascent. Re-upgrade and the final schema check passed. The temporary cluster was stopped and removed.

Local Edge checks used separate synthetic contributor, reviewer and anonymous sessions. At 390 px the contributor submitted by keyboard and viewed the result. At 1440 px the reviewer claimed the item, then approved at 390 px. The contributor received feedback. The public profile contained the approved text and omitted the private source. After immediate suppression the same public URL returned 404. The checked forms and queue had no horizontal page overflow. Screen-reader acceptance, MAIN deployment, restore rehearsal and owner sign-off remain pending.

## Phase 04 verification

The [report tests](../tests/test_backcountry_reports.py) use synthetic accounts, isolated SQLite and a temporary private photo directory. Run the Phase 03 command with `tests/test_backcountry_reports.py` as the target. Check draft version conflicts, two different summit outcomes in one report, successful and unsuccessful trips, both peak profiles, public counts, access after expiry, duplicate ascent confirmation, helpful votes, discussion, independent image approval, invalid uploads, metadata removal and hiding a secondary peak.

Local Edge at 390 px started a report from a peak, autosaved it, reloaded it and submitted it. An independent reviewer approved it at 1440 px. The published partial trip opened at both widths without page overflow. The first run exposed a form button shadowing the autosave address. The repeat passed with an explicit form action lookup.

On disposable PostgreSQL 18 with SSL, the original date constraint used a reserved word. The corrected migration upgraded from `13bcda031f06` to `24bcda041f07` and passed the schema check. Concurrent claims and approvals each returned one success and one conflict. The rating filter found the published trip. Downgrade preserved the prior ascent and re-upgrade passed the schema check. The temporary cluster was removed. Hosted object storage, MAIN and owner acceptance still need verification.

## Phase 05 verification

Local isolated runs passed all 215 existing tests and 10 GPS tests. The final focused run repeated the GPS and report modules together (14 passed). GPS coverage includes malformed, oversized and external XML content, missing measurements, segment separation, sanitized conversions, trimming, retry, cleanup, private previews, independent approval, representative choice, access expiry, suppression, report links, road links and duplicate merges.

A temporary SSL PostgreSQL 18 database passed upgrade, concurrent review claims and approvals, downgrade, re-upgrade and schema comparison. Headless Edge used synthetic members and private local objects. At 390 px the member proposed a route, uploaded and trimmed a track. At 1440 px an administrator reviewed the items and opened the published profile. The planned dotted layer appeared on Explore and disappeared when unchecked. External map services were blocked during this test.

On Testing, repeat with separate accounts and a non-sensitive multipart track. Check private bucket access, waypoint removal, a cancelled preview, both downloaded formats, missing elevation, a linked report and access revocation on a secondary peak. Confirm planned labels and legend against actual map tiles. Verify cleanup, recovery and concurrent uploads before release.

## Functional and negative scenarios

| Phase | Automated coverage | Manual or integration acceptance |
| --- | --- | --- |
| 01 Geographic foundation | Dry-run validation, quarantined rows, stable IDs, idempotent import, curator override preservation, transactional errors, archive/restore, duplicate merges, role checks and public field allowlist. Cover CRS and axis order, sample coordinates, multipart boundaries, holes and edge policy. Exercise direct API and HTML for confidential names and generalized locations. Exercise filters, pagination and flags. | Check district sample coordinates against independent references. Demonstrate mobile and desktop map, keyboard use, textual results, geolocation consent, loading failures and topo attribution. Confirm provenance and redaction. |
| 02 Personal recreation | Multiple ascents with exact, approximate or unknown dates, unique peaks, wishlist precedence and non-colour labels. Test private sharing, cross-user access and own-only export after expiry from a fresh login, with restricted third-party items excluded. Confirm renewal restores entitlement. | Check legacy, active and expired paths with synthetic accounts. Inspect export contents and metadata. |
| 03 Moderation | Deny unauthorized approval, contributor self-approval and out-of-scope grants. Test hidden pending/suspended records, concurrent reviews, audit history, flags and immediate suppression. | Walk through claim, changes requested, re-review, separate visibility and cache invalidation with reviewers. |
| 04 Trip reports | Autosave, multiple destinations with their own date and outcome, unsuccessful trips, ratings, one helpful vote, scoped comments, independent attachment approval and idempotent creation of confirmed ascents. Ensure all approved associated profiles show the report. | Open a report from each entry point. Check photo normalization, attribution and approved public counts. |
| 05 GPS library | Reject oversize inputs and unsafe XML without external access. Test point and runtime caps, trim and waypoint removal, statistics, nullable elevation, disconnected segments, conversion fidelity, authorization and expired links. Validate duplicate requests, worker retries and partial object failure. | Inspect planned vs recorded styling, route profiles, multipart exports and approved and suppressed downloads as different users. |
| 06 Conditions/advisories | Preserve observation dates and history. Queue uncertainty. Test sourced and redacted advisories, review dates, geographic suppression and retraction. | Verify public closures without sensitive locations. Walk through escalation with reviewers. |
| 07 Personal planner | Separate road/foot and planned/actual values, preserve gaps and source versions, enforce separate safety access. Test permitted export contents, expiry and membership changes mid-job. | Generate a synthetic itinerary and safety/checklist package. Inspect date, attribution, limitations and approved contents. |
| 08 Collaboration | Test invites, roles, revocation, edit conflicts, safety fields, owner-only proposal, single conversion and participant ascent confirmation. Regression-test proposal, registration, attendance and waitlists. | Walk through an informal trip and an official proposal. Verify governance, insurance and youth gates. |
| 09 Stewardship | Test assignment, authorization evidence, prohibited transitions, activity conversion and audit. | Review authorized and unapproved examples with steward and activity owner. |
| 10 Achievements, analytics and notifications | Recompute milestones after edits/deletes. Test small-cohort suppression, minimized exports, preferences, duplicate delivery and permission rechecks. | Verify dashboards and email in MAIN with a synthetic sink. Inspect incident and retention documentation. |
| 11 Final review | Full supported-runtime regression, browser/mobile, privacy and recovery checks with representative synthetic data. | Rehearse database and object restore and release rollback. Verify pilot outcomes, risk disposition and production approval. |

## Cross-cutting release checks

- **Authorization and geography.** Exercise anonymous, pending, declined, suspended where supported, active adult, youth, unknown age, expired, owner, invited, co-planner and out-of-scope delegated roles against direct endpoints. Check search, counts, map labels, cached responses, photos/EXIF, track files, alerts, exports and job outputs. Ensure private data and geometry cannot enter a public cache or third-party provider request.
- **Files and notifications.** Exercise declared, actual and aggregate upload caps, quota exhaustion and abusive file shapes. Change permissions, content revision and settings mid-job. Test signed link access and expiry, retries, lease expiry, cancellation, orphan cleanup and storage recovery. Test outbound isolation with synthetic MAIN recipients.
- **Database.** In a later authorized phase, verify migrations against a synthetic prior schema and confirm existing users, activity versions, registration and messaging stay usable. Test concurrency in PostgreSQL. Restore database and objects together and reapply suppressions and withdrawals.
- **Performance and access.** Record data size, viewport, zoom, network, browser, database, cache and percentile. Initial targets are map under 3 s, callout under 500 ms, ascent/search under 1 s and route layer/report under 2 s. Exercise keyboard, screen reader, touch, text labels, empty data and outages.
- **Manual sign-off.** Record revision, operator/date, testing environment, actual outcome, blockers and recovery. Obtain explicit acceptance before advancing and separate approval before production. [Deployment and recovery](BACKCOUNTRY_DEPLOYMENT.md)
