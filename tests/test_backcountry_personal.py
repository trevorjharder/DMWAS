from datetime import date, timedelta
import re

from flask_migrate import downgrade, upgrade
import pytest
from sqlalchemy import inspect

from app import MembershipTerm, User, create_app, db
from backcountry.geography import BOUNDARY_VERSION, REGION_NAME, REGION_SLUG
from backcountry.models import BackcountryRegion, Destination
from backcountry.personal import Ascent, AscentHistoryShare, WishlistPeak, new_token
from tests.conftest import login_as, set_csrf

LOG = "/member/backcountry"
EXPORT = LOG + "/export"
MAP = "/api/backcountry/personal/mountains"
PUBLIC_MAP = "/api/backcountry/mountains"
TOKEN = "test-csrf-token"


def mountain(slug, name, lat, lon, status="published"):
    result = Destination(region_slug=REGION_SLUG, slug=slug, name=name, search_name=name.casefold(),
                         latitude=lat, longitude=lon, status=status, elevation_m=1234)
    db.session.add(result)
    db.session.flush()
    return result


@pytest.fixture()
def peaks(app, make_user):
    app.config.update(BACKCOUNTRY_GEOGRAPHIC_ENABLED=True, BACKCOUNTRY_PERSONAL_ENABLED=True)
    db.session.add(BackcountryRegion(slug=REGION_SLUG, name=REGION_NAME, boundary_version=BOUNDARY_VERSION))
    owner = make_user()
    peer_admin = make_user(is_admin=True)
    youth = make_user(birth_date=date(2014, 3, 1), membership_type="youth")
    db.session.add_all([owner, peer_admin, youth])
    first = mountain("fixture-cedar", "Fixture Cedar", 50.5, -127)
    second = mountain("fixture-alpine", "Fixture Alpine", 50.7, -127)
    private = mountain("sensitive-summit", "Sensitive Summit", 50.55, -127.1, status="restricted")
    db.session.commit()
    return owner, peer_admin, youth, first, second, private


def bag(client, slug, **options):
    fields = {"csrf_token": TOKEN, "create_key": new_token(), **options}
    if "date_precision" not in fields:
        fields.setdefault("ascent_date", "")
    return client.post(f"{LOG}/mountains/{slug}/bag", data=fields)


def html_count(response, identifier):
    match = re.search(rb'id="' + identifier.encode() + rb'">(\d+)</dd>', response.data)
    assert match, response.status_code
    return int(match[1])


def save_wish(client, slug):
    return client.post(f"{LOG}/wishlist/{slug}", data={"csrf_token": TOKEN})


def stored_ascent(owner, destination, **fields):
    result = Ascent(user_id=owner.id, destination_id=destination.id,
                    date_precision="unknown", create_key=new_token(), **fields)
    db.session.add(result)
    db.session.flush()
    return result


def test_disabled_feature_closes_routes_and_leaves_geography_available(app, client, peaks):
    app.config["BACKCOUNTRY_PERSONAL_ENABLED"] = False
    login_as(client, peaks[0].id)
    assert client.get(LOG).status_code == 404
    assert client.get(EXPORT).status_code == 404
    assert client.get(MAP).status_code == 404
    assert bag(client, "fixture-cedar").status_code == 404
    assert b"My Backcountry" not in client.get("/explore").data
    assert client.get(PUBLIC_MAP).status_code == 200


