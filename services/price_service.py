from data import ORDERS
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


def _similarity_score(order_km: float, current_km: float) -> float:
    if order_km <= 0 or current_km <= 0:
        return 0.0
    return max(0.0, 1.0 - abs(order_km - current_km) / max(order_km, current_km))


def calculate_dynamic_price(pickup: str, dropoff: str) -> dict:
    route = get_route_data(pickup, dropoff)
    dist = route.get("distance")
    if dist is None:
        return {"price": None, "error": "Не удалось посчитать расстояние", "route": route}

    traffic_score = route.get("traffic_score", 1.0)
    similar = []
    for order in ORDERS:
        start = geocode(order["pickup"])
        end = geocode(order["dropoff"])
        if not start or not end:
            continue
        order_dist = _haversine_km(start[0], start[1], end[0], end[1])
        if order_dist <= 0:
            continue
        sim = _similarity_score(order_dist, dist)
        if sim >= 0.5:
            similar.append({
                "similarity": sim,
                "price_per_km": order["price"] / order_dist,
            })

    if not similar:
        price = round(dist * 15 * traffic_score, 2)
        return {
            "price": price,
            "distance": dist,
            "traffic_score": traffic_score,
            "method": "base_rate",
            "similar_orders_count": 0,
            "route": route,
        }

    rates = [s["price_per_km"] for s in similar if s["price_per_km"] > 0]
    min_rate = min(rates)
    total_weight = sum(s["similarity"] for s in similar)
    weighted = sum(s["price_per_km"] * s["similarity"] for s in similar) / total_weight
    price = round(min_rate * dist * traffic_score, 2)

    return {
        "price": price,
        "distance": dist,
        "traffic_score": traffic_score,
        "method": "similar_orders",
        "similar_orders_count": len(similar),
        "weighted_price_per_km": round(weighted, 2),
        "min_price_per_km": round(min_rate, 2),
        "route": route,
    }
