"""Member contributions and the scoped Backcountry review desk."""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from sqlalchemy.orm.exc import StaleDataError

from extensions import db
from .catalogue import TEXT_FIELDS, active_destinations, audit_change, lock_region, optional_text
from .models import BackcountryRegion, Destination
from .geography import REGION_SLUG
from .moderation import (
    FIELDS, FLAGS, KINDS, LEVELS, OPEN, ROLES, STATES, Grant, Restriction, ReviewEvent,
    Revision, Submission, administrator, detach_publication, eligible, record, review_kinds, roles_for,
)
from .routes import PAGE_SIZE, page_number, public_mountains
from .reports import TRIPS, available_submissions, review_context
from .gps import GPS, gps_scope, gps_context


bp = Blueprint("moderation", __name__, url_prefix="/member/backcountry")
EDITABLE = ("draft", "changes_requested", "approved", "rejected")


@bp.before_request
def authorize():
    if not g.current_user:
        return redirect(url_for("login", next=request.path))
    if not eligible(g.current_user):
        abort(403)
    if request.method == "POST":
        # Serialize the permission check with grant changes and catalogue edits.
        db.session.execute(db.update(BackcountryRegion).where(BackcountryRegion.slug == REGION_SLUG)
                           .values(edit_sequence=BackcountryRegion.edit_sequence))
    g.roles = roles_for(g.current_user)
    g.kinds = review_kinds(g.roles)


@bp.after_request
def finish(response):
    if request.method == "POST" and response.status_code >= 400:
        db.session.rollback()
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.errorhandler(ValueError)
def invalid(error):
    db.session.rollback()
    return render_template("backcountry/moderation/error.html", title="Check your submission",
                           message=str(error)), 400


@bp.errorhandler(IntegrityError)
@bp.errorhandler(StaleDataError)
def conflict(error):
    db.session.rollback()
    return render_template("backcountry/moderation/error.html", title="Record changed",
                           message="Reload the page to see the latest version."), 409


def page(template, title, **values):
    return render_template("backcountry/moderation/" + template + ".html", title=title,
                           kinds=KINDS, fields=FIELDS, flags=FLAGS, states=STATES, levels=LEVELS,
                           roles=ROLES, editable=EDITABLE, **values)


