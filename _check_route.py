import requests

phrase = "Найди мне заказ с адреса Свердлова 18 ст1 г.Якутск до Аэропорта г.Якутск"
response = requests.post("http://127.0.0.1:8000/api/voice/command", data={"text": phrase}, timeout=60)
print(response.status_code)
body = response.json()["data"]
print(body.get("action"))
print(body.get("reply"))
print((body.get("data") or {}).get("custom_route"))
