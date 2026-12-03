import math
import os
import json
import re
import requests

from config import TWOGIS_KEY, CACHE_DIR

API_KEY = TWOGIS_KEY
GEOCODE_URL = "https://catalog.api.2gis.com/3.0/items/geocode"
ROUTING_URL = "https://routing.api.2gis.com/routing/7.0.0/global"

os.makedirs(CACHE_DIR, exist_ok=True)
CACHE_FILE = os.path.join(CACHE_DIR, "geocode_cache.json")

_geocode_cache = {}
_route_cache = {}
_reverse_cache = {}

_WKT_PAIR = re.compile(r"([-+]?\d+(?:\.\d+)?)\s+([-+]?\d+(?:\.\d+)?)")


def _load_disk_cache():
    global _geocode_cache, _route_cache, _reverse_cache
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            _geocode_cache = data.get("geocode", {})
            _route_cache = data.get("route", {})
            _reverse_cache = data.get("reverse", {})
    except Exception:
        _geocode_cache = {}
        _route_cache = {}
        _reverse_cache = {}


def _save_disk_cache():
    try:
        data = {"geocode": _geocode_cache, "route": _route_cache, "reverse": _reverse_cache}
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass


_load_disk_cache()


def _in_yakutsk(lon, lat):
    return lon is not None and lat is not None and 129.2 < lon < 130.2 and 61.85 < lat < 62.25


