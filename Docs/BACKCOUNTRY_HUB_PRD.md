# Backcountry Recreation Hub --- Product Requirements Document

**Mount Waddington Access Society \| Version 1.0 \| 28 November 2026**

Status: product decisions approved; implementation not started. This document governs Codex development. Technical proposals remain subject to Phase 00 discovery. No production deployment or milestone advancement without explicit approval.

## 1. Purpose and scope

Build a regional community knowledge platform that addresses scarce North Island backcountry information. Enable discovery, research, planning, exploration and contribution. Support the society's pillars in order: Community (connections and shared recreation), Education (local knowledge and preparation), Conservation (responsible access and sensitive information), Stewardship (authorized improvements). Start with mountains in the Regional District of Mount Waddington; support future destination types without implementing them now. Integrate with the existing MWAS Flask/PostgreSQL website, accounts, membership and Community Hub. MAIN is testing; MAIN-MAIN is production. Verify actual environment identifiers before any operation.

## 2. Authoritative decision register

  ------------------------------------------------------------------------------------------------------------------
  ID                      Option                  Approved decision
  ----------------------- ----------------------- ------------------------------------------------------------------
  01                      B                       Hybrid membership access

  02A                     B                       Mountains first, expandable architecture

  02B                     B                       Community contributions with approval

  03                      A                       Honour-system summit verification

  04                      B                       Member-controlled visibility

  05                      B                       Personal achievements and milestones; no competitive leaderboard

  06                      B                       Trip reports approved before publication

  07                      B                       Multi-dimensional difficulty assessment

  08                      B                       Helpful votes and discussion

  09                      B                       Multiple mountains per report

  10                      B                       Independent condition updates

  11                      B                       Routes with multiple GPS tracks

  12                      B                       Recorded and planned tracks

  13                      B                       Route and track approval before publication

  14                      B                       Automatic GPX and KML conversion

  15                      B                       Independent linked road and hiking segments

  16                      B                       Basic track editing tools

  17                      C                       Collaborative trip planning

  18                      B                       Integrated Community Hub activity proposals

  19                      B                       Configurable trip-related notifications

  20                      B                       Optional structured safety plan; no monitoring

  21                      B                       Complete offline trip package

  22                      B                       Guided trip completion

  23                      B                       Delegated permission groups

  24                      B                       Revision approval workflow

  25                      C                       Risk-based condition moderation

  26                      B                       Granular geographic restrictions

  27                      B                       Public publishable advisories

  28                      B                       Integrated stewardship workflow

  29                      B                       Contributor ownership with platform licence

  30                      B                       Privacy-conscious community analytics

  31                      A                       Integrated modular monolith

  32                      B                       PostGIS preferred with compatibility review

  33                      B                       Private object storage

  34                      B                       Lightweight background worker

  35                      B                       Expired members retain personal data export

  36                      B                       Phased releases with feature flags

  37                      B                       Explicit production release approval

  38                      B                       Automated tests and manual acceptance

  39                      B                       12 phases in four release groups

  40                      B                       Explicit approval between milestones

  41                      B                       Master PRD and supporting technical documentation

  42                      B                       Controlled requirement changes

  43                      B                       Pilot group then general release

  44                      B                       Comprehensive PRD and Codex kickoff instructions
  ------------------------------------------------------------------------------------------------------------------

Confirmed configurable limits: 10 photographs per report, 15 MB per photograph, 20 MB per GPS file. Also impose aggregate request, pixel, point-count, processing-time and memory limits; determine these during discovery.

## 3. Access and permissions

Public visitors: topo map, approved basic mountain information, search/filter, approved report/route counts, publishable advisories. Active members: detailed approved reports, discussion, route geometry and downloads, contributions, personal ascents/wishlist/dashboard and trip planning. Expired members: public access and export of their own personal data, no premium browsing or editing; preserve records and restore entitlement on renewal. Suspensions follow existing policy. Personal export must not include restricted third-party content. Enforce entitlement and object-level permission on every protected endpoint, download, export, search and background job. Never rely on hiding UI controls. Private by default for personal ascents and plans; allow individual or history-level sharing subject to member permissions. No automatic admin access to private plans or emergency contacts. Reuse existing identity and membership logic; do not create parallel accounts. Confirm youth eligibility and consent rules before enabling social/collaborative features for minors.

