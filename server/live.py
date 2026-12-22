"""One explicitly authorized, time-limited spot session. No ambient start or retry."""

import asyncio
import os
import secrets
import time
from decimal import ROUND_DOWN, ROUND_UP
from decimal import Decimal as D
from typing import Literal
from uuid import uuid4

from pydantic import Field

from .broker import d, exit_reason
from .quant import Config, Strict, assess
from .store import log
from .venues import Blocked, Coinbase, Kraken, order_id, require

# Paper market additions must never grant a new venue permission.
ELIGIBLE = ["SOL", "BTC", "ETH", "XRP", "ADA", "AVAX", "LINK", "DOT", "LTC", "UNI"]
VENUES = {"Kraken": Kraken, "Coinbase": Coinbase}
FINAL = {"Filled", "Canceled"}


class AccountQuery(Strict):
    venue: Literal["Kraken", "Coinbase"]
    symbol: str


class Mandate(AccountQuery):
    maxOrder: float = Field(gt=0, le=10000)
    budget: float = Field(gt=0, le=10000)
    loss: float = Field(gt=0, le=1000)
    minutes: int = Field(ge=1, le=1440)
    maxFee: float = Field(gt=0, le=1.5)
    slippage: float = Field(gt=0, le=0.5)


class Authorization(Strict):
    ticket: str = Field(max_length=100)
    confirmation: str = Field(max_length=80)


class Recovery(Strict):
    id: str = Field(
        pattern=r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$"
    )


def recovery_enabled(venue):
    prefix = venue.upper()
    return (
        all(
            os.getenv(k)
            for k in [
                prefix + "_KEY",
                prefix + "_SECRET",
                "NEXUS_PASSWORD",
                "NEXUS_ORIGIN",
            ]
        )
        and len(os.getenv("NEXUS_PASSWORD", "")) >= 16
        and os.getenv("NEXUS_ORIGIN", "").startswith("https://")
        and os.getenv("COOKIE_SECURE") == "1"
        and not os.getenv("NEXUS_OFFLINE")
    )


def configured(venue):
    try:
        cap = D(os.getenv("NEXUS_DAILY_USD", "0"))
    except ArithmeticError:
        return False
    return (
        recovery_enabled(venue)
        and os.getenv("NEXUS_LIVE") == "armed"
        and cap.is_finite()
        and cap > 0
    )


def verified_receipt(o, result, balances):
    qty, cost, fee = result
    usd, base = balances
    require(
        all(n.is_finite() and n >= 0 for n in (qty, cost, fee, usd, base)),
        "Invalid exchange receipt",
    )
    buy = o["side"] == "BUY"
    require(
        base == d(o["baseBefore"]) + (qty if buy else -qty)
        and abs(usd - (d(o["cashBefore"]) + (-cost if buy else cost) - fee))
        <= D(".01"),
        "Balance mismatch · check venue",
    )
    if not qty:
        require(
            cost == fee == 0 and usd == d(o["cashBefore"]),
            "Unexpected cost or cash movement",
        )
        return dict(
            status="Canceled",
            cost="0",
            fee="0",
            executed="0",
            cash=str(usd),
            balance=str(base),
        )
    require(qty == d(o["qty"]) and cost > 0, "Unexpected execution quantity")
    require(
        cost <= d(o["notional"]) if buy else cost >= d(o["notional"]),
        "Limit price discrepancy",
    )
    require(100 * fee <= d(o["maxFee"]) * cost, "Fee discrepancy")
    return dict(
        status="Filled",
        cost=str(cost),
        fee=str(fee),
        executed=str(qty),
        average=str(cost / qty),
        cash=str(usd),
        balance=str(base),
    )


def rounded(n, step, up=False):
    return (n / step).to_integral_value(rounding=ROUND_UP if up else ROUND_DOWN) * step


def sizing_fraction(r):
    return min(
        d(r.allocation) / 100,
        d(r.exposure) / 100,
        d(r.risk) / (d(r.stop) + 2 * d(r.maxFee) + 2 * d(r.slippage) + d(r.spread)),
    )