def test_ascent_dates_multiple_ascents_and_idempotent_retry(client, peaks):
    owner, _, _, first, _, _ = peaks
    login_as(client, owner.id)
    form = client.get(f"{LOG}/mountains/{first.slug}/bag")
    assert form.status_code == 200 and b'name="create_key"' in form.data
    assert b'name="ascent_date" type="date"' in form.data
    assert b'<label>Notes <textarea' in form.data
    assert all(text not in form.data for text in (b'How precisely', b'Enter the date parts', b'Private notes',
                                                  b'name="report_later"', b'name="date_precision"'))
    key = new_token()
    for _ in range(2):
        result = bag(client, first.slug, create_key=key, notes="My first summit", ascent_date="2020-02-29")
        assert result.status_code == 303
    assert bag(client, first.slug, date_precision="month", date_year="2021", date_month="7",
               date_day="22", report_later="yes").status_code == 303
    assert bag(client, first.slug, date_precision="year", date_year="2019").status_code == 303
    assert bag(client, first.slug, date_year="1999", date_month="3").status_code == 303
    assert bag(client, first.slug, ascent_date="2020-02-30").status_code == 400
    assert bag(client, first.slug, ascent_date="9999-01-01").status_code == 400
    rows = db.session.scalars(db.select(Ascent).where(Ascent.user_id == owner.id).order_by(Ascent.id)).all()
    assert [(r.date_precision, r.date_year, r.date_month, r.date_day) for r in rows] == [
        ("exact", 2020, 2, 29), ("month", 2021, 7, None),
        ("year", 2019, None, None), ("unknown", None, None, None),
    ]
    dashboard = client.get(LOG)
    assert html_count(dashboard, "unique-peaks") == 1
    assert html_count(dashboard, "total-ascents") == 4
    assert all(text in dashboard.data for text in (b"Annual activity", b"Date unknown", b"July 2021",
                                                  b"First summit", b"Trip report reminder"))


def test_edit_ascent_calendar_preserves_existing_approximate_date_and_reminder(client, peaks):
    owner, _, _, first, _, _ = peaks
    login_as(client, owner.id)
    assert bag(client, first.slug, date_precision="month", date_year="2021", date_month="7",
               report_later="yes").status_code == 303
    ascent = db.session.scalar(db.select(Ascent).where(Ascent.user_id == owner.id))
    url = f"{LOG}/ascents/{ascent.id}"
    assert b"Saved date July 2021 (approximate)" in client.get(url).data
    form = {"csrf_token": TOKEN, "notes": "Updated notes"}
    assert client.post(url, data={**form, "version": ascent.version, "ascent_date": ""}).status_code == 303
    db.session.refresh(ascent)
    assert (ascent.date_precision, ascent.date_year, ascent.date_month, ascent.date_day) == ("month", 2021, 7, None)
    assert ascent.notes == "Updated notes" and ascent.report_later

    assert client.post(url, data={**form, "version": ascent.version, "ascent_date": "2021-07-15"}).status_code == 303
    db.session.refresh(ascent)
    assert (ascent.date_precision, ascent.date_year, ascent.date_month, ascent.date_day) == ("exact", 2021, 7, 15)
    assert b'value="2021-07-15"' in client.get(url).data

    assert client.post(url, data={**form, "version": ascent.version, "ascent_date": ""}).status_code == 303
    db.session.refresh(ascent)
    assert (ascent.date_precision, ascent.date_year, ascent.date_month, ascent.date_day) == ("unknown", None, None, None)


