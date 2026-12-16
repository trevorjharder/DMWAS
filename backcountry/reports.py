"""Trip report drafts, submitted versions and geography-aware publication."""

from datetime import date
from math import isfinite

from flask import current_app, g
from sqlalchemy import or_

from extensions import db
from .catalogue import optional_text
from .models import Destination, utc_now
from .moderation import Submission, TRIPS, eligible


TYPES = ("Day hike", "Backpacking", "Scrambling", "Mountaineering", "Snowshoeing", "Ski touring")
OUTCOMES = ("Summit reached", "Partial", "Not reached", "Reconnaissance")
VEHICLES = ("Passenger", "AWD/SUV", "High-clearance 4WD", "Specialized off-road", "No vehicle", "Unknown")
TRAILS = ("Maintained", "Unmaintained", "Intermittent or flagged", "Mostly off-trail", "None")
SEASONS = {"Winter": (12, 1, 2), "Spring": (3, 4, 5), "Summer": (6, 7, 8), "Autumn": (9, 10, 11)}
SCALES = {
    "effort": ("Physical effort", "Easy walk", "Steady", "Strenuous", "Very strenuous", "Extreme endurance"),
    "navigation": ("Navigation", "Signed path", "Clear trail", "Some route finding", "Complex terrain", "Expert navigation"),
    "technical": ("Technical difficulty", "Walking", "Hands for balance", "Scrambling", "Roped sections", "Sustained climbing"),
    "exposure": ("Exposure", "Minimal", "Occasional", "Moderate", "Serious", "Sustained high exposure"),
    "remoteness": ("Remoteness", "Roadside", "Near access", "Several hours out", "Long approach", "Remote expedition"),
}
NOTES = {
    "Road and approach": {
        "logging": "Active logging", "waterbars": "Waterbars", "washouts": "Washouts",
        "vegetation": "Vegetation", "bridges": "Bridges", "gates": "Gates", "road_snow": "Road snow",
        "deactivation": "Deactivation", "turnaround": "Turnaround", "parking": "Parking and trailhead",
        "extra": "Extra walking or cycling",
    },
    "Trail and terrain": {
        "brush": "Brush", "windthrow": "Windthrow", "crossings": "Crossings", "forest": "Steep forest",
        "rock": "Loose rock", "drop": "Exposure", "snowfields": "Snowfields", "glaciers": "Glaciers",
        "climbing": "Technical climbing", "visibility": "Visibility", "directions": "Navigation notes",
    },
    "Practical notes": {
        "water": "Water", "camping": "Camping", "weather": "Weather", "snow": "Snow", "wildlife": "Wildlife",
        "coverage": "Cell coverage", "equipment": "Equipment", "hazards": "Hazards",
        "stewardship": "Conservation and stewardship",
    },
}
TEXT = {"title": 160, "route": 160, "road": 160, "narrative": 12000, "advice": 3000,
        **{key: 500 for group in NOTES.values() for key in group}}
OPTIONS = {"trip_type": TYPES, "vehicle": VEHICLES, "trail": TRAILS}
METRICS = {"group_size": ("Group size", 1000), "distance": ("Distance (km)", 10000),
           "gain": ("Elevation gain (m)", 100000), "duration": ("Duration (hours)", 10000)}
MAX_PEAKS = 30


class Report(db.Model):
    __tablename__ = "backcountry_report"
    id = db.Column(db.String(32), primary_key=True)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    submission_id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), unique=True)
    submission = db.relationship(Submission)
    draft = db.Column(db.JSON(none_as_null=True))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}