def paginate(query):
    number = page_number()
    rows = db.session.scalars(query.offset((number - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    return dict(rows=rows[:PAGE_SIZE], more=len(rows) > PAGE_SIZE, number=number)


def check_version(row, field="version"):
    if request.form.get(field) != str(row.version):
        abort(409, description="This record changed. Reload before continuing.")


def required(field, limit):
    value = optional_text(request.form, field, limit)
    if not value:
        raise ValueError(f"Enter {field.replace('_', ' ')}.")
    return value


def member_by_id(value):
    from app import User

    if not value.isascii() or not value.isdecimal() or len(value) > 9:
        raise ValueError("Enter a valid member number.")
    return db.session.get(User, int(value), populate_existing=True)


def visible_ids():
    return public_mountains().with_only_columns(Destination.id)


def can_view(item):
    return db.session.scalar(visible_ids().where(Destination.id == item.destination_id)) is not None


def review_query():
    if not g.kinds:
        abort(403)
    query = db.select(Submission).where(
        Submission.kind.in_(g.kinds),
        db.exists().where(Revision.submission_id == Submission.id, Revision.number == Submission.number,
                          Revision.submitted.is_(True)),
        db.or_(Submission.author_id.is_(None), Submission.author_id != g.current_user.id),
    )
    if not administrator(g.current_user):
        # Editors may inspect withheld items. Only administrators see confidential material.
        if "geographic_editor" in g.roles:
            query = query.where(~db.exists().where(Restriction.destination_id == Submission.destination_id,
                                                   Restriction.audience == "confidential"))
        else:
            query = query.where(Submission.destination_id.in_(visible_ids()))
    return gps_scope(available_submissions(query))


def owned_query():
    return gps_scope(available_submissions(db.select(Submission).where(Submission.author_id == g.current_user.id)))


def fetch(query, item_id):
    if item_id > 2147483647:
        abort(404)
    item = db.first_or_404(query.where(Submission.id == item_id).execution_options(populate_existing=True))
    if request.method == "POST":
        check_version(item)
    return item


def history(item, reviewer=False):
    revisions = db.select(Revision).filter_by(submission_id=item.id)
    events = db.select(ReviewEvent).filter_by(submission_id=item.id)
    if reviewer:
        revisions = revisions.where(Revision.submitted.is_(True))
        events = events.where(ReviewEvent.action != "draft_saved")
    else:
        events = events.where(ReviewEvent.feedback.is_not(None))
    return dict(item=item, revisions=db.session.scalars(revisions.order_by(Revision.number.desc())).all(),
                events=db.session.scalars(events.order_by(ReviewEvent.id.desc())).all())


def add_revision(item, submit):
    body = required("text", TEXT_FIELDS.get(item.kind, 2000))
    source = optional_text(request.form, "source", 300)
    if submit and item.kind in FIELDS and not source:
        raise ValueError("Provide a source or describe your first-hand observation.")
    item.number += 1
    item.state = "pending" if submit else "draft"
    item.assignee_id = None
    db.session.add(item)
    db.session.flush()
    db.session.add(Revision(submission_id=item.id, number=item.number, body=body, source=source, submitted=submit,
                            destination_version=item.destination.version))
    db.session.flush()
    record("submitted" if submit else "draft_saved", item=item)


def saved(item):
    db.session.commit()
    return redirect(url_for(".contribution", item_id=item.id), 303)


@bp.route("/contribute/<slug>", methods=["GET", "POST"])
def propose(slug):
    mountain = db.first_or_404(public_mountains().where(Destination.slug == slug))
    concern = request.args.get("concern") == "1"
    choices = FLAGS if concern else FIELDS
    if request.method == "GET":
        return page("propose", "Report a concern" if concern else "Suggest a correction",
                    mountain=mountain, choices=choices, concern=concern)
    check_version(mountain, "destination_version")
    kind = request.form.get("kind")
    action = request.form.get("action")
    if kind not in choices or action not in ("submit", "draft") or (concern and action != "submit"):
        abort(400)
    item = Submission(author_id=g.current_user.id, destination=mountain, kind=kind, number=0)
    add_revision(item, action == "submit")
    return saved(item)


@bp.get("/contributions")
def mine():
    query = owned_query().order_by(Submission.updated_at.desc(), Submission.id.desc())
    data = paginate(query)
    identifiers = [item.destination_id for item in data["rows"]]
    names = dict(db.session.execute(public_mountains().where(Destination.id.in_(identifiers))
                                    .with_only_columns(Destination.id, Destination.name)).all())
    return page("list", "My contributions", names=names, reviewing=False, **data)


@bp.route("/contributions/<int:item_id>", methods=["GET", "POST"])
def contribution(item_id):
    item = fetch(owned_query(), item_id)
    visible = can_view(item)
    if request.method == "GET":
        return page("contribution", KINDS[item.kind], visible=visible, **history(item), **review_context(item), **gps_context(item))
    action = request.form.get("action")
    if action == "acknowledge":
        item.unread = False
    elif action == "withdraw":
        if item.state in ("archived", "withdrawn") and not item.published_number:
            abort(409)
        if item.published_number:
            unpublish(item)
        item.state, item.assignee_id = "withdrawn", None
        record("withdrawn", item=item)
    elif action in ("draft", "submit"):
        if item.kind in TRIPS or item.kind in GPS:
            abort(400)
        if not visible:
            abort(404)
        if item.state not in EDITABLE or (item.kind in FLAGS and item.state != "changes_requested"):
            abort(409)
        if action == "draft" and (item.published_number or item.kind in FLAGS):
            abort(409, description="Submit this revision for review or start a separate draft.")
        check_version(item.destination, "destination_version")
        add_revision(item, action == "submit")
    else:
        abort(400)
    return saved(item)


def unpublish(item):
    if item.kind in TRIPS or item.kind in GPS:
        item.published_number = None
        return
    lock_region()
    mountain = item.destination
    # Never resurrect an older version or erase an independent editor's change.
    live = db.session.get(Revision, (item.id, item.published_number))
    if getattr(mountain, item.kind) == live.body:
        setattr(mountain, item.kind, None)
        mountain.version += 1
        audit_change(g.current_user.id, mountain.id, "unpublish", {"submission": item.id, "field": item.kind})
    item.published_number = None


@bp.get("/review")
def queue():
    query = review_query().options(joinedload(Submission.destination))
    view = request.args.get("view", "open")
    if view == "open":
        query = query.where(Submission.state.in_(OPEN))
    elif view == "assigned":
        query = query.where(Submission.assignee_id == g.current_user.id, Submission.state == "under_review")
    elif view == "concerns":
        query = query.where(Submission.kind.in_((*FLAGS, "trip_flag", "gps_flag")), Submission.state.in_(OPEN))
    elif view != "all":
        abort(400)
    query = query.order_by(Submission.kind.in_((*FLAGS, "trip_flag", "gps_flag")).desc(), Submission.updated_at, Submission.id)
    return page("list", "Review queue", view=view, reviewing=True, **paginate(query))


def approve(item, revision):
    if item.kind in ("trip", "photo", "comment", "route", "track"):
        item.state, item.published_number = "approved", item.number
        return
    if item.kind not in FIELDS:
        abort(400)
    if not can_view(item) or item.destination.version != revision.destination_version:
        abort(409, description="The catalogue changed. Request a fresh revision before approval.")
    lock_region()
    mountain = item.destination
    if not item.published_number:
        detach_publication(mountain, item.kind)
    previous = getattr(mountain, item.kind)
    setattr(mountain, item.kind, revision.body)
    mountain.version += 1
    item.published_number = item.number
    item.state = "approved"
    audit_change(g.current_user.id, mountain.id, "approve_correction",
                 {"submission": item.id, "revision": item.number, "field": item.kind, "previous": previous})


def change_visibility(mountain, audience, suppressed, reason, action):
    if audience not in LEVELS or mountain.status == "merged":
        abort(400)
    lock_region()
    rule = db.session.get(Restriction, mountain.id)
    if rule is None:
        rule = Restriction(destination_id=mountain.id)
        db.session.add(rule)
    rule.audience, rule.suppressed = audience, suppressed
    mountain.version += 1
    record(action, destination_id=mountain.id, internal=f"{audience} — {reason}")
    audit_change(g.current_user.id, mountain.id, action, {"audience": audience, "suppressed": suppressed})


@bp.route("/review/<int:item_id>", methods=["GET", "POST"])
def review(item_id):
    item = fetch(review_query(), item_id)
    if request.method == "GET":
        return page("review", KINDS[item.kind], **history(item, reviewer=True), **review_context(item), **gps_context(item))
    action = request.form.get("action")
    actor = g.current_user.id
    feedback = None
    note = optional_text(request.form, "internal", 2000)
    if action in ("claim", "assign"):
        if item.state not in ("pending", "under_review"):
            abort(409)
        if action == "assign":
            if not administrator(g.current_user):
                abort(403)
            target = member_by_id(request.form.get("member", ""))
            if not target or target.id == item.author_id or item.kind not in review_kinds(roles_for(target)):
                abort(403)
            rule = db.session.get(Restriction, item.destination_id)
            if rule and rule.audience == "confidential" and not administrator(target):
                abort(403)
            if not can_view(item) and "geographic_editor" not in roles_for(target):
                abort(403)
            item.assignee_id = target.id
        else:
            if item.assignee_id and item.assignee_id != actor:
                abort(409)
            item.assignee_id = actor
        item.state = "under_review"
        note = f"Assigned to member {item.assignee_id}."
    elif action == "suspend":
        if not item.published_number:
            abort(409)
        note = required("internal", 2000)
        unpublish(item)
        item.state, item.assignee_id = "suspended", None
        feedback = "The published content has been removed pending review."
    elif action == "archive":
        if item.state not in ("withdrawn", "suspended", "rejected") or item.published_number:
            abort(409)
        note = required("internal", 2000)
        item.state = "archived"
    else:
        if item.state != "under_review" or item.assignee_id != actor:
            abort(403)
        if action == "note":
            note = required("internal", 2000)
        elif action == "release":
            item.state, item.assignee_id = "pending", None
        else:
            feedback = required("feedback", 1500)
            if action == "approve":
                approve(item, db.session.get(Revision, (item.id, item.number)))
            elif action == "request_changes" and item.kind not in ("photo", "comment", "trip_flag", *GPS):
                item.state = "changes_requested"
            elif action == "reject":
                item.state = "rejected"
            elif action == "resolve" and item.kind in ("trip_flag", "gps_flag"):
                item.state = "archived"
            elif action in ("resolve", "suppress") and item.kind in FLAGS:
                if action == "suppress":
                    check_version(item.destination, "destination_version")
                    rule = db.session.get(Restriction, item.destination_id)
                    change_visibility(item.destination, rule.audience if rule else "public", True,
                                      required("internal", 2000), "suppress")
                item.state = "archived"
            else:
                abort(400)
            item.assignee_id = None
    item.version += 1
    record(action, item=item, internal=note, feedback=feedback)
    db.session.commit()
    flash("Review saved.", "success")
    return redirect(url_for(".queue"), 303)


@bp.route("/review/permissions", methods=["GET", "POST"])
def permissions():
    if not administrator(g.current_user):
        abort(403)
    if request.method == "GET":
        grants = db.select(Grant).order_by(Grant.role, Grant.user_id)
        events = db.session.scalars(db.select(ReviewEvent).where(ReviewEvent.action.in_(("grant", "revoke")))
                                    .order_by(ReviewEvent.id.desc()).limit(20)).all()
        return page("permissions", "Review permissions", events=events, **paginate(grants))
    target = member_by_id(request.form.get("member", ""))
    role = request.form.get("role")
    action = request.form.get("action")
    if role not in ROLES or not target or action not in ("grant", "revoke"):
        abort(400)
    grant = db.session.get(Grant, (target.id, role))
    if action == "grant":
        if not eligible(target) or target.is_admin:
            abort(403)
        if grant:
            abort(409)
        db.session.add(Grant(user_id=target.id, role=role))
    else:
        if not grant:
            abort(409)
        db.session.delete(grant)
        db.session.flush()
        remaining = review_kinds(roles_for(target))
        for item in db.session.scalars(db.select(Submission).filter_by(assignee_id=target.id)):
            if item.kind not in remaining or role == "geographic_editor":
                item.assignee_id = None
                item.state = "pending"
                record("unassigned", item=item)
    record(action, internal=f"Member {target.id} · {ROLES[role]} — {required('reason', 500)}")
    db.session.commit()
    return redirect(url_for(".permissions"), 303)


def geography_query():
    if "geographic_editor" not in g.roles:
        abort(403)
    query = active_destinations().where(Destination.status == "published")
    if not administrator(g.current_user):
        query = query.where(~db.exists().where(Restriction.destination_id == Destination.id,
                                               Restriction.audience == "confidential").correlate(Destination))
    return query


@bp.get("/review/visibility")
def geography():
    query = geography_query().join(Restriction, Restriction.destination_id == Destination.id).where(
        db.or_(Restriction.audience != "public", Restriction.suppressed.is_(True))
    ).order_by(Restriction.suppressed.desc(), Destination.search_name, Destination.id)
    return page("geography", "Restricted mountains", **paginate(query))


@bp.route("/review/visibility/<int:destination_id>", methods=["GET", "POST"])
def visibility(destination_id):
    if destination_id > 2147483647:
        abort(404)
    mountain = db.first_or_404(geography_query().where(Destination.id == destination_id))
    rule = db.session.get(Restriction, destination_id)
    if request.method == "GET":
        events = db.session.scalars(db.select(ReviewEvent).filter_by(destination_id=destination_id)
                                    .where(ReviewEvent.submission_id.is_(None))
                                    .order_by(ReviewEvent.id.desc()).limit(30)).all()
        return page("visibility", "Mountain visibility", mountain=mountain, rule=rule, events=events)
    check_version(mountain)
    action = request.form.get("action")
    audience = rule.audience if rule else "public"
    suppressed = bool(rule and rule.suppressed)
    if action == "suppress":
        suppressed = True
    elif action == "restore":
        if not suppressed or request.form.get("confirmed") != "yes":
            abort(400)
        suppressed = False
    elif action == "audience":
        audience = request.form.get("audience")
        if audience == "confidential" and not administrator(g.current_user):
            abort(403)
    else:
        abort(400)
    change_visibility(mountain, audience, suppressed, required("reason", 1000), action)
    db.session.commit()
    return redirect(url_for(".visibility", destination_id=destination_id), 303)
