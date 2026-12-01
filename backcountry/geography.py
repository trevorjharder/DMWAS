from collections import defaultdict
from functools import lru_cache
from gzip import open as gzip_open
from json import load
from math import asin, cos, floor, isfinite, radians, sin, sqrt
from pathlib import Path
import re

REGION_SLUG = "rdmw"
REGION_NAME = "Regional District of Mount Waddington"
BOUNDARY_VERSION = "bcgw-rdmw-301-v1"
REVIEW_DISTANCE_M = 25
MATCH_DISTANCE_M = 100
METRES_PER_DEGREE = 111195
BAND_SIZE = 0.01
BOUNDARY_FILE = Path(__file__).with_name("data") / "rdmw-301.geojson.gz"
DEGREE_MINUTES = re.compile(r"""(-?)(\d{1,3})\s*°\s*(\d+(?:\.\d+)?)\s*['′]""")


def parse_coordinate(value, limit):
    raw = str(value).strip()
    parts = DEGREE_MINUTES.fullmatch(raw)
    if parts:
        sign, degrees, minutes = parts.groups()
        minutes = float(minutes)
        if minutes >= 60:
            raise ValueError("Coordinate minutes must be below 60.")
        value = (int(degrees) + minutes / 60) * (-1 if sign else 1)
    else:
        try:
            value = float(raw)
        except ValueError:
            raise ValueError("Enter coordinates as decimal degrees or signed degrees and minutes.") from None
    if not isfinite(value) or not -limit <= value <= limit:
        raise ValueError("Coordinate is out of range.")
    return value


def distance_metres(first, second):
    lon1, lat1 = map(radians, first)
    lon2, lat2 = map(radians, second)
    haversine = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 12742000 * asin(sqrt(min(1, haversine)))


def _band(latitude):
    return floor(latitude / BAND_SIZE)


def _distance_squared(lon, lat, edge, longitude_scale):
    (x1, y1), (x2, y2) = edge
    ax, ay = (x1 - lon) * longitude_scale, (y1 - lat) * METRES_PER_DEGREE
    dx, dy = (x2 - x1) * longitude_scale, (y2 - y1) * METRES_PER_DEGREE
    squared_span = dx * dx + dy * dy
    position = max(0, min(1, -(ax * dx + ay * dy) / squared_span)) if squared_span else 0
    return (ax + position * dx) ** 2 + (ay + position * dy) ** 2


class DistrictBoundary:
    def __init__(self, geometry):
        self.geometry = geometry
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        rings = [ring for polygon in polygons for ring in polygon]
        points = [point for ring in rings for point in ring]
        self.bounds = (min(p[0] for p in points), min(p[1] for p in points),
                       max(p[0] for p in points), max(p[1] for p in points))
        self.polygons = [[self._index(ring) for ring in polygon] for polygon in polygons]

    @staticmethod
    def _index(ring):
        by_latitude = defaultdict(list)
        for a, b in zip(ring, ring[1:]):
            low, high = sorted((a[1], b[1]))
            for strip in range(_band(low), _band(high) + 1):
                by_latitude[strip].append((tuple(a), tuple(b)))
        return by_latitude

    def classify(self, lon, lat):
        west, south, east, north = self.bounds
        longitude_scale = METRES_PER_DEGREE * cos(radians(lat))
        lat_margin = REVIEW_DISTANCE_M / METRES_PER_DEGREE
        if not south - lat_margin <= lat <= north + lat_margin:
            return "outside"
        lon_margin = REVIEW_DISTANCE_M / longitude_scale
        if not west - lon_margin <= lon <= east + lon_margin:
            return "outside"

        for polygon in self.polygons:
            for ring in polygon:
                for strip in range(_band(lat - lat_margin), _band(lat + lat_margin) + 1):
                    for edge in ring.get(strip, ()):
                        (x1, y1), (x2, y2) = edge
                        if (min(x1, x2) - lon_margin <= lon <= max(x1, x2) + lon_margin
                                and min(y1, y2) - lat_margin <= lat <= max(y1, y2) + lat_margin
                                and _distance_squared(lon, lat, edge, longitude_scale) <= REVIEW_DISTANCE_M ** 2):
                            return "review"

        for polygon in self.polygons:
            inside = []
            for ring in polygon:
                crossings = 0
                for (x1, y1), (x2, y2) in ring.get(_band(lat), ()):
                    if (y1 > lat) != (y2 > lat) and lon < x1 + (x2 - x1) * (lat - y1) / (y2 - y1):
                        crossings += 1
                inside.append(bool(crossings % 2))
            if inside[0] and not any(inside[1:]):
                return "inside"
        return "outside"


@lru_cache(maxsize=1)
def district_boundary():
    with gzip_open(BOUNDARY_FILE, "rt", encoding="utf-8") as stream:
        return DistrictBoundary(load(stream))
