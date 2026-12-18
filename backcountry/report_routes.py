"""Member trip journal, review submissions and approved community reports."""

from collections import Counter
from datetime import date
from hashlib import sha256
from io import BytesIO

from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect,
                   render_template, request, send_file, url_for)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from extensions import db
from . import report_photos
from .catalogue import optional_text
from .geography import REGION_SLUG
from .gps import report_links, routes, enabled as gps_enabled
from .models import BackcountryRegion, Destination, utc_now
from .moderation import Revision, Submission, eligible, record
from .moderation_routes import check_version, paginate, required
from .personal import Ascent, TOKEN_RE, can_log, insert_once, new_token
from .reports import (
    METRICS, NOTES, OUTCOMES, SCALES, SEASONS, TRAILS, TYPES, VEHICLES, Edition, Part, Reaction,
    Report, TripPeak, available_submissions, form_data, parse_day, published, visible_editions,
)
from .routes import public_mountains


bp = Blueprint("reports", __name__, url_prefix="/member/backcountry/reports")


@bp.errorhandler(ValueError)
@bp.errorhandler(IntegrityError)
@bp.errorhandler(StaleDataError)
def invalid(error):
    db.session.rollback()
    status = 400 if isinstance(error, ValueError) else 409
    message = str(error) if status == 400 else "This record changed. Reload your saved draft before continuing."
    if request.form.get("action") == "autosave":
        return jsonify(error=message), status
    return page("error", "Check your report", message=message), status


@bp.before_request
def access():
    if not g.current_user:
        return redirect(url_for("login", next=request.path))
    if not eligible(g.current_user):
        abort(403)
    if request.method == "POST" and request.endpoint not in ("reports.upload", "reports.edit"):
        serialize()


def serialize():
    # Same ordering as moderation and catalogue changes. Never hold this during image processing.
    db.session.execute(db.update(BackcountryRegion).where(BackcountryRegion.slug == REGION_SLUG)
                       .values(edit_sequence=BackcountryRegion.edit_sequence))


@bp.after_request
def finish(response):
    if response.status_code >= 400:
        db.session.rollback()
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def page(name, title, **values):
    return render_template("backcountry/reports/" + name + ".html", title=title, types=TYPES,
                           outcomes=OUTCOMES, metrics=METRICS, notes=NOTES, scales=SCALES,
                           seasons=SEASONS, vehicles=VEHICLES, trails=TRAILS, today=date.today().isoformat(),
                           **values)


def mountains():
    return db.session.execute(public_mountains().with_only_columns(Destination.id, Destination.name)
                              .order_by(Destination.search_name)).all()


def owned(key, create=False):
    if not TOKEN_RE.fullmatch(key):
        abort(404)
    report = db.session.get(Report, key, populate_existing=True)
    if report is None and create and request.form.get("version") == "0":
        return Report(id=key, author_id=g.current_user.id)
    if not report or report.author_id != g.current_user.id:
        abort(404)
    if report.submission_id and not db.session.scalar(available_submissions(
        db.select(Submission.id).where(Submission.id == report.submission_id)
    )):
        abort(404)
    return report


def latest(report):
    return db.first_or_404(visible_editions().where(Edition.report_id == report.id,
                                                   Edition.number == report.submission.number))


def form_values(edition):
    return {**edition.details, "peaks": [dict(mountain=row.destination_id, outcome=row.outcome,
                                             day=row.day.isoformat() if row.day else "") for row in edition.peaks]}


def render_editor(key, version, data):
    return page("edit", "Write a trip report", key=key, version=version, data=data, mountains=mountains())


@bp.get("/new")
def new():
    data = {}
    if "ascent" in request.args:
        if not can_log(g.current_user):
            abort(404)
        entry = db.first_or_404(db.select(Ascent).filter_by(
            id=identifier(request.args["ascent"]), user_id=g.current_user.id))
        peak = db.first_or_404(public_mountains().where(Destination.id == entry.destination_id))
        day = date(entry.date_year, entry.date_month, entry.date_day).isoformat() if entry.date_precision == "exact" else ""
        data = dict(start=day, peaks=[dict(mountain=peak.id, outcome=OUTCOMES[0], day=day)])
    elif "route_id" in request.args and gps_enabled():
        from .gps import Route
        route = db.first_or_404(routes().where(Route.id == identifier(request.args["route_id"])))
        data = dict(route=route.name, peaks=[dict(mountain=p.id, outcome="", day="") for p in route.peaks])
    elif "peak" in request.args:
        peak = db.first_or_404(public_mountains().where(Destination.slug == request.args["peak"]))
        data["peaks"] = [dict(mountain=peak.id, outcome="", day="")]
    return render_editor(new_token(), 0, data)


