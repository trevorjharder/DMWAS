from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from extensions import db
from permissions import Capability, has_capability
from .catalogue import (
    active_destinations, allocate_slug, audit_change, boundary_error, destination_fields,
    find_conflicts, lock_region, measurement, normalize_name, optional_text,
)
from .geography import BOUNDARY_VERSION, REGION_SLUG, district_boundary, parse_coordinate
from .intake import ISLAND_PEAKS_SOURCE, MAX_UPLOAD_BYTES, commit_import, plan_rows, preview_upload
from .models import BackcountryRegion, Destination, DestinationAudit, DestinationName, DestinationSource, ImportBatch
from .moderation import FIELDS, Restriction, detach_publication, visible_destination
from .reports import profile_context
from .gps import peak_routes
from .personal import STATUSES, activity_filter, can_log, lock_destinations, merge_personal_records, personal_states

bp = Blueprint("backcountry", __name__)
PAGE_SIZE = 20
MAP_LIMIT = 200
SEARCH_LIMIT = 100
EDIT_STATUSES = {"draft", "published", "restricted"}
BASEMAP = "https://maps-cartes.services.geo.ca/server2_serveur2/rest/services/BaseMaps/"


@bp.before_request
def require_catalogue_editor():
    if not request.path.startswith("/admin/backcountry"):
        return None
    if not has_capability(g.current_user, Capability.ACCOUNT_ACCESS):
        return redirect(url_for("login", next=request.path))
    if not has_capability(g.current_user, Capability.ADMIN_REVIEW):
        abort(403)
    return None


@bp.after_request
def close_failed_write(response):
    if request.method == "POST" and response.status_code >= 400:
        db.session.rollback()
    return response


def public_mountains():
    return active_destinations().where(
        Destination.status == "published",
        visible_destination(),
        db.exists().where(BackcountryRegion.slug == Destination.region_slug,
                          BackcountryRegion.boundary_version == BOUNDARY_VERSION,
                          BackcountryRegion.enabled.is_(True)),
    )


def public_aliases(destination_id):
    return db.session.scalars(db.select(DestinationName.name).where(
        DestinationName.destination_id == destination_id, DestinationName.public.is_(True)
    ).order_by(DestinationName.name)).all()


def public_fields(mountain):
    return {
        "name": mountain.name,
        "slug": mountain.slug,
        "latitude": mountain.latitude,
        "longitude": mountain.longitude,
        "elevation_m": mountain.elevation_m,
        "prominence_m": mountain.prominence_m,
        "isolation_km": mountain.isolation_km,
        "range_name": mountain.range_name,
        "url": url_for("backcountry.mountain", slug=mountain.slug),
    }


def public_detail(slug):
    mountain = db.session.scalar(public_mountains().where(Destination.slug == slug))
    if mountain:
        return mountain, False
    target_id = db.session.scalar(db.select(Destination.merged_into_id).where(
        Destination.slug == slug, Destination.status == "merged", Destination.public_redirect.is_(True),
        visible_destination(),
    ))
    if target_id:
        target = db.session.scalar(public_mountains().where(Destination.id == target_id))
        if target:
            return target, True
    abort(404)


def filter_mountains(args):
    text = (args.get("q") or "").strip()
    if len(text) > SEARCH_LIMIT:
        raise ValueError("Search terms may contain up to 100 characters.")
    query = public_mountains()
    if text:
        term = normalize_name(text)
        if not term:
            raise ValueError("Enter a mountain name or alias.")
        query = query.where(db.or_(
            Destination.search_name.contains(term, autoescape=True),
            db.exists().where(DestinationName.destination_id == Destination.id,
                              DestinationName.public.is_(True),
                              DestinationName.search_name.contains(term, autoescape=True)),
        ))
    for parameter, field in (("min_elevation", Destination.elevation_m),
                             ("min_prominence", Destination.prominence_m)):
        value = measurement(args, parameter, 9000)
        if value is not None:
            query = query.where(field >= value)
    viewport = args.get("bbox")
    if viewport is not None:
        parts = viewport.split(",")
        if len(parts) != 4 or len(viewport) > 100:
            raise ValueError("Supply west, south, east and north bounds.")
        west, south, east, north = [parse_coordinate(value, limit) for value, limit in zip(parts, (180, 90, 180, 90))]
        if west >= east or south >= north:
            raise ValueError("The viewport bounds are out of order.")
        query = query.where(Destination.longitude.between(west, east),
                            Destination.latitude.between(south, north))
    return query.order_by(Destination.search_name, Destination.id)


