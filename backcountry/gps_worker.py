"""Bounded GPX/KML import. The worker emits coordinates only, never source XML."""
from datetime import datetime
import json
import math
import sys
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring

LIMIT = 20 * 1024**2
POINTS = 100000


def point(lon, lat, height=None, timestamp=None):
    x, y = float(lon), float(lat)
    z = float(height) if height is not None else None
    if not -180 <= x <= 180 or not -90 <= y <= 90 or (z is not None and not -12000 <= z <= 10000):
        raise ValueError("Invalid coordinate or elevation")
    when = None
    if timestamp:
        instant = datetime.fromisoformat(timestamp.strip().replace("Z", "+00:00"))
        if instant.tzinfo:
            when = instant.timestamp()
    return [x, y, z, when]


def parse(raw):
    if not raw or len(raw) > LIMIT:
        raise ValueError("Invalid file size")
    root = fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    for count, node in enumerate(root.iter()):
        node.tag = node.tag.split("}")[-1]
        if count > 600000 or node.tag.lower() in {
            "networklink", "networklinkcontrol", "link", "href", "script", "iframe", "model",
            "groundoverlay", "screenoverlay", "photooverlay", "tour", "update", "polygon",
            "track", "multitrack", "linearring", "include",
        }:
            raise ValueError("Unsupported element")
    lines, marks = [], []
    if root.tag == "gpx":
        def read(p):
            return point(p.attrib["lon"], p.attrib["lat"], p.findtext("ele"), p.findtext("time"))
        for segment in root.findall("trk/trkseg"):
            lines.append([read(p) for p in segment.findall("trkpt")])
        for route in root.findall("rte"):
            lines.append([read(p) for p in route.findall("rtept")])
        marks = [read(p) for p in root.findall("wpt")]
    elif root.tag == "kml":
        for shape in root.iter():
            if shape.tag not in ("LineString", "Point"):
                continue
            row = []
            for token in shape.findtext("coordinates", "").split():
                values = token.split(",")
                if len(values) not in (2, 3):
                    raise ValueError("Invalid position")
                row.append(point(*values))
                if len(row) > POINTS:
                    raise ValueError("Too many positions")
            if shape.tag == "Point":
                if len(row) != 1:
                    raise ValueError("Invalid waypoint")
                marks.extend(row)
            else:
                lines.append(row)
    if (not lines or len(lines) > 500 or any(len(line) < 2 for line in lines)
            or len(marks) > 500 or sum(map(len, lines)) + len(marks) > POINTS):
        raise ValueError("Unsupported geometry")
    return {"lines": lines, "marks": marks}


def trim(data, start, end, keep):
    total = sum(map(len, data["lines"]))
    if min(start, end) < 0 or start + end > total - 2 or not keep <= set(range(len(data["marks"]))):
        raise ValueError("Check the trim and waypoint selections.")
    lines, offset = [], 0
    for line in data["lines"]:
        retained = line[max(0, start-offset):max(0, total-end-offset)]
        offset += len(line)
        if len(retained) == 1:
            raise ValueError("Trimming leaves a one-point segment. Remove one more or one fewer point.")
        if retained:
            lines.append(retained)
    return {"lines": lines, "marks": [data["marks"][i] for i in sorted(keep)]}


def metres(a, b):
    lon1, lat1, lon2, lat2 = map(math.radians, (*a[:2], *b[:2]))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 12742017.6 * math.asin(min(1, math.sqrt(h)))


def summarize(data, origin):
    lines = data["lines"]
    points = [p for line in lines for p in line]
    heights = [p[2] for p in points if p[2] is not None]
    distance = gain = loss = duration = 0
    timed = origin == "Recorded"
    for line in lines:
        anchor = line[0][2]
        for a, b in zip(line, line[1:]):
            distance += metres(a, b)
            if anchor is not None and b[2] is not None and abs(b[2]-anchor) >= 3:
                gain += max(0, b[2]-anchor)
                loss += max(0, anchor-b[2])
                anchor = b[2]
            if a[3] is None or b[3] is None or b[3] < a[3]:
                timed = False
            else:
                duration += b[3]-a[3]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    complete = len(heights) == len(points)
    return dict(distance_km=round(distance/1000, 3), points=len(points), segments=len(lines),
                minimum_m=min(heights, default=None), maximum_m=max(heights, default=None),
                gain_m=round(gain, 1) if complete else None, loss_m=round(loss, 1) if complete else None,
                duration_minutes=round(duration/60, 1) if timed else None,
                start=points[0][:2], finish=points[-1][:2], bounds=[min(xs), min(ys), max(xs), max(ys)])


def simplified(data):
    step = max(1, math.ceil(sum(map(len, data["lines"]))/1500))
    return [[p[:2] for p in line[:-1:step] + [line[-1]]] for line in data["lines"]]


def export(data, fmt):
    def gpx_point(parent, tag, p):
        node = ET.SubElement(parent, tag, lon=str(p[0]), lat=str(p[1]))
        if p[2] is not None:
            ET.SubElement(node, "ele").text = str(p[2])

    if fmt == "gpx":
        root = ET.Element("gpx", version="1.1", creator="DMWAS", xmlns="http://www.topografix.com/GPX/1/1")
        for p in data["marks"]:
            gpx_point(root, "wpt", p)
        track = ET.SubElement(root, "trk")
        for line in data["lines"]:
            segment = ET.SubElement(track, "trkseg")
            for p in line:
                gpx_point(segment, "trkpt", p)
    elif fmt == "kml":
        root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
        document = ET.SubElement(root, "Document")
        for line in data["lines"] + [[mark] for mark in data["marks"]]:
            shape = ET.SubElement(ET.SubElement(document, "Placemark"), "Point" if len(line)==1 else "LineString")
            ET.SubElement(shape, "coordinates").text = " ".join(
                ",".join(str(n) for n in p[:3] if n is not None) for p in line)
    else:
        raise ValueError("Unsupported format")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (30, 31))
    try:
        json.dump(parse(sys.stdin.buffer.read(LIMIT+1)), sys.stdout, separators=(",", ":"), allow_nan=False)
    except Exception:
        sys.exit(1)