def identifier(raw):
    if not raw or not raw.isascii() or not raw.isdigit() or len(raw) > 9:
        abort(404)
    return int(raw)


def submit(kind, destination_id, body, item=None):
    if item is None:
        item = Submission(kind=kind, author_id=g.current_user.id, destination_id=destination_id, number=0)
        db.session.add(item)
    item.destination_id = destination_id
    item.number += 1
    item.state, item.assignee_id = "pending", None
    db.session.flush()
    db.session.add(Revision(submission_id=item.id, number=item.number, submitted=True, body=body,
                            destination_version=db.session.get(Destination, destination_id).version))
    db.session.flush()
    record("submitted", item=item)
    return item


@bp.route("/<key>/edit", methods=["GET", "POST"])
def edit(key):
    action = request.form.get("action")
    if request.method == "POST" and action == "submit":
        serialize()
    report = owned(key, create=request.method == "POST")
    item = report.submission
    if item and item.state not in ("approved", "changes_requested", "rejected"):
        abort(409, description="This report is not open for editing.")
    if request.method == "GET":
        return render_editor(key, report.version, report.draft or form_values(latest(report)))
    if action not in ("autosave", "save", "submit"):
        abort(400)
    if report.version is not None:
        check_version(report)
    data, peaks = form_data(request.form, action == "submit")
    report.updated_at = utc_now()
    db.session.add(report)
    if action != "submit":
        report.draft = {**data, "peaks": peaks}
        db.session.commit()
        if action == "autosave":
            return jsonify(version=report.version)
        flash("Draft saved.", "success")
        return redirect(url_for(".edit", key=key), 303)
    item = submit("trip", peaks[0]["mountain"], data["title"], item)
    report.submission, report.draft = item, None
    edition = Edition(report=report, number=item.number, title=data["title"], trip_type=data["trip_type"],
                      start=parse_day(data["start"]), end=parse_day(data["end"]), route=data["route"],
                      details=data)
    edition.peaks = [TripPeak(destination_id=row["mountain"], position=i,
                              outcome=row["outcome"], day=parse_day(row["day"]))
                     for i, row in enumerate(peaks)]
    db.session.add(edition)
    db.session.commit()
    flash("Submitted for review. You can add photos and confirm your own ascents below.", "success")
    return redirect(url_for(".manage", key=key), 303)


@bp.get("/mine")
def mine():
    query = db.select(Report).where(Report.author_id == g.current_user.id).order_by(Report.updated_at.desc())
    data = paginate(query)
    ids = [r.submission_id for r in data["rows"] if r.submission_id]
    permitted = set(db.session.scalars(available_submissions(db.select(Submission.id).where(Submission.id.in_(ids)))))
    titles = dict(db.session.execute(db.select(Edition.report_id, Edition.title).join(Report)
                   .join(Submission, Submission.id == Report.submission_id)
                   .where(Submission.id.in_(permitted), Edition.number == Submission.number)).all())
    return page("mine", "My trip reports", permitted=permitted, titles=titles, **data)


@bp.post("/<key>/discard")
def discard(key):
    report = owned(key)
    check_version(report)
    if not report.draft:
        abort(409)
    if report.submission_id:
        report.draft = None
    else:
        db.session.delete(report)
    db.session.commit()
    return redirect(url_for(".mine"), 303)


def parts(edition, kind):
    return db.select(Part).join(Submission, Submission.id == Part.submission_id).where(
        Part.edition_id == edition.id, Submission.kind == kind
    ).order_by(Part.submission_id)


def approved_parts(edition, kind):
    query = parts(edition, kind).where(Submission.published_number == 1)
    rows = db.session.scalars(query).all()
    visible = {part.submission_id for part in rows if part.parent_id is None}
    return [row for row in rows if row.parent_id is None or row.parent_id in visible]


def confirmable(edition):
    if not can_log(g.current_user):
        return []
    return [peak for peak in edition.peaks if peak.outcome == OUTCOMES[0] and peak.day]


@bp.get("/<key>/manage")
def manage(key):
    report = owned(key)
    if not report.submission_id:
        return redirect(url_for(".edit", key=key))
    edition = latest(report)
    photos = db.session.scalars(parts(edition, "photo")).all()
    return page("manage", edition.title, report=report, edition=edition, photos=photos,
                can_upload=report_photos.configured(), confirmable=confirmable(edition))


