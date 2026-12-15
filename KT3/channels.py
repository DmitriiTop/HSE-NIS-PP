from dataclasses import dataclass

from service import NotificationService, SenderFactory


@dataclass
class EmailSender:
    client: object

    def send(self, address: str, text: str) -> str:
        return self.client.send_email(address, text)


@dataclass
class SmsAdapter:
    client: object

    def send(self, address: str, text: str) -> str:
        payload = {"phone": address, "message": text}
        result = self.client.publish(payload)
        return result["id"]


def build_service(mail, sms, observers=(), extra=None):
    builders = {
        "email": lambda: EmailSender(mail),
        "sms": lambda: SmsAdapter(sms),
    }
    if extra:
        builders.update(extra)
    return NotificationService(SenderFactory(builders), observers)
