import csv
import io
import os
import re
import threading
import zipfile
from datetime import datetime, timedelta

from config import LOG_PATH, SHIFT_DIR

_ALIASES = {
    "order_id": ("order_id", "id", "orderid", "id_order", "заказ_id", "заказ"),
    "ts": ("ts", "timestamp", "time", "datetime", "event_ts", "snapshot_ts", "created_at", "appear_ts"),
    "price": ("price", "start_price", "offer_price", "order_price", "current_price", "fare", "amount", "цена"),
    "trip": ("distance_km", "trip_km", "ride_km", "trip_distance", "distance", "route_km", "length_km", "длина"),
    "pickup": ("pickup_km", "pickup_distance", "approach_km", "distance_to_pickup", "to_client_km", "подача"),
    "frm": ("from_zone", "pickup_zone", "zone_from", "from_address", "pickup", "source", "origin", "откуда", "from"),
    "to": ("to_zone", "dropoff_zone", "zone_to", "to_address", "dropoff", "destination", "куда"),
    "expire": ("expire_ts", "expires_at", "valid_until", "end_ts", "until_ts", "hide_ts"),
    "zone_a": ("zone_from", "from_zone", "zone_a", "src", "from"),
    "zone_b": ("zone_to", "to_zone", "zone_b", "dst", "to"),
    "zone_km": ("distance_km", "distance", "km", "meters"),
}

_WORDS = {
    "сто": 100, "двести": 200, "триста": 300, "четыреста": 400, "пятьсот": 500,
    "шестьсот": 600, "семьсот": 700, "восемьсот": 800, "девятьсот": 900, "тысяча": 1000,
}


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9а-я]+", "_", (name or "").strip().lower()).strip("_")


def _pick(row: dict, kind: str):
    for key in _ALIASES[kind]:
        if key in row and str(row[key]).strip() != "":
            return row[key]
    return ""


def _num(value):
    if value is None:
        return None
    text = str(value).strip().replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _km(value):
    number = _num(value)
    if number is None:
        return None
    if number > 300:
        return number / 1000.0
    return number


def _parse_ts(value):
    text = str(value or "").strip()
    if not text:
        return None
    text = text.replace("T", " ")
    text = re.sub(r"\.\d+", "", text)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            return datetime.strptime(text[:19] if " " in text else text, fmt)
        except ValueError:
            continue
    return None


def _read_csv(path: str):
    raw = open(path, "r", encoding="utf-8-sig", errors="replace").read()
    sample = raw[:2000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(raw), dialect=dialect)
    rows = []
    for row in reader:
        rows.append({_norm_key(k): (v or "").strip() for k, v in row.items() if k})
    return rows


def _as_real(value: str) -> str:
    text = (value or "").strip().replace("T", " ").replace("Z", "")
    match = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.(\d+))?", text)
    if not match:
        return _stamp(datetime.now())
    millis = (match.group(2) or "0")[:3].ljust(3, "0")
    return f"{match.group(1)}.{millis}"


def _stamp(moment: datetime, millis=True) -> str:
    if millis:
        return moment.strftime("%Y-%m-%d %H:%M:%S.") + f"{int(moment.microsecond / 1000):03d}"
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def _words(text: str) -> int:
    return len(re.findall(r"\d+|[A-Za-zА-Яа-яёЁ]+", text or ""))


