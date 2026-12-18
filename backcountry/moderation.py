"""Scoped Backcountry permissions, moderation history and geographic disclosure."""

from flask import current_app, g
from sqlalchemy import or_

from extensions import db
from permissions import Capability, has_capability
from .models import Destination, utc_now


ROLES = {"geographic_editor": "Geographic editor", "moderator": "Moderator",
         "stewardship": "Stewardship coordinator"}
FIELDS = {"description": "Overview", "access_notes": "Access notes"}
FLAGS = {"flag": "Report a concern", "removal": "Request removal"}
TRIPS = {"trip": "Trip report", "photo": "Trip photograph", "comment": "Discussion", "trip_flag": "Report concern"}
GPS = {"route": "Route", "track": "GPS track", "gps_flag": "Route concern"}
KINDS = {**FIELDS, **FLAGS, **TRIPS, **GPS}
LEVELS = {"public": "Public", "members": "Active members", "restricted": "Restricted",
          "confidential": "Confidential"}
STATES = {"draft": "Draft", "pending": "Pending", "under_review": "Under review",
          "changes_requested": "Changes requested", "approved": "Approved", "rejected": "Rejected",
          "withdrawn": "Withdrawn", "suspended": "Suspended", "archived": "Archived"}
OPEN = ("pending", "under_review", "changes_requested")


class Grant(db.Model):
    __tablename__ = "backcountry_grant"
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    role = db.Column(db.String(24), primary_key=True)
    __table_args__ = (
        db.CheckConstraint("role IN ('geographic_editor','moderator','stewardship')", name="ck_bc_grant_role"),
    )


class Restriction(db.Model):
    __tablename__ = "backcountry_restriction"
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), primary_key=True)
    audience = db.Column(db.String(16), nullable=False, default="public")
    suppressed = db.Column(db.Boolean, nullable=False, default=False)
    __table_args__ = (
        db.CheckConstraint("audience IN ('public','members','restricted','confidential')",
                           name="ck_bc_restriction_audience"),
    )


class Submission(db.Model):
    __tablename__ = "backcountry_submission"
    id = db.Column(db.Integer, primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    kind = db.Column(db.String(24), nullable=False)
    state = db.Column(db.String(24), nullable=False)
    number = db.Column(db.Integer, nullable=False)
    published_number = db.Column(db.Integer)
    unread = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    destination = db.relationship(Destination)
    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        db.CheckConstraint("kind IN ('description','access_notes','flag','removal','trip','photo','comment','trip_flag',"
                           "'route','track','gps_flag')",
                           name="ck_bc_kind"),
        db.CheckConstraint("state IN ('draft','pending','under_review','changes_requested','approved',"
                           "'rejected','withdrawn','suspended','archived')", name="ck_bc_state"),
        db.CheckConstraint("number > 0 AND (published_number IS NULL OR "
                           "(kind IN ('description','access_notes','trip','photo','comment','route','track') "
                           "AND published_number BETWEEN 1 AND number))",
                           name="ck_bc_published_number"),
        db.Index("ix_bc_review_queue", "kind", "state", "updated_at"),
        db.Index("uq_bc_published_field", "destination_id", "kind", unique=True,
                 sqlite_where=db.text("published_number IS NOT NULL AND kind IN ('description','access_notes')"),
                 postgresql_where=db.text("published_number IS NOT NULL AND kind IN ('description','access_notes')")),
    )


class Revision(db.Model):
    __tablename__ = "backcountry_revision"
    submission_id = db.Column(db.Integer, db.ForeignKey("backcountry_submission.id"), primary_key=True)
    number = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)
    submitted = db.Column(db.Boolean, nullable=False)
    source = db.Column(db.String(300))
    destination_version = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class ReviewEvent(db.Model):
    __tablename__ = "backcountry_review_event"
    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, index=True)
    number = db.Column(db.Integer)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))
    action = db.Column(db.String(32), nullable=False)
    # Feedback is the only reviewer text shown to a contributor.
    feedback = db.Column(db.Text)
    internal = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    __table_args__ = (
        db.ForeignKeyConstraint(["submission_id", "number"],
                                ["backcountry_revision.submission_id", "backcountry_revision.number"]),
        db.CheckConstraint("(submission_id IS NULL) = (number IS NULL)", name="ck_bc_event_revision"),
    )


