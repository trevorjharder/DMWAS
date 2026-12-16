from datetime import date
from types import SimpleNamespace

from flask_migrate import downgrade, upgrade
import pytest
from sqlalchemy import inspect

from app import create_app, db
from backcountry.geography import BOUNDARY_VERSION, REGION_NAME, REGION_SLUG
from backcountry.models import BackcountryRegion, Destination
from backcountry.moderation import Grant, Restriction, ReviewEvent, Revision, Submission
from backcountry.personal import Ascent, WishlistPeak, new_token
from tests.conftest import login_as

BASE = "/member/backcountry"
QUEUE = BASE + "/review"
PERMISSIONS = QUEUE + "/permissions"
MINE = BASE + "/contributions"
NEW = BASE + "/contribute/cedar"
PROFILE = "/explore/mountains/cedar"
API = "/api/backcountry/mountains"
TOKEN = "test-csrf-token"


def mountain():
    return Destination(region_slug=REGION_SLUG, slug="cedar", name="Cedar Mountain",
                       search_name="cedar mountain", latitude=50.5, longitude=-127,
                       status="published", description="Original overview")


@pytest.fixture()
def desk(app, make_user):
    app.config.update(BACKCOUNTRY_GEOGRAPHIC_ENABLED=True, BACKCOUNTRY_PERSONAL_ENABLED=True,
                      BACKCOUNTRY_MODERATION_ENABLED=True)
    users = [make_user(), make_user(is_admin=True), make_user(), make_user(),
             make_user(birth_date=date(2014, 1, 1)), make_user(status="expired")]
    db.session.add(BackcountryRegion(slug=REGION_SLUG, name=REGION_NAME, boundary_version=BOUNDARY_VERSION))
    db.session.add_all(users)
    peak = mountain()
    db.session.add(peak)
    db.session.commit()
    return SimpleNamespace(author=users[0].id, admin=users[1].id, editor=users[2].id, moderator=users[3].id,
                           youth=users[4].id, expired=users[5].id, peak=peak,
                           visibility=f"{QUEUE}/visibility/{peak.id}")


def post(client, url, **fields):
    return client.post(url, data={"csrf_token": TOKEN, **fields})


def propose(client, desk, *, kind="description", action="submit", user=None):
    login_as(client, user or desk.author)
    path = NEW + ("?concern=1" if kind in ("flag", "removal") else "")
    assert client.get(path).status_code == 200
    response = post(client, path, action=action, kind=kind, text="Proposed update",
                    source="Private field notes", destination_version=desk.peak.version)
    assert response.status_code == 303
    assert client.get(response.location).status_code == 200
    return db.session.get(Submission, int(response.location.rsplit("/", 1)[1]))


def change(client, item, action, **options):
    return post(client, f"{QUEUE}/{item.id}", action=action, version=item.version, **options)


def grant(client, desk, member, role, action="grant"):
    login_as(client, desk.admin)
    return post(client, PERMISSIONS, action=action, member=member, role=role, reason="Assigned duty")


def decide(client, item, reviewer, action="approve", **fields):
    login_as(client, reviewer)
    assert change(client, item, "claim").status_code == 303
    return change(client, item, action, feedback="Reviewer response", **fields)


def test_feature_flags_membership_csrf_and_input_limits(app, client, desk):
    assert client.get(QUEUE).status_code == 302
    for user in (desk.youth, desk.expired):
        login_as(client, user)
        for path in (NEW, QUEUE, MINE, PERMISSIONS, desk.visibility):
            assert client.get(path).status_code == 403
    login_as(client, desk.author)
    assert b"Suggest a correction" in client.get(PROFILE).data
    assert client.post(NEW, data={}).status_code == 400
    for key, value in (("kind", "latitude"), ("text", " "), ("text", "x" * 4001), ("source", "")):
        form = dict(action="submit", kind="description", text="Example", source="Notes", destination_version=1)
        form[key] = value
        assert post(client, NEW, **form).status_code == 400
    assert db.session.query(Submission).count() == 0
    for flag in ("BACKCOUNTRY_MODERATION_ENABLED", "BACKCOUNTRY_GEOGRAPHIC_ENABLED"):
        app.config[flag] = False
        assert client.get(QUEUE).status_code == 404
        assert post(client, NEW).status_code == 404
        assert b"Suggest a correction" not in client.get(PROFILE).data
        app.config[flag] = True


