import os
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from server import main, market, quant, replay
from server.broker import d
from server.engine import Engine
from server.main import Command
from server.store import Store

NOW = 1800000000


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.db = Store("sqlite://")
        self.e = Engine(self.db, "demo")
        self.q, self.e.bars = market.demo(NOW)
        self.e.tick(self.q, NOW)
        self.command("config", config=quant.Config(strategies={}))
        self.command("start")

    def command(self, action, **options):
        self.e.command(Command(action=action, **options), NOW)

    def advance(self, seconds, price=None):
        q = deepcopy(self.q)
        for row in q.values():
            row.update(time=NOW + seconds)
        if price:
            q["SOL"].update(price=price, ask=price * 1.0002, bid=price * 0.9998)
        self.e.tick(q, NOW + seconds)

    def buy(self, **opts):
        self.command("order", symbol="SOL", key="test1", **opts)

    @property
    def a(self):
        return self.e.state["account"]

    def test_assessment(self):
        s = self.e.signals["SOL"]
        self.assertEqual(s["risk"], 0)
        self.assertIn("vwap", s["features"])
        self.assertTrue(0 <= s["score"] <= 100)

    def test_duplicate_and_delayed_fill(self):
        self.buy()
        self.advance(0)
        self.assertFalse(self.a["positions"])
        with self.assertRaisesRegex(ValueError, "repeated"):
            self.buy()
        self.advance(5)
        self.assertEqual(len(self.db.history("demo", "execution")), 1)

    def test_position_cap(self):
        with self.assertRaisesRegex(ValueError, "allocation"):
            self.buy(amount=401)
        self.buy()
        self.advance(1)
        self.assertLess(d(self.a["positions"]["SOL"]["basis"]), d(402))
        with self.assertRaisesRegex(ValueError, "held"):
            self.command("order", symbol="SOL", key="again")

    def test_roundtrip(self):
        self.buy()
        self.advance(2)
        self.e.command(
            Command(action="order", symbol="SOL", side="SELL", key="exit"), NOW + 2
        )
        self.advance(5)
        self.assertFalse(self.a["positions"])
        self.assertLess(d(self.a["cash"]), 10000)
        self.assertAlmostEqual(d(self.a["cash"]) - 10000, d(self.a["realized"]))
        self.assertTrue(self.db.reconcile("demo", self.a))
        self.assertGreater(d(self.a["fees"]), 0)

    def test_partial(self):
        self.q["SOL"]["askSize"] = 1
        self.buy()
        self.advance(2)
        self.assertEqual(d(self.a["positions"]["SOL"]["qty"]), d(".25"))
        self.assertIn("Partial", self.db.history("demo", "execution")[0]["status"])

    def test_stale(self):
        self.buy()
        self.e.tick(self.q, NOW + 21)
        self.assertFalse(self.e.state["running"])
        self.assertFalse(self.a["pending"])
        with self.assertRaises(ValueError):
            self.e.command(Command(action="start"), NOW + 30)

    def test_crash_stop(self):
        self.buy()
        self.advance(3)
        self.advance(8, self.q["SOL"]["price"] * 0.94)
        self.assertEqual(next(iter(self.a["pending"].values()))["reason"], "Stop loss")
        self.advance(11, self.q["SOL"]["price"] * 0.93)
        self.assertFalse(self.a["positions"])

    def test_emergency(self):
        self.buy(limit=1)
        self.advance(3)
        self.assertTrue(self.a["pending"])
        self.command("stop")
        self.advance(5)
        self.assertFalse(self.a["pending"])
        self.assertFalse(self.e.state["running"])
        with self.assertRaises(ValueError):
            self.command("start")
        self.command("unlock")
        self.assertFalse(self.e.state["running"])

    def test_cancel(self):
        self.buy(limit=1)
        self.command("cancel", key="test1")
        self.advance(5)
        self.assertFalse(self.a["positions"])

    def test_expiry(self):
        self.buy(limit=1)
        self.advance(301)
        self.assertEqual(self.db.history("demo", "order")[0]["error"], "Order expired")

    def test_restart(self):
        self.buy()
        self.advance(2)
        e = Engine(self.db, "demo")
        self.assertFalse(e.state["running"])
        self.assertEqual(e.state["account"]["positions"], self.a["positions"])
        self.assertTrue(e.healthy)

    def test_tamper(self):
        self.a["cash"] = "20000"
        self.db.save("demo", self.e.state, [])
        e = Engine(self.db, "demo")
        self.assertFalse(e.healthy)
        self.assertTrue(e.state["emergency"])

    def test_outage(self):
        self.buy()
        with patch.object(self.db, "save", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.advance(2)
        self.assertFalse(self.e.healthy)
        self.assertFalse(self.a["positions"])
        self.assertFalse(self.e.state["running"])

    def test_missing_history(self):
        self.e.bars.clear()
        self.advance(1)
        with self.assertRaisesRegex(ValueError, "Safety"):
            self.buy()

    def test_daily_limit(self):
        self.a["open"] = "11000"
        self.advance(1)
        self.assertFalse(self.e.state["running"])

    def test_autonomous(self):
        self.command("pause")
        self.command("config", config=quant.Config(strategies={"Breakout": 50}))
        self.command("start")
        series = self.e.bars["SOL"]
        series[-2][4] = series[-2][2] = max(x[2] for x in series[-22:]) * 1.03
        series[-2][5] = 100000
        self.advance(2, series[-2][4])
        self.assertEqual(self.e.signals["SOL"]["decision"], "BUY")
        self.advance(6, series[-2][4])
        self.assertEqual(self.a["positions"]["SOL"]["strategy"], "Breakout")


class MarketTests(unittest.TestCase):
    def test_indicators(self):
        f = quant.indicators([[i, 100, 101, 99, 100, 1] for i in range(60)])
        self.assertEqual((f["rsi"], f["vwap"], f["atr"], f["macd"]), (50, 100, 2, 0))

    def test_invalid(self):
        for value in (0, float("nan"), float("inf"), -1):
            with self.assertRaises(ValueError):
                market.number(value)
        for row in (
            [NOW + 60, 1, 1, 1, 1, 1, 2],
            [NOW, 2, 1, 1, 1, 1, 2],
            [NOW - 180, 1, 1, 1, 1, 1, 1],
        ):
            with self.assertRaises(ValueError):
                market.normalize([row], NOW)
        with self.assertRaises(ValueError):
            market.ticker({}, NOW)

    def test_unknown_risk(self):
        token = dict(liquidity=100000, age=61, volume=100000)
        self.assertEqual(
            market.safety(token, quant.Rules())["classification"], "Unknown"
        )
        token.update(mint="not revoked", freeze=None, program="spl-token", top=30)
        self.assertEqual(market.safety(token, quant.Rules())["classification"], "High")

    def test_replay(self):
        bars = market.demo(NOW)[1]["BTC"][:160]
        args = ("BTC", bars, 33, quant.Config(strategies={"Momentum": 50}), 0.05)
        self.assertEqual(replay.experiment(*args), replay.experiment(*args))
        before = replay.replay(*args)["curve"]
        bars[-1][4] *= 10
        self.assertEqual(replay.replay(*args)["curve"], before)


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_rate_limit(self):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(429))
        ) as c:
            with self.assertRaises(httpx.HTTPStatusError):
                await market.kraken(c, "Ticker", {})

    async def test_stale_date(self):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200, headers={"Date": "Tue, 01 Jan 2019 01:00:00 GMT"}
                )
            )
        ) as c:
            with self.assertRaisesRegex(ValueError, "Stale"):
                await market.kraken(c, "Ticker", {})


class APITests(unittest.TestCase):
    def test_auth_and_ws(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                NEXUS_OFFLINE="1",
                DATABASE_URL="sqlite:///" + tmp + "/state.db",
            ),
            patch.object(main, "password", "test-only"),
            TestClient(main.app) as client,
        ):
            url = "/api/demo/state"
            self.assertEqual(client.get(url).status_code, 401)
            self.assertEqual(
                client.post("/api/login", json={"password": "test-only"}).status_code,
                403,
            )
            client.headers["X-Nexus"] = "1"
            self.assertEqual(
                client.post("/api/login", json={"password": "test-only"}).status_code,
                200,
            )
            self.assertEqual(client.get(url).status_code, 200)
            self.assertEqual(client.get("/api/live/state").status_code, 422)
            with client.websocket_connect("/ws") as ws:
                seq = ws.receive_json()["revision"]
                self.assertEqual(client.post("/api/emergency").status_code, 200)
                self.assertGreater(ws.receive_json()["revision"], seq)
            self.assertTrue(client.get(url).json()["emergency"])
            client.post("/api/logout")
            self.assertEqual(client.get(url).status_code, 401)
