(function () {
    const MAP_KEY = window.APP && window.APP.mapKey;
    const els = {
        map: document.getElementById("map"),
        response: document.getElementById("response"),
        routeInfo: document.getElementById("route-info"),
        orders: document.getElementById("orders"),
        locAddress: document.getElementById("locAddress"),
        pickup: document.getElementById("pickup"),
        dropoff: document.getElementById("dropoff"),
        carQuery: document.getElementById("carQuery"),
        carTitle: document.getElementById("carTitle"),
        voiceBtn: document.getElementById("voiceBtn"),
        modeNormal: document.getElementById("mode-normal"),
        modeTraffic: document.getElementById("mode-traffic"),
    };

    let map = null;
    let currentMode = "traffic";
    let driverLocation = null;
    let currentRoute = null;
    let objects = [];
    let voiceRecording = false;
    let mediaRecorder = null;
    let audioChunks = [];
    let recognition = null;

    function showText(text) {
        els.response.textContent = text || "";
    }

    function formBody(data) {
        return Object.keys(data)
            .map((k) => encodeURIComponent(k) + "=" + encodeURIComponent(data[k]))
            .join("&");
    }

    async function postForm(url, data) {
        const res = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded" },
            body: formBody(data),
        });
        return res.json();
    }

    function clearMapObjects() {
        objects.forEach((obj) => {
            try {
                obj.destroy();
            } catch (e) {}
        });
        objects = [];
    }

    function addLine(coords, color, width, dashed) {
        if (!map || !coords || coords.length < 2) return;
        const options = {
            coordinates: coords.map((c) => [c.lon, c.lat]),
            color: color,
            width: width,
        };
        if (dashed) {
            options.dashLength = 10;
            options.gapLength = 8;
        }
        const line = new mapgl.Polyline(map, options);
        objects.push(line);
    }

    function addMarker(point, text) {
        if (!map || !point || point.lon == null || point.lat == null) return;
        let marker;
        try {
            marker = new mapgl.Marker(map, {
                coordinates: [point.lon, point.lat],
                label: { text: text, fontSize: 13, color: "#111111" },
            });
        } catch (e) {
            marker = new mapgl.Marker(map, {
                coordinates: [point.lon, point.lat],
            });
        }
        objects.push(marker);
    }

    function trafficColor(score) {
        if (score <= 1.3) return "#28a745";
        if (score <= 1.7) return "#007bff";
        return "#dc3545";
    }

    function fitRoute(route) {
        const pts = [];
        ["driver", "pickup", "dropoff", "start", "end"].forEach((key) => {
            if (route[key]) pts.push(route[key]);
        });
        (route.route_coords || []).concat(route.approach_coords || []).forEach((c) => pts.push(c));
        if (!pts.length || !map) return;
        const lons = pts.map((p) => p.lon);
        const lats = pts.map((p) => p.lat);
        try {
            map.fitBounds(
                {
                    southWest: [Math.min.apply(null, lons), Math.min.apply(null, lats)],
                    northEast: [Math.max.apply(null, lons), Math.max.apply(null, lats)],
                },
                { padding: { top: 70, left: 80, bottom: 70, right: 80 } }
            );
        } catch (e) {
            map.setCenter([lons[0], lats[0]]);
            map.setZoom(13);
        }
    }

    function drawRoute(route) {
        if (!map || !route) return;
        currentRoute = route;
        clearMapObjects();
        addLine(route.approach_coords, "#6c757d", 5, true);
        addLine(route.route_coords, trafficColor(route.traffic_score || 1), 6, false);
        if ((!route.route_coords || route.route_coords.length < 2) && route.pickup && route.dropoff) {
            addLine([route.pickup, route.dropoff], trafficColor(route.traffic_score || 1), 6, false);
        }
        const userPoint = route.driver || driverLocation;
        if (userPoint) addMarker(userPoint, "Вы");
        if (route.pickup) addMarker(route.pickup, "Подача");
        if (route.dropoff) addMarker(route.dropoff, "Куда");
        const dist = route.distance != null ? route.distance.toFixed(1) : "—";
        const dur = route.duration != null ? route.duration.toFixed(0) : "—";
        let fuel = "";
        if (route.fuel_liters != null) {
            fuel = "<br><strong>Топливо:</strong> " + Number(route.fuel_liters).toFixed(1) +
                " л, около " + Math.round(route.fuel_rub) + " ₽";
        }
        els.routeInfo.hidden = false;
        els.routeInfo.innerHTML =
            "<strong>Подача:</strong> " + (route.start_address || "—") + "<br>" +
            "<strong>Куда:</strong> " + (route.end_address || "—") + "<br>" +
            "<strong>Расстояние:</strong> " + dist + " км<br>" +
            "<strong>Время:</strong> " + dur + " мин" + fuel;
        fitRoute(route);
    }

    function setMapMode(mode) {
        currentMode = mode;
        els.modeNormal.classList.toggle("active", mode === "normal");
        els.modeTraffic.classList.toggle("active", mode === "traffic");
        if (!map) return;
        try {
            if (mode === "traffic") map.showTraffic();
            else map.hideTraffic();
        } catch (e) {}
    }

    function initMap() {
        if (!els.map || map) return;
        if (typeof mapgl === "undefined") {
            showText("Карта 2ГИС не загрузилась. Проверьте сеть и обновите страницу.");
            return;
        }
        try {
            map = new mapgl.Map("map", {
                key: MAP_KEY,
                center: [129.732, 62.027],
                zoom: 12,
                lang: "ru",
                trafficOn: true,
                trafficControl: "topRight",
            });
            map.on("error", function () {
                showText("Карта 2ГИС не открылась. Ключ не принят или нет сети.");
            });
            setMapMode("traffic");
        } catch (e) {
            map = null;
            showText("Карта не создалась: " + e.message);
        }
    }

    function bootMap() {
        if (typeof mapgl !== "undefined") {
            initMap();
            return;
        }
        if (!bootMap.tries) bootMap.tries = 0;
        bootMap.tries += 1;
        if (bootMap.tries > 50) {
            showText("Скрипт карты 2ГИС не ответил.");
            return;
        }
        setTimeout(bootMap, 100);
    }

    async function fetchAction(action) {
        try {
            if (action === "price_estimate") {
                const pickup = (els.pickup.value || "").trim();
                const dropoff = (els.dropoff.value || "").trim();
                if (pickup && dropoff) {
                    const data = await postForm("/api/price", { pickup: pickup, dropoff: dropoff });
                    if (data.status !== "success") {
                        showText("Ошибка: " + (data.data || "неизвестная"));
                        return;
                    }
                    const d = data.data || {};
                    showText("Оценочная цена: " + (d.price != null ? d.price : "—") + " ₽");
                    if (d.route) drawRoute(d.route);
                    return;
                }
            }
            const data = await postForm("/api/button", {
                action: action,
                car: (els.carQuery.value || "").trim(),
            });
            if (data.status !== "success") {
                showText("Ошибка: " + (data.data || "неизвестная"));
                return;
            }
            if (action === "best_order") {
                applyBestOrder(data.data || {});
            } else if (action === "price_estimate") {
                showText("Оценочная цена: " + data.data.price + " ₽");
            }
        } catch (e) {
            showText("Ошибка запроса: " + e.message);
        }
    }

    function applyBestOrder(o) {
        const r = o.route || {};
        if (o.fuel_liters != null) {
            r.fuel_liters = o.fuel_liters;
            r.fuel_rub = o.fuel_rub;
        }
        const fuelText = o.fuel_liters != null
            ? "\nТопливо: " + Number(o.fuel_liters).toFixed(1) + " л, около " + Math.round(o.fuel_rub) + " ₽"
            : "";
        const carText = o.car_title ? "\nАвто: " + o.car_title + ", " + o.car_year : "";
        const asked = o.asked_pickup ? "Запрос: " + o.asked_pickup + " → " + o.asked_dropoff + "\n" : "";
        const title = o.custom_route
            ? "В списке такого заказа нет. Это расчёт маршрута, заказ не взят."
            : (o.asked_pickup ? "Взят заказ №" + o.id + " из списка." : "Лучший заказ №" + o.id);
        showText(
            asked +
            title + "\n" +
            "Откуда: " + o.pickup + "\n" +
            "Куда: " + o.dropoff + "\n" +
            "Цена: " + o.price + " ₽\n" +
            "Расстояние: " + (r.distance != null ? r.distance.toFixed(1) : "—") + " км\n" +
            "Время: " + (r.duration != null ? r.duration.toFixed(0) : "—") + " мин" +
            fuelText + carText
        );
        if (driverLocation && !r.driver) r.driver = driverLocation;
        if (r.pickup || r.start) drawRoute(r);
    }

    async function toggleOrders() {
        if (!els.orders.hidden) {
            els.orders.hidden = true;
            return;
        }
        try {
            const res = await fetch("/api/orders", { method: "POST" });
            const data = await res.json();
            if (data.status === "success") {
                const list = data.data || [];
                els.orders.innerHTML =
                    "<h3>Список заказов (" + list.length + ")</h3>" +
                    list.map(function (o) {
                        return "<div>№" + o.id + ": " + o.pickup + " → " + o.dropoff + " — " + o.price + " ₽</div>";
                    }).join("");
            } else {
                els.orders.textContent = "Не удалось загрузить список заказов";
            }
            els.orders.hidden = false;
        } catch (e) {
            els.orders.textContent = "Ошибка: " + e.message;
            els.orders.hidden = false;
        }
    }

    function nearYakutsk(lon, lat) {
        return Math.abs(lon - 129.732) < 1.5 && Math.abs(lat - 62.027) < 1.2;
    }

    function rememberLocation(lon, lat) {
        if (!nearYakutsk(lon, lat)) {
            showText("Точка далеко от Якутска, локация не изменена");
            return;
        }
        driverLocation = { lon: lon, lat: lat };
        if (currentRoute) {
            currentRoute.driver = driverLocation;
            drawRoute(currentRoute);
        } else if (map) {
            clearMapObjects();
            addMarker(driverLocation, "Вы");
            map.setCenter([lon, lat]);
        }
    }

    async function toggleDriverLocation() {
        if (!navigator.geolocation) {
            showText("Геолокация не поддерживается браузером");
            return;
        }
        navigator.geolocation.getCurrentPosition(
            async function (pos) {
                const lat = pos.coords.latitude;
                const lon = pos.coords.longitude;
                try {
                    const data = await postForm("/api/location", { lon: lon, lat: lat });
                    if (data.status === "success") {
                        rememberLocation(lon, lat);
                        showText("Локация обновлена: " + (data.address || "—"));
                    }
                } catch (e) {
                    showText("Ошибка трекинга: " + e.message);
                }
            },
            function () {
                showText("Не удалось получить геолокацию браузера");
            }
        );
    }

    async function getCurrentLocation() {
        try {
            const res = await fetch("/api/location/current", { method: "POST" });
            const data = await res.json();
            if (data.status === "success") {
                if (data.location) rememberLocation(data.location.lon, data.location.lat);
                showText("Локация: " + (data.address || "—"));
            } else {
                showText(data.message || "Локация не задана");
            }
        } catch (e) {
            showText("Ошибка: " + e.message);
        }
    }

    async function setLocationAddress() {
        const address = (els.locAddress.value || "").trim();
        if (!address) {
            showText("Введите адрес");
            return;
        }
        try {
            const data = await postForm("/api/location/address", { address: address });
            if (data.status === "success") {
                rememberLocation(data.location.lon, data.location.lat);
                showText("Локация установлена: " + data.address);
            } else {
                showText(data.data || "Адрес не найден");
            }
        } catch (e) {
            showText("Ошибка: " + e.message);
        }
    }

    let svetlanaQueue = [];
    let svetlanaPlaying = false;

    function playSvetlana(url, text, onstart) {
        svetlanaQueue.push({ url: url || "", text: text || "", onstart: onstart || null });
        if (!svetlanaPlaying) drainSvetlana();
    }

    function drainSvetlana() {
        const item = svetlanaQueue.shift();
        if (!item) {
            svetlanaPlaying = false;
            return;
        }
        svetlanaPlaying = true;
        if (item.onstart) item.onstart();
        if (window.speechSynthesis) window.speechSynthesis.cancel();
        if (!item.url) {
            speak(item.text);
            setTimeout(drainSvetlana, Math.max(1200, item.text.length * 70));
            return;
        }
        const audio = new Audio(item.url + "?t=" + Date.now());
        audio.onended = drainSvetlana;
        audio.onerror = function () {
            speak(item.text);
            drainSvetlana();
        };
        audio.play().catch(function () {
            speak(item.text);
            drainSvetlana();
        });
    }

    function speak(text) {
        if (!text || !window.speechSynthesis) return;
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = "ru-RU";
        utter.rate = 1.08;
        const voices = window.speechSynthesis.getVoices();
        const ru = voices.filter(function (v) { return /ru/i.test(v.lang); });
        const picked = ru.find(function (v) { return /svetlana|irina|daria/i.test(v.name); }) || ru[0];
        if (picked) utter.voice = picked;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utter);
    }

    function applyVoiceResult(d) {
        const text = "Распознано: " + (d.recognized_text || "—") + "\n" + (d.reply || d.response || "");
        showText(text);
        if (window.speechSynthesis) window.speechSynthesis.cancel();
        if ((d.action === "best_order" || d.action === "order_by_route") && d.data) applyBestOrder(d.data);
        if (d.action === "price_estimate" && d.data && d.data.route) drawRoute(d.data.route);
        if (d.action === "list_orders" && d.data) {
            const list = d.data || [];
            els.orders.innerHTML =
                "<h3>Список заказов (" + list.length + ")</h3>" +
                list.map(function (o) {
                    return "<div>№" + o.id + ": " + o.pickup + " → " + o.dropoff + " — " + o.price + " ₽</div>";
                }).join("");
            els.orders.hidden = false;
        }
        if (d.action === "set_location" && d.data) rememberLocation(d.data.lon, d.data.lat);
        if (d.action === "current_location") toggleDriverLocation();
        if (d.action === "map_traffic") setMapMode("traffic");
        if (d.action === "map_normal") setMapMode("normal");
        if (d.action === "set_car" && d.data) {
            if (d.data.query) els.carQuery.value = d.data.query;
            els.carTitle.textContent = d.data.title + ", " + d.data.year;
        }
        if (d.audio_url) playSvetlana(d.audio_url, d.reply || "");
        else speak(d.reply || "");
    }

    async function sendVoiceText(text) {
        showText("Обрабатываю: " + text);
        try {
            const data = await postForm("/api/voice/command", {
                text: text,
                car: (els.carQuery.value || "").trim(),
            });
            if (data.status !== "success") {
                showText("Ошибка голоса: " + (data.data || "неизвестная"));
                return;
            }
            applyVoiceResult(data.data || {});
        } catch (e) {
            showText("Ошибка запроса: " + e.message);
        }
    }

    async function toggleVoiceRecording() {
        if (!voiceRecording) {
            try {
                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                mediaRecorder = new MediaRecorder(stream);
                audioChunks = [];
                mediaRecorder.ondataavailable = function (e) {
                    if (e.data.size) audioChunks.push(e.data);
                };
                mediaRecorder.onstop = async function () {
                    stream.getTracks().forEach(function (t) { t.stop(); });
                    const blob = new Blob(audioChunks, { type: "audio/webm" });
                    const form = new FormData();
                    form.append("audio_file", blob, "voice.webm");
                    form.append("car", (els.carQuery.value || "").trim());
                    form.append("finished_at", new Date().toISOString());
                    try {
                        const res = await fetch("/api/voice", { method: "POST", body: form });
                        const data = await res.json();
                        if (data.status === "success" && data.data) applyVoiceResult(data.data);
                        else showText("Ошибка голоса: " + (data.data || "неизвестная"));
                    } catch (e) {
                        showText("Ошибка запроса: " + e.message);
                    }
                };
                mediaRecorder.start();
                voiceRecording = true;
                els.voiceBtn.classList.add("recording");
                showText("Идёт запись... нажмите ещё раз, чтобы остановить");
            } catch (e) {
                showText("Не удалось включить микрофон: " + e.message);
            }
        } else {
            mediaRecorder.stop();
            voiceRecording = false;
            els.voiceBtn.classList.remove("recording");
            showText("Запись остановлена, обрабатываю...");
        }
    }

    let carTimer = null;
    function showCar(car) {
        if (!car) return;
        els.carTitle.textContent = car.title + ", " + car.year;
    }
    async function lookupCar() {
        const query = (els.carQuery.value || "").trim();
        if (!query) return;
        els.carTitle.textContent = "ищу...";
        try {
            const data = await postForm("/api/car", { query: query });
            if (data.status === "success") showCar(data.data);
        } catch (e) {
            els.carTitle.textContent = "";
        }
    }
    els.carQuery.addEventListener("input", function () {
        clearTimeout(carTimer);
        carTimer = setTimeout(lookupCar, 500);
    });
    postForm("/api/car", { query: "" }).then(function (data) {
        if (data.status === "success") showCar(data.data);
    }).catch(function () {});

    document.querySelector(".page").addEventListener("click", function (ev) {
        const btn = ev.target.closest("[data-action]");
        if (!btn) return;
        const action = btn.getAttribute("data-action");
        if (action === "best_order" || action === "price_estimate") fetchAction(action);
        else if (action === "orders") toggleOrders();
        else if (action === "geo") toggleDriverLocation();
        else if (action === "voice") toggleVoiceRecording();
        else if (action === "mode") setMapMode(btn.getAttribute("data-mode"));
        else if (action === "set-address") setLocationAddress();
        else if (action === "current-location") getCurrentLocation();
        else if (action === "shift-start") startShift();
    });

    const shiftStatus = document.getElementById("shiftStatus");
    let shiftCursor = 0;
    function sayShift(item) {
        if (!item || !item.text) return;
        playSvetlana(item.audio_url, item.text, function () { showText(item.text); });
    }
    async function startShift() {
        const res = await fetch("/api/shift/start", { method: "POST" });
        const data = await res.json();
        shiftStatus.textContent = data.message || "";
        shiftCursor = 0;
    }
    setInterval(async function () {
        try {
            const res = await fetch("/api/shift/poll?after=" + shiftCursor);
            const data = await res.json();
            if (data.message && shiftStatus) shiftStatus.textContent = data.shift_ts ? data.message + " · " + data.shift_ts : data.message;
            (data.phrases || []).forEach(function (item) {
                shiftCursor = item.id;
                sayShift(item);
            });
        } catch (e) {}
    }, 300);

    bootMap();
    if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
            function (pos) {
                const lon = pos.coords.longitude;
                const lat = pos.coords.latitude;
                if (!nearYakutsk(lon, lat)) return;
                postForm("/api/location", { lon: lon, lat: lat }).then(function (data) {
                    if (data.status === "success") rememberLocation(lon, lat);
                }).catch(function () {});
            },
            function () {},
            { enableHighAccuracy: false, timeout: 5000, maximumAge: 60000 }
        );
    }
})();
