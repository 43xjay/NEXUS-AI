import base64
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from server import main
from server.desktop import Desktop, payload, read_balances
from server.venues import Blocked


def proof():
    return {
        "key": "K" * 56,
        "nonce": str(int(time.time() * 1000)),
        "info": base64.b64encode(bytes(64)).decode(),
        "balance": base64.b64encode(bytes([1]) * 64).decode(),
    }


class ReadOnlyTests(unittest.IsolatedAsyncioTestCase):
    async def test_kraken_only_two_reads(self):
        calls = []
        data = proof()

        def route(req):
            calls.append(req.url.path)
            self.assertEqual(req.url.host, "api.kraken.com")
            self.assertEqual(req.method, "POST")
            self.assertEqual(req.headers["API-Key"], data["key"])
            self.assertEqual(
                req.content,
                b"nonce=" + str(int(data["nonce"]) + len(calls) - 1).encode(),
            )
            self.assertEqual(
                req.headers["API-Sign"], data["info" if len(calls) == 1 else "balance"]
            )
            return httpx.Response(
                200,
                json={
                    "error": [],
                    "result": (
                        {
                            "permissions": ["query-funds"],
                            "api_key": data["key"],
                            "iban": "never return this",
                        }
                        if len(calls) == 1
                        else {"ZUSD": "10.05", "XETH": "0"}
                    ),
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as http:
            result = await read_balances(http, data)
        self.assertEqual(calls, ["/0/private/GetApiKeyInfo", "/0/private/Balance"])
        self.assertEqual(result["balances"], [{"asset": "ZUSD", "amount": "10.05"}])
        self.assertNotIn(data["key"], str(result))
        self.assertNotIn("iban", str(result))

    async def test_unsafe_keys_never_read_balances(self):
        calls = []
        data = proof()
        for perms in [
            [],
            ["query-funds", "withdraw-funds"],
            ["query-funds", "modify-trades"],
        ]:

            def route(req, perms=perms):
                calls.append(req.url.path)
                return httpx.Response(
                    200,
                    json={
                        "error": [],
                        "result": {"permissions": perms, "api_key": data["key"]},
                    },
                )

            async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as http:
                with self.assertRaises(Blocked):
                    await read_balances(http, data)
        self.assertEqual(calls, ["/0/private/GetApiKeyInfo"] * 3)

    async def test_invalid_proofs(self):
        for values in [
            {"secret": "denied"},
            {"key": "bad"},
            {"balance": "bad"},
            {"action": "AddOrder"},
            {"nonce": "1000000000000"},
        ]:
            with self.assertRaises(Blocked):
                payload({**proof(), **values})

    async def test_provider_errors_are_redacted(self):
        def route(req):
            return httpx.Response(200, json={"error": ["untrusted message"]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as http:
            with self.assertRaisesRegex(Blocked, "^Kraken declined"):
                await read_balances(http, proof())


class LocalTests(unittest.TestCase):
    def test_no_access_from_remote_host_or_live_calls(self):
        origin = "http://127.0.0.1:3100"
        with (
            tempfile.TemporaryDirectory() as td,
            patch.dict(
                os.environ,
                {
                    "NEXUS_OFFLINE": "1",
                    "NEXUS_LIVE": "off",
                    "DATABASE_URL": "sqlite:///" + td + "/desktop.db",
                },
                clear=True,
            ),
            patch.object(main, "password", "test-session"),
            patch.object(main.app.state, "desktop", Desktop(origin), create=True),
            TestClient(main.app, base_url=origin, client=("127.0.0.1", 3010)) as client,
            patch(
                "server.desktop.read_balances", return_value={"balances": []}
            ) as balances,
        ):
            headers = {
                "Origin": origin,
                "X-Nexus": "1",
                "Sec-Fetch-Site": "same-origin",
            }
            client.headers.update(headers)
            path = "/api/desktop/kraken"
            self.assertEqual(client.post(path, json=proof()).status_code, 401)
            client.post(
                "/api/login", json={"password": "test-session"}
            ).raise_for_status()
            self.assertEqual(
                client.post(
                    "/api/login", json={"password": "test-session"}
                ).status_code,
                401,
            )
            self.assertEqual(client.get("/api/paper/state").json()["desktop"], True)
            for url in ["start", "account", "prepare", "reconcile"]:
                self.assertEqual(
                    client.post("/api/live/" + url, json={}).status_code, 403
                )
            for extra in [
                {"Origin": "https://other.example"},
                {"Host": "attacker.example"},
                {"Sec-Fetch-Site": "cross-site"},
                {"X-Nexus": "0"},
            ]:
                self.assertEqual(
                    client.post(path, json=proof(), headers=extra).status_code, 403
                )
            balances.assert_not_called()
            with patch.dict(os.environ, NEXUS_OFFLINE=""):
                client.post(path, json=proof()).raise_for_status()
                self.assertEqual(client.post(path, json=proof()).status_code, 429)
            balances.assert_awaited_once()
            client.post("/api/logout", json={}).raise_for_status()
            self.assertEqual(client.post(path, json=proof()).status_code, 401)
