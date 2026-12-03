import json
import re
import requests

from config import (
    OLLAMA_FALLBACK_MODEL,
    OLLAMA_MODEL,
    OLLAMA_URL,
    OPENROUTER_KEY,
    OPENROUTER_MODEL,
    OPENROUTER_URL,
)

SYSTEM_VOICE = (
    "Диспетчер такси botDrivee в Якутске. Верни только JSON: "
    '{"action":"best_order|order_by_route|price_estimate|list_orders|set_location|current_location|map_traffic|map_normal|set_car|unknown",'
    '"pickup":"","dropoff":"","address":"","car":"","reply":"коротко по-русски"}. '
    "best_order — подобрать заказ без названных адресов. "
    "order_by_route — просят заказ с одного адреса до другого, заполни pickup и dropoff. "
    "price_estimate — цена поездки, заполни pickup и dropoff. "
    "list_orders — показать список. "
    "set_location — назвали адрес, где находится человек. "
    "current_location — просят определить точку по GPS. "
    "map_traffic — показать пробки. map_normal — обычная карта. "
    "set_car — назвали марку или модель, запиши её в car. "
    "Опирайся на список заказов ниже, не выдумывай новые."
)


def _messages(prompt, system_prompt):
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    return messages


def _openrouter(messages):
    resp = requests.post(
        OPENROUTER_URL,
        headers={
            "Authorization": f"Bearer {OPENROUTER_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://127.0.0.1:8000",
            "X-Title": "botDrivee",
        },
        json={
            "model": OPENROUTER_MODEL,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 160,
        },
        timeout=8,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _ollama(messages, model):
    resp = requests.post(
        OLLAMA_URL,
        json={
            "model": model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": 160},
        },
        timeout=20,
    )
    resp.raise_for_status()
    body = resp.json()
    return (body.get("message") or {}).get("content") or ""


def call_deepseek(prompt: str, system_prompt: str | None = None) -> str:
    messages = _messages(prompt, system_prompt)
    if OPENROUTER_KEY.startswith("sk-or-"):
        try:
            text = _openrouter(messages)
            if text:
                return text
        except Exception:
            pass
    for model in (OLLAMA_MODEL, OLLAMA_FALLBACK_MODEL):
        try:
            text = _ollama(messages, model)
            if text:
                return text
        except Exception:
            continue
    return ""


def parse_voice_intent(text: str) -> dict:
    from data import ORDERS
    orders = "\n".join(
        f"{o['id']}|{o['pickup']} -> {o['dropoff']}|{o['price']}" for o in ORDERS
    )
    raw = call_deepseek(text, SYSTEM_VOICE + "\nЗаказы id|откуда -> куда|цена:\n" + orders)
    empty = {
        "action": "unknown",
        "pickup": "",
        "dropoff": "",
        "address": "",
        "car": "",
        "reply": "",
    }
    match = re.search(r"\{.*\}", raw or "", re.S)
    if not match:
        empty["reply"] = (raw or "Не понял запрос.").strip()[:400]
        return empty
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        empty["reply"] = raw.strip()[:400]
        return empty
    return {
        "action": data.get("action") or "unknown",
        "pickup": data.get("pickup") or "",
        "dropoff": data.get("dropoff") or "",
        "address": data.get("address") or "",
        "car": data.get("car") or "",
        "reply": data.get("reply") or "",
    }