class ShiftPlayer:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.started_at = None
        self.origin = None
        self.orders = {}
        self.feed = []
        self.notes = []
        self.zones = {}
        self.frames = True
        self.seen = set()
        self.last_id = ""
        self.last_phrase = ""
        self.earnings = 0
        self.filters = {}
        self.rows = []
        self.pending = []
        self.seq = 0
        self.message = "Смена не загружена"
        self.columns = []
        self._stop = False
        self._thread = None

    def now_shift(self):
        if not self.running or not self.started_at or not self.origin:
            return None
        return self.origin + (datetime.now() - self.started_at)

    def prepare_dir(self):
        os.makedirs(SHIFT_DIR, exist_ok=True)

    def save_upload(self, name: str, data: bytes):
        self.prepare_dir()
        lower = (name or "").lower()
        if lower.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for info in archive.infolist():
                    if info.is_dir() or not info.filename.lower().endswith(".csv"):
                        continue
                    target = os.path.basename(info.filename)
                    with archive.open(info) as src, open(os.path.join(SHIFT_DIR, target), "wb") as dst:
                        dst.write(src.read())
            return
        safe = os.path.basename(name)
        with open(os.path.join(SHIFT_DIR, safe), "wb") as f:
            f.write(data)

    def _find(self, needle: str):
        if not os.path.isdir(SHIFT_DIR):
            return ""
        for name in os.listdir(SHIFT_DIR):
            if needle in name.lower() and name.lower().endswith(".csv"):
                return os.path.join(SHIFT_DIR, name)
        return ""

    def load(self):
        self.prepare_dir()
        orders_path = self._find("orders")
        feed_path = self._find("feed")
        note_path = self._find("smart") or self._find("notif")
        zone_path = self._find("zone")
        missing = [label for label, path in (
            ("orders.csv", orders_path),
            ("feed_snapshots.csv", feed_path),
            ("smart_notifications.csv", note_path),
            ("zone_distances.csv", zone_path),
        ) if not path]
        self.orders = {}
        if orders_path:
            for row in _read_csv(orders_path):
                oid = str(_pick(row, "order_id"))
                if not oid:
                    continue
                self.orders[oid] = {
                    "id": oid,
                    "price": _num(_pick(row, "price")),
                    "trip_km": _km(_pick(row, "trip")),
                    "pickup_km": _km(_pick(row, "pickup")),
                    "frm": _pick(row, "frm"),
                    "to": _pick(row, "to"),
                }
                self.columns = list(row.keys())
        self.feed = []
        if feed_path:
            for row in _read_csv(feed_path):
                ts = _parse_ts(_pick(row, "ts"))
                oid = str(_pick(row, "order_id"))
                if ts and oid:
                    self.feed.append((ts, oid, row))
            self.feed.sort(key=lambda item: item[0])
        grouped = {}
        for ts, oid, row in self.feed:
            grouped.setdefault(ts, []).append(oid)
        sizes = list(grouped.values())
        self.frames = bool(sizes) and (sum(len(v) for v in sizes) / len(sizes) >= 1.5)
        self.notes = []
        if note_path:
            for row in _read_csv(note_path):
                ts = _parse_ts(_pick(row, "ts"))
                oid = str(_pick(row, "order_id"))
                if ts and oid:
                    expire = _parse_ts(_pick(row, "expire")) or (ts + timedelta(seconds=45))
                    self.notes.append((ts, expire, oid, row))
        self.zones = {}
        if zone_path:
            for row in _read_csv(zone_path):
                a = str(_pick(row, "zone_a"))
                b = str(_pick(row, "zone_b"))
                km = _km(_pick(row, "zone_km"))
                if a and b and km is not None:
                    self.zones[(a, b)] = km
                    self.zones[(b, a)] = km
        if missing:
            self.message = "Не хватает файлов: " + ", ".join(missing)
        elif not self.feed and not self.notes:
            self.message = "В смене нет ленты и уведомлений. Колонки: " + ", ".join(self.columns[:12])
        else:
            self.message = f"Смена прочитана: {len(self.orders)} заказов, {len(self.feed)} строк ленты"
        return not missing and (self.feed or self.notes)

    def _order(self, oid, row):
        base = dict(self.orders.get(oid) or {"id": oid, "price": None, "trip_km": None, "pickup_km": None, "frm": "", "to": ""})
        price = _num(_pick(row, "price"))
        trip = _km(_pick(row, "trip"))
        pickup = _km(_pick(row, "pickup"))
        if price is not None:
            base["price"] = price
        if trip is not None:
            base["trip_km"] = trip
        if pickup is not None:
            base["pickup_km"] = pickup
        if _pick(row, "frm"):
            base["frm"] = _pick(row, "frm")
        if _pick(row, "to"):
            base["to"] = _pick(row, "to")
        if base.get("trip_km") is None and base.get("frm") and base.get("to"):
            base["trip_km"] = self.zones.get((str(base["frm"]), str(base["to"])))
        return base

    def _rub_per_km(self, order):
        price = order.get("price")
        if not price:
            return 0
        trip = order.get("trip_km") or 0
        pickup = order.get("pickup_km") or 0
        denom = trip + pickup
        if denom <= 0:
            return price / 8.0
        return price / denom

    def _allowed(self, order):
        rules = self.filters
        price = order.get("price") or 0
        if rules.get("min_price") and price < rules["min_price"]:
            return False
        trip = order.get("trip_km")
        if rules.get("max_trip") and trip is not None and trip > rules["max_trip"]:
            return False
        pickup = order.get("pickup_km")
        if rules.get("max_pickup") and pickup is not None and pickup > rules["max_pickup"]:
            return False
        blob = f"{order.get('frm', '')} {order.get('to', '')}".lower()
        if rules.get("need") and rules["need"] not in blob:
            return False
        if rules.get("ban") and rules["ban"] in blob:
            return False
        return True

    def _phrase(self, order, recommend: bool):
        place = (order.get("to") or order.get("frm") or "заказ").split(",")[0].strip()
        place = place[:28]
        parts = [place]
        pickup = order.get("pickup_km")
        trip = order.get("trip_km")
        if pickup and pickup <= 3:
            parts.append(f"подача {max(1, round(pickup * 1000))} метров")
        elif trip:
            parts.append(f"{max(1, round(trip))} километра")
        if order.get("price"):
            parts.append(f"{round(order['price'])} рублей")
        if recommend:
            parts.append("бери")
        text = ", ".join(parts)
        if _words(text) > 12:
            text = ", ".join(parts[:3] + (["бери"] if recommend else []))
        return text

    def _log(self, ts, speaker, order_id, action, bid, text, real_ts):
        self.rows.append({
            "ts": _stamp(ts, millis=False) if isinstance(ts, datetime) else "",
            "speaker": speaker,
            "order_id": order_id or "",
            "action": action,
            "bid": "" if bid is None else str(int(round(bid))),
            "text": text,
            "real_ts": real_ts,
        })
        self._write()

    def _write(self):
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["ts", "speaker", "order_id", "action", "bid", "text", "real_ts"],
            )
            writer.writeheader()
            writer.writerows(self.rows)

    def _say(self, ts, order, action, text, bid=None, queue=True):
        real = _stamp(datetime.now())
        self._log(ts, "assistant", order.get("id") if order else "", action, bid, text, real)
        if queue:
            self.seq += 1
            self.pending.append({"id": self.seq, "text": text})
        if order:
            self.last_id = order["id"]
            self.last_phrase = text

    def _visible(self, moment):
        found = {}
        if self.frames and self.feed:
            current = None
            for ts, oid, row in self.feed:
                if ts <= moment:
                    current = ts
                else:
                    break
            if current is not None:
                for ts, oid, row in self.feed:
                    if ts == current:
                        found[oid] = (row, "feed")
        else:
            for ts, oid, row in self.feed:
                if ts <= moment <= ts + timedelta(seconds=90):
                    found[oid] = (row, "feed")
        for ts, expire, oid, row in self.notes:
            if ts <= moment <= expire:
                found[oid] = (row, "note")
        return found

    def _tick(self):
        moment = self.now_shift()
        if moment is None:
            return
        with self.lock:
            if not self.running:
                return
            for oid, (row, _source) in self._visible(moment).items():
                if oid in self.seen:
                    continue
                order = self._order(oid, row)
                if not self._allowed(order):
                    continue
                score = self._rub_per_km(order)
                if not order.get("trip_km") and not order.get("pickup_km"):
                    strong = (order.get("price") or 0) >= 350
                    mild = (order.get("price") or 0) >= 220
                else:
                    strong = score >= 30
                    mild = score >= 20
                if not mild:
                    continue
                self.seen.add(oid)
                text = self._phrase(order, strong)
                self._say(moment, order, "recommend" if strong else "announce", text, order.get("price"))

    def start(self):
        if not self.load():
            return {"ok": False, "message": self.message}
        moments = [ts for ts, _, _ in self.feed] + [ts for ts, _, _, _ in self.notes]
        if not moments:
            return {"ok": False, "message": self.message}
        with self.lock:
            self.running = True
            self.origin = min(moments)
            self.started_at = datetime.now()
            self.seen = set()
            self.last_id = ""
            self.last_phrase = ""
            self.earnings = 0
            self.filters = {}
            self.rows = []
            self.pending = []
            self.seq = 0
            self._write()
            self.message = "Смена идёт"
        if self._thread is None or not self._thread.is_alive():
            self._stop = False
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        return {"ok": True, "message": self.message}

    def _loop(self):
        while not self._stop:
            try:
                self._tick()
            except Exception:
                pass
            moment = self.now_shift()
            end = None
            if self.feed:
                end = self.feed[-1][0] + timedelta(seconds=5)
            if moment and end and moment > end + timedelta(minutes=1):
                with self.lock:
                    self.running = False
                    self.message = "Смена закончилась. Лог лежит в log.csv"
                return
            threading.Event().wait(0.3)

    def pull(self, after: int):
        with self.lock:
            fresh = [item for item in self.pending if item["id"] > after]
            moment = self.now_shift()
            return {
                "running": self.running,
                "message": self.message,
                "shift_ts": _stamp(moment, millis=False) if moment else "",
                "phrases": fresh,
                "last_order": self.last_id,
            }

    def _money(self, text: str):
        digits = re.findall(r"\d+", text)
        if digits:
            return int(digits[-1])
        for word, value in _WORDS.items():
            if word in text:
                return value
        return None

    def handle_driver(self, text: str, finished_at: str = ""):
        heard = " ".join((text or "").lower().replace("ё", "е").split())
        moment = self.now_shift() or datetime.now()
        real = _as_real(finished_at)
        order = None
        if self.last_id:
            order = dict(self.orders.get(self.last_id) or {"id": self.last_id, "price": None})
        with self.lock:
            reply, action, bid, about = self._answer(heard, order)
            oid = self.last_id if about else ""
            self._log(moment, "driver", oid, "command", bid, text, real)
            self._say(moment, order if about else None, action, reply, bid, queue=False)
        return {
            "status": "success",
            "recognized_text": text,
            "action": "shift",
            "data": None,
            "reply": reply,
        }

    def _answer(self, heard: str, order):
        if any(part in heard for part in ("заработал", "заработок", "касса", "сколько сегодня", "сколько я")):
            return f"{round(self.earnings)} рублей", "info", None, False
        if any(part in heard for part in ("отмени фильтр", "сбрось", "без фильтра", "без условий", "любые заказ")):
            self.filters = {}
            return "Фильтр снят", "info", None, False
        if any(part in heard for part in ("не дальше", "только короче", "короткие", "минимум", "только от", "только район", "не бери в", "кроме")):
            self._read_filter(heard)
            return "Учту, пока не отменишь", "info", None, False
        if "повтори" in heard or "еще раз" in heard or "ещё раз" in heard:
            return self.last_phrase or "Пока нечего повторять", "info", None, False
        if not order:
            return "Жду заказ в ленте", "info", None, False
        price = order.get("price")
        if any(part in heard for part in ("не надо", "не бери", "пропусти", "мимо", "откаж")):
            return "Пропускаю", "info", None, True
        if any(part in heard for part in ("бери", "возьми", "принима", "берем", "берём")):
            got = self._money(heard) or price or 0
            self.earnings += got
            return "Взял", "info", got or None, True
        if any(part in heard for part in ("ставка", "поставь", "давай", "подними", "увеличь", "уменьши")):
            got = self._money(heard)
            if got is None and price:
                got = int(round(price + (30 if "подним" in heard or "увелич" in heard else -20)))
            if got:
                return f"Ставлю {got}", "recommend", got, True
        if "километр" in heard or "далеко" in heard or "подача" in heard:
            trip = order.get("trip_km")
            if trip:
                return f"{max(1, round(trip))} километра", "info", None, True
            return "Километраж не указан", "info", None, True
        if "цена" in heard or "сколько" in heard:
            if price:
                return f"{round(price)} рублей", "info", price, True
            return "Цены нет", "info", None, True
        return "Повтори команду", "info", None, False

    def _read_filter(self, heard: str):
        money = self._money(heard)
        if money and any(part in heard for part in ("от", "минимум", "дороже")):
            self.filters["min_price"] = money
        km = self._money(heard) if "км" in heard or "километр" in heard else None
        if "не дальше" in heard or "корот" in heard:
            if km:
                self.filters["max_trip"] = km
            else:
                self.filters["max_trip"] = 3
        zone = re.search(r"(?:район|только|кроме)\s+([а-я\-]+)", heard)
        skip = {"заказ", "заказы", "км", "километра", "короткие", "короче", "от", "рублей", "фильтр"}
        if zone and zone.group(1) not in skip:
            if "кроме" in heard or "не бери" in heard:
                self.filters["ban"] = zone.group(1)
            else:
                self.filters["need"] = zone.group(1)


shift = ShiftPlayer()
