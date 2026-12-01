from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import logic
import os

app = FastAPI()
templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.post("/api/button")
async def button_action(action: str):
    if action == "best_order":
        res = logic.get_best_order("Toyota Camry 2020")
        return {"status": "success", "data": str(res)}
    if action == "price_estimate":
        res = logic.get_estimated_price("Point A")
        return {"status": "success", "data": str(res)}

    return {"status": "error", "data": "Unknown action"}

if __name__ == "__main__":
    import uvicorn
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
