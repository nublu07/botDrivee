from services.twogis_service import reverse_geocode, geocode

_current_location = None


def set_driver_location(lon: float, lat: float):
    global _current_location
    _current_location = (lon, lat)
    return _current_location


def get_driver_location():
    return _current_location


def get_driver_address(lon: float, lat: float):
    return reverse_geocode(lon, lat)


def geocode_address(address: str):
    return geocode(address)