class Edition(db.Model):
    __tablename__ = "backcountry_report_edition"
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.String(32), db.ForeignKey("backcountry_report.id"), nullable=False)
    report = db.relationship(Report)
    number = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(160), nullable=False)
    trip_type = db.Column(db.String(32), nullable=False)
    start = db.Column(db.Date, nullable=False, index=True)
    end = db.Column("end_date", db.Date)
    route = db.Column(db.String(160))
    details = db.Column(db.JSON, nullable=False)
    peaks = db.relationship("TripPeak", order_by="TripPeak.position", lazy="selectin")
    __table_args__ = (
        db.UniqueConstraint("report_id", "number", name="uq_bc_report_edition"),
        db.CheckConstraint("number > 0 AND (end_date IS NULL OR end_date >= start)", name="ck_bc_trip_dates"),
    )


class TripPeak(db.Model):
    __tablename__ = "backcountry_report_peak"
    edition_id = db.Column(db.Integer, db.ForeignKey("backcountry_report_edition.id"), primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), primary_key=True, index=True)
    destination = db.relationship(Destination, lazy="joined")
    position = db.Column(db.Integer, nullable=False)
    outcome = db.Column(db.String(32), nullable=False)
    day = db.Column(db.Date)
    __table_args__ = (
        db.CheckConstraint("outcome IN ('Summit reached','Partial','Not reached','Reconnaissance')",
                           name="ck_bc_peak_outcome"),
    )


class Part(db.Model):
    """An independently reviewed photo, discussion post or concern on an exact edition."""
    __tablename__ = "backcountry_report_part"
    submission_id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), primary_key=True)
    submission = db.relationship(Submission)
    edition_id = db.Column(db.Integer, db.ForeignKey("backcountry_report_edition.id"), nullable=False, index=True)
    edition = db.relationship(Edition)
    parent_id = db.Column(db.Integer, db.ForeignKey("backcountry_report_part.submission_id"))
    object_key = db.Column(db.String(64), unique=True)
    size = db.Column(db.Integer)
    credit = db.Column(db.String(120))
    __table_args__ = (
        db.CheckConstraint("(object_key IS NULL) = (size IS NULL)", name="ck_bc_photo_size"),
    )


class Reaction(db.Model):
    __tablename__ = "backcountry_report_reaction"
    report_id = db.Column(db.String(32), db.ForeignKey("backcountry_report.id"), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True, index=True)
    kind = db.Column(db.String(12), primary_key=True)
    __table_args__ = (db.CheckConstraint("kind IN ('helpful','bookmark')", name="ck_bc_reaction"),)


def enabled():
    return all(current_app.config["BACKCOUNTRY_" + key + "_ENABLED"]
               for key in ("GEOGRAPHIC", "MODERATION", "REPORTS"))


def visible_editions():
    from .routes import public_mountains

    permitted = public_mountains().with_only_columns(Destination.id).correlate(None)
    return db.select(Edition).where(
        Edition.peaks.any(), ~Edition.peaks.any(TripPeak.destination_id.not_in(permitted))
    )


def published():
    return (visible_editions().join(Report, Report.id == Edition.report_id)
            .join(Submission, Submission.id == Report.submission_id)
            .where(Submission.published_number == Edition.number))


def on_mountain(query, identifier):
    return query.where(Edition.peaks.any(TripPeak.destination_id == identifier))


def available_submissions(query):
    """Never expose earlier reviewer notes or photos from a now-withheld itinerary."""
    if not enabled():
        return query.where(Submission.kind.not_in(TRIPS))
    visible = visible_editions().with_only_columns(Edition.id).correlate(None)
    hidden = db.select(Edition.report_id).where(Edition.id.not_in(visible))
    trips = db.select(Report.submission_id).where(Report.id.not_in(hidden))
    parts = db.select(Part.submission_id).where(Part.edition_id.in_(visible))
    return query.where(or_(Submission.kind.not_in(TRIPS),
                           (Submission.kind == "trip") & Submission.id.in_(trips),
                           Submission.id.in_(parts)))


def detach_reports(user_id):
    db.session.execute(db.delete(Reaction).where(Reaction.user_id == user_id))
    db.session.execute(db.delete(Report).where(Report.author_id == user_id, Report.submission_id.is_(None)))
    db.session.execute(db.update(Report).where(Report.author_id == user_id).values(author_id=None, draft=None))


