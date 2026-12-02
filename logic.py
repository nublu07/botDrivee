from database import get_orders
from services.fuel_service import get_fuel_consumption
from services.traffic_service import get_route_data

def get_best_order(car_model: str):
    best_order = None
    max_profit = -float('inf')

    for order in get_orders():
        route = get_route_data(order["pickup"], order["dropoff"])
        dist = route.get("distance")
        if not dist:
            continue
        traffic_factor = route.get("traffic_score", 1.0)
        cost = get_fuel_consumption(car_model, dist, traffic_factor)
        profit = order["price"] - cost
        if profit > max_profit:
            max_profit = profit
            best_order = dict(order)
            best_order["route"] = route
    return best_order

def get_estimated_price(pickup_point: str):
    return 450.0

def call_llm(prompt: str):
    try:
        import requests
        response = requests.post("http://localhost:11434/api/generate",
                                  json={"model": "qwen3:27b", "prompt": prompt, "stream": False},
                                  timeout=5)
        return response.json().get("response", "Error")
    except Exception:
        return "LLM connection error"
