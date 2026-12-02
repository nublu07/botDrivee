import math
import os
import json
import requests

API_KEY = "1b17b86f-9241-4640-a1f4-ac199467aae6"

GEOCODE_URL = "https://catalog.api.2gis.com/3.0/items/geocode"
ROUTING_URL = "https://routing.api.2gis.com/routing/7.0.0/global"

# Persistent cache on disk so 2GIS API requests are not repeated after server restarts.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(os.path.dirname(BASE_DIR), "cache")
os.makedirs(CACHE_DIR, exist_ok=True)
CACHE_FILE = os.path.join(CACHE_DIR, "geocode_cache.json")

_geocode_cache = {}   # address -> [lon, lat] | None
_route_cache = {}     # "start|||end" -> route dict
_reverse_cache = {}   # "lon,lat" -> address string | None


def _load_disk_cache():
    """Load caches from disk (survives server restarts, saves API calls)."""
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
    """Persist caches to disk."""
    try:
        data = {
            "geocode": _geocode_cache,
            "route": _route_cache,
            "reverse": _reverse_cache,
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# Load caches on module import.
_load_disk_cache()


def geocode(address: str):
    """Return (lon, lat) for an address using 2GIS Geocoder, with persistent cache."""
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
            _save_disk_cache()
            return None
        point = items[0].get("point", {})
        coords = (point.get("lon"), point.get("lat"))
        if None in coords:
            coords = None
        _geocode_cache[address] = coords
        _save_disk_cache()
        return coords
    except Exception:
        _geocode_cache[address] = None
        _save_disk_cache()
        return None


def reverse_geocode(lon: float, lat: float):
    """Возвращает человекочитаемый адрес для координат через 2GIS Geocoder API.

    Обратное геокодирование: координаты (lon, lat) → строка адреса
    (например, «Якутск, проспект Ленина, 1»). Результаты кэшируются на диск.
    """
    cache_key = f"{lon:.6f},{lat:.6f}"
    if cache_key in _reverse_cache:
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
            _reverse_cache[cache_key] = None
            _save_disk_cache()
            return None
        address = items[0].get("full_address_name") or items[0].get("address_name")
        _reverse_cache[cache_key] = address
        _save_disk_cache()
        return address
    except Exception:
        _reverse_cache[cache_key] = None
        _save_disk_cache()
        return None


def _haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _collect_linestring_selections(obj, out=None):
    """Собирает все строки 'selection' с LINESTRING-геометрией из ответа 2GIS Routing API.

    Рекурсивно обходит словарь/список ответа и собирает значения ключа 'selection',
    которые содержат LINESTRING (геометрия манёвра в формате lon lat).
    """
    if out is None:
        out = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "selection" and isinstance(value, str) and "LINESTRING" in value.upper():
                out.append(value)
            else:
                _collect_linestring_selections(value, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_linestring_selections(item, out)
    return out


def _parse_linestring(text):
    """Разбирает 'LINESTRING(lon lat, lon lat, ...)' в список пар (lon, lat)."""
    start = text.find("(")
    end = text.rfind(")")
    if start == -1 or end == -1 or end <= start:
        return []
    points = []
    for part in text[start + 1:end].split(","):
        part = part.strip()
        if not part:
            continue
        xy = part.split()
        if len(xy) >= 2:
            try:
                points.append((float(xy[0]), float(xy[1])))
            except ValueError:
                continue
    return points


def _route_traffic_score(distance_km: float, duration_min: float) -> float:
    """Рассчитывает коэффициент загруженности дороги как отношение
    фактического времени в пути к времени в режиме свободного движения (50 км/ч).
    1.0 = нет пробок, чем выше — тем сильнее загружена дорога."""
    free_flow_min = (distance_km / 50.0) * 60.0 if distance_km else 1.0
    score = duration_min / free_flow_min if free_flow_min else 1.0
    return max(1.0, min(score, 3.0))


def _extract_route_coords(route) -> list:
    """Извлекает геометрию маршрута (точки по дорогам) из ответа 2GIS Routing API.

    2GIS (output=detailed) возвращает геометрию каждого манёвра в виде
    строк 'selection' формата LINESTRING(lon lat, ...). Собираем все такие
    строки, чтобы линия маршрута шла по реальным дорогам от точки подачи
    до точки завершения.
    """
    route_coords = []
    for ls in _collect_linestring_selections(route):
        for lon, lat in _parse_linestring(ls):
            route_coords.append({"lon": lon, "lat": lat})
    # Убираем дубликаты точек на стыках манёвров, чтобы линия была ровной
    deduped = []
    for c in route_coords:
        if not deduped or deduped[-1]["lon"] != c["lon"] or deduped[-1]["lat"] != c["lat"]:
            deduped.append(c)
    return deduped


def get_route_data(start_address: str, end_address: str):
    """Return distance (km), duration (min) and traffic factor from 2GIS Routing API.

    Запрашивает маршрут у 2GIS с учётом текущей загруженности дорог (трафик).
    Из всех возвращённых альтернатив выбирает оптимальный — с наименьшим
    коэффициентом загруженности (traffic_score), чтобы линия маршрута строилась
    по наименее загруженным дорогам.
    """
    cache_key = f"{start_address}|||{end_address}"
    if cache_key in _route_cache:
        return _route_cache[cache_key]

    start = geocode(start_address)
    end = geocode(end_address)
    if not start or not end:
        result = {"distance": None, "duration": None, "traffic_score": 1.0}
        _route_cache[cache_key] = result
        _save_disk_cache()
        return result

    try:
        body = {
            "points": [
                {"type": "stop", "lon": start[0], "lat": start[1]},
                {"type": "stop", "lon": end[0], "lat": end[1]},
            ],
            "transport": "driving",
            "output": "detailed",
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

        # Выбираем оптимальный маршрут из альтернатив с учётом загруженности дорог.
        best_route = None
        best_score = float("inf")
        best_result = None
        for route in routes:
            distance_km = route.get("total_distance", 0) / 1000.0
            duration_min = route.get("total_duration", 0) / 60.0
            traffic_score = _route_traffic_score(distance_km, duration_min)
            if traffic_score < best_score:
                best_score = traffic_score
                best_route = route
                best_result = {
                    "distance": distance_km,
                    "duration": duration_min,
                    "traffic_score": traffic_score,
                    "start": {"lon": start[0], "lat": start[1]},
                    "end": {"lon": end[0], "lat": end[1]},
                    "start_address": reverse_geocode(start[0], start[1]),
                    "end_address": reverse_geocode(end[0], end[1]),
                    "route_coords": _extract_route_coords(route),
                }

        result = best_result
    except Exception:
        # Fallback to straight-line distance
        distance_km = _haversine_km(start[0], start[1], end[0], end[1])
        result = {
            "distance": distance_km,
            "duration": (distance_km / 40.0) * 60.0,
            "traffic_score": 1.0,
            "start": {"lon": start[0], "lat": start[1]},
            "end": {"lon": end[0], "lat": end[1]},
            "start_address": reverse_geocode(start[0], start[1]),
            "end_address": reverse_geocode(end[0], end[1]),
        }

    _route_cache[cache_key] = result
    _save_disk_cache()
    return result