def geocode(address: str):
    if not address:
        return None
    if address in _geocode_cache:
        stored = _geocode_cache[address]
        if not stored:
            return None
        coords = tuple(stored) if isinstance(stored, list) else stored
        if _in_yakutsk(coords[0], coords[1]):
            return coords
        _geocode_cache.pop(address, None)
    try:
        resp = requests.get(
            GEOCODE_URL,
            params={"q": address, "fields": "items.point,items.type", "key": API_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json().get("result", {}).get("items", [])
        for item in items:
            if item.get("type") == "adm_div":
                continue
            point = item.get("point") or {}
            coords = (point.get("lon"), point.get("lat"))
            if not _in_yakutsk(coords[0], coords[1]):
                continue
            _geocode_cache[address] = coords
            _save_disk_cache()
            return coords
        _geocode_cache[address] = None
        return None
    except Exception:
        return None


def reverse_geocode(lon: float, lat: float):
    cache_key = f"{lon:.5f},{lat:.5f}"
    if cache_key in _reverse_cache and _reverse_cache[cache_key]:
        return _reverse_cache[cache_key]
    try:
        resp = requests.get(
            GEOCODE_URL,
            params={
                "lon": lon,
                "lat": lat,
                "fields": "items.full_address_name,items.address_name",
                "key": API_KEY,
            },
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json().get("result", {}).get("items", [])
        if not items:
            return None
        address = items[0].get("full_address_name") or items[0].get("address_name")
        _reverse_cache[cache_key] = address
        _save_disk_cache()
        return address
    except Exception:
        return None


def _haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _route_traffic_score(distance_km, duration_min):
    free_flow_min = (distance_km / 50.0) * 60.0 if distance_km else 1.0
    score = duration_min / free_flow_min if free_flow_min else 1.0
    return max(1.0, min(score, 3.0))


def _parse_wkt(wkt: str):
    coords = []
    if not wkt:
        return coords
    for lon, lat in _WKT_PAIR.findall(wkt):
        coords.append({"lon": float(lon), "lat": float(lat)})
    return coords


def _extract_route_coords(route: dict):
    coords = []
    for maneuver in route.get("maneuvers") or []:
        path = maneuver.get("outcoming_path") or {}
        for geom in path.get("geometry") or []:
            wkt = geom.get("selection") or geom.get("z") or ""
            if isinstance(wkt, str):
                parsed = _parse_wkt(wkt)
                if parsed:
                    coords.extend(parsed)
    if not coords:
        for item in route.get("geometry") or []:
            if isinstance(item, dict):
                coords.extend(_parse_wkt(item.get("selection") or ""))
            elif isinstance(item, str):
                coords.extend(_parse_wkt(item))
    return coords


def _empty_route():
    return {
        "distance": None,
        "duration": None,
        "traffic_score": 1.0,
        "start": None,
        "end": None,
        "start_address": None,
        "end_address": None,
        "route_coords": [],
        "approach_coords": [],
        "driver": None,
        "pickup": None,
        "dropoff": None,
        "provider": None,
    }


def _fallback_line(points):
    distance = 0.0
    for i in range(len(points) - 1):
        distance += _haversine_km(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
    coords = [{"lon": p[0], "lat": p[1]} for p in points]
    start, end = points[0], points[-1]
    return {
        "distance": distance,
        "duration": (distance / 40.0) * 60.0,
        "traffic_score": 1.0,
        "start": {"lon": start[0], "lat": start[1]},
        "end": {"lon": end[0], "lat": end[1]},
        "start_address": reverse_geocode(start[0], start[1]),
        "end_address": reverse_geocode(end[0], end[1]),
        "route_coords": coords,
        "approach_coords": [],
        "driver": None,
        "pickup": {"lon": start[0], "lat": start[1]},
        "dropoff": {"lon": end[0], "lat": end[1]},
        "provider": "straight",
    }


def _request_route_2gis(points):
    body = {
        "points": [{"type": "stop", "lon": p[0], "lat": p[1]} for p in points],
        "transport": "driving",
        "route_mode": "fastest",
        "traffic_mode": "jam",
        "output": "detailed",
        "locale": "ru",
    }
    resp = requests.post(ROUTING_URL, params={"key": API_KEY}, json=body, timeout=20)
    resp.raise_for_status()
    routes = resp.json().get("result", [])
    if not routes:
        raise ValueError("no routes")

    best = None
    best_score = float("inf")
    for route in routes:
        distance_km = route.get("total_distance", 0) / 1000.0
        duration_min = route.get("total_duration", 0) / 60.0
        traffic_score = _route_traffic_score(distance_km, duration_min)
        if traffic_score < best_score:
            best_score = traffic_score
            best = {
                "distance": distance_km,
                "duration": duration_min,
                "traffic_score": traffic_score,
                "coords": _extract_route_coords(route),
            }
    if not best:
        raise ValueError("no routes")
    return best


def _request_route_osrm(points):
    path = ";".join(f"{p[0]},{p[1]}" for p in points)
    resp = requests.get(
        f"https://router.project-osrm.org/route/v1/driving/{path}",
        params={"overview": "full", "geometries": "geojson"},
        timeout=15,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise ValueError("osrm failed")
    route = payload["routes"][0]
    coords = [{"lon": c[0], "lat": c[1]} for c in route["geometry"]["coordinates"]]
    distance_km = route.get("distance", 0) / 1000.0
    duration_min = route.get("duration", 0) / 60.0
    return {
        "distance": distance_km,
        "duration": duration_min,
        "traffic_score": _route_traffic_score(distance_km, duration_min),
        "coords": coords,
    }


def _request_route(points):
    try:
        found = _request_route_2gis(points)
        found["provider"] = "2gis"
        return found
    except Exception:
        found = _request_route_osrm(points)
        found["provider"] = "osrm"
        return found


def _split_approach(coords, pickup):
    if not coords or not pickup:
        return [], coords
    nearest_i = 0
    nearest_d = float("inf")
    for i, c in enumerate(coords):
        d = _haversine_km(c["lon"], c["lat"], pickup[0], pickup[1])
        if d < nearest_d:
            nearest_d = d
            nearest_i = i
    if nearest_i <= 1:
        return [], coords
    return coords[: nearest_i + 1], coords[nearest_i:]


def get_route_by_points(points, labels=None):
    if not points or len(points) < 2:
        return _empty_route()
    labels = labels or {}
    cache_key = "|".join(f"{p[0]:.5f},{p[1]:.5f}" for p in points)
    cached = _route_cache.get(cache_key)
    if cached and cached.get("distance") is not None:
        return cached

    start, end = points[0], points[-1]
    pickup = points[-2] if len(points) >= 3 else points[0]
    dropoff = points[-1]
    driver = points[0] if len(points) >= 3 else None

    try:
        best = _request_route(points)
        coords = best["coords"] or [{"lon": p[0], "lat": p[1]} for p in points]
        approach, trip = ([], coords)
        if driver:
            approach, trip = _split_approach(coords, pickup)
            if not trip:
                trip = coords
        result = {
            "distance": best["distance"],
            "duration": best["duration"],
            "traffic_score": best["traffic_score"],
            "start": {"lon": start[0], "lat": start[1]},
            "end": {"lon": end[0], "lat": end[1]},
            "start_address": labels.get("start") or reverse_geocode(start[0], start[1]),
            "end_address": labels.get("end") or reverse_geocode(end[0], end[1]),
            "route_coords": trip,
            "approach_coords": approach,
            "driver": {"lon": driver[0], "lat": driver[1]} if driver else None,
            "pickup": {"lon": pickup[0], "lat": pickup[1]},
            "dropoff": {"lon": dropoff[0], "lat": dropoff[1]},
            "provider": best.get("provider"),
        }
    except Exception:
        result = _fallback_line(points)
        result["driver"] = {"lon": driver[0], "lat": driver[1]} if driver else None
        result["pickup"] = {"lon": pickup[0], "lat": pickup[1]}
        result["dropoff"] = {"lon": dropoff[0], "lat": dropoff[1]}
        if driver:
            result["approach_coords"] = [
                {"lon": driver[0], "lat": driver[1]},
                {"lon": pickup[0], "lat": pickup[1]},
            ]
            result["route_coords"] = [
                {"lon": pickup[0], "lat": pickup[1]},
                {"lon": dropoff[0], "lat": dropoff[1]},
            ]
        return result

    _route_cache[cache_key] = result
    _save_disk_cache()
    return result


def get_route_data(start_address: str, end_address: str, driver_lon=None, driver_lat=None):
    start = geocode(start_address)
    end = geocode(end_address)
    if not start or not end:
        return _empty_route()

    points = [start, end]
    if driver_lon is not None and driver_lat is not None:
        points = [(driver_lon, driver_lat), start, end]

    result = get_route_by_points(
        points,
        labels={"start": start_address, "end": end_address},
    )
    result["start_address"] = start_address
    result["end_address"] = end_address
    result["pickup"] = {"lon": start[0], "lat": start[1]}
    result["dropoff"] = {"lon": end[0], "lat": end[1]}
    return result


