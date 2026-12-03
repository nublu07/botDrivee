import os
import requests

DEEPSEEK_API_KEY = "99b9b9df-c5ef-479c-ac72-79e49cb26930"
DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"


def call_deepseek(prompt: str, system_prompt: str | None = None) -> str:
    """
    Отправить запрос в нейросеть DeepSeek (DIPSIK) по API ключу.
    Используется как fallback, когда голосовой ввод не распознан или
    алгоритм не может быть выбран автоматически.
    """
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        resp = requests.post(
            DEEPSEEK_URL,
            headers=headers,
            json={"model": "deepseek-chat", "messages": messages, "temperature": 0.7},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return f"Ошибка нейросети DeepSeek: {str(e)}"