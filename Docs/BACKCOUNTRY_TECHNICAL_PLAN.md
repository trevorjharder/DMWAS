# Backcountry Hub technical plan

## Phase 05 implementation

Uploads run in a child Python process with a 45-second wall timeout. Linux also limits address space to 512 MiB and CPU time to 30 seconds. The request waits for parsing. There is no durable job queue. Limits are 20 MiB, 100,000 positions including waypoints, 500 segments and 500 waypoints. Source XML is discarded. Private JSON retains timing for preview statistics. Submission replaces the object with trimmed geometry, selected waypoints and no timestamps. Authenticated GPX and KML exports are generated on demand. Preview and profile use local canvases. Explore requests at most 40 simplified tracks per viewport.

This Phase 00 proposal implements the decisions recorded in the [Backcountry Hub PRD v1.0](BACKCOUNTRY_HUB_PRD.md) through the existing DMWAS Flask application. Product decisions follow the PRD. Schema, route shapes, resource limits and provider choices below are proposals pending the relevant acceptance gates.

## Application and API

Use a Backcountry blueprint, domain models and focused services registered from `create_app`, with shared SQLAlchemy, Alembic, Jinja navigation and the existing membership identity. Put the public Leaflet map and mountain profiles under `/explore`. Use `/api/backcountry` for bounded viewport/search and authorized data, with separate public and private serializers. Cap viewport, zoom, pagination and filter values on the server. Use an explicit sort and stable IDs. Keep map provider configuration separate from application queries. Include a keyboard-accessible result list and status text, plus optional user-initiated geolocation. Limit Phase 01 to mountain data, a basic editor and public discovery.

