import argparse

from delivery import DeliveryError, calculate, fixed_delivery, measure, new_delivery
from flags import Flag, FlagService, bucket

STEPS = {
    "1": (Flag(), "Исходное состояние"),
    "2": (Flag(True, 0, ("user1",)), "Только тестировщик"),
    "3": (Flag(True, 10), "Rollout 10%"),
    "4": (Flag(True, 50), "Моделирование 50%"),
    "5": (Flag(True, 100), "Моделирование 100%"),
}

MENU = """
1  Сбросить флаг        2  Только user1
3  Включить 10%         4  Смоделировать 50%
5  Смоделировать 100%   6  Kill switch
7  История              8  Автотест выпуска с дефектом
9  Отдельный выпуск исправленной версии
0  Выход"""

HEAVY = next(f"user{i}" for i in range(5, 1001, 5) if bucket(f"user{i}") < 10)


def show(flag):
    print("Флаг:", flag)
    for user, weight in [("user1", 5), ("user2", 5), (HEAVY, 25)]:
        version = "V2" if flag.active(user) else "V1"
        try:
            result = f"{calculate(flag, user, weight)} руб."
        except DeliveryError as error:
            result = str(error)
        print(f"{user} | группа {bucket(user)} | {weight} кг | {version} | {result}")
    stats = measure(flag)
    print(stats)
    if stats.errors:
        print("Есть ошибки. Рекомендация: 6 — остановить выпуск.")


def auto(candidate):
    service = FlagService()
    print("Отдельный прогон:", candidate.__name__)
    for percent in (10, 50, 100):
        service.change(Flag(True, percent), f"Этап {percent}%", "auto")
        stats = measure(service.current, candidate)
        print(f"{percent}% → {stats}")
        if stats.errors:
            service.stop("auto")
            print("Автооткат →", measure(service.current, candidate))
            break
    return service


def history(service):
    if not service.history:
        print("История пуста")
    for item in service.history:
        print(f"{item.time} {item.actor} | {item.before} → {item.after} | {item.reason}")


def execute(service, command):
    if command in STEPS:
        service.change(*STEPS[command])
    elif command == "6":
        service.stop()
    elif command == "7":
        history(service)
        return
    elif command in ("8", "9"):
        candidate = new_delivery if command == "8" else fixed_delivery
        history(auto(candidate))
        print("Состояние ручного режима сохранено:", service.current)
        return
    else:
        print("Выберите пункт меню от 0 до 9")
        return
    show(service.current)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Выполнить показ без ввода")
    args = parser.parse_args()
    service = FlagService()
    if args.demo:
        for command in "1236789":
            print("\nКоманда", command)
            execute(service, command)
        return
    print("Feature flags | Расчёт доставки")
    while True:
        print(MENU)
        try:
            command = input("Действие: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if command == "0":
            break
        execute(service, command)


if __name__ == "__main__":
    main()
