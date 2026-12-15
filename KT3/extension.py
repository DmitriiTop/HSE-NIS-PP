class PushSender:
    def __init__(self, queue):
        self.queue = queue

    def send(self, address: str, text: str) -> str:
        self.queue.append((address, text))
        return f"push-{len(self.queue)}"
