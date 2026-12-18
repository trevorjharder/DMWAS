"""Route identities, private track previews and scoped catalogue queries."""
from flask import current_app, g
from sqlalchemy import or_

from extensions import db
from .models import Destination, utc_now
from .moderation import GPS, Revision, Submission, eligible


TYPES = ("Hiking", "Off-trail", "Scrambling", "Mountaineering", "Road access", "Winter travel", "Traverse")
ORIGINS = ("Recorded", "Planned", "Modified", "Unknown")


class Route(db.Model):
    __tablename__ = "backcountry_route"
    id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), primary_key=True)
    submission = db.relationship(Submission)
    name = db.Column(db.String(160), nullable=False)
    travel = db.Column(db.String(24), nullable=False)
    description = db.Column(db.Text, nullable=False)
    merged_into = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"))
    peaks = db.relationship(Destination, secondary="backcountry_route_peak", order_by=Destination.name)


route_peak = db.Table("backcountry_route_peak",
    db.Column("route_id", db.Integer, db.ForeignKey("backcountry_route.id"), primary_key=True),
    db.Column("destination_id", db.Integer, db.ForeignKey("backcountry_destination.id"), primary_key=True))


class Track(db.Model):
    __tablename__ = "backcountry_track"

    @property
    def title(self):
        if not self.submission_id:
            return "Private preview"
        number = self.submission.published_number or self.submission.number
        return db.session.get(Revision, (self.submission_id, number)).body

    id = db.Column(db.String(32), primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), nullable=False, index=True)
    route = db.relationship(Route)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), unique=True)
    submission = db.relationship(Submission)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    object_key = db.Column(db.String(64), nullable=False, unique=True)
    origin = db.Column(db.String(16))
    credit = db.Column(db.String(120))
    day = db.Column(db.Date)
    stats = db.Column(db.JSON, nullable=False)
    preview = db.deferred(db.Column(db.JSON, nullable=False))
    west = db.Column(db.Float, nullable=False)
    south = db.Column(db.Float, nullable=False)
    east = db.Column(db.Float, nullable=False)
    north = db.Column(db.Float, nullable=False)
    representative = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (
        db.Index("uq_bc_representative", "route_id", unique=True,
                 sqlite_where=db.text("representative"), postgresql_where=db.text("representative")),
        db.Index("ix_bc_track_bounds", "west", "south", "east", "north"),
    )


class RouteSave(db.Model):
    __tablename__ = "backcountry_route_save"
    route_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)


class Approach(db.Model):
    __tablename__ = "backcountry_approach"
    route_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), primary_key=True)
    road_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), primary_key=True)


class RouteFlag(db.Model):
    __tablename__ = "backcountry_route_flag"
    id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), nullable=False)
    track_id = db.Column(db.String(32), db.ForeignKey("backcountry_track.id"))


class RouteReport(db.Model):
    __tablename__ = "backcountry_route_report"
    edition_id = db.Column(db.Integer, db.ForeignKey("backcountry_report_edition.id"), primary_key=True)
    route_id = db.Column(db.Integer, db.ForeignKey("backcountry_route.id"), primary_key=True)
    track_id = db.Column(db.String(32), db.ForeignKey("backcountry_track.id"))


def enabled():
    return all(current_app.config["BACKCOUNTRY_" + key + "_ENABLED"]
               for key in ("GPS", "GEOGRAPHIC", "MODERATION"))


def routes(approved=True):
    from .routes import public_mountains
    permitted = public_mountains().with_only_columns(Destination.id).correlate(None)
    query = db.select(Route).where(Route.merged_into.is_(None), Route.peaks.any(),
                                   ~Route.peaks.any(Destination.id.not_in(permitted)))
    if approved:
        query = query.where(Route.submission.has(Submission.published_number == 1))
    return query


def tracks():
    return db.select(Track).where(Track.route_id.in_(routes().with_only_columns(Route.id)),
                                  Track.submission.has(Submission.published_number == 1))


def gps_scope(query):
    if not enabled():
        return query.where(Submission.kind.not_in(GPS))
    visible = routes().with_only_columns(Route.id).correlate(None)
    proposals = routes(False).with_only_columns(Route.id).correlate(None)
    return query.where(or_(
        Submission.kind.not_in(GPS),
        (Submission.kind == "route") & Submission.id.in_(proposals),
        Submission.id.in_(db.select(Track.submission_id).where(Track.route_id.in_(visible))),
        Submission.id.in_(db.select(RouteFlag.id).where(RouteFlag.route_id.in_(visible))),
    ))


def gps_context(item):
    if item.kind not in GPS:
        return {}
    track = None
    route_id = item.id
    if item.kind == "track":
        track = db.first_or_404(db.select(Track).filter_by(submission_id=item.id))
        route_id = track.route_id
    if item.kind == "gps_flag":
        flag = db.get_or_404(RouteFlag, item.id)
        route_id = flag.route_id
        track = db.session.get(Track, flag.track_id) if flag.track_id else None
    return dict(gps_route=db.get_or_404(Route, route_id), gps_track=track)


def peak_routes(mountain):
    if not enabled() or not eligible(g.current_user):
        return []
    return db.session.scalars(routes().where(Route.peaks.any(Destination.id == mountain.id))
                              .order_by(Route.name)).all()


def report_links(edition):
    if not enabled():
        return []
    visible = tracks().with_only_columns(Track.id).correlate(None)
    return db.session.execute(routes().join(RouteReport, RouteReport.route_id == Route.id)
        .where(RouteReport.edition_id == edition.id,
               or_(RouteReport.track_id.is_(None), RouteReport.track_id.in_(visible)))
        .add_columns(RouteReport.track_id)).all()


def detach_gps(user_id):
    db.session.execute(db.delete(RouteSave).where(RouteSave.user_id == user_id))
    db.session.execute(db.update(Track).where(Track.owner_id == user_id).values(owner_id=None))