def check_edition(edition):
    if str(edition.id) != request.form.get("edition"):
        abort(409, description="The report changed. Reload it before continuing.")


@bp.post("/<key>/ascents")
def ascents(key):
    report = owned(key)
    if not report.submission_id or not can_log(g.current_user):
        abort(404)
    edition = latest(report)
    check_edition(edition)
    selected = {identifier(value) for value in request.form.getlist("summit")}
    candidates = {p.destination_id: p.day for p in confirmable(edition)}
    if not selected or not selected <= candidates.keys():
        abort(400)
    count = 0
    for peak in sorted(selected):
        day = candidates[peak]
        user_id = g.current_user.id
        if db.session.scalar(db.select(Ascent.id).filter_by(
            user_id=user_id, destination_id=peak, date_year=day.year, date_month=day.month, date_day=day.day
        )):
            continue
        create_key = sha256(f"trip:{key}:{peak}:{day}".encode()).hexdigest()[:32]
        result = insert_once(Ascent, ("user_id", "create_key"), dict(
            user_id=user_id, destination_id=peak, create_key=create_key, date_precision="exact",
            date_year=day.year, date_month=day.month, date_day=day.day, visibility="private"))
        count += result.rowcount
    db.session.commit()
    flash(f"Added {count} new private ascents. Existing entries were kept.", "success")
    return redirect(url_for(".manage", key=key), 303)


def live(key):
    return db.first_or_404(published().where(Edition.report_id == key))


def reactions(key):
    return db.select(Reaction).where(Reaction.report_id == key)


@bp.get("")
def library():
    query = published()
    args = request.args
    conditions = []
    if args.get("peak"):
        conditions.append(TripPeak.destination_id == identifier(args["peak"]))
    if args.get("outcome"):
        conditions.append(TripPeak.outcome == args["outcome"])
    if conditions:
        query = query.where(Edition.peaks.any(db.and_(*conditions)))
    if args.get("route"):
        query = query.where(Edition.route.icontains(optional_text(args, "route", 160) or "", autoescape=True))
    if args.get("season"):
        if args["season"] not in SEASONS:
            abort(400)
        query = query.where(db.extract("month", Edition.start).in_(SEASONS[args["season"]]))
    if args.get("trip_type"):
        query = query.where(Edition.trip_type == args["trip_type"])
    if args.get("from"):
        query = query.where(Edition.start >= parse_day(args["from"]))
    if args.get("to"):
        query = query.where(Edition.start <= parse_day(args["to"]))
    if args.get("dimension") or args.get("score"):
        if args.get("dimension") not in SCALES or args.get("score") not in ("1", "2", "3", "4", "5"):
            raise ValueError("Choose both a difficulty dimension and a score.")
        query = query.where(Edition.details[args["dimension"]].as_integer() == int(args["score"]))
    if args.get("saved"):
        query = query.where(db.exists().where(Reaction.report_id == Edition.report_id,
                                               Reaction.user_id == g.current_user.id, Reaction.kind == "bookmark"))
    return page("library", "Trip reports", mountains=mountains(),
                **paginate(query.order_by(Edition.start.desc(), Edition.id.desc())))


def distributions(edition):
    ids = [peak.destination_id for peak in edition.peaks]
    rows = db.session.execute(published().where(Edition.peaks.any(TripPeak.destination_id.in_(ids)))
                              .with_only_columns(Edition.start, Edition.details)).all()
    stats = {}
    for key in SCALES:
        scores = [(day, data[key]) for day, data in rows if data.get(key)]
        if scores:
            stats[key] = (Counter(score for _, score in scores), len(scores), max(day for day, _ in scores))
    return stats


@bp.get("/<key>")
def detail(key):
    edition = live(key)
    query = reactions(key)
    mine = set(db.session.scalars(query.filter_by(user_id=g.current_user.id).with_only_columns(Reaction.kind)))
    comments = approved_parts(edition, "comment")
    bodies = dict(db.session.execute(db.select(Revision.submission_id, Revision.body).where(
        Revision.submission_id.in_([c.submission_id for c in comments]), Revision.number == 1)).all())
    photos = approved_parts(edition, "photo")
    bodies.update(db.session.execute(db.select(Revision.submission_id, Revision.body).where(
        Revision.submission_id.in_([p.submission_id for p in photos]), Revision.number == 1)).all())
    return page("detail", edition.title, edition=edition, photos=photos, route_links=report_links(edition),
                comments=comments, bodies=bodies, mine=mine, stats=distributions(edition),
                votes=db.session.scalar(query.filter_by(kind="helpful").with_only_columns(db.func.count(Reaction.user_id))))


