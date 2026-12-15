from dataclasses import dataclass


class DeliveryError(Exception):
    pass


def old_delivery(weight):
    return 300


def new_delivery(weight):
    if weight > 20:
        raise DeliveryError("Вес превышает 20 кг")
    return 200 + 10 * weight


def fixed_delivery(weight):
    return 200 + 10 * weight


def calculate(flag, user, weight, candidate=new_delivery):
    if flag.active(user):
        return candidate(weight)
    return old_delivery(weight)


@dataclass
class Stats:
    total: int = 0
    exposed: int = 0
    errors: int = 0

    def __str__(self):
        affected = f"{self.errors / self.exposed:.1%}" if self.exposed else "—"
        return (f"V1: {self.total - self.exposed} | V2: {self.exposed} "
                f"({self.exposed / self.total:.1%}) | Ошибок: {self.errors} "
                f"({self.errors / self.total:.1%}) | Ошибки V2: {affected}")


def measure(flag, candidate=new_delivery, size=1000):
    if size < 1:
        raise ValueError("Нужен хотя бы один пользователь")
    stats = Stats(total=size)
    for i in range(1, size + 1):
        user = f"user{i}"
        weight = 25 if i % 5 == 0 else 5
        if flag.active(user):
            stats.exposed += 1
        try:
            calculate(flag, user, weight, candidate)
        except DeliveryError:
            stats.errors += 1
    return stats
