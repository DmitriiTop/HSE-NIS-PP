import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone


def bucket(user):
    digest = hashlib.sha256(user.encode("utf-8")).hexdigest()
    return int(digest, 16) % 100


@dataclass(frozen=True)
class Flag:
    enabled: bool = False
    percent: int = 0
    testers: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError("enabled должен быть bool")
        if type(self.percent) is not int or not 0 <= self.percent <= 100:
            raise ValueError("Процент должен быть целым числом от 0 до 100")
        if not isinstance(self.testers, tuple) or not all(
            isinstance(u, str) and u.strip() for u in self.testers
        ):
            raise ValueError("Ожидается кортеж идентификаторов")

    def active(self, user):
        if not self.enabled or not user.strip():
            return False
        return user in self.testers or bucket(user) < self.percent

    def __str__(self):
        state = "ON" if self.enabled else "OFF"
        return f"{state} {self.percent}% [{', '.join(self.testers)}]"


@dataclass(frozen=True)
class Change:
    time: str
    actor: str
    before: Flag
    after: Flag
    reason: str


class FlagService:
    def __init__(self):
        self.current = Flag()
        self.history = []

    def change(self, flag, reason, actor="operator"):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.history.append(Change(now, actor, self.current, flag, reason))
        self.current = flag

    def stop(self, actor="operator"):
        old = self.current
        self.change(Flag(False, old.percent, old.testers), "Kill switch", actor)
