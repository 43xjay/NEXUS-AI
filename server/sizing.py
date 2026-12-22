"""Public product minimums. This tool cannot preview or submit a private order."""

import asyncio
import time
from decimal import Decimal as D
from email.utils import parsedate_to_datetime

from .broker import d
from .live import ELIGIBLE, construct, minimum_entry, rounded, sizing_fraction
from .market import kraken, online_markets
from .quant import Rules
from .venues import Blocked, Coinbase, Kraken, require


def estimate(venue, book, product_time, cash, r, now):
    require(
        -2 <= now - book["time"] <= 20 and -2 <= now - product_time <= 1800,
        "Stale book or product rules",
    )
    bid, ask = d(book["bid"]), d(book["ask"])
    require(ask >= bid > 0, "Invalid order book")
    units, cost = minimum_entry(venue, book, r)
    share = sizing_fraction(r)
    cap = cash * share
    problem = None
    size = None
    try:
        o = construct(venue, book, "BUY", cap, r.slippage, r.maxFee, rules=r)
        size = o["qty"]
        require((ask - bid) * 100 / bid <= d(r.spread), "Spread above limit")
        require(
            min(bid * d(book["bidSize"]), ask * d(book["askSize"])) >= d(r.depth),
            "Depth below limit",
        )
        require(
            d(r.target) > 2 * (d(r.maxFee) + d(r.slippage)) + d(r.spread),
            "Target below cost ceiling",
        )
    except Blocked as exc:
        problem = str(exc)
    return dict(
        venue=venue.name,
        time=book["time"],
        productTime=product_time,
        ask=str(ask),
        minimumUnits=str(units),
        minOrder=str(rounded(cost, D(".01"), True)),
        minCash=str(rounded(cost / share, D(".01"), True)),
        cap=str(cap),
        quantity=size,
        problem=problem,
    )


class PublicSizing:
    def __init__(self, client):
        self.client = client
        self.pairs = {}
        self.updated = 0
        self.attempt = 0
        self.cache = {}
        self.lock = asyncio.Lock()
        self.next_request = 0

    async def load_kraken(self):
        self.attempt = time.time()
        data, stamp, _ = await kraken(self.client, "AssetPairs", {})
        active = online_markets(data)
        products = {}
        for pair, spec in data.items():
            if active.get(pair) not in ELIGIBLE:
                continue
            sym = spec["wsname"].split("/")[0]
            sym = "BTC" if sym == "XBT" else sym
            v = Kraken(None, sym)
            try:
                v.load_product(spec)
            except Blocked:
                continue
            products[sym] = v
        self.pairs = products
        self.updated = stamp
        return active

    async def get(self, path, params=None):
        await asyncio.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + 0.5
        response = await self.client.get(
            "https://api.coinbase.com/api/v3/brokerage/market/" + path, params=params
        )
        if response.status_code == 429:
            self.next_request = time.monotonic() + 60
        response.raise_for_status()
        return response.json(), int(
            parsedate_to_datetime(response.headers["date"]).timestamp()
        )

    async def coinbase(self, symbol):
        async with self.lock:
            cached = self.cache.get(symbol)
            if cached and time.time() - cached[1]["time"] < 10:
                return cached
            require(self.next_request - time.monotonic() < 2, "Rate limited")
            venue = Coinbase(None, symbol)
            if cached and time.time() - cached[2] < 900:
                venue, _, stamp = cached
            else:
                product, stamp = await self.get("products/" + venue.pair)
                venue.load_product(product)
            data, _ = await self.get(
                "product_book", dict(product_id=venue.pair, limit=1)
            )
            book = venue.parse_book({}, data["pricebook"])
            self.cache[symbol] = (venue, book, stamp)
            return self.cache[symbol]

    async def compare(self, symbol, cash, rules, engine):
        require(symbol in ELIGIBLE, "Unsupported spot market")
        require(engine.fresh(int(time.time())), "Wait for the market feed")
        r = Rules(**rules)
        results = []
        try:
            cb = await self.coinbase(symbol)
        except Exception:
            cb = None
        now = int(time.time())
        for name, source in [
            (
                "Kraken",
                (self.pairs.get(symbol), engine.quotes.get(symbol), self.updated),
            ),
            ("Coinbase", cb),
        ]:
            try:
                require(source and source[0] and source[1], "Public data unavailable")
                results.append(estimate(*source, cash, r, now))
            except Blocked as exc:
                results.append(dict(venue=name, problem=str(exc)))
            except Exception:
                results.append(dict(venue=name, problem="Invalid public data"))
        return dict(
            symbol=symbol,
            capital=str(cash),
            time=now,
            allocation=r.allocation,
            stop=r.stop,
            fee=r.maxFee,
            slippage=r.slippage,
            venues=results,
        )
