import math
import os
import re
import time
from email.utils import parsedate_to_datetime

from .quant import CATALOG, PAPER_MARKETS, SYMBOLS

PAIRS = {
    "XXBTZUSD": "BTC",
    "XETHZUSD": "ETH",
    "XXRPZUSD": "XRP",
    "XLTCZUSD": "LTC",
    "XDGUSD": "DOGE",
}
KRAKEN = "https://api.kraken.com/0/public/"
DEX = "https://api.dexscreener.com/"


def number(x, zero=False):
    n = float(x)
    if not math.isfinite(n) or n < 0 or n > 1e22 or (not zero and n == 0):
        raise ValueError("Invalid number")
    return n


def normalize(rows, now):
    bars = []
    for row in rows:
        t = int(row[0])
        o, h, l, c = map(number, row[1:5])
        v = number(row[6], True)
        if (
            t % 60
            or t > now + 2
            or not l <= min(o, c) <= max(o, c) <= h
            or (bars and t <= bars[-1][0])
        ):
            raise ValueError("Invalid candle")
        bars.append([t, o, h, l, c, v])
    if not bars or now - bars[-1][0] > 120:
        raise ValueError("Stale candles")
    return bars


def online_markets(pairs):
    """Build a provider-key -> symbol mapping only for current online spot pairs."""
    result = {}
    for pair, info in pairs.items():
        base, _, quote = info.get("wsname", "").partition("/")
        sym = {"XDG": "DOGE", "XBT": "BTC"}.get(base, base)
        if (
            sym in PAPER_MARKETS
            and quote == "USD"
            and info.get("status") == "online"
            and info.get("aclass_base") == "currency"
            and info.get("quote") == "ZUSD"
            and (sym not in CATALOG or CATALOG[sym]["pair"] == pair)
        ):
            result[pair] = sym
    if not {"BTC", "ETH", "SOL"} <= set(result.values()):
        raise ValueError("Incomplete product metadata")
    return result


def ticker(data, stamp, active=None):
    quotes = {}
    for pair, x in data.items():
        sym = (
            active.get(pair)
            if active is not None
            else PAIRS.get(pair, pair.removesuffix("USD"))
        )
        if sym not in PAPER_MARKETS:
            continue
        try:
            last = number(x["c"][0])
            quote = dict(
                symbol=sym,
                name=PAPER_MARKETS[sym],
                time=stamp,
                source="Kraken",
                price=last,
                ask=number(x["a"][0]),
                bid=number(x["b"][0]),
                askSize=number(x["a"][2], True),
                bidSize=number(x["b"][2], True),
                volume=number(x["v"][1]) * number(x["p"][1]),
                change=(last / number(x["o"]) - 1) * 100,
                trades=int(number(x["t"][1])),
            )
            if quote["bid"] > quote["ask"]:
                raise ValueError("Crossed book")
            quotes[sym] = quote
        except (ValueError, TypeError, KeyError, IndexError, OverflowError):
            if active is None:
                raise
            # Never synthesize liquidity. The engine separately requires all held books.
    required = SYMBOLS.keys() if active is None else {"BTC", "ETH", "SOL"}
    if not required <= quotes.keys():
        raise ValueError("Incomplete feed")
    return quotes


async def candles(client, sym, prior):
    params = dict(pair=sym + "USD", interval=1)
    if len(prior) >= 2 and 0 <= time.time() - prior[-1][0] < 3600:
        params["since"] = prior[-2][0] - 60
    data, _, _ = await kraken(client, "OHLC", params)
    key, series = next((k, v) for k, v in data.items() if k != "last")
    if PAIRS.get(key, key.removesuffix("USD")) != sym:
        raise ValueError("Unexpected candle pair")
    changed = normalize(series, int(time.time()))
    if prior and changed[-1][0] < prior[-1][0]:
        raise ValueError("Regressing candle timestamp")
    if "since" in params:
        if changed[0][0] > prior[-1][0]:
            raise ValueError("Missing finalized candle")
        return ([bar for bar in prior if bar[0] < changed[0][0]] + changed)[
            -720:
        ], changed
    return changed[-720:], changed[-720:]


async def kraken(client, path, params):
    start = time.monotonic()
    response = await client.get(KRAKEN + path, params=params)
    response.raise_for_status()
    stamp = int(parsedate_to_datetime(response.headers["date"]).timestamp())
    if not -2 <= time.time() - stamp <= 20:
        raise ValueError("Stale provider timestamp")
    data = response.json()
    if data["error"]:
        raise ValueError("Kraken API error")
    return data["result"], stamp, round((time.monotonic() - start) * 1000)


