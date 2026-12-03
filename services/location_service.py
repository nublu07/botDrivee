import os
import requests
from services.twogis_service import reverse_geocode, API_KEY

GEOCODE_URL = "https://catalog.api.2gis.com/3.0/items/geocode"

# Последнее известное местоположение таксиста (lon, lat)
_current_location = None  # type: tuple | None


def set_driver_location(lon: float, lat: float):
    """Установить текущее местоположение таксиста."""
    global _current_location
    _current_location = (lon, lat)
    return _current_location


def get_driver_location():
    """Получить текущее местоположение таксиста."""
    return _current_location


def get_driver_address(lon: float, lat: float) -> str | None:
    """Определить человекочитаемый адрес по координатам через 2GIS reverse geocode."""
    return reverse_geocode(lon, lat)


def geocode_address(address: str):
    """Определить координаты (lon, lat) по адресу через 2GIS Geocoder API."""
    from services.twogis_service import geocode
    return geocode(address)