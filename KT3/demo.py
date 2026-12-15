import before
from channels import build_service
from extension import PushSender
from providers import MailClient, SmsClient


def main():
    text = "Заказ 42 готов"
    cases = [("email", "anna@example.org"), ("sms", "+70000000000")]
    old_mail, old_sms = MailClient(), SmsClient()
    mail, sms = MailClient(), SmsClient()
    events = []
    service = build_service(mail, sms, [events.append])

    print("1. Один запрос в двух реализациях")
    for channel, address in cases:
        old = before.send(channel, address, text, old_mail, old_sms)
        new = service.send(channel, address, text)
        print(f"{channel}: до = {old}, после = {new}, совпадение = {old == new}")
    print("Данные для SMS:", sms.sent[0])

    print("\n2. Подключение push")
    try:
        service.send("push", "device-7", text)
    except ValueError as error:
        print("До регистрации:", error)
    queue = []
    extended = build_service(mail, sms, [events.append],
                             extra={"push": lambda: PushSender(queue)})
    print("После регистрации:", extended.send("push", "device-7", text))
    print("Локальная очередь:", queue)

    print("\n3. Отказ провайдера")
    sms.available = False
    count = len(events)
    try:
        extended.send("sms", cases[1][1], text)
    except TimeoutError as error:
        print(error)
    print(f"Событий принятия до сбоя: {count}, после: {len(events)}")
    print("Журнал:", [event.receipt for event in events])


if __name__ == "__main__":
    main()
