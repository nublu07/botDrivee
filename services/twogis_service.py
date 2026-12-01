import math
import requests

API_KEY = "1b17b86f-9241-4640-a1f4-ac199467aae6"

GEOCODE_URL = "https://catalog.api.2gis.com/3.0/items/geocode"
ROUTING_URL = "https://routing.api.2gis.com/routing/7.0.0/global"

_geocode_cache = {}
_route_cache = {}


def geocode(address: str):
    """Return (lon, lat) for an address using 2GIS Geocoder, with in-memory cache."""
    if address in _geocode_cache:
        return _geocode_cache[address]
    try:
        resp = requests.get(
            GEOCODE_URL,
            params={"q": address, "fields": "items.point", "key": API_KEY},
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json().get("result", {}).get("items", [])
        if not items:
            _geocode_cache[address] = None
            return None
        point = items[0].get("point", {})
        coords = (point.get("lon"), point.get("lat"))
        if None in coords:
            coords = None
        _geocode_cache[address] = coords
        return coords
    except Exception:
        _geocode_cache[address] = None
        return None


def _haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def get_route_data(start_address: str, end_address: str):
    """Return distance (km), duration (min) and traffic factor from 2GIS Routing API."""
    cache_key = (start_address, end_address)
    if cache_key in _route_cache:
        return _route_cache[cache_key]

    start = geocode(start_address)
    end = geocode(end_address)
    if not start or not end:
        result = {"distance": None, "duration": None, "traffic_score": 1.0}
        _route_cache[cache_key] = result
        return result

    try:
        body = {
            "points": [
                {"type": "point", "lon": start[0], "lat": start[1]},
                {"type": "point", "lon": end[0], "lat": end[1]},
            ],
            "transport": "driving",
        }
        resp = requests.post(
            ROUTING_URL,
            params={"key": API_KEY},
            json=body,
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        routes = data.get("result", [])
        if not routes:
            raise ValueError("no routes")
        route = routes[0]
        distance_km = route.get("total_distance", 0) / 1000.0
        duration_min = route.get("total_duration", 0) / 60.0
        # traffic factor: ratio of actual duration to free-flow estimate at 50 km/h
        free_flow_min = (distance_km / 50.0) * 60.0 if distance_km else 1.0
        traffic_score = duration_min / free_flow_min if free_flow_min else 1.0
        traffic_score = max(1.0, min(traffic_score, 3.0))

        # Извлекаем геометрию маршрута (точки по дорогам) для визуализации
        route_coords = []
        paths = route.get("paths", [])
        if paths:
            # 2GIS возвращает координаты в формате [lon, lat] для каждой точки пути
            points = paths[0].get("points", [])
            for p in points:
                if isinstance(p, list) and len(p) >= 2:
                    route_coords.append({"lon": p[0], "lat": p[1]})
        elif route.get("geometry"):
            geom = route.get("geometry", {})
            coords = geom.get("coordinates", [])
            for c in coords:
                if isinstance(c, list) and len(c) >= 2:
                    route_coords.append({"lon": c[0], "lat": c[1]})

        result = {
            "distance": distance_km,
            "duration": duration_min,
            "traffic_score": traffic_score,
            "start": {"lon": start[0], "lat": start[1]},
            "end": {"lon": end[0], "lat": end[1]},
            "route_coords": route_coords,
        }
    except Exception:
        # Fallback to straight-line distance
        distance_km = _haversine_km(start[0], start[1], end[0], end[1])
        result = {
            "distance": distance_km,
            "duration": (distance_km / 40.0) * 60.0,
            "traffic_score": 1.0,
            "start": {"lon": start[0], "lat": start[1]},
            "end": {"lon": end[0], "lat": end[1]},
        }

    _route_cache[cache_key] = result
    return result