@bp.post("/<key>/interact")
def interact(key):
    edition = live(key)
    check_edition(edition)
    action = request.form.get("action")
    if action in ("bookmark", "helpful"):
        if action == "helpful" and edition.report.author_id == g.current_user.id:
            abort(403)
        values = dict(report_id=key, user_id=g.current_user.id, kind=action)
        if request.form.get("remove") == "yes":
            db.session.execute(db.delete(Reaction).filter_by(**values))
        else:
            insert_once(Reaction, ("report_id", "user_id", "kind"), values)
    elif action in ("comment", "trip_flag"):
        parent = request.form.get("parent")
        if parent:
            parent = identifier(parent)
            candidates = approved_parts(edition, "comment")
            if action == "comment":
                if g.current_user.id != edition.report.author_id:
                    abort(403)
                candidates = [row for row in candidates if row.parent_id is None]
            else:
                candidates += approved_parts(edition, "photo")
            if parent not in {row.submission_id for row in candidates}:
                abort(404)
        item = submit(action, edition.peaks[0].destination_id, required("text", 2000))
        db.session.add(Part(submission=item, edition=edition, parent_id=parent or None))
        flash("Sent to the review queue.", "success")
    else:
        abort(400)
    db.session.commit()
    return redirect(url_for(".detail", key=key), 303)


def photo_target(key):
    report = owned(key)
    if not report.submission_id or report.submission.state not in ("pending", "under_review", "approved"):
        abort(409)
    edition = latest(report)
    check_edition(edition)
    count = db.session.scalar(parts(edition, "photo").order_by(None).with_only_columns(
        db.func.count(Part.submission_id), maintain_column_froms=True))
    if count >= current_app.config["BACKCOUNTRY_PHOTO_LIMIT"]:
        raise ValueError("The photo limit for this report version has been reached.")
    total = db.session.scalar(db.select(db.func.sum(Part.size)).join(Submission, Submission.id == Part.submission_id)
                              .where(Submission.author_id == g.current_user.id)) or 0
    if total + report_photos.MAX_DERIVATIVE > 250 * 1024**2:
        abort(413, description="Photo storage quota reached.")
    return edition


@bp.post("/<key>/photos")
def upload(key):
    if not report_photos.configured():
        abort(503)
    photo_target(key)
    caption = required("caption", 500)
    credit = required("credit", 120)
    if request.form.get("rights") != "yes" or len(list(request.files.items(multi=True))) != 1:
        raise ValueError("Choose one photo and confirm permission to share it.")
    image = request.files.get("photo")
    if not image:
        raise ValueError("Choose a photograph.")
    db.session.rollback()
    data = report_photos.normalized(image)
    object_key = new_token() + ".jpg"
    report_photos.storage("save", object_key, data)
    try:
        serialize()
        if not eligible(g.current_user):
            abort(403)
        edition = photo_target(key)
        item = submit("photo", edition.peaks[0].destination_id, caption)
        db.session.add(Part(submission=item, edition=edition, credit=credit, size=len(data), object_key=object_key))
        db.session.commit()
    except Exception:
        db.session.rollback()
        report_photos.storage("delete", object_key)
        raise
    flash("Photo submitted for separate review.", "success")
    return redirect(url_for(".manage", key=key), 303)


@bp.get("/photos/<int:part_id>")
def photo(part_id):
    part = db.get_or_404(Part, identifier(str(part_id)))
    if not part.object_key or not db.session.scalar(
        visible_editions().where(Edition.id == part.edition_id).with_only_columns(Edition.id)
    ):
        abort(404)
    item = part.submission
    if item.state in ("suspended", "withdrawn", "archived"):
        abort(404)
    live_photo = item.published_number == 1 and db.session.scalar(
        published().where(Edition.id == part.edition_id).with_only_columns(Edition.id))
    if not live_photo and item.author_id != g.current_user.id:
        from .moderation import roles_for
        if "moderator" not in roles_for(g.current_user):
            abort(404)
    content = report_photos.storage("read", part.object_key)
    if len(content) != part.size:
        abort(503)
    return send_file(BytesIO(content), mimetype="image/jpeg", conditional=False, etag=False)
