from dataclasses import dataclass
from typing import Protocol


class Sender(Protocol):
    def send(self, address: str, text: str) -> str: ...


@dataclass(frozen=True)
class Accepted:
    channel: str
    receipt: str


class SenderFactory:
    def __init__(self, builders):
        self.builders = dict(builders)

    def create(self, channel: str) -> Sender:
        if channel not in self.builders:
            raise ValueError(f"Неизвестный канал: {channel}")
        return self.builders[channel]()


class NotificationService:
    def __init__(self, factory, observers=()):
        self.factory = factory
        self.observers = tuple(observers)

    def send(self, channel, address, text):
        if not address.strip() or not text.strip():
            raise ValueError("Нужны адрес и текст")

        sender = self.factory.create(channel)
        receipt = sender.send(address, text)
        event = Accepted(channel, receipt)
        for observer in self.observers:
            observer(event)
        return receipt
