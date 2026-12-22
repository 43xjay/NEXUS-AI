"""Advisory only. Frozen numeric tree data, never pickle or executable input."""

import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).with_name("kraken_model.json")
SYMBOLS = ("BTC", "ETH", "SOL")
NAMES = (
    "10m return",
    "Volume ratio",
    "RSI",
    "EMA spread",
    "MACD histogram",
    "ATR %",
    "Z-score",
    "VWAP gap",
    "Support gap",
    "Resistance gap",
)


def vector(f):
    p = f["close"]
    return [
        f["momentum"],
        f["volumeRatio"],
        f["rsi"],
        f["trend"],
        f["hist"] * 100 / p,
        f["volatility"],
        f["z"],
        (p / f["vwap"] - 1) * 100,
        (p / f["support"] - 1) * 100,
        (p / f["resistance"] - 1) * 100,
    ]


def predict(model, x):
    out = model["bias"]
    for tree in model["trees"]:
        i = 0
        while len(tree[i]) > 1:
            feat, threshold, left, right = tree[i]
            i = left if x[feat] <= threshold else right
        out += tree[i][0]
    return out


VERSIONS = {"K1": SYMBOLS, "K2": (*SYMBOLS, "XRP", "ADA"), "D1": ("DOGE",)}


@lru_cache(maxsize=3)
def frozen(version="K1"):
    if version not in VERSIONS:
        raise ValueError("Unknown model")
    path = PATH if version == "K1" else PATH.with_name("kraken_" + version + ".json")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["version"] != version or data["report"]["features"] != list(NAMES):
        raise ValueError("Model mismatch")
    return data


def opinion(symbol, signal, version):
    if (
        symbol not in VERSIONS[version]
        or signal["decision"] != "BUY"
        or not all(signal["checks"].values())
    ):
        return None
    net = predict(frozen(version), vector(signal["features"]))
    return {"model": version, "net": net, "verdict": "Pass" if net > 0 else "Skip"}


def monitor(engine, now):
    # Reading paper proposals is independent of market ingestion and execution.
    notes = []
    if engine.mode != "paper" or not engine.fresh(now):
        return notes
    for sym, signal in engine.signals.items():
        closed = [b for b in engine.bars.get(sym, []) if b[0] + 60 <= now]
        if len(closed) < 120 or sym in engine.state["account"]["positions"]:
            continue
        for version in VERSIONS:
            verdict = opinion(sym, signal, version)
            if verdict:
                notes.append(
                    dict(
                        **verdict,
                        symbol=sym,
                        time=signal["time"],
                        strategy=signal["strategy"],
                    )
                )
    return notes
