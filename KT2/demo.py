import json
from contextlib import closing
from wsgiref.util import setup_testing_defaults

from app import create_app, database


def request(app, path, user="anna", method="GET"):
    env = {}
    setup_testing_defaults(env)
    env.update(PATH_INFO=path, REQUEST_METHOD=method, REMOTE_USER=user)
    response = {}

    def start_response(status, headers):
        response["code"] = int(status.split()[0])
        response["headers"] = dict(headers)

    body = b"".join(app(env, start_response))
    return response["code"], response["headers"], json.loads(body)


def compare(title, before, after, path):
    print(f"\n{title}\nanna | GET {path}")
    for label, app in [("До", before), ("После", after)]:
        code, headers, body = request(app, path)
        cache = headers.get("Cache-Control", "отсутствует")
        print(f"{label}: HTTP {code} | {body} | Cache-Control: {cache}")


def main():
    with closing(database()) as db:
        fixed = create_app(db)
        print("Контрольный запрос — свой заказ")
        code, _, data = request(fixed, "/orders/101")
        print(f"anna | GET /orders/101 | HTTP {code} | {data}")
        compare("1. A01 — проверка владельца", create_app(db, check_owner=False),
                fixed, "/orders/102")
        compare("2. A02 — запрет хранения ответа", create_app(db, protect_cache=False),
                fixed, "/orders/101")


if __name__ == "__main__":
    main()