def minimum_entry(venue, q, r):
    # Test the sell minimum too. An entry near the minimum may be too small
    # to exit after a decline. Actual depth and prices can still change.
    price = rounded(d(q["ask"]) * (1 + d(r.slippage) / 100), venue.tick)
    stop_bid = d(q["bid"]) * (1 - d(r.stop) / 100)
    exit_price = rounded(stop_bid * (1 - d(r.slippage) / 100), venue.tick)
    require(price > 0 and exit_price > 0, "Price below tick size")
    units = rounded(
        max(venue.minimum, venue.cost / price, venue.cost / exit_price),
        venue.step,
        True,
    )
    return units, units * price * (1 + d(r.maxFee) / 100)


def construct(venue, q, side, amount, limit, fee, *, rules):
    buy = side == "BUY"
    book = "ask" if buy else "bid"
    price = rounded(
        d(q[book]) * (1 + (1 if buy else -1) * d(limit) / 100), venue.tick, not buy
    )
    qty = rounded(amount / (price * (1 + d(fee) / 100)) if buy else amount, venue.step)
    require(
        qty > 0 and qty >= venue.minimum and price * qty >= venue.cost,
        "Below exchange minimum",
    )
    if buy:
        min_qty, _ = minimum_entry(venue, q, rules)
        require(qty >= min_qty, "Order too small to exit at modeled stop")
        require(qty <= d(q["bidSize"]) / 4, "Insufficient displayed exit depth")
    require(qty <= d(q[book + "Size"]) / 4, "Insufficient displayed depth")
    require(buy or qty == amount, "Untradeable residual quantity")
    return dict(
        id=str(uuid4()),
        venue=venue.name,
        symbol=venue.sym,
        side=side,
        price=format(price, "f"),
        qty=format(qty, "f"),
        notional=str(price * qty),
        time=int(time.time()),
    )


