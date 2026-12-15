class MailClient:
    def __init__(self):
        self.sent = []

    def send_email(self, address, text):
        self.sent.append((address, text))
        return f"mail-{len(self.sent)}"


class SmsClient:
    def __init__(self, available=True):
        self.available = available
        self.sent = []

    def publish(self, payload):
        if not self.available:
            raise TimeoutError("SMS-провайдер не ответил")
        self.sent.append(payload)
        return {"id": f"sms-{len(self.sent)}"}
