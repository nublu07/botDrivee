import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# Standard library and third-party modules must not pollute the project cache
sys.dont_write_bytecode = True

import sqlite3
import requests

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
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

@app.on_event("startup")
def on_startup():
    database.init_db()

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.post("/api/button")
async def button_action(action: str):
    if action == "best_order":
        res = logic.get_best_order("Toyota Camry 2020")
        return {"status": "success", "data": res}
    if action == "list_orders":
        orders = database.get_orders()
        return {"status": "success", "data": orders}
    if action == "price_estimate":
        res = logic.get_estimated_price("Point A")
        return {"status": "success", "data": {"price": res}}

    return {"status": "error", "data": "Unknown action"}

if __name__ == "__main__":
    import uvicorn
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
