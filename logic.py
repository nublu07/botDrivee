from data import ORDERS
from services.fuel_service import get_fuel_consumption
from services.traffic_service import get_route_data
from services.location_service import get_driver_location, set_driver_location
from services.price_service import calculate_dynamic_price
from services.deepseek_service import call_deepseek

# Глобальное хранилище результатов голосовых запросов для фронта
LAST_VOICE_RESULT = {}


def _haversine_km(lon1, lat1, lon2, lat2):
    import math
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def get_best_order(car_model: str, driver_lon: float | None = None, driver_lat: float | None = None):
    """
    Подобрать лучший заказ для таксиста.

    Если переданы координаты водителя — учитывает расстояние до точки подачи
    (pickup) и выбирает заказ с максимальной прибылью с учётом близости к водителю.
    Если координаты не переданы — используется старая логика (только прибыль).
    """
    best_order = None
    max_score = -float("inf")
    driver_loc = (driver_lon, driver_lat) if driver_lon is not None and driver_lat is not None else get_driver_location()

    for order in ORDERS:
        route = get_route_data(order["pickup"], order["dropoff"])
        dist = route.get("distance")
        if not dist:
            continue
        traffic_factor = route.get("traffic_score", 1.0)
        cost = get_fuel_consumption(car_model, dist, traffic_factor)
        profit = order["price"] - cost

        score = profit
        if driver_loc:
            pickup_coords = geocode_order_pickup(order["pickup"])
            if pickup_coords:
                dist_to_pickup = _haversine_km(driver_loc[0], driver_loc[1], pickup_coords[0], pickup_coords[1])
                # Ближе к точке подачи = выше приоритет (вес 0.3 от прибыли)
                proximity_bonus = max(0, (10 - dist_to_pickup) / 10) * profit * 0.3
                score = profit + proximity_bonus

        if score > max_score:
            max_score = score
            best_order = dict(order)
            best_order["route"] = route
            best_order["profit"] = profit
            best_order["score"] = score

    return best_order


def geocode_order_pickup(address: str):
    """Получить координаты точки подачи заказа (кешируемый геокодер 2GIS)."""
    from services.twogis_service import geocode
    return geocode(address)


def get_estimated_price(pickup_point: str, dropoff_point: str = None):
    """
    Динамическая оценка цены на основе схожих по маршруту и расстоянию заказов.
    Если dropoff_point не передан — возвращает базовую цену 450.
    """
    if not dropoff_point:
        return 450.0
    result = calculate_dynamic_price(pickup_point, dropoff_point)
    return result.get("price", 450.0)


def get_estimated_price_detailed(pickup_point: str, dropoff_point: str):
    """Подробная динамическая оценка цены с детализацией."""
    return calculate_dynamic_price(pickup_point, dropoff_point)


def set_driver_location_api(lon: float, lat: float):
    """Установить местоположение водителя через API."""
    return set_driver_location(lon, lat)


def call_llm(prompt: str):
    """Обращение к нейросети (DeepSeek fallback при ошибке локальной LLM)."""
    try:
        import requests
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={"model": "qwen3:27b", "prompt": prompt, "stream": False},
            timeout=5,
        )
        return response.json().get("response", "Error")
    except Exception:
        # Fallback на DeepSeek API
        return call_deepseek(prompt, system_prompt="Ты помощник сервиса такси botDrivee. Отвечай по-русски кратко и по существу.")