def test_grants_scope_assignment_revocation_and_no_self_review(client, desk):
    item = propose(client, desk)
    assert client.get(PERMISSIONS).status_code == 403
    assert post(client, PERMISSIONS, action="grant", member=desk.author, role="moderator").status_code == 403
    assert grant(client, desk, desk.youth, "moderator").status_code == 403
    assert grant(client, desk, desk.expired, "geographic_editor").status_code == 403
    assert grant(client, desk, desk.editor, "stewardship").status_code == 303
    login_as(client, desk.editor)
    assert client.get(QUEUE).status_code == 403
    assert grant(client, desk, desk.author, "geographic_editor").status_code == 303
    assert grant(client, desk, desk.moderator, "moderator").status_code == 303
    for user in (desk.author, desk.moderator):
        login_as(client, user)
        assert b"Cedar Mountain" not in client.get(QUEUE).data
        assert change(client, item, "claim").status_code == 404
        assert change(client, item, "approve", feedback="No").status_code == 404
    assert grant(client, desk, desk.editor, "geographic_editor").status_code == 303
    assert client.get(PERMISSIONS).status_code == 200
    assert change(client, item, "assign", member=desk.moderator).status_code == 403
    assert change(client, item, "assign", member=desk.editor).status_code == 303
    assert change(client, item, "approve", feedback="No").status_code == 403
    login_as(client, desk.editor)
    assert client.get("/admin/backcountry").status_code == 403
    assert client.get(f"{MINE}/{item.id}").status_code == 404
    assert b"Cedar Mountain" in client.get(QUEUE + "?view=assigned").data
    assert grant(client, desk, desk.editor, "geographic_editor", "revoke").status_code == 303
    assert item.assignee_id is None and item.state == "pending"
    login_as(client, desk.editor)
    assert change(client, item, "approve", feedback="No").status_code == 403
    assert desk.peak.description == "Original overview"


def test_revisions_feedback_conflicts_and_withdrawal(client, desk):
    item = propose(client, desk, action="draft")
    owned = f"{MINE}/{item.id}"
    review = f"{QUEUE}/{item.id}"
    login_as(client, desk.admin)
    assert client.get(review).status_code == 404
    login_as(client, desk.author)
    assert post(client, owned, action="submit", version=item.version, text="First proposal",
                source="Field notes", destination_version=1).status_code == 303
    assert grant(client, desk, desk.editor, "geographic_editor").status_code == 303
    stale = item.version
    assert change(client, item, "claim").status_code == 303
    login_as(client, desk.editor)
    assert post(client, review, action="claim", version=stale).status_code == 409
    assert change(client, item, "approve", feedback="No").status_code == 403
    login_as(client, desk.admin)
    response = client.get(review)
    assert response.cache_control.no_store
    assert b"First proposal" in response.data and b"Proposed update" not in response.data
    assert change(client, item, "note", internal="Private reviewer note").status_code == 303
    assert change(client, item, "approve").status_code == 400
    assert change(client, item, "request_changes", feedback="Explain access.").status_code == 303
    login_as(client, desk.author)
    assert b"New feedback" in client.get(MINE).data
    page = client.get(owned).data
    assert b"Explain access." in page and b"Private reviewer note" not in page
    assert post(client, owned, action="acknowledge", version=item.version).status_code == 303
    assert post(client, owned, action="submit", version=item.version, text="Updated text",
                source="Observations", destination_version=1).status_code == 303
    assert decide(client, item, desk.editor).status_code == 303
    assert item.published_number == 3
    login_as(client, desk.author)
    assert post(client, owned, action="submit", version=item.version, text="Unreviewed",
                source="Other notes", destination_version=desk.peak.version).status_code == 303
    guest = client.application.test_client()
    for url in (PROFILE, API + "/cedar"):
        page = guest.get(url)
        assert b"Updated text" in page.data
        assert all(value not in page.data for value in (b"Unreviewed", b"Private", b"Observations"))
    assert decide(client, item, desk.admin, "reject").status_code == 303
    assert desk.peak.description == "Updated text"
    assert db.session.query(Revision).count() == 4
    assert db.session.query(ReviewEvent).filter_by(action="approve").count() == 1
    login_as(client, desk.author)
    assert post(client, owned, action="withdraw", version=item.version).status_code == 303
    assert guest.get(API + "/cedar").json["description"] is None