def test_bag_ascent_dialog_saves_in_place_and_preserves_validation_errors(client, peaks):
    owner, _, _, first, _, private = peaks
    bag_url = f"{LOG}/mountains/{first.slug}/bag"
    assert b'id="ascent-dialog"' not in client.get("/explore").data
    assert client.get(bag_url + "?dialog=1").status_code == 302
    login_as(client, owner.id)
    assert b'id="ascent-dialog"' in client.get("/explore").data
    assert client.get(f"{LOG}/mountains/{private.slug}/bag?dialog=1").status_code == 404

    map_url = bag_url + "?from=map&dialog=1"
    fragment = client.get(map_url)
    assert fragment.status_code == 200 and b"<div data-ascent-form-content>" in fragment.data
    assert b"<html" not in fragment.data and first.name.encode() in fragment.data
    assert b"dialog=1&amp;from=map" in fragment.data
    create_key = re.search(rb'name="create_key" value="([0-9a-f]+)"', fragment.data)[1].decode()
    fields = {"csrf_token": TOKEN, "create_key": create_key, "ascent_date": "2020-02-29", "notes": "My summit"}
    invalid = client.post(map_url, data={**fields, "ascent_date": "2020-02-30"})
    assert invalid.status_code == 400 and b"Enter a valid ascent date." in invalid.data
    assert b"My summit" in invalid.data and create_key.encode() in invalid.data
    assert client.post(map_url, data={**fields, "csrf_token": ""}).status_code == 400
    for _ in range(2):
        saved = client.post(map_url, data=fields)
        assert saved.status_code == 201 and saved.location is None
    assert html_count(client.get(LOG), "total-ascents") == 1
    state = next(row["personal"] for row in client.get(MAP).json["mountains"] if row["slug"] == first.slug)
    assert state["status"] == "bagged" and state["ascents"] == 1

    detail = client.post(bag_url + "?dialog=1", data={**fields, "create_key": new_token()})
    assert detail.status_code == 201 and detail.location is None
    assert b'id="mountain-activity"' in detail.data
    assert b"2 ascents in your log" in detail.data and b"Record another ascent" in detail.data


def test_map_save_offers_report_for_the_saved_ascent_only(app, client, peaks):
    owner, _, youth, first, _, _ = peaks
    login_as(client, owner.id)
    prompt = b'id="trip-report-prompt"'
    assert prompt not in client.get("/explore").data
    app.config.update(BACKCOUNTRY_REPORTS_ENABLED=True, BACKCOUNTRY_MODERATION_ENABLED=True)
    assert prompt in client.get("/explore").data
    assert prompt not in client.get(f"/explore/mountains/{first.slug}").data
    path = f"{LOG}/mountains/{first.slug}/bag?dialog=1"
    fields = {"csrf_token": TOKEN, "create_key": new_token(), "ascent_date": "2024-02-29",
              "notes": "Do not copy private notes"}
    header = "X-Trip-Report-URL"
    assert header not in client.post(path, data={**fields, "create_key": new_token()}).headers
    path += "&from=map"
    assert header not in client.post(path, data={**fields, "ascent_date": "invalid"}).headers
    saved = client.post(path, data=fields)
    assert saved.status_code == 201
    ascent = db.session.query(Ascent).filter_by(create_key=fields["create_key"]).one()
    url = saved.headers[header]
    assert url == f"{LOG}/reports/new?ascent={ascent.id}"
    assert client.post(path, data=fields).headers[header] == url
    editor = client.get(url)
    assert b'2024-02-29' in editor.data and b'Summit reached' in editor.data
    assert b'Do not copy private notes' not in editor.data
    login_as(client, youth.id)
    assert prompt not in client.get("/explore").data
    assert header not in client.post(path, data={**fields, "create_key": new_token()}).headers