Apply phase flags, capability checks, actor scope and response field allowlists at the data boundary. Filter unauthorized rows before sorting, counting, paginating or building map metadata. Keep any optional public caching limited to public data and version invalidation. Member responses with private status, plans, location or files require private no-store behavior. The existing form CSRF hook only covers form POSTs. Any JSON or additional mutation methods must enforce CSRF explicitly. Reuse database-backed rate limits and separate quota/capacity decisions from frontend controls. [Existing security hooks](../app.py#L686), [shared quota](../rate_limits.py)

Reuse Community Hub proposal, revisions, approval, registration, capacity, waitlists, rosters, attendance and volunteer hours. Convert an owner-approved trip or authorized stewardship task to a proposal exactly once by storing a source link and version. Preview and copy only intended proposal fields. Existing activity details separate public from organizer information. Confirm what can flow between those surfaces, and keep private safety contacts and collaborative notes in Backcountry. An optional informal trip remains private under its collaboration rules. [Activity implementation](../activities.py), [registration service](../registration_service.py), [proposal and publication runbook](community_hub_phase_06.md)

## Phase 01 implementation

- `BACKCOUNTRY_GEOGRAPHIC_ENABLED` defaults to false. It gates public HTML, JSON, administrative views and mutations at the app boundary. The administrator workspace uses the existing active-admin capability. Source previews, source identities, audit records and unapproved aliases stay outside the public response allowlists. Draft, restricted, archived and merged entries do not appear in search, viewport results or counts. An old published slug can redirect only while its surviving record is public. [Routes](../backcountry/routes.py), [application integration](../app.py)
- `/explore` lists approved mountains by name, alias, minimum elevation and minimum prominence. Its opt-in location control centres the map in the browser. The map uses bounded viewport results, clustered markers, collision-aware labels, text callouts and links to permanent profile URLs. The map base and shaded relief come from Natural Resources Canada. Both provider records identify the Open Government Licence for Canada. [Leaflet code](../static/backcountry.js), [CBMT](https://open.canada.ca/data/en/dataset/296de17c-001c-4435-8f9a-f5acab632e85), [MRDEM](https://open.canada.ca/data/en/dataset/18752265-bda3-498c-a4ba-9dfe68cb98da)
- The package pins DataBC legal district feature 301 from provincial layer 16, exchanged as WGS 84 longitude and latitude. The gzip file expands to canonical GeoJSON with SHA-256 `297fa20db9d5c0ddc1e15e4750aba1cce2b50cb8294608254b6f6e51e20fcbf0`. Replace it at a new boundary version and review approved points before changing the active region version. Phase 01 uses a provisional 25 m review band and blocks applying or publishing those points pending coordinate review. [Boundary code](../backcountry/geography.py), [Provincial source](https://delivery.maps.gov.bc.ca/arcgis/rest/services/whse/bcgw_pub_whse_legal_admin_boundaries/MapServer/16), [Boundary licence](https://open.canada.ca/data/en/dataset/d1aff64e-dbfe-45a6-af97-582b7f6418b9)
- The administrator can create and correct records by coordinate entry or a first-party district outline, grant publication of approved aliases, archive and restore records, and merge duplicates with an audit trail. Merged names are private until reviewed. The admin map uses no external tiles. The source preview accepts CSV or read-only XLSX. Openpyxl with defusedxml supports Excel and the archive, size and row limits cap resource use. Unknown or unsupported workbook columns are ignored. CSV and Excel imports require reviewed source IDs to apply. [Editor](../backcountry/routes.py), [Import parser](../backcountry/intake.py), [Openpyxl XML security guidance](https://pypi.org/project/openpyxl/)

## Phase 02 implementation

- The default-off `BACKCOUNTRY_PERSONAL_ENABLED` flag gates the personal dashboard, mutations, shared ascents and export. The geographic flag gates catalogue queries, new mountain links and the personal map. Owners can still export or manage their own records while geography is disabled. Existing public API payloads stay independent of member status. [Personal routes](../backcountry/personal_routes.py)
- Active members can add their own ascents and wishlist entries. Ascents are private by default. An active adult can choose an individual link or mark a record for their separately enabled history link. Shared views require an active adult on both ends and show only current public mountain names and the permitted date. Private notes and wishlists stay with their owner. All personal responses are non-cacheable. [Membership policy](../permissions.py)
- Signed-in expired or inactive members can export their own records. Signing in directly from the export page creates a restricted session when eligibility has lapsed. It grants access only to export and sign-out and checks eligibility again per request. The JSON export preserves the member's own notes and dates and omits hidden mountain names, identifiers and coordinates, other members' records and share tokens. Renewal restores full member access. [Login and session handling](../app.py)
- The map shows text and symbols as well as colour. Bagged takes precedence on a marker and the wishlist badge remains visible. The dashboard counts distinct destinations and all ascents separately, groups known years and derives milestones from current records. The trip-report reminder is a personal flag and report creation begins in Phase 04. [Map client](../static/backcountry.js), [personal data model](../backcountry/personal.py)

## Phase 03 implementation

The [moderation blueprint](../backcountry/moderation_routes.py) uses existing member sessions, server-side feature flags, CSRF validation and private, non-cacheable responses. Active adults can propose a replacement overview or access note, report a concern or request removal. The catalogue editor retains control of authoritative names, coordinates and measurements. Members see their own submissions and a new-feedback notice in navigation. No email is sent.

| Permission | Scope in Phase 03 |
| --- | --- |
| Moderator | Triage flags and removal requests on visible mountains. Claim, request changes, resolve or immediately hide a reported mountain. |
| Geographic editor | Review both text fields independently, handle concerns and manage visibility on non-confidential mountains. No access to the existing administrator catalogue or membership operations through this grant. |
| Stewardship coordinator | Grant can be recorded now. No Phase 03 review access from this role. Stewardship assessment is Phase 09. |
| Active adult administrator | Manage grants, assign reviews to eligible reviewers and handle confidential geography. The self-review ban applies to administrators too. |

Reviewers claim an item before a decision. They can release it, leave internal notes or request a new revision. A submitted replacement leaves the last approved text visible. Approval requires an unchanged mountain and submission. Published text, the revision reference and audit records commit together. Withdrawal or suspension clears only the field still controlled by that submission. A later independent edit ends that control. Draft text stays private, including earlier drafts of a submitted proposal.

The [visibility policy](../backcountry/moderation.py) filters catalogue rows before limits, search, bounding-box calculations, shared histories and export lookups. Public and active-member audiences are supported. Restricted locations are withheld entirely until a safe generalization policy is approved. Confidential cases are limited to administrators. Keep locations that must not be collected out of the catalogue. Emergency suppression overrides the audience until explicit restoration. The moderation flag controls actions and navigation. It never bypasses existing restrictions.

## Phase 04 implementation

Active adult members can start from a mountain, journal, dashboard or their own ascent. A route name is free text until Phase 05. A private draft uses version checks for autosave. Submission creates a stable snapshot. Only an explicit confirmation for a dated summit adds a private ascent, with same-day duplicate checks. Rating distributions show sample counts and the most recent trip date for overlapping peaks. Only approved counts appear publicly.

Photos, comments and author replies require their own moderator decisions. A replacement edition does not inherit another edition's attachments or comments. The application rechecks all linked mountains on report, component and photo access. Bookmarks and helpful votes follow the report. A moderator can open a flagged submission and suspend the underlying material.

Pillow runs in a short-lived process with a 20-second timeout and Linux resource caps. Uploads are limited to one still photo per request, 15 MiB, 40 megapixels and ten per version. Only the normalized JPEG up to 2400 px is stored. The S3 SDK uses private service credentials and the application proxies reads. No original file, client filename or public object link is retained. The account quota reserves room for a 6 MiB derivative within 250 MiB. Review object reconciliation and retention before launch.

## Proposed authorization matrix

Capabilities from `permissions.py` remain the source of membership status. Evaluate destination, content revision, geographic visibility and ownership on every access. A delegated role is a limited grant, independent of administrative access elsewhere.

| Actor | Reads | Writes and approvals |
| --- | --- | --- |
| Public, pending, declined or suspended without an applicable entitlement | Public topo map, approved basic mountain fields/search, authorized aggregate counts, publishable advisories. | None in member workflows. |
| Active eligible member | Public data plus detailed approved reports, route geometry and downloads subject to restrictions. Own private records and explicitly shared content. | Propose corrections, contribute and manage own records. Own ascent confirmation. Ordinary contributors cannot approve themselves. |
| Active youth or unknown age | Public data and any non-social member features approved for the class. | Social and collaborative features are gated until youth eligibility and consent are approved. Use recorded eligibility. |
| Expired member | Public data and export of own personal records, excluding restricted third-party material. | May request and retrieve own export. Premium edits and browsing begin again after renewal. |
| Plan owner | Own plan and safety details, with control of explicitly permitted sharing. | Invite, assign role, edit, delete and submit proposal. |
| Co-planner and participant | Assigned itinerary, research and checklist areas. Safety data requires a separate grant. | Co-planner edits shared itinerary and checklist. Participant comments, contributes research and manages own checklist. Invitation power requires delegation. |
| Geographic editor, moderator or stewardship coordinator | Scoped queue items and relevant evidence. Access to exact geography requires specific permission. | Geographic editor curates destinations/routes and sourced advisories. Moderator reviews approved categories and submission components. Stewardship coordinator manages assessment and authorization evidence. Each transition is audited. |
| Active administrator | Settings, role grants and work items appropriate to explicit operational permission. | Manage Backcountry permissions/settings. Access to private plans, contacts or unrelated member/payment records requires its own authority. |
| Worker identity | Only required job inputs, using scoped service credentials and current effective permissions. | Claim, validate, retry, finalize and clean up. At release, enforce current visibility, entitlement and source version. |

Existing inactive sign-in only creates limited sessions for renewal or messaging history. Add an explicitly scoped export capability and entry path in Phase 02 so expired accounts can authenticate for export independent of those conditions. Returning from export or renewal must preserve the existing access boundaries. Test the legacy active/no-term case, applicants without adult eligibility, suspension mapping, pending accounts, admin role scoping and cross-user requests. [Sign-in and limited session](../app.py#L934), [existing capabilities](../permissions.py)

## Geographic data and provider decisions

The approved scope is the Regional District of Mount Waddington. The selected candidate source is DataBC's provincial legal district feature 301 (RDMW), which was inspected and used for the Phase 00 point checks. Use the provincial legal regional-district polygon as the proposed source of the versioned boundary. The provincial warehouse publishes the ABMS_REGIONAL_DISTRICTS_SP polygon layer with a native spatial reference of EPSG:3005. The catalogue identifies the Open Government Licence for British Columbia. The LTSA reference list identifies the Regional District of Mount Waddington as code 0020. Verify the matching source feature and its version, shoreline/marine coverage and edge treatment before adopting the polygon. The B.C. Gazetteer and Canadian Geographical Names Database can cross-check known place names. The supplied workbook has 114 rows and the KMZ has 157 placemarks. The point checks found 75 workbook rows and 101 KMZ points inside the provincial polygon. Review apparent aliases, the one pair with conflicting boundary classification, out-of-district rows and permitted coverage separately in the import preview. Use the Excel file for initial tabular import design and the KMZ for comparison. Maintain a reviewed identity mapping across source versions because rank and autogenerated placemark IDs may change. Publisher reuse terms and local corrections still need confirmation. [Dataset audit](EXISTING_SYSTEM_AUDIT.md#regional-mountain-dataset-evidence). [B.C. regional districts catalogue](https://open.canada.ca/data/en/dataset/d1aff64e-dbfe-45a6-af97-582b7f6418b9), [provincial polygon layer](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/474), [LTSA district reference](https://help.ltsa.ca/parcelmap-bc/regional-district), [B.C. Gazetteer](https://open.canada.ca/data/en/dataset/d92224ee-03ef-4904-be53-b677d8e01ac4), [Canadian Geographical Names Database](https://natural-resources.canada.ca/maps-tools-publications/tools-applications/canadian-geographical-names-database)

Use a reviewable import preview. Record a version and checksum, validate columns, coordinate order and declared native CRS, transform to EPSG:4326, quarantine invalid or out-of-bound data and report counts. Review duplicate IDs, alias/name collisions and near-coincident points. Keep source values and curator overrides distinct for safe repeat upserts. Preserve references and alias/slug redirects through reviewed merges. Verify sources and approved publication for Indigenous names and context before any display. Never derive a public label or count from undisclosed data.

MAIN PostgreSQL 18.6 has no available or installed PostGIS extension. Prefer a portable point-only catalogue for Phase 01 with checked lon/lat, a versioned GeoJSON boundary, a database bounding-box filter and an exact server-side polygon predicate. Hold near-edge cases for review under the approved policy. For later spatial operations, reassess PostGIS hosting compatibility and approval, migrate with an additive geometry backfill, then verify route intersections, clipping, geodesic measurements and performance. PostGIS `ST_Covers` includes the boundary edge and fits an inclusive edge policy. [MAIN verification](BACKCOUNTRY_DEPLOYMENT.md#main-database-verification) [Spatial predicate reference](https://www.postgis.net/docs/ST_Covers.html), [schema plan](BACKCOUNTRY_SCHEMA_PLAN.md)

| Option | Proposed use and verification |
| --- | --- |
| NRCan Canada Base Map – Transportation and Elevation layers | Start evaluation with openly licensed web layers. Verify district coverage, zoom, projection compatibility, attribution, performance and cache/export terms for the exact endpoint. Federal licence terms require source attribution for covered data. [NRCan basemaps](https://natural-resources.canada.ca/science-data/data-analysis/geospatial-data-tools-services/basemaps-canada), [Open Government Licence](https://open.canada.ca/en/open-government-licence-canada/) |
| CanVec or approved source layers, rendered by the application | Candidate for controlled attributed exports. Account for processing, styling, storage and update work. CanTopo and Toporama downloads are legacy data with currency limitations. [NRCan topographic data](https://natural-resources.canada.ca/maps-tools-publications/maps/atlas-canada/read-about-topographic-maps) |
| MapTiler Cloud | Optional comparison for topo web coverage and service performance. Terms distinguish subscription, static images, print and offline rights. Confirm whether member PDF and ZIP delivery are covered before using imagery. [MapTiler terms](https://www.maptiler.com/terms/cloud/) |
| Private Railway Buckets or Cloudflare R2 | Compare isolated S3-compatible buckets for MAIN and MAIN-MAIN. Check region and data residency, scoped credentials, CORS, retention/deletion, signed URL behavior, backups and costs on the actual plan. R2 supports presigned PUT/GET and documents URL bearer-token behavior. A location preference needs separate residency verification. [Railway Buckets](https://docs.railway.com/storage-buckets), [R2 signed URLs](https://developers.cloudflare.com/r2/api/s3/presigned-urls/), [R2 data localization](https://developers.cloudflare.com/data-localization/how-to/r2/) |
| PostgreSQL durable queue | Prefer if no suitable existing queue is found. Claims use short locking transactions and expiring leases. PostgreSQL documents `SKIP LOCKED` for competing queue consumers. Use bounded CLI runs if cadence suffices or a separate worker if required. [PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html), [Railway cron behavior](https://docs.railway.com/cron-jobs) |
| Existing queue or Redis-backed worker | Reuse a compatible existing service if verified. Consider Redis only if workload tests warrant the operational cost. Keep durable resource permissions, job outcomes and publication state in PostgreSQL. |

District benchmark coverage, provider plan entitlements, costs, service quotas, account availability and specific export rights remain unverified. Keep map imagery out of exported packages until approved. Never send private coordinates, user tracks or safety data to a basemap API.

## Files, worker and publication

The approved limits are 10 photos per report, 15 MB per photo and 20 MB per GPS file. The existing app permits 4 MiB per request globally. Use a separately bounded Backcountry ingress or a private staging flow with scoped upload intent and server-enforced finalization. Cap individual requests, total pending and retained bytes, file counts, pixel dimensions, points and parser runtime. An initial benchmark candidate is one file per upload, 40 megapixels per photo, 100,000 GPS points per file, 60 seconds and 512 MiB for each isolated processing task. Validate those proposed caps against representative data and provider constraints before rollout. Reserve per-user/per-report staging quota before uploads, verify declared and actual size, and clean up abandoned objects. The ten-photo limit implies up to 150 MB of source photos per report before any separately capped GPS uploads. [App request cap](../app.py#L627)

Accept only approved formats in quarantine and inspect actual content. Use a secure XML parser with external loading disabled for GPX/KML, preserve disconnected segments, scrub private waypoints and identifying metadata, and emit sanitized derivatives. Produce independent reviewable attachments. Keep source bytes and derivatives private, with controlled retention, and advance visible approved references atomically. Serve revocable sensitive content through an authenticated proxy. Use short-lived bearer URLs for eligible lower-risk downloads only after rechecking access. Recheck at job creation, claim, publication and retrieval, and permit only current source versions. Safeguard current public material while approved revisions replace it. Immediate suppression takes precedence over revision display and invalidates all served derivatives and counts.

Queue states are queued, leased, succeeded, retry scheduled, failed and cancelled. Use a unique operation key plus source revision and expiry. Claim with a short DB transaction, process outside it, record output under an unpublished object key, and finalize with a matching lease token in one database write. Recover expired leases, bound attempts and time, and reap orphaned objects. Alert an operator on terminal failures without logging exact geometry or contact details. Use jobs for GPS and images, exports, large imports, notifications and advisory reviews. Advisory review dates create work items. They leave closure decisions to authorized reviewers.

## Decision traceability

IDs below match the product register in PRD §2. Phase assignments refer to the [PRD roadmap](BACKCOUNTRY_HUB_PRD.md#14-implementation-roadmap-and-acceptance-gates).

| ID | Proposed implementation and dependency |
| --- | --- |
| 01 | Public allowlist and active-member entitlements, enforced in queries, APIs and files. Confirm suspension/youth mapping. |
| 02A | Typed destination spine, with mountains and the approved district as the only initial data. |
| 02B | Member destination corrections through versioned review. Phase 01 editor uses limited curated import. Phase 03 adds shared moderation. |
| 03 | Owner-recorded ascents, with date precision and no evidence requirement. |
| 04 | Private defaults and explicit item/history sharing with eligibility checks. |
| 05 | Personal totals and idempotent milestones derived from events. Leaderboards are out of scope. |
| 06 | Versioned report moderation, with approved content projections and component approval. |
| 07 | Five optional anchored dimensions, showing distributions, count and time window. Confirm display labels and anchors. |
| 08 | Unique member helpful vote, bookmarks, report discussion and moderation scoped to content. |
| 09 | Report/destination links with individual dates and outcomes. Preserve useful unsuccessful reports. |
| 10 | Dated independent observations linked to authorized locations/segments, separate from advisories. |
| 11 | Permanent route, multiple tracks and one explicitly selected representative track. |
| 12 | Recorded/planned/modified/unknown provenance and a clear visual distinction for planned paths. |
| 13 | Route and track status checked before geometry, files, metadata or links can be served. |
| 14 | Durable conversion to both formats with bounded processing and geometry/metadata validation. |
| 15 | Independently reusable road and foot connections, with ordered planner segments and separate statistics. |
| 16 | Preview, endpoint trim and waypoint removal with versioned source/derivative metadata. |
| 17 | Plan-owner, co-planner and participant scopes with explicit invites, edit versions and separate safety control. |
| 18 | Idempotent plan-to-activity proposal link with existing review, registration and attendance. |
| 19 | Preference-gated dashboard/email notifications, deduplicated and rechecked at delivery. |
| 20 | Optional separately protected safety plan with manual lifecycle and clear limitations. |
| 21 | Async GPX/KML, printable PDF, selected research and ZIP with attribution, expiry and permissions at delivery. |
| 22 | Completion captures actual dates and outcomes. Each participant confirms their own ascents and contributions. |
| 23 | Scoped grants for moderator, geographic editor and stewardship, with active admin settings control. |
| 24 | Immutable revisions, feedback and current approved version. Suppression overrides serving immediately. |
| 25 | Society-approved risk criteria, with uncertainty and claims needing review queued. |
| 26 | Geographic visibility policy independent of membership on every representation, including counts and derivatives. |
| 27 | Source-backed advisories with public projections and redaction. Review date never lifts a closure by itself. |
| 28 | Assessed opportunity, authorization evidence, then existing volunteer activity and hours workflow. |
| 29 | Contributor-owned work with approved licence, attribution, withdrawal and retention rules. |
| 30 | Minimized aggregate events, cohort suppression and no private-history browsing for analytics. |
| 31 | Flask modules on shared identity, ORM, pages and configuration. |
| 32 | MAIN catalogue check confirmed PostGIS is unavailable on the current instance. Approve portable Phase 01 points and review the PostGIS hosting path before advanced spatial schema work. |
| 33 | Private S3-compatible objects, scoped environment credentials and versioned metadata. |
| 34 | Durable lightweight jobs with retries, leases and atomic publication. Verify available worker infrastructure. |
| 35 | Limited-session export capability with personal field allowlist and third-party redaction. |
| 36 | Default-off server flags per releasing scope, exercised in APIs and jobs as well as UI. |
| 37 | Explicit production authorization with exact revision, migration/recovery evidence and operator. |
| 38 | Automated baseline and feature/security suites plus manual MAIN acceptance. |
| 39 | Phases 00–11 grouped into four releases as recorded in progress. |
| 40 | Written acceptance and next-phase authorization before any milestone advancement. |
| 41 | Authoritative PRD with linked evidence, implementation, schema, risk, test and deployment records. |
| 42 | Record proposed requirement changes and their effect on tests and release gates before seeking approval. |
| 43 | Approved limited pilot and review before separately approved general rollout. |
| 44 | PRD and kickoff govern implementation and phase authorization. |

See the [risk register](BACKCOUNTRY_RISK_REGISTER.md), [test plan](BACKCOUNTRY_TEST_PLAN.md) and [deployment plan](BACKCOUNTRY_DEPLOYMENT.md) for owners, checks and operational gates.
