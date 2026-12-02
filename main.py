import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# Standard library and third-party modules must not pollute the project cache
sys.dont_write_bytecode = True

import sqlite3
import requests

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

# Cache bytecode only for the project's own modules
sys.dont_write_bytecode = False
sys.pycache_prefix = CACHE_DIR

import logic
import database

# Stop redirecting bytecode cache for any later imports
sys.pycache_prefix = None

app = FastAPI()
templates = Jinja2Templates(directory="templates")

TRAFFIC_EXPLANATION = (
    "Как высчитывается коэффициент пробок: "
    "фактическое время в пути делится на время движения в свободном потоке "
    "(дистанция ÷ 50 км/ч × 60 мин). "
    "Итоговое значение ограничивается диапазоном от 1.0 до 3.0. "
    "Чем выше коэффициент, тем сильнее загружена дорога."
)

@app.on_event("startup")
def on_startup():
    database.init_db()

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {
        "traffic_explanation": TRAFFIC_EXPLANATION,
    })

@app.post("/best-order", response_class=HTMLResponse)
async def best_order(request: Request):
    res = logic.get_best_order("Toyota Camry 2020")
    return templates.TemplateResponse(request, "best_order.html", {
        "order": res,
        "traffic_explanation": TRAFFIC_EXPLANATION,
    })

@app.post("/price-estimate", response_class=HTMLResponse)
async def price_estimate(request: Request):
    res = logic.get_estimated_price("Point A")
    return templates.TemplateResponse(request, "price_estimate.html", {
        "price": res,
    })

@app.get("/orders", response_class=HTMLResponse)
async def list_orders(request: Request):
    orders = database.get_orders()
    return templates.TemplateResponse(request, "orders.html", {
        "orders": orders,
    })

if __name__ == "__main__":
    import uvicorn
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
