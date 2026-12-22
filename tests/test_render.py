import os
import secrets
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from server import main


class RenderTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.origin = "https://terminal.example"
        self.secret = secrets.token_urlsafe(24)
        env = {
            "RENDER": "true",
            "NEXUS_OFFLINE": "1",
            "NEXUS_LIVE": "off",
            "COOKIE_SECURE": "0",
            "DATABASE_URL": f"sqlite:///{root.name}/test.db",
        }
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(main, "password", self.secret))
        self.enterContext(patch.object(main, "sessions", {}))
        main.rates.clear()
        self.addCleanup(main.rates.clear)

    def test_render_requires_private_password(self):
        for bad in ("", " " * 20, "short", "x" * 257):
            with (
                patch.object(main, "password", bad),
                self.assertRaisesRegex(RuntimeError, "NEXUS_PASSWORD"),
            ):
                main.check_host()

    def test_render_rejects_exchange_configuration(self):
        for var in (
            "KRAKEN_KEY",
            "KRAKEN_SECRET",
            "COINBASE_KEY",
            "COINBASE_SECRET",
            "NEXUS_LIVE",
        ):
            with (
                patch.dict(os.environ, {var: "armed"}),
                self.assertRaisesRegex(RuntimeError, "NEXUS_LIVE"),
            ):
                main.check_host()

    def test_render_login_and_paper_only(self):
        headers = {"x-nexus": "1", "origin": self.origin}
        with TestClient(main.app, base_url=self.origin, headers=headers) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.head("/health").status_code, 200)
            self.assertEqual(client.get("/api/paper/state").status_code, 401)
            credentials = {"password": self.secret}
            for origin in ("http://terminal.example", "https://another.example"):
                denied = client.post(
                    "/api/login", json=credentials, headers={"origin": origin}
                )
                self.assertEqual(denied.status_code, 403)
            login = client.post("/api/login", json=credentials)
            self.assertEqual(login.status_code, 200)
            for flag in ("Secure", "HttpOnly", "SameSite=strict"):
                self.assertIn(flag, login.headers["set-cookie"])
            state = client.get("/api/paper/state").json()
            self.assertFalse(state["running"] or state["live"]["running"])
            for endpoint in [
                "live/prepare",
                "live/start",
                "desktop/kraken",
                "live/account",
            ]:
                self.assertEqual(
                    client.post("/api/" + endpoint, json={}).status_code, 403
                )
            self.assertEqual(client.post("/api/logout").status_code, 200)
            self.assertEqual(client.get("/api/paper/state").status_code, 401)
            with patch.object(main.engines["paper"], "healthy", False):
                self.assertEqual(client.get("/health").status_code, 503)
                self.assertEqual(client.head("/health").status_code, 503)
