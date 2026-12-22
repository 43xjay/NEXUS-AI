import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx

from research.refresh_memes import match
from server.broker import d, exit_reason
from server.engine import Engine
from server.live import ELIGIBLE
from server.main import Command
from server.market import candles, online_markets, ticker
from server.memes import Feed, Study, advance, parse
from server.quant import CATALOG, PAPER_MARKETS, Config, Rules, assess
from server.selection import estimate, outcome
from server.store import Store

NOW = 1800000000


def trend(sym, rate, multiple=1.6):
    bars = []
    price = 1
    for i in range(500):
        start = price
        price *= 1 + rate
        bars.append(
            [
                NOW - (500 - i) * 60,
                start,
                max(price, start),
                min(price, start),
                price,
                100000,
            ]
        )
    bars[-1][5] *= multiple
    q = dict(
        symbol=sym,
        source="Kraken",
        time=NOW,
        ask=price * 1.0002,
        bid=price * 0.9998,
        price=price,
        askSize=100000,
        bidSize=100000,
        volume=1000000,
        trades=1200,
    )
    return bars, q


class AutoPick(unittest.TestCase):
    def setUp(self):
        self.db = Store("sqlite://")
        self.addCleanup(self.db.db.dispose)
        self.e = Engine(self.db, "paper")
        self.q = {}
        for sym, rate, multiple in (
            ("FARTCOIN", 0.0011, 3),
            ("TRUMP", 0.0016, 1.6),
            ("BTC", 0.0013, 1.9),
        ):
            bars, self.q[sym] = trend(sym, rate, multiple)
            self.e.bars[sym] = bars + [[NOW, 900, 1000, 1, 2, 0]]
        self.e.tick(self.q, NOW)

    def tick(self, seconds):
        self.e.tick(
            {sym: dict(q, time=NOW + seconds) for sym, q in self.q.items()},
            NOW + seconds,
        )

    def test_positive_edge_beats_higher_score_and_respects_meme_cap(self):
        e = self.e
        self.assertTrue(e.state["config"]["autoPick"])
        self.assertEqual(set(e.state["config"]["markets"]), PAPER_MARKETS.keys())
        e.command(
            Command(
                action="config",
                config=Config(
                    autoPick=True, markets=list(self.q), rules=Rules(memeSlots=1)
                ),
            ),
            NOW,
        )
        e.command(Command(action="start"), NOW)
        self.tick(3)
        self.assertGreater(e.signals["FARTCOIN"]["score"], e.signals["TRUMP"]["score"])
        self.assertEqual(e.signals["FARTCOIN"]["reason"], "Meme position limit")
        pending = list(e.state["account"]["pending"].values())
        self.assertEqual([o["symbol"] for o in pending], ["TRUMP", "BTC"])
        self.assertGreater(
            pending[0]["edge"]["adjusted"], pending[1]["edge"]["adjusted"]
        )
        self.tick(7)
        p = e.state["account"]["positions"]
        self.assertEqual(set(p), {"TRUMP", "BTC"})
        self.assertEqual(
            exit_reason(p["TRUMP"], Rules(), NOW + 907), "Position expired"
        )
        self.assertTrue(self.db.reconcile("paper", e.state["account"]))
        self.assertTrue(Engine(self.db, "paper").healthy)

    def test_bot_chooses_across_supported_markets_and_preserves_custom_list(self):
        e = self.e
        cfg = Config(markets=["BTC"], rules=Rules(slots=1, allocation=2))
        e.command(Command(action="config", config=cfg), NOW)
        self.assertEqual(e.selection(NOW)["candidates"], ["BTC"])
        e.command(Command(action="choose"), NOW)
        self.assertFalse(e.state["running"])
        self.assertEqual(e.state["config"]["markets"], ["BTC"])
        self.assertEqual(e.state["config"]["rules"], cfg.rules.model_dump())
        self.assertTrue(e.state["config"]["autoPick"])
        self.assertEqual(e.selection(NOW)["total"], len(PAPER_MARKETS))
        self.assertEqual(e.selection(NOW)["ranked"], ["TRUMP", "BTC", "FARTCOIN"])
        self.assertEqual(e.selection(NOW)["candidates"], ["TRUMP"])
        self.assertEqual(e.selection(NOW + 22)["candidates"], [])
        e.command(Command(action="start"), NOW)
        with self.assertRaisesRegex(ValueError, "Pause"):
            e.command(Command(action="choose"), NOW)
        self.tick(3)
        [first] = e.state["account"]["pending"].values()
        self.assertTrue(first["botChoice"])
        self.assertEqual(first["symbol"], "TRUMP")
        self.assertLessEqual(d(first["reserved"]), 200)
        self.assertEqual(e.signals["BTC"]["reason"], "Position limit")
        self.tick(7)
        self.assertEqual(set(e.state["account"]["positions"]), {"TRUMP"})
        self.assertTrue(e.db.reconcile("paper", e.state["account"]))
        restored = Engine(self.db, "paper")
        self.assertFalse(restored.state["running"])
        self.assertTrue(restored.state["config"]["botChooses"])
        restored.command(Command(action="config", config=cfg), NOW + 7)
        self.assertEqual(restored.selection(NOW + 7)["total"], 1)
        self.assertIn("TRUMP", restored.state["account"]["positions"])

    def test_next_best_coin_when_a_reservation_is_released(self):
        e = self.e
        e.command(
            Command(
                action="config",
                config=Config(markets=[], botChooses=True, rules=Rules(slots=1)),
            ),
            NOW,
        )
        e.command(Command(action="start"), NOW)
        self.tick(1)
        [first] = e.state["account"]["pending"].values()
        e.command(Command(action="cancel", key=first["id"]), NOW + 1)
        self.tick(2)
        [next_order] = e.state["account"]["pending"].values()
        self.assertEqual((first["symbol"], next_order["symbol"]), ("TRUMP", "BTC"))
        self.tick(5)
        self.assertEqual(set(e.state["account"]["positions"]), {"BTC"})
        self.assertFalse(e.state["account"]["pending"])
        self.assertTrue(e.db.reconcile("paper", e.state["account"]))

    def test_bot_chooses_respects_disabled_strategies_and_no_meme_rule(self):
        e = self.e
        e.command(
            Command(action="config", config=Config(markets=[], strategies={})), NOW
        )
        e.command(Command(action="choose"), NOW)
        e.command(Command(action="start"), NOW)
        self.tick(1)
        self.assertFalse(e.state["account"]["pending"])
        e.command(Command(action="pause"), NOW + 1)
        cfg = Config(botChooses=True, markets=[], rules=Rules(memeSlots=0))
        e.command(Command(action="config", config=cfg), NOW + 1)
        e.command(Command(action="start"), NOW + 1)
        self.tick(3)
        self.assertEqual(
            [o["symbol"] for o in e.state["account"]["pending"].values()], ["BTC"]
        )
        e.command(Command(action="stop"), NOW + 3)
        self.tick(8)
        self.assertFalse(
            e.state["account"]["pending"] or e.state["account"]["positions"]
        )

    def test_legacy_custom_selection_stays_restricted_until_enabled(self):
        state = deepcopy(self.e.state)
        state["config"]["markets"] = ["FARTCOIN"]
        state["config"]["rules"]["slots"] = 5
        del state["config"]["botChooses"]
        self.e.commit(state, [])
        restored = Engine(self.db, "paper")
        self.assertFalse(restored.state["config"]["botChooses"])
        self.assertEqual(restored.selection(NOW)["total"], 1)
        with self.assertRaises(ValueError):
            restored.command(
                Command(action="choose", config=Config(rules=Rules(slots=20))), NOW
            )
        self.assertEqual(restored.state["config"]["rules"]["slots"], 5)

    def offer(self, symbols):
        self.q = {}
        for rank, sym in enumerate(symbols):
            bars, self.q[sym] = trend(sym, 0.00185 - rank * 0.00006)
            self.e.bars[sym] = bars + [[NOW, 1, 1, 1, 1, 100]]
        self.tick(1)

    def test_eight_ranked_picks_fill_and_block_ninth_under_total_limit(self):
        symbols = [
            "TRUMP",
            "BTC",
            "FARTCOIN",
            "ETH",
            "SOL",
            "AVAX",
            "XRP",
            "ADA",
            "LINK",
            "SUI",
        ]
        self.offer(symbols)
        e = self.e
        before = deepcopy(e.state)
        self.assertEqual(e.selection(NOW + 1)["candidates"], symbols[:8])
        self.assertEqual(e.selection(NOW + 1)["limit"], 8)
        self.assertEqual(e.state, before)
        self.assertFalse(self.db.history("paper", "order"))
        e.command(Command(action="start"), NOW + 1)
        self.tick(3)
        pending = list(e.state["account"]["pending"].values())
        self.assertEqual([o["symbol"] for o in pending], symbols[:8])
        self.assertTrue(
            all(o["botChoice"] and d(o["reserved"]) == 250 for o in pending)
        )
        self.assertEqual(sum(d(o["reserved"]) for o in pending), 2000)
        self.assertEqual(e.signals["LINK"]["reason"], "Position limit")
        self.assertEqual(e.selection(NOW + 3)["candidates"], [])
        self.tick(5)
        self.tick(7)
        a = e.state["account"]
        self.assertEqual(set(a["positions"]), set(symbols[:8]))
        self.assertFalse(a["pending"])
        self.assertEqual(len(self.db.history("paper", "execution")), 8)
        metrics = e.snapshot()["metrics"]
        self.assertLessEqual(d(metrics["deployed"]), d(metrics["equity"]) * d("0.20"))
        self.assertLessEqual(
            d(metrics["memeDeployed"]), d(metrics["equity"]) * d("0.06")
        )
        self.assertTrue(self.db.reconcile("paper", a))
        restarted = Engine(self.db, "paper")
        self.assertTrue(restarted.healthy)
        self.assertFalse(restarted.state["running"])
        self.assertEqual(restarted.state["account"], a)

    def test_eight_meme_picks_require_matching_sublimit(self):
        symbols = [
            "TRUMP",
            "BONK",
            "DOGE",
            "SHIB",
            "WIF",
            "PEPE",
            "FLOKI",
            "PENGU",
            "FARTCOIN",
        ]
        self.offer(symbols)
        e = self.e
        self.assertEqual(e.selection(NOW + 1)["candidates"], symbols[:2])
        e.command(
            Command(
                action="config",
                config=Config(botChooses=True, rules=Rules(slots=12, memeSlots=8)),
            ),
            NOW + 1,
        )
        e.command(Command(action="start"), NOW + 1)
        self.tick(3)
        orders = list(e.state["account"]["pending"].values())
        self.assertEqual([o["symbol"] for o in orders], symbols[:8])
        self.assertTrue(all(d(o["reserved"]) == 75 for o in orders))
        self.tick(5)
        self.assertEqual(len(e.state["account"]["positions"]), 8)
        self.assertLessEqual(d(e.snapshot()["metrics"]["memeDeployed"]), 600)
        self.assertTrue(self.db.reconcile("paper", e.state["account"]))

    def test_eight_slot_upgrade_is_paused_and_preserves_tighter_limits(self):
        rules = Rules(slots=1, memeSlots=0, exposure=9, allocation=0.5)
        cfg = Config(markets=["BTC"], rules=rules)
        e = self.e
        e.command(Command(action="config", config=cfg), NOW)
        e.command(Command(action="chooseEight"), NOW)
        self.assertTrue(e.state["config"]["botChooses"])
        self.assertEqual(e.state["config"]["rules"], {**rules.model_dump(), "slots": 8})
        self.assertEqual(e.state["config"]["markets"], ["BTC"])
        self.assertFalse(e.state["running"])
        self.assertEqual(
            self.db.history("paper", "version", 1)[0]["config"], cfg.model_dump()
        )
        e.command(Command(action="start"), NOW)
        with self.assertRaisesRegex(ValueError, "Pause"):
            e.command(Command(action="chooseEight"), NOW)
        self.tick(4)
        [o] = e.state["account"]["pending"].values()
        self.assertEqual(o["symbol"], "BTC")
        self.assertEqual(d(o["reserved"]), 50)

    def test_watching_never_reserves_or_forces_orders(self):
        for key in self.q:
            self.e.bars[key] = self.e.bars[key][-90:]
        self.e.command(Command(action="start"), NOW)
        self.tick(3)
        scan = self.e.selection(NOW + 3)
        self.assertTrue(scan["watching"])
        self.assertFalse(scan["candidates"])
        self.assertFalse(self.e.state["account"]["pending"])
        self.assertFalse(self.db.history("paper", "order"))
        self.assertFalse(self.e.selection(NOW + 30)["watching"])
        self.e.command(Command(action="stop"), NOW + 3)
        self.assertFalse(self.e.selection(NOW + 3)["watching"])

    def test_signal_must_still_have_evidence_at_fill(self):
        self.e.command(Command(action="start"), NOW)
        self.tick(2)
        self.assertTrue(self.e.state["account"]["pending"])
        for k in self.q:
            self.e.bars[k] = self.e.bars[k][-90:]
        self.tick(5)
        self.assertFalse(self.e.state["account"]["positions"])
        self.assertTrue(all(s["decision"] == "HOLD" for s in self.e.signals.values()))
        self.assertIn("Signal expired", self.db.history("paper", "order")[0]["error"])

    def test_missing_active_book_disarms(self):
        self.e.command(Command(action="start"), NOW)
        self.tick(2)
        self.q.pop("TRUMP")
        self.tick(4)
        self.assertFalse(self.e.state["running"] or self.e.state["account"]["pending"])
        self.assertIn("Missing quote", self.e.error)

    def test_closed_only_costs_sparse_declines_and_crashes(self):
        bars, q = trend("TRUMP", 0.0011)
        cfg = Config(autoPick=True)
        result = assess(q, bars, cfg, NOW)
        self.assertEqual(result["decision"], "BUY")
        self.assertEqual(
            result, assess(q, bars + [[NOW, 1, 300, 0.01, 200, 999999]], cfg, NOW)
        )
        self.assertAlmostEqual(result["edge"]["cost"], 1.24)
        self.assertGreaterEqual(result["edge"]["samples"], 8)
        cfg.rules.slippage = 0.5
        bad = assess(q, bars, cfg, NOW)
        self.assertEqual(bad["decision"], "HOLD")
        self.assertLess(bad["edge"]["adjusted"], 0)
        self.assertIsNone(estimate(bars[:-90] + bars[-89:], 0, Rules())["net"])
        falling, _ = trend("TRUMP", -0.0011)
        self.assertLess(estimate(falling, 0.04, Rules())["adjusted"], -1.5)
        self.assertAlmostEqual(outcome([[NOW, 100, 120, 65, 110, 10]], Rules()), -1.5)
        self.assertLess(
            outcome(
                [[NOW, 100, 100, 100, 100, 1], [NOW + 60, 60, 61, 57, 59, 1]], Rules()
            ),
            -39,
        )

    def test_account_selection_and_demo_isolation(self):
        cfg = Config(markets=["FARTCOIN"])
        self.e.command(Command(action="config", config=cfg), NOW)
        restored = Engine(self.db, "paper")
        self.assertEqual(restored.state["config"], cfg.model_dump())
        demo = Engine(self.db, "demo")
        with self.assertRaises(ValueError):
            demo.command(Command(action="config", config=cfg), NOW)
        self.assertTrue(set(CATALOG).isdisjoint(ELIGIBLE))
        self.assertEqual(len(CATALOG), len({v["id"] for v in CATALOG.values()}))
        self.assertEqual(CATALOG["DOGE"]["id"], "dogecoin")


