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