def test_personal_map_wishlist_and_unknown_record_protection(client, peaks):
    owner, peer, _, first, second, private = peaks
    assert client.get(MAP).status_code == 401
    public_explore = client.get("/explore")
    assert b"My peak status" not in public_explore.data
    assert b'id="mountain-map-wishlist"' not in public_explore.data
    login_as(client, owner.id)
    assert bag(client, private.slug).status_code == 404
    assert save_wish(client, private.slug).status_code == 404
    member_explore = client.get("/explore")
    wishlist_template = member_explore.data.split(b'<template id="mountain-map-wishlist">')[1].split(b"</template>")[0]
    assert b'name="csrf_token" value="test-csrf-token"' in wishlist_template
    assert b"Add peak to wishlist" in wishlist_template
    unbagged = next(row for row in client.get(MAP).json["mountains"] if row["slug"] == first.slug)
    assert unbagged["url"] == f"/explore/mountains/{first.slug}"
    assert client.post(unbagged["wishlist_url"]).status_code == 400
    added = client.post(unbagged["wishlist_url"], data={"csrf_token": TOKEN})
    assert added.status_code == 303 and added.location == "/explore#mountain-map"
    for peak in (first, second):
        assert save_wish(client, peak.slug).status_code == 303
    assert db.session.query(WishlistPeak).count() == 2
    assert bag(client, first.slug).status_code == 303
    request = client.get(MAP, query_string={"status": "wishlist", "bbox": "-128,50,-126,51"})
    assert request.cache_control.private and request.cache_control.no_store
    states = {row["slug"]: row for row in request.json["mountains"]}
    assert states[first.slug]["personal"] == {"status": "bagged", "label": "Bagged", "wished": True, "ascents": 1}
    assert states[second.slug]["personal"]["status"] == "wishlist"
    assert states[first.slug]["bag_url"].endswith("?from=map")
    assert states[first.slug]["wishlist_url"] is None
    assert private.slug not in states
    assert client.get(MAP, query_string={"status": "unbagged"}).json["mountains"] == []
    assert client.get(MAP, query_string={"status": "others"}).status_code == 400
    assert b"On wishlist" in client.get(f"/explore/mountains/{first.slug}").data
    assert b"My peak status" in client.get("/explore?status=bagged").data
    assert b"personal" not in client.get(PUBLIC_MAP + "?status=bagged").data
    assert b"bag_url" not in client.get(PUBLIC_MAP + "/" + first.slug).data
    assert b"wishlist_url" not in client.get(PUBLIC_MAP).data

    login_as(client, peer.id)
    assert client.get(MAP, query_string={"status": "bagged"}).json["mountains"] == []
    assert client.post(f"{LOG}/wishlist/remove/{first.id}", data={"csrf_token": TOKEN}).status_code == 303
    assert db.session.get(WishlistPeak, (owner.id, first.id)) is not None


def test_edit_delete_and_export_are_first_party_even_for_administrators(client, peaks):
    owner, peer_admin, _, first, _, _ = peaks
    log_entry = stored_ascent(owner, first, notes="Private owner's notes")
    db.session.commit()
    entry_url = f"{LOG}/ascents/{log_entry.id}"
    login_as(client, peer_admin.id)
    assert client.get(entry_url).status_code == 404
    assert client.post(entry_url, data={"csrf_token": TOKEN}).status_code == 404
    assert client.post(entry_url + "/delete", data={"csrf_token": TOKEN}).status_code == 404
    assert client.post(EXPORT, data={"csrf_token": TOKEN, "user_id": owner.id}).json["ascents"] == []

    login_as(client, owner.id)
    assert b"Private owner" in client.get(entry_url).data
    form = {"csrf_token": TOKEN, "version": log_entry.version, "date_precision": "unknown",
            "notes": "Updated notes"}
    assert client.post(entry_url, data={**form, "csrf_token": "bad"}).status_code == 400
    assert client.post(entry_url, data=form).status_code == 303
    assert client.post(entry_url, data=form).status_code == 409
    db.session.refresh(log_entry)
    delete = {"csrf_token": TOKEN, "version": log_entry.version, "confirm_delete": "yes"}
    assert client.post(entry_url + "/delete", data=delete).status_code == 303
    dashboard = client.get(LOG)
    assert html_count(dashboard, "total-ascents") == 0
    assert b"First summit" not in dashboard.data


