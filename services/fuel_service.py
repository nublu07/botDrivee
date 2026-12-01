from data import CAR_MODELS

def get_fuel_consumption(model_name: str, distance: float, traffic_factor: float) -> float:
    base_consumption = CAR_MODELS.get(model_name, {}).get("fuel_avg", 10.0)
    return base_consumption * (distance / 100) * traffic_factor