## 4. Geographic foundation and mountain directory

Use existing regional mountain dataset after source/licence, coordinate and boundary validation. Preserve useful source attributes. Stable destination ID, slug, type, canonical name, aliases, coordinates, elevation, prominence/isolation where available, region/range, description, cover image, general access, restrictions, provenance and update date. Multiple names with language, Nation where appropriate, source, publication permission, preferred display, optional pronunciation/context. Never infer authorization to publish Indigenous knowledge. Authoritative geographic fields edited by authorized editors; members propose descriptions, photos, corrections and access notes for approval. Calculated counts and personal status separate from source data.

Public Leaflet topo map with district boundary, water/topography as licensed, marker clustering, collision-aware labels, search by name/alias, elevation/prominence filters and member-only personal status filter. Mobile responsive; optional geolocation with consent. Load by viewport and zoom; route layers toggleable and restricted to active members. Mountain callout includes basic facts, authorized counts, personal status, recent authorized updates, Bag action and links to routes/reports/full profile. Permanent shareable profile URL (e.g. /explore/mountains/pinder-peak); sections overview, routes, reports, conditions, gallery, my activity, gated by audience. Never expose restricted geometry or names through counts, labels or metadata.

Admin import CSV/Excel with preview, validation, provenance, duplicate detection by names/aliases/proximity, repeatable upsert with stable source IDs, transaction and error report. Coordinate correction on map; merge duplicates preserving references and history; archive/restore; region management. No destructive import or silent overwrite of curated information.

## 5. Peak bagging and personal recreation

Independent ascent, wishlist and trip report records. Honour system; no proof required. Bag action captures exact/approximate/unknown date, optional notes, privacy and optional report now/later/no. Immediate personal marker update after successful save. Multiple ascents per peak; edit/delete own records. Gray unbagged, amber wishlist, green bagged; bagged takes precedence with separate wishlist indicator. Provide non-colour status labels. Dashboard: unique peaks, total ascents, recent and annual activity, wishlist, contributions and upcoming trips when available. Personal milestones such as first summit, ten unique peaks, first GPS contribution, five/ten reports and stewardship participation; thresholds are proposed defaults. No competitive ranking. Achievement calculation idempotent and consistent after edits/deletion. No automatic ascents for other participants.

## 6. Trip reports and community knowledge

Create from destination, route, ascent or dashboard. Server-persisted autosaved drafts, prepopulate known fields without inventing actual outcomes. Required: title, at least one destination, start date, outcome, trip type. Multi-peak association with individual outcomes/dates; report appears on each approved associated destination. Outcomes summit reached, partial, not reached, reconnaissance; trip types day hike, backpacking, scrambling, mountaineering, snowshoeing, ski touring. Optional end date, group size, route, distance km, gain m, duration. Offer confirmed successful ascents without duplicates.

Resource road section: road system, minimum recommended vehicle (passenger, AWD/SUV, high-clearance 4WD, specialized off-road, no vehicle, unknown), active logging, waterbars, washouts, vegetation, bridges, gates, snow, deactivation, turnaround, parking/trailhead, extra walking/cycling; observation date. Trail establishment: maintained, unmaintained, intermittent/flagged, mostly off-trail, none. Conditions: brush, windthrow, crossings, steep forest, loose rock, exposure, snowfields, glaciers, technical climbing, visibility. Navigation notes; optional water, camping, weather, snow, wildlife, cell coverage, equipment, hazards, conservation/stewardship. Narrative, photos/captions, GPS attachments and prompt asking what contributor wishes they had known.

Five independent optional 1--5 difficulty dimensions: physical effort, navigation, technical difficulty, exposure, remoteness. Define anchored scales during implementation; show distributions, sample counts and dates, not an overall safety score. Contributor assessments are not society verification. Filter reports by destination, route, season, type, date, outcome and difficulty. Bookmarks, one helpful vote per member per report, comments/questions and author replies, reporting and moderation. No full social feed. All reports require approval; attachments independently reviewable. Preserve unsuccessful reports and dated historical observations.

## 7. Route library and GPS processing

