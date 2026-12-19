import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from monitor import notify


class Hosting(unittest.TestCase):
    @patch.dict(os.environ, RESEND_API_KEY="test", SMTP_FROM="a@example.test",
                SMTP_TO="b@example.test", SMTP_HOST="")
    @patch("monitor.httpx.post")
    def test_https_mail(self, post):
        notify("Opened #1")
        self.assertEqual(post.call_args.args[0], "https://api.resend.com/emails")
        self.assertEqual(post.call_args.kwargs["json"]["to"], ["b@example.test"])
        post.return_value.raise_for_status.assert_called_once()

    def test_restarting_preserves_viewer_and_ticket(self):
        secret = secrets.token_urlsafe(24)
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "DATA", Path(folder)), patch.dict(
            os.environ, INITIAL_PASSWORD=secrets.token_urlsafe(24), DEMO_PASSWORD=secret,
            DATABASE_URL="", TARGETS_JSON="{}", SMTP_HOST="", RESEND_API_KEY=""
        ), patch.object(app, "CLOUD", ""):
            with TestClient(app.app) as first:
                for _ in range(2):
                    first.portal.call(app.ledger.record, "test", "failure")
            os.environ["DEMO_PASSWORD"] = secrets.token_urlsafe(24)
            with TestClient(app.app) as client:
                result = client.post("/login", json={"name": "demo", "password": secret})
                self.assertEqual(result.json()["role"], "viewer")
                self.assertEqual(client.post("/demo/stop").status_code, 403)
                self.assertIn("failure", client.get("/report.csv").text)
