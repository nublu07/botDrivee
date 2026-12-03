import os
import sys
import asyncio

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

sys.dont_write_bytecode = True

import sqlite3
import requests

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

sys.dont_write_bytecode = False
sys.pycache_prefix = CACHE_DIR

import logic
from data import ORDERS, CAR_MODELS

try:
    from services.voice_agent import process_voice_request
    VOICE_AVAILABLE = True
except Exception:
    VOICE_AVAILABLE = False

try:
    from services.navigation_agent import track_driver_location, get_current_driver_info, get_navigation_route
    NAV_AVAILABLE = True
except Exception:
    NAV_AVAILABLE = False

try:
    from services.location_service import set_driver_location, get_driver_location, geocode_address, get_driver_address
    LOC_AVAILABLE = True
except Exception:
    LOC_AVAILABLE = False

sys.pycache_prefix = None

app = FastAPI()
templates = Jinja2Templates(directory="templates")

LAST_VOICE_RESULT = {}

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.post("/api/button")
async def button_action(action: str = Form(None)):
    if action == "best_order":
        driver_loc = logic.get_driver_location()
        res = logic.get_best_order("Toyota Camry 2020",
                                   driver_lon=driver_loc[0] if driver_loc else None,
                                   driver_lat=driver_loc[1] if driver_loc else None)
        return {"status": "success", "data": res}
    if action == "list_orders":
        return {"status": "success", "data": ORDERS}
    if action == "price_estimate":
        res = logic.get_estimated_price("Point A")
        return {"status": "success", "data": {"price": res}}

    return {"status": "error", "data": "Unknown action"}


@app.post("/api/price")
async def api_price(pickup: str = Form(...), dropoff: str = Form(...)):
    """Динамическая оценка цены на основе схожих заказов."""
    result = logic.get_estimated_price_detailed(pickup, dropoff)
    return {"status": "success", "data": result}


@app.post("/api/orders")
async def api_orders():
    """Полный список заказов."""
    return {"status": "success", "data": ORDERS}


@app.post("/api/car-models")
async def api_car_models():
    """Доступные модели автомобилей."""
    return {"status": "success", "data": CAR_MODELS}


@app.post("/api/location")
async def api_location(lon: float = Form(...), lat: float = Form(...)):
    """Установить текущее местоположение таксиста (трекинг)."""
    if LOC_AVAILABLE:
        set_driver_location(lon, lat)
        try:
            from services.twogis_service import reverse_geocode
            address = reverse_geocode(lon, lat)
        except Exception:
            address = None
        return {
            "status": "success",
            "location": {"lon": lon, "lat": lat},
            "address": address or "Адрес не определён",
        }
    return {"status": "error", "data": "Location service unavailable"}


@app.post("/api/location/current")
async def api_location_current():
    """Получить текущее местоположение таксиста."""
    if LOC_AVAILABLE:
        loc = logic.get_driver_location()
        if not loc:
            return {"status": "no_location", "message": "Местоположение не задано"}
        try:
            from services.twogis_service import reverse_geocode
            address = reverse_geocode(loc[0], loc[1])
        except Exception:
            address = None
        return {
            "status": "success",
            "location": {"lon": loc[0], "lat": loc[1]},
            "address": address or "Адрес не определён",
        }
    return {"status": "error", "data": "Location service unavailable"}


@app.post("/api/geocode")
async def api_geocode(address: str = Form(...)):
    """Определить координаты по адресу (2GIS Geocoder API)."""
    if LOC_AVAILABLE:
        coords = geocode_address(address)
        return {"status": "success", "address": address, "coordinates": coords}
    return {"status": "error", "data": "Location service unavailable"}


@app.post("/api/reverse-geocode")
async def api_reverse_geocode(lon: float = Form(...), lat: float = Form(...)):
    """Определить адрес по координатам (2GIS Reverse Geocoder)."""
    if LOC_AVAILABLE:
        address = get_driver_address(lon, lat)
        return {"status": "success", "coordinates": {"lon": lon, "lat": lat}, "address": address}
    return {"status": "error", "data": "Location service unavailable"}


@app.post("/api/voice")
async def api_voice(audio_file: str = Form(...)):
    """Обработка голосового запроса: STT -> классификация -> алгоритм/DeepSeek -> TTS."""
    global LAST_VOICE_RESULT
    if not VOICE_AVAILABLE:
        return {"status": "error", "data": "Voice agent unavailable"}
    result = await process_voice_request(audio_file, output_audio="response.mp3")
    LAST_VOICE_RESULT = result
    return {"status": "success", "data": result}


@app.get("/api/voice/result")
async def api_voice_result():
    """Получить последний результат голосового запроса."""
    return {"status": "success", "data": LAST_VOICE_RESULT}


@app.post("/api/navigation/route")
async def api_navigation_route(start: str = Form(...), end: str = Form(...)):
    """Построить навигационный маршрут между двумя точками."""
    if NAV_AVAILABLE:
        result = get_navigation_route(start, end)
        return {"status": "success", "data": result}
    return {"status": "error", "data": "Navigation service unavailable"}


@app.post("/api/navigation/track")
async def api_navigation_track(lon: float = Form(...), lat: float = Form(...)):
    """Трекинг местоположения таксиста с определением адреса."""
    if NAV_AVAILABLE:
        result = track_driver_location(lon, lat)
        return {"status": "success", "data": result}
    return {"status": "error", "data": "Navigation service unavailable"}


@app.post("/api/navigation/current")
async def api_navigation_current():
    """Текущая информация о местоположении водителя."""
    if NAV_AVAILABLE:
        result = get_current_driver_info()
        return {"status": "success", "data": result}
    return {"status": "error", "data": "Navigation service unavailable"}


if __name__ == "__main__":
    import uvicorn
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