def test_competing_proposals_stale_catalogue_and_suspend(client, desk):
    old = propose(client, desk)
    second = propose(client, desk, user=desk.editor)
    assert decide(client, old, desk.admin).status_code == 303
    assert decide(client, second, desk.admin).status_code == 409
    assert change(client, second, "request_changes", feedback="Refresh").status_code == 303
    login_as(client, desk.editor)
    assert post(client, f"{MINE}/{second.id}", action="submit", version=second.version,
                text="Replacement", source="Local notes", destination_version=desk.peak.version).status_code == 303
    assert decide(client, second, desk.admin).status_code == 303
    assert old.state == "archived" and old.published_number is None
    login_as(client, desk.author)
    assert post(client, f"{MINE}/{old.id}", action="withdraw", version=old.version).status_code == 409
    assert desk.peak.description == "Replacement"
    login_as(client, desk.admin)
    assert change(client, second, "suspend", internal="Privacy review").status_code == 303
    assert desk.peak.description is None and second.state == "suspended"
    assert change(client, second, "archive", internal="Closed").status_code == 303


def test_suppression_blocks_derivatives_shares_and_exports_even_with_ui_off(app, client, desk):
    item = propose(client, desk, kind="removal")
    token = new_token()
    db.session.add_all([Ascent(user_id=desk.author, destination_id=desk.peak.id, visibility="link",
                               share_token=token, date_precision="unknown", create_key=new_token()),
                        WishlistPeak(user_id=desk.author, destination_id=desk.peak.id)])
    db.session.commit()
    assert grant(client, desk, desk.moderator, "moderator").status_code == 303
    login_as(client, desk.moderator)
    assert b"Cedar Mountain" in client.get(QUEUE + "?view=concerns").data
    assert client.get(desk.visibility).status_code == 403
    assert decide(client, item, desk.moderator, "suppress", internal="Private reason",
                  destination_version=desk.peak.version).status_code == 303
    assert item.state == "archived"
    login_as(client, desk.admin)
    assert b"Private reason" in client.get(desk.visibility).data
    assert b"Cedar Mountain" in client.get(QUEUE + "/visibility").data
    login_as(client, desk.author)
    assert b"Cedar Mountain" not in client.get(MINE).data
    assert b"Private reason" not in client.get(f"{MINE}/{item.id}").data
    app.config["BACKCOUNTRY_MODERATION_ENABLED"] = False
    for path in (PROFILE, API + "/cedar", BASE + "/shared/ascent/" + token, BASE + "/mountains/cedar/bag"):
        assert client.get(path).status_code == 404
    for path in ("/explore", BASE, BASE + "/wishlist"):
        assert b"Cedar Mountain" not in client.get(path).data
    for path in (API, API + "?q=cedar", "/api/backcountry/personal/mountains"):
        assert client.get(path).json["mountains"] == []
    export = post(client, BASE + "/export").json
    assert export["ascents"][0]["mountain"] is None and export["wishlist"][0]["mountain"] is None
    app.config["BACKCOUNTRY_MODERATION_ENABLED"] = True
    login_as(client, desk.admin)
    assert post(client, desk.visibility, action="audience", audience="public", reason="Review",
                version=desk.peak.version).status_code == 303
    assert client.get(PROFILE).status_code == 404
    assert post(client, desk.visibility, action="restore", reason="Checked", confirmed="yes",
                version=desk.peak.version).status_code == 303
    assert client.get(PROFILE).status_code == 200


