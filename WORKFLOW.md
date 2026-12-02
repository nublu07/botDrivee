# 📋 WORKFLOW разработки — botDrivee

Этот документ описывает процесс разработки, ветвления, тестирования и деплоя проекта **botDrivee** — сервиса подбора выгодных заказов такси в Якутске.

## 🛠 Технологический стек

| Компонент | Технология |
|-----------|------------|
| Язык | Python 3.14 |
| Веб-фреймворк | FastAPI |
| Сервер | Uvicorn |
| База данных | SQLite (`botdrivee.db`) |
| Карты и маршрутизация | 2GIS API |
| LLM | Ollama (qwen3:27b) |
| TTS (озвучка) | edge-tts (ru-RU-SvetlanaNeural) |
| STT (распознавание речи) | faster-whisper |
| Развёртка | Render.com |
| CI/CD | GitHub Actions |

## 🌱 Стратегия ветвления

```
main  ──●───────●───────●──────  (стабильная версия, продакшен)
         \     /         \
develop  ─●───●─────●─────●────  (ветка разработки)
            \   /       /
feature/xxx ─●─────────●──────  (отдельная ветка для функции)
```

| Ветка | Назначение | Защита |
|-------|------------|--------|
| `main` | Продакшен-код, стабильные релизы | ✅ Да |
| `develop` | Интеграционная ветка для новых функций | ✅ Да |
| `feature/*` | Разработка новой функции | ❌ Нет |
| `bugfix/*` | Исправление ошибок | ❌ Нет |
| `hotfix/*` | Критическое исправление на production | ❌ Нет |

## 🔄 Цикл разработки (через Pull Request)

### 1. Создание ветки для функции

```bash
git checkout develop
git pull origin develop
git checkout -b feature/название-функции
```

### 2. Разработка

- Пишите код, следуя стилю проекта (PEP 8, типовые аннотации)
- Добавляйте тесты для новой функциональности
- Обновляйте документацию, если меняется API

### 3. Проверка перед коммитом

```bash
pip install -r requirements.txt
pip install flake8 pytest pytest-asyncio
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
pytest -v
python -c "import main, logic, database, data, voice; print('OK')"
```

### 4. Коммит и push

```bash
git add .

## 🚀 Развёртывание

### Локальный запуск

```bash
git clone https://github.com/nublu07/botDrivee.git
cd botDrivee
python -m venv venv
source venv/bin/activate  # Linux/macOS
# или venv\Scripts\activate  # Windows
pip install -r requirements.txt
python main.py
# или uvicorn main:app --reload
# Приложение: http://127.0.0.1:8000
```

### Переменные окружения

| Переменная | Значение по умолчанию | Описание |
|------------|----------------------|----------|
| `PORT` | `8000` | Порт для uvicorn |
| `PYTHONUNBUFFERED` | `1` | Отключить буферизацию вывода Python |

### Деплой на Render

1. Подключите репозиторий к [Render](https://render.com)
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `python main.py`
4. Переменная `PORT=10000` (требуется Render)
5. Деплой происходит автоматически при пуше в `main`

## 🧪 Тестирование

Проект использует `pytest`. Тесты находятся в корне проекта.

```bash
pytest
pytest -v
pytest test_logic.py -v
```

### Что тестировать

- `logic.get_best_order()` — выбор выгодного заказа
- `database.get_orders()` — получение заказов из БД
- `database.init_db()` — инициализация БД
- `services.fuel_service.get_fuel_consumption()` — расчёт расхода топлива
- `services.twogis_service.get_route_data()` — получение маршрута
- `voice.text_to_speech()` — синтез речи
- `voice.speech_to_text()` — распознавание речи

## 📊 Мониторинг и логи

- Логи выводятся в stdout (FastAPI + uvicorn)
- На Render логи доступны в разделе "Logs"
- Ошибки Ollama обрабатываются в `logic.call_llm()`
- Ошибки 2GIS API — с fallback на расчёт по haversine

## 🗺️ Визуализация маршрута и режимы карты

В интерфейсе реализовано:

1. **Линия маршрута по дорогам** — `mapgl.Polyline` рисует путь между точками начала и конца заказа по реальным дорогам (координаты из `route_coords` ответа 2GIS API)
2. **Два режима карты:**
   - "Обычная карта" — стандартный вид без слоя пробок
   - "Загруженность дорог" — включает слой пробок методами карты `map.showTraffic()` / `map.hideTraffic()` (кнопка управления `trafficControl`)
3. **Информационный блок** — показывает расстояние, время в пути, коэффициент пробок и координаты точек

Цвет линии маршрута зависит от коэффициента загруженности (зелёный / жёлтый / красный); в бэкенде учёт текущей загруженности дорог заложен в коэффициенте `traffic_score`.

## 🤝 Правила участия

1. Создавайте issue перед началом работы над новой функцией
2. Все изменения вносятся через Pull Request
3. Пишите комментарии на русском языке
4. Следуйте именованию на английском (PEP 8)
5. Обновляйте `requirements.txt` при добавлении зависимостей
6. Не коммитьте `.env`, `venv/`, `__pycache__/`, `*.db`

## 📁 Структура проекта

```
botDrivee/
├── .github/workflows/ci-cd.yml   # CI/CD пайплайн
├── services/                      # fuel, traffic, twogis сервисы
├── templates/index.html           # Веб-интерфейс с картой 2GIS
├── botdrivee.db                   # SQLite база данных (в .gitignore)
├── data.py                        # Заказы, модели авто, коэффициенты
├── database.py                    # Работа с SQLite
├── logic.py                       # Бизнес-логика (заказы, LLM)
├── main.py                        # Точка входа FastAPI
├── voice.py                       # TTS и STT
├── requirements.txt               # Зависимости Python
├── стек.txt                       # Технологический стек
├── WORKFLOW.md                    # Этот документ
├── .gitignore                     # Исключает venv, cache, packages, *.db и т.д.
└── venv/                          # Виртуальное окружение (в .gitignore)
```

## 📞 Контакты

Вопросы по workflow — создавайте issue в репозитории.
git commit -m "feat: описание изменения"
git push origin feature/название-функции
```

### 5. Создание Pull Request

1. Откройте PR из `feature/название-функции` → `develop`
2. Опишите, что было изменено и почему
3. Дождитесь прохождения всех проверок CI (GitHub Actions)
4. Получите approval от как минимум 1 коллеги
5. Слейте PR через "Squash and merge"

### 6. Слияние develop → main

```bash
git checkout main
git pull origin main
git merge develop --no-ff
git push origin main
```

После слияния в `main` автоматически запускается деплой на Render.