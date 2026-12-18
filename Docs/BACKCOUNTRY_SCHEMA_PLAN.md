# Backcountry Hub schema plan

## Phase 05 implementation

Migration `35bcda051f08` adds route, track and GPS concern kinds to submissions. A route shares its submission ID and joins destinations through `backcountry_route_peak`. Tracks have independent optional submissions, private object keys, summaries, bounds and simplified lines. A partial unique index allows one representative per route. Saves are unique per member and route. Approach links join a foot route to a reusable road route. Report links identify an edition and route with an optional track. Merged route identities remain for audit. Visibility checks cover all associated peaks.

Proposed after Phase 00 inspection. The [PRD](BACKCOUNTRY_HUB_PRD.md) defines the product and the [technical plan](BACKCOUNTRY_TECHNICAL_PLAN.md) covers application policy. Migration review and execution belong to later authorized phases.

## Existing schema and integration

The checked-in Alembic chain is linear. It runs from `958ef19b9634` through `c04f1a2b3d4e`, `d05a1b2c3d4e`, `e05b2c3d4e5f`, `f06c3d4e5f6a`, `a07d4e5f6a7b` and `b08e5f6a7b8c` to `c09f6a7b8c9d`, which removes the old profile-highlights structures. A read-only check verified `c09f6a7b8c9d` as the deployed MAIN revision. MAIN PostgreSQL 18.6 currently lacks PostGIS in both extension catalogues. [MAIN verification](BACKCOUNTRY_DEPLOYMENT.md#main-database-verification) [Migration history](../migrations/versions)

- `user.id` owns membership dates, status and eligibility through related membership details and terms. Membership terms are unique by user and term number. New ownership references use the same key. [Membership models](../app.py#L57)
- `activity` owns dated and numbered revisions, co-organizer relationships and audit entries. The composite activity revision key pins a specific version. Registrations are unique by activity/member and use a queue index on activity, status, queue time and ID. Volunteer reviews are versioned per registration. [Activity models](../activity_models.py), [registration models](../registration_models.py)
- Existing account deletion uses application hooks alongside foreign keys to preserve audit and historical rows where specified. Plan explicit Backcountry deletion and unlinking through the existing operation. A contributor's account, content licence and attribution may have distinct lifecycles. Private exports require an independent allowlist. [Account deletion](../app.py#L1786)

## Proposed logical relationships

Names below are working labels. Each phase adds only the tables and constraints it uses.

| Phase | Additive records and relationships |
| --- | --- |
| 01 | A versioned `region` boundary covers many `destinations`. Each destination has stable internal ID, slug and type, plus source IDs, names and curator-controlled fields. Related source records carry import identity, native CRS, provenance, quality and license. Destinations have many names and source mappings. Import batches keep source fingerprint, review and result, and changes support archive, restore and merges. Keep published fields and sensitive/curated fields distinct at the serialization boundary. |
| 02 | One user has many ascents with one destination each and a unique wishlist row per destination. Store date precision explicitly with date or year/month components consistent with precision. Keep sharing state separate from private notes. Saved route/report references arrive with their features. User-held records and contribution copies have an explicit export projection. |
| 03 | Scope group grants by account and permission. Each eligible content record can have many immutable revisions, one current approved version and a review history with assigned reviewer and audited transitions. Constrain each review record to a valid owning entity using typed relationships or a common content identity with referential integrity. Model geographic restrictions and suppression separately from access status. |
| 04 | Reports have multiple destination links with their own outcome and optional date, route/track links added when available, revisions, optional dimension-level ratings, attachments, bookmarks and comments. Helpful vote is unique by report and user. Scope the projected route/report counts to approvable content and geographic visibility. |
| 05 | Routes link many-to-many to destinations and to ordered road/foot segment connections. A route has many tracks and can select one of its approved tracks as representative. Each track version carries provenance/classification, multipart source and simplified geometry, derived measurements, nullable missing data and waypoints. Private object metadata tracks the owning revision, purpose, digest, size, scan and approval, storage key, lifecycle and expiry. Add durable jobs and request keys. Report-to-track links enforce independent attachment moderation. |
| 06 | Dated condition observations reference a destination, route, segment or permitted area. Advisories track authorship, independent authoritative source, affected typed targets, effective/review dates, publication state and history. Due-to-review and active status remain separate. |
| 07–08 | A trip plan owns ordered destinations/segments, saved research, waypoints, checklists, attachments and separately protected safety details. Preserve source revision and attribution. Participants have unique plan/user memberships, invitation state and explicit grants. Use an optimistic version for shared edits. Track actual completion independently and store idempotent conversion links to the existing Community Hub activity proposal. |
| 09–10 | Stewardship opportunities may originate in observations, carry assessment/authorization evidence, and link to an existing volunteer activity. Achievements are unique by member/type, derived from identifiable source events and recomputable. Aggregate analytics, per-member notification preferences and deduplicated delivery records use minimized data and reviewed retention. |

Phase 01 can fingerprint both supplied files and keep a source version, row number or placemark locator, original name, raw coordinates, normalized geometry, import decision and editor link. The stable destination ID and verified crosswalk carry forward on repeat imports. Workbook ranks, KML IDs and coordinate-derived matches are reconciliation evidence. Record a boundary snapshot or checksum and per-row containment result in the import evidence. [Dataset audit](EXISTING_SYSTEM_AUDIT.md#regional-mountain-dataset-evidence)

## Phase 01 implementation

Revision `e1bca7604d12` follows `c09f6a7b8c9d`. It is additive and seeds only the RDMW region and boundary version. It adds `backcountry_region`, `backcountry_destination`, `backcountry_destination_name`, `backcountry_import_batch`, `backcountry_destination_source` and `backcountry_destination_audit`. The `down` operation removes those new tables and their data. Disable the feature and roll back the application first if preserving catalogue data is required. [Migration](../migrations/versions/e1bca7604d12_backcountry_geographic_catalogue.py)

Longitude and latitude are range-checked. The application applies an exact point-in-polygon test plus a 25 m edge review band. The source key and reviewed source ID form a database key. The preview retains file checksum, licence, boundary version and per-row decisions. Applying a batch under a region write lock rechecks its version before adding drafts or refreshing source provenance. It never overwrites the curated destination fields. A merge keeps the original destination as a tombstone and repoints current source references to the survivor. [Models](../backcountry/models.py), [Source intake](../backcountry/intake.py)

## Phase 02 implementation

Revision `f2bca9921e45` follows `e1bca7604d12` and adds ascents, a wishlist join table and one optional history-link record per owner. Ascents store date precision and only known year, month and day components. A per-owner create key makes retries idempotent while allowing multiple entries on the same mountain. The wishlist key is owner and destination. Ascent edits and deletions use version checks. Catalogue merges move ascents and consolidate wishlist duplicates within the same transaction. Permanent account deletion removes the associated personal rows and links. Downgrading removes the three Phase 02 tables and retains the geographic catalogue. [Migration](../migrations/versions/f2bca9921e45_backcountry_personal_recreation.py)

## Phase 03 implementation

[Revision `13bcda031f06`](../migrations/versions/13bcda031f06_backcountry_moderation.py) follows `f2bca9921e45`. It adds Backcountry grants, restrictions, submissions, immutable numbered revisions and review events. Events reference the exact submission and revision together. A partial unique index permits one live submission per destination field. New proposals reference the destination version reviewed by their author. Approval copies only the reviewed field into the existing catalogue and advances its version. No new service or extension is required.

Moderation writes take the existing regional write lock before checking grants and versions. The lock serializes moderation writes for the district. Reassess contention before increasing volume. Account deletion removes grants, unassigns work and detaches author and actor keys. Approved material and review evidence remain, including free text that may contain personal information. Contributor terms and retention require Society approval before a real pilot.

Downgrade drops the five moderation tables. It first marks published mountains with non-public audiences or suppression as restricted in the Phase 01 catalogue. An older binary alone cannot enforce the new restrictions. See the [rollout instructions](BACKCOUNTRY_DEPLOYMENT.md#phase-03-rollout).

## Phase 04 implementation

Revision `24bcda041f07` follows `13bcda031f06`. It adds reports, immutable editions, edition peaks, reviewed components and member reactions. Each report has a private mutable draft and a Phase 03 submission that points to the published edition number. Submitted peak rows hold order, outcome and optional date. Components belong to a specific edition. The unique live-field index remains limited to catalogue corrections, allowing multiple reports on the same mountain. Reactions use a composite primary key for one helpful vote and one bookmark per account and report.

## Constraints and indexes

- Use typed non-null foreign keys on required relationships, unique slug and source-system/source-ID keys, unique position within ordered collections, and unique key pairs for wishlist, vote, bookmarks and participants. Merge records transactionally, remap dependent relationships and preserve aliases, slugs and review history. Constrain legal state values and require checkable invariants on coordinates, dates, dimensions and nonnegative counts.
- Keep exact shapes and permitted display geometry separate. Use WGS84 EPSG:4326 for exchange with declared transformation and coordinate order. If PostGIS is approved, constrain geometry type and SRID, validate dataset geometry and create GiST indexes for viewport and boundary lookups. Support filter selectivity with status/type and normalized approved-name indexes. Calculate distance geodesically or in an approved projection. This matters particularly for WGS84 data and route statistics.
- The proposed Phase 01 point-only fallback uses checked lon/lat, a versioned prevalidated boundary and server-side filtering. PostGIS adoption would add spatial columns, backfill and validate them against point fields, then add indexes and switch reads before any old-column removal. Route intersection or spatial growth may require revisiting the fallback before Phase 05.
- Use owner/date and status/queue indexes for private lists, workflow and expiry. Claim jobs with a ready-time index, bounded attempts and an expiring lease token. Unique operation keys prevent duplicate jobs, object publication, proposal conversion and deliveries. Use UTC instants for timed events and preserve date-only semantics for ascents or observations.
- Define deletion per relationship. Cascade dependent join rows only where appropriate. Archive published records or detach identity where the approved policy allows. Require an explicit write path for deletion, withdrawal, caches and objects. Keep identifiable data out of metrics and retain only necessary audit evidence.

## Migration and recovery approach

Compare the target's current revision with the checkout before preparing additive revisions. Generate and review explicit migration scripts against the real branch head. Verify upgrade from a representative synthetic prior schema in PostgreSQL, with SQLite useful for portable application tests. If storage requires an extension, record the PostgreSQL image, roles and compatible PostGIS version as an infrastructure prerequisite. Test any geography backfill independently and keep public flags off until its checks pass.

Prefer disabling affected flags and rolling back the application against compatible additive tables. Stop related writes and jobs before a schema rollback. A later migration that drops Backcountry records requires a verified, coordinated database and object backup and separate approval. For destructive failures, restore to isolated targets, validate object references and reapply recorded withdrawals before reopening. [Deployment plan](BACKCOUNTRY_DEPLOYMENT.md)
