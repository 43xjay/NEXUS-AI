"""Run from project root with python -m research.train after fetching Kraken candles."""

import csv
import functools
import hashlib
import json
import operator
from datetime import UTC, datetime
from math import isfinite
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor

from server import broker
from server.model import NAMES, PATH, SYMBOLS, predict, vector
from server.quant import Config, assess

DATA = Path(".runtime/kraken")
DAYS = ["2026-01-01", "2026-05-01", "2026-07-01", "2026-10-01"]
CUT = [int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) for day in DAYS]
SPREAD = 0.08
BALANCE = 10000
CFG = Config()


def load(sym):
    bars = []
    sources = json.loads((DATA / "sources.json").read_text())
    for i in range(1, 4):
        name = f"{sym}-{i}.csv"
        path = DATA / name
        expected = next(s["sha256"] for s in sources if s["file"] == name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Archive checksum changed")
        with path.open() as src:
            for row in csv.reader(src):
                t = int(row[0])
                o, h, l, c, v = map(float, row[1:6])
                if (
                    t % 60
                    or not CUT[0] <= t < CUT[-1]
                    or (bars and t <= bars[-1][0])
                    or not (0 < l <= min(o, c) <= max(o, c) <= h and v >= 0)
                    or not all(map(isfinite, (h, v)))
                ):
                    raise ValueError(f"Invalid candle for {sym} at {t}")
                bars.append([t, o, h, l, c, v])
    return bars


def quote(sym, bars, i, volume):
    now, price = bars[i][:2]
    size = bars[i - 1][5] * 0.05
    return {
        "price": price,
        "ask": price * (1 + SPREAD / 200),
        "bid": price * (1 - SPREAD / 200),
        "bidSize": size,
        "askSize": size,
        "symbol": sym,
        "source": "Replay",
        "time": now,
        "volume": volume,
        "trades": 0,
    }


def label(bars, i, end):
    # Entry at the next open, default stop, target, trailing exit and 3h expiry.
    # Skip all right-censored labels and gaps. Round-trip taker fee is 0.8%.
    start = bars[i][0]
    if (
        i + 180 >= len(bars)
        or start + 180 * 60 >= end
        or bars[i + 180][0] != start + 180 * 60
    ):
        return None
    entry = bars[i][1] * 1.0004 * 1.00025
    peak = entry
    for j in range(i + 1, i + 181):
        bid = bars[j][1] * 0.9996
        peak = max(peak, bid)
        if bid <= entry * 0.985 or bid >= entry * 1.03 or bid <= peak * 0.982:
            break
    return 100 * (bid * 0.99975 * 0.996 / (entry * 1.004) - 1)


def proposals(sym):
    bars = load(sym)
    out = {}
    day = 0.0
    left = 0
    for i in range(1, len(bars)):
        t = bars[i][0]
        day += bars[i - 1][4] * bars[i - 1][5]
        while left < i and bars[left][0] < t - 86400:
            day -= bars[left][4] * bars[left][5]
            left += 1
        if i < 120:
            continue
        q = quote(sym, bars, i, day)
        s = assess(q, bars[i - 120 : i], CFG, t)
        if s["decision"] != "BUY":
            continue
        dest = next(x for x in CUT if x > t)
        y = label(bars, i, dest)
        out[t] = [vector(s["features"]), y, s["strategy"], day]
    print(sym, len(bars), len(out), "candidate bars", flush=True)
    (DATA / (sym + ".json")).write_text(json.dumps(out, allow_nan=False))
    return len(bars)


def freeze(clf):
    trees = []
    for row in clf.estimators_:
        t = row[0].tree_
        trees.append(
            [
                [
                    int(t.feature[i]),
                    float(t.threshold[i]),
                    int(t.children_left[i]),
                    int(t.children_right[i]),
                ]
                if t.children_left[i] != -1
                else [float(t.value[i, 0, 0]) * clf.learning_rate]
                for i in range(t.node_count)
            ]
        )
    return {"version": "K1", "bias": float(clf.init_.constant_[0, 0]), "trees": trees}


def candidates(sym):
    return {
        int(k): v for k, v in json.loads((DATA / (sym + ".json")).read_text()).items()
    }


def compare(job):
    sym, model, first = job
    bars = load(sym)
    signals = candidates(sym)
    results = []
    for period, left, right in zip(["Validation", "Test"], [first, CUT[2]], CUT[2:]):
        for use in [False, True]:
            a = broker.account(BALANCE, left)
            wins = closes = buys = 0
            skipped = 0
            for i in range(120, len(bars)):
                t = bars[i][0]
                if not left <= t < right:
                    continue
                row = signals.get(t)
                if not row and not a["positions"]:
                    continue
                q = quote(sym, bars, i, row[3] if row else 0)
                m = broker.mark(a, {sym: q}, t)
                p = a["positions"].get(sym)
                if p:
                    reason = broker.exit_reason(p, CFG.rules, t)
                    if not reason:
                        continue
                elif use and predict(model, row[0]) <= 0:
                    skipped += 1
                    continue
                s = assess(q, bars[i - 120 : i], CFG, t)
                if p:
                    s.update(strategy=p["strategy"], reason=reason)
                elif s["decision"] != "BUY":
                    raise ValueError("Proposal changed")
                o = broker.order(sym, "SELL" if p else "BUY", 0, s, t - 1, key=str(t))
                try:
                    fill = broker.fill(a, m, q, s, o, CFG.rules, t)
                except ValueError:
                    continue
                if fill["side"] == "BUY":
                    buys += 1
                else:
                    closes += 1
                    wins += int(float(fill["pnl"]) > 0)
                broker.mark(a, {sym: q}, t)
            final = broker.marks(a, {})
            results.append(
                {
                    "symbol": sym,
                    "period": period,
                    "variant": "Filtered" if use else "Original",
                    "entries": buys,
                    "exits": closes,
                    "wins": wins,
                    "blocked": skipped,
                    "net": float(final["total"]),
                    "drawdown": float(a["maxDD"]),
                    "fees": float(a["fees"]),
                    "open": bool(a["positions"]),
                }
            )
    return results


def train(counts, symbols=SYMBOLS, version="K1"):
    # Round 2 includes one more month of training. June stays separate.
    days = DAYS.copy()
    if version != "K1":
        days[1] = "2026-06-01"
    cutoff = int(datetime.fromisoformat(days[1]).replace(tzinfo=UTC).timestamp())
    X, y = [], []
    for sym in symbols:
        for t, (f, net, *_) in candidates(sym).items():
            if t + 180 * 60 < cutoff and net is not None:
                X.append(f)
                y.append(net)
    # Fixed before validation. No selection on the later samples.
    clf = GradientBoostingRegressor(
        n_estimators=60,
        max_depth=2,
        min_samples_leaf=50,
        learning_rate=0.05,
        random_state=7,
        loss="squared_error",
    )
    clf.fit(X, y)
    model = freeze(clf)
    model["version"] = version
    if not np.allclose(clf.predict(X), [predict(model, x) for x in X], atol=1e-7):
        raise ValueError("Export mismatch")
    with Pool(3) as workers:
        results = functools.reduce(
            operator.iadd,
            workers.map(compare, [(s, model, cutoff) for s in symbols]),
            [],
        )
    report = {
        "version": version,
        "source": "Kraken OHLCVT",
        "dates": days,
        "rows": sum(counts),
        "examples": len(y),
        "initial": BALANCE,
        "results": results,
        "features": list(NAMES),
        "importance": clf.feature_importances_.tolist(),
    }
    model["report"] = report
    filename = (
        PATH if version == "K1" else PATH.with_name("kraken_" + version + ".json")
    )
    filename.write_text(
        json.dumps(model, allow_nan=False, separators=(",", ":")) + "\n"
    )
    print(json.dumps(report, indent=2))


def rounds():
    for version, syms in [("K2", (*SYMBOLS, "XRP", "ADA")), ("D1", ("DOGE",))]:
        counts = [
            sum(sum(1 for line in (DATA / f"{s}-{q}.csv").open()) for q in (1, 2, 3))
            for s in syms
        ]
        train(counts, syms, version)


if __name__ == "__main__":
    with Pool(3) as workers:
        counts = workers.map(proposals, (*SYMBOLS, "XRP", "ADA", "DOGE"))
    train(counts[:3])
    rounds()
