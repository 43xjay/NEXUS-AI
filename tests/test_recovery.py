"""All venue HTTP methods are mocked. Real account access is never required."""

import os
import tempfile
import time
import unittest
from decimal import Decimal as D
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from server import main
from server.engine import Engine
from server.live import Blocked, Live, verified_receipt
from server.store import Store, log
from server.venues import Coinbase, Kraken


def order(venue="Kraken", **fields):
    return dict(
        dict(
            id=str(uuid4()),
            venue=venue,
            symbol="SOL",
            side="BUY",
            time=int(time.time()),
            qty="1.25",
            price="20",
            notional="25",
            cashBefore="100",
            baseBefore="0",
            maxFee=".5",
            status="Dispatching",
        ),
        **fields,
    )


def kraken_row(o):
    return dict(
        status="closed",
        vol_exec="1.25",
        cost="25",
        fee="0.1",
        vol="1.25",
        cl_ord_id=o["id"],
        descr=dict(
            pair="SOLUSD", type="buy", ordertype="limit", price="20", leverage="none"
        ),
    )


def cb_row(o):
    return dict(
        order_id="a-1",
        client_order_id=o["id"],
        status="FILLED",
        settled=True,
        product_type="SPOT",
        product_id="SOL-USD",
        side="BUY",
        filled_size="1.25",
        filled_value="25",
        total_fees=".1",
        order_configuration=dict(
            limit_limit_fok=dict(base_size="1.25", limit_price="20")
        ),
    )


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = Store("sqlite://")
        self.e = Engine(self.db, "paper")
        self.enterContext(patch("server.live.recovery_enabled", return_value=True))
        self.enterContext(patch("server.live.configured", return_value=False))
        for cls in [Kraken, Coinbase]:
            self.enterContext(patch.object(cls, "check", new=AsyncMock()))
            self.enterContext(
                patch.object(
                    cls,
                    "submit",
                    new=AsyncMock(side_effect=AssertionError("resubmission")),
                )
            )
            self.enterContext(
                patch.object(
                    cls,
                    "preview",
                    new=AsyncMock(side_effect=AssertionError("unexpected preview")),
                )
            )
            self.enterContext(
                patch.object(
                    cls, "balance", new=AsyncMock(return_value=(D("74.9"), D("1.25")))
                )
            )
            self.enterContext(patch.object(cls, "private", new=AsyncMock()))

    def tearDown(self):
        for cls in [Kraken, Coinbase]:
            cls.submit.assert_not_called()
            cls.preview.assert_not_called()

    async def test_lost_ack_recovered_from_kraken_closed_orders(self):
        o = order()
        self.db.live_write(o)
        Kraken.private.side_effect = [
            dict(closed={"TX1": {}}, count=1),
            {"TX1": kraken_row(o)},
        ]
        l = Live(self.e, None)
        self.assertEqual(len(l.state()["unresolved"]), 1)
        result = await l.recover(o["id"])
        self.assertEqual(result["status"], "Filled")
        self.assertEqual(result["tx"], "TX1")
        self.assertFalse(l.running)
        self.assertEqual(l.used(), D("25.1"))
        self.assertEqual(self.e.state["account"]["cash"], "10000")
        self.assertEqual(Kraken.private.await_args_list[0].kwargs["cl_ord_id"], o["id"])
        restart = Live(self.e, None)
        self.assertTrue(restart.last[0]["recovered"])
        self.assertEqual(restart.state()["unresolved"], [])
        with self.assertRaises(Blocked):
            await restart.recover(o["id"])
        self.assertEqual(Kraken.private.await_count, 2)

    async def test_coinbase_pagination_and_settlement(self):
        o = order("Coinbase")
        self.db.live_write(o)
        Coinbase.private.side_effect = [
            dict(has_next=True, cursor="second", orders=[]),
            dict(has_next=False, orders=[cb_row(o)]),
            dict(order=cb_row(o)),
        ]
        result = await Live(self.e, None).recover(o["id"])
        self.assertEqual(result["status"], "Filled")
        self.assertEqual(
            Coinbase.private.await_args_list[1].kwargs["params"]["cursor"], "second"
        )

    async def test_known_tx_does_not_search(self):
        o = order("Coinbase", status="Submitted", tx="a-1")
        self.db.live_write(o)
        Coinbase.private.return_value = dict(order=cb_row(o))
        l = Live(self.e, None)
        await l.recover(o["id"])
        Coinbase.private.assert_awaited_once_with("orders/historical/a-1")

    async def test_no_unique_match_never_means_canceled(self):
        o = order()
        self.db.live_write(o)
        l = Live(self.e, None)
        for ids in [[], ["TX1", "TX2"]]:
            Kraken.private.return_value = dict(
                closed=dict.fromkeys(ids), count=len(ids)
            )
            with self.assertRaises(Blocked):
                await l.recover(o["id"])
            self.assertEqual(self.db.live_latest()[0]["status"], "Dispatching")
        self.assertEqual(self.db.inbox("paper")["items"][0]["type"], "Live")

    async def test_invalid_or_incomplete_receipts_keep_lock(self):
        o = order("Coinbase", status="Submitted", tx="a-1")
        self.db.live_write(o)
        for change in [
            dict(client_order_id="other"),
            dict(product_id="BTC-USD"),
            dict(side="SELL"),
            dict(settled=False),
            dict(status="OPEN"),
            dict(filled_size="1"),
            dict(total_fees="2"),
            dict(
                order_configuration=dict(
                    limit_limit_fok=dict(base_size="1.25", limit_price="19")
                )
            ),
        ]:
            Coinbase.private.return_value = dict(order={**cb_row(o), **change})
            l = Live(self.e, None)
            with self.assertRaises(Blocked):
                await l.recover(o["id"])
            self.assertEqual(self.db.live_latest()[0]["status"], "Submitted")

    async def test_balance_mismatch_keeps_lock(self):
        o = order(status="Submitted", tx="KRAKEN")
        self.db.live_write(o)
        Kraken.private.return_value = {"KRAKEN": kraken_row(o)}
        Kraken.balance.return_value = D("74"), D("1.25")
        with self.assertRaisesRegex(Blocked, "Balance mismatch"):
            await Live(self.e, None).recover(o["id"])

    async def test_verified_cancellation(self):
        o = order(status="Submitted", tx="KRAKEN")
        self.db.live_write(o)
        Kraken.private.return_value = {
            "KRAKEN": dict(
                kraken_row(o), status="expired", vol_exec="0", fee="0", cost="0"
            )
        }
        Kraken.balance.return_value = D("100"), D("0")
        result = await Live(self.e, None).recover(o["id"])
        self.assertEqual(result["status"], "Canceled")

    async def test_emergency_during_recovery(self):
        o = order(status="Submitted", tx="TX1")
        self.db.live_write(o)
        l = Live(self.e, None)

        async def interrupted(*args, **kwargs):
            l.stop("Emergency stop")
            return {"TX1": kraken_row(o)}

        Kraken.private.side_effect = interrupted
        with self.assertRaisesRegex(Blocked, "interrupted"):
            await l.recover(o["id"])
        self.assertFalse(l.running)
        self.assertEqual(self.db.live_latest()[0]["status"], "Submitted")

    async def test_old_records_require_manual_review(self):
        o = order()
        del o["baseBefore"]
        self.db.live_write(o)
        with self.assertRaisesRegex(Blocked, "Legacy"):
            await Live(self.e, None).recover(o["id"])
        Kraken.private.assert_not_called()

    async def test_sell_and_fee_validation(self):
        o = order(side="SELL", cashBefore="74.90", baseBefore="1.25")
        receipt = verified_receipt(o, (D("1.25"), D(26), D(".1")), (D("100.8"), D(0)))
        self.assertEqual(receipt["status"], "Filled")
        with self.assertRaisesRegex(Blocked, "Fee discrepancy"):
            verified_receipt(o, (D("1.25"), D(26), D("1")), (D("99.9"), D(0)))
        with self.assertRaisesRegex(Blocked, "Limit price"):
            verified_receipt(o, (D("1.25"), D(24), D("0")), (D("98.9"), D(0)))


