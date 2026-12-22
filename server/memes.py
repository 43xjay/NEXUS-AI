"""Public category feed and isolated prospective experiments. No balances or broker access."""

import asyncio
import re
import time
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from typing import Literal

import httpx

from .market import number
from .quant import CATALOG, Field, Strict

URL = "https://api.coingecko.com/api/v3/coins/markets"
MATCH = {row["id"]: sym for sym, row in CATALOG.items()}
PAGE_SIZE = 100
MAX_AGE = 300
TTL = 120


class Study(Strict):
    id: str = Field(min_length=1, max_length=120)
    action: Literal["simulate", "exit", "cancel"]
    amount: Decimal = Field(default=Decimal(33), ge=1, le=10000, decimal_places=2)


def parse(rows, now):
    items = {}
    for row in rows:
        try:
            key = row["id"]
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,120}", key) or key in items:
                continue
            observed = datetime.fromisoformat(row["last_updated"])
            if not observed.tzinfo or observed.timestamp() > now + 2:
                continue
            change = row.get("price_change_percentage_24h")
            if change is not None:
                number(abs(change), True)
            items[key] = dict(
                id=key,
                name=str(row["name"])[:80],
                symbol=str(row["symbol"])[:24].upper(),
                source="CoinGecko",
                time=int(observed.timestamp()),
                price=number(row["current_price"]),
                volume=number(row["total_volume"], True)
                if row.get("total_volume") is not None
                else None,
                change=change,
                kraken=MATCH.get(key),
            )
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return list(items.values())


class Feed:
    def __init__(self, client):
        self.client = client
        self.cache = OrderedDict()
        self.after = 0
        self.lock = asyncio.Lock()
        self.error = None

    async def fetch(self, **params):
        wait = self.after - time.monotonic()
        if self.lock.locked() or wait > 7:
            raise ValueError("CoinGecko is cooling down. Retry shortly.")
        async with self.lock:
            if wait > 0:
                await asyncio.sleep(wait)
            self.after = time.monotonic() + 7
            try:
                r = await self.client.get(URL, params=dict(vs_currency="usd", **params))
                if r.status_code == 429:
                    self.after = time.monotonic() + 90
                r.raise_for_status()
                rows = r.json()
                if not isinstance(rows, list):
                    raise ValueError
                return rows
            except (httpx.HTTPError, ValueError) as ex:
                raise ValueError(
                    "CoinGecko unavailable or rate limited. Retry later."
                ) from ex

    async def page(self, page):
        cached = self.cache.get(page)
        if cached and time.time() - cached["time"] < TTL:
            return cached
        rows = await self.fetch(
            category="meme-token", order="volume_desc", per_page=PAGE_SIZE, page=page
        )
        now = int(time.time())
        data = dict(items=parse(rows, now), time=now, more=len(rows) == PAGE_SIZE)
        self.cache[page] = data
        self.cache.move_to_end(page)
        if len(self.cache) > 16:
            self.cache.popitem(last=False)
        return data

    def command(self, engine, request, now):
        state = deepcopy(engine.state)
        studies = state.setdefault("studies", {})
        key = request.id
        if request.action == "simulate":
            if not state["running"] or state["emergency"] or not engine.fresh(now):
                raise ValueError("Start the paper bot with fresh prices first")
            if key in studies or len(studies) >= 10:
                raise ValueError("Already tracking or ten experiments open")
            coin = next(
                (
                    row
                    for page in reversed(self.cache.values())
                    for row in page["items"]
                    if row["id"] == key and now - page["time"] <= MAX_AGE
                ),
                None,
            )
            if (
                not coin
                or not -2 <= now - coin["time"] <= MAX_AGE
                or not coin["volume"]
            ):
                raise ValueError(
                    "Refresh this page for a current market price and volume"
                )
            r = state["config"]["rules"]
            # Pure what-if comparison against a later reference price. No order or wallet.
            record = dict(
                id=key,
                symbol=coin["symbol"],
                name=coin["name"],
                source="CoinGecko",
                requested=now,
                amount=str(request.amount),
                status="Waiting",
                time=coin["time"],
                stop=r["stop"],
                target=r["target"],
                minutes=min(r["expiry"], 15),
                cost=max(2.0, 2 * (r["fee"] + r["slippage"]) + r["spread"]),
            )
            studies[key] = record
        else:
            if key not in studies:
                raise ValueError("Experiment is no longer open")
            record = studies[key]
            if request.action == "exit":
                if record["status"] != "Tracking" or not state["running"]:
                    raise ValueError("No active experiment")
                record.update(status="Exiting", exitRequested=now)
            else:
                record.update(status="Canceled")
                studies.pop(key)
        engine.commit(state, [("study", record, None)])

    async def worker(self, engine):
        while True:
            if not engine.state["running"] or not engine.state.get("studies"):
                await asyncio.sleep(3)
                continue
            ids = list(engine.state["studies"])
            try:
                rows = await self.fetch(ids=",".join(ids), per_page=len(ids))
            except ValueError as ex:
                self.error = str(ex)
                await asyncio.sleep(20)
                continue
            now = int(time.time())
            self.error = None
            if engine.state["running"] and engine.fresh(now):
                advance(engine, parse(rows, now), now)
            await asyncio.sleep(65)


def advance(engine, items, now):
    state = deepcopy(engine.state)
    if not state["running"] or state["emergency"]:
        return
    quotes = {item["id"]: item for item in items}
    rows = []
    for key, record in list(state.get("studies", {}).items()):
        q = quotes.get(key)
        if record["status"] == "Waiting" and now - record["requested"] > 600:
            record["status"] = "Expired"
        elif (
            not q
            or not -2 <= now - q["time"] <= MAX_AGE
            or q["time"]
            <= max(record["time"], record["requested"], record.get("exitRequested", 0))
        ):
            continue
        else:
            price = Decimal(str(q["price"]))
            if record["status"] == "Waiting":
                if not q["volume"]:
                    continue
                record.update(entry=str(price), opened=q["time"], status="Tracking")
            move = (price / Decimal(record["entry"]) - 1) * 100
            net = move - Decimal(str(record["cost"]))
            record.update(
                time=q["time"],
                price=str(price),
                net=str(net),
                pnl=str(Decimal(record["amount"]) * net / 100),
            )
            if record["status"] == "Exiting":
                record["status"] = "Closed"
            elif move <= -Decimal(str(record["stop"])):
                record["status"] = "Stop"
            elif move >= Decimal(str(record["target"])):
                record["status"] = "Target"
            elif q["time"] >= record["opened"] + 60 * record["minutes"]:
                record["status"] = "Time limit"
        if record["status"] != "Tracking":
            state["studies"].pop(key)
            rows.append(("study_result", record, None))
        else:
            rows.append(("study", record, None))
    if rows:
        engine.commit(state, rows)
