from data import ORDERS
from services.twogis_service import get_route_data


def _similarity_score(order_route_km: float, current_route_km: float) -> float:
    """Степень схожести двух маршрутов по расстоянию (0.0..1.0)."""
    if order_route_km <= 0 or current_route_km <= 0:
        return 0.0
    diff = abs(order_route_km - current_route_km)
    max_d = max(order_route_km, current_route_km)
    return max(0.0, 1.0 - diff / max_d)


def calculate_dynamic_price(pickup: str, dropoff: str, car_model: str = "Toyota Camry 2020") -> dict:
    """
    Рассчитать динамическую цену на основе схожих по маршруту и расстоянию заказов.

    Цена образуется как средневзвешенная цена заказов с близким расстоянием
    плюс коэффициент спроса (трафик) и расход топлива.
    """
    route = get_route_data(pickup, dropoff)
    dist = route.get("distance")
    if dist is None:
        return {"price": None, "error": "Не удалось определить расстояние маршрута"}

    traffic_score = route.get("traffic_score", 1.0)

    # Находим схожие заказы по расстоянию
    similar = []
    for order in ORDERS:
        order_route = get_route_data(order["pickup"], order["dropoff"])
        order_dist = order_route.get("distance")
        if order_dist is None:
            continue
        sim = _similarity_score(order_dist, dist)
        if sim >= 0.6:  # порог схожести 60%
            similar.append({
                "order": order,
                "similarity": sim,
                "price_per_km": order["price"] / order_dist if order_dist else 0,
            })

    if not similar:
        # Fallback: базовая ставка по расстоянию
        base_rate = 15  # ₽/км
        price = round(dist * base_rate * traffic_score, 2)
        return {
            "price": price,
            "distance": dist,
            "traffic_score": traffic_score,
            "method": "fallback_base_rate",
            "similar_orders_count": 0,
        }

    # Взвешенная средняя цена за 1 км по схожим заказам
    total_weight = sum(s["similarity"] for s in similar)
    weighted_price_per_km = sum(s["price_per_km"] * s["similarity"] for s in similar) / total_weight

    base_price = weighted_price_per_km * dist
    # Коэффициент трафика удорожает поездку
    price = round(base_price * traffic_score, 2)

    return {
        "price": price,
        "distance": dist,
        "traffic_score": traffic_score,
        "method": "similar_orders",
        "similar_orders_count": len(similar),
        "weighted_price_per_km": round(weighted_price_per_km, 2),
    }