Permanent route records represent recognizable approaches; individual GPS tracks represent recorded/planned paths; reports describe experiences. Routes and destinations many-to-many, tracks linked to route; reports can reference multiple routes/tracks. Members select existing route or propose new; editors merge duplicates preserving contributions. Types: hiking, off-trail, scrambling, mountaineering, road access, winter travel, traverse; distinguish travel type from difficulty. Independent linked road and foot segments, reusable across destinations. Recorded, planned, modified and unknown provenance classifications; planned tracks visually distinct and clearly unconfirmed. Never imply legal access or safety.

Upload GPX/KML from route page or report. Validate actual content, size, coordinate ranges, geometry, supported elements, XML safety and resource limits. Reject external entities/network links and unsupported executable content. Preview full track, trim start/end, remove private waypoints, classify origin and travel date, associate destinations/routes, confirm sharing rights, submit for approval. Keep private source file only under approved retention policy; publish sanitized derivatives in both GPX and KML. Strip identifying metadata and sensitive waypoints; preserve disconnected segments, do not invent connecting lines. Conversion may lose format-specific attributes. Store original and simplified geometry, bounding box, point count, distance, start/end, elevation min/max/gain/loss and recorded duration where available. Missing values null, not zero; use filtered elevation and geodesic calculations, label estimates. No fabricated elevation. Provide profile chart when data exists; map-linked hover is enhancement. Route page: representative track explicitly selected, statistics, individual tracks, attribution, report history, conditions, save and flag. Select route on map to open panel; load simplified geometry by extent, full resolution on demand. Suggested travel-type styles: green hiking, dashed green off-trail, orange scramble, red mountaineering, gray road, blue winter, purple traverse; separate visual encoding for planned status and accessible legend.

## 8. Conditions, access and sensitive geography

Standalone georeferenced member observations: road/trail/snow/hazard/access/maintenance/other, observed date, description, location or segment, photos. Preserve history; show observation date and recency. Routine low-risk observations publish immediately as unverified; sensitive, uncertain, legal-access claims and flagged submissions require review. Default to review when classification uncertain. No automated assertion of safety. Official/source-backed advisories separate from member observations: source, effective/review dates, supporting evidence, affected destinations/routes/area, status and history. Review date triggers review, not automatic closure removal. Public publishable closures/restrictions and important safety advisories; redact sensitive details. Access categories unknown, no known restrictions, conditional, permission required, temporary closure, closed; sensitive location is separate visibility restriction. No blanket "open" designation. Map presence is not permission.

Geographic visibility: public, member-only, restricted/generalized, confidential or not collected. Apply to map, APIs, search, counts, images/EXIF, downloads, notifications, caches and exports. Restricted geometry cannot be reconstructed through derivative files. Establish protocols with appropriate Nations/land managers before collecting or publishing sensitive information. Provide immediate suppression and invalidate cached derivatives; previously downloaded files cannot be recalled, disclose this limitation.

## 9. Trip planner

Create from map, profile, route, wishlist or dashboard. Private by default; date optional. Name, objectives, dates/departure/return, destinations, ordered route/track segments, alternatives, waypoints/camps, notes, research bookmarks, preparation checklist, participants and optional safety plan. Reorder segments; preserve source, version, attribution and classification. Flag gaps rather than draw invented connections. Separate road/foot distance and elevation totals; distinguish one-way/round-trip; manual duration estimates initially. Missing statistics remain unknown. Save report/photo/condition references and observation dates. Notify on relevant approved updates, corrections, closures and new routes/reports with configurable dashboard/email preferences; no guarantee of monitoring.

Customizable day hike, overnight and winter preparation templates covering navigation, lighting, first aid, shelter, food/water, clothing, communications, weather/access review and trusted contact; winter-specific training/equipment where relevant. Templates are not readiness certification. Optional private safety plan: organizer, participants, departure/return, overdue time, vehicle/parking, itinerary/alternatives, communications, trusted contact and emergency instructions. No automated rescue dispatch, live monitoring or implied safety approval. Official activities may have separate requirements.

Export authorized GPX/KML with disconnected segments preserved, printable PDF itinerary/safety/checklist, selected research and ZIP package. Include generation date, source attribution, observation dates, limitations and only authorized data. Map imagery only if licence permits. Recheck permissions when generating and retrieving exports; expire generated packages. No offline navigation application.

