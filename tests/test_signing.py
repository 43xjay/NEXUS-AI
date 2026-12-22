"""Signing interoperability checks. Generated test keys exist only in memory."""

import base64
import hashlib
import hmac
import os
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from server.venues import Coinbase, Kraken


class SigningTests(unittest.IsolatedAsyncioTestCase):
    async def test_coinbase_signed_uri_and_lifetime(self):
        key = ec.generate_private_key(ec.SECP256R1())
        name = "organizations/fixture/apiKeys/test"
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode()
        nonces = set()

        def verify(req):
            self.assertEqual(
                str(req.url),
                "https://api.coinbase.com/api/v3/brokerage/accounts?limit=250",
            )
            authorization = req.headers["authorization"]
            self.assertTrue(authorization.startswith("Bearer "))
            token = authorization.removeprefix("Bearer ")
            data = jwt.decode(
                token,
                key.public_key(),
                algorithms=["ES256"],
                issuer="cdp",
                subject=name,
            )
            self.assertEqual(
                data["uri"], "GET api.coinbase.com/api/v3/brokerage/accounts"
            )
            self.assertEqual(data["exp"] - data["nbf"], 90)
            header = jwt.get_unverified_header(token)
            self.assertEqual(header["kid"], name)
            nonces.add(header["nonce"])
            return httpx.Response(200, json={"accounts": []})

        with patch.dict(os.environ, COINBASE_KEY=name, COINBASE_SECRET=pem):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(verify)
            ) as client:
                venue = Coinbase(client, "SOL")
                for _ in range(2):
                    await venue.private("accounts", params={"limit": 250})
        self.assertEqual(len(nonces), 2)

    async def test_kraken_authenticates_body_and_path(self):
        key = secrets.token_bytes(64)
        nonces = []

        def verify(req):
            self.assertEqual(str(req.url), "https://api.kraken.com/0/private/Balance")
            self.assertEqual(req.headers["API-Key"], "fixture")
            nonce = parse_qs(req.content)[b"nonce"][0]
            nonces.append(int(nonce))
            payload = req.url.raw_path + hashlib.sha256(nonce + req.content).digest()
            signature = hmac.new(key, payload, hashlib.sha512).digest()
            self.assertTrue(
                hmac.compare_digest(
                    base64.b64decode(req.headers["API-Sign"]), signature
                )
            )
            return httpx.Response(200, json={"error": [], "result": {}})

        with patch.dict(
            os.environ,
            KRAKEN_KEY="fixture",
            KRAKEN_SECRET=base64.b64encode(key).decode(),
        ):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(verify)
            ) as client:
                venue = Kraken(client, "SOL")
                for _ in range(2):
                    await venue.private("Balance")
        self.assertGreater(nonces[1], nonces[0])
