import asyncio
from voice import speech_to_text, text_to_speech
from services.deepseek_service import call_deepseek

# Команда -> действие (алгоритм)
VOICE_COMMANDS = {
    "подбор заказа": "best_order",
    "найти заказ": "best_order",
    "лучший заказ": "best_order",
    "цена": "price_estimate",
    "стоимость": "price_estimate",
    "оценка цены": "price_estimate",
    "список заказов": "list_orders",
    "заказы": "list_orders",
    "локация": "location",
    "местоположение": "location",
    "адрес": "geocode",
    "геокод": "geocode",
    "навигация": "navigation",
    "маршрут": "navigation",
}


def classify_voice_command(text: str) -> str | None:
    """
    Определить алгоритм по голосовой команде (текст после STT).
    Возвращает имя действия или None, если команда не распознана.
    """
    text_lower = text.lower().strip()
    for command, action in VOICE_COMMANDS.items():
        if command in text_lower:
            return action
    return None


async def process_voice_request(audio_path: str, output_audio: str = "response.mp3") -> dict:
    """
    Полный конвейер голосового запроса:
    1. STT (голос -> текст через faster-whisper)
    2. Классификация команды -> выбор алгоритма
    3. Если алгоритм не найден -> ответ через нейросеть DeepSeek
    4. TTS (текст -> голос через edge-tts)
    """
    # Шаг 1: распознавание речи
    try:
        recognized_text = speech_to_text(audio_path)
    except Exception as e:
        return {
            "status": "error",
            "step": "stt",
            "error": f"Ошибка распознавания речи: {str(e)}",
        }

    if not recognized_text or not recognized_text.strip():
        return {
            "status": "error",
            "step": "stt",
            "error": "Речь не распознана, повторите попытку.",
            "recognized_text": "",
        }

    # Шаг 2: классификация команды
    action = classify_voice_command(recognized_text)

    if action is None:
        # Шаг 3: fallback через нейросеть DeepSeek
        system_prompt = (
            "Ты голосовой помощник сервиса такси botDrivee в Якутске. "
            "Пользователь сказал что-то, что не совпадает с известными командами. "
            "Ответь кратко по-русски, уточни, что именно нужно: подбор заказа, "
            "оценка цены, список заказов, определение адреса или навигация."
        )
        llm_response = call_deepseek(recognized_text, system_prompt=system_prompt)

        # Озвучиваем ответ нейросети
        try:
            await text_to_speech(llm_response, output_audio)
        except Exception:
            pass

        return {
            "status": "fallback_llm",
            "step": "llm",
            "recognized_text": recognized_text,
            "response": llm_response,
            "audio_file": output_audio,
        }

    # Шаг 3: сформировать текстовый ответ для выбранного алгоритма
    response_text = f"Команда распознана: {recognized_text}. Выполняется алгоритм: {action}."

    try:
        await text_to_speech(response_text, output_audio)
    except Exception:
        pass

    return {
        "status": "success",
        "step": "completed",
        "action": action,
        "recognized_text": recognized_text,
        "response": response_text,
        "audio_file": output_audio,
    }