def test_members_only_confidential_and_expired_visibility(app, client, desk):
    assert grant(client, desk, desk.editor, "geographic_editor").status_code == 303
    login_as(client, desk.editor)
    assert post(client, desk.visibility, action="audience", audience="members",
                reason="Licensed", version=desk.peak.version).status_code == 303
    assert app.test_client().get(PROFILE).status_code == 404
    assert client.get(PROFILE).status_code == 200
    assert post(client, desk.visibility, action="audience", audience="confidential",
                version=desk.peak.version, reason="Test").status_code == 403
    login_as(client, desk.expired)
    assert client.get(PROFILE).status_code == 404
    item = propose(client, desk)
    login_as(client, desk.admin)
    assert post(client, desk.visibility, action="audience", audience="confidential",
                version=desk.peak.version, reason="Test").status_code == 303
    login_as(client, desk.editor)
    assert client.get(desk.visibility).status_code == 404
    assert client.get(f"{QUEUE}/{item.id}").status_code == 404
    assert b"Cedar Mountain" not in client.get(QUEUE + "/visibility").data
    assert client.get(PROFILE).status_code == 404


def test_deletion_unassigns_reviews_and_detaches_authors(client, desk):
    item = propose(client, desk)
    assert grant(client, desk, desk.editor, "geographic_editor").status_code == 303
    assert change(client, item, "assign", member=desk.editor).status_code == 303
    identifier = item.id
    for member in (desk.editor, desk.author):
        db.session.remove()
        assert post(client, f"/admin/members/{member}/delete").status_code in (302, 303)
    row = db.session.get(Submission, identifier)
    assert row.assignee_id is None and row.author_id is None and row.state == "withdrawn"
    assert db.session.query(Grant).count() == 0
    assert db.session.query(ReviewEvent).filter_by(actor_id=desk.author).count() == 0


def test_withdrawn_draft_never_enters_reviewer_history(client, desk):
    item = propose(client, desk, action="draft")
    assert post(client, f"{MINE}/{item.id}", action="withdraw", version=item.version).status_code == 303
    login_as(client, desk.admin)
    assert client.get(f"{QUEUE}/{item.id}").status_code == 404
    assert b"Cedar Mountain" not in client.get(QUEUE + "?view=all").data


def test_independent_sections_and_editor_override(client, desk):
    item = propose(client, desk, kind="access_notes")
    assert decide(client, item, desk.admin).status_code == 303
    assert desk.peak.description == "Original overview" and desk.peak.access_notes == "Proposed update"
    # A direct catalogue edit must end the prior author's control of just that field.
    response = post(client, f"/admin/backcountry/mountains/{desk.peak.id}", version=desk.peak.version,
                    status="published", name=desk.peak.name, latitude="50.5", longitude="-127",
                    description=desk.peak.description, access_notes="Editor update", confirm_public="yes")
    assert response.status_code == 303
    login_as(client, desk.author)
    assert post(client, f"{MINE}/{item.id}", action="withdraw", version=item.version).status_code == 409
    assert desk.peak.access_notes == "Editor update"


def test_migration_preserves_phase_two_and_fails_closed_on_downgrade(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "m.db").as_posix()})
    with app.app_context():
        upgrade(revision="f2bca9921e45")
        peak = mountain()
        db.session.add(peak)
        db.session.commit()
        identifier = peak.id
        db.session.remove()
        upgrade()
        assert inspect(db.engine).has_table("backcountry_review_event")
        db.session.add(Restriction(destination_id=identifier, suppressed=True))
        db.session.commit()
        db.session.remove()
        downgrade(revision="f2bca9921e45")
        assert not inspect(db.engine).has_table("backcountry_review_event")
        assert db.session.get(Destination, identifier).status == "restricted"
        db.session.remove()
        upgrade()
        assert inspect(db.engine).has_table("backcountry_ascent")
