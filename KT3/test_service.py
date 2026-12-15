import unittest

import before
from channels import build_service
from extension import PushSender
from providers import MailClient, SmsClient
from service import Accepted, NotificationService, SenderFactory


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.mail = MailClient()
        self.sms = SmsClient()
        self.events = []
        self.service = build_service(self.mail, self.sms, [self.events.append])

    def test_equivalence(self):
        mail, sms = MailClient(), SmsClient()
        for channel in ("email", "sms", "sms", "email"):
            with self.subTest(channel=channel):
                expected = before.send(channel, "A", "B", mail, sms)
                self.assertEqual(self.service.send(channel, "A", "B"), expected)
        self.assertEqual(mail.sent, self.mail.sent)
        self.assertEqual(sms.sent, self.sms.sent)

    def test_email_only(self):
        self.service.send("email", "a@example.org", "Заказ")
        self.assertEqual(self.mail.sent, [("a@example.org", "Заказ")])
        self.assertEqual(self.sms.sent, [])

    def test_sms_format(self):
        self.service.send("sms", "123", "Код")
        self.assertEqual(self.sms.sent, [{"phone": "123", "message": "Код"}])
        self.assertEqual(self.mail.sent, [])

    def test_unknown_channel(self):
        with self.assertRaises(ValueError):
            self.service.send("push", "A", "B")
        self.assertEqual(self.events, [])

    def test_empty_input(self):
        for address, text in [(" ", "B"), ("A", "")]:
            with self.assertRaises(ValueError):
                self.service.send("email", address, text)
        self.assertEqual(self.mail.sent, [])

    def test_push_extension(self):
        queue = []
        app = build_service(self.mail, self.sms, extra={"push": lambda: PushSender(queue)})
        self.assertEqual(app.send("push", "device", "Готово"), "push-1")
        self.assertEqual(queue, [("device", "Готово")])

    def test_timeout_has_no_success_event(self):
        self.sms.available = False
        with self.assertRaises(TimeoutError):
            self.service.send("sms", "123", "Код")
        self.assertEqual(self.events, [])
        self.assertEqual(self.sms.sent, [])

    def test_two_observers(self):
        second = []
        app = build_service(self.mail, self.sms, [self.events.append, second.append])
        app.send("email", "A", "B")
        self.assertEqual(self.events, [Accepted("email", "mail-1")])
        self.assertEqual(self.events, second)

    def test_replace_sender(self):
        class FakeSender:
            def send(self, address, text):
                return "test-id"

        app = NotificationService(SenderFactory({"email": FakeSender}))
        self.assertEqual(app.send("email", "A", "B"), "test-id")

    def test_isolated_instances(self):
        other = build_service(MailClient(), SmsClient())
        self.service.send("email", "A", "B")
        self.assertEqual(other.send("email", "A", "B"), "mail-1")

    def test_observer_failure_after_acceptance(self):
        def broken(event):
            raise RuntimeError("Журнал недоступен")

        app = build_service(self.mail, self.sms, [broken])
        with self.assertRaises(RuntimeError):
            app.send("email", "A", "B")
        self.assertEqual(self.mail.sent, [("A", "B")])


if __name__ == "__main__":
    unittest.main()
