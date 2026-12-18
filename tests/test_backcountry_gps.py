from io import BytesIO

from defusedxml.common import DefusedXmlException
import pytest

from app import db
from backcountry.gps import Route, Track, RouteSave
from backcountry.gps_worker import export, parse, summarize, trim
from tests.conftest import login_as
from tests.test_backcountry_moderation import desk, post, decide, QUEUE, PROFILE
from tests.test_backcountry_reports import trip, send, URL, Edition

BASE = "/member/backcountry/routes"
GPX = b"""<gpx><wpt lat="51" lon="-127"><name>Private camp</name></wpt>
<trk><name>Personal name</name><trkseg>
<trkpt lat="50" lon="-127"><ele>10</ele><time>2025-01-01T00:00:00Z</time></trkpt>
<trkpt lat="50.001" lon="-127"><ele>11</ele><time>2025-01-01T00:01:00Z</time></trkpt>
<trkpt lat="50.002" lon="-127"><ele>15</ele><time>2025-01-01T00:02:00Z</time></trkpt>
</trkseg><trkseg><trkpt lat="51" lon="-127"/><trkpt lat="51.001" lon="-127"/></trkseg></trk></gpx>"""


def test_multipart_roundtrip_trim_and_missing_data():
    data = parse(GPX)
    stats = summarize(data, "Recorded")
    assert 0.33 < stats["distance_km"] < 0.34
    assert stats["duration_minutes"] is None and stats["gain_m"] is None
    first = trim(data,0,2,set())
    assert summarize(first,"Recorded")["duration_minutes"] == 2
    assert summarize(first,"Planned")["duration_minutes"] is None
    assert summarize(first,"Recorded")["gain_m"] == 5
    with pytest.raises(ValueError):
        trim(data,0,1,set())
    for fmt in ("gpx","kml"):
        raw = export(trim(data,1,0,set()),fmt)
        assert b"Private" not in raw and b"Personal" not in raw and b"2025" not in raw
        decoded = parse(raw)
        assert len(decoded["lines"]) == 2 and not decoded["marks"]
        assert decoded["lines"][1][0][2] is None


@pytest.mark.parametrize("raw", [b"<kml/>",b"<!DOCTYPE gpx><gpx/>",
    b"<kml><NetworkLink/></kml>",b"<kml><LineString><coordinates>1,2 nan,3</coordinates></LineString></kml>",
    b'<gpx><rte><rtept lat="92" lon="4"/></rte></gpx>',b"<gpx>"+b" "*21000000],
    ids=["empty","doctype","network","nan","latitude","oversize"])
def test_invalid_inputs(raw):
    with pytest.raises((DefusedXmlException, ValueError)):
        parse(raw)


@pytest.fixture()
def gps(app, client, desk, tmp_path):
    app.config.update(BACKCOUNTRY_GPS_ENABLED=True,BACKCOUNTRY_PHOTO_LOCAL_DIR=str(tmp_path/"objects"))
    login_as(client,desk.author)
    assert client.get(BASE+"/new").status_code==200
    assert post(client,BASE+"/new",name="Forest spur",description="The ridge",travel="Hiking",
                peak=desk.peak.id).status_code==303
    route=db.session.query(Route).one()
    assert client.get(BASE+f"/{route.id}").status_code==404
    assert decide(client,route.submission,desk.admin).status_code==303
    login_as(client,desk.author)
    return BASE+f"/{route.id}"


