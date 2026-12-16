from io import BytesIO

from flask_migrate import downgrade, upgrade
from openpyxl import Workbook
import pytest
from sqlalchemy import inspect

from app import create_app, db
from backcountry.catalogue import normalize_name
from backcountry.geography import BOUNDARY_VERSION, REGION_NAME, REGION_SLUG, DistrictBoundary, district_boundary
from backcountry.models import BackcountryRegion, Destination, DestinationAudit, DestinationName, DestinationSource, ImportBatch
from tests.conftest import login_as, set_csrf

ADMIN = "/admin/backcountry"
API = "/api/backcountry/mountains"
TOKEN = "test-csrf-token"


@pytest.fixture()
def catalog(app, make_user):
    app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"] = True
    admin = make_user(is_admin=True)
    other_admin = make_user(is_admin=True)
    member = make_user()
    db.session.add_all([BackcountryRegion(slug=REGION_SLUG, name=REGION_NAME,
                                         boundary_version=BOUNDARY_VERSION), admin, other_admin, member])
    db.session.commit()
    ids = admin.id, other_admin.id, member.id
    return ids


def create_mountain(name, slug, point, status="published", **fields):
    longitude, latitude = point
    mountain = Destination(region_slug=REGION_SLUG, name=name, slug=slug, search_name=normalize_name(name),
                            longitude=longitude, latitude=latitude, status=status, **fields)
    db.session.add(mountain)
    db.session.flush()
    return mountain


def upload(client, data, *, filename="sample.csv", source="synthetic", licence="Synthetic fixture"):
    return client.post(ADMIN + "/imports", data={
        "csrf_token": TOKEN, "source": source, "provenance": "Synthetic test catalogue",
        "licence": licence, "file": (BytesIO(data), filename),
    })


def apply_preview(client, url):
    region = db.session.get(BackcountryRegion, REGION_SLUG, populate_existing=True)
    return client.post(url, data={"csrf_token": TOKEN, "confirm_apply": "yes",
                                  "region_version": region.edit_sequence})


