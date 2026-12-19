import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app
from monitor import Detector, Ledger, notify


class Monitoring(unittest.TestCase):
    def test_debounce_dedup_and_recovery(self):
        db = Ledger(":memory:")
        self.addCleanup(db.db.close)
        for reason in ["fail", "", "fail"]:
            self.assertIsNone(db.record("api", reason))
        self.assertIn("Opened", db.record("api", "fail"))
        for reason in ["fail", "", "fail", "fail", ""]:
            self.assertIsNone(db.record("api", reason))
        self.assertIn("Resolved", db.record("api", ""))
        self.assertEqual(len(db.rows()), 1)
        self.assertTrue(db.rows()[0]["resolved"])

    def test_outlier(self):
        model = Detector()
        for i in range(60):
            self.assertFalse(model.check(10 + i % 10))
        self.assertTrue(model.check(450))
        self.assertFalse(model.check(None))

    @patch.dict(
        "os.environ",
        SMTP_HOST="example.test",
        SMTP_FROM="a@example.test",
        SMTP_TO="b@example.test",
    )
    @patch("monitor.smtplib.SMTP")
    def test_mail(self, smtp):
        notify("Opened #1")
        client = smtp.return_value.__enter__.return_value
        client.starttls.assert_called_once()
        client.send_message.assert_called_once()


class Permissions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(app, "DATA", Path(temp.name)))
        self.enterContext(
            patch.dict(
                "os.environ",
                DATABASE_URL="",
                TARGETS_JSON="{}",
                SMTP_HOST="",
                INITIAL_PASSWORD="",
                CONTAINER="",
            )
        )
        self.enterContext(patch.object(app, "CLOUD", ""))
        self.client = self.enterContext(TestClient(app.app))
        self.pw = secrets.token_urlsafe(18)
        assert self.client.post("/setup", json={"password": self.pw}).status_code == 200

    def login(self, name):
        response = self.client.post("/login", json={"name": name, "password": self.pw})
        self.assertEqual(response.status_code, 200)

    def test_viewer(self):
        self.assertEqual(self.client.get("/report.csv").status_code, 401)
        self.login("admin")
        self.assertEqual(
            self.client.post(
                "/accounts", json={"name": "viewer", "password": self.pw}
            ).status_code,
            200,
        )
        self.client.post("/logout")
        self.login("viewer")
        self.assertEqual(self.client.post("/settings", json={}).status_code, 403)
        self.assertEqual(self.client.post("/accounts", json={}).status_code, 403)
        self.assertEqual(self.client.post("/demo/stop").status_code, 403)
        self.assertEqual(self.client.post("/ack/1").status_code, 403)
        self.assertEqual(self.client.get("/report.csv").status_code, 200)
        self.client.post("/logout")
        self.assertIsNone(self.client.get("/me").json()["role"])

    def test_admin(self):
        self.login("admin")
        self.assertEqual(
            self.client.post(
                "/demo/stop", headers={"origin": "http://other.test"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.post("/demo/stop").status_code, 200)
        self.assertEqual(self.client.post("/demo/normal").status_code, 200)
        self.assertEqual(self.client.post("/demo/invalid").status_code, 400)

    def test_setup_and_policy(self):
        self.assertEqual(
            self.client.post("/setup", json={"password": self.pw}).status_code, 403
        )
        self.login("admin")
        self.assertEqual(
            self.client.post(
                "/settings", json={"name": "Checkout API", "limit": 0}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/settings", json={"name": "Checkout API", "limit": 250}
            ).status_code,
            200,
        )
        with self.client.websocket_connect("/live") as ws:
            self.assertEqual(
                ws.receive_json()["settings"]["Checkout API"]["threshold"], 250
            )

    def test_accounts(self):
        self.login("admin")
        for payload in [
            {"name": "colleague", "password": self.pw},
            {"name": "colleague", "action": "admin"},
            {"name": "colleague", "action": "disable"},
        ]:
            self.assertEqual(
                self.client.post("/accounts", json=payload).status_code, 200
            )
        self.assertEqual(
            self.client.post(
                "/login", json={"name": "colleague", "password": self.pw}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/accounts", json={"name": "admin", "action": "disable"}
            ).status_code,
            403,
        )

    def test_downloads(self):
        self.login("admin")
        self.assertTrue(self.client.get("/report.pdf").content.startswith(b"%PDF"))
        self.assertIn(
            "failure", self.client.get("/training.csv?name=Checkout%20API").text
        )
        self.assertIn(
            "points", self.client.get("/analytics?name=Checkout%20API").json()
        )


class Advanced(unittest.TestCase):
    def test_model(self):
        from forecast import Forecast, windows

        model = Forecast()
        self.assertEqual(model.stats["n"], 360)
        self.assertLess(
            model.predict([0.1] * 8),
            model.predict([0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1]),
        )
        data = [dict(run="x", ratio=0.2, risk=0.3) for _ in range(11)]
        data[-1]["ratio"] = 1
        self.assertEqual(list(windows(data))[0][1], 1)
        data[-1]["run"] = "b"
        self.assertFalse(list(windows(data)))

    def test_signals(self):
        from insights import explain

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Service.log"
            path.write_text("ERROR: too many connections")
            self.assertIn(
                "pool exhaustion", explain("HTTP 503", None, 220, 12, path)[0]
            )

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as t:
            db = Ledger(Path(t) / "test.db")
            db.record("api", "a")
            db.record("api", "a")
            db.db.close()
            db = Ledger(Path(t) / "test.db")
            self.assertEqual(len(db.rows()), 1)
            db.record("api", "")
            db.record("api", "")
            self.assertTrue(db.rows()[0]["resolved"])
            db.db.close()

    def test_custom_training(self):
        import csv

        from forecast import Forecast, synthetic

        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "training.csv"
            with file.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([f"x{i}" for i in range(8)] + ["failure"])
                for x, y in list(synthetic())[:500]:
                    writer.writerow([*x, y])
            model = Forecast(file)
            self.assertEqual(model.stats["train"], 390)
            self.assertEqual(model.stats["n"], 100)

    def test_paginated_pdf(self):
        from insights import pdf

        data = [
            dict(
                id=n,
                service="Checkout API",
                reason="High latency",
                opened=1,
                acknowledged=None,
                resolved=11,
            )
            for n in range(18)
        ]
        self.assertIn(b"/Count 3", pdf(data))
