from datetime import date, datetime, timezone

from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from extensions import db
from permissions import Capability, has_capability
from .models import Destination
from .moderation import eligible
from .reports import enabled as reports_enabled
from .personal import (
    Ascent, AscentHistoryShare, TOKEN_RE, VISIBILITIES, WishlistPeak,
    activity_filter, ascent_fields, date_label, insert_once, lock_destinations,
    new_token, personal_states,
)
from .routes import MAP_LIMIT, PAGE_SIZE, filter_mountains, page_number, public_fields, public_mountains

bp = Blueprint("backcountry_personal", __name__)
EXPORT_ENDPOINT = "backcountry_personal.export"
SHARED_ENDPOINTS = {"backcountry_personal.shared_ascent", "backcountry_personal.shared_history"}


@bp.before_request
def require_personal_access():
    capability = Capability.BACKCOUNTRY_PERSONAL
    if request.endpoint == EXPORT_ENDPOINT:
        capability = Capability.BACKCOUNTRY_EXPORT
    elif request.endpoint in SHARED_ENDPOINTS:
        capability = Capability.BACKCOUNTRY_SHARE
    if g.current_user is None:
        if request.path.startswith("/api/"):
            abort(401)
        return redirect(url_for("login", next=request.path))
    if not has_capability(g.current_user, capability):
        if request.endpoint == "backcountry_personal.dashboard" and has_capability(
            g.current_user, Capability.BACKCOUNTRY_EXPORT
        ):
            return redirect(url_for(".export"))
        abort(403)
    return None


@bp.after_request
def close_failed_write(response):
    if request.method == "POST" and response.status_code >= 400:
        db.session.rollback()
    if request.endpoint in SHARED_ENDPOINTS:
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Robots-Tag"] = "noindex"
    return response


def _geography_enabled():
    return current_app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"]


def _can_share():
    return has_capability(g.current_user, Capability.BACKCOUNTRY_SHARE)


def _page():
    try:
        return page_number()
    except ValueError as error:
        abort(400, description=str(error))


def _save():
    try:
        db.session.commit()
    except (IntegrityError, StaleDataError):
        db.session.rollback()
        abort(409, description="Your log changed. Reload this page and try again.")


def _ascent_rows(owner_id):
    return db.select(Ascent).where(Ascent.user_id == owner_id)


def _wishlist_rows(owner_id):
    return db.select(WishlistPeak).where(WishlistPeak.user_id == owner_id)


def _recent_ascents(query):
    return query.order_by(Ascent.date_year.desc().nulls_last(), Ascent.date_month.desc().nulls_last(),
                          Ascent.date_day.desc().nulls_last(), Ascent.id.desc())


def _recent_wishlist(query):
    return query.order_by(WishlistPeak.created_at.desc(), WishlistPeak.destination_id)


def _visible_names(rows):
    if not rows or not _geography_enabled():
        return {}
    identifiers = {row.destination_id for row in rows}
    entries = db.session.execute(public_mountains().where(Destination.id.in_(identifiers))
                                 .with_only_columns(Destination.id, Destination.slug, Destination.name)).all()
    return {entry.id: entry for entry in entries}


def _log_page(template, title, *, rows, **data):
    return render_template(template, title=title, dates=date_label, mountains=_visible_names(rows),
                           rows=rows, **data)


def _editable_mountain(slug, *, locked=False):
    if not _geography_enabled():
        abort(404)
    query = public_mountains().where(Destination.slug == slug)
    destination = db.first_or_404(query)
    if locked:
        lock_destinations(destination.id)
        destination = db.first_or_404(query.execution_options(populate_existing=True))
    return destination


def _owned_ascent(ascent_id):
    if ascent_id > 2147483647:
        abort(404)
    return db.first_or_404(_ascent_rows(g.current_user.id).where(Ascent.id == ascent_id))


def _verify_version(ascent):
    if request.form.get("version") != str(ascent.version):
        abort(409, description="This ascent changed. Reload before editing it.")


def _edit_form(ascent=None, mountain=None, create_key=None, *, error=None, form_action=None):
    saved_date = ""
    approximate_date = None
    if ascent and ascent.date_precision == "exact":
        saved_date = date(ascent.date_year, ascent.date_month, ascent.date_day).isoformat()
    elif ascent and ascent.date_precision in {"year", "month"}:
        approximate_date = date_label(ascent)
    template = "backcountry/_ascent_dialog_form.html" if form_action else "backcountry/ascent_form.html"
    return render_template(template, title="Edit ascent" if ascent else "Bag a peak",
                           ascent=ascent, mountain=mountain, values=request.form or {},
                           saved_date=saved_date, approximate_date=approximate_date,
                           max_date=date.today().isoformat(), options=VISIBILITIES if _can_share() and mountain
                           else {"private": VISIBILITIES["private"]},
                           create_key=create_key, error=error, form_action=form_action)


