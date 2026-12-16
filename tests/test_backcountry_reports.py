from io import BytesIO

import pytest
from PIL import Image

from app import db
from backcountry.moderation import Submission
from backcountry.personal import Ascent
from backcountry.reports import Edition, Part, Reaction, Report
from tests.conftest import login_as
from tests.test_backcountry_moderation import desk, post, decide, mountain, QUEUE, PROFILE

BASE = "/member/backcountry/reports"
KEY = "a"*32
URL = BASE + "/" + KEY


@pytest.fixture()
def trip(app, desk, client, tmp_path):
    app.config.update(BACKCOUNTRY_REPORTS_ENABLED=True, BACKCOUNTRY_PHOTO_LOCAL_DIR=str(tmp_path/"private"))
    other = mountain()
    other.slug, other.name = "ridge", "Ridge Mountain"
    db.session.add(other)
    db.session.commit()
    login_as(client, desk.author)
    return dict(action="submit", version=0, title="Twin peaks", trip_type="Day hike", start="2026-04-12",
                mountain=[desk.peak.id, other.id], outcome=["Summit reached","Not reached"],
                day=["2026-04-12","2026-04-12"], effort="3", narrative="Field story", route="West ridge")


def send(client, trip):
    assert post(client, URL+"/edit", **trip).status_code == 303
    return db.session.get(Report, KEY).submission


def test_autosave_review_profiles_and_ascent(client, desk, trip):
    assert client.get(BASE+"/new?peak=cedar").status_code == 200
    result = post(client, URL+"/edit", action="autosave", version=0, title="Private")
    assert result.json["version"] == 1
    assert b"Private" in client.get(URL+"/edit").data
    assert post(client, URL+"/edit", **trip).status_code == 409
    trip["version"] = 1
    item = send(client, trip)
    assert client.get(URL+"/manage").status_code == 200
    assert client.get(BASE+"/mine").status_code == 200
    assert client.get(URL).status_code == 404
    assert b"Twin peaks" not in client.get(PROFILE).data
    edition = db.session.query(Edition).one()
    assert post(client, URL+"/ascents", edition=edition.id, summit=trip["mountain"][1]).status_code == 400
    for _ in range(2):
        assert post(client, URL+"/ascents", edition=edition.id, summit=desk.peak.id).status_code == 303
    assert db.session.query(Ascent).count() == 1
    login_as(client, desk.admin)
    assert client.get(URL+"/edit").status_code == 404
    assert b"Field story" in client.get(f"{QUEUE}/{item.id}").data
    assert decide(client, item, desk.admin).status_code == 303
    for path in (PROFILE,"/explore/mountains/ridge",BASE+"?dimension=effort&score=3&season=Spring",URL):
        assert b"Twin peaks" in client.get(path).data
    assert b"Twin peaks" not in client.get(BASE+f"?peak={desk.peak.id}&outcome=Not+reached").data
    assert b"Twin peaks" in client.get(BASE+f"?peak={desk.peak.id}&outcome=Summit+reached").data
    guest = client.application.test_client()
    assert b"Trip reports (1)" in guest.get(PROFILE).data
    assert b"Twin peaks" not in guest.get(PROFILE).data
    for actor in (desk.youth,desk.expired):
        login_as(client,actor)
        assert client.get(URL).status_code == 403


def test_comments_votes_bookmarks_revision_and_suppression(client, desk, trip):
    item = send(client, trip)
    assert decide(client,item,desk.admin).status_code == 303
    edition = db.session.query(Edition).one()
    login_as(client,desk.editor)
    for action in ("bookmark","helpful","helpful","comment","trip_flag"):
        assert post(client,URL+"/interact",edition=edition.id,action=action,text="A question").status_code == 303
    assert db.session.query(Reaction).count()==2
    assert b"Twin peaks" in client.get(BASE+"?saved=1").data
    assert b"A question" not in client.get(URL).data
    comment = db.session.query(Submission).filter_by(kind="comment").one()
    assert decide(client,comment,desk.admin).status_code == 303
    assert b"A question" in client.get(URL).data
    assert post(client,URL+"/interact",edition=edition.id,action="comment",parent=comment.id,text="No").status_code==403
    login_as(client,desk.author)
    assert post(client,URL+"/interact",edition=edition.id,action="comment",parent=comment.id,text="Answer").status_code==303
    trip.update(title="Unreviewed",version=db.session.get(Report,KEY).version)
    send(client,trip)
    assert b"Twin peaks" in client.get(URL).data and b"Unreviewed" not in client.get(URL).data
    login_as(client,desk.admin)
    assert post(client,QUEUE+"/visibility/"+str(trip["mountain"][1]),action="suppress",reason="Privacy",version=1).status_code==303
    assert client.get(URL).status_code==404
    assert b"Twin peaks" not in client.get(PROFILE).data


def test_independent_photo_review(client, desk, trip):
    item = send(client,trip)
    edition = db.session.query(Edition).one()
    def upload(data):
        return post(client,URL+"/photos",edition=edition.id,photo=(data,"test.jpg"),rights="yes",
                    caption="Cliff",credit="Test photographer")
    assert upload(BytesIO(b"invalid")).status_code==400
    data=BytesIO()
    Image.new("RGB",(60,40)).save(data,"JPEG",exif=b"Exif\\x00\\x00private GPS")
    data.seek(0)
    assert upload(data).status_code==303
    photo=db.session.query(Part).one().submission
    image=BASE+"/photos/"+str(photo.id)
    assert decide(client,item,desk.admin).status_code==303
    login_as(client,desk.editor)
    assert client.get(image).status_code==404
    assert b"Cliff" not in client.get(URL).data
    assert decide(client,photo,desk.admin).status_code==303
    login_as(client,desk.editor)
    result=client.get(image)
    assert result.status_code==200 and result.cache_control.no_store and b"private GPS" not in result.data
    assert b"Cliff" in client.get(URL).data
    login_as(client,desk.admin)
    assert post(client,desk.visibility,action="suppress",version=1,reason="Test").status_code==303
    assert client.get(image).status_code==404


def test_failed_trip_and_validation(app,client,desk,trip):
    for fields in (dict(title=""), dict(day=["2024-01-01",""]), dict(effort="6"),dict(outcome=["","Partial"])):
        assert post(client,URL+"/edit",**(trip|fields)).status_code==400
    trip["outcome"]=["Reconnaissance","Partial"]
    item=send(client,trip)
    assert decide(client,item,desk.admin).status_code==303
    assert b"Reconnaissance" in client.get(URL).data
    assert db.session.query(Ascent).count()==0
    app.config["BACKCOUNTRY_REPORTS_ENABLED"]=False
    assert client.get(URL).status_code==404
    assert client.get(f"{QUEUE}/{item.id}").status_code==404
