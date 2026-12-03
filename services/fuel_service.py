import re

from config import FUEL_PRICE_RUB

_car = {
    "query": "",
    "title": "Toyota Camry",
    "year": 2020,
    "fuel_l_100": 10.5,
}

_cache = {}

_KNOWN = (
    ("camry", "камри", "Toyota Camry", 2020, 10.5),
    ("solaris", "солярис", "Hyundai Solaris", 2021, 8.2),
    ("kia rio", "рио", "Kia Rio", 2022, 7.8),
    ("polo", "поло", "Volkswagen Polo", 2020, 8.5),
    ("vesta", "веста", "Lada Vesta", 2023, 9.0),
    ("granta", "гранта", "Lada Granta", 2022, 9.2),
    ("logan", "логан", "Renault Logan", 2019, 8.4),
    ("rapid", "рапид", "Skoda Rapid", 2021, 7.9),
    ("octavia", "октавия", "Skoda Octavia", 2019, 8.1),
    ("creta", "крета", "Hyundai Creta", 2021, 9.4),
    ("sportage", "спортейдж", "Kia Sportage", 2020, 10.2),
    ("rav4", "рав 4", "рав4", "Toyota RAV4", 2019, 9.8),
)


def get_car():
    return dict(_car)


def _store(query, title, year, fuel_l_100):
    global _car
    saved = {
        "query": query,
        "title": title,
        "year": int(year),
        "fuel_l_100": float(fuel_l_100),
    }
    _car = saved
    if query:
        _cache[query.lower()] = saved
    return dict(saved)


def _year_from(query, default_year, title):
    found = re.search(r"(19|20)\d{2}", query or "")
    year = int(found.group(0)) if found else int(default_year)
    if found and str(default_year) in title:
        title = title.replace(str(default_year), str(year), 1)
    elif found and str(year) not in title:
        title = f"{title} {year}"
    return title, year


def _from_known(query):
    low = query.lower()
    for row in _KNOWN:
        *aliases, title, year, fuel = row
        if any(alias in low for alias in aliases):
            title, year = _year_from(query, year, title)
            return _store(query, title, year, fuel)
    return None


def _from_model(query):
    from services.deepseek_service import call_deepseek
    import json

    raw = call_deepseek(
        query,
        "По названию автомобиля верни только JSON: "
        '{"title":"марка и модель","year":2020,"fuel_l_100":8.5}. '
        "year — год, если он назван, иначе типичный год этой модели. "
        "fuel_l_100 — городской расход бензина, литры на 100 км.",
    )
    match = re.search(r"\{.*\}", raw or "", re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    title = (data.get("title") or query).strip()
    try:
        year = int(data.get("year") or 2020)
    except (TypeError, ValueError):
        year = 2020
    try:
        fuel = float(data.get("fuel_l_100") or 9)
    except (TypeError, ValueError):
        fuel = 9.0
    fuel = min(max(fuel, 4.0), 25.0)
    return _store(query, title, year, fuel)


def resolve_car(query: str):
    query = (query or "").strip()
    if not query:
        return get_car()
    cached = _cache.get(query.lower())
    if cached:
        global _car
        _car = dict(cached)
        return get_car()
    known = _from_known(query)
    if known:
        return known
    try:
        found = _from_model(query)
    except Exception:
        found = None
    if found:
        return found
    return _store(query, query, 2020, 9.0)


def estimate_fuel(km: float, traffic: float = 1.0):
    km = max(float(km or 0), 0)
    traffic = max(float(traffic or 1), 1)
    liters = _car["fuel_l_100"] * (km / 100.0) * traffic
    rub = liters * FUEL_PRICE_RUB
    return {
        "liters": round(liters, 2),
        "rub": round(rub),
        "km": round(km, 2),
        "title": _car["title"],
        "year": _car["year"],
        "fuel_l_100": _car["fuel_l_100"],
    }