def excel_bytes(rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "RDMW Peaks"
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    workbook.close()
    return stream.getvalue()


def editor_data(**values):
    return {"csrf_token": TOKEN, "name": "Synthetic Vista", "latitude": "50.5", "longitude": "-127",
            "status": "published", "confirm_public": "yes", **values}


def test_feature_flag_gates_navigation_and_direct_routes(app, client):
    assert not app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"]
    assert b'href="/explore"' not in client.get("/about").data
    for path in ("/explore", "/explore/mountains/example", API, API + "/example",
                 "/api/backcountry/boundary", ADMIN):
        assert client.get(path).status_code == 404
    assert client.post(ADMIN + "/imports").status_code == 404


@pytest.mark.parametrize("path", ["/explore", API])
def test_first_request_recovers_from_closed_idle_connection(app, client, path):
    app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"] = True
    with db.engine.connect() as connection:
        driver = connection.connection.driver_connection
    # Simulate a server disconnect after the connection returns to the pool.
    driver.close()

    assert client.get(path).status_code == 200


def test_only_approved_rows_aliases_and_fields_are_public(client, catalog):
    public = create_mountain("Synthetic Ridge", "synthetic-ridge", (-127, 50.5),
                             elevation_m=1210, prominence_m=330, attribution="Fixture source")
    private = create_mountain("Sensitive Summit", "sensitive-summit", (-127.1, 50.55),
                              status="restricted", elevation_m=1500)
    create_mountain("Pending Peak", "pending-peak", (-127, 50.7), status="draft")
    create_mountain("Hidden Archive", "hidden-archive", (-126.9, 50.58), status="archived")
    db.session.add_all([
        DestinationName(destination_id=public.id, name="Accént Ridge", search_name="accent ridge",
                        public=True, source="Internal source", nation="Private example context"),
        DestinationName(destination_id=public.id, name="Private Alias", search_name="private alias",
                        source="Internal source"),
        DestinationName(destination_id=private.id, name="Hidden Name", search_name="hidden name",
                        public=True, source="Internal source"),
    ])
    db.session.commit()

    response = client.get("/explore")
    assert response.status_code == 200
    assert b"Synthetic Ridge" in response.data and b"Sensitive Summit" not in response.data
    assert response.cache_control.no_store
    records = client.get(API).json["mountains"]
    assert [row["slug"] for row in records] == ["synthetic-ridge"]
    assert set(records[0]) == {"name", "slug", "latitude", "longitude", "elevation_m",
                               "prominence_m", "isolation_km", "range_name", "url"}
    detail = client.get(API + "/synthetic-ridge")
    assert detail.json["aliases"] == ["Accént Ridge"]
    for secret in ("Private Alias", "Internal source", "Private example context"):
        assert secret.encode() not in detail.data
        assert secret.encode() not in client.get("/explore/mountains/synthetic-ridge").data
    for slug in ("sensitive-summit", "pending-peak", "hidden-archive"):
        assert client.get(API + "/" + slug).status_code == 404
        assert client.get("/explore/mountains/" + slug).status_code == 404
    assert len(client.get(API, query_string={"q": "ACCENT ridge", "min_prominence": 300}).json["mountains"]) == 1
    for args in ({"q": "private alias"}, {"q": "hidden name"}, {"q": "%"},
                 {"min_elevation": 1300}, {"bbox": "-129,51,-128,52"}):
        assert client.get(API, query_string=args).json["mountains"] == []
    assert client.get(API, query_string={"bbox": "-128,50,-126,51"}).json["mountains"] == records
    assert client.get(API, query_string={"bbox": "-128,52,-126,51"}).status_code == 400
    assert client.get(API, query_string={"min_elevation": "NaN"}).status_code == 400


def test_editor_permission_csrf_and_region_disabling(client, catalog):
    admin, _, member = catalog
    assert client.get(ADMIN).status_code == 302
    login_as(client, member)
    assert client.get(ADMIN).status_code == 403
    assert client.post(ADMIN + "/mountains/new", data=editor_data()).status_code == 403
    login_as(client, admin)
    assert client.get(ADMIN).status_code == 200
    assert client.get(ADMIN + "/mountains/new").status_code == 200
    assert client.post(ADMIN + "/mountains/new", data=editor_data(csrf_token="wrong")).status_code == 400
    result = client.post(ADMIN + "/mountains/new", data=editor_data())
    assert result.status_code == 303
    assert client.get(result.location).status_code == 200
    assert client.get(API).json["mountains"]
    region = db.session.get(BackcountryRegion, REGION_SLUG, populate_existing=True)
    assert client.post(ADMIN + "/region", data={"csrf_token": TOKEN, "name": REGION_NAME,
                                                "region_version": region.edit_sequence}).status_code == 303
    assert client.get(API).json["mountains"] == []
    assert client.get("/api/backcountry/boundary").status_code == 404
    assert client.get(ADMIN + "/boundary").mimetype == "application/geo+json"


def test_boundary_holes_near_edge_and_coordinate_validation(client, catalog):
    polygon = DistrictBoundary({"type": "Polygon", "coordinates": [
        [[-128, 50], [-126, 50], [-126, 51], [-128, 51], [-128, 50]],
        [[-127.1, 50.4], [-126.9, 50.4], [-126.9, 50.6], [-127.1, 50.6], [-127.1, 50.4]],
    ]})
    assert polygon.classify(-127.5, 50.5) == "inside"
    assert polygon.classify(-127, 50.5) == "outside"
    assert polygon.classify(-127.1, 50.5) == "review"
    assert polygon.classify(-128.0001, 50.5) == "review"
    assert district_boundary().classify(-127, 50.5) == "inside"
    assert district_boundary().classify(-123.1, 49.2) == "outside"

    login_as(client, catalog[0])
    denied = client.post(ADMIN + "/mountains/new", data=editor_data(latitude="49.2", longitude="-123.1"))
    assert denied.status_code == 400 and b"outside the district" in denied.data
    invalid = client.post(ADMIN + "/mountains/new", data=editor_data(latitude="nan"))
    assert invalid.status_code == 400 and b"out of range" in invalid.data
    assert db.session.query(Destination).count() == 0


def test_csv_preview_permissions_quarantine_and_idempotence(client, catalog):
    admin, other_admin, _ = catalog
    source = (b"source_id,name,latitude,longitude,elevation_m,aliases\n"
              b"S1,Synthetic Crest,50.5,-127,1234,Fixture Alias\n"
              b"S2,Outside Example,49.2,-123.1,551,\n"
              b"S3,Synthetic Duplicate,50.7,-127,1350,\n"
              b"S4,Synthetic Duplicate,50.55,-127.1,1350,\n")
    login_as(client, admin)
    response = upload(client, source)
    assert response.status_code == 303
    preview = response.location
    assert db.session.query(Destination).count() == 0
    with client.session_transaction() as web_session:
        web_session["user_id"] = other_admin
    assert client.get(preview).status_code == 404
    assert apply_preview(client, preview).status_code == 404
    login_as(client, admin)

    report = client.get(preview)
    assert b"outside the district" in report.data and b"Possible duplicate" in report.data
    assert apply_preview(client, preview).status_code == 303
    assert apply_preview(client, preview).status_code == 303
    row = db.session.execute(db.select(Destination)).scalar_one()
    assert row.status == "draft" and row.elevation_m == 1234
    assert client.get(API).json["mountains"] == []
    assert not db.session.execute(db.select(DestinationName)).scalar_one().public

    response = upload(client, source)
    assert b"Unchanged" in client.get(response.location).data
    assert apply_preview(client, response.location).status_code == 303
    assert db.session.query(Destination).count() == 1
    assert db.session.query(DestinationSource).count() == 1
    assert db.session.query(DestinationAudit).count() == 1


def test_xlsx_preview_blocks_formulas_missing_ids_and_missing_licence(client, catalog):
    login_as(client, catalog[0])
    xlsx = excel_bytes([
        ["Dataset metadata"], ["source_id", "Peak", "Latitude", "Longitude", "Meters"],
        ["X1", "XLSX Fixture", "50° 30.000'", "-127° 0.000'", 1200],
        ["X2", "Formula Fixture", 50.7, -127, "=1+2"],
        [None, "Legacy Fixture", 50.55, -127.1, 920],
    ])
    report_url = upload(client, xlsx, filename="fixtures.xlsx", licence="").location
    report = client.get(report_url)
    assert b"Replace formulas" in report.data and b"reviewed stable source_id" in report.data
    assert b"Record reuse permission" in report.data
    assert apply_preview(client, report_url).status_code == 400
    assert db.session.query(Destination).count() == 0
    invalid = upload(client, b"not a workbook", filename="broken.xlsx")
    assert invalid.status_code == 400
    report_url = upload(client, xlsx, filename="fixtures.xlsx").location
    assert apply_preview(client, report_url).status_code == 303
    point = db.session.execute(db.select(Destination)).scalar_one()
    assert (point.latitude, point.longitude) == (50.5, -127)


def test_import_refresh_preserves_curated_values_and_merge_moves_references(client, catalog):
    login_as(client, catalog[0])
    original = b"source_id,name,latitude,longitude,elevation_m\nS1,Fixture Original,50.5,-127,1200\n"
    updated = b"source_id,name,latitude,longitude,elevation_m\nS1,Fixture Revised,50.51,-127,1400\n"
    assert apply_preview(client, upload(client, original).location).status_code == 303
    entry = db.session.execute(db.select(Destination)).scalar_one()
    save = client.post(f"{ADMIN}/mountains/{entry.id}", data=editor_data(
        version=str(entry.version), name="Fixture Curated", elevation_m="1300", status="draft",
    ))
    assert save.status_code == 303
    assert apply_preview(client, upload(client, updated).location).status_code == 303
    source = db.session.get(DestinationSource, ("synthetic", "S1"))
    db.session.refresh(entry)
    assert (entry.name, entry.elevation_m, entry.slug) == ("Fixture Curated", 1300, "fixture-original")
    assert source.payload["elevation_m"] == 1400 and source.payload["latitude"] == 50.51

    target = create_mountain("Fixture Survivor", "fixture-survivor", (-127, 50.7))
    db.session.commit()
    assert client.post(f"{ADMIN}/mountains/{entry.id}/merge", data={
        "csrf_token": TOKEN, "version": entry.version, "target": target.slug,
    }).status_code == 303
    db.session.refresh(source)
    assert source.destination_id == target.id
    assert client.get(API + "/fixture-original").status_code == 404
    assert client.get(API + "/fixture-survivor").json["aliases"] == []
    assert len(db.session.scalars(db.select(DestinationAudit).filter_by(action="merge")).all()) == 1


def test_alias_edit_archive_restore_and_stale_write(client, catalog):
    login_as(client, catalog[0])
    entry = create_mountain("Fixture Edit", "fixture-edit", (-127, 50.5))
    db.session.commit()
    form = {"csrf_token": TOKEN, "version": entry.version, "name": "Fixture Alias",
            "source": "Approved fixture source", "confirm_public": "yes"}
    aliases_url = f"{ADMIN}/mountains/{entry.id}/names"
    assert client.post(aliases_url, data=form).status_code == 303
    assert client.post(aliases_url, data=form).status_code == 409
    db.session.refresh(entry)
    alias = db.session.execute(db.select(DestinationName)).scalar_one()
    assert client.get(API + "/fixture-edit").json["aliases"] == ["Fixture Alias"]
    assert client.post(aliases_url, data={**form, "version": entry.version, "alias_id": alias.id,
                                        "confirm_public": ""}).status_code == 303
    assert client.get(API + "/fixture-edit").json["aliases"] == []
    db.session.refresh(entry)
    status_url = f"{ADMIN}/mountains/{entry.id}/status"
    assert client.post(status_url, data={"csrf_token": TOKEN, "version": entry.version,
                                         "action": "archive"}).status_code == 303
    assert client.get(API + "/fixture-edit").status_code == 404
    db.session.refresh(entry)
    assert client.post(status_url, data={"csrf_token": TOKEN, "version": entry.version,
                                         "action": "restore"}).status_code == 303
    db.session.refresh(entry)
    assert entry.status == "draft" and client.get(API + "/fixture-edit").status_code == 404


def test_preview_rejects_a_changed_catalogue_and_preserves_the_review(client, catalog):
    login_as(client, catalog[0])
    source = b"source_id,name,latitude,longitude\nS1,New Fixture,50.7,-127\n"
    preview = upload(client, source).location
    region = db.session.get(BackcountryRegion, REGION_SLUG)
    sequence = region.edit_sequence
    assert client.post(ADMIN + "/mountains/new", data=editor_data()).status_code == 303
    stale = client.post(preview, data={"csrf_token": TOKEN, "confirm_apply": "yes",
                                       "region_version": sequence})
    assert stale.status_code == 400 and b"Reload and review the import" in stale.data
    assert db.session.query(ImportBatch).one().committed_at is None
    assert db.session.query(Destination).count() == 1
    assert apply_preview(client, preview).status_code == 303
    assert db.session.query(Destination).count() == 2


def test_geographic_migration_round_trip_preserves_existing_rows(tmp_path):
    test_app = create_app({"TESTING": True,
                           "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "phase01.sqlite").as_posix()})
    with test_app.app_context():
        upgrade(revision="c09f6a7b8c9d")
        db.session.execute(db.text("INSERT INTO \"user\" (full_name, email, username, password_hash, status, "
                                   "is_admin, created_at) VALUES ('Fixture Member', 'prior@example.test', "
                                   "'prior', 'hash', 'active', 0, '2026-01-01')"))
        db.session.commit()
        upgrade()
        assert db.session.get(BackcountryRegion, REGION_SLUG).boundary_version == BOUNDARY_VERSION
        assert inspect(db.engine).has_table("backcountry_destination_source")
        db.session.remove()
        downgrade(revision="c09f6a7b8c9d")
        assert not inspect(db.engine).has_table("backcountry_destination")
        assert db.session.execute(db.text("SELECT username FROM \"user\"")).scalar_one() == "prior"
