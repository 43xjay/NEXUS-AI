"""Closed-bar indicators and long-only signal proposals. All rates in % unless marked bps."""

import json
from pathlib import Path
from statistics import fmean, pstdev

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .selection import select

SYMBOLS = dict(
    SOL="Solana",
    BTC="Bitcoin",
    ETH="Ethereum",
    XRP="XRP",
    DOGE="Dogecoin",
    ADA="Cardano",
    AVAX="Avalanche",
    LINK="Chainlink",
    DOT="Polkadot",
    LTC="Litecoin",
    UNI="Uniswap",
    SUI="Sui",
)
LEGACY_MARKETS = tuple(SYMBOLS)
SYMBOLS.update(
    SHIB="Shiba Inu",
    PEPE="Pepe",
    BONK="Bonk",
    WIF="dogwifhat",
    FLOKI="Floki",
    PENGU="Pudgy Penguins",
)
MEMES = frozenset(("DOGE", "SHIB", "PEPE", "BONK", "WIF", "FLOKI", "PENGU"))

CATALOG = json.loads(
    Path(__file__).with_name("meme_catalog.json").read_text(encoding="utf-8")
)["coins"]
PAPER_MARKETS = {**SYMBOLS, **{k: v["name"] for k, v in CATALOG.items()}}
PAPER_MEMES = MEMES.union(CATALOG)

BOT_LIMIT = 8

