"""Reviewable routes, bounded GPS ingestion and authenticated downloads."""
from datetime import timedelta
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import click
from flask import Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import ServiceUnavailable

from extensions import db
from . import gps_worker as worker
from .gps import (ORIGINS, TYPES, Approach, Route, RouteFlag, RouteReport, RouteSave, Track,
                  enabled, routes, tracks)
from .models import Destination, utc_now
from .moderation import eligible, record, roles_for
from .moderation_routes import paginate, required
from .personal import TOKEN_RE, insert_once, new_token
from .report_photos import configured, storage
from .report_routes import identifier, serialize, submit
from .reports import Edition, parse_day, published, enabled as reports_enabled
from .routes import public_mountains

bp = Blueprint("gps", __name__, url_prefix="/member/backcountry/routes")


@bp.before_request
def authorize():
    if not g.current_user:
        return redirect(url_for("login", next=request.path))
    if not eligible(g.current_user):
        abort(403)
    if request.method == "POST" and request.endpoint not in ("gps.upload", "gps.preview"):
        serialize()
    g.roles = roles_for(g.current_user)
    g.editor = "geographic_editor" in g.roles


@bp.after_request
def close(response):
    if response.status_code >= 400:
        db.session.rollback()
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.errorhandler(ValueError)
@bp.errorhandler(IntegrityError)
def invalid(error):
    db.session.rollback()
    if isinstance(error, IntegrityError):
        return "This record changed. Reload before trying again.", 409
    return page("error", "Check your route", message=str(error)), 400


def page(name, title, **data):
    return render_template("backcountry/gps/" + name + ".html", title=title, types=TYPES,
                           origins=ORIGINS, editor=g.editor, **data)


def route_by_id(value):
    return db.first_or_404(routes().where(Route.id == identifier(str(value))))


def target(route):
    return redirect(url_for(".detail", route_id=route.id), 303)


@bp.get("")
def library():
    query = routes()
    if request.args.get("saved"):
        query = query.where(Route.id.in_(db.select(RouteSave.route_id).filter_by(user_id=g.current_user.id)))
    if request.args.get("q"):
        query = query.where(Route.name.icontains(request.args["q"][:160], autoescape=True))
    pending = db.session.scalars(db.select(Track).where(Track.owner_id == g.current_user.id,
        Track.submission_id.is_(None), Track.route_id.in_(routes().with_only_columns(Route.id)))).all()
    return page("library", "Route library", pending=pending, **paginate(query.order_by(Route.name, Route.id)))


@bp.route("/new", methods=["GET", "POST"])
def propose():
    if request.method == "GET":
        return page("new", "Propose a route", mountains=db.session.scalars(
            public_mountains().order_by(Destination.name)).all())
    ids = {identifier(i) for i in request.form.getlist("peak")}
    peaks = db.session.scalars(public_mountains().where(Destination.id.in_(ids)).order_by(Destination.id)).all()
    travel = request.form.get("travel")
    if not 1 <= len(ids) <= 30 or len(peaks) != len(ids) or travel not in TYPES:
        raise ValueError("Choose a travel type and up to 30 available peaks.")
    name, description = required("name", 160), required("description", 3000)
    item = submit("route", peaks[0].id, name)
    db.session.add(Route(submission=item, name=name, description=description, travel=travel, peaks=peaks))
    db.session.commit()
    return redirect(url_for("moderation.contribution", item_id=item.id), 303)


@bp.get("/<int:route_id>")
def detail(route_id):
    route = route_by_id(route_id)
    paths = db.session.scalars(tracks().filter_by(route_id=route.id)
                               .order_by(Track.representative.desc(), Track.created_at.desc())).all()
    roads = db.session.scalars(routes().where(Route.id.in_(
        db.select(Approach.road_id).filter_by(route_id=route.id)))).all()
    history = []
    if reports_enabled():
        history = db.session.scalars(published().where(Edition.id.in_(
            db.select(RouteReport.edition_id).filter_by(route_id=route.id)))
            .order_by(Edition.start.desc())).all()
    return page("detail", route.name, route=route, paths=paths, roads=roads, history=history,
                saved=db.session.get(RouteSave, (route.id, g.current_user.id)), ready=configured(),
                choices=db.session.scalars(routes().where(Route.id != route.id).order_by(Route.name)).all()
                if g.editor else [], token=new_token())


