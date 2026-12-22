"""Entry policies on controlled, closed candles. No external account."""

import unittest
from copy import deepcopy
from decimal import Decimal

from server.engine import Engine
from server.main import Command
from server.quant import Config, assess
from server.selection import estimate
from server.store import Store
from tests.test_memes import NOW, trend


def breakout(extended=False, symbol="SOL"):
    # Price climbs only in the final 30 minutes. Optional older uptrend
    # provides disjoint outcomes beyond the default 500-bar search window.
    bars = []
    price = 10
    for i in range(719):
        opening = price
        price *= 1.0017 if i >= 689 or (extended and i < 195) else 0.9999
        bars.append(
            [
                NOW - (719 - i) * 60,
                opening,
                max(price, opening),
                min(price, opening),
                price,
                100000,
            ]
        )
    bars[-1][5] *= 2
    _, q = trend(symbol, 0.001)
    q.update(price=price, ask=price * 1.0002, bid=price * 0.9998)
    return bars, q


class PaperTrialTests(unittest.TestCase):
    def setUp(self):
        self.db = Store("sqlite://")
        self.addCleanup(self.db.db.dispose)
        self.e = Engine(self.db, "paper")
        self.bars, self.q = breakout()
        self.e.bars["SOL"] = self.bars + [[NOW, 1, 1, 1, 1, 0]]
        self.tick(0)

    def tick(self, secs):
        self.e.tick({"SOL": dict(self.q, time=NOW + secs)}, NOW + secs)

    def start(self):
        self.e.command(Command(action="enableTrials"), NOW)
        self.e.command(Command(action="start"), NOW)
        self.tick(2)

    def test_extended_search_can_find_standard_entry(self):
        older, q = breakout(True)
        cfg = Config(botChooses=True)
        self.assertEqual(assess(q, older[-500:], cfg, NOW)["decision"], "HOLD")
        s = assess(q, older, cfg, NOW)
        self.assertEqual(s["decision"], "BUY")
        self.assertEqual(s["edge"]["bars"], 719)
        self.assertGreaterEqual(s["edge"]["samples"], 8)
        self.assertNotIn("trial", s)
        self.e.bars["SOL"] = older + [[NOW, 1, 1, 1, 1, 0]]
        self.e.command(Command(action="start"), NOW)
        self.tick(2)
        self.tick(6)
        self.assertIn("SOL", self.e.state["account"]["positions"])
        self.assertTrue(self.db.reconcile("paper", self.e.state["account"]))

    def test_quarter_size_trial_and_restart(self):
        original = deepcopy(self.e.state["config"])
        self.assertFalse(original["paperTrials"])
        self.assertEqual(self.e.selection(NOW)["groups"]["Too few matches"], ["SOL"])
        self.start()
        self.assertEqual(self.e.state["config"], dict(original, paperTrials=True))
        [buy] = self.e.state["account"]["pending"].values()
        self.assertTrue(buy["trial"])
        self.assertEqual(Decimal(buy["reserved"]), Decimal("62.5"))
        self.assertIsNone(buy["edge"]["adjusted"])
        self.assertEqual(self.e.selection(NOW + 2)["groups"]["Held or queued"], ["SOL"])
        with self.assertRaisesRegex(ValueError, "Pause"):
            self.e.command(Command(action="disableTrials"), NOW + 3)
        self.tick(5)
        position = self.e.state["account"]["positions"]["SOL"]
        self.assertTrue(position["trial"])
        self.assertTrue(62 < float(position["basis"]) < 63)
        self.assertTrue(self.db.reconcile("paper", self.e.state["account"]))
        restored = Engine(self.db, "paper")
        self.assertFalse(restored.state["running"])
        self.assertTrue(restored.state["config"]["paperTrials"])
        restored.command(Command(action="disableTrials"), NOW + 6)
        self.assertEqual(restored.state["config"], original)
        with self.assertRaisesRegex(ValueError, "Fresh data"):
            restored.command(Command(action="start"), NOW + 7)
        restored.bars = self.e.bars
        restored.tick({"SOL": dict(self.q, time=NOW + 7)}, NOW + 7)
        # An existing position still follows its stop after policy changes.
        restored.command(Command(action="start"), NOW + 8)
        for t in [10, 15]:
            restored.tick(
                {"SOL": dict(self.q, time=NOW + t, bid=9.399, price=9.4, ask=9.401)},
                NOW + t,
            )
        self.assertFalse(restored.state["account"]["positions"])
        sell, buy = self.db.history("paper", "execution")
        self.assertTrue(buy["trial"] and sell["trial"])
        self.assertEqual(sell["reason"], "Stop loss")
        self.assertTrue(self.db.reconcile("paper", restored.state["account"]))

    def test_signal_loss_or_change_of_policy_cancels_order(self):
        self.start()
        self.e.bars["SOL"] = self.e.bars["SOL"][-120:]
        self.tick(5)
        self.assertFalse(self.e.state["account"]["positions"])
        self.assertFalse(self.e.state["account"]["pending"])
        self.assertIn("Signal expired", self.db.history("paper", "order")[0]["error"])
        self.assertFalse(self.db.history("paper", "execution"))

    def test_emergency_and_mode_isolation(self):
        self.start()
        self.e.command(Command(action="stop"), NOW + 3)
        self.tick(6)
        self.assertFalse(self.e.state["account"]["pending"])
        self.assertFalse(self.db.history("paper", "execution"))
        self.assertFalse(self.e.selection(NOW + 6)["candidates"])
        demo = Engine(self.db, "demo")
        with self.assertRaisesRegex(ValueError, "paper mode"):
            demo.command(Command(action="enableTrials"), NOW)
        self.assertFalse(Config(autoPick=True, paperTrials=True).paperTrials)
        cfg = Config(botChooses=True, paperTrials=True)
        with self.assertRaisesRegex(ValueError, "restricted"):
            demo.command(Command(action="config", config=cfg), NOW)
        for source in ["Coinbase", "Demo"]:
            self.assertEqual(
                assess(dict(self.q, source=source), self.bars, cfg, NOW)["decision"],
                "HOLD",
            )

    def test_no_trial_if_estimate_exists_but_loses_after_costs(self):
        bars, q = trend("SOL", 0.0015)
        cfg = Config(botChooses=True, paperTrials=True)
        cfg.rules.slippage = 0.8
        s = assess(q, self.bars[:219] + bars, cfg, NOW)
        self.assertEqual(s["edge"], estimate(bars, s["spread"], cfg.rules))
        self.assertEqual(s["edge"]["bars"], 500)
        self.assertLess(s["edge"]["adjusted"], 0)
        self.assertEqual(s["decision"], "HOLD")
        self.assertNotIn("trial", s)

    def test_safety_cost_and_continuity_still_apply(self):
        cfg = Config(botChooses=True, paperTrials=True)
        self.assertEqual(assess(self.q, self.bars, cfg, NOW + 21)["decision"], "REJECT")
        self.assertEqual(
            assess(dict(self.q, askSize=0), self.bars, cfg, NOW)["decision"], "REJECT"
        )
        self.assertEqual(
            assess(self.q, self.bars[:-91] + self.bars[-90:], cfg, NOW)["decision"],
            "HOLD",
        )
        gap = self.bars[:-100] + self.bars[-99:]
        self.assertIsNone(estimate(gap, 0.04, cfg.rules)["adjusted"])
        cfg.rules.slippage = 0.6
        self.assertEqual(assess(self.q, self.bars, cfg, NOW)["decision"], "HOLD")
        cfg.strategies = {}
        self.assertEqual(assess(self.q, self.bars, cfg, NOW)["decision"], "HOLD")
        self.assertEqual(
            self.e.selection(NOW + 21)["groups"],
            {"Waiting for data": list(self.e.markets)},
        )

    def test_regular_orders_have_priority_and_meme_rules_hold(self):
        bars, q = breakout(symbol="PEPE")
        self.e.bars["PEPE"] = bars + [[NOW, 1, 1, 1, 1, 0]]
        standard, btc = trend("BTC", 0.0012)
        self.e.bars["BTC"] = standard + [[NOW, 1, 1, 1, 1, 0]]
        cfg = Config(botChooses=True, paperTrials=True)
        cfg.rules.memeSlots = 0
        self.e.command(Command(action="config", config=cfg), NOW)
        self.e.command(Command(action="start"), NOW)
        self.e.tick(
            {
                k: dict(x, time=NOW + 2)
                for k, x in [("SOL", self.q), ("BTC", btc), ("PEPE", q)]
            },
            NOW + 2,
        )
        orders = list(self.e.state["account"]["pending"].values())
        self.assertEqual([o["symbol"] for o in orders], ["BTC", "SOL"])
        self.assertNotIn("trial", orders[0])
        self.assertTrue(orders[1]["trial"])
        self.assertEqual(self.e.signals["PEPE"]["reason"], "Meme position limit")
        groups = self.e.selection(NOW + 2)["groups"]
        self.assertEqual(groups["Risk or capacity limit"], ["PEPE"])
        self.assertCountEqual(
            [x for group in groups.values() for x in group], self.e.markets
        )
