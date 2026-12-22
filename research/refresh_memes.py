"""Refresh reviewed Kraken USD identities. Run from project root, review and commit the diff."""

import json
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import httpx

CATEGORY = "coins/markets?vs_currency=usd&category=meme-token&order=id_asc&per_page=250"
VENUE = "exchanges/kraken/tickers?order=base_target"


def match(pairs, tickers, memes):
    ids = defaultdict(set)
    for t in tickers:
        if (
            t["target"] == "USD"
            and t.get("coin_id")
            and t["market"]["identifier"] == "kraken"
        ):
            ids[t["base"]].add(t["coin_id"])
    category = {coin["id"]: coin["name"] for coin in memes}
    result = {}
    for key, pair in pairs.items():
        base, _, quote = pair.get("wsname", "").partition("/")
        if (
            quote != "USD"
            or pair.get("status") != "online"
            or pair.get("aclass_base") != "currency"
            or not re.fullmatch("[A-Z0-9]{1,18}", base)
        ):
            continue
        if len(ids[base]) != 1:
            continue
        identity = next(iter(ids[base]))
        if identity in category:
            symbol = {"XDG": "DOGE", "XBT": "BTC"}.get(base, base)
            if symbol in result:
                raise ValueError("Duplicate Kraken USD symbol")
            result[symbol] = dict(id=identity, name=category[identity][:80], pair=key)
    if len({row["id"] for row in result.values()}) != len(result):
        raise ValueError("Duplicate coin IDs")
    return result


def pages(client, path, limit):
    for i in range(1, 101):
        for attempt in range(5):
            time.sleep(8)
            r = client.get(f"https://api.coingecko.com/api/v3/{path}&page={i}")
            if r.status_code not in (429, 500, 502, 503, 504):
                break
            time.sleep(max(int(r.headers.get("retry-after", "0")), 15 * 2**attempt))
        r.raise_for_status()
        rows = r.json()
        if path == VENUE:
            rows = rows["tickers"]
        yield from rows
        if len(rows) < limit:
            return
    raise RuntimeError("Pagination incomplete")


def save(coins):
    dest = Path("server/meme_catalog.json")
    if not {"DOGE", "SHIB", "BONK", "FLOKI", "PEPE", "WIF", "PENGU"} <= coins.keys():
        raise ValueError("Unexpected/incomplete catalog")
    data = dict(
        source="CoinGecko meme-token and Kraken USD spot pairs",
        date=str(datetime.now(timezone.utc).date()),
        coins=coins,
    )
    print(len(coins), "matched coins")
    dest.write_text(
        json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    with httpx.Client(timeout=20) as client:
        pairs = (
            client.get("https://api.kraken.com/0/public/AssetPairs")
            .raise_for_status()
            .json()["result"]
        )
        save(match(pairs, pages(client, VENUE, 100), pages(client, CATEGORY, 250)))