@bp.post("/<int:route_id>")
def update(route_id):
    route = route_by_id(route_id)
    action = request.form.get("action")
    if action in ("save", "unsave"):
        key = dict(user_id=g.current_user.id, route_id=route.id)
        if action == "save":
            insert_once(RouteSave, ("route_id","user_id"), key)
        else:
            db.session.execute(db.delete(RouteSave).filter_by(**key))
    elif action == "flag":
        track_id = request.form.get("track") or None
        if track_id:
            db.first_or_404(tracks().where(Track.id == track_id, Track.route_id == route.id))
        item = submit("gps_flag", route.peaks[0].id, required("reason", 1500))
        db.session.add(RouteFlag(id=item.id, route_id=route.id, track_id=track_id))
        flash("Concern sent to the geographic review queue.", "success")
    elif not g.editor:
        abort(403)
    elif action == "representative":
        path = db.first_or_404(tracks().where(Track.route_id == route.id, Track.id == request.form.get("track")))
        db.session.execute(db.update(Track).where(Track.route_id == route.id).values(representative=False))
        path.representative = True
        record("representative", item=route.submission, internal=path.id)
    elif action in ("road", "unlink", "merge"):
        other = route_by_id(request.form.get("other"))
        if other.id == route.id:
            abort(400)
        if action == "merge":
            if request.form.get("confirm") != "yes" or route.travel != other.travel or (
                {p.id for p in route.peaks} != {p.id for p in other.peaks}
            ):
                raise ValueError("Confirm a duplicate with the same travel type and peaks.")
            merge(route, other)
            route = other
        else:
            if other.travel != "Road access" or route.travel == "Road access":
                abort(400)
            key = dict(route_id=route.id, road_id=other.id)
            if action == "road":
                insert_once(Approach, ("route_id","road_id"), key)
            else:
                db.session.execute(db.delete(Approach).filter_by(**key))
            record(action, item=route.submission, internal=other.name)
    else:
        abort(400)
    db.session.commit()
    return target(route)


def merge(route, other):
    for cls, field, partner in ((RouteSave,"route_id","user_id"), (Approach,"route_id","road_id"),
                                (Approach,"road_id","route_id"), (RouteReport,"route_id","edition_id")):
        for row in db.session.scalars(db.select(cls).filter_by(**{field:route.id})).all():
            key = {field:other.id, partner:getattr(row, partner)}
            values = dict(key)
            if cls is RouteReport:
                values["track_id"] = row.track_id
            insert_once(cls, (field, partner), values)
            db.session.delete(row)
    db.session.execute(db.update(Track).where(Track.route_id == route.id)
                       .values(route_id=other.id, representative=False))
    db.session.execute(db.update(RouteFlag).where(RouteFlag.route_id == route.id).values(route_id=other.id))
    route.merged_into = other.id
    record("merge_route", item=route.submission, internal=str(other.id))
    record("receive_route", item=other.submission, internal=str(route.id))


def process(raw):
    if len(raw) > worker.LIMIT:
        abort(413)
    try:
        result = subprocess.run([sys.executable, "-I", "-B", str(Path(worker.__file__))], input=raw,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={k: os.environ[k] for k in ("PATH","SYSTEMROOT","TEMP","TMP") if k in os.environ})
    except subprocess.TimeoutExpired:
        raise ValueError("Track processing timed out. Try a smaller track.") from None
    if result.returncode or len(result.stdout) > worker.LIMIT:
        raise ValueError("Choose a valid GPX track, GPX route or KML line within the stated limits.")
    return json.loads(result.stdout)


def put(data):
    key = new_token() + ".json"
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    for attempt in range(2):
        try:
            storage("save", key, raw, gps=True)
            return key
        except ServiceUnavailable:
            if attempt:
                raise


def geometry(track):
    return json.loads(storage("read", track.object_key, gps=True))


def assign(track, data):
    track.stats = worker.summarize(data, track.origin)
    track.preview = worker.simplified(data)
    track.west, track.south, track.east, track.north = track.stats["bounds"]


def persist(track, data):
    previous = track.object_key
    key = put(data)
    track.object_key = key
    try:
        db.session.add(track)
        db.session.commit()
    except Exception:
        db.session.rollback()
        storage("delete", key, gps=True)
        raise
    if previous:
        storage("delete", previous, gps=True)


@bp.post("/<int:route_id>/upload")
def upload(route_id):
    route_by_id(route_id)
    token = request.form.get("token","")
    if not TOKEN_RE.fullmatch(token):
        abort(400)
    if not configured():
        abort(503)
    file = request.files.get("file")
    if not file or len(list(request.files.items(multi=True))) != 1:
        raise ValueError("Choose a single GPX or KML file.")
    owner = g.current_user.id
    db.session.rollback()
    data = process(file.read(worker.LIMIT+1))
    serialize()
    if not eligible(g.current_user):
        abort(403)
    route_by_id(route_id)
    existing = db.session.get(Track, token)
    if existing:
        if existing.owner_id != owner or existing.route_id != route_id:
            abort(409)
    else:
        if db.session.scalar(db.select(db.func.count(Track.id)).filter_by(
            owner_id=owner, submission_id=None)) >= 5:
            raise ValueError("Finish or discard one of your five pending previews first.")
        track = Track(id=token, route_id=route_id, owner_id=owner)
        assign(track, data)
        persist(track, data)
    return redirect(url_for(".preview", key=token), 303)


def owned(key):
    track = db.first_or_404(db.select(Track).filter_by(id=key, owner_id=g.current_user.id))
    route_by_id(track.route_id)
    return track


