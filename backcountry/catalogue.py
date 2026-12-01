from math import isfinite
import re
import unicodedata

from sqlalchemy import update

from extensions import db
from .geography import (
    BOUNDARY_VERSION, MATCH_DISTANCE_M, REGION_SLUG, distance_metres, district_boundary,
    parse_coordinate,
)
from .models import BackcountryRegion, Destination, DestinationAudit, DestinationName

TEXT_FIELDS = {"name": 160, "range_name": 120, "description": 4000,
               "access_notes": 2000, "restrictions": 2000, "attribution": 300}
MEASUREMENT_FIELDS = {"elevation_m": 9000, "prominence_m": 9000, "isolation_km": 20000}


def normalize_name(text):
    clean = unicodedata.normalize("NFKD", text).casefold()
    clean = "".join(char for char in clean if not unicodedata.combining(char))
    clean = re.sub(r"^mt\.?\s+", "mount ", clean.strip())
    return " ".join(clean.rstrip("*").split())


def optional_text(data, field, limit, label=None):
    value = str(data.get(field) if data.get(field) is not None else "").strip()
    if len(value) > limit or "\0" in value:
        raise ValueError(f"{label or field.replace('_', ' ').capitalize()} must fit within {limit} characters.")
    return value or None


def measurement(data, field, limit):
    value = data.get(field)
    if value is None or not str(value).strip():
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = float("nan")
    if not isfinite(value) or not 0 <= value <= limit:
        raise ValueError(f"{field.replace('_', ' ').capitalize()} must be between 0 and {limit}.")
    return value


def destination_fields(data):
    fields = {field: optional_text(data, field, limit) for field, limit in TEXT_FIELDS.items()}
    if not fields["name"] or not normalize_name(fields["name"]) or len(normalize_name(fields["name"])) > 320:
        raise ValueError("A valid mountain name is required.")
    fields.update({field: measurement(data, field, limit) for field, limit in MEASUREMENT_FIELDS.items()})
    fields["latitude"] = parse_coordinate(data.get("latitude"), 90)
    fields["longitude"] = parse_coordinate(data.get("longitude"), 180)
    return fields


def boundary_error(fields):
    classification = district_boundary().classify(fields["longitude"], fields["latitude"])
    return {
        "outside": "The point is outside the district.",
        "review": "The point is within 25 metres of the district boundary and needs review.",
    }.get(classification)


def allocate_slug(name):
    base = re.sub(r"[^a-z0-9]+", "-", normalize_name(name)).strip("-")[:100].rstrip("-") or "peak"
    slug = base
    suffix = 2
    while db.session.execute(db.select(Destination.id).filter_by(slug=slug)).scalar_one_or_none() is not None:
        slug = f"{base}-{suffix}"
        suffix += 1
    return slug


def lock_region():
    # Serialize catalogue writes on both PostgreSQL and SQLite.
    db.session.execute(update(BackcountryRegion).where(BackcountryRegion.slug == REGION_SLUG).values(
        edit_sequence=BackcountryRegion.edit_sequence + 1,
    ))
    region = db.session.get(BackcountryRegion, REGION_SLUG, populate_existing=True)
    if region is None or region.boundary_version != BOUNDARY_VERSION:
        raise ValueError("The district boundary version is out of sync with the database.")
    return region


def active_destinations():
    return db.select(Destination).where(Destination.region_slug == REGION_SLUG,
                                        Destination.kind == "mountain",
                                        Destination.status != "merged")


def find_conflicts(name_keys, fields, *, excluding_id=None):
    latitude, longitude = fields["latitude"], fields["longitude"]
    query = active_destinations().where(Destination.id != excluding_id)
    collisions = db.session.scalars(query.where(
        db.or_(
            Destination.search_name.in_(name_keys),
            db.exists().where(DestinationName.destination_id == Destination.id,
                              DestinationName.search_name.in_(name_keys)),
        )
    )).all()
    if collisions:
        return "A catalogue entry uses the same name or alias. Review the existing record."
    nearby = db.session.scalars(query.where(
        Destination.latitude.between(latitude - 0.001, latitude + 0.001),
        Destination.longitude.between(longitude - 0.002, longitude + 0.002),
    ))
    if any(distance_metres((longitude, latitude), (m.longitude, m.latitude)) <= MATCH_DISTANCE_M for m in nearby):
        return "A nearby catalogue entry needs duplicate review."
    return None


def audit_change(actor_id, destination_id, action, details):
    db.session.add(DestinationAudit(actor_id=actor_id, destination_id=destination_id,
                                    action=action, details=details))