class Live:
    def __init__(self, engine, http):
        self.engine = engine
        self.db = engine.db
        self.http = http
        self.lock = asyncio.Lock()
        self.running = False
        self.pending = None
        self.next_lookup = 0
        self.generation = 0
        self.info = "Locked · no session"
        self.view = {}
        self.last = self.db.live_latest()
        self.data_epoch = engine.epoch
        if any(o["status"] not in FINAL for o in self.last):
            self.info = "Unresolved order · reconciliation required"

    def state(self):
        return dict(
            running=self.running,
            info=self.info,
            markets=ELIGIBLE,
            available={k: configured(k) for k in VENUES},
            session=self.view,
            orders=self.last[:50],
            recovery={k: recovery_enabled(k) for k in VENUES},
            unresolved=[o for o in self.last if o["status"] not in FINAL],
        )

    def audit(self, kind, message):
        rows = []
        log(rows, kind, message)
        self.engine.commit(self.engine.state, rows)

    def stop(self, reason):
        active = self.running
        self.generation += 1
        self.pending = None
        self.running = False
        self.info = reason
        if active:
            try:
                self.audit("Live", f"Live session stopped · {reason}")
            except Exception:
                self.info = "Stopped · storage fault, verify orders at venue"

    def guard(self, g):
        require(
            self.generation == g
            and self.engine.epoch == self.data_epoch
            and not self.engine.state["emergency"],
            "Session stopped",
        )
        require(
            not self.engine.state["running"] and self.engine.fresh(int(time.time())),
            "Pause paper trading and verify market health",
        )

    def used(self):
        return sum(
            (
                d(o["cost"]) + d(o["fee"])
                for o in self.last
                if o["side"] == "BUY"
                and o["status"] == "Filled"
                and time.time() - o.get("verifiedAt", o["time"]) < 86400
            ),
            D(0),
        )

    async def inspect_account(self, request):
        # This operation uses no preview, dispatch, or order-management methods.
        require(
            not self.running and self.engine.healthy,
            "Stop live trading and verify storage",
        )
        require(
            request.symbol in ELIGIBLE,
            "Unsupported spot market",
        )
        require(
            recovery_enabled(request.venue),
            "Configure secure account access on the host",
        )
        require(
            time.monotonic() >= self.next_lookup,
            "Wait 15 seconds between account checks",
        )
        self.next_lookup = time.monotonic() + 15
        self.pending = None
        g = self.generation
        venue = VENUES[request.venue](self.http, request.symbol)
        try:
            trade = await venue.check(recovery=True)
            usd, base = await venue.balance()
            require(
                all(n.is_finite() and n >= 0 for n in (usd, base)),
                "Invalid account balances",
            )
            require(
                self.generation == g and not self.running, "Account check interrupted"
            )
        except Exception:
            self.audit("Live", f"{request.venue} account check blocked")
            raise
        self.audit(
            "Live",
            f"{request.venue} account read · {request.symbol}/USD · no orders requested",
        )
        return dict(
            venue=request.venue,
            symbol=request.symbol,
            time=int(time.time()),
            cash=str(usd),
            base=str(base),
            permissions="View and trade" if trade else "View only",
        )

    async def prepare(self, m, cookie):
        require(
            not self.running and configured(m.venue),
            "Live trading is locked on the host",
        )
        require(
            m.symbol in ELIGIBLE,
            "Choose a supported non-speculative spot pair",
        )
        require(m.maxOrder <= m.budget and m.loss <= m.budget, "Invalid session limits")
        require(
            all(o["status"] in FINAL for o in self.last),
            "Unresolved order · manual reconciliation required",
        )
        require(
            d(m.budget) + self.used() <= d(os.environ["NEXUS_DAILY_USD"]),
            "Rolling daily budget exceeded",
        )
        self.stop("Preparing account")
        self.data_epoch = self.engine.epoch
        g = self.generation
        self.guard(g)
        venue = VENUES[m.venue](self.http, m.symbol)
        cfg = Config(**self.engine.state["config"])
        cfg.strategies.pop("Meme momentum", None)
        cfg.botChooses = False
        cfg.paperTrials = False
        cfg.autoPick = False  # Historical selector is restricted to simulation.
        require(cfg.strategies, "Enable a non-speculative strategy")
        r = cfg.rules
        r.fee = r.maxFee = m.maxFee
        r.slippage = m.slippage
        require(
            r.target > 2 * (r.fee + r.slippage) + r.spread,
            "Target does not cover costs",
        )
        await venue.check()
        usd, base = await venue.balance()
        self.guard(g)
        require(base == 0, "Use an isolated account with zero starting asset balance")
        require(usd >= d(m.budget), "Insufficient available USD")
        require(
            d(m.maxOrder) <= usd * min(d(r.allocation), d(r.exposure)) / 100,
            "Order exceeds account allocation",
        )
        require(
            d(m.maxOrder) * (1 + d(r.maxFee) / 100) >= venue.cost,
            "Order below venue minimum",
        )
        q = await venue.book(self.engine.quotes[m.symbol])
        require(0 <= time.time() - q["time"] < 15, "Stale execution book")
        require(
            d(m.maxOrder)
            >= max(venue.cost, d(q["ask"]) * venue.minimum)
            * (1 + d(r.maxFee + r.slippage) / 100),
            "Raise the order size or choose a different pair",
        )
        construct(
            venue,
            q,
            "BUY",
            min(
                d(m.maxOrder),
                usd * sizing_fraction(r),
            ),
            m.slippage,
            m.maxFee,
            rules=r,
        )
        self.guard(g)
        ticket = secrets.token_urlsafe(32)
        self.pending = (ticket, cookie, time.time() + 60, m, venue, cfg, usd, g)
        self.info = "Review required · no orders authorized"
        return dict(
            ticket=ticket, usd=str(usd), mandate=m.model_dump(), config=cfg.model_dump()
        )

    def start(self, a, cookie):
        require(self.pending is not None, "Review a fresh mandate first")
        ticket, owner, expires, m, venue, cfg, usd, g = self.pending
        self.pending = None
        self.guard(g)
        require(
            configured(m.venue)
            and owner == cookie
            and time.time() < expires
            and secrets.compare_digest(a.ticket, ticket)
            and a.confirmation == "START LIVE " + m.venue.upper(),
            "Authorization expired or mismatched",
        )
        self.venue = venue
        self.cfg = cfg
        self.m = m
        self.cash = usd
        self.base = D(0)
        self.peak = usd
        self.used_session = D(0)
        self.position = None
        self.cooldown = 0
        self.losses = 0
        self.last_attempt = 0
        self.last_sync = 0
        self.view = dict(
            **m.model_dump(),
            cash=str(usd),
            base="0",
            start=str(usd),
            until=int(time.time()) + 60 * m.minutes,
            spent="0",
            config=cfg.model_dump(),
        )
        rows = [("live_authorization", dict(self.view), None)]
        log(
            rows,
            "Live",
            f"Session authorized · {m.venue} · {m.symbol}/USD · {m.minutes} min",
        )
        self.engine.commit(self.engine.state, rows)
        self.running = True
        self.info = "Autonomous session active"

    def write(self, o, status, **kwargs):
        record = dict(o, status=status, **kwargs)
        try:
            self.db.live_write(record)
            self.last = self.db.live_latest()
        except Exception:
            self.engine.healthy = False
            self.stop("Order journal fault · restart required")
            raise
        o.update(record)

    async def recover(self, client_id):
        # Called only under the same lock as step(). No order submission on this path.
        require(
            not self.running and self.engine.healthy,
            "Stop trading and resolve storage faults first",
        )
        self.last = self.db.live_latest()
        o = next((dict(x) for x in self.last if x["id"] == client_id), None)
        require(
            o and o["status"] in ("Dispatching", "Submitted"),
            "No unresolved order with this ID",
        )
        require(
            {"baseBefore", "cashBefore", "maxFee"} <= o.keys(),
            "Legacy order lacks balance evidence · offline review required",
        )
        require(
            recovery_enabled(o["venue"]), "Configure secure read access for this venue"
        )
        self.stop("Checking exchange records")
        g = self.generation
        self.audit("Live", f"Reconciliation requested · {o['venue']} · {client_id}")
        venue = VENUES[o["venue"]](self.http, o["symbol"])
        try:
            await venue.check(recovery=True)
            tx = order_id(o.get("tx") or await venue.locate(o))
            result = await venue.query(tx, o)
            require(result is not None, "Exchange has not confirmed a final outcome")
            receipt = verified_receipt(o, result, await venue.balance())
            require(
                g == self.generation and not self.running, "Reconciliation interrupted"
            )
            self.write(o, **receipt, tx=tx, verifiedAt=int(time.time()), recovered=True)
        except Exception:
            self.info = "Unresolved order · verify venue history"
            self.audit("Live", f"Reconciliation blocked · {client_id}")
            raise
        self.view = {}
        self.info = f"Reconciled · {o['status']} · session stopped"
        self.audit("Live", f"{self.info} · {client_id}")
        return dict(status=o["status"], id=client_id, tx=tx)

    async def settle(self, o):
        tx = order_id(await self.venue.submit(o))
        self.write(o, "Submitted", tx=tx)
        result = None
        for wait in (1, 2, 4):
            await asyncio.sleep(wait)
            result = await self.venue.query(tx, o)
            if result is not None:
                break
        require(result is not None, "Unconfirmed order · check venue")
        usd, base = await self.venue.balance()
        receipt = verified_receipt(o, result, (usd, base))
        self.write(o, **receipt, verifiedAt=int(time.time()))
        qty, cost, fee = result
        self.audit(
            "Live", f"{o['venue']} · {o['side']} {o['symbol']} · {o['status']} · {tx}"
        )
        if not qty:
            if self.running:
                self.info = "No fill · waiting for next signal"
            return
        buy = o["side"] == "BUY"
        if buy:
            self.used_session += cost + fee
            self.position = dict(
                price=str(cost / qty),
                peak=str(cost / qty),
                time=int(time.time()),
                basis=str(cost + fee),
            )
        else:
            self.losses = (
                self.losses + 1 if cost - fee < d(self.position["basis"]) else 0
            )
            self.position = None
            self.cooldown = time.time() + self.cfg.rules.cooldown * 60
        self.cash, self.base = usd, base
        self.view.update(cash=str(usd), base=str(base), spent=str(self.used_session))
        if self.running:
            self.info = "Confirmed " + o["side"] + " · balances reconciled"

    async def step(self):
        g = self.generation
        self.guard(g)
        m = self.m
        v = self.venue
        r = self.cfg.rules
        now = int(time.time())
        require(
            configured(m.venue) and now < self.view["until"],
            "Session expired or disabled",
        )
        feed = self.engine.quotes[m.symbol]
        q = await v.book(feed)
        self.guard(g)
        require(
            abs(q["bid"] / feed["bid"] - 1) < 0.005
            and abs(q["ask"] / feed["ask"] - 1) < 0.005,
            "Venue price divergence",
        )
        s = assess(q, self.engine.bars.get(m.symbol, []), self.cfg, int(time.time()))
        require(
            all(
                s["checks"][k]
                for k in (
                    "Approved spot pair",
                    "Fresh quote",
                    "Continuous history",
                    "Spread",
                    "Two-sided depth",
                    "Last trade near book",
                )
            ),
            "Market integrity check failed",
        )
        if now - self.last_sync >= 30:
            require(
                await v.balance() == (self.cash, self.base),
                "Unexpected account activity",
            )
            self.last_sync = now
        bid = d(q["bid"])
        eq = self.cash + self.base * bid
        self.peak = max(self.peak, eq)
        loss = d(self.view["start"]) - eq
        self.view.update(
            equity=str(eq),
            mark=str(bid),
            time=q["time"],
            decision=s["decision"],
            reason=s["reason"],
            score=s["score"],
        )
        breached = (
            loss >= min(d(m.loss), d(self.view["start"]) * d(r.daily) / 100)
            or 100 * (1 - eq / self.peak) >= d(r.drawdown)
            or self.losses >= r.lossLimit
        )
        if self.position:
            self.position.update(
                mark=str(bid), peak=str(max(bid, d(self.position["peak"])))
            )
            reason = "Loss limit" if breached else exit_reason(self.position, r, now)
            self.view.update(
                decision="SELL" if reason else "HOLD",
                reason=reason or "Monitoring position",
            )
            if not reason or now - self.last_attempt < 10:
                return
            side = "SELL"
            amount = self.base
        else:
            require(not breached, "Loss limit reached")
            if (
                s["decision"] != "BUY"
                or now < self.cooldown
                or now - self.last_attempt < 60
            ):
                return
            require(all(s["checks"].values()), "Entry rejected")
            side = "BUY"
            amount = min(
                d(m.maxOrder),
                d(m.budget) - self.used_session,
                d(os.environ["NEXUS_DAILY_USD"]) - self.used(),
                self.cash,
                eq * sizing_fraction(r),
            )
        o = construct(v, q, side, amount, m.slippage, m.maxFee, rules=r)
        o.update(signal=self.view["reason"], bookTime=q["time"], strategy=s["strategy"])
        await v.check()
        require(
            await v.balance() == (self.cash, self.base), "Unexpected balance change"
        )
        fee = await v.preview(o)
        require(0 <= fee <= d(m.maxFee), "Venue fee above limit")
        self.guard(g)
        current = self.engine.quotes[m.symbol]
        require(
            abs(current["ask"] / q["ask"] - 1) < 0.005
            and abs(current["bid"] / q["bid"] - 1) < 0.005,
            "Market changed during preview",
        )
        require(
            self.running
            and time.time() < self.view["until"]
            and 0 <= time.time() - q["time"] < 15,
            "Order expired before dispatch",
        )
        self.last_attempt = now
        self.write(
            o,
            "Dispatching",
            cashBefore=str(self.cash),
            baseBefore=str(self.base),
            maxFee=str(m.maxFee),
        )
        await self.settle(o)
        if breached:
            self.stop("Loss limit reached")
        elif not self.position and self.used_session >= d(m.budget) - v.cost:
            self.stop("Buy budget exhausted")

    async def run(self):
        while True:
            if self.running:
                async with self.lock:
                    try:
                        if self.running:
                            await self.step()
                    except Blocked as ex:
                        self.stop(str(ex))
                    except Exception:
                        self.stop("Venue or storage fault · verify balances and orders")
            await asyncio.sleep(6)
