import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, "cache")
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

TWOGIS_KEY = os.getenv("TWOGIS_KEY", "1b17b86f-9241-4640-a1f4-ac199467aae6")
OPENROUTER_KEY = os.getenv("OPENROUTER_KEY", "99b9b9df-c5ef-479c-ac72-79e49cb26930")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-chat")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
OLLAMA_FALLBACK_MODEL = os.getenv("OLLAMA_FALLBACK_MODEL", "gemma4:12b")

SHIFT_DIR = os.path.join(BASE_DIR, "final_shift")
LOG_PATH = os.path.join(BASE_DIR, "log.csv")
YAKUTSK_CENTER = (129.732, 62.027)
DEFAULT_CAR = "Toyota Camry 2020"
FUEL_PRICE_RUB = 76
