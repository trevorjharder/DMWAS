from datetime import datetime, timezone

from extensions import db


def utc_now():
    return datetime.now(timezone.utc)


class BackcountryRegion(db.Model):
    __tablename__ = "backcountry_region"

    slug = db.Column(db.String(24), primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    boundary_version = db.Column(db.String(80), nullable=False)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    edit_sequence = db.Column(db.Integer, nullable=False, default=0)


class Destination(db.Model):
    __tablename__ = "backcountry_destination"

    id = db.Column(db.Integer, primary_key=True)
    region_slug = db.Column(db.String(24), db.ForeignKey("backcountry_region.slug"), nullable=False)
    slug = db.Column(db.String(120), nullable=False, unique=True)
    kind = db.Column(db.String(24), nullable=False, default="mountain")
    name = db.Column(db.String(160), nullable=False)
    search_name = db.Column(db.String(320), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="draft")
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    elevation_m = db.Column(db.Float)
    prominence_m = db.Column(db.Float)
    isolation_km = db.Column(db.Float)
    range_name = db.Column(db.String(120))
    description = db.Column(db.Text)
    access_notes = db.Column(db.Text)
    restrictions = db.Column(db.Text)
    attribution = db.Column(db.String(300))
    merged_into_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), index=True)
    public_redirect = db.Column(db.Boolean, nullable=False, default=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        db.CheckConstraint("status IN ('draft','published','restricted','archived','merged')",
                           name="ck_backcountry_destination_status"),
        db.CheckConstraint("(status = 'merged') = (merged_into_id IS NOT NULL)",
                           name="ck_backcountry_destination_merge"),
        db.CheckConstraint("latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180",
                           name="ck_backcountry_destination_coordinates"),
        db.CheckConstraint("elevation_m >= 0 AND prominence_m >= 0 AND isolation_km >= 0",
                           name="ck_backcountry_destination_measurements"),
        db.Index("ix_backcountry_destination_viewport", "region_slug", "kind", "status",
                 "latitude", "longitude"),
        db.Index("ix_backcountry_destination_name", "search_name", "id"),
    )


class DestinationName(db.Model):
    __tablename__ = "backcountry_destination_name"

    id = db.Column(db.Integer, primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id", ondelete="CASCADE"),
                               nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False)
    search_name = db.Column(db.String(320), nullable=False)
    language = db.Column(db.String(80))
    nation = db.Column(db.String(120))
    source = db.Column(db.String(250), nullable=False)
    context = db.Column(db.String(500))
    public = db.Column(db.Boolean, nullable=False, default=False)

    __table_args__ = (
        db.UniqueConstraint("destination_id", "search_name", name="uq_backcountry_destination_name"),
        db.Index("ix_backcountry_destination_name_search", "search_name", "public"),
    )


class ImportBatch(db.Model):
    __tablename__ = "backcountry_import_batch"

    id = db.Column(db.String(32), primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    source = db.Column(db.String(80), nullable=False)
    provenance = db.Column(db.String(300), nullable=False)
    licence = db.Column(db.String(300))
    checksum = db.Column(db.String(64), nullable=False)
    boundary_version = db.Column(db.String(80), nullable=False)
    rows = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    committed_at = db.Column(db.DateTime(timezone=True))


class DestinationSource(db.Model):
    __tablename__ = "backcountry_destination_source"

    source = db.Column(db.String(80), primary_key=True)
    source_id = db.Column(db.String(100), primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), nullable=False, index=True)
    batch_id = db.Column(db.String(32), db.ForeignKey("backcountry_import_batch.id"), nullable=False)
    payload = db.Column(db.JSON, nullable=False)


class DestinationAudit(db.Model):
    __tablename__ = "backcountry_destination_audit"

    id = db.Column(db.Integer, primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("backcountry_destination.id"), index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(32), nullable=False)
    details = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