def test_link_and_history_sharing_are_private_by_default_and_revocable(client, peaks):
    owner, peer, youth, first, second, _ = peaks
    login_as(client, owner.id)
    assert bag(client, first.slug, visibility="link", notes="Never share individual notes").status_code == 303
    assert bag(client, second.slug, visibility="history", notes="Never share history notes").status_code == 303
    assert bag(client, first.slug, date_precision="year", date_year="2001", notes="Private ascent").status_code == 303
    assert client.post(f"{LOG}/share-history", data={"csrf_token": TOKEN, "action": "enable"}).status_code == 303
    root = db.session.get(AscentHistoryShare, owner.id)
    direct = db.session.scalar(db.select(Ascent).where(Ascent.visibility == "link"))
    direct_id, direct_token, history_token = direct.id, direct.share_token, root.token
    link_url = f"{LOG}/shared/ascent/{direct_token}"
    history_url = f"{LOG}/shared/history/{history_token}"

    login_as(client, peer.id)
    single = client.get(link_url)
    assert single.status_code == 200 and b"Fixture Cedar" in single.data
    assert single.headers["Referrer-Policy"] == "no-referrer"
    assert owner.full_name.encode() not in single.data and b"Never share" not in single.data
    history = client.get(history_url)
    assert history.status_code == 200 and b"Fixture Alpine" in history.data
    assert all(name not in history.data for name in (b"Fixture Cedar", b"Private ascent", b"Never share"))
    login_as(client, youth.id)
    assert client.get(link_url).status_code == 403
    assert client.get(history_url).status_code == 403
    assert bag(client, first.slug, visibility="link").status_code == 400
    assert bag(client, first.slug).status_code == 303
    assert client.post(f"{LOG}/share-history", data={"csrf_token": TOKEN, "action": "enable"}).status_code == 403

    login_as(client, owner.id)
    assert client.post(f"{LOG}/ascents/{direct_id}", data={
        "csrf_token": TOKEN, "version": direct.version, "date_precision": "unknown", "visibility": "private",
    }).status_code == 303
    assert client.post(f"{LOG}/share-history", data={"csrf_token": TOKEN, "action": "disable"}).status_code == 303
    login_as(client, peer.id)
    assert client.get(link_url).status_code == 404
    assert client.get(history_url).status_code == 404


def test_expired_owner_retains_only_redacted_export_and_renewal_restores_log(app, client, peaks):
    owner, peer, _, first, _, private = peaks
    own_public = stored_ascent(owner, first, notes="Only my public-linked note",
                              visibility="link", share_token=new_token())
    stored_ascent(owner, private, notes="My restricted-peak entry")
    stored_ascent(peer, first, notes="Other member's note")
    db.session.add(WishlistPeak(user_id=owner.id, destination_id=private.id))
    term = MembershipTerm(user_id=owner.id, term_number=1, membership_type="adult", status="active",
                          approval_date=date.today() - timedelta(days=400),
                          start_date=date.today() - timedelta(days=400), expiry_date=date.today() - timedelta(days=1),
                          annual_dues_cents=1000, payment_status="paid")
    db.session.add(term)
    db.session.commit()
    url = f"{LOG}/shared/ascent/{own_public.share_token}"
    login_as(client, peer.id)
    assert client.get(url).status_code == 404
    with client.session_transaction() as session:
        session.clear()
    assert client.get(EXPORT).status_code == 302
    set_csrf(client)
    signed = client.post("/login", query_string={"next": EXPORT}, data={
        "username": owner.username, "password": "Synthetic-Password-1", "csrf_token": TOKEN,
    })
    assert signed.location == EXPORT
    page = client.get(EXPORT)
    assert page.status_code == 200 and b"Download my data" in page.data
    assert b"Manage Profile" not in page.data
    with client.session_transaction() as session:
        csrf = session["csrf_token"]
        assert session["backcountry_export_only"]
    assert client.get(MAP).status_code == 401
    assert client.get(LOG).status_code == 302
    assert client.get("/member/profile").status_code == 302
    assert client.get(f"/explore/mountains/{first.slug}").status_code == 200

    response = client.post(EXPORT, data={"csrf_token": csrf})
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"] and response.cache_control.no_store
    haystack = response.get_data(as_text=True)
    assert all(secret not in haystack for secret in (private.name, private.slug, own_public.share_token, "Other member"))
    assert response.json["wishlist"][0]["mountain"] is None
    records = {item["notes"]: item for item in response.json["ascents"]}
    assert records["My restricted-peak entry"]["mountain"] is None
    assert records["Only my public-linked note"]["mountain"]["slug"] == first.slug
    assert len(records) == 2

    term.status = "active"
    term.expiry_date = date.today() + timedelta(days=30)
    owner.status = "active"
    db.session.commit()
    assert html_count(client.get(LOG), "total-ascents") == 2
    with client.session_transaction() as session:
        assert not session.get("backcountry_export_only")
    app.config["BACKCOUNTRY_GEOGRAPHIC_ENABLED"] = False
    assert client.post(EXPORT, data={"csrf_token": csrf}).json["ascents"][0]["mountain"] is None


