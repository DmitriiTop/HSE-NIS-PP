import io
import unittest
from contextlib import redirect_stdout

from delivery import DeliveryError, calculate, fixed_delivery, measure, new_delivery
from flags import Flag, FlagService, bucket
from main import auto, execute


class FlagTests(unittest.TestCase):
    def test_default(self):
        self.assertFalse(Flag().active("user35"))

    def test_off_overrides(self):
        self.assertFalse(Flag(False, 100, ("user1",)).active("user1"))

    def test_allowlist(self):
        flag = Flag(True, 0, ("user1",))
        self.assertTrue(flag.active("user1"))
        self.assertFalse(flag.active("user2"))

    def test_union(self):
        flag = Flag(True, 10, ("user1",))
        self.assertTrue(flag.active("user1"))
        self.assertTrue(flag.active("user35"))
        self.assertEqual(measure(flag).exposed, 88)

    def test_missing_identity(self):
        self.assertFalse(Flag(True, 100).active(" "))

    def test_bad_percent(self):
        for number in [-1, 101, 2.5, True]:
            with self.subTest(number=number), self.assertRaises(ValueError):
                Flag(True, number)

    def test_stable_group(self):
        self.assertEqual([bucket("user1") for _ in range(10)], [40] * 10)

    def test_threshold(self):
        self.assertFalse(Flag(True, 40).active("user1"))
        self.assertTrue(Flag(True, 41).active("user1"))

    def test_nested_groups(self):
        a, b = Flag(True, 10), Flag(True, 50)
        users = [f"user{i}" for i in range(1, 1001)]
        self.assertLess({u for u in users if a.active(u)}, {u for u in users if b.active(u)})

    def test_price(self):
        self.assertEqual(calculate(Flag(), "user1", 5), 300)
        self.assertEqual(calculate(Flag(True, 100), "user1", 5), 250)

    def test_weight_boundary(self):
        self.assertEqual(new_delivery(20), 400)
        with self.assertRaises(DeliveryError):
            new_delivery(21)

    def test_reference_counts(self):
        for p, count, errors in [(0, 0, 0), (10, 87, 24), (50, 499, 87), (100, 1000, 200)]:
            with self.subTest(percent=p):
                stats = measure(Flag(True, p))
                self.assertEqual((stats.exposed, stats.errors), (count, errors))

    def test_stop(self):
        service = FlagService()
        service.change(Flag(True, 10), "test")
        with self.assertRaises(DeliveryError):
            calculate(service.current, "user35", 25)
        service.stop()
        self.assertEqual(calculate(service.current, "user35", 25), 300)
        self.assertEqual(service.current.percent, 10)
        self.assertEqual(measure(service.current).errors, 0)

    def test_audit(self):
        service = FlagService()
        service.change(Flag(True, 50), "trial", "author")
        service.stop()
        first, second = service.history
        self.assertEqual(first.actor, "author")
        self.assertEqual(first.after, second.before)
        self.assertFalse(second.after.enabled)

    def test_auto_stop(self):
        with redirect_stdout(io.StringIO()):
            service = auto(new_delivery)
        self.assertEqual([r.after for r in service.history], [Flag(True, 10), Flag(False, 10)])

    def test_fixed(self):
        with redirect_stdout(io.StringIO()):
            service = auto(fixed_delivery)
        self.assertEqual([r.after.percent for r in service.history], [10, 50, 100])
        self.assertTrue(service.current.enabled)
        self.assertEqual(fixed_delivery(25), 450)
        self.assertEqual(measure(service.current, fixed_delivery).errors, 0)

    def test_demo_isolation(self):
        service = FlagService()
        with redirect_stdout(io.StringIO()):
            for cmd in "289":
                execute(service, cmd)
        self.assertEqual(service.current, Flag(True, 0, ("user1",)))
        self.assertEqual(len(service.history), 1)


if __name__ == "__main__":
    unittest.main()