class Provider(unittest.IsolatedAsyncioTestCase):
    async def test_ohlc_incremental_finalization(self):
        series = [[NOW - 120, 1, 1, 1, 1, 10], [NOW - 60, 1, 1, 1, 1, 10]]
        rows = [[NOW - 60, 1, 2, 1, 2, 0, 20], [NOW, 2, 2, 2, 2, 0, 15]]
        with (
            patch("server.market.time.time", return_value=NOW),
            patch(
                "server.market.kraken",
                new_callable=AsyncMock,
                return_value=({"TRUMPUSD": rows}, NOW, 5),
            ) as get,
        ):
            bars, updates = await candles(None, "TRUMP", series)
            self.assertIn("since", get.call_args.args[-1])
            self.assertEqual(bars[-2][4], 2)
            self.assertEqual(len(bars), 3)
            self.assertEqual(updates, bars[-2:])
            with self.assertRaises(ValueError):
                await candles(None, "DOGE", series)

    def test_duplicate_tickers_and_halted_pairs(self):
        pairs = {
            k + "USD": dict(
                wsname=k + "/USD", aclass_base="currency", status="online", quote="ZUSD"
            )
            for k in ["SOL", "XBT", "ETH", "XDG", "PEPE", "WIF"]
        }
        pairs["WIFUSD"]["status"] = "cancel_only"
        base = dict(market=dict(identifier="kraken"), target="USD")
        rows = [
            dict(**base, base=k, coin_id=identity)
            for k, identity in [
                ("XDG", "dogecoin"),
                ("PEPE", "pepe"),
                ("PEPE", "fake"),
                ("WIF", "dogwifcoin"),
            ]
        ]
        coins = [dict(id=t["coin_id"], name=t["coin_id"]) for t in rows]
        self.assertEqual(set(match(pairs, rows, coins)), {"DOGE"})
        active = online_markets(pairs)
        self.assertNotIn("WIF", active.values())
        tick = dict(
            c=[1], a=[1, 0, 5], b=[0.99, 0, 5], v=[0, 100], p=[0, 1], o=1, t=[0, 10]
        )
        data = dict.fromkeys(pairs, tick)
        data["PEPEUSD"] = dict(tick, b=[2, 0, 5])
        self.assertEqual(set(ticker(data, NOW, active)), {"DOGE", "BTC", "ETH", "SOL"})
        del data["SOLUSD"]
        with self.assertRaises(ValueError):
            ticker(data, NOW, active)

    async def test_global_page_cache_and_rate_limit(self):
        def respond(req):
            return (
                httpx.Response(429)
                if req.url.params["page"] == "2"
                else httpx.Response(200, json=[])
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
            feed = Feed(c)
            cached = await feed.page(1)
            self.assertIs(await feed.page(1), cached)
            feed.after = 0
            with self.assertRaisesRegex(ValueError, "rate limited"):
                await feed.page(2)
            with self.assertRaisesRegex(ValueError, "cooling"):
                await feed.page(3)


class StudyTests(unittest.TestCase):
    def setUp(self):
        db = Store("sqlite://")
        self.addCleanup(db.db.dispose)
        self.e = Engine(db, "paper")
        self.e.tick({"BTC": trend("BTC", 0.001)[1]}, NOW)
        self.e.command(Command(action="start"), NOW)
        raw = dict(
            id="duplicate-coin",
            name="Unrelated",
            symbol="doge",
            last_updated=datetime.fromtimestamp(NOW, timezone.utc).isoformat(),
            total_volume=750000,
            current_price=1,
        )
        self.items = parse(
            [
                raw,
                raw,
                dict(raw, id="bad", current_price=None),
                dict(raw, id="future", last_updated="2099-01-01T00:00:00Z"),
            ],
            NOW,
        )
        self.assertEqual(len(self.items), 1)
        self.assertIsNone(self.items[0]["kraken"])
        self.feed = Feed(None)
        self.feed.cache[1] = dict(items=self.items, time=NOW)
        self.req = Study(id="duplicate-coin", action="simulate")

    def test_only_new_prices_and_separate_journal(self):
        account = deepcopy(self.e.state["account"])
        self.feed.command(self.e, self.req, NOW)
        with self.assertRaises(ValueError):
            self.feed.command(self.e, self.req, NOW)
        advance(self.e, self.items, NOW + 2)
        studies = self.e.state["studies"]
        self.assertEqual(studies[self.req.id]["status"], "Waiting")
        advance(self.e, [dict(self.items[0], time=NOW + 10, price=2)], NOW + 10)
        advance(self.e, [dict(self.items[0], time=NOW + 10, price=3)], NOW + 11)
        self.assertEqual(self.e.state["studies"][self.req.id]["price"], "2")
        advance(self.e, [dict(self.items[0], time=NOW + 60, price=1)], NOW + 400)
        self.assertTrue(self.e.state["studies"])
        advance(self.e, [dict(self.items[0], time=NOW + 420, price=1)], NOW + 420)
        result = self.e.snapshot()["studyResults"][0]
        self.assertEqual(result["status"], "Stop")
        self.assertEqual(d(result["pnl"]), d("-17.16"))
        self.assertEqual(self.e.state["account"], account)
        self.assertFalse(self.e.snapshot()["trades"])

    def test_unknown_id_and_emergency_stop(self):
        with self.assertRaises(ValueError):
            self.feed.command(self.e, Study(id="dogecoin", action="simulate"), NOW)
        self.feed.command(self.e, self.req, NOW)
        self.e.command(Command(action="stop"), NOW)
        self.assertNotIn("studies", self.e.state)
        self.assertEqual(
            self.e.db.history("paper", "study", 1)[0]["status"], "Canceled"
        )
        with self.assertRaises(ValueError):
            self.feed.command(self.e, self.req, NOW)
