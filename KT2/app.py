import json
import re
import sqlite3
from http import HTTPStatus


def database():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, owner TEXT, item TEXT)")
    db.executemany("INSERT INTO orders VALUES (?, ?, ?)", [
        (101, "anna", "Книга"),
        (102, "boris", "Наушники"),
    ])
    db.execute("PRAGMA query_only = ON")
    return db


def create_app(db, *, check_owner=True, protect_cache=True):
    def lookup(path, user):
        match = re.fullmatch(r"/orders/([1-9][0-9]{0,8})", path)
        if not match:
            return 400, {"error": "Некорректный путь или номер заказа"}
        if not user:
            return 401, {"error": "Требуется вход"}

        order_id = int(match.group(1))
        sql = "SELECT id, item FROM orders WHERE id = ?"
        params = [order_id]
        if check_owner:
            sql += " AND owner = ?"
            params.append(user)

        row = db.execute(sql, params).fetchone()
        if row is None:
            return 404, {"error": "Заказ не найден"}
        return 200, {"id": row[0], "item": row[1]}

    def application(environ, start_response):
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("X-Content-Type-Options", "nosniff"),
        ]
        if protect_cache:
            headers.append(("Cache-Control", "no-store"))

        if environ["REQUEST_METHOD"] == "GET":
            code, data = lookup(environ["PATH_INFO"], environ.get("REMOTE_USER"))
        else:
            code, data = 405, {"error": "Допускается только GET"}
            headers.append(("Allow", "GET"))

        if code == 401:
            headers.append(("WWW-Authenticate", 'Bearer realm="orders"'))
        start_response(f"{code} {HTTPStatus(code).phrase}", headers)
        return [json.dumps(data, ensure_ascii=False).encode("utf-8")]

    return application
