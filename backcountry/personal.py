"""Peak log records and first-party projections for personal recreation."""

from datetime import date
import re
from uuid import uuid4

from flask import current_app
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from extensions import db
from permissions import Capability, has_capability
from .catalogue import optional_text
from .models import Destination, utc_now

VISIBILITIES = {"private": "Only me", "link": "Share this ascent by link",
                "history": "Include in my shared history"}
STATUSES = {"unbagged": "Unbagged", "wishlist": "On wishlist", "bagged": "Bagged"}
TOKEN_RE = re.compile(r"[0-9a-f]{32}")


def new_token():
    return uuid4().hex


class Ascent(db.Model):
    __tablename__ = "backcountry_ascent"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"),
                               nullable=False, index=True)
    create_key = db.Column(db.String(32), nullable=False)
    date_precision = db.Column(db.String(8), nullable=False)
    date_year = db.Column(db.Integer)
    date_month = db.Column(db.Integer)
    date_day = db.Column(db.Integer)
    notes = db.Column(db.Text)
    visibility = db.Column(db.String(12), nullable=False, default="private")
    share_token = db.Column(db.String(32), unique=True)
    report_later = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    version = db.Column(db.Integer, nullable=False, default=1)

    owner = db.relationship("User")

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        db.UniqueConstraint("user_id", "create_key", name="uq_backcountry_ascent_request"),
        db.CheckConstraint(
            "(date_precision = 'unknown' AND date_year IS NULL AND date_month IS NULL AND date_day IS NULL)"
            " OR (date_precision = 'year' AND date_year IS NOT NULL AND date_month IS NULL AND date_day IS NULL)"
            " OR (date_precision = 'month' AND date_year IS NOT NULL AND date_month IS NOT NULL AND date_day IS NULL)"
            " OR (date_precision = 'exact' AND date_year IS NOT NULL AND date_month IS NOT NULL AND date_day IS NOT NULL)",
            name="ck_backcountry_ascent_date_precision",
        ),
        db.CheckConstraint(
            "date_year BETWEEN 1 AND 9999 AND date_month BETWEEN 1 AND 12 AND date_day BETWEEN 1 AND 31",
            name="ck_backcountry_ascent_date_components",
        ),
        db.CheckConstraint("visibility IN ('private','link','history')",
                           name="ck_backcountry_ascent_visibility"),
        db.CheckConstraint("(visibility = 'link') = (share_token IS NOT NULL)",
                           name="ck_backcountry_ascent_link"),
        db.Index("ix_backcountry_ascent_owner_destination", "user_id", "destination_id"),
        db.Index("ix_backcountry_ascent_owner_date", "user_id", "date_year", "date_month", "date_day", "id"),
    )


class WishlistPeak(db.Model):
    __tablename__ = "backcountry_wishlist_peak"

    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"),
                               primary_key=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class AscentHistoryShare(db.Model):
    __tablename__ = "backcountry_ascent_history_share"

    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True)
    token = db.Column(db.String(32), nullable=False, unique=True, default=new_token)

    owner = db.relationship("User")


def personal_enabled():
    return current_app.config["BACKCOUNTRY_PERSONAL_ENABLED"]


def can_log(user):
    return personal_enabled() and has_capability(user, Capability.BACKCOUNTRY_PERSONAL)


def date_parts(form, today=None, *, current_ascent=None):
    today = today or date.today()
    if "ascent_date" in form:
        value = form["ascent_date"].strip()
        if not value and current_ascent and current_ascent.date_precision in {"year", "month"}:
            return {"date_precision": current_ascent.date_precision, "date_year": current_ascent.date_year,
                    "date_month": current_ascent.date_month, "date_day": None}
        if value and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Enter a valid ascent date.")
        precision = "exact" if value else "unknown"
        parts = value.split("-") if value else []
    else:
        # An already-open copy of the old form can still be submitted.
        precision = form.get("date_precision")
        field_counts = {"unknown": 0, "year": 1, "month": 2, "exact": 3}
        if precision not in field_counts:
            raise ValueError("Enter a valid ascent date.")
        fields = ["year", "month", "day"][:field_counts[precision]]
        parts = [form.get("date_" + field, "").strip() for field in fields]
        if not all(re.fullmatch(r"[0-9]{1,4}", part) for part in parts):
            raise ValueError("Complete the date fields for the precision you selected.")

    year, month, day = None, None, None
    if parts:
        numbers = [int(value) for value in parts]
        padded = numbers + [1] * (3 - len(numbers))
        try:
            earliest = date(*padded)
        except ValueError:
            raise ValueError("Enter a valid ascent date.") from None
        if earliest > today:
            raise ValueError("The ascent date cannot be in the future.")
        year, month, day = (numbers + [None] * (3 - len(numbers)))

    return {"date_precision": precision, "date_year": year, "date_month": month, "date_day": day}


