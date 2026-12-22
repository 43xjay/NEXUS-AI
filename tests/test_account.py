"""Private account diagnostics never issue trades, even with capable credentials."""

import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from server import main
from server.engine import Engine
from server.live import AccountQuery, Blocked, Live, configured
from server.store import Store
from server.venues import Coinbase, Kraken


def host():
    return patch.dict(
        os.environ,
        {
            "NEXUS_ORIGIN": "https://testserver",
            "NEXUS_PASSWORD": "local-test-session-password",
            "NEXUS_LIVE": "off",
            "COOKIE_SECURE": "1",
            "KRAKEN_KEY": "fixture",
            "KRAKEN_SECRET": "fixture",
            "COINBASE_KEY": "fixture",
            "COINBASE_SECRET": "fixture",
        },
        clear=True,
    )


def kraken_data():
    return [
        {"permissions": ["query-funds", "query-open-trades", "query-closed-trades"]},
        {"open": {}},
        {"ZUSD": "33", "SOL": "0"},
    ]


def cb_data():
    return [
        dict(can_trade=False, can_view=True, can_transfer=False),
        dict(
            product_id="SOL-USD",
            product_type="SPOT",
            price_increment=".01",
            base_increment=".0001",
            base_min_size=".01",
            quote_min_size="1",
        ),
        {"orders": []},
        dict(
            has_next=False,
            accounts=[
                dict(
                    currency="USD",
                    hold=dict(value="0"),
                    active=True,
                    available_balance=dict(value="33"),
                )
            ],
        ),
    ]


class Checks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(host())
        self.k = self.enterContext(
            patch.object(Kraken, "private", new=AsyncMock(side_effect=kraken_data()))
        )
        self.c = self.enterContext(
            patch.object(Coinbase, "private", new=AsyncMock(side_effect=cb_data()))
        )
        self.enterContext(
            patch(
                "server.venues.kraken",
                new=AsyncMock(
                    return_value=(
                        {
                            "SOLUSD": dict(
                                quote="ZUSD",
                                wsname="SOL/USD",
                                base="SOL",
                                altname="SOLUSD",
                                tick_size=".01",
                                lot_decimals=8,
                                ordermin=".05",
                                costmin=".5",
                            )
                        },
                        0,
                        0,
                    )
                ),
            )
        )
        self.l = Live(Engine(Store("sqlite://"), "paper"), None)

    async def check(self, venue):
        return await self.l.inspect_account(AccountQuery(venue=venue, symbol="SOL"))

    async def test_kraken_query_only(self):
        self.assertFalse(configured("Kraken"))
        self.l.pending = ("review",)
        data = await self.check("Kraken")
        self.assertIsNone(self.l.pending)
        self.assertEqual(data["cash"], "33")
        self.assertEqual(data["permissions"], "View only")
        self.assertFalse(self.l.running)
        self.assertEqual(self.l.db.live_latest(), [])
        with self.assertRaisesRegex(Blocked, "15 seconds"):
            await self.check("Kraken")
        self.assertEqual(
            [c.args[0] for c in self.k.await_args_list],
            ["GetApiKeyInfo", "OpenOrders", "Balance"],
        )

    async def test_coinbase_query_only(self):
        self.assertFalse(configured("Coinbase"))
        data = await self.check("Coinbase")
        self.assertEqual(data["cash"], "33")
        self.assertEqual(data["permissions"], "View only")
        self.assertEqual(
            [c.args[0] for c in self.c.await_args_list],
            [
                "key_permissions",
                "products/SOL-USD",
                "orders/historical/batch",
                "accounts",
            ],
        )
        self.assertFalse(self.l.running)
        self.assertEqual(self.l.db.live_latest(), [])

    async def test_reject_unsafe_access(self):
        data = cb_data()
        data[0]["can_transfer"] = True
        self.c.side_effect = data
        with self.assertRaisesRegex(Blocked, "permission"):
            await self.check("Coinbase")
        self.assertEqual(self.c.await_count, 1)

    async def test_fail_closed_on_open_orders(self):
        data = kraken_data()
        data[1]["open"]["other"] = {}
        self.k.side_effect = data
        with self.assertRaisesRegex(Blocked, "Open Kraken"):
            await self.check("Kraken")
        self.assertEqual(self.k.await_count, 2)

    async def test_read_only_keys_cannot_prepare_orders(self):
        for cls in (Kraken, Coinbase):
            with self.assertRaisesRegex(Blocked, "permission"):
                await cls(None, "SOL").check()

    async def test_no_lookup_during_execution_or_offline(self):
        self.l.running = True
        with self.assertRaises(Blocked):
            await self.check("Kraken")
        self.l.running = False
        with patch.dict(os.environ, NEXUS_OFFLINE="1"), self.assertRaises(Blocked):
            await self.check("Coinbase")
        self.k.assert_not_called()
        self.c.assert_not_called()

    async def test_invalid_daily_cap_never_arms(self):
        for cap in ("", "0", "-1", "NaN", "Infinity", "bad"):
            with patch.dict(os.environ, NEXUS_LIVE="armed", NEXUS_DAILY_USD=cap):
                self.assertFalse(configured("Kraken"))


class AccountRoute(unittest.TestCase):
    def test_origin_and_credentials_required(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            host(),
            patch.dict(
                os.environ,
                NEXUS_OFFLINE="1",
                DATABASE_URL="sqlite:///" + tmp + "/test.db",
            ),
            patch.object(main, "password", "fixture"),
            patch.object(
                Coinbase, "private", new=AsyncMock(side_effect=cb_data())
            ) as private,
            TestClient(main.app, base_url="https://testserver") as c,
        ):
            c.headers["X-Nexus"] = "1"
            path = "/api/live/account"
            req = dict(venue="Coinbase", symbol="SOL")
            self.assertEqual(c.post(path, json=req).status_code, 401)
            c.post("/api/login", json={"password": "fixture"}).raise_for_status()
            self.assertEqual(c.post(path, json=req).status_code, 403)
            c.headers["origin"] = "https://testserver"
            self.assertEqual(c.post(path, json=req).status_code, 409)
            private.assert_not_called()
            with patch("server.live.recovery_enabled", return_value=True):
                self.assertEqual(
                    c.post(path, json={**req, "order": "BUY"}).status_code, 422
                )
                res = c.post(path, json=req)
                self.assertEqual(res.status_code, 200, res.text)
                self.assertEqual(res.json()["permissions"], "View only")
                self.assertNotIn("ticket", res.json())
                self.assertFalse(main.app.state.live.running)