def eligible(user):
    return has_capability(user, Capability.BACKCOUNTRY_CONTRIBUTE)


def administrator(user):
    return eligible(user) and has_capability(user, Capability.ADMIN_REVIEW)


def roles_for(user):
    if not eligible(user):
        return set()
    if administrator(user):
        return set(ROLES)
    return set(db.session.scalars(db.select(Grant.role).filter_by(user_id=user.id)))


def review_kinds(roles):
    kinds = set()
    if "geographic_editor" in roles:
        kinds.update(FIELDS)
        if current_app.config["BACKCOUNTRY_GPS_ENABLED"]:
            kinds.update(GPS)
    if "moderator" in roles or "geographic_editor" in roles:
        kinds.update(FLAGS)
    if "moderator" in roles and current_app.config["BACKCOUNTRY_REPORTS_ENABLED"]:
        kinds.update(TRIPS)
    return kinds


def navigation(user):
    if not (current_app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"]
            and current_app.config["BACKCOUNTRY_MODERATION_ENABLED"] and eligible(user)):
        return {}
    roles = roles_for(user)
    unread = db.session.scalar(db.select(db.exists().where(Submission.author_id == user.id,
                                                           Submission.unread.is_(True))))
    return {"contributor": True, "unread": unread, "reviewer": bool(review_kinds(roles)),
            "geography": "geographic_editor" in roles, "admin": administrator(user)}


def visible_destination():
    # Disclosure survives disabling the moderation UI. Apply before search, counts and paging.
    permitted = ["public"]
    if has_capability(g.get("current_user"), Capability.ACCOUNT_ACCESS):
        permitted.append("members")
    return ~db.exists().where(Restriction.destination_id == Destination.id,
                              or_(Restriction.suppressed.is_(True), Restriction.audience.not_in(permitted)))


def record(action, *, item=None, destination_id=None, feedback=None, internal=None):
    if item and feedback:
        item.unread = True
    db.session.add(ReviewEvent(
        actor_id=g.current_user.id, action=action, feedback=feedback, internal=internal,
        destination_id=item.destination_id if item else destination_id,
        submission_id=item.id if item else None, number=item.number if item else None,
    ))


def detach_publication(destination, kind):
    """A replacement or a direct catalogue edit ends the previous author's control."""
    prior = db.session.scalar(db.select(Submission).where(
        Submission.destination_id == destination.id, Submission.kind == kind,
        Submission.published_number.is_not(None)))
    if prior:
        previous = prior.published_number
        prior.published_number = None
        if prior.state == "approved":
            prior.state = "archived"
        record("superseded", item=prior, internal=f"Replaced revision {previous}.")
        db.session.flush()


def detach_member(user_id):
    # Explicit for SQLite installations where FK actions may be disabled.
    db.session.execute(db.delete(Grant).where(Grant.user_id == user_id))
    db.session.execute(db.update(ReviewEvent).where(ReviewEvent.actor_id == user_id).values(actor_id=None))
    rows = db.session.scalars(db.select(Submission).where(
        or_(Submission.author_id == user_id, Submission.assignee_id == user_id))
        .order_by(Submission.id).with_for_update()).all()
    for item in rows:
        if item.author_id == user_id:
            item.author_id = None
            if item.state in (*OPEN, "draft") and item.kind not in (*FLAGS, "trip_flag", "gps_flag"):
                item.state = "approved" if item.published_number else "withdrawn"
                item.assignee_id = None
            record("author_detached", item=item)
        if item.assignee_id == user_id:
            item.assignee_id = None
            if item.state == "under_review":
                item.state = "pending"
            record("unassigned", item=item)
