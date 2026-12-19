import tempfile
import unittest
from pathlib import Path

import httpx

from engine import Engine
from forecast import windows
from monitor import Demo, Ledger


class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_local_services_and_recovery(self):
        with tempfile.TemporaryDirectory() as t:
            db = Ledger(":memory:")
            self.addCleanup(db.db.close)
            a, b = Demo(), Demo()
            for d in (a, b):
                await d.change("normal")
                self.addAsyncCleanup(d.change, "stop")
            targets = {
                name: f"http://127.0.0.1:{d.port}"
                for name, d in [("Checkout API", a), ("Billing", b)]
            }
            engine = Engine(db, targets, a, Path(t))
            engine.settings["Checkout API"]["recover"] = 1
            async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
                for _ in range(8):
                    await engine.poll(client)
                await a.change("stop")
                await engine.poll(client)
                await engine.poll(client)
                self.assertEqual(a.mode, "normal")
                self.assertEqual(len(db.rows()), 1)
                self.assertIn("listener stopped", db.rows()[0]["hint"])
                for _ in range(2):
                    await engine.poll(client)
                self.assertTrue(db.rows()[0]["resolved"])
                self.assertEqual(engine.state["services"][1]["status"], "Healthy")
                self.assertIsNotNone(engine.state["services"][1]["checks"][-1]["tcp"])
                self.assertTrue(list(windows(db.history("Billing", 0))))
