# Codex kickoff --- Phase 00 only

Read BACKCOUNTRY_HUB_PRD.md in full and existing AGENTS.md/repository instructions. You are authorized to perform Phase 00 technical discovery and create supporting documentation only. Do not implement features, install dependencies, provision services, run migrations, change production, push/deploy, or advance to Phase 01. MAIN is the intended testing stack; MAIN-MAIN is production. Verify identifiers from available evidence; stop if ambiguous. Do not expose secrets or access production data. Use read-only inspection and safe local/test checks; ask before any action with side effects.

## Tasks

1.  Inspect repository structure, dependencies, Flask app initialization, routes, templates/static assets, ORM, migration tooling, tests and existing conventions. Record concrete paths and symbols.
2.  Trace authentication, active/expired membership, authorization, user IDs, youth policies, admin permissions, Community Hub activity proposals, registration, waitlists, attendance, notifications and reusable services. Distinguish implemented from planned functionality.
3.  Inspect schema and migration history without modifying data. Identify integration points, constraints, indexes, data retention and risks. Confirm PostGIS availability using safe evidence or read-only test-environment checks; if unavailable propose alternatives and migration implications, do not enable extensions yourself.
4.  Inventory Railway environment separation, storage, email, workers, secrets handling, backup/restore and deployment workflow. Never print credential values. Identify missing access and ask rather than guessing.
5.  Locate regional mountain dataset if available; inspect columns, CRS, provenance, licensing, duplicate and coordinate quality, boundary source. Do not import yet. Evaluate topo providers and licensing/export requirements, private object storage and lightweight queue options. Mark unverified costs and terms.
6.  Map every PRD decision to proposed implementation and dependencies. Identify conflicts with existing functionality, unresolved governance gates and scope risks. Propose additive schema and API design, authorization matrix, geographic restriction strategy, job lifecycle and test plan. Preserve existing application behaviour.
7.  Identify safe Phase 01 work packages and acceptance tests; estimate relative complexity, not unsupported delivery dates. Run existing tests only if safe and isolated; record exact commands and outcomes. No production access or deployment.

## Required documentation

Create or update these Markdown documents in the repository's appropriate documentation location, without overwriting unrelated work:

-   EXISTING_SYSTEM_AUDIT.md --- verified architecture, evidence paths, reusable systems, unknowns.
-   BACKCOUNTRY_TECHNICAL_PLAN.md --- proposed architecture, module boundaries, integration, storage/queue/map options, security and decision traceability.
-   BACKCOUNTRY_SCHEMA_PLAN.md --- logical ER relationships, existing table reuse, proposed additive migrations, constraints, indexes, rollback considerations; no migrations executed.
-   BACKCOUNTRY_RISK_REGISTER.md --- risk, severity, evidence, mitigation, owner, release gate and status.
-   BACKCOUNTRY_PROGRESS.md --- all 12 phases, Phase 00 awaiting acceptance, others not started; actual work, tests, blockers and commits if any.
-   BACKCOUNTRY_TEST_PLAN.md --- functional and negative authorization tests, regression, geographic, upload, recovery and manual acceptance.
-   BACKCOUNTRY_DEPLOYMENT.md --- proposed testing/production isolation, feature flags, pilot, backup/restore and explicit release gates.

## Completion report and stop condition

Report inspected files and findings, documentation paths, actual test results (including not run), verified environment mapping, PostGIS status, recommended architecture and alternatives, unresolved decisions, governance gates and proposed Phase 01 scope. Clearly distinguish facts from assumptions. Confirm no feature code, production changes, migrations or deployment were performed. If unable to inspect a required system, document the blocker and request the minimum access or information needed. Stop and await explicit user approval of Phase 00 and authorization for Phase 01. Do not interpret approval of this PRD as approval to implement subsequent phases.
