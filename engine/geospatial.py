"""Bounded WGS84 fences and offline coordinate tools for the GPS engine."""

import math


def point(lat, lon):
    if (
        type(lat) not in (int, float)
        or type(lon) not in (int, float)
        or not -90 <= lat <= 90
        or not -180 <= lon <= 180
    ):
        raise ValueError("Coordinates must be finite WGS84 latitude and longitude.")
    return lat, lon


def longitude_near(lon, origin):
    return (lon - origin + 180) % 360 - 180 + origin


def orientation(a, b, p):
    return (b[1] - a[1]) * (p[0] - a[0]) - (b[0] - a[0]) * (p[1] - a[1])


def on_edge(a, b, p):
    return abs(orientation(a, b, p)) <= 1e-10 and all(
        min(x, y) - 1e-10 <= v <= max(x, y) + 1e-10 for x, y, v in zip(a, b, p)
    )


def polygon(vertices):
    if not isinstance(vertices, list) or not 3 <= len(vertices) <= 32:
        raise ValueError("A polygon needs 3–32 distinct vertices.")
    if any(not isinstance(p, list) or len(p) != 2 for p in vertices):
        raise ValueError("Each polygon vertex needs latitude and longitude.")
    points = [point(*p) for p in vertices]
    origin = points[0][1]
    result = [(lat, longitude_near(lon, origin)) for lat, lon in points]
    lons = [p[1] for p in result]
    if (
        len(set(result)) != len(result)
        or max(lons) - min(lons) >= 180
        or any(abs(p[0]) == 90 for p in result)
    ):
        raise ValueError(
            "Polygon vertices must be distinct and span less than 180° without a pole."
        )
    edges = list(zip(result, result[1:] + result[:1]))
    area = sum(orientation(result[0], a, b) for a, b in edges)
    if abs(area) <= 1e-10:
        raise ValueError("Polygon area is zero.")
    for i, (a, b) in enumerate(edges):
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            c, d = edges[j]
            if (
                orientation(a, b, c) * orientation(a, b, d) < 0
                and orientation(c, d, a) * orientation(c, d, b) < 0
            ) or any(
                (on_edge(a, b, c), on_edge(a, b, d), on_edge(c, d, a), on_edge(c, d, b))
            ):
                raise ValueError("Polygon edges may not intersect.")
    return result


def contains(vertices, lat, lon):
    lat, lon = point(lat, lon)
    origin = vertices[0][1]
    lon = longitude_near(lon, origin)
    inside = False
    for a, b in zip(vertices, vertices[1:] + vertices[:1]):
        if on_edge(a, b, (lat, lon)):
            return True
        if (a[0] > lat) != (b[0] > lat) and lon < a[1] + (b[1] - a[1]) * (
            lat - a[0]
        ) / (b[0] - a[0]):
            inside = not inside
    return inside


def validate(configuration):
    if not isinstance(configuration, dict) or set(configuration) - {
        "polygon",
        "gpsd_device",
        "map_lines",
    }:
        raise ValueError(
            "GPS configuration supports polygon, gpsd_device and map_lines."
        )
    if "polygon" in configuration:
        polygon(configuration["polygon"])
    if "gpsd_device" in configuration:
        device = configuration["gpsd_device"]
        if (
            not isinstance(device, str)
            or not device.startswith("/dev/")
            or len(device) > 160
            or not device.isprintable()
        ):
            raise ValueError("Choose a gpsd device path under /dev.")
    lines = configuration.get("map_lines", [])
    if (
        not isinstance(lines, list)
        or len(lines) > 32
        or any(not isinstance(line, list) or len(line) < 2 for line in lines)
        or sum(map(len, lines)) > 1024
    ):
        raise ValueError(
            "An offline map supports up to 32 polylines and 1024 points in total."
        )
    for line in lines:
        for coordinate in line:
            if not isinstance(coordinate, list) or len(coordinate) != 2:
                raise ValueError("Each offline map point needs latitude and longitude.")
            point(*coordinate)


def circle_outline(centre, radius):
    """Sample the same spherical small circle used by the fence predicate."""
    lat, lon = map(math.radians, (centre["latitude"], centre["longitude"]))
    angle = radius / 6371008.8
    result = []
    for degrees in range(0, 360, 5):
        bearing = math.radians(degrees)
        out_lat = math.asin(
            max(
                -1,
                min(
                    1,
                    math.sin(lat) * math.cos(angle)
                    + math.cos(lat) * math.sin(angle) * math.cos(bearing),
                ),
            )
        )
        out_lon = lon + math.atan2(
            math.sin(bearing) * math.sin(angle) * math.cos(lat),
            math.cos(angle) - math.sin(lat) * math.sin(out_lat),
        )
        result.append([math.degrees(out_lat), longitude_near(math.degrees(out_lon), 0)])
    return result


def route_fence(route, vertices=None, circle=None):
    from .gps import metres_between

    previous = None
    for frame in route["frames"]:
        segment = frame["segment"]
        inside = None
        if segment is not None:
            if vertices:
                inside = contains(vertices, frame["latitude"], frame["longitude"])
            elif circle:
                centre, radius = circle
                inside = metres_between(centre, frame) <= radius
        prior_segment, prior_inside = previous or (None, None)
        frame.update(
            inside=inside,
            entered=inside is True
            and prior_inside is False
            and segment == prior_segment,
            exited=inside is False
            and prior_inside is True
            and segment == prior_segment,
        )
        previous = segment, inside
    return route


def geodesic(a, b):
    try:
        from geographiclib.geodesic import Geodesic
    except ImportError as error:
        raise RuntimeError(
            "Install GeographicLib for WGS84 inverse geodesics."
        ) from error
    result = Geodesic.WGS84.Inverse(*a, *b)
    return {"distance_metres": result["s12"], "heading_degrees": result["azi1"] % 360}


def project(coordinate, epsg):
    try:
        from pyproj import Transformer
    except ImportError as error:
        raise RuntimeError(
            "Install PROJ and pyproj for coordinate projection."
        ) from error
    if type(epsg) is not int or epsg not in (
        4326,
        3857,
        *range(32601, 32661),
        *range(32701, 32761),
    ):
        raise ValueError("Choose WGS84, Web Mercator or a WGS84 UTM zone.")
    lat, lon = coordinate
    if (
        epsg == 3857
        and abs(lat) > 85.05112878
        or epsg != 4326
        and epsg != 3857
        and not -80 <= lat <= 84
    ):
        raise ValueError("Latitude is outside the projected coordinate system.")
    x, y = Transformer.from_crs(4326, epsg, always_xy=True).transform(
        lon, lat, errcheck=True
    )
    return {"epsg": epsg, "x": x, "y": y}
