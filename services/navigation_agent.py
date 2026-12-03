from services.twogis_service import get_route_data, geocode, reverse_geocode
from services.location_service import get_driver_location, set_driver_location, get_driver_address


def get_navigation_route(start_address: str, end_address: str) -> dict:
    """Построить навигационный маршрут между двумя адресами через 2GIS."""
    route = get_route_data(start_address, end_address)
    return {
        "status": "success" if route.get("distance") else "error",
        "route": route,
    }


def track_driver_location(lon: float, lat: float) -> dict:
    """Зарегистрировать текущее местоположение таксиста и определить адрес."""
    set_driver_location(lon, lat)
    address = reverse_geocode(lon, lat)
    return {
        "status": "success",
        "location": {"lon": lon, "lat": lat},
        "address": address or "Адрес не определён",
    }


def get_current_driver_info() -> dict:
    """Получить текущую информацию о местоположении таксиста."""
    loc = get_driver_location()
    if not loc:
        return {"status": "no_location", "message": "Местоположение не задано"}
    address = get_driver_address(loc[0], loc[1])
    return {
        "status": "success",
        "location": {"lon": loc[0], "lat": loc[1]},
        "address": address or "Адрес не определён",
    }