@bp.route("/preview/<key>", methods=["GET","POST"])
def preview(key):
    if request.method == "POST":
        serialize()
    track = owned(key)
    if track.submission_id:
        return redirect(url_for("moderation.contribution", item_id=track.submission_id), 303)
    if request.method == "GET":
        return page("preview", "Review your track", track=track, data=geometry(track))
    if request.form.get("action") == "discard":
        storage("delete", track.object_key, gps=True)
        db.session.delete(track)
        db.session.commit()
        return redirect(url_for(".library"),303)
    origin = request.form.get("origin")
    if origin not in ORIGINS or request.form.get("rights") != "yes":
        raise ValueError("Choose the track origin and confirm permission to share it.")
    day = parse_day(request.form.get("day"))
    credit = required("credit",120)
    data = worker.trim(geometry(track), int(request.form.get("start") or 0), int(request.form.get("end") or 0),
                       {identifier(i) for i in request.form.getlist("keep")})
    track.origin, track.day, track.credit = origin, day, credit
    assign(track, data)
    for line in data["lines"] + [data["marks"]]:
        for point in line:
            point[3] = None
    track.submission = submit("track",track.route.peaks[0].id,required("title",160))
    persist(track,data)
    return redirect(url_for("moderation.contribution",item_id=track.submission_id),303)


def permitted_track(key):
    track = db.session.scalar(tracks().where(Track.id == key))
    if track:
        return track
    row = db.get_or_404(Track,key)
    route_by_id(row.route_id)
    if row.submission_id is None:
        if row.owner_id != g.current_user.id:
            abort(404)
    elif row.submission.state not in ("pending","under_review") or (
        row.owner_id != g.current_user.id and not g.editor
    ):
        abort(404)
    return row


@bp.get("/tracks/<key>")
def track_detail(key):
    track = permitted_track(key)
    return page("track", track.title, track=track, data=geometry(track))


@bp.get("/tracks/<key>.<fmt>")
def download(key,fmt):
    if fmt not in ("gpx","kml"):
        abort(404)
    track = db.first_or_404(tracks().where(Track.id == key))
    content = worker.export(geometry(track),fmt)
    return Response(content, mimetype="application/gpx+xml" if fmt=="gpx" else "application/vnd.google-earth.kml+xml",
                    headers={"Content-Disposition": f'attachment; filename="{track.origin.lower()}-track.{fmt}"'})


@bp.get("/overlay")
def overlay():
    bounds = [float(v) for v in request.args.get("bbox","").split(",")]
    if len(bounds)!=4 or not all(map(math.isfinite,bounds)):
        abort(400)
    west,south,east,north = bounds
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        abort(400)
    rows = db.session.scalars(tracks().where(Track.west<=east,Track.east>=west,Track.south<=north,
        Track.north>=south).order_by(Track.representative.desc(),Track.id).limit(41)).all()
    return jsonify(truncated=len(rows)>40, tracks=[dict(
        name=t.route.name, travel=t.route.travel, origin=t.origin, lines=t.preview,
        url=url_for(".detail",route_id=t.route_id)) for t in rows[:40]])


@bp.route("/reports/<int:edition_id>", methods=["GET","POST"])
def link_report(edition_id):
    if not reports_enabled():
        abort(404)
    edition = db.first_or_404(published().where(Edition.id == identifier(str(edition_id))))
    if edition.report.author_id != g.current_user.id:
        abort(403)
    ids = [p.destination_id for p in edition.peaks]
    choices = routes().where(Route.peaks.any(Destination.id.in_(ids)))
    if request.method == "GET":
        return page("link", "Link a route", edition=edition,
                    choices=db.session.scalars(choices.order_by(Route.name)).all(),
                    paths=db.session.scalars(tracks().where(Track.route_id.in_(
                        choices.with_only_columns(Route.id)))).all())
    route = db.first_or_404(choices.where(Route.id == identifier(request.form.get("route"))))
    track_id = request.form.get("track") or None
    if track_id:
        db.first_or_404(tracks().filter_by(route_id=route.id,id=track_id))
    link = db.session.get(RouteReport,(edition.id,route.id))
    if link:
        db.session.delete(link)
        db.session.flush()
    if request.form.get("action") != "unlink":
        db.session.add(RouteReport(edition_id=edition.id,route_id=route.id,track_id=track_id))
    record("report_route",item=edition.report.submission,internal=f"Route {route.id}")
    db.session.commit()
    if request.form.get("action") == "upload":
        return redirect(url_for(".detail",route_id=route.id,_anchor="upload"),303)
    return redirect(url_for("reports.detail",key=edition.report_id),303)


@bp.cli.command("cleanup")
def cleanup():
    """Remove unsubmitted private previews older than 24 hours."""
    if not enabled() or not configured():
        raise click.ClickException("Enable GPS and private storage first.")
    cutoff = utc_now()-timedelta(hours=24)
    serialize()
    rows = db.session.scalars(db.select(Track).where(Track.submission_id.is_(None),
                                                      Track.created_at < cutoff).limit(100)).all()
    for row in rows:
        storage("delete",row.object_key,gps=True)
        db.session.delete(row)
    db.session.commit()
    click.echo(f"Removed {len(rows)} expired previews.")