Trip statuses draft, planned, in progress (manual), completed, postponed, cancelled, archived. Duplicate previous plan. Completion prompts actual dates, outcomes, deviations, recorded tracks and optional prepopulated report; never treat planned statistics as actual. Each participant confirms own ascents.

Collaboration: owner invites active members, assigns co-planners, participants view/comment/add research and manage personal checklist; owner/co-planner edit itinerary/shared checklist; delegated invitation permission optional; owner alone deletes or submits official proposal. Private safety details separately authorized. Handle concurrent edits without silent overwrites. Informal shared trips are not official society events. Convert plan into Community Hub activity proposal; reuse existing approval, registration, capacity, waitlist, organizer and attendance workflows. Do not duplicate them. Respect existing membership and youth policies; verify insurance and governance before rollout.

## 10. Administration and moderation

Central dashboard: pending reports/tracks/corrections/conditions, flagged content, active advisories, priority review and management links. Delegated permission groups: administrator manages permissions/settings; moderator reviews reports/comments/conditions and tracks where authorized; geographic editor manages destinations, routes, tracks and sourced advisories; stewardship coordinator assesses maintenance issues. Least privilege, explicit permission checks, no unrelated payment/member data. Final permission matrix reviewed in Phase 00.

Shared moderation lifecycle draft, pending, under review, changes requested, approved, rejected, withdrawn, suspended, archived. Claim/assign, internal notes, feedback, approve/reject/request changes with reason, notify author and audit. Review packages together but approve components independently; approved report must not expose pending attachments. Review relevance, privacy, sensitive locations, attribution, track classification and known access restrictions. Approval means suitability for publication only, not verification of safety, accuracy or access. Revisions preserve currently approved version until approved replacement; immediate hiding for privacy/safety/access concerns. Contributor withdrawal, content flagging, removal requests and audit history subject to retention policy. No self-approval by ordinary contributors. Contributor retains ownership; platform licence to process/display/distribute approved content within platform, exact terms and withdrawal handling require society approval.

## 11. Stewardship and analytics

Condition observation may become stewardship opportunity: vegetation, windthrow, erosion, drainage, signage, infrastructure, environmental concern, litter; extent, location, photos, description. Workflow reported, assessment, authorization pending, ready for work, completed (also rejected/closed where appropriate). Track responsible coordinator, authorization evidence, estimated labour/equipment/training and actual hours where available. No report authorizes work; respect board and land manager requirements. Convert authorized work into existing Community Hub volunteer activity. Lightweight workflow, not comprehensive asset management.

Privacy-conscious aggregate metrics: active/returning Hub users, adoption, contributors, approved reports/tracks, downloads, geographic knowledge coverage, trip plan counts, stewardship issues/projects/hours, moderation queue and review times. Define denominator and time windows; distinguish unique peaks and ascents. Suppress small cohorts or identifying breakdowns; no admin browsing private plans or ascent histories for analytics. No invasive behavioural tracking. Evaluate impact against four pillars.

## 12. Technical architecture

Integrated modular monolith, existing Flask conventions, PostgreSQL with PostGIS preferred subject to compatibility; no separate identity system. WGS84 EPSG:4326 exchange, correct geographic/projected measurement, spatial indexes and bounding-box queries. Leaflet with licensed topo provider independent of application logic. Candidate libraries gpxpy, secure XML parser, Shapely, pyproj, existing chart library; reuse suitable dependencies. Private S3-compatible object storage (R2 candidate), metadata in DB, isolated environments. Lightweight durable background worker, preferably existing queue or PostgreSQL-backed queue; retries, idempotency, bounded execution, failure reporting and atomic publication. Use for GPS processing, image derivatives, exports, bulk imports, notification digests and advisory review jobs. No new paid infrastructure without approval.

