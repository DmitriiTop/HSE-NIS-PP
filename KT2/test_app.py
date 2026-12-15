import unittest

from app import create_app, database
from demo import request


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.db = database()
        self.addCleanup(self.db.close)
        self.app = create_app(self.db)

    def test_owner(self):
        code, _, data = request(self.app, "/orders/101")
        self.assertEqual((code, data), (200, {"id": 101, "item": "Книга"}))

    def test_second_owner(self):
        self.assertEqual(request(self.app, "/orders/102", "boris")[0], 200)

    def test_foreign_order(self):
        code, _, data = request(self.app, "/orders/102")
        self.assertEqual(code, 404)
        self.assertEqual(data, {"error": "Заказ не найден"})

    def test_missing_and_foreign_look_the_same(self):
        self.assertEqual(request(self.app, "/orders/999"),
                         request(self.app, "/orders/102"))

    def test_no_store(self):
        for path in ["/orders/101", "/orders/102"]:
            with self.subTest(path=path):
                headers = request(self.app, path)[1]
                self.assertEqual(headers.get("Cache-Control"), "no-store")
                self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

    def test_anonymous(self):
        self.assertEqual(request(self.app, "/orders/101", None)[0], 401)

    def test_invalid_id(self):
        self.assertEqual(request(self.app, "/orders/abc")[0], 400)

    def test_read_only_api(self):
        self.assertEqual(request(self.app, "/orders/101", method="POST")[0], 405)


if __name__ == "__main__":
    unittest.main()
