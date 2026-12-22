from statistics import fmean, pstdev

from .broker import account, exit_reason, fill, halt, mark, order
from .quant import assess
from .selection import MAX_HISTORY
from .model import VERSIONS, opinion


def replay(symbol, bars, balance, config, spread, first=0, end=None, version=None):
    # At each open only prior candles can inform a signal or estimated book.
    a = account(balance, bars[first][0])
    trades = []
    curve = []
    utilization = []
    r = config.rules
    for i in range(max(r.history, first), end or len(bars)):
        now, price = bars[i][:2]
        prior = bars[max(0, i - 500) : i]
        size = prior[-1][5] * 0.05
        q = dict(
            price=price,
            ask=price * (1 + spread / 200),
            bid=price * (1 - spread / 200),
            askSize=size,
            bidSize=size,
            symbol=symbol,
            source="Replay",
            time=now,
            volume=sum(b[4] * b[5] for b in prior) * 1440 / len(prior),
            trades=0,
        )
        m = mark(a, {symbol: q}, now)
        # Preserve the existing simulated book and volume assumptions while
        # matching the automatic selector's longer evidence window.
        evidence = bars[max(0, i - MAX_HISTORY) : i] if config.autoPick else prior
        s = assess(q, evidence, config, now)
        p = a["positions"].get(symbol)
        reason = exit_reason(p, r, now) if p else None
        if version and not p and s["decision"] == "BUY":
            assessment = opinion(symbol, s, version) if len(prior) >= 120 else None
            if not assessment or assessment["verdict"] != "Pass":
                s["decision"] = "HOLD"
        if reason or (not p and s["decision"] == "BUY" and not halt(a, m, r)):
            if reason:
                s.update(strategy=p["strategy"], reason=reason)
            o = order(symbol, "SELL" if p else "BUY", 0, s, now - 1, key=str(now))
            if config.botChooses and not p:
                o["botChoice"] = True
            try:
                trades.append(fill(a, m, q, s, o, r, now))
            except ValueError:
                pass
            m = mark(a, {symbol: q}, now)
        curve.append([now, float(m["equity"]), float(m["dd"])])
        utilization.append(float(m["deployed"]) / float(m["equity"]))
    pl = [float(t["pnl"]) for t in trades if t["side"] == "SELL"]
    wins = [x for x in pl if x > 0]
    losses = [x for x in pl if x < 0]
    ret = [y[1] / x[1] - 1 for x, y in zip(curve, curve[1:])]

    def ratio(dev):
        return fmean(ret) / dev if dev and len(ret) >= 30 else None

    return dict(
        curve=curve,
        trades=trades,
        stats={
            "Net %": float(m["total"]),
            "Gross %": float(m["total"]) + 100 * float(a["fees"]) / balance,
            "Max drawdown %": float(a["maxDD"]),
            "Win %": 100 * len(wins) / len(pl) if pl else None,
            "Profit factor": sum(wins) / -sum(losses) if losses else None,
            "Avg win": fmean(wins) if wins else None,
            "Avg loss": fmean(losses) if losses else None,
            "EV": fmean(pl) if pl else None,
            "Fees": float(a["fees"]),
            "Utilization %": 100 * fmean(utilization),
            "Sharpe / bar": ratio(pstdev(ret)) if ret else None,
            "Sortino / bar": ratio(fmean(min(0, x) ** 2 for x in ret) ** 0.5)
            if ret
            else None,
        },
    )


def experiment(symbol, bars, balance, config, spread, research=False):
    n = len(bars)
    if n < config.rules.history + 60:
        raise ValueError("Need 60 more candles than minimum history")
    cut = config.rules.history
    splits = [cut, cut + (n - cut) // 2, cut + 4 * (n - cut) // 5, n]
    report = replay(symbol, bars, balance, config, spread)
    report["periods"] = {
        k: replay(symbol, bars, balance, config, spread, i, j)["stats"]
        for k, i, j in zip(["Train", "Validation", "Test"], splits, splits[1:])
    }
    report["comparison"] = {
        k: replay(
            symbol,
            bars,
            balance,
            config.model_copy(update={"strategies": {k: t}}),
            spread,
        )["stats"]
        for k, t in config.strategies.items()
    }
    # Expanding training windows with disjoint, flat-start out-of-sample folds.
    # No parameter is selected using a future period.
    for i in range(3):
        start = splits[1] + (n - splits[1]) * i // 3
        stop = splits[1] + (n - splits[1]) * (i + 1) // 3
        report["periods"][f"Walk-forward {i + 1} · {start} prior bars"] = replay(
            symbol, bars, balance, config, spread, start, stop
        )["stats"]
    if research and n >= 180:
        report["modelRuns"] = {
            v: replay(
                symbol, bars, balance, config, spread, first=max(120, cut), version=v
            )["stats"]
            for v, markets in VERSIONS.items()
            if symbol in markets
        }
        if report["modelRuns"]:
            report["modelRuns"]["Original"] = replay(
                symbol, bars, balance, config, spread, first=max(120, cut)
            )["stats"]
    return report
