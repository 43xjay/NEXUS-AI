"""No network. Exchange transports and credentials are always replaced in tests."""

import os
import time
import unittest
from decimal import Decimal as D
from unittest.mock import AsyncMock, patch

from server.engine import Engine
from server.live import Authorization, Blocked, Live, Mandate, configured
from server.market import demo
from server.store import Store
from server.venues import Coinbase, Kraken


class Fixture:
    name = "Kraken"
    step = D(".001")
    tick = D(".01")
    minimum = D(".01")
    cost = D("1")

    def __init__(self, http, symbol):
        self.sym = symbol
        self.usd = D(1000)
        self.base = D(0)
        self.sent = 0

    async def check(self, *, recovery=False):
        pass

    async def book(self, q):
        return q

    async def balance(self):
        return self.usd, self.base

    async def preview(self, o):
        return D(".1")

    async def submit(self, o):
        self.sent += 1
        self.order = o
        return "fixture"

    async def query(self, tx, order):
        o = self.order
        qty = D(o["qty"])
        cost = D(o["notional"])
        fee = cost / 1000
        k = 1 if o["side"] == "BUY" else -1
        self.usd -= k * cost + fee
        self.base += k * qty
        return qty, cost, fee


class VenueTests(unittest.IsolatedAsyncioTestCase):
    async def test_restricted_keys(self):
        k = Kraken(None, "SOL")
        k.private = AsyncMock(return_value={"permissions": ["withdraw-funds"]})
        with self.assertRaises(Blocked):
            await k.check()
        c = Coinbase(None, "SOL")
        c.private = AsyncMock(
            return_value=dict(can_trade=True, can_view=True, can_transfer=True)
        )
        with self.assertRaises(Blocked):
            await c.check()

    async def test_preview(self):
        k = Kraken(None, "SOL")
        k.private = AsyncMock(side_effect=[{"fees": {"SOLUSD": {"fee": "0.4"}}}, {}])
        o = dict(id="test", qty="1", price="10", notional="10", side="BUY")
        self.assertEqual(await k.preview(o), D(".4"))
        self.assertEqual(k.private.call_args.kwargs["validate"], "true")
        self.assertEqual(k.private.call_args.kwargs["timeinforce"], "FOK")
        c = Coinbase(None, "SOL")
        c.private = AsyncMock(
            return_value=dict(errs=[], preview_id="preview", commission_total="0.05")
        )
        self.assertEqual(await c.preview(o), D(".5"))
        self.assertIn("limit_limit_fok", c.params(o)["order_configuration"])

    async def test_disabled(self):
        with patch.dict(os.environ, {}, clear=True):
            for v in ["Coinbase", "Kraken"]:
                self.assertFalse(configured(v))


class LiveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict("server.live.VENUES", Kraken=Fixture))
        self.enterContext(patch.dict(os.environ, NEXUS_DAILY_USD="100"))
        self.enterContext(patch("server.live.configured", return_value=True))
        self.enterContext(patch("server.live.asyncio.sleep", new=AsyncMock()))
        self.e = Engine(Store("sqlite://"), "paper")
        now = int(time.time())
        q, self.e.bars = demo(now)
        for item in q.values():
            item["source"] = "Kraken"
        self.e.tick(q, now)
        self.l = Live(self.e, None)
        self.m = Mandate(
            venue="Kraken",
            symbol="SOL",
            maxOrder=10,
            budget=30,
            loss=3,
            minutes=30,
            maxFee=0.4,
            slippage=0.1,
        )

    async def auth(self):
        item = await self.l.prepare(self.m, "operator")
        return Authorization(ticket=item["ticket"], confirmation="START LIVE KRAKEN")

    async def test_expired(self):
        a = await self.auth()
        with (
            patch("server.live.time.time", return_value=time.time() + 90),
            self.assertRaises(Blocked),
        ):
            self.l.start(a, "operator")
        self.assertFalse(self.l.running)

    async def test_wrong_session(self):
        with self.assertRaises(Blocked):
            self.l.start(await self.auth(), "other")

    async def test_rolling_cap(self):
        with patch.dict(os.environ, NEXUS_DAILY_USD="12"), self.assertRaises(Blocked):
            await self.auth()

    async def test_one_use(self):
        a = await self.auth()
        self.l.start(a, "operator")
        with self.assertRaises(Blocked):
            self.l.start(a, "operator")
        self.assertEqual(self.l.venue.sent, 0)

    async def test_confirmation_and_exit(self):
        self.l.start(await self.auth(), "operator")
        with patch("server.live.assess", side_effect=buy_signal):
            await self.l.step()
            self.assertEqual(self.l.last[0]["status"], "Filled")
            self.assertLessEqual(self.l.used_session, 10)
            self.l.last_attempt = 0
            self.l.position["time"] = 0
            await self.l.step()
        self.assertEqual(self.l.base, 0)
        self.assertEqual(self.l.venue.sent, 2)
        self.assertEqual(self.e.state["account"]["cash"], "10000")

    async def test_stop_during_preview(self):
        self.l.start(await self.auth(), "operator")

        async def stop(o):
            self.l.stop("Emergency")
            return D(".1")

        self.l.venue.preview = stop
        with (
            patch("server.live.assess", side_effect=buy_signal),
            self.assertRaises(Blocked),
        ):
            await self.l.step()
        self.assertEqual(self.l.venue.sent, 0)

    async def test_timeout_lock(self):
        self.l.start(await self.auth(), "operator")
        self.l.venue.submit = AsyncMock(side_effect=TimeoutError)
        with (
            patch("server.live.assess", side_effect=buy_signal),
            self.assertRaises(TimeoutError),
        ):
            await self.l.step()
        self.l = Live(self.e, None)
        with self.assertRaisesRegex(Blocked, "Unresolved"):
            await self.auth()


def buy_signal(*args):
    from server.quant import assess

    result = assess(*args)
    result.update(decision="BUY", strategy="Breakout")
    return result
