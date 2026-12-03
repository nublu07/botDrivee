import os
from fastapi import FastAPI, Request, Form, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

import logic
import database
from config import CACHE_DIR, LOG_PATH, STATIC_DIR, TEMPLATES_DIR, TWOGIS_KEY
from services.voice_agent import process_voice_request, process_text_command

os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

app = FastAPI()
templates = Jinja2Templates(directory=TEMPLATES_DIR)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/cache", StaticFiles(directory=CACHE_DIR), name="cache")

database.init_db()


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse(os.path.join(STATIC_DIR, "favicon.ico"), media_type="image/x-icon")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {"map_key": TWOGIS_KEY},
    )


@app.post("/api/car")
async def api_car(query: str = Form("")):
    from services.fuel_service import resolve_car
    car = resolve_car(query)
    return {"status": "success", "data": car}


@app.post("/api/button")
async def button_action(action: str = Form(None), car: str = Form("")):
    if action == "best_order":
        driver_loc = logic.get_driver_location()
        res = logic.get_best_order(
            car,
            driver_lon=driver_loc[0] if driver_loc else None,
            driver_lat=driver_loc[1] if driver_loc else None,
        )
        if not res:
            return {"status": "error", "data": "Нет доступных заказов"}
        return {"status": "success", "data": res}
    if action == "list_orders":
        return {"status": "success", "data": database.get_orders()}
    if action == "price_estimate":
        res = logic.get_estimated_price("Point A")
        return {"status": "success", "data": {"price": res}}
    return {"status": "error", "data": "Unknown action"}


@app.post("/api/price")
async def api_price(pickup: str = Form(...), dropoff: str = Form(...)):
    result = logic.get_estimated_price_detailed(pickup, dropoff)
    return {"status": "success", "data": result}


@app.post("/api/orders")
async def api_orders():
    return {"status": "success", "data": database.get_orders()}


@app.post("/api/location")
async def api_location(lon: float = Form(...), lat: float = Form(...)):
    logic.set_driver_location_api(lon, lat)
    from services.twogis_service import reverse_geocode
    address = reverse_geocode(lon, lat)
    return {
        "status": "success",
        "location": {"lon": lon, "lat": lat},
        "address": address or "Адрес не определён",
    }


@app.post("/api/location/current")
async def api_location_current():
    loc = logic.get_driver_location()
    if not loc:
        return {"status": "no_location", "message": "Местоположение не задано"}
    from services.twogis_service import reverse_geocode
    address = reverse_geocode(loc[0], loc[1])
    return {
        "status": "success",
        "location": {"lon": loc[0], "lat": loc[1]},
        "address": address or "Адрес не определён",
    }


@app.post("/api/location/address")
async def api_location_address(address: str = Form(...)):
    from services.location_service import geocode_address, set_driver_location, get_driver_address
    coords = geocode_address(address)
    if not coords:
        return {"status": "error", "data": "Адрес не найден"}
    set_driver_location(coords[0], coords[1])
    return {
        "status": "success",
        "location": {"lon": coords[0], "lat": coords[1]},
        "address": get_driver_address(coords[0], coords[1]) or address,
    }


@app.post("/api/voice")
async def api_voice(audio_file: UploadFile = File(...), car: str = Form(""), finished_at: str = Form("")):
    if car.strip():
        from services.fuel_service import resolve_car
        resolve_car(car)
    input_path = os.path.join(CACHE_DIR, "voice_input.webm")
    with open(input_path, "wb") as f:
        f.write(await audio_file.read())
    output_path = os.path.join(CACHE_DIR, "response.mp3")
    result = await process_voice_request(input_path, output_audio=output_path, finished_at=finished_at)
    if result.get("status") == "success" and result.get("audio_file"):
        result["audio_url"] = "/cache/response.mp3"
    return {"status": result.get("status", "success"), "data": result}


@app.post("/api/voice/command")
async def api_voice_command(text: str = Form(...), car: str = Form("")):
    if car.strip():
        from services.fuel_service import resolve_car
        resolve_car(car)
    result = process_text_command(text)
    return {"status": result.get("status", "success"), "data": result}


@app.post("/api/shift/upload")
async def api_shift_upload(files: list[UploadFile] = File(...)):
    from services.shift_sim import shift
    for item in files:
        shift.save_upload(item.filename or "shift.csv", await item.read())
    ready = shift.load()
    return {"status": "success" if ready else "error", "message": shift.message}


@app.post("/api/shift/start")
async def api_shift_start():
    from services.shift_sim import shift
    result = shift.start()
    return {"status": "success" if result["ok"] else "error", "message": result["message"]}


@app.get("/api/shift/poll")
async def api_shift_poll(after: int = 0):
    from services.shift_sim import shift
    return shift.pull(after)


@app.get("/api/shift/log")
async def api_shift_log():
    if not os.path.exists(LOG_PATH):
        return {"status": "error", "message": "Лога ещё нет"}
    return FileResponse(LOG_PATH, media_type="text/csv", filename="log.csv")


if __name__ == "__main__":
    import threading
    import uvicorn
    threading.Thread(target=lambda: __import__("voice").warmup_model(), daemon=True).start()
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host=host, port=port, reload=False)