def page_number():
    page = request.args.get("page", "1")
    if not page.isascii() or not page.isdecimal() or len(page) > 4 or not 1 <= int(page) <= 1000:
        raise ValueError("The page number is out of range.")
    return int(page)


@bp.get("/explore")
def explore():
    personal = can_log(g.current_user)
    keys = ("q", "min_elevation", "min_prominence", "status") if personal else ("q", "min_elevation", "min_prominence")
    args = {key: request.args[key] for key in keys if key in request.args}
    try:
        page = page_number()
        query = filter_mountains(args)
        if personal:
            query = activity_filter(query, g.current_user.id, args.get("status"))
        rows = db.session.scalars(query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    except ValueError as error:
        return render_template("backcountry/explore.html", title="Explore mountains",
                               error=str(error), mountains=[], filters=args,
                               personal=personal, statuses=STATUSES), 400
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    map_enabled = region and region.enabled and region.boundary_version == BOUNDARY_VERSION
    map_bounds = None
    if map_enabled:
        coverage = public_mountains().with_only_columns(
            db.func.min(Destination.latitude), db.func.min(Destination.longitude),
            db.func.max(Destination.latitude), db.func.max(Destination.longitude),
        )
        south, west, north, east = db.session.execute(coverage).one()
        if south is not None:
            map_bounds = [[south, west], [north, east]]
    visible = rows[:PAGE_SIZE]
    states = personal_states(g.current_user.id, [row.id for row in visible]) if personal else {}
    return render_template("backcountry/explore.html", title="Explore mountains",
                           mountains=visible, page=page, filters=args, personal=personal,
                           states=states, statuses=STATUSES, more=len(rows) > PAGE_SIZE, region=region,
                           map_enabled=map_enabled, map_bounds=map_bounds,
                           basemap=BASEMAP)


@bp.get("/explore/mountains/<slug>")
def mountain(slug):
    entry, merged = public_detail(slug)
    if merged:
        return redirect(url_for(".mountain", slug=entry.slug), code=302)
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    state = personal_states(g.current_user.id, [entry.id])[entry.id] if can_log(g.current_user) else None
    return render_template("backcountry/mountain.html", title=entry.name, mountain=entry,
                           aliases=public_aliases(entry.id), region=region, state=state,
                           peak_routes=peak_routes(entry), **profile_context(entry))


@bp.get("/api/backcountry/mountains")
def mountain_api():
    try:
        query = filter_mountains(request.args)
    except ValueError as error:
        return jsonify(error=str(error)), 400
    rows = db.session.scalars(query.limit(MAP_LIMIT + 1)).all()
    return jsonify(mountains=[public_fields(entry) for entry in rows[:MAP_LIMIT]],
                   truncated=len(rows) > MAP_LIMIT)


@bp.get("/api/backcountry/mountains/<slug>")
def mountain_detail_api(slug):
    entry, merged = public_detail(slug)
    if merged:
        return redirect(url_for(".mountain_detail_api", slug=entry.slug), code=302)
    return jsonify(**public_fields(entry), aliases=public_aliases(entry.id), description=entry.description,
                   access_notes=entry.access_notes, restrictions=entry.restrictions,
                   attribution=entry.attribution)


@bp.get("/api/backcountry/boundary")
def boundary_api():
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    if not region or not region.enabled or region.boundary_version != BOUNDARY_VERSION:
        abort(404)
    return _boundary_response()


def _boundary_response():
    boundary = district_boundary()
    response = jsonify(type="Feature", geometry=boundary.geometry,
                       properties={"version": BOUNDARY_VERSION})
    response.mimetype = "application/geo+json"
    return response


def _commit():
    try:
        db.session.commit()
    except (IntegrityError, StaleDataError):
        db.session.rollback()
        abort(409, description="The catalogue changed. Reload the page and try again.")


def _record(mountain_id):
    return db.first_or_404(db.select(Destination).filter_by(
        id=mountain_id, region_slug=REGION_SLUG, kind="mountain",
    ))


def _verify_version(entry):
    if request.form.get("version") != str(entry.version):
        abort(409, description="This record changed. Reload the page before editing.")


def _approved_island_location(entry, fields):
    if entry is None:
        return False
    sources = db.session.scalars(db.select(DestinationSource).filter_by(
        destination_id=entry.id, source=ISLAND_PEAKS_SOURCE,
    ))
    return any(source.payload["latitude"] == fields["latitude"] and
               source.payload["longitude"] == fields["longitude"] for source in sources)


def _change_fields(entry=None):
    fields = destination_fields(request.form)
    status = request.form.get("status")
    if status not in EDIT_STATUSES:
        raise ValueError("Select a valid publication status.")
    if status == "published":
        if request.form.get("confirm_public") != "yes":
            raise ValueError("Confirm that this name, location and public information are approved.")
        if entry and db.session.scalar(db.select(db.exists().where(
            DestinationSource.destination_id == entry.id
        ))) and not fields["attribution"]:
            raise ValueError("Record attribution before publishing an imported mountain.")
    error = boundary_error(fields)
    if error and not _approved_island_location(entry, fields):
        raise ValueError(error)
    name_key = normalize_name(fields["name"])
    if error := find_conflicts({name_key}, fields, excluding_id=entry.id if entry else None):
        raise ValueError(error)
    return fields, status, name_key


def _archive(entry, action):
    if action not in {"archive", "restore"} or entry.status == "merged":
        abort(400)
    if (action == "restore") != (entry.status == "archived"):
        raise ValueError("The record status changed. Reload the page.")
    previous = entry.status
    entry.status = "archived" if action == "archive" else "draft"
    audit_change(g.current_user.id, entry.id, action, {"previous_status": previous})


def _merge(origin, target):
    if origin.id == target.id or origin.status == "merged" or target.status in {"merged", "archived"}:
        raise ValueError("Choose a different, active catalogue record as the merge target.")
    lock_destinations(origin.id, target.id)
    if db.session.scalar(db.select(Restriction.destination_id).where(
        Restriction.destination_id.in_((origin.id, target.id)),
        db.or_(Restriction.suppressed.is_(True), Restriction.audience != "public"),
    )):
        raise ValueError("Resolve geographic restrictions before merging these mountains.")
    merge_personal_records(origin.id, target.id)
    target_names = set(db.session.scalars(db.select(DestinationName.search_name).where(
        DestinationName.destination_id == target.id
    )))
    target_names.add(target.search_name)
    if origin.search_name not in target_names:
        db.session.add(DestinationName(destination_id=target.id, name=origin.name,
                                       search_name=origin.search_name, source="Catalogue merge"))
        target_names.add(origin.search_name)
    for alias in db.session.scalars(db.select(DestinationName).where(DestinationName.destination_id == origin.id)):
        if alias.search_name not in target_names:
            db.session.add(DestinationName(destination_id=target.id, name=alias.name,
                                           search_name=alias.search_name, language=alias.language,
                                           nation=alias.nation, source=alias.source, context=alias.context))
            target_names.add(alias.search_name)
    for source in db.session.scalars(db.select(DestinationSource).where(
        DestinationSource.destination_id == origin.id
    )):
        source.destination_id = target.id
    published_redirect = origin.status == "published"
    for prior in db.session.scalars(db.select(Destination).where(Destination.merged_into_id == origin.id)):
        prior.merged_into_id = target.id
        prior.public_redirect = prior.public_redirect and published_redirect
    origin.status = "merged"
    origin.merged_into_id = target.id
    origin.public_redirect = published_redirect
    target.version += 1
    audit_change(g.current_user.id, origin.id, "merge", {"target_id": target.id})
    audit_change(g.current_user.id, target.id, "receive_merge", {"source_id": origin.id})


@bp.get("/admin/backcountry")
def editor():
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    try:
        page = page_number()
        query = db.select(Destination).filter_by(region_slug=REGION_SLUG, kind="mountain")
        term = (request.args.get("q") or "").strip()
        if len(term) > SEARCH_LIMIT:
            raise ValueError("Search terms may contain up to 100 characters.")
    except ValueError as error:
        abort(400, description=str(error))
    if term:
        query = query.where(Destination.search_name.contains(normalize_name(term), autoescape=True))
    rows = db.session.scalars(query.order_by(Destination.search_name, Destination.id)
                              .offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    return render_template("backcountry/editor.html", title="Mountain catalogue", region=region,
                           mountains=rows[:PAGE_SIZE], more=len(rows) > PAGE_SIZE, page=page, query=term)

@bp.route("/admin/backcountry/region", methods=["POST"])
def update_region():
    try:
        region = lock_region()
        if request.form.get("region_version") != str(region.edit_sequence - 1):
            abort(409, description="The region changed. Reload the editor before saving.")
        name = optional_text(request.form, "name", 120)
        if not name:
            raise ValueError("A region display name is required.")
        region.name = name
        region.enabled = request.form.get("enabled") == "yes"
        audit_change(g.current_user.id, None, "edit_region",
                     {"name": name, "enabled": region.enabled, "boundary": BOUNDARY_VERSION})
        _commit()
    except ValueError as error:
        db.session.rollback()
        abort(400, description=str(error))
    return redirect(url_for(".editor"), code=303)

@bp.get("/admin/backcountry/boundary")
def editor_boundary():
    return _boundary_response()

@bp.route("/admin/backcountry/mountains/new", methods=["GET", "POST"])
@bp.route("/admin/backcountry/mountains/<int:mountain_id>", methods=["GET", "POST"])
def edit_mountain(mountain_id=None):
    entry = _record(mountain_id) if mountain_id is not None else None
    if request.method == "POST":
        try:
            lock_region()
            if entry:
                db.session.refresh(entry)
                _verify_version(entry)
                if entry.status not in EDIT_STATUSES:
                    raise ValueError("Restore the record before editing it.")
            fields, status, name_key = _change_fields(entry)
            if entry is None:
                entry = Destination(region_slug=REGION_SLUG, slug=allocate_slug(fields["name"]),
                                    search_name=name_key, status=status, **fields)
                db.session.add(entry)
                db.session.flush()
                audit_change(g.current_user.id, entry.id, "create", {"status": status})
            else:
                previous = {field: getattr(entry, field) for field in fields}
                previous["status"] = entry.status
                for field in FIELDS:
                    if fields[field] != previous[field]:
                        detach_publication(entry, field)
                for field, value in fields.items():
                    setattr(entry, field, value)
                entry.search_name = name_key
                entry.status = status
                audit_change(g.current_user.id, entry.id, "edit", {"previous": previous})
            _commit()
        except ValueError as error:
            db.session.rollback()
            return _edit_page(entry, values=request.form, error=str(error)), 400
        except IntegrityError:
            db.session.rollback()
            abort(409, description="The catalogue changed. Reload the page and try again.")
        return redirect(url_for(".edit_mountain", mountain_id=entry.id), code=303)
    return _edit_page(entry)

def _edit_page(entry, values=None, error=None):
    names, history, sources = (), (), ()
    if entry:
        names = db.session.scalars(db.select(DestinationName)
                                   .filter_by(destination_id=entry.id).order_by(DestinationName.name)).all()
        history = db.session.scalars(db.select(DestinationAudit).filter_by(destination_id=entry.id)
                                     .order_by(DestinationAudit.id.desc()).limit(20)).all()
        sources = db.session.execute(db.select(DestinationSource, ImportBatch)
                                     .join(ImportBatch, ImportBatch.id == DestinationSource.batch_id)
                                     .where(DestinationSource.destination_id == entry.id)).all()
    return render_template("backcountry/edit_mountain.html", title=entry.name if entry else "Add mountain",
                           mountain=entry, aliases=names, history=history, sources=sources,
                           values=values if values is not None else {}, error=error)

@bp.post("/admin/backcountry/mountains/<int:mountain_id>/status")
def change_status(mountain_id):
    try:
        lock_region()
        entry = _record(mountain_id)
        _verify_version(entry)
        _archive(entry, request.form.get("action"))
        _commit()
    except ValueError as error:
        db.session.rollback()
        abort(400, description=str(error))
    return redirect(url_for(".edit_mountain", mountain_id=mountain_id), code=303)

@bp.post("/admin/backcountry/mountains/<int:mountain_id>/names")
def add_alias(mountain_id):
    try:
        lock_region()
        entry = _record(mountain_id)
        _verify_version(entry)
        if entry.status not in EDIT_STATUSES:
            raise ValueError("Restore the record before changing aliases.")
        fields = {key: optional_text(request.form, key, limit) for key, limit in {
            "name": 160, "source": 250, "language": 80, "nation": 120, "context": 500,
        }.items()}
        key = normalize_name(fields["name"] or "")
        if not key or len(key) > 320 or key == entry.search_name or not fields["source"]:
            raise ValueError("Enter a distinct alias and its source.")
        public = request.form.get("confirm_public") == "yes"
        alias_id = request.form.get("alias_id", "")
        if alias_id:
            if not alias_id.isascii() or not alias_id.isdecimal() or len(alias_id) > 10:
                raise ValueError("Invalid alias.")
            alias = db.first_or_404(db.select(DestinationName).filter_by(id=int(alias_id), destination_id=entry.id))
        else:
            alias = DestinationName(destination_id=entry.id)
        duplicate = db.session.scalar(db.select(DestinationName.id).where(
            DestinationName.destination_id == entry.id, DestinationName.search_name == key,
            DestinationName.id != alias.id,
        ))
        if duplicate is not None:
            raise ValueError("The record already has this alias.")
        for field, value in fields.items():
            setattr(alias, field, value)
        alias.search_name, alias.public = key, public
        db.session.add(alias)
        entry.version += 1
        audit_change(g.current_user.id, entry.id, "edit_alias", {"name": alias.name, "public": public})
        _commit()
    except ValueError as error:
        db.session.rollback()
        abort(400, description=str(error))
    return redirect(url_for(".edit_mountain", mountain_id=mountain_id), code=303)

@bp.post("/admin/backcountry/mountains/<int:mountain_id>/merge")
def merge_mountain(mountain_id):
    try:
        lock_region()
        origin = _record(mountain_id)
        _verify_version(origin)
        slug = optional_text(request.form, "target", 120)
        target = db.session.scalar(active_destinations().where(Destination.slug == slug))
        if target is None:
            raise ValueError("No catalogue record has that slug.")
        _merge(origin, target)
        _commit()
    except ValueError as error:
        db.session.rollback()
        abort(400, description=str(error))
    return redirect(url_for(".edit_mountain", mountain_id=target.id), code=303)

@bp.route("/admin/backcountry/imports", methods=["GET", "POST"])
def new_import():
    if request.method == "POST":
        try:
            batch = preview_upload(request.files.get("file"), request.form, g.current_user.id)
            _commit()
        except ValueError as error:
            db.session.rollback()
            return render_template("backcountry/import.html", title="Import mountains",
                                   error=str(error), values=request.form, max_upload=MAX_UPLOAD_BYTES), 400
        return redirect(url_for(".import_preview", batch_id=batch.id), code=303)
    recent = db.session.scalars(db.select(ImportBatch).filter_by(actor_id=g.current_user.id)
                                .order_by(ImportBatch.created_at.desc()).limit(20)).all()
    return render_template("backcountry/import.html", title="Import mountains",
                           recent=recent, values={}, max_upload=MAX_UPLOAD_BYTES)

@bp.route("/admin/backcountry/imports/<batch_id>", methods=["GET", "POST"])
def import_preview(batch_id):
    if len(batch_id) != 32:
        abort(404)
    batch = db.session.get(ImportBatch, batch_id)
    if not batch or batch.actor_id != g.current_user.id:
        abort(404)
    if request.method == "POST":
        if request.form.get("confirm_apply") != "yes":
            abort(400, description="Confirm the import review before applying it.")
        try:
            commit_import(batch_id, g.current_user.id, request.form.get("region_version"))
            _commit()
        except ValueError as error:
            db.session.rollback()
            abort(400, description=str(error))
        return redirect(url_for(".import_preview", batch_id=batch_id), code=303)
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    rows = batch.rows if batch.committed_at else plan_rows(batch.source, batch.rows)
    counts = {action: sum(row["action"] == action for row in rows)
              for action in ("create", "refresh", "unchanged", "held")}
    return render_template("backcountry/import_preview.html", title="Import review",
                           batch=batch, rows=rows, counts=counts,
                           region_version=region.edit_sequence if region else None)