def test_expired_legacy_export_and_suspended_account_denial(client, peaks):
    owner, peer, _, _, _, _ = peaks
    owner.status = "expired"
    peer.status = "suspended"
    db.session.commit()
    set_csrf(client)
    response = client.post("/login", query_string={"next": EXPORT}, data={
        "username": owner.username, "password": "Synthetic-Password-1", "csrf_token": TOKEN,
    })
    assert response.location == EXPORT
    assert client.get(EXPORT).status_code == 200
    set_csrf(client)
    response = client.post("/login", query_string={"next": EXPORT}, data={
        "username": peer.username, "password": "Synthetic-Password-1", "csrf_token": TOKEN,
    })
    assert response.status_code == 200
    with client.session_transaction() as session:
        session.clear()
    login_as(client, peer.id)
    assert client.get(EXPORT).status_code == 403
    assert client.post(EXPORT, data={"csrf_token": TOKEN}).status_code == 403


def test_merge_preserves_ascents_and_deduplicates_wishlist_and_member_removal(client, peaks):
    owner, admin, _, first, second, _ = peaks
    stored_ascent(owner, first)
    stored_ascent(owner, second)
    db.session.add_all([WishlistPeak(user_id=owner.id, destination_id=peak.id) for peak in (first, second)])
    db.session.add(AscentHistoryShare(user_id=owner.id))
    db.session.commit()
    login_as(client, admin.id)
    assert client.post(f"/admin/backcountry/mountains/{first.id}/merge", data={
        "csrf_token": TOKEN, "version": first.version, "target": second.slug,
    }).status_code == 303
    login_as(client, owner.id)
    dashboard = client.get(LOG)
    assert html_count(dashboard, "unique-peaks") == 1
    assert html_count(dashboard, "total-ascents") == 2
    assert html_count(dashboard, "wishlist-total") == 1
    login_as(client, admin.id)
    owner_id = owner.id
    db.session.remove()
    result = client.post(f"/admin/members/{owner_id}/delete", data={"csrf_token": TOKEN})
    assert result.status_code in {302, 303}
    assert db.session.query(Ascent).count() == 0
    assert db.session.query(WishlistPeak).count() == 0
    assert db.session.query(AscentHistoryShare).count() == 0


def test_phase02_alembic_reversible_without_losing_phase01_catalogue(tmp_path):
    app = create_app({"TESTING": True,
                      "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "phase02.sqlite").as_posix()})
    with app.app_context():
        upgrade(revision="e1bca7604d12")
        user = User(full_name="Surviving Member", email="survivor@example.test",
                    username="survivor", password_hash="unused", status="active")
        db.session.add(user)
        prior = mountain("pre-phase-two", "Pre Phase Two", 50.5, -127)
        db.session.commit()
        user_id, destination_id = user.id, prior.id
        db.session.remove()
        upgrade()
        assert inspect(db.engine).has_table("backcountry_ascent")
        stored_ascent(db.session.get(User, user_id), db.session.get(Destination, destination_id))
        db.session.commit()
        db.session.remove()
        downgrade(revision="e1bca7604d12")
        assert not inspect(db.engine).has_table("backcountry_ascent")
        assert db.session.get(User, user_id).username == "survivor"
        assert db.session.get(Destination, destination_id).slug == "pre-phase-two"