def test_track_review_and_suppression(app,client,desk,gps):
    assert client.get(gps).status_code==200
    assert b"Forest spur" in client.get(PROFILE).data
    assert post(client,gps,action="save").status_code==303
    assert db.session.query(RouteSave).count()==1
    for _ in range(2):
        result=post(client,gps+"/upload",token="b"*32,file=(BytesIO(GPX),"test.gpx"))
        assert result.status_code==303
    track=db.session.query(Track).one()
    link=BASE+"/tracks/"+track.id
    assert client.get(result.location).status_code==200
    login_as(client,desk.admin)
    assert client.get(result.location).status_code==404
    assert client.get(link).status_code==404
    login_as(client,desk.author)
    assert post(client,result.location,origin="Planned",rights="yes",title="Winter plan",credit="Guide",
                start="1",end="0").status_code==303
    assert client.get(link+".gpx").status_code==404
    login_as(client,desk.admin)
    assert client.get(QUEUE+f"/{track.submission_id}").status_code==200
    assert client.get(link).status_code==200
    assert decide(client,track.submission,desk.admin).status_code==303
    assert post(client,gps,action="representative",track=track.id).status_code==303
    assert track.representative
    login_as(client,desk.editor)
    overlay=BASE+"/overlay?bbox=-128,49,-126,52"
    assert client.get(overlay).json["tracks"][0]["origin"]=="Planned"
    for fmt in ("gpx","kml"):
        response=client.get(link+"."+fmt)
        assert response.status_code==200 and response.cache_control.no_store
        assert len(parse(response.data)["lines"])==2 and not parse(response.data)["marks"]
    login_as(client,desk.expired)
    assert client.get(link+".gpx").status_code==403
    login_as(client,desk.admin)
    assert post(client,desk.visibility,action="suppress",version=desk.peak.version,reason="Privacy").status_code==303
    assert client.get(overlay).json["tracks"]==[]
    assert client.get(link+".gpx").status_code==404
    assert client.get(gps).status_code==404
    app.config["BACKCOUNTRY_GPS_ENABLED"]=False
    assert client.get(BASE).status_code==404


def test_report_link_road_and_merge(client, desk, gps, trip):
    source = db.session.query(Route).one()
    item = send(client, trip)
    assert decide(client, item, desk.admin).status_code == 303
    link = BASE + "/reports/" + str(db.session.query(Edition).one().id)
    assert client.get(link).status_code == 403
    login_as(client, desk.author)
    assert client.get(link).status_code == 200
    assert post(client, link, route=source.id, action="upload").location.endswith("#upload")
    assert b"Forest spur" in client.get(URL).data
    assert b"Twin peaks" in client.get(gps).data
    assert post(client, gps, action="save").status_code == 303
    for travel, name in [("Road access", "Forest road"), ("Hiking", "Original route")]:
        login_as(client, desk.author)
        assert post(client, BASE+"/new", name=name, description="Trail", travel=travel,
                    peak=desk.peak.id).status_code == 303
        route = db.session.query(Route).filter_by(name=name).one()
        assert decide(client, route.submission, desk.admin).status_code == 303
        if travel == "Road access":
            assert post(client, gps, action="road", other=route.id).status_code == 303
    assert post(client, gps, action="merge", other=route.id, confirm="yes").status_code == 303
    assert client.get(gps).status_code == 404
    login_as(client, desk.author)
    assert b"Original route" in client.get(URL).data
    assert b"Original route" in client.get(BASE+"?saved=1").data
    assert b"Forest road" in client.get(BASE+"/"+str(route.id)).data


def test_retry_and_preview_expiry(app, client, gps, monkeypatch, tmp_path):
    from datetime import timedelta
    from werkzeug.exceptions import ServiceUnavailable
    from backcountry import gps_routes
    from backcountry.models import utc_now

    original = gps_routes.storage
    attempts = []

    def transient(action, key, *args, **kwargs):
        if action == "save":
            attempts.append(key)
            if len(attempts) == 1:
                raise ServiceUnavailable()
        return original(action, key, *args, **kwargs)

    monkeypatch.setattr(gps_routes, "storage", transient)
    assert post(client, gps+"/upload", token="d"*32, file=(BytesIO(GPX), "test.gpx")).status_code == 303
    track = db.session.query(Track).one()
    assert attempts == [track.object_key, track.object_key]
    path = tmp_path / "objects" / "gps" / track.object_key
    assert path.is_file()
    track.created_at = utc_now() - timedelta(hours=25)
    db.session.commit()
    result = app.test_cli_runner().invoke(args=["gps", "cleanup"])
    assert result.exit_code == 0, result.output
    assert not path.exists() and db.session.query(Track).count() == 0
