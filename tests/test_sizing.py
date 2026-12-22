import unittest
from decimal import Decimal as D
from types import SimpleNamespace

from server.live import construct
from server.quant import Rules
from server.sizing import estimate
from server.venues import Blocked


class SizingTests(unittest.TestCase):
    def setUp(self):
        self.v = SimpleNamespace(
            name="Kraken",
            sym="SOL",
            minimum=D(".05"),
            cost=D(".5"),
            tick=D(".01"),
            step=D(".00000001"),
        )
        self.q = dict(time=100, ask=57, bid=56.99, askSize=10, bidSize=10)
        self.r = Rules()

    def estimate(self, cash, now=101):
        return estimate(self.v, self.q, 90, D(cash), self.r, now)

    def test_small_account_minimum(self):
        s = self.estimate(33)
        self.assertIn("minimum", s["problem"])
        self.assertEqual(D(s["cap"]), D("1.32"))
        self.assertIsNone(self.estimate(100)["problem"])
        self.assertIsNone(self.estimate(s["minCash"])["problem"])
        self.assertIn("minimum", self.estimate(D(s["minCash"]) - D(".01"))["problem"])

    def test_stop_exit_must_cover_minimum(self):
        self.v.cost = D("10")
        with self.assertRaisesRegex(Blocked, "exit"):
            construct(self.v, self.q, "BUY", D("10.10"), 0.2, 0.5, rules=self.r)
        self.assertGreater(D(self.estimate(500)["minOrder"]), D("10.1"))

    def test_sell_not_subject_to_entry_guard(self):
        self.q["askSize"] = 0
        o = construct(self.v, self.q, "SELL", D(".1"), 0.2, 0.5, rules=self.r)
        self.assertEqual(D(o["qty"]), D(".1"))

    def test_too_thin_to_exit(self):
        self.q["bidSize"] = 0.1
        self.assertIn("exit depth", self.estimate(100)["problem"])

    def test_stale(self):
        with self.assertRaisesRegex(Blocked, "Stale"):
            self.estimate(100, 121)