Logical entities (adapt to existing schema): destinations, destination_names/sources/revisions, regions, restrictions; ascents, wishlists, achievements/member_achievements, saved_routes/reports; reports, report_destinations/routes/ratings/comments/votes/revisions; routes, route_destinations/connections, gps_tracks/files/geometries, waypoints; condition_observations, advisories and affected links; trip_plans, destinations/segments/participants/research/checklists/safety_details; moderation submissions/reviews, flags, audit events, stewardship opportunities, notification preferences. Reuse existing users, roles, activities and notifications. Stable keys, FK constraints, unique votes/wishlist, indexed relationships, UTC timestamps, explicit visibility, versioning and safe merges/deletion. No cascade deletion of unrelated historical contributions.

Suggested internal API namespace /api/backcountry with destinations, routes, tracks, ascents, reports, conditions, advisories, trips, moderation and stewardship. Consistent validation, pagination, errors, authorization and response field allowlists. Public responses deliberately minimal. Feature flags enforced server-side and UI. No speculative microservices or unrelated refactoring.

## 13. Security, privacy and operations

Server-side authentication, membership and object-level authorization; least privilege, parameterized queries/ORM, CSRF protection, output escaping and content sanitization, rate limits, secure sessions and secrets, dependency review, private storage and short-lived authorized download links. Validate files, strip EXIF where appropriate, resize images, limit dimensions and parsing resources, quarantine until processing/approval. Avoid logging sensitive data, credentials or GPS coordinates. Separate public/member/private/highly restricted data; protect safety contacts, confidential moderation and geographic information. Account expiry retains personal records; account deletion/export and contribution attribution governed by approved privacy/retention terms. Review applicable BC privacy obligations. No production data copied into testing without authorization and appropriate de-identification.

MAIN testing and MAIN-MAIN production: separate database, credentials, object storage, jobs, email recipients and payment modes. Testing must not email real members or alter production. Explicit production approval and pilot before wider rollout. Versioned migrations, no reset/destructive migration without authorization, daily backups proposed, pre-migration backup, encrypted storage, database plus object recovery, restoration tests and rollback/forward-fix plan. Confirm recovery objectives and retention in discovery. Proposed performance targets under representative workload: initial map \<3 s, callout \<500 ms, ascent/search \<1 s, route layer/report \<2 s; asynchronous large jobs. Benchmark with synthetic larger datasets, document conditions. Provider pricing and licence unverified.

## 14. Implementation roadmap and acceptance gates

Every phase requires focused plan, tests, regression checks, testing deployment where applicable, completion report and explicit manual acceptance before next phase. Security is continuous. Release groups require pilot and separate production approval. Phase 00 is read-only discovery except approved documentation.

### Release 1 --- Discovery and personal recreation

**Phase 00 --- Audit.** Inventory repository, auth, membership, Community Hub, schema, migration, hosting, storage, email, tests, dataset and licences; evaluate PostGIS and alternatives.

Acceptance: Audit, technical/schema plans, risk register and progress tracker reviewed; no feature changes.

**Phase 01 --- Geographic foundation.** Module, import, map, boundary, search/filter, callouts, basic editor and public access.

Acceptance: Repeat import without duplicates; accurate sample coordinates; mobile map; public field allowlist and sensitive restrictions.

**Phase 02 --- Peak bagging.** Profiles, ascent CRUD, wishlist, personal marker states, dashboard, privacy and membership.

Acceptance: Multiple ascents count unique peaks correctly; cross-user access denied; expiry/export tested.

### Release 2 --- Community knowledge (core product)

**Phase 03 --- Moderation foundation.** Permission groups, queue, revisions, flags, audit and geographic restrictions.

Acceptance: Unauthorized approvals denied; pending content hidden; revision history and immediate suppression tested.

**Phase 04 --- Trip reports.** Structured multi-peak reports, drafts, ratings, photos, comments, helpful votes, bookmarks.

Acceptance: Successful/failed trips supported; independent attachment approval; all linked profiles show approved reports only.

**Phase 05 --- GPS library.** Private storage, worker, GPX/KML parsing/conversion, trim, waypoint removal, route overlays, road links, profiles and report integration.

Acceptance: Malformed files safely rejected; missing data null; no invented connections; restricted downloads denied; planned styling clear.

**Phase 06 --- Conditions/advisories.** Independent observations, risk-based moderation, history, sourced public advisories and review dates.

Acceptance: Uncertain submissions queued; dates preserved; public restrictions visible; sensitive data suppressed.

