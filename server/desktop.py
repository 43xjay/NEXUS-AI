"""Local, read-only Kraken balance check. The browser never submits a signing secret."""

import asyncio
import re
import secrets
import time
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import HTTPException, Request

from .venues import Blocked, require


def payload(body):
    if type(body) is not dict or set(body) != {"key", "nonce", "info", "balance"}:
        raise Blocked("Invalid request")
    key, nonce, info, balance = (
        body[field] for field in ("key", "nonce", "info", "balance")
    )
    require(
        all(isinstance(x, str) for x in (key, nonce, info, balance)), "Invalid request"
    )
    require(
        re.fullmatch(r"[a-zA-Z0-9+/]{40,80}={0,2}", key), "Check the API key format"
    )
    require(
        re.fullmatch(r"[0-9]{13}", nonce) and abs(time.time() - int(nonce) / 1000) < 90,
        "Check your computer clock",
    )
    require(
        all(re.fullmatch(r"[a-zA-Z0-9+/]{86}==", x) for x in (info, balance)),
        "Invalid request signature",
    )
    return key, nonce, info, balance


async def read_balances(http, body):
    key, nonce, info, balance = payload(body)

    async def call(action, stamp, signature):
        response = await http.post(
            "https://api.kraken.com/0/private/" + action,
            headers={
                "API-Key": key,
                "API-Sign": signature,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            content="nonce=" + stamp,
            follow_redirects=False,
        )
        require(
            response.status_code != 429, "Kraken rate limit. Wait a minute and retry."
        )
        response.raise_for_status()
        data = response.json()
        if data["error"] != []:
            if "EAPI:Invalid nonce" in data["error"]:
                raise Blocked(
                    "Check the system clock and use a separate read-only key."
                )
            raise Blocked(
                "Kraken declined the request. Check your key pair, IP restrictions and permissions."
            )
        return data["result"]

    details = await call("GetApiKeyInfo", nonce, info)
    require(
        secrets.compare_digest(details["api_key"], key), "Unexpected account response"
    )
    scopes = set(details["permissions"])
    require(
        "query-funds" in scopes
        and scopes <= {"query-funds", "query-closed-trades", "query-open-trades"},
        "Use a dedicated read-only key with Query Funds. Remove trading, transfer and other permissions.",
    )
    amounts = await call("Balance", str(int(nonce) + 1), balance)
    rows = []
    require(isinstance(amounts, dict), "Invalid balance response")
    for symbol, value in amounts.items():
        require(
            re.fullmatch("[A-Za-z0-9._-]{1,48}", symbol)
            and isinstance(value, str)
            and len(value) < 60,
            "Unknown balance format",
        )
        amount = Decimal(value)
        require(
            amount.is_finite() and abs(amount.adjusted()) <= 40,
            "Unexpected balance value",
        )
        if amount:
            rows.append({"asset": symbol, "amount": format(amount, "f")})
    return {
        "venue": "Kraken",
        "time": int(time.time()),
        "balances": sorted(rows, key=lambda a: a["asset"]),
    }


class Desktop:
    def __init__(self, origin):
        self.origin = origin
        self.lock = asyncio.Lock()
        self.after = 0

    def local(self, request):
        return (
            request.client
            and request.client.host == "127.0.0.1"
            and "http://" + request.headers.get("host", "") == self.origin
            and request.headers.get("origin", self.origin) == self.origin
        )

    async def check(self, req: Request, http):
        if (
            not self.local(req)
            or req.headers.get("origin") != self.origin
            or req.headers.get("content-type") != "application/json"
            or req.headers.get("sec-fetch-site") != "same-origin"
            or not req.headers.get("content-length", "").isdigit()
            or not 0 < int(req.headers["content-length"]) <= 1024
        ):
            raise HTTPException(403, "Only this computer may check account access")
        if self.lock.locked() or time.monotonic() < self.after:
            raise HTTPException(429, "Wait 10 seconds before refreshing Kraken")
        async with self.lock:
            self.after = time.monotonic() + 10
            try:
                return await read_balances(http, await req.json())
            except Blocked as e:
                raise HTTPException(409, str(e)) from None
            except (
                ValueError,
                InvalidOperation,
                KeyError,
                TypeError,
                httpx.HTTPError,
                AttributeError,
            ):
                raise HTTPException(
                    503, "Kraken check failed. Verify your network and try again."
                ) from None
