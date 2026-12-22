"""Restricted, USD-only exchange transports. No withdrawal, transfer or margin API."""

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal as D
from urllib.parse import urlencode

import jwt

from .market import kraken


class Blocked(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Blocked(message)


def positive(value):
    v = D(str(value))
    require(v.is_finite() and v > 0, "Invalid venue number")
    return v


def order_id(tx):
    require(
        isinstance(tx, str) and re.fullmatch(r"[A-Za-z0-9-]{1,80}", tx),
        "Invalid exchange order identifier",
    )
    return tx


def verify_identity(order, client, pair, expected_pair, side, qty, price):
    require(
        client == order["id"]
        and pair == expected_pair
        and side == order["side"]
        and positive(qty) == D(order["qty"])
        and positive(price) == D(order["price"]),
        "Exchange order differs from the recorded request",
    )


class Kraken:
    name = "Kraken"

    def __init__(self, http, symbol):
        self.http = http
        self.sym = symbol
        self.pair = symbol + "USD"
        self.nonce = 0

    async def private(self, action, **data):
        self.nonce = max(self.nonce + 1, time.time_ns() // 1000)
        path = "/0/private/" + action
        body = urlencode({"nonce": self.nonce, **data})
        digest = hashlib.sha256((str(self.nonce) + body).encode()).digest()
        sig = hmac.digest(
            base64.b64decode(os.environ["KRAKEN_SECRET"]),
            path.encode() + digest,
            "sha512",
        )
        r = await self.http.post(
            "https://api.kraken.com" + path,
            content=body,
            headers={
                "API-Key": os.environ["KRAKEN_KEY"],
                "API-Sign": base64.b64encode(sig).decode(),
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        r.raise_for_status()
        j = r.json()
        require(not j["error"], "Kraken rejected the request")
        return j["result"]

    async def check(self, *, recovery=False):
        info = await self.private("GetApiKeyInfo")
        perms = set(info["permissions"])
        read = {"query-funds", "query-open-trades", "query-closed-trades"}
        trade = read | {"modify-trades", "close-trades"}
        require(
            perms == trade or (recovery and perms == read), "Kraken permission mismatch"
        )
        pairs, _, _ = await kraken(self.http, "AssetPairs", {"pair": self.pair})
        require(len(pairs) == 1, "Ambiguous Kraken product")
        self.load_product(next(iter(pairs.values())), recovery=recovery)
        return perms == trade

    def load_product(self, p, *, recovery=False):
        require(
            (recovery or p["status"] == "online")
            and p["quote"] == "ZUSD"
            and p["wsname"]
            in (
                {self.sym + "/USD", "XBT/USD"}
                if self.sym == "BTC"
                else {self.sym + "/USD"}
            ),
            "Kraken pair unavailable",
        )
        self.base = p["base"]
        self.pair = p["altname"]
        self.tick = positive(p["tick_size"])
        self.step = D(1).scaleb(-int(p["lot_decimals"]))
        self.minimum = positive(p["ordermin"])
        self.cost = positive(p["costmin"])

    async def balance(self):
        require(
            not (await self.private("OpenOrders"))["open"],
            "Open Kraken orders detected",
        )
        b = await self.private("Balance")
        return D(b.get("ZUSD", "0")), D(b.get(self.base, "0"))

    async def book(self, q):
        return q.copy()

    def params(self, o):
        return dict(
            pair=self.pair,
            type=o["side"].lower(),
            ordertype="limit",
            volume=o["qty"],
            price=o["price"],
            timeinforce="FOK",
            oflags="fciq",
            cl_ord_id=o["id"],
        )

    async def preview(self, o):
        volume = await self.private("TradeVolume", pair=self.pair)
        fee = D(next(iter(volume["fees"].values()))["fee"])
        await self.private("AddOrder", **self.params(o), validate="true")
        return fee

    async def submit(self, o):
        deadline = (
            datetime.fromtimestamp(time.time() + 7, timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
        return (await self.private("AddOrder", **self.params(o), deadline=deadline))[
            "txid"
        ][0]

    async def locate(self, o):
        result = await self.private(
            "ClosedOrders", cl_ord_id=o["id"], start=o["time"] - 60, closetime="open"
        )
        rows = result["closed"]
        require(
            len(rows) == 1 and int(result["count"]) == 1,
            "No unique closed Kraken order found",
        )
        return order_id(next(iter(rows)))

    async def query(self, tx, o):
        row = (await self.private("QueryOrders", txid=order_id(tx)))[tx]
        descr = row["descr"]
        require(
            descr["ordertype"] == "limit" and descr["leverage"] in ("none", "0", ""),
            "Unexpected Kraken order type",
        )
        verify_identity(
            o,
            row["cl_ord_id"],
            descr["pair"],
            self.pair,
            descr["type"].upper(),
            row["vol"],
            descr["price"],
        )
        if row["status"] not in ("closed", "canceled", "expired"):
            return None
        qty = D(row["vol_exec"])
        require(
            (row["status"] == "closed") == (qty > 0), "Inconsistent Kraken fill status"
        )
        return qty, D(row["cost"]), D(row["fee"])


class Coinbase:
    name = "Coinbase"

    def __init__(self, http, symbol):
        self.http = http
        self.sym = symbol
        self.pair = symbol + "-USD"

    async def private(self, endpoint, data=None, params=None):
        method = "POST" if data else "GET"
        host = "api.coinbase.com/api/v3/brokerage/" + endpoint
        key = os.environ["COINBASE_KEY"]
        now = int(time.time())
        token = jwt.encode(
            dict(sub=key, iss="cdp", nbf=now, exp=now + 90, uri=method + " " + host),
            os.environ["COINBASE_SECRET"].replace("\\n", "\n"),
            algorithm="ES256",
            headers=dict(kid=key, nonce=secrets.token_hex(16)),
        )
        r = await self.http.request(
            method,
            "https://" + host,
            json=data,
            params=params,
            headers={"Authorization": "Bearer " + token},
        )
        r.raise_for_status()
        return r.json()

    async def check(self, *, recovery=False):
        p = await self.private("key_permissions")
        require(
            p["can_view"] is True
            and isinstance(p["can_trade"], bool)
            and (recovery or p["can_trade"] is True)
            and p["can_transfer"] is False,
            "Coinbase permission mismatch · transfers must be disabled",
        )
        self.load_product(
            await self.private("products/" + self.pair), recovery=recovery
        )
        return p["can_trade"]

    def load_product(self, product, *, recovery=False):
        require(
            product["product_id"] == self.pair
            and product["product_type"] == "SPOT"
            and (
                recovery
                or (
                    product["status"] == "online"
                    and not any(
                        product[k]
                        for k in (
                            "trading_disabled",
                            "cancel_only",
                            "post_only",
                            "auction_mode",
                            "is_disabled",
                            "view_only",
                        )
                    )
                )
            ),
            "Coinbase pair unavailable",
        )
        self.tick = positive(product["price_increment"])
        self.step = positive(product["base_increment"])
        self.minimum = positive(product["base_min_size"])
        self.cost = positive(product["quote_min_size"])

    async def balance(self):
        orders = await self.private(
            "orders/historical/batch", params={"order_status": "OPEN"}
        )
        require(not orders["orders"], "Open Coinbase orders detected")
        result = await self.private("accounts", params={"limit": 250})
        require(not result["has_next"], "Use a dedicated Coinbase portfolio")
        b = {}
        for row in result["accounts"]:
            k = row["currency"]
            if k not in ("USD", self.sym):
                continue
            require(
                k not in b and D(row["hold"]["value"]) == 0 and row["active"],
                "Ambiguous or reserved balance",
            )
            b[k] = D(row["available_balance"]["value"])
        return b.get("USD", D(0)), b.get(self.sym, D(0))

    async def book(self, q):
        book = (
            await self.private(
                "product_book", params={"product_id": self.pair, "limit": 1}
            )
        )["pricebook"]
        return self.parse_book(q, book)

    def parse_book(self, q, book):
        require(book["product_id"] == self.pair, "Mismatched book")
        a = book["asks"][0]
        b = book["bids"][0]
        stamp = datetime.fromisoformat(book["time"]).timestamp()
        return dict(
            q,
            ask=float(positive(a["price"])),
            bid=float(positive(b["price"])),
            askSize=float(positive(a["size"])),
            bidSize=float(positive(b["size"])),
            time=int(stamp),
            source="Coinbase",
        )

    def params(self, o):
        return dict(
            product_id=self.pair,
            side=o["side"],
            order_configuration={
                "limit_limit_fok": dict(base_size=o["qty"], limit_price=o["price"])
            },
        )

    async def preview(self, o):
        p = await self.private("orders/preview", self.params(o))
        require(not p.get("errs") and p.get("preview_id"), "Coinbase preview failed")
        self.preview_id = p["preview_id"]
        return 100 * D(p["commission_total"]) / D(o["notional"])

    async def submit(self, o):
        data = await self.private(
            "orders",
            dict(**self.params(o), client_order_id=o["id"], preview_id=self.preview_id),
        )
        require(data["success"], "Coinbase rejected submission")
        return data["success_response"]["order_id"]

    async def locate(self, o):
        def utc(t):
            return (
                datetime.fromtimestamp(t, timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )

        params = {
            "product_ids": self.pair,
            "start_date": utc(o["time"] - 60),
            "end_date": utc(o["time"] + 300),
            "limit": 100,
        }
        matches = []
        for _ in range(5):
            result = await self.private("orders/historical/batch", params=params)
            matches.extend(
                x["order_id"]
                for x in result["orders"]
                if x.get("client_order_id") == o["id"]
            )
            if result["has_next"] is False:
                break
            params = {**params, "cursor": result["cursor"]}
        else:
            raise Blocked("Coinbase history search incomplete")
        require(len(matches) == 1, "No unique Coinbase order found")
        return order_id(matches[0])

    async def query(self, tx, o):
        row = (await self.private("orders/historical/" + order_id(tx)))["order"]
        require(
            row["order_id"] == tx and row["product_type"] == "SPOT", "Order mismatch"
        )
        spec = row["order_configuration"]["limit_limit_fok"]
        verify_identity(
            o,
            row["client_order_id"],
            row["product_id"],
            self.pair,
            row["side"],
            spec["base_size"],
            spec["limit_price"],
        )
        if row["status"] not in ("FILLED", "CANCELLED", "EXPIRED", "FAILED"):
            return None
        qty = D(row["filled_size"])
        require(
            (row["status"] == "FILLED") == (qty > 0),
            "Inconsistent Coinbase fill status",
        )
        if qty and row["settled"] is not True:
            return None
        return qty, D(row["filled_value"]), D(row["total_fees"])