def parse_day(value):
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Enter a valid date.") from None
    if day > date.today() or day.isoformat() != value:
        raise ValueError("Use an actual trip date no later than today.")
    return day


def form_data(form, submit):
    from .routes import public_mountains

    data = {key: optional_text(form, key, limit) or "" for key, limit in TEXT.items()}
    for key, choices in OPTIONS.items():
        value = form.get(key, "")
        if value and value not in choices:
            raise ValueError("Choose a listed trip, vehicle or trail type.")
        data[key] = value
    for key in SCALES:
        value = form.get(key, "")
        if value and value not in ("1", "2", "3", "4", "5"):
            raise ValueError("Each difficulty assessment must be from 1 to 5.")
        data[key] = int(value) if value else None
    for key, (label, maximum) in METRICS.items():
        raw = optional_text(form, key, 16)
        data[key] = raw or ""
        if raw and submit:
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"Check {label.lower()}.") from None
            if not isfinite(value) or not 0 <= value <= maximum or (
                key == "group_size" and (not value.is_integer() or value < 1)
            ):
                raise ValueError(f"Check {label.lower()}.")
    for key in ("start", "end", "observed"):
        data[key] = optional_text(form, key, 10) or ""
    if submit:
        start, end = parse_day(data["start"]), parse_day(data["end"])
        if not data["title"] or not data["trip_type"] or not start:
            raise ValueError("Enter a title, start date and trip type.")
        if end and end < start:
            raise ValueError("End date must be on or after the start.")
        parse_day(data["observed"])
    rows = [form.getlist(key) for key in ("mountain", "outcome", "day")]
    if len({len(row) for row in rows}) != 1 or len(rows[0]) > MAX_PEAKS:
        raise ValueError("Check the peak rows. A report can include up to 30 peaks.")
    peaks = []
    seen = set()
    for identifier, outcome, day in zip(*rows):
        if not any((identifier, outcome, day)):
            continue
        if identifier and (not identifier.isascii() or not identifier.isdigit() or len(identifier) > 9):
            raise ValueError("Choose a valid mountain.")
        key = int(identifier) if identifier else None
        if outcome and outcome not in OUTCOMES or len(day) > 10:
            raise ValueError("Check each peak outcome and date.")
        if submit:
            if not key or not outcome or key in seen:
                raise ValueError("Choose distinct peaks and an outcome for each.")
            actual = parse_day(day)
            if actual and (actual < start or (end and actual > end)):
                raise ValueError("Peak dates must fall within the trip.")
        if key is not None:
            seen.add(key)
        peaks.append(dict(mountain=key, outcome=outcome, day=day))
    if seen and set(db.session.scalars(public_mountains().where(Destination.id.in_(seen))
                                       .with_only_columns(Destination.id))) != seen:
        raise ValueError("One of the selected peaks is unavailable.")
    if submit and not peaks:
        raise ValueError("Choose at least one peak and its outcome.")
    return data, peaks


def current_edition(item):
    from flask import abort

    if item.kind == "trip":
        entry = db.session.scalar(db.select(Edition).join(Report).where(
            Report.submission_id == item.id, Edition.number == item.number))
    else:
        entry = db.get_or_404(Part, item.id).edition
    if not entry:
        abort(404)
    return entry


def review_context(item):
    if item.kind not in TRIPS:
        return {}
    edition = current_edition(item)
    part = db.session.get(Part, item.id) if item.kind != "trip" else None
    return dict(edition=edition, part=part, scales=SCALES, metrics=METRICS, notes=NOTES)


def profile_context(mountain):
    if not enabled():
        return {}
    query = on_mountain(published(), mountain.id)
    count = db.session.scalar(query.with_only_columns(db.func.count(Edition.id)))
    entries = []
    if count and eligible(g.current_user):
        entries = db.session.scalars(query.order_by(Edition.start.desc(), Edition.id.desc()).limit(5)).all()
    return dict(report_count=count, trip_entries=entries)
