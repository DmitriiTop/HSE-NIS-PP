def send(channel, address, text, mail, sms):
    if not address.strip() or not text.strip():
        raise ValueError("Нужны адрес и текст")

    if channel == "email":
        return mail.send_email(address, text)
    elif channel == "sms":
        return sms.publish({"phone": address, "message": text})["id"]
    else:
        raise ValueError(f"Неизвестный канал: {channel}")
