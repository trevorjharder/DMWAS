# Backcountry Hub progress

PRD v1.0 defines the [roadmap and acceptance gates](BACKCOUNTRY_HUB_PRD.md#14-implementation-roadmap-and-acceptance-gates). The owner authorized Phase 01 on November 30, 2026. Implementation started from `6d8eaa4` (Phase 00). Phase 01 is committed at `6f8b9e0`. The owner authorized Phase 02 after verifying the Phase 01 baseline.

| Release | Phase | Status | Acceptance evidence or required result |
| --- | --- | --- | --- |
| 1 Discovery and personal recreation | 00 Audit | Closed for Phase 01 kickoff | Seven documents drafted and local baseline run. Source files, crosswalk and initial boundary checked. Railway aliases, same-environment database and MAIN PostGIS absence verified. Dataset reuse, naming and boundary handling remain open. Review technical plan and governance gates. |
| 1 | 01 Geographic foundation | Deployed to MAIN. Public catalogue verified. | All 157 island peak coordinates matched the approved snapshot. See the Phase 02 deployment checks below. |
| 1 | 02 Peak bagging | Accepted on December 15, 2026. | The owner confirmed signed-in testing and authorized Phase 03 after the MAIN checks below. |
| 2 Community knowledge | 03 Moderation foundation | Accepted December 15, 2026. | MAIN and GitHub main matched `819df48`. CI passed. Read-only inspection confirmed schema `13bcda031f06`. The owner authorized Phase 04. |
| 2 | 04 Trip reports | Deployed to Testing (MAIN) through 77ec158. | Includes the Explore prompt after saving an ascent. Private photo storage verification remains open. |
| 2 | 05 GPS library | Implemented locally behind a disabled flag. | [Local verification](BACKCOUNTRY_TEST_PLAN.md#phase-05-verification) and [Testing checklist](BACKCOUNTRY_DEPLOYMENT.md#phase-05-rollout). Hosted acceptance pending. |
| 2 | 06 Conditions/advisories | Not started | Risk-appropriate review, dates, public advisories and redaction. |
| 3 Backcountry planning | 07 Personal planner | Not started | Separate totals, geometry gaps, authorized exports and private plan access. |
| 3 | 08 Collaboration | Not started | Scoped collaboration, version conflicts, single proposal conversion and own-ascent confirmation. |
| 4 Community impact | 09 Stewardship | Not started | Authorization before work, volunteer activity integration and audit. |
| 4 | 10 Achievements/analytics/notifications | Not started | Idempotent milestones, suppressed identifying metrics, preference and permission-aware notifications. |
| 4 | 11 Final review | Not started | Verified restore, full regression, governance gates and explicit approval. |

## Phase 00 record

- Read the PRD and kickoff, then inspected app initialization, templates/assets, identity, migrations, activity/registration and messaging workflows, CI, tests and deployment runbooks. [Existing system audit](EXISTING_SYSTEM_AUDIT.md)
- Mapped every approved decision to a proposed implementation and dependency. Drafted authorization, data, jobs and release designs. [Technical plan](BACKCOUNTRY_TECHNICAL_PLAN.md), [schema plan](BACKCOUNTRY_SCHEMA_PLAN.md), [deployment plan](BACKCOUNTRY_DEPLOYMENT.md)
- The isolated SQLite run used Python 3.14.0. Pytest reported 171 passed and six deselected. The wrapper hit a Windows cleanup error after pytest. The temporary directory was removed after process exit. [Exact command and skipped coverage](BACKCOUNTRY_TEST_PLAN.md)
- Audited the supplied 114-row workbook and 157-point KMZ against each other, their likely upstream files and the BC district polygon. Publisher reuse terms and editor decisions on aliases, outside points and coverage remain open. [Dataset audit](EXISTING_SYSTEM_AUDIT.md#regional-mountain-dataset-evidence)
- On November 30, 2026 the owner confirmed Testing is MAIN and Production is MAIN-MAIN. The Testing web service references its Postgres service. A read-only check identified PostgreSQL 18.6, Alembic head `c09f6a7b8c9d`, and no available or installed PostGIS. Email recipient isolation and recovery remain unverified. [Deployment evidence](BACKCOUNTRY_DEPLOYMENT.md#main-database-verification)
- Phase 00 involved documentation and read-only inspection, including isolated local tests. No dataset import, feature changes, migrations, dependency installation, provisioning, production data access, push or deployment occurred. [Risk register](BACKCOUNTRY_RISK_REGISTER.md)
- The owner authorized Phase 01. Dataset reuse and recovery remain release dependencies.

## Phase 05 record

The owner authorized the GPS library after the Phase 04 deployment. Members can propose routes, upload tracks, trim private previews, select waypoints, save routes, flag concerns and link approved routes to published reports. Geographic editors review routes and tracks independently, choose representative tracks, link roads and merge duplicates. Explore shows optional simplified paths. Full geometry and downloads require renewed access checks. No deployment or hosted configuration changes were made for this phase.

## Phase 04 record

Local implementation and [verification](BACKCOUNTRY_TEST_PLAN.md#phase-04-verification) covered 214 passing tests across runs. PostgreSQL migration and concurrency checks and Edge desktop and mobile workflows passed. Testing subsequently reached migration `24bcda041f07` with the report features enabled. CI passed for `77ec158`. Complete the private storage checks in the [rollout checklist](BACKCOUNTRY_DEPLOYMENT.md#phase-04-rollout) before hosted media acceptance.

### Original plan

Start from `819df48`. Reuse the Phase 03 queue for reports, photos, discussions and concerns. Build private autosaved drafts and reviewed trip versions, individual peak outcomes, member search, rating distributions, explicit personal ascent confirmation and revocable photo access. Check every linked peak before displaying a report or derivative. Test membership, review conflicts, independent photo decisions, browser entry points, regressions and migrations before Testing acceptance. Route records and GPS processing belong to Phase 05.

## Phase 03 record

The owner accepted Phase 02 and authorized Phase 03 from `afb6dcd`. Keep moderation disabled by default. Use mountain descriptions and access notes as the first independently reviewed contributions. Add scoped grants, a priority queue for flags and removal requests, revision history, contributor feedback and geographic controls. Check denial, competing reviews, immediate hiding across public and personal views, regression and reversible migrations before MAIN testing. Reports and attachments remain Phase 04.

### Local completion report

- The [review desk](../backcountry/moderation_routes.py) supports administrator delegation, claims and assignment, revision decisions, private notes, in-app feedback, flags, withdrawal, suspension and audited visibility changes. Published text stays visible while a replacement awaits approval. Restrictions remain enforced when moderation is disabled.
- All 210 tests passed across ten modules, including ten new moderation tests. The run reported six warnings in the existing site, directory and community profile suites. Temporary PostgreSQL 18 checks verified migrations and concurrent claims and approvals. Edge checks covered mobile and desktop review flows. [Test evidence](BACKCOUNTRY_TEST_PLAN.md#phase-03-verification)
- No hosted migration, push, deployment or production change was made for this phase. Follow the [MAIN rollout](BACKCOUNTRY_DEPLOYMENT.md#phase-03-rollout) with synthetic records. Confirm governance decisions before real contributions and obtain owner acceptance before Phase 04.

## Phase 02 record

- The owner authorized implementation after a clean Phase 01 check. All 10 Phase 01 geographic tests passed before implementation. The Phase 01 revision had already reached MAIN with its geographic flag off. Hosted acceptance and real-data clearance remain open.
- Added active-member ascent forms, private notes, multiple ascents per mountain, independent wishlists, personal map markers and filters, dashboard totals and milestones. Record a reminder for a later trip report. Phase 04 provides report creation.
- Added member-only sharing by individually revocable links or an explicitly enabled history link. Both accounts must remain active adult members. Added scoped export sign-in after expiry, with current catalogue visibility applied to third-party data. [Technical plan](BACKCOUNTRY_TECHNICAL_PLAN.md#phase-02-implementation)
- The local revision adds personal tables and supports catalogue merges and account deletion. [Schema](BACKCOUNTRY_SCHEMA_PLAN.md#phase-02-implementation), [verification](BACKCOUNTRY_TEST_PLAN.md#phase-02-verification), [rollout](BACKCOUNTRY_DEPLOYMENT.md#phase-02-rollout)

### December 15, 2026 — Phase 02 deployment checks

- Railway Testing (MAIN) and GitHub `main` both ran revision `afb6dcd`. The [GitHub test run](https://github.com/trevorjharder/DMWAS/actions/runs/49716673457) passed. A read-only check of the Testing PostgreSQL service confirmed Alembic revision `f2bca9921e45`.
- The application checks pooled connections before reuse. In a disposable local PostgreSQL 18 cluster, the first Explore and map API requests after idle SSL disconnects succeeded with the fix. The first API request after a restart also succeeded. All 200 local tests passed.
- Three live checks each of `/explore` and `/api/backcountry/mountains` returned HTTP 200. Each API response contained 157 distinct slugs and matched the snapshot coordinates to five decimal places. A mountain profile loaded. Anonymous requests to the dashboard, wishlist and export redirected to login, and the personal map API returned HTTP 401.
- All 23 geography and personal tests passed inside the deployed Testing web service with synthetic accounts and isolated SQLite databases. They covered repeated ascents on one peak, cross-account access, wishlist changes, sharing and revocation, expiry, redacted export and renewal.
- The live HTTP checks were signed out. The owner subsequently confirmed signed-in testing and accepted Phase 02. Production was unchanged.

## Phase 01 record

- Added a default-off geographic flag, an Explore page and public map API, mountain profiles, a keyboard-friendly server-rendered result list, and an administrator catalogue editor. The map uses the official district boundary, Natural Resources Canada map tiles and shaded relief. [Technical plan](BACKCOUNTRY_TECHNICAL_PLAN.md#phase-01-implementation)
- Added a portable point schema, reversible additive migration and a bounded CSV/XLSX review flow. Repeat applies and concurrent stale previews preserve curated values and protect source identity. The original workbook was inspected read-only. All 114 rows were held for reviewed source IDs, 26 were outside the 25 m review band and outside the district, and 24 were in the review band on either side. No real peaks were imported. [Schema](BACKCOUNTRY_SCHEMA_PLAN.md#phase-01-implementation), [test evidence](BACKCOUNTRY_TEST_PLAN.md#phase-01-verification)
- Local verification passed 187 tests, followed by 10 focused tests on the final geographic code. Disposable PostgreSQL migration and concurrent import checks and desktop/mobile browser acceptance checks also passed. [Verification](BACKCOUNTRY_TEST_PLAN.md#phase-01-verification)
- MAIN rollout remains gated by verified backup/recovery and Testing deployment isolation. The source reuse terms, datum, name approvals and reviewed record IDs remain pending for real data. No push, deploy, remote migration or production access occurred. [Deployment plan](BACKCOUNTRY_DEPLOYMENT.md#phase-01-rollout)

## Phase 01 work packages and acceptance

| Package | Complexity | Dependencies and acceptance |
| --- | --- | --- |
| Backcountry module and server feature flag | Low | Use existing Flask initialization and security hooks. With flag off, direct page and API access are closed. Existing public and member paths pass regression. |
| Destination/region/source schema and boundary | Medium | Portable point fallback implemented. The pinned district feature and 25 m review band were exercised on the source workbook and synthetic cases. Review the edge policy before applying real rows. |
| Preview, validation and import | High | Confirm reuse rights, workbook datum and curator field ownership, then review naming and boundary cases from the supplied files. Repeat imports are idempotent, overrides persist and failed batches are atomic. |
| Public map, place pages and search | High | Validate topo coverage and usage rights. Bound viewport/search and filters, verify keyboard and mobile behavior and test public allowlists across callouts, API, labels and counts. |
| Basic geographic editor | Medium | Approve permission scope and provenance. Test corrections, archive/restore and reviewed duplicate merge with stable references. |
| MAIN acceptance and recovery | Medium | Confirm environment and backup/recovery evidence before authorized testing deployment. Record actual acceptance at a known revision with synthetic data and obtain Phase 01 sign-off. |

Phase 01 can use a synthetic catalogue while source permissions and editor decisions are under review. Real import and publication require rights and geographic approval. Early sensitive-data protections apply to Phase 01. Phase 03 introduces full moderation and the geographic restriction workflow.