### Release 3 --- Backcountry planning

**Phase 07 --- Personal planner.** Itinerary, research, checklists, safety, exports, lifecycle and guided completion.

Acceptance: Separate road/foot totals; gaps flagged; exports authorized; planned versus actual distinct; private access enforced.

**Phase 08 --- Collaboration.** Invitations, roles, concurrent edits and Community Hub proposals.

Acceptance: Participants cannot edit without permission; informal trips distinct; no duplicate registration system; own ascents confirmed.

### Release 4 --- Community impact

**Phase 09 --- Stewardship.** Opportunity reporting, assessment, authorization and volunteer activity integration.

Acceptance: No unauthorized work marked ready; authorized activity conversion and audit tested.

**Phase 10 --- Achievements/analytics/notifications.** Milestones, aggregate impact, configurable trip notifications; introduce supporting events earlier as needed.

Acceptance: No leaderboard or identifying analytics; idempotent achievements; notifications respect preferences and access.

**Phase 11 --- Final review.** Regression, security, performance, accessibility, recovery, admin docs and release preparation.

Acceptance: All critical tests pass; restore verified; unresolved risks disclosed; explicit release approval.

## 15. Testing and definition of done

Unit, integration, authorization, geographic, security, browser/mobile, regression, performance and recovery tests. Explicit negative tests: public/expired users cannot obtain premium geometry via direct API or file URL; members cannot enumerate private plans; sensitive coordinates absent from all derivatives; pending reports/tracks inaccessible; revision approval atomic; malformed XML and oversized files rejected; missing elevation not zero; disconnected exports preserved; no automatic other-member ascents; test jobs cannot reach production recipients; migrations preserve existing data. Test cache isolation, membership expiry during jobs, signed URL expiry, concurrent edits, failed worker retries and restoration. Document actual commands/results, skipped tests and blockers; never claim unexecuted tests passed. Manual acceptance includes desktop/mobile accessibility, errors, privacy, migrations, documentation, testing deployment and rollback plan.

## 16. Codex operating rules and documentation

Inspect before modifying; follow confirmed requirements; reuse systems; limit scope to authorized phase; avoid unrelated refactoring; protect production/data; use migrations; enforce backend authorization; test continuously; justify dependencies; document uncertainty and stop at approval gates. No automatic next phase. Maintain AGENTS.md if present without overriding unrelated instructions. Master PRD is authoritative; propose changes explicitly, do not silently rewrite requirements. Supporting documents: EXISTING_SYSTEM_AUDIT.md, BACKCOUNTRY_TECHNICAL_PLAN.md, BACKCOUNTRY_SCHEMA_PLAN.md, BACKCOUNTRY_PROGRESS.md, BACKCOUNTRY_RISK_REGISTER.md, BACKCOUNTRY_TEST_PLAN.md, BACKCOUNTRY_DEPLOYMENT.md. Progress records phase, deliverables, remaining work, commands/results, commits, blockers and acceptance status. All phases initially not started.

## 17. Open dependencies and launch gates

Repository/schema/Community Hub implementation, Railway identifiers and PostGIS compatibility, source dataset quality/licensing, topo provider coverage/licence/export rights, object storage and queue, operating costs and backup capability are unverified. Society must approve privacy/retention policy, contribution licence, insurance for informal/official activities, sensitive geographic protocols and Indigenous naming permissions. Determine youth access, risk-based moderation criteria, reviewer capacity and incident/removal process. These are not delegated product decisions. No affected feature launches until applicable gate resolved. Phase 00 may recommend alternatives but must not provision services or alter production without approval.

## 18. Out of scope

Native apps, live tracking, emergency dispatch, offline interactive navigation, full route drawing editor, competitive leaderboards, automated safety scores, AI-generated directions, external weather/avalanche integrations, comprehensive asset management, geographic expansion and independent social network. Future expansion is architectural only.

## 19. Approval and next action

All numbered decisions through 44 and upload limits confirmed. Roadmap approved. Proposed field labels, exact schema/API names, styling, performance targets, achievement thresholds and operational defaults are implementation guidance, not independently approved product changes. Start Phase 00 only using the companion kickoff instructions. No code, repository inspection, tests or deployments have occurred as part of planning.
