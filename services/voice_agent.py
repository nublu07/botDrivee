import re

from services.deepseek_service import parse_voice_intent
from services.location_service import get_driver_location, set_driver_location, geocode_address

COMMANDS = {
    "подбор заказа": "best_order",
    "найти заказ": "best_order",
    "лучший заказ": "best_order",
    "подбери заказ": "best_order",
    "цена": "price_estimate",
    "стоимость": "price_estimate",
    "оценка цены": "price_estimate",
    "сколько стоит": "price_estimate",
    "список заказов": "list_orders",
    "заказы": "list_orders",
    "моя локация": "current_location",
    "где я": "current_location",
    "обычная карта": "map_normal",
    "без пробок": "map_normal",
    "загруженность": "map_traffic",
    "пробки": "map_traffic",
}


def _norm(text: str) -> str:
    return " ".join((text or "").lower().replace("ё", "е").split())


def classify_voice_command(text: str):
    lowered = _norm(text)
    for phrase, action in COMMANDS.items():
        if phrase in lowered:
            return action
    if any(part in lowered for part in ("подбер", "выгод", "лучш", "маршрут")):
        return "best_order"
    if "заказ" in lowered and "спис" not in lowered and "цен" not in lowered:
        return "best_order"
    return None


def _fix_heard(text: str) -> str:
    text = _norm(text)
    text = re.sub(r"сверлов\w*", "свердлова", text)
    text = re.sub(r"\bст\.?\s*(\d+)", r" строение \1 ", text)
    text = re.sub(r"[,.]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _trim_place(chunk: str) -> str:
    chunk = re.split(
        r"\b(до|двига|еду|едем|направля|поеду|подбер|найд|пожалуйста|самый|лучший|заказ)\b",
        chunk or "",
        maxsplit=1,
    )[0]
    chunk = re.sub(
        r"\b(я|мне|мой|моя|моем|нахожусь|находимся|городе|города|город|ороде|орода|якутск|по|адресу|адреса|улице)\b",
        " ",
        chunk,
    )
    chunk = re.sub(r"\s+", " ", chunk).strip(" .,")
    if re.search(r"\bаэропорт", chunk) and not re.search(r"\d", chunk):
        return _clean_place("аэропорт")
    found = re.search(
        r"((?:улица|проспект|переулок|шоссе)\s+)?([а-я\-]+\s+\d+(?:\s+строение\s+\d+)?)",
        chunk,
    )
    if found:
        return _clean_place((found.group(1) or "") + found.group(2))
    if "аэропорт" in chunk:
        return _clean_place("аэропорт")
    return ""


def _extract_places(text: str):
    heard = _fix_heard(text)
    dropoff = ""
    moving = re.search(r"(?:двигаюсь|еду|едем|направляюсь|поеду)\s+(?:в|на|до)\s+(.+)", heard)
    if moving:
        dropoff = _trim_place(moving.group(1))
    if not dropoff:
        to_airport = re.search(r"\b(?:до|в|на)\s+(аэропорт\w*)", heard)
        if to_airport:
            dropoff = _clean_place("аэропорт")
    if not dropoff:
        to_place = re.search(r"\bдо\s+(.+)", heard)
        if to_place:
            dropoff = _trim_place(to_place.group(1))

    pickup = ""
    origin = re.search(r"(?:по адресу|с адреса|от адреса|из адреса)\s+(.+)", heard)
    if origin:
        pickup = _trim_place(origin.group(1))
    if not pickup:
        pair = re.search(r"\bот\s+(.+?)\s+до\s+", heard)
        if pair:
            pickup = _trim_place(pair.group(1))
    return pickup, dropoff


def _clean_place(raw: str) -> str:
    text = (raw or "").strip(" .,")
    text = re.sub(r"^(адрес[аеу]?)\s+", "", text)
    text = re.sub(r"\bг\.?\s*", "", text)
    text = re.sub(r"\bст\.?\s*(\d+)", r"строение \1", text)
    text = re.sub(r"\bаэропорт[аеу]\b", "аэропорт", text)
    text = re.sub(r"\s+", " ", text).strip(" .,")
    if text and not re.search(r"улиц|проспект|пр\.|переул|шоссе|аэропорт|площад|озеро", text):
        text = "улица " + text
    return _in_yakutsk(text)


def _in_yakutsk(address: str) -> str:
    text = (address or "").strip(" .,")
    text = re.sub(r"\bякутск\b", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" .,")
    if not text:
        return "Якутск"
    return "Якутск, " + text


def _quick_intent(text: str):
    lowered = _norm(text)
    action = classify_voice_command(lowered)
    pickup = dropoff = address = car = ""

    pickup, dropoff = _extract_places(lowered)
    mentions_route = any(part in lowered for part in ("по адресу", "с адреса", "от адреса", "двигаюсь", "до аэропорт"))
    if pickup and dropoff:
        if action == "price_estimate" or "сколько" in lowered or "оценк" in lowered:
            action = "price_estimate"
        elif action == "best_order" or any(part in lowered for part in ("заказ", "найд", "подбер", "маршрут", "двигаюсь", "еду")):
            action = "order_by_route"
    elif mentions_route:
        action = "order_by_route"

    place = re.search(r"(?:я на|я в|нахожусь|моя локация|адрес)\s+(.+)", lowered)
    if place and action is None:
        action = "set_location"
        address = _in_yakutsk(place.group(1))

    car_match = re.search(r"(?:моя машина|моё авто|мое авто|автомобиль)\s+(.+)", lowered)
    if car_match:
        action = "set_car"
        car = car_match.group(1).strip(" .")

    if action is None:
        return None
    return action, pickup, dropoff, address, car


def _run_action(action: str, pickup: str = "", dropoff: str = "", address: str = "", car: str = "", here: bool = False):
    import logic
    import database
    from services.fuel_service import resolve_car

    driver = get_driver_location()
    lon = driver[0] if driver else None
    lat = driver[1] if driver else None

    if action == "best_order" and pickup and dropoff:
        action = "order_by_route"

    if action == "order_by_route":
        if here and pickup:
            coords = geocode_address(pickup)
            if coords:
                set_driver_location(coords[0], coords[1])
                lon, lat = coords
        data = logic.find_order_for_route(pickup, dropoff, car, driver_lon=lon, driver_lat=lat)
        route = (data or {}).get("route") or {}
        if not data or route.get("distance") is None:
            return {
                "action": action,
                "data": None,
                "reply": "Адреса не нашлись на карте. Назовите улицу с номером дома и куда ехать.",
            }
        price = data.get("price")
        price_text = round(price) if isinstance(price, (int, float)) else price
        minutes = f" В пути около {int(route['duration'])} минут." if route.get("duration") else ""
        if data.get("custom_route"):
            reply = (
                f"В списке нет заказа с этими адресами, заказ не взят. "
                f"Считаю вашу дорогу: {data.get('pickup')} — {data.get('dropoff')}. "
                f"Цена {price_text} рублей. "
                f"Топливо примерно {data.get('fuel_liters')} литров."
                f"{minutes} На карте подача и конец маршрута."
            )
        else:
            reply = (
                f"Беру заказ номер {data.get('id')} из списка. "
                f"Подача: {data.get('pickup')}. "
                f"Куда: {data.get('dropoff')}. "
                f"Цена {price_text} рублей. "
                f"Топливо примерно {data.get('fuel_liters')} литров."
                f"{minutes} Маршрут отмечен на карте."
            )
        return {"action": action, "data": data, "reply": reply}

    if action == "best_order":
        data = logic.get_best_order(car, driver_lon=lon, driver_lat=lat)
        if not data:
            return {"action": action, "data": None, "reply": "Сейчас нет подходящего заказа."}
        route = data.get("route") or {}
        reply = (
            f"Лучший заказ номер {data.get('id')}. "
            f"Подача: {data.get('pickup')}. "
            f"Куда: {data.get('dropoff')}. "
            f"Цена {data.get('price')} рублей. "
            f"Топливо примерно {data.get('fuel_liters')} литров, {data.get('fuel_rub')} рублей."
        )
        if route.get("duration"):
            reply += f" В пути около {int(route['duration'])} минут."
        return {"action": action, "data": data, "reply": reply}

    if action == "price_estimate":
        pickup = _in_yakutsk(pickup)
        dropoff = _in_yakutsk(dropoff)
        if pickup and dropoff:
            result = logic.get_estimated_price_detailed(pickup, dropoff)
            price = result.get("price")
            reply = f"Оценка по маршруту: {price} рублей." if price else "Не удалось оценить цену."
            return {"action": action, "data": result, "reply": reply}
        price = logic.get_estimated_price("Point A")
        return {"action": action, "data": {"price": price}, "reply": f"Базовая оценка: {price} рублей."}

    if action == "list_orders":
        orders = database.get_orders()
        return {
            "action": action,
            "data": orders,
            "reply": f"В базе {len(orders)} заказов.",
        }

    if action == "set_location" and address:
        address = _in_yakutsk(address)
        coords = geocode_address(address)
        if not coords:
            return {"action": action, "data": None, "reply": "Адрес не найден."}
        set_driver_location(coords[0], coords[1])
        return {
            "action": action,
            "data": {"lon": coords[0], "lat": coords[1], "address": address},
            "reply": f"Локация установлена: {address}",
        }

    if action == "set_car" and car:
        found = resolve_car(car)
        return {
            "action": action,
            "data": found,
            "reply": f"Авто: {found['title']}, {found['year']}. Расход около {found['fuel_l_100']} литров на 100 км.",
        }

    if action in ("current_location", "map_traffic", "map_normal"):
        replies = {
            "current_location": "Смотрю вашу точку.",
            "map_traffic": "Показываю загруженность дорог.",
            "map_normal": "Обычная карта.",
        }
        return {"action": action, "data": None, "reply": replies[action]}

    return None


def process_text_command(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        return {"status": "error", "reply": "Пустой запрос.", "recognized_text": ""}

    quick = _quick_intent(text)
    pickup = dropoff = address = car = ""
    reply = ""

    here = "нахожусь" in _norm(text)
    if quick:
        action, pickup, dropoff, address, car = quick
    else:
        intent = parse_voice_intent(text)
        action = intent.get("action") or "unknown"
        pickup = intent.get("pickup") or ""
        dropoff = intent.get("dropoff") or ""
        address = intent.get("address") or ""
        car = intent.get("car") or ""
        reply = intent.get("reply") or ""

    executed = _run_action(action, pickup, dropoff, address, car, here=here)
    if executed:
        return {
            "status": "success",
            "recognized_text": text,
            "action": executed["action"],
            "data": executed["data"],
            "reply": executed["reply"],
        }

    return {
        "status": "success",
        "recognized_text": text,
        "action": action or "unknown",
        "data": None,
        "reply": reply or "Можно попросить подобрать заказ, оценить цену или показать список заказов.",
    }


async def process_voice_request(audio_path: str, output_audio: str = "response.mp3", finished_at: str = "") -> dict:
    from voice import speech_to_text
    from services.shift_sim import shift

    try:
        recognized = speech_to_text(audio_path)
    except Exception as e:
        return {"status": "error", "step": "stt", "error": str(e), "reply": "Не удалось распознать речь."}

    if shift.running:
        result = shift.handle_driver(recognized, finished_at)
    else:
        result = process_text_command(recognized)
    result["step"] = "completed"
    reply = result.get("reply") or ""
    if reply:
        try:
            from voice import text_to_speech
            await text_to_speech(reply, output_audio)
            result["audio_file"] = output_audio
        except Exception:
            pass
    return result