def ascent_fields(form, *, can_share, current_ascent=None):
    visibility = form.get("visibility", "private")
    if visibility not in VISIBILITIES:
        raise ValueError("Choose a valid sharing option.")
    if visibility != "private" and not can_share:
        raise ValueError("Sharing requires an eligible adult member and a published mountain.")
    current_token = current_ascent.share_token if current_ascent else None
    fields = {
        **date_parts(form, current_ascent=current_ascent), "notes": optional_text(form, "notes", 2000),
        "visibility": visibility, "share_token": (current_token or new_token()) if visibility == "link" else None,
    }
    if "ascent_date" not in form:
        fields["report_later"] = form.get("report_later") == "yes"
    return fields


def date_label(ascent):
    if ascent.date_precision == "exact":
        return date(ascent.date_year, ascent.date_month, ascent.date_day).strftime("%B %d, %Y")
    if ascent.date_precision == "month":
        return date(ascent.date_year, ascent.date_month, 1).strftime("%B %Y") + " (approximate)"
    if ascent.date_precision == "year":
        return f"{ascent.date_year} (approximate)"
    return "Date unknown"


def activity_filter(query, owner_id, status):
    if not status:
        return query
    bagged = db.exists().where(Ascent.user_id == owner_id, Ascent.destination_id == Destination.id)
    wish = db.exists().where(WishlistPeak.user_id == owner_id, WishlistPeak.destination_id == Destination.id)
    filters = {"bagged": bagged, "wishlist": wish, "unbagged": ~bagged & ~wish}
    if status not in filters:
        raise ValueError("Choose a valid personal status.")
    return query.where(filters[status])


def personal_states(owner_id, mount_ids):
    if not mount_ids:
        return {}
    counts = dict(db.session.execute(db.select(Ascent.destination_id, db.func.count()).where(
        Ascent.user_id == owner_id, Ascent.destination_id.in_(mount_ids),
    ).group_by(Ascent.destination_id)).all())
    wishes = set(db.session.scalars(db.select(WishlistPeak.destination_id).where(
        WishlistPeak.user_id == owner_id, WishlistPeak.destination_id.in_(mount_ids),
    )))
    states = {}
    for identifier in mount_ids:
        ascents = counts.get(identifier, 0)
        wished = identifier in wishes
        status = "bagged" if ascents else "wishlist" if wished else "unbagged"
        states[identifier] = {"status": status, "label": STATUSES[status], "wished": wished, "ascents": ascents}
    return states


def lock_destinations(*destination_ids):
    # Serialize catalogue merges and new personal references on SQLite and PostgreSQL.
    db.session.execute(update(Destination).where(Destination.id.in_(destination_ids)).values(
        version=Destination.version,
    ).execution_options(synchronize_session=False))


def insert_once(model, keys, values):
    insert = pg_insert if db.engine.dialect.name == "postgresql" else sqlite_insert
    return db.session.execute(insert(model).values(**values).on_conflict_do_nothing(index_elements=keys))


def merge_personal_records(origin_id, target_id):
    db.session.execute(update(Ascent).where(Ascent.destination_id == origin_id).values(
        destination_id=target_id, version=Ascent.version + 1,
    ).execution_options(synchronize_session=False))
    origins = db.session.scalars(db.select(WishlistPeak).filter_by(destination_id=origin_id)).all()
    for origin in origins:
        target = db.session.get(WishlistPeak, (origin.user_id, target_id))
        if target is None:
            db.session.add(WishlistPeak(user_id=origin.user_id, destination_id=target_id,
                                       created_at=origin.created_at))
        elif origin.created_at < target.created_at:
            target.created_at = origin.created_at
        db.session.delete(origin)


def delete_personal_records(user_id):
    # Keep permanent account deletion consistent on SQLite configurations without FK enforcement.
    for model in (Ascent, WishlistPeak, AscentHistoryShare):
        db.session.execute(db.delete(model).where(model.user_id == user_id))
