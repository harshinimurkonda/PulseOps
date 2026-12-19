import asyncio
import os
import secrets
import time

import httpx
import psutil

from forecast import Forecast
from insights import explain
from monitor import Detector, notify, probe


class Engine:
    def __init__(self, db, targets, demo, data):
        self.db, self.targets, self.demo, self.data = db, targets, demo, data
        self.settings = {}
        self.model = Forecast(data / "training.csv")
        self.run_id = {}
        self.state = {
            "history": [],
            "services": [],
            "model": self.model.stats,
            "mail": "Configured" if os.getenv("SMTP_HOST") else "Off",
        }
        self.pending = set()
        self.restarted = False
        self.lock = asyncio.Lock()
        self.seq = {}
        self.detectors = {}
        for name in targets:
            db.query(
                "INSERT INTO settings VALUES(?,700,0) ON CONFLICT DO NOTHING", (name,)
            )
            self.settings[name] = dict(
                db.query("SELECT * FROM settings WHERE name=?", (name,)).fetchone()
            )
            self.reset(name)

    def reset(self, name):
        self.run_id[name] = secrets.token_hex(8)
        self.seq[name] = []
        self.detectors[name] = Detector()
        self.db.streak.pop(name, None)

    async def email(self, event):
        try:
            await asyncio.to_thread(notify, event)
            self.state["mail"] = "Sent"
        except Exception as exc:
            self.state["mail"] = "Failed"
            self.db.log("Email failed: " + type(exc).__name__)

    async def poll(self, client):
        results = await asyncio.gather(
            *(probe(client, url) for url in self.targets.values())
        )
        now = int(time.time())
        host = dict(
            time=now,
            cpu=psutil.cpu_percent(),
            ram=psutil.virtual_memory().percent,
            disk=psutil.disk_usage(str(self.data)).percent,
        )
        hist = self.state["history"]
        hist.append(host)
        del hist[:-100]
        cards = []
        for name, (ms, tcp, error) in zip(self.targets, results):
            conf = self.settings[name]
            threshold = conf["threshold"]
            mode = self.demo.mode if name == "Checkout API" else None
            model = self.detectors[name]
            unusual = (
                False if error else await asyncio.to_thread(model.check, ms, threshold)
            )
            reason = error or (
                "High latency"
                if ms >= threshold
                else "Latency anomaly"
                if unusual
                else ""
            )
            ratio = 3.0 if error else min(10, ms / threshold)
            seq = self.seq[name]
            seq.append(ratio)
            del seq[:-8]
            risk = self.model.predict(seq)
            db = self.db
            db.query(
                "INSERT INTO readings(service,at_sec,ms,tcp,ok,reason,ratio,risk,run,cpu,ram,disk) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    name,
                    now,
                    ms,
                    tcp,
                    int(not error),
                    reason,
                    ratio,
                    risk,
                    self.run_id[name],
                    host["cpu"],
                    host["ram"],
                    host["disk"],
                ),
            )
            checks = next(
                (s["checks"] for s in self.state["services"] if s["name"] == name), []
            )
            checks.append(
                dict(
                    time=now,
                    ms=ms,
                    tcp=tcp,
                    ok=not error,
                    reason=reason,
                    unusual=unusual,
                )
            )
            checks = checks[-100:]
            cards.append(
                dict(
                    name=name,
                    checks=checks,
                    status="Down" if error else "Slow" if reason else "Healthy",
                    reason=reason,
                    risk=risk,
                    ready=model.model is not None,
                    samples=len(model.samples),
                )
            )
            hint = signals = evidence = ""
            if reason and db.streak.get(name) == (True, 1):
                try:
                    hint, signals = explain(
                        reason, mode, ms, tcp, self.data / "logs" / (name + ".log")
                    )
                except OSError:
                    hint, signals = explain(reason, mode, ms, tcp)
                evidence = " · ".join(
                    [
                        f"{c['reason']} ({c['ms'] if c['ms'] is not None else 'no response'} ms)"
                        for c in checks[-2:]
                    ]
                )
            event = db.record(name, reason, hint, signals, evidence)
            if event:
                db.log(event)
                if os.getenv("SMTP_HOST"):
                    task = asyncio.create_task(self.email(event))
                    self.pending.add(task)
                    task.add_done_callback(self.pending.discard)
            if mode == "normal":
                self.restarted = False
            if (
                conf["recover"]
                and mode == "stop"
                and error
                and db.streak[name][1] >= 2
                and not self.restarted
            ):
                self.restarted = True
                try:
                    await self.demo.change("normal")
                    db.log("Auto-recovery restarted the local Checkout API")
                except OSError:
                    db.log("Auto-recovery failed. Check the local port.")
        self.state["services"] = cards
        if len(hist) == 1 or now // 3600 != hist[-2]["time"] // 3600:
            db.query("DELETE FROM readings WHERE at_sec<?", (now - 7 * 86400,))

    async def run(self):
        async with httpx.AsyncClient(
            timeout=3, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)
        ) as client:
            while True:
                start = time.monotonic()
                async with self.lock:
                    await self.poll(client)
                await asyncio.sleep(max(0.1, 3 - (time.monotonic() - start)))