@bp.get("/member/backcountry")
def dashboard():
    owner_id = g.current_user.id
    query = _ascent_rows(owner_id)
    page = _page()
    rows = db.session.scalars(_recent_ascents(query).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    total, unique = db.session.execute(query.with_only_columns(
        db.func.count(Ascent.id), db.func.count(db.distinct(Ascent.destination_id))
    )).one()
    annual = db.session.execute(query.with_only_columns(Ascent.date_year, db.func.count(Ascent.id))
                                .where(Ascent.date_year.is_not(None)).group_by(Ascent.date_year)
                                .order_by(Ascent.date_year.desc())).all()
    wanted = db.session.scalars(_recent_wishlist(_wishlist_rows(owner_id)).limit(8)).all()
    wish_count = db.session.scalar(_wishlist_rows(owner_id).with_only_columns(
        db.func.count(WishlistPeak.destination_id)
    ))
    history = db.session.get(AscentHistoryShare, owner_id) if _can_share() else None
    return _log_page("backcountry/dashboard.html", "My Backcountry", rows=rows[:PAGE_SIZE],
                     total=total, unique=unique, annual=annual, wanted=wanted, wish_count=wish_count,
                     wish_names=_visible_names(wanted), page=page, more=len(rows) > PAGE_SIZE,
                     can_share=_can_share(), history=history, geography_enabled=_geography_enabled())


@bp.get("/member/backcountry/wishlist")
def wishlist():
    page = _page()
    rows = db.session.scalars(_recent_wishlist(_wishlist_rows(g.current_user.id))
                              .offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    return _log_page("backcountry/wishlist.html", "My wishlist", rows=rows[:PAGE_SIZE],
                     page=page, more=len(rows) > PAGE_SIZE)


@bp.post("/member/backcountry/wishlist/<slug>")
def save_wish(slug):
    destination = _editable_mountain(slug, locked=True)
    insert_once(WishlistPeak, ("user_id", "destination_id"),
                {"user_id": g.current_user.id, "destination_id": destination.id})
    _save()
    flash("Added to your wishlist.", "success")
    if request.args.get("from") == "map":
        return redirect(url_for("backcountry.explore", _anchor="mountain-map"), code=303)
    return redirect(url_for("backcountry.mountain", slug=slug), code=303)


@bp.post("/member/backcountry/wishlist/remove/<int:destination_id>")
def remove_wish(destination_id):
    if destination_id > 2147483647:
        abort(404)
    db.session.execute(db.delete(WishlistPeak).where(WishlistPeak.destination_id == destination_id,
                                                   WishlistPeak.user_id == g.current_user.id))
    _save()
    flash("Removed from your wishlist.", "success")
    if request.form.get("return_to") == "mountain":
        mountain = db.session.get(Destination, destination_id)
        if mountain and _visible_names([WishlistPeak(destination_id=destination_id)]):
            return redirect(url_for("backcountry.mountain", slug=mountain.slug), code=303)
    return redirect(url_for(".wishlist"), code=303)


@bp.route("/member/backcountry/mountains/<slug>/bag", methods=["GET", "POST"])
def new_ascent(slug):
    from_map = request.args.get("from") == "map"
    form_action = None
    if request.args.get("dialog") == "1":
        form_action = url_for(".new_ascent", slug=slug, dialog="1", **{"from": "map" if from_map else None})
    if request.method == "GET":
        return _edit_form(mountain=_editable_mountain(slug), create_key=new_token(), form_action=form_action)
    key = request.form.get("create_key", "")
    if not TOKEN_RE.fullmatch(key):
        abort(400, description="Reload the form before adding an ascent.")
    mountain = _editable_mountain(slug, locked=True)
    try:
        fields = ascent_fields(request.form, can_share=_can_share())
    except ValueError as error:
        db.session.rollback()
        return _edit_form(mountain=mountain, create_key=key, error=str(error), form_action=form_action), 400
    insert_once(Ascent, ("user_id", "create_key"), {
        "user_id": g.current_user.id, "destination_id": mountain.id, "create_key": key, **fields,
    })
    saved = db.session.scalar(_ascent_rows(g.current_user.id).where(Ascent.create_key == key))
    if not saved or saved.destination_id != mountain.id:
        abort(409, description="Reload the form before recording a different mountain.")
    _save()
    if form_action:
        if from_map:
            if reports_enabled() and eligible(g.current_user):
                return "", 201, {"X-Trip-Report-URL": url_for("reports.new", ascent=saved.id)}
            return "", 201
        state = personal_states(g.current_user.id, [mountain.id])[mountain.id]
        return render_template("backcountry/_mountain_activity.html", mountain=mountain, state=state), 201
    flash("Ascent saved.", "success")
    if from_map:
        return redirect(url_for("backcountry.explore", _anchor="mountain-map"), code=303)
    return redirect(url_for("backcountry.mountain", slug=slug), code=303)


@bp.route("/member/backcountry/ascents/<int:ascent_id>", methods=["GET", "POST"])
def edit_ascent(ascent_id):
    ascent = _owned_ascent(ascent_id)
    mountain = _visible_names([ascent]).get(ascent.destination_id)
    if request.method == "POST":
        _verify_version(ascent)
        try:
            fields = ascent_fields(request.form, can_share=_can_share() and mountain is not None,
                                   current_ascent=ascent)
        except ValueError as error:
            return _edit_form(ascent, mountain, error=str(error)), 400
        for name, value in fields.items():
            setattr(ascent, name, value)
        _save()
        flash("Ascent updated.", "success")
        return redirect(url_for(".dashboard"), code=303)
    return _edit_form(ascent, mountain)


@bp.post("/member/backcountry/ascents/<int:ascent_id>/delete")
def delete_ascent(ascent_id):
    ascent = _owned_ascent(ascent_id)
    _verify_version(ascent)
    if request.form.get("confirm_delete") != "yes":
        abort(400, description="Confirm the deletion before removing an ascent.")
    db.session.delete(ascent)
    _save()
    flash("Ascent deleted.", "success")
    return redirect(url_for(".dashboard"), code=303)


@bp.route("/member/backcountry/export", methods=["GET", "POST"])
def export():
    if request.method == "GET":
        return render_template("backcountry/export.html", title="Export my Backcountry data")
    owner_id = g.current_user.id
    ascents = db.session.scalars(_recent_ascents(_ascent_rows(owner_id))).all()
    wishes = db.session.scalars(_recent_wishlist(_wishlist_rows(owner_id))).all()
    names = _visible_names([*ascents, *wishes])

    def public_mountain(destination_id):
        entry = names.get(destination_id)
        return {"name": entry.name, "slug": entry.slug} if entry else None

    response = jsonify(
        schema_version=1, exported_at=datetime.now(timezone.utc).isoformat(),
        share_history=db.session.get(AscentHistoryShare, owner_id) is not None,
        ascents=[{"mountain": public_mountain(ascent.destination_id), "precision": ascent.date_precision,
                  "year": ascent.date_year, "month": ascent.date_month, "day": ascent.date_day,
                  "notes": ascent.notes, "visibility": ascent.visibility, "report_later": ascent.report_later,
                  "recorded_at": ascent.created_at.isoformat()} for ascent in ascents],
        wishlist=[{"mountain": public_mountain(wish.destination_id), "saved_at": wish.created_at.isoformat()}
                  for wish in wishes],
    )
    response.headers["Content-Disposition"] = 'attachment; filename="dmwas-backcountry.json"'
    return response


@bp.post("/member/backcountry/share-history")
def update_history_share():
    if not _can_share():
        abort(403)
    owner_id = g.current_user.id
    action = request.form.get("action")
    if action == "enable":
        insert_once(AscentHistoryShare, ("user_id",), {"user_id": owner_id})
    elif action == "disable":
        db.session.execute(db.delete(AscentHistoryShare).where(AscentHistoryShare.user_id == owner_id))
    else:
        abort(400, description="Choose a sharing action.")
    _save()
    return redirect(url_for(".dashboard"), code=303)


def _check_sharing(token, owner):
    if not TOKEN_RE.fullmatch(token) or not has_capability(owner, Capability.BACKCOUNTRY_SHARE):
        abort(404)


@bp.get("/member/backcountry/shared/ascent/<token>")
def shared_ascent(token):
    if not _geography_enabled() or not TOKEN_RE.fullmatch(token):
        abort(404)
    ascent = db.first_or_404(db.select(Ascent).where(Ascent.share_token == token, Ascent.visibility == "link"))
    _check_sharing(token, ascent.owner)
    names = _visible_names([ascent])
    if ascent.destination_id not in names:
        abort(404)
    return render_template("backcountry/shared_ascents.html", title="Shared ascent", dates=date_label,
                           rows=[ascent], mountains=names)


@bp.get("/member/backcountry/shared/history/<token>")
def shared_history(token):
    if not _geography_enabled() or not TOKEN_RE.fullmatch(token):
        abort(404)
    history = db.first_or_404(db.select(AscentHistoryShare).where(AscentHistoryShare.token == token))
    _check_sharing(token, history.owner)
    page = _page()
    destinations = public_mountains().with_only_columns(Destination.id).order_by(None)
    query = _recent_ascents(_ascent_rows(history.user_id).where(
        Ascent.visibility == "history", Ascent.destination_id.in_(destinations)
    ))
    rows = db.session.scalars(query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    return _log_page("backcountry/shared_ascents.html", "Shared ascent history", rows=rows[:PAGE_SIZE],
                     token=token, page=page, more=len(rows) > PAGE_SIZE)


@bp.get("/api/backcountry/personal/mountains")
def map_markers():
    if not _geography_enabled():
        abort(404)
    try:
        query = activity_filter(filter_mountains(request.args), g.current_user.id, request.args.get("status"))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    rows = db.session.scalars(query.limit(MAP_LIMIT + 1)).all()
    visible = rows[:MAP_LIMIT]
    states = personal_states(g.current_user.id, [entry.id for entry in visible])
    return jsonify(mountains=[
        {
            **public_fields(entry), "personal": states[entry.id],
            "bag_url": url_for(".new_ascent", slug=entry.slug, **{"from": "map"}),
            "wishlist_url": None if states[entry.id]["wished"] else
            url_for(".save_wish", slug=entry.slug, **{"from": "map"}),
        }
        for entry in visible
    ], truncated=len(rows) > MAP_LIMIT)
