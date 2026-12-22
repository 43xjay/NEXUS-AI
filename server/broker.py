"""Pure account transitions shared by the paper worker and chronological replay."""

from decimal import ROUND_DOWN
from decimal import Decimal as D
from uuid import uuid4


def d(n):
    return D(str(n))


def uid():
    return uuid4().hex


def account(balance, now):
    s = str(balance)
    return dict(
        id=uid(),
        start=s,
        cash=s,
        high=s,
        day=now // 86400,
        open=s,
        maxDD="0",
        realized="0",
        fees="0",
        losses=0,
        positions={},
        cooldowns={},
        pending={},
        created=now,
    )


def marks(a, quotes):
    value = cost = D(0)
    for sym, p in a["positions"].items():
        value += d(p["qty"]) * d(quotes[sym]["bid"] if sym in quotes else p["mark"])
        cost += d(p["basis"])
    equity = d(a["cash"]) + value
    return dict(
        equity=str(equity),
        deployed=str(value),
        unrealized=str(value - cost),
        daily=str(100 * (equity / d(a["open"]) - 1)),
        total=str(100 * (equity / d(a["start"]) - 1)),
        dd=str(100 * (1 - equity / d(a["high"]))),
    )


def mark(a, quotes, now):
    for sym, p in a["positions"].items():
        if sym in quotes:
            price = d(quotes[sym]["bid"])
            p.update(mark=str(price), peak=str(max(d(p["peak"]), price)))
    m = marks(a, quotes)
    a["high"] = str(max(d(a["high"]), d(m["equity"])))
    a["maxDD"] = str(max(d(a["maxDD"]), d(m["dd"])))
    if a["day"] != now // 86400:
        a.update(day=now // 86400, open=m["equity"], losses=0)
    return marks(a, quotes)


def halt(a, m, r):
    if d(m["daily"]) <= -d(r.daily):
        return "Daily loss limit"
    if d(m["dd"]) >= d(r.drawdown):
        return "Drawdown limit"
    if a["losses"] >= r.lossLimit:
        return "Consecutive loss limit"


def exit_reason(p, r, now):
    price = d(p["mark"])
    entry = d(p["price"])
    if price <= entry * (1 - d(r.stop) / 100):
        return "Stop loss"
    if price >= entry * (1 + d(r.target) / 100):
        return "Take profit"
    if price <= d(p["peak"]) * (1 - d(r.trail) / 100):
        return "Trailing stop"
    if now - p["time"] >= r.expiry * 60:
        return "Position expired"


def order(symbol, side, amount, signal, now, limit=None, key=None):
    return dict(
        id=key or uid(),
        symbol=symbol,
        side=side,
        amount=str(amount),
        strategy=signal["strategy"],
        reason=signal["reason"],
        time=now,
        limit=limit,
        status="Pending",
    )


def validate(a, m, q, s, o, r, now):
    sym = o["symbol"]
    if not -2 <= now - q["time"] <= 20 or not s["checks"]["Fresh quote"]:
        raise ValueError("Stale quote")
    if not s["checks"]["Spread"] or not s["checks"]["Two-sided depth"]:
        raise ValueError("Insufficient book liquidity or excessive spread")
    if r.fee > r.maxFee:
        raise ValueError("Fee exceeds limit")
    if o["side"] == "SELL":
        if sym not in a["positions"]:
            raise ValueError("No open position")
        return d(a["positions"][sym]["qty"])
    if not all(s["checks"].values()):
        raise ValueError("Safety check failed: " + s["reason"])
    reason = halt(a, m, r)
    if reason:
        raise ValueError(reason)
    if sym in a["positions"]:
        raise ValueError("Already held")
    if now < a["cooldowns"].get(sym, 0):
        raise ValueError("Cooldown")
    if len(a["positions"]) >= r.slots:
        raise ValueError("Position limit")
    eq = d(m["equity"])
    fraction = d(r.fee) / 100
    cap = min(
        eq * d(r.allocation) / 100,
        eq * d(r.exposure) / 100 - d(m["deployed"]),
        d(a["cash"]) / (1 + fraction),
        eq
        * d(r.risk)
        / (d(r.stop) + 2 * d(r.fee) + d(s["spread"]) + 2 * d(r.slippage)),
    )
    amount = d(o["amount"]) or cap
    if amount > cap or amount < d(".01"):
        raise ValueError("Cash, allocation, exposure or risk limit")
    if d(r.target) <= 2 * (d(r.fee) + d(r.slippage)) + d(s["spread"]):
        raise ValueError("Target below cost ceiling")
    return amount / (d(q["ask"]) * (1 + d(r.slippage) / 100))


def fill(a, m, q, s, o, r, now):
    if o["status"] != "Pending" or now <= o["time"]:
        raise ValueError("Invalid order state")
    if now - o["time"] > (300 if o["limit"] else 90):
        raise ValueError("Order expired")
    requested = validate(a, m, q, s, o, r, now)
    buy = o["side"] == "BUY"
    sym = o["symbol"]
    book = "ask" if buy else "bid"
    size = d(q[book + "Size"])
    qty = min(requested, size / 4).quantize(d("1e-12"), rounding=ROUND_DOWN)
    if not qty:
        raise ValueError("Quantity below precision")
    slip = d(".025") + d(".4") * qty / size
    if slip > d(r.slippage):
        raise ValueError("Slippage limit")
    price = d(q[book]) * (1 + (1 if buy else -1) * slip / 100)
    if o["limit"] and (
        (buy and price > d(o["limit"])) or (not buy and price < d(o["limit"]))
    ):
        return None
    gross = price * qty
    fee = gross * d(r.fee) / 100
    cash = d(a["cash"])
    pnl = D(0)
    if buy:
        if gross + fee > cash:
            raise ValueError("Insufficient funds")
        cash -= gross + fee
        a["positions"][sym] = dict(
            symbol=sym,
            qty=str(qty),
            basis=str(gross + fee),
            price=str(price),
            mark=str(q["bid"]),
            peak=str(price),
            time=now,
            strategy=o["strategy"],
        )
    else:
        p = a["positions"][sym]
        basis = d(p["basis"]) * qty / d(p["qty"])
        cash += gross - fee
        pnl = gross - fee - basis
        a["realized"] = str(d(a["realized"]) + pnl)
        a["losses"] = a["losses"] + 1 if pnl < 0 else 0
        if qty >= requested:
            del a["positions"][sym]
            a["cooldowns"][sym] = now + 60 * r.cooldown
        else:
            p.update(qty=str(requested - qty), basis=str(d(p["basis"]) - basis))
    a.update(cash=str(cash), fees=str(d(a["fees"]) + fee))
    o.update(
        status="Filled" if requested <= size / 4 else "Partial · remainder canceled",
        qty=str(qty),
        price=str(price),
        value=str(gross),
        fee=str(fee),
        slip=str(slip),
        pnl=str(pnl),
        filled=now,
        cash=str(cash),
        source=q["source"],
        quoteTime=q["time"],
    )
    return o