STRATEGIES = [
    "Momentum",
    "Breakout",
    "Volume anomaly",
    "Trend following",
    "Mean reversion",
    "Meme momentum",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Rules(Strict):
    allocation: float = Field(4, gt=0, le=20)
    exposure: float = Field(20, gt=0, le=80)
    slots: int = Field(BOT_LIMIT, ge=1, le=20)
    memeSlots: int = Field(2, ge=0, le=20)
    memeExposure: float = Field(6, ge=0, le=20)
    daily: float = Field(3, gt=0, le=20)
    drawdown: float = Field(8, gt=0, le=40)
    lossLimit: int = Field(3, ge=1, le=20)
    stop: float = Field(1.5, gt=0, le=20)
    target: float = Field(3, gt=0, le=100)
    trail: float = Field(1.8, gt=0, le=30)
    expiry: int = Field(180, ge=1, le=10080)
    cooldown: int = Field(10, ge=0, le=1440)
    volume: float = Field(100000, ge=1000, le=1e12)
    depth: float = Field(50, ge=1, le=1e10)
    spread: float = Field(0.25, gt=0, le=2)
    slippage: float = Field(0.2, gt=0, le=2)
    fee: float = Field(0.4, ge=0, le=2)
    maxFee: float = Field(0.5, ge=0, le=2)
    risk: float = Field(0.3, gt=0, le=2)
    history: int = Field(60, ge=40, le=500)
    age: int = Field(60, ge=0, le=5256000)
    concentration: float = Field(25, gt=0, le=100)
    pool: float = Field(50000, ge=0, le=1e10)

    @property
    def bot_limit(self):
        return min(self.slots, BOT_LIMIT)


class Config(Strict):
    markets: list[str] = Field(
        default_factory=lambda: list(SYMBOLS), max_length=len(PAPER_MARKETS)
    )
    # markets remains the operator's saved list while the bot has control.
    botChooses: bool = False
    autoPick: bool = False
    paperTrials: bool = False
    rules: Rules = Rules()
    strategies: dict[str, int] = dict.fromkeys(STRATEGIES[:5], 60)

    @model_validator(mode="after")
    def require_estimate(self):
        if self.botChooses:
            self.autoPick = True
        else:
            self.paperTrials = False
        return self

    def universe(self, supported):
        return tuple(supported) if self.botChooses else tuple(self.markets)

    @field_validator("markets")
    @classmethod
    def allowed_markets(cls, symbols):
        if (
            len(set(symbols)) != len(symbols)
            or not set(symbols) <= PAPER_MARKETS.keys()
        ):
            raise ValueError("Select unique supported markets")
        return symbols


def saved_config(raw):
    # An upgrade must never expand a stored operator selection.
    return Config(**{"markets": list(LEGACY_MARKETS), **raw}).model_dump()


def ema(xs, period):
    out = [xs[0]]
    for x in xs[1:]:
        out.append(out[-1] + 2 / (period + 1) * (x - out[-1]))
    return out


def indicators(bars):
    b = bars[-120:]
    p = [x[4] for x in b]
    v = [x[5] for x in b]
    last = p[-1]
    delta = [a - c for a, c in zip(p[-14:], p[-15:-1])]
    up = sum(max(0, x) for x in delta)
    down = up - sum(delta)
    rsi = 100 * up / (up + down) if up + down else 50
    fast = ema(p, 12)
    slow = ema(p, 26)
    mac = [x - y for x, y in zip(fast, slow)]
    atr = fmean(max(a[2], c) - min(a[3], c) for a, c in zip(b[-14:], p[-15:-1]))
    vol = fmean(v[-21:-1])
    ratio = v[-1] / vol if vol else 0
    mom = (last / p[-11] - 1) * 100
    trend = (fast[-1] / slow[-1] - 1) * 100
    sigma = pstdev(p[-20:])
    z = (last - fmean(p[-20:])) / sigma if sigma else 0
    volatility = 100 * atr / last
    regime = (
        "Abnormal"
        if abs(mom) > 10
        else "High volatility"
        if volatility > 1.5
        else "Low volatility"
        if volatility < 0.015
        else "Bullish"
        if trend > 0.08
        else "Bearish"
        if trend < -0.08
        else "Sideways"
    )
    return dict(
        rsi=rsi,
        ema12=fast[-1],
        ema26=slow[-1],
        macd=mac[-1],
        hist=mac[-1] - ema(mac, 9)[-1],
        atr=atr,
        volatility=volatility,
        vwap=sum(a * c for a, c in zip(p, v)) / sum(v) if sum(v) else last,
        volumeRatio=ratio,
        momentum=mom,
        z=z,
        regime=regime,
        support=min(x[3] for x in b[-21:-1]),
        resistance=max(x[2] for x in b[-21:-1]),
        trend=trend,
        close=last,
    )


def assess(q, bars, cfg, now):
    r = cfg.rules
    closed = [x for x in bars if x[0] + 60 <= now]
    spread = (q["ask"] - q["bid"]) / q["price"] * 100
    depth = min(q["askSize"], q["bidSize"]) * q["price"]
    checks = {
        "Approved spot pair": q["source"] in ("Kraken", "Demo", "Replay", "Coinbase")
        and q["symbol"] in (SYMBOLS if q["source"] == "Demo" else PAPER_MARKETS),
        "Fresh quote": -2 <= now - q["time"] <= 20,
        "Continuous history": len(closed) >= r.history
        and now - closed[-1][0] < 150
        and all(
            y[0] - x[0] == 60
            for x, y in zip(closed[-r.history : -1], closed[1 - r.history :])
        ),
        "Spread": 0 <= spread <= r.spread,
        "Two-sided depth": depth >= r.depth,
        "Volume": q["volume"] >= r.volume,
        "Last trade near book": abs((q["ask"] + q["bid"]) / 2 / q["price"] - 1) < 0.01,
    }
    f = indicators(closed) if len(closed) >= 40 else {}
    checks["Stable regime"] = f.get("regime") not in (
        "Abnormal",
        "High volatility",
        None,
    )
    if depth < r.depth and f:
        f["regime"] = "Liquidity stress"
    imbalance = (q["bidSize"] - q["askSize"]) / max(q["bidSize"] + q["askSize"], 1e-9)
    failed = [k for k, v in checks.items() if not v]
    cost = 2 * (r.fee + 0.025) + spread
    out = dict(
        checks=checks,
        features=f,
        spread=spread,
        depth=depth,
        imbalance=imbalance,
        cost=cost,
        score=0,
        risk=round(100 * len(failed) / len(checks)),
        decision="REJECT",
        reason=", ".join(failed),
        strategy="Risk engine",
        time=q["time"],
    )
    if not f:
        return out
    m = f["momentum"]
    rv = f["volumeRatio"]
    z = f["z"]
    trend = f["trend"]
    score = round(
        max(
            0,
            min(
                100,
                40
                + min(22, max(-22, m * 20))
                + min(18, rv * 8)
                + min(15, max(-15, trend * 40))
                + 5 * imbalance,
            ),
        )
    )
    out["score"] = score
    if failed:
        return out
    signals = {
        "Momentum": m > 0.3 and rv > 1 and 50 < f["rsi"] < 80 and trend > 0,
        "Breakout": f["close"] > f["resistance"] and rv > 1.4,
        "Volume anomaly": 2.5 < rv < 10 and m > 0.2 and f["close"] > f["vwap"],
        "Trend following": trend > 0.12 and f["hist"] > 0 and m > 0,
        "Mean reversion": z < -1.8 and f["rsi"] < 32 and f["regime"] == "Sideways",
        "Meme momentum": q["symbol"] in PAPER_MEMES
        and m > 1
        and rv > 2
        and q["trades"] > 5000,
    }
    out.update(
        decision="HOLD",
        reason="No enabled entry meets its threshold",
        strategy="Strategy scan",
    )
    # Prefer the dedicated setup when it qualifies alongside a generic breakout.
    for name in sorted(cfg.strategies, key=lambda k: k != "Meme momentum"):
        minimum = cfg.strategies[name]
        strength = round(min(100, -z * 30)) if name == "Mean reversion" else score
        if signals[name] and strength >= minimum:
            move = (
                abs(f["vwap"] / f["close"] - 1) * 100
                if name == "Mean reversion"
                else max(m, 4 * f["volatility"])
            )
            out.update(strategy=name, score=strength)
            if min(move, r.target) <= cost:
                out["reason"] = "Move below estimated round-trip costs"
                continue
            out.update(
                decision="BUY",
                reason=f"10m {m:+.2f}% · volume {rv:.2f}× · RSI {f['rsi']:.0f}",
            )
            if cfg.autoPick:
                select(
                    out,
                    closed,
                    r,
                    trials=cfg.botChooses
                    and cfg.paperTrials
                    and q["source"] in ("Kraken", "Replay"),
                )
            break
    return out