class NotificationTests(unittest.TestCase):
    def test_cursor_and_read_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "sqlite:///" + tmp + "/inbox.db"
            db = Store(url)
            e = Engine(db, "paper")
            Engine(db, "demo")
            rows = []
            for i in range(55):
                log(rows, "Risk", str(i))
            log(rows, "Scan", "not an alert")
            e.commit(e.state, rows)
            first = db.inbox("paper")
            self.assertEqual(first["unread"], 56)
            self.assertEqual(len(first["items"]), 50)
            second = db.inbox("paper", first["items"][-1]["seq"])
            self.assertEqual(len(second["items"]), 6)
            rows = []
            log(rows, "Emergency", "newer")
            e.commit(e.state, rows)
            db.acknowledge("paper", first["items"][0]["seq"])
            self.assertEqual(db.inbox("demo")["unread"], 1)
            with self.assertRaises(ValueError):
                db.acknowledge("demo", first["items"][0]["seq"])
            db.db.dispose()
            db = Store(url)
            self.assertEqual(db.inbox("paper")["unread"], 1)
            self.assertEqual(db.inbox("paper")["items"][0]["message"], "newer")
            db.db.dispose()

    def test_authenticated_routes(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                NEXUS_OFFLINE="1",
                DATABASE_URL="sqlite:///" + tmp + "/db",
                NEXUS_ORIGIN="https://testserver",
            ),
            patch.object(main, "password", "fixture"),
            TestClient(main.app, base_url="https://testserver") as client,
        ):
            url = "/api/live/reconcile"
            client.headers["X-Nexus"] = "1"
            self.assertEqual(
                client.post(url, json={"id": str(uuid4())}).status_code, 401
            )
            client.post("/api/login", json={"password": "fixture"}).raise_for_status()
            self.assertEqual(
                client.post(url, json={"id": str(uuid4())}).status_code, 403
            )
            client.headers["origin"] = "https://testserver"
            self.assertEqual(
                client.post(
                    url, json={"id": str(uuid4()), "status": "Filled"}
                ).status_code,
                422,
            )
            self.assertEqual(
                client.post(url, json={"id": str(uuid4())}).status_code, 409
            )
            u = "/api/paper/notifications"
            seq = client.get(u).json()["items"][0]["seq"]
            self.assertEqual(
                client.post(u + "/read", json={"through": seq}).json()["unread"], 0
            )
