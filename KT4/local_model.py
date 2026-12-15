import json
from urllib.request import Request, urlopen


def generate(question, context, model):
    evidence = "\n".join(f.render() for f in context)
    prompt = (
        "Ответь на вопрос по записям. Верни только подходящие записи дословно. "
        "Формат каждой строки: Тема | Поле: значение. Одна строка на факт. "
        "Если ответа нет, верни НЕТ ДАННЫХ.\n"
        f"Записи:\n{evidence}\nВопрос: {question}"
    )
    payload = {"model": model, "prompt": prompt, "stream": False,
               "think": False, "options": {"temperature": 0, "num_predict": 250}}
    request = Request("http://127.0.0.1:11434/api/generate",
                      data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.load(response)["response"]
