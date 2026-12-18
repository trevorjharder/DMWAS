# Backcountry Hub deployment and recovery plan

## Current evidence

| Area | Evidence | Phase 00 result |
| --- | --- | --- |
| Environment mapping | [PRD §§1 and 13](BACKCOUNTRY_HUB_PRD.md), [kickoff](CODEX_PHASE_00_KICKOFF.md), [Community Hub foundation](community_hub_phase_01.md), [Phase 04 history](community_hub_phase_04.md) | The owner confirmed on November 30, 2026 that Railway Testing is MAIN and Railway Production is MAIN-MAIN. The Testing web service references the Postgres service in the same Railway environment. |
| Build/start | [Procfile](../Procfile), [CI workflow](../.github/workflows/tests.yml), [runtime.txt](../runtime.txt) | The repository start command applies Alembic then starts Gunicorn with two workers and four threads. Testing status shows a successful web deployment from `trevorjharder/DMWAS` branch `main` at `c1f2643`. Its current Start Command is overridden and contains both database upgrade and Gunicorn commands. The Testing database is at revision `c09f6a7b8c9d`, the current repository head. Production startup remains unverified. |
| Secrets and email | [.env.example](../.env.example), [app factory](../app.py#L627), [Resend integration](../app.py#L499) | Repository documents environment-supplied configuration. Resend is the implementation for outbound email. Testing has a Resend key and sender setting and enables secure session cookies. `ENVIRONMENT` is unset. The app also detects Railway through `RAILWAY_PROJECT_ID`. Email recipient isolation and delivery remain unverified. |
| Jobs and objects | [Registration CLI](../registration_routes.py#L322), [messaging CLI](../messaging_routes.py#L383), [Railway Cron Jobs](https://docs.railway.com/cron-jobs), [Railway Buckets](https://docs.railway.com/storage-buckets) | The app supplies CLI patterns and currently stores profile photos in the DB. Railway Testing metadata showed web and Postgres, without a separate worker or cron schedule on either. The project metadata returned no bucket records. External jobs and storage, quotas and credentials remain unverified. |
| Backups | [Community Hub Phase 04 history](community_hub_phase_04.md), [Railway database backups](https://docs.railway.com/databases) | Prior Testing work verified a custom-format archive listing. A full restore was left outstanding in the notes. Current backup schedule, restore history, retention, object coverage and PITR are unverified. |

## Railway metadata observed in Phase 00

| Resource | Observed identifier |
| --- | --- |
| Linked project `pure-quietude` | `43c8c239-278c-4879-8f79-cabd494a05e9` |
| MAIN, Railway `Testing` environment | `9e6455a7-09e6-44c8-ae88-6980eb290398` |
| Testing web service instance | `4e7efbad-791c-44e4-ab91-b35d635fdc1e` |
| Testing Postgres service instance | `ebc09df5-1067-4312-8711-e674f2774d94` |
| MAIN-MAIN, Railway `Production` environment | `7c654b76-499c-41fd-a11f-1a467ed273a0` |

Railway CLI `status --json` established the linked project and labels. Scoped `status --project <project-id> --environment Testing --json` verified the Testing service instances and source. Testing Postgres reports the `ghcr.io/railwayapp-templates/postgres-ssl:18` image, one Testing volume record and no listed database TCP proxy. The published image recipe omits PostGIS, consistent with the live MAIN catalogue check below. [Railway PostgreSQL template](https://railway.com/deploy/postgres), [published image recipe](https://github.com/railwayapp-templates/postgres-ssl/blob/main/Dockerfile.18)

## MAIN database verification

On November 30, 2026 the Railway API's unrendered variable check verified that the Testing web service resolves its database URL from the same-environment Postgres service. Only the match and configuration-presence results were recorded. A scoped SSH session used an existing registered key. The command checked the project, Testing environment and Postgres service IDs inside the container before connecting to localhost. The PostgreSQL session confirmed `transaction_read_only=on`.

| Check | Observed result |
| --- | --- |
| PostgreSQL version | 18.6 (`server_version_num=180006`) |
| PostGIS in `pg_available_extensions` | No entry |
| PostGIS in `pg_extension` | No entry |
| Alembic database revision | `c09f6a7b8c9d`, matches the repository head |

The read-only catalogue queries can be repeated through existing MAIN access.

```sql
BEGIN READ ONLY;
SHOW server_version;
SHOW transaction_read_only;
SELECT name, default_version, installed_version
FROM pg_available_extensions
WHERE name = 'postgis';
SELECT extname, extversion FROM pg_extension WHERE extname = 'postgis';
SELECT version_num FROM alembic_version;
ROLLBACK;
```

Recheck versions and service identity when the database deployment changes. [PostgreSQL system views](https://www.postgresql.org/docs/current/views-overview.html)

## Phase 01 rollout

- The local revision is `e1bca7604d12`. It adds six Backcountry tables and seeds the district definition, with no peak rows. Deploy and apply it to MAIN only after checking service identity, the independent deploy path, and pre-migration backup and recovery evidence. Follow the existing release workflow for any separate production authorization.
- `BACKCOUNTRY_GEOGRAPHIC_ENABLED=false` is the default. After migration and isolation checks, set it to true only in MAIN for acceptance with synthetic catalogue rows. Verify `/explore`, `/admin/backcountry`, public APIs, admin authorization and remote error responses. Compare the deployed source and live Alembic revision before accepting the phase.
- For application rollback, turn the flag off, verify direct URLs return 404, and redeploy the prior compatible application. Additive tables can remain. Downgrading to `c09f6a7b8c9d` removes all Phase 01 catalogue, audit and import records. Protect the data in an independently verified backup and obtain approval before a live downgrade.
- For a fresh local development database, use the existing `python -m flask --app app db upgrade` command with a new disposable SQLite database URL. Set `BACKCOUNTRY_GEOGRAPHIC_ENABLED=true` only on that local app and open `/explore`. Import a synthetic CSV or workbook via `/admin/backcountry/imports` as an active administrator, apply reviewed rows, and publish a draft from its editor.

## Phase 02 rollout

- The local migration is `f2bca9921e45`. Confirm MAIN identity, backup and restore readiness and the isolated deployment path before live changes. Apply migrations to MAIN and verify the revision before enabling both Backcountry flags for synthetic acceptance.
- Test active, expired and renewed accounts, history and individual links, disclosure limits and first-party export with synthetic records. The hosted Phase 01 geographic flag was off at the last check. No outgoing email is needed to accept the Phase 02 workflows.
- Turn `BACKCOUNTRY_PERSONAL_ENABLED` off for application rollback. Keep the additive tables to preserve personal data. A schema downgrade to `e1bca7604d12` drops personal records and share links and requires a verified backup and separate approval.

## Island peaks on MAIN

- The approved snapshot combines the 157 KMZ points with 114 matched workbook elevations and the workbook name variants. It includes the 56 points beyond the province’s district boundary. The public map still displays that boundary. The snapshot omits personal ascent history and KMZ descriptions.
- Deploy the application to the Railway `Testing` web service. In that service, run `flask --app app publish-island-peaks` to preview the import and `flask --app app publish-island-peaks --apply` to publish it. The preview rolls back its transaction. Repeating the publish command preserves existing records and moderation decisions. A conflict aborts the whole snapshot for review. No new schema migration is needed.
- Verify that the public `/api/backcountry/mountains` returns all 157 snapshot peaks, including the southernmost point, and that `/explore` opens with the full catalogue in view.

## Phase 03 rollout

1. Use Railway Testing (MAIN) only. Verify the service, database, recovery point and current revision `f2bca9921e45`. Use synthetic members and a synthetic mountain for acceptance. Keep `BACKCOUNTRY_MODERATION_ENABLED=false` during deployment.
2. Apply the standard `flask --app app db upgrade` once through the deployment path. Check `flask --app app db current` for `13bcda031f06`. The application requires this schema even with moderation disabled because existing disclosure rules are always enforced.
3. With geography enabled, set `BACKCOUNTRY_MODERATION_ENABLED=true` on the Testing web service. An active adult administrator can open **Review queue → Permissions** and enter the numeric part of a member number. Assign separate reviewers and contributors.
4. From a mountain profile, submit an overview change. Check public text before and after review. Test feedback, resubmission, an unauthorized decision and simultaneous claims. Report a concern and hide the synthetic mountain. Verify public and member searches, direct links, shared records and export redaction. Review the audience and confirm restoration. Record the deployed commit and owner acceptance.
5. To close the interface, turn moderation off while keeping the new application and schema. Existing restrictions and published text remain. If the application must revert to pre-Phase 03 code, first disable geographic access and keep it disabled until the older catalogue independently enforces all restrictions. A database downgrade destroys review history and grants. Obtain separate approval and verify recovery before using it. Previously downloaded data cannot be recalled.

## Phase 04 rollout

1. On Railway Testing only, verify the starting revision `13bcda031f06`, isolation and recovery point. Keep `BACKCOUNTRY_REPORTS_ENABLED=false` while the standard migration runs. Confirm `flask --app app db current` shows `24bcda041f07`. The application requires the schema even with reports disabled.
2. For photos, use a dedicated private S3-compatible Testing bucket, HTTPS endpoint and credentials limited to the reports prefix. Configure `BACKCOUNTRY_PHOTO_ENDPOINT`, `BACKCOUNTRY_PHOTO_BUCKET`, `BACKCOUNTRY_PHOTO_REGION`, `BACKCOUNTRY_PHOTO_ACCESS_KEY` and `BACKCOUNTRY_PHOTO_SECRET_KEY` through the service's secret settings. Keep public access disabled. Without these settings the deployed app disables uploads. Local development uses the private instance directory.
3. Enable geography, moderation and reports on the Testing web service. Enable personal recreation for ascent integration. As a synthetic adult member, open **Trip reports → Write a trip report**. Try two peaks with different outcomes, reload a draft, submit and upload a test photograph. Using a separate moderator, approve the report first. Check that the photograph stays private until its separate approval. Confirm the public count, both profile links, expiry, withdrawal and geographic suppression from separate sessions.
4. Turn the reports flag off to close the routes and queue entries while retaining records. Keep the new schema and code together. Downgrade deletes report data and associated review history and does not remove bucket objects. A live downgrade needs separate authorization and verified database and object backups. Confirm retention, attribution, licence, storage residency and restore policy before a real pilot.

## Phase 05 rollout

1. Use Testing (MAIN). Back up the database and verify restoration. Keep `BACKCOUNTRY_GPS_ENABLED=false` while upgrading from `24bcda041f07` to `35bcda051f08`. Verify the migration head before serving the new code.
2. Complete the Phase 04 private bucket settings. GPS shares the Testing photo credentials and needs private read, write and delete access under `gps/`. Check that anonymous reads and listing fail. Never expose a bucket URL or share credentials with Production. No deployed local disk fallback is supported.
3. Enable `BACKCOUNTRY_GPS_ENABLED=true` with geographic and moderation features enabled. Enable reports for report linking. Verify the platform request limit permits the 20 MiB file plus multipart overhead. Check worker memory and timeout headroom with representative uploads.
4. Arrange a periodic `flask --app app gps cleanup` run in that environment. Each invocation removes up to 100 unsubmitted previews older than 24 hours. Monitor failures and compare object inventory with database references before removing orphans. Do not apply a blanket expiry to the prefix containing approved tracks.
5. Run the [acceptance checks](BACKCOUNTRY_TEST_PLAN.md#phase-05-verification). To disable routes, turn off the GPS flag and restart. Keep the schema and objects intact. Downgrade is destructive and requires a recovery plan. Cleanup also requires the feature enabled.

## Future release workflow

1. Confirm environment and service IDs, private database references, environment-only object keys and worker identity, email sink/allowlist and payment mode. Seed MAIN with synthetic records. Use no production DB or object copy without explicit approval and approved de-identification.
2. Keep a Backcountry master flag and phase-appropriate server flags default off on deployed services. Enforce flags in HTML, API, direct downloads and worker jobs. Treat the flag as complementary to authorization. Verify the exact revision and current migration head in MAIN. Separate a reviewed migration invocation or pre-deploy step from any unexpected concurrent web startup.
3. Before a later authorized migration, capture a verified protected backup and record its time, schema and object manifest. Daily backup cadence is a proposal. Agree on an acceptable recovery point and recovery time, retention, storage region, encryption, access and a named operator. Verify PostgreSQL plus object recovery. [Railway point-in-time recovery](https://docs.railway.com/volumes/point-in-time-recovery)
4. Rehearse restore in isolated test targets, including published object references, in-flight jobs, revoked materials and no real outbound mail. Inspect actual restore and smoke outcomes. Coordinate object recovery with the database restore point, quarantine discrepancies and reapply deletions and suppressions before reopening. For a healthy additive schema, an application rollback with flags closed is preferred to a destructive schema downgrade.
5. Obtain each phase's manual sign-off before advancing. For release groups, require security/privacy and governance decisions, rights to datasets and map outputs, MAIN acceptance and tested recovery. Obtain distinct approval for any production pilot deployment. Use a named pilot cohort, documented support and removal path, and clear stop criteria. Review results before general release and obtain explicit production release approval.
6. Monitor errors, authorization denials, queue backlog, file cleanup and backup evidence using redacted logs. If sensitive content is exposed, suppress serving and invalidate derivatives immediately. Previously downloaded copies are outside the application's control.

Phase 00 performed repository and public source inspection, isolated local tests, read-only Railway metadata checks and a MAIN database catalogue check. No production database access, deployment, migration or recovery operation occurred.
