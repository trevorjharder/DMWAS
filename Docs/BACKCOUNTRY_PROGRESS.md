# Backcountry Hub progress

PRD v1.0 defines the [roadmap and acceptance gates](BACKCOUNTRY_HUB_PRD.md#14-implementation-roadmap-and-acceptance-gates). Current authorization covers Phase 00. The checkout inspected was `c1f2643`. No commit was created.

| Release | Phase | Status | Acceptance evidence or required result |
| --- | --- | --- | --- |
| 1 Discovery and personal recreation | 00 Audit | Awaiting acceptance, with external evidence outstanding | Seven documents drafted and local baseline run. Source files, crosswalk and initial boundary checked. Railway aliases, same-environment database and MAIN PostGIS absence verified. Dataset reuse, naming and boundary handling remain open. Review technical plan and governance gates. |
| 1 | 01 Geographic foundation | Not started | Idempotent import, accurate sample coordinates, mobile map, public field allowlist and sensitive restrictions. |
| 1 | 02 Peak bagging | Not started | Unique peak counts, ownership and expiry/export regression. |
| 2 Community knowledge | 03 Moderation foundation | Not started | Scoped review, hidden pending content, safe revisions and immediate suppression. |
| 2 | 04 Trip reports | Not started | Multi-peak and unsuccessful trips, independent attachment approval and approved profile links. |
| 2 | 05 GPS library | Not started | Safe parsing, missing-data semantics, disconnected segments, protected downloads and planned styling. |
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
- Phase 00 acceptance and Phase 01 authorization are separate gates. Resolve or explicitly disposition external evidence before using it as an implementation dependency.

## Proposed Phase 01 work packages

The work below is for approval after Phase 00 review. Complexity is relative.

| Package | Complexity | Dependencies and acceptance |
| --- | --- | --- |
| Backcountry module and server feature flag | Low | Use existing Flask initialization and security hooks. With flag off, direct page and API access are closed. Existing public and member paths pass regression. |
| Destination/region/source schema and boundary | Medium | Approve the point-only fallback for MAIN, then pin the reviewed district feature and boundary policy. Validate stable IDs, edge cases, sample coordinates and prior-schema compatibility. |
| Preview, validation and import | High | Confirm reuse rights, workbook datum and curator field ownership, then review naming and boundary cases from the supplied files. Repeat imports are idempotent, overrides persist and failed batches are atomic. |
| Public map, place pages and search | High | Validate topo coverage and usage rights. Bound viewport/search and filters, verify keyboard and mobile behavior and test public allowlists across callouts, API, labels and counts. |
| Basic geographic editor | Medium | Approve permission scope and provenance. Test corrections, archive/restore and reviewed duplicate merge with stable references. |
| MAIN acceptance and recovery | Medium | Confirm environment and backup/recovery evidence before authorized testing deployment. Record actual acceptance at a known revision with synthetic data and obtain Phase 01 sign-off. |

Phase 01 can use a synthetic catalogue while source permissions and editor decisions are under review. Real import and publication require rights and geographic approval. Early sensitive-data protections apply to Phase 01. Phase 03 introduces full moderation and the geographic restriction workflow.
