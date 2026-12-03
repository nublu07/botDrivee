import re

from data import ORDERS
from services.fuel_service import estimate_fuel, get_car, resolve_car
from services.location_service import get_driver_location, set_driver_location
from services.price_service import calculate_dynamic_price
from services.twogis_service import geocode, get_route_data


def _haversine_km(lon1, lat1, lon2, lat2):
    import math
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def get_best_order(car_model: str = "", driver_lon: float | None = None, driver_lat: float | None = None):
    if car_model:
        resolve_car(car_model)
    best = None
    max_net = -float("inf")
    driver_loc = (
        (driver_lon, driver_lat)
        if driver_lon is not None and driver_lat is not None
        else get_driver_location()
    )

    for order in ORDERS:
        start = geocode(order["pickup"])
        end = geocode(order["dropoff"])
        if not start or not end:
            continue
        trip_km = _haversine_km(start[0], start[1], end[0], end[1])
        if trip_km <= 0:
            continue
        approach_km = 0.0
        if driver_loc:
            approach_km = _haversine_km(driver_loc[0], driver_loc[1], start[0], start[1])
        fuel = estimate_fuel(approach_km + trip_km, 1.0)
        net = order["price"] - fuel["rub"]
        if net > max_net:
            max_net = net
            best = {"order": order, "net": net}

    if not best:
        return None

    return _pack_order(best["order"], driver_loc)


def _locate(address: str):
    point = geocode(address)
    if point:
        return point
    simpler = re.sub(r",?\s*(строение|корпус|ст\.?)\s*\d+", "", address, flags=re.I).strip(" ,")
    if simpler != address:
        return geocode(simpler)
    return None


def find_order_for_route(pickup: str, dropoff: str, car_model: str = "", driver_lon=None, driver_lat=None):
    if car_model:
        resolve_car(car_model)
    driver_loc = (
        (driver_lon, driver_lat)
        if driver_lon is not None and driver_lat is not None
        else get_driver_location()
    )
    want_start = _locate(pickup)
    want_end = _locate(dropoff)
    if not want_start or not want_end:
        return None

    best_fit = None
    for order in ORDERS:
        start = geocode(order["pickup"])
        end = geocode(order["dropoff"])
        if not start or not end:
            continue
        gap_start = _haversine_km(want_start[0], want_start[1], start[0], start[1])
        gap_end = _haversine_km(want_end[0], want_end[1], end[0], end[1])
        if gap_start <= 1.5 and gap_end <= 1.5:
            approach = 0.0
            if driver_loc:
                approach = _haversine_km(driver_loc[0], driver_loc[1], start[0], start[1])
            trip = _haversine_km(start[0], start[1], end[0], end[1])
            net = order["price"] - estimate_fuel(approach + trip, 1.0)["rub"]
            if best_fit is None or net > best_fit[0]:
                best_fit = (net, order)

    if best_fit:
        result = _pack_order(best_fit[1], driver_loc)
        result["asked_pickup"] = pickup
        result["asked_dropoff"] = dropoff
        result["custom_route"] = False
        return result

    route = get_route_data(
        pickup,
        dropoff,
        driver_lon=driver_loc[0] if driver_loc else None,
        driver_lat=driver_loc[1] if driver_loc else None,
    )
    distance = route.get("distance")
    if not distance:
        distance = _haversine_km(want_start[0], want_start[1], want_end[0], want_end[1])
        if driver_loc:
            distance += _haversine_km(driver_loc[0], driver_loc[1], want_start[0], want_start[1])
    quote = calculate_dynamic_price(pickup, dropoff)
    fuel = estimate_fuel(distance, route.get("traffic_score") or 1.0)
    car = get_car()
    price = quote.get("price")
    if price is None:
        price = round(200 + distance * 10.5 / 100 * 76)
    return {
        "id": None,
        "pickup": pickup,
        "dropoff": dropoff,
        "price": price,
        "net": round(price - fuel["rub"], 2),
        "fuel_liters": fuel["liters"],
        "fuel_rub": fuel["rub"],
        "fuel_km": fuel["km"],
        "car_title": car["title"],
        "car_year": car["year"],
        "route": route,
        "asked_pickup": pickup,
        "asked_dropoff": dropoff,
        "custom_route": True,
    }


def _pack_order(order, driver_loc):
    route = get_route_data(
        order["pickup"],
        order["dropoff"],
        driver_lon=driver_loc[0] if driver_loc else None,
        driver_lat=driver_loc[1] if driver_loc else None,
    )
    distance = route.get("distance")
    if not distance:
        start = geocode(order["pickup"])
        end = geocode(order["dropoff"])
        distance = _haversine_km(start[0], start[1], end[0], end[1]) if start and end else 0
        if driver_loc and start:
            distance += _haversine_km(driver_loc[0], driver_loc[1], start[0], start[1])
    fuel = estimate_fuel(distance, route.get("traffic_score") or 1.0)
    car = get_car()
    result = dict(order)
    result["net"] = round(order["price"] - fuel["rub"], 2)
    result["fuel_liters"] = fuel["liters"]
    result["fuel_rub"] = fuel["rub"]
    result["fuel_km"] = fuel["km"]
    result["car_title"] = car["title"]
    result["car_year"] = car["year"]
    result["route"] = route
    result["custom_route"] = False
    return result


def get_estimated_price(pickup_point: str, dropoff_point: str = None):
    if not dropoff_point:
        return 450.0
    return calculate_dynamic_price(pickup_point, dropoff_point).get("price", 450.0)


def get_estimated_price_detailed(pickup_point: str, dropoff_point: str):
    return calculate_dynamic_price(pickup_point, dropoff_point)


def set_driver_location_api(lon: float, lat: float):
    return set_driver_location(lon, lat)
