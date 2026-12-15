import argparse

from local_model import generate
from pipeline import answer, check, load_docs, retrieve

CASES = [
    ("Библиотека: срок выдачи книг?", None),
    ("Стипендия: размер выплаты и срок рассмотрения заявки?",
     "Стипендия | Размер выплаты: 6000 рублей в месяц; Стипендия | Срок рассмотрения заявки: 7 дней"),
    ("Общежитие: стоимость проживания?", "Общежитие | Стоимость проживания: 3500 рублей в неделю"),
    ("Библиотека: размер залога?", "Библиотека | Размер залога: 500 рублей"),
    ("Библиотека: срок выдачи книг?", "Библиотека | Срок выдачи книг: две недели"),
]


def run(question, facts, draft=None, model=None):
    context = retrieve(question, facts)
    print("\nВопрос:", question)
    for fact in context:
        print("Источник:", fact.source, fact.render())
    if not context:
        print("Поиск не нашёл подходящих записей.")
    if model and context:
        draft = generate(question, context, model)
    elif draft is None:
        draft = "\n".join(f.render() for f in context)
    results = check(draft, context)
    for claim, status, _ in results:
        print(f"  [{status}] {claim}")
    print(answer(results))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--question", help="Одна тема и названия полей")
    parser.add_argument("--draft", help="Проверяемый черновик")
    parser.add_argument("--model", help="Имя локальной модели Ollama")
    args = parser.parse_args()
    if args.draft is not None and args.model:
        parser.error("Выберите либо черновик, либо модель")
    if args.question is None and (args.model or args.draft is not None):
        parser.error("Укажите --question")
    facts = load_docs()
    if args.question is None:
        print("Офлайн-демо. Первый ответ извлекается из текста, остальные черновики заданы для проверки.")
        for question, draft in CASES:
            run(question, facts, draft)
    else:
        try:
            run(args.question, facts, args.draft, args.model)
        except (OSError, KeyError, ValueError) as error:
            parser.exit(1, f"Ошибка локальной модели: {error}. Проверьте Ollama или запустите без --model.\n")


if __name__ == "__main__":
    main()
