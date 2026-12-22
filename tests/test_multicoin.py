from copy import deepcopy
import unittest

from pydantic import ValidationError

from server.broker import d
from server.engine import Engine
from server.live import ELIGIBLE
from server.main import Command
from server.market import demo, ticker
from server.quant import MEMES, SYMBOLS, Config, Rules
from server.store import Store

NOW = 1800000000


class ConcurrentOrders(unittest.TestCase):
    def setUp(self):
        self.db = Store("sqlite://")
        self.addCleanup(self.db.db.dispose)
        self.e = Engine(self.db, "demo")
        self.now = NOW
        self.quotes, self.e.bars = demo(NOW)
        self.e.tick(self.quotes, NOW)
        self.configure(Config(strategies={}))

    def configure(self, cfg):
        self.command("pause")
        self.command("config", config=cfg)
        self.command("start")

    def command(self, action, **fields):
        self.e.command(Command(action=action, **fields), self.now)

    @property
    def account(self):
        return self.e.state["account"]

    def basket(self, *symbols, key="basket-1", amount=0):
        self.command(
            "basket", key=key, symbols=list(symbols), amount=amount, confirm=True
        )

    def tick(self, seconds):
        self.now = NOW + seconds
        fresh = deepcopy(self.quotes)
        for row in fresh.values():
            row["time"] = NOW + seconds
        self.e.tick(fresh, NOW + seconds)

    def breakout(self, symbol, multiple=3):
        series = self.e.bars[symbol]
        b = series[-2]
        price = max(x[2] for x in series[-22:]) * 1.03
        b[4] = b[2] = price
        b[5] = multiple * sum(x[5] for x in series[-22:-2]) / 20
        self.quotes[symbol].update(price=price, ask=price * 1.0002, bid=price * 0.9998)

    def test_simultaneous_automatic_entries_and_reconciliation(self):
        self.configure(
            Config(
                markets=["PEPE", "SHIB", "SOL"],
                strategies={"Breakout": 50, "Meme momentum": 70},
            )
        )
        for sym in ("SOL", "SHIB", "PEPE", "BTC"):
            self.breakout(sym)
        self.tick(2)
        self.assertEqual(self.e.signals["BTC"]["decision"], "HOLD")
        self.assertEqual(len(self.account["pending"]), 3)
        self.assertFalse(self.account["positions"])
        self.tick(6)
        p = self.account["positions"]
        self.assertEqual(set(p), {"SOL", "PEPE", "SHIB"})
        self.assertEqual(p["PEPE"]["strategy"], "Meme momentum")
        self.assertEqual(p["SHIB"]["strategy"], "Meme momentum")
        self.assertEqual(p["SOL"]["strategy"], "Breakout")
        self.assertLessEqual(
            sum(d(p[s]["qty"]) * d(p[s]["price"]) for s in ("SHIB", "PEPE")), 600
        )
        self.assertTrue(self.db.reconcile("demo", self.account))
        self.assertEqual(len(self.db.history("demo", "execution")), 3)
        self.tick(6)
        self.assertEqual(len(self.db.history("demo", "execution")), 3)
        recovered = Engine(self.db, "demo")
        self.assertFalse(recovered.state["running"])
        self.assertTrue(recovered.healthy)
        self.assertEqual(recovered.state["account"], self.account)

    def test_selection_does_not_prevent_exits(self):
        self.basket("ETH", "SHIB", amount=1)
        self.tick(3)
        self.configure(Config(markets=[], strategies={"Breakout": 40}))
        self.quotes["SHIB"]["bid"] *= 0.97
        self.quotes["SHIB"]["ask"] *= 0.97
        self.quotes["SHIB"]["price"] *= 0.97
        self.tick(6)
        self.tick(9)
        self.assertEqual(set(self.account["positions"]), {"ETH"})
        self.assertTrue(self.db.reconcile("demo", self.account))

    def test_market_and_strategy_boundaries(self):
        self.assertEqual(len(self.quotes), 18)
        self.assertTrue(MEMES.isdisjoint(ELIGIBLE))
        self.assertNotIn("SUI", MEMES)
        self.assertEqual(len(ELIGIBLE), 10)
        for symbols in (["PEPE", "PEPE"], ["unverified"]):
            with self.assertRaises(ValidationError):
                Config(markets=symbols)
        self.configure(Config(strategies={"Meme momentum": 60}))
        for sym in ("SUI", "BONK", "PENGU"):
            self.breakout(sym)
        self.quotes["PENGU"]["trades"] = 200
        self.tick(3)
        self.assertEqual(
            [o["symbol"] for o in self.account["pending"].values()], ["BONK"]
        )

    def test_pending_and_open_capacity(self):
        self.configure(Config(strategies={}, rules=Rules(slots=3, exposure=7)))
        self.basket("SOL", "DOGE", amount=300)
        with self.assertRaisesRegex(ValueError, "exposure"):
            self.command("order", key="extra", symbol="BTC", amount=150)
        self.command("order", key="third", symbol="ETH")
        self.assertEqual(d(self.account["pending"]["third"]["reserved"]), 100)
        with self.assertRaisesRegex(ValueError, "Position limit"):
            self.command("order", key="extra", symbol="BTC")
        self.command("cancel", key="third")
        self.command("order", key="extra", symbol="BTC")
        self.tick(5)
        self.assertEqual(set(self.account["positions"]), {"SOL", "DOGE", "BTC"})
        self.assertTrue(self.db.reconcile("demo", self.account))

    def test_atomic_basket_and_meme_limits(self):
        for pair in (
            ("SOL", "BTC", "PEPE", "SHIB", "DOGE"),
            ("SOL", "FAKE"),
            ("SOL", "SOL"),
            ("WIF",),
        ):
            with self.assertRaises(ValueError):
                self.basket(*pair)
            self.assertEqual(self.account["pending"], {})
            self.assertFalse(self.db.seen("basket-1"))
        with self.assertRaisesRegex(ValueError, "Meme exposure"):
            self.basket("FLOKI", "PENGU", amount=350)
        self.assertFalse(self.account["pending"])
        self.basket("FLOKI", "PENGU", amount=50)
        with self.assertRaisesRegex(ValueError, "repeated"):
            self.basket("BTC", "ETH")
        self.tick(4)
        with self.assertRaisesRegex(ValueError, "Meme position"):
            self.command("order", key="third", symbol="WIF")
        self.assertTrue(self.db.reconcile("demo", self.account))

    def test_basket_rechecks_each_market(self):
        self.basket("ETH", "PEPE", "DOGE", amount=1)
        self.quotes["PEPE"]["bidSize"] = 0
        self.tick(3)
        self.assertEqual(set(self.account["positions"]), {"ETH", "DOGE"})
        self.assertEqual(len(self.db.history("demo", "execution")), 2)
        self.assertFalse(self.account["pending"])
        self.assertTrue(self.db.reconcile("demo", self.account))

    def test_unconfirmed_and_stale_or_emergency_baskets(self):
        with self.assertRaises(ValueError):
            self.command("basket", key="x", symbols=["ETH", "DOGE"])
        self.basket("BTC", "BONK")
        self.command("stop")
        self.tick(5)
        self.assertFalse(self.account["pending"] or self.account["positions"])
        self.command("unlock")
        self.command("start")
        self.basket("BTC", "DOGE", key="second")
        self.e.tick(self.quotes, NOW + 22)
        self.assertFalse(
            self.e.state["running"]
            or self.account["pending"]
            or self.account["positions"]
        )

    def test_upgrade_retains_previous_universe(self):
        st = deepcopy(self.e.state)
        del st["config"]["markets"]
        del st["config"]["rules"]["memeSlots"]
        self.e.commit(st, [])
        restarted = Engine(self.db, "demo")
        self.assertEqual(len(restarted.state["config"]["markets"]), 12)
        self.assertNotIn("PEPE", restarted.state["config"]["markets"])
        self.assertEqual(restarted.state["config"]["rules"]["memeSlots"], 2)

    def test_kraken_ticker_set(self):
        data = {
            ("XDG" if sym == "DOGE" else sym) + "USD": {
                "c": [q["price"]],
                "a": [q["ask"], 0, q["askSize"]],
                "b": [q["bid"], 0, q["bidSize"]],
                "v": [0, 100],
                "p": [0, 1],
                "o": q["price"],
                "t": [0, 1000],
            }
            for sym, q in self.quotes.items()
        }
        self.assertEqual(ticker(data, NOW).keys(), SYMBOLS.keys())
        del data["SHIBUSD"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            ticker(data, NOW)