def demo(now):
    quotes = {}
    history = {}
    for i, (sym, base) in enumerate(
        zip(
            SYMBOLS,
            [
                145,
                89000,
                2710,
                2.2,
                0.18,
                0.68,
                28,
                16,
                4,
                85,
                7,
                3,
                0.00001234,
                0.00000789,
                0.00001821,
                0.61,
                0.0000791,
                0.0123,
            ],
            strict=True,
        )
    ):

        def level(minute):
            return base * (
                1
                + 0.045 * math.sin(minute / 63 + i)
                + 0.016 * math.sin(minute / 11 + 2 * i)
                + 0.003 * math.sin(minute * 1.731 + i)
                + 0.001 * math.cos(minute * 2.59)
            )

        p = level(now // 60 - 720)
        bars = []
        for j in range(720):
            minute = now // 60 - 719 + j
            end = level(minute)
            bars.append(
                [
                    now // 60 * 60 - (719 - j) * 60,
                    p,
                    max(p, end) * 1.0004,
                    min(p, end) * 0.9996,
                    end,
                    (8500 + 7200 * math.sin(i + minute * 1.79)) / base,
                ]
            )
            p = end
        history[sym] = bars
        p *= 1 + 0.001 * math.sin(now / 6 + i)
        bars[-1][4] = p
        bars[-1][2] = max(p, bars[-1][2])
        bars[-1][3] = min(p, bars[-1][3])
        quotes[sym] = dict(
            symbol=sym,
            name=SYMBOLS[sym],
            source="Demo",
            price=p,
            ask=p * 1.0003,
            bid=p * 0.9997,
            askSize=50000 / p,
            bidSize=42000 / p,
            volume=1e7 * (i + 1),
            change=(p / base - 1) * 100,
            time=now,
            trades=9000,
        )
    return quotes, history


def safety(token, r):
    checks = {
        "Pool liquidity": token["liquidity"] >= r.pool
        if token["liquidity"] is not None
        else None,
        "Age": token["age"] >= r.age if token["age"] is not None else None,
        "Volume": token["volume"] >= r.volume if token["volume"] is not None else None,
        "Mint revoked": None,
        "Freeze revoked": None,
        "Standard token program": None,
        "Largest accounts": None,
        "Liquidity lock": None,
        "Sell restrictions": None,
        "Developer ownership": None,
        "Wallet clusters": None,
        "Transfer taxes": None,
    }
    if "mint" in token:
        checks.update(
            {
                "Mint revoked": token["mint"] is None,
                "Freeze revoked": token["freeze"] is None,
                "Standard token program": token["program"] == "spl-token",
                "Largest accounts": token["top"] <= r.concentration,
            }
        )
    return dict(
        checks=checks,
        risk=round(100 * (1 - sum(v is True for v in checks.values()) / len(checks))),
        classification="High" if False in checks.values() else "Unknown",
    )


async def rpc(client, token):
    async def call(method, opts):
        res = await client.post(
            os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com"),
            json=dict(
                jsonrpc="2.0", id=1, method=method, params=[token["address"], opts]
            ),
        )
        res.raise_for_status()
        return res.json()["result"]["value"]

    data = (
        await call(
            "getAccountInfo", {"encoding": "jsonParsed", "commitment": "finalized"}
        )
    )["data"]
    info = data["parsed"]["info"]
    holders = await call("getTokenLargestAccounts", {"commitment": "finalized"})
    if not holders or data["parsed"]["type"] != "mint":
        raise ValueError("Incomplete RPC data")
    token.update(
        mint=info["mintAuthority"],
        freeze=info["freezeAuthority"],
        program=data["program"],
        top=100 * sum(int(a["amount"]) for a in holders[:10]) / number(info["supply"]),
        rpcTime=int(time.time()),
    )


async def discoveries(client):
    async def get(path):
        res = await client.get(DEX + path)
        res.raise_for_status()
        return res.json()

    profiles = await get("token-profiles/latest/v1")
    addresses = list(
        dict.fromkeys(
            p["tokenAddress"]
            for p in profiles
            if p.get("chainId") == "solana"
            and re.fullmatch("[1-9A-HJ-NP-Za-km-z]{32,44}", p.get("tokenAddress", ""))
        )
    )[:25]
    if not addresses:
        return []
    pairs = await get("tokens/v1/solana/" + ",".join(addresses))
    found = {}
    now = int(time.time())
    for pair in pairs:
        base = pair["baseToken"]
        addr = base["address"]
        if addr not in addresses or not pair.get("priceUsd"):
            continue
        liq = (pair.get("liquidity") or {}).get("usd")
        if addr in found and (liq or 0) <= (found[addr]["liquidity"] or 0):
            continue
        found[addr] = dict(
            address=addr,
            symbol=base["symbol"][:18],
            name=base["name"][:80],
            source="DEX Screener",
            time=now,
            price=number(pair["priceUsd"]),
            liquidity=liq,
            volume=(pair.get("volume") or {}).get("h24"),
            cap=pair.get("marketCap"),
            fdv=pair.get("fdv"),
            age=(now - int(pair["pairCreatedAt"]) / 1000) // 60
            if pair.get("pairCreatedAt")
            else None,
            change=(pair.get("priceChange") or {}).get("h24"),
            activity=(pair.get("txns") or {}).get("h24"),
        )
    return list(found.values())
