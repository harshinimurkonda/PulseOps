"""Service probes and incident state machine. One writer per deployment."""

import asyncio
import os
import smtplib
import sqlite3
import ssl
import time
from email.message import EmailMessage

import httpx
from sklearn.ensemble import IsolationForest


class Demo:
    """Only the local demo listener is controlled by dashboard buttons."""

    def __init__(self):
        self.server = self.port = None
        self.slow = False

    async def respond(self, reader, writer):
        try:
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2)
            if self.slow:
                await asyncio.sleep(0.85)
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK"
            )
            await writer.drain()
        except (OSError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def change(self, mode):
        if mode == "stop" and self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None
        if mode != "stop" and not self.server:
            self.server = await asyncio.start_server(
                self.respond, "127.0.0.1", self.port or 0
            )
            self.port = self.server.sockets[0].getsockname()[1]
        self.slow = mode == "slow"

    @property
    def mode(self):
        return "stop" if not self.server else "slow" if self.slow else "normal"


async def probe(client, url):
    # HTTP Core reports new TCP establishment including DNS, excluding TLS.
    tcp = None

    async def trace(event, info):
        nonlocal tcp
        if event.endswith("connect_tcp.complete"):
            tcp = round((time.perf_counter() - start) * 1000, 1)

    start = time.perf_counter()
    try:
        async with asyncio.timeout(3):
            async with client.stream(
                "GET", url, extensions={"trace": trace}
            ) as response:
                ms = round((time.perf_counter() - start) * 1000, 1)
                return (
                    ms,
                    tcp,
                    "" if response.is_success else f"HTTP {response.status_code}",
                )
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError, OSError) as exc:
        return None, tcp, type(exc).__name__


class Detector:
    def __init__(self):
        self.samples = []
        self.model = None
        self.count = 0

    def check(self, ms, limit=700):
        if ms is None:
            return False
        if len(self.samples) >= 30 and (
            self.model is None or self.count % 20 == 0 and self.count != self.trained
        ):
            self.trained = self.count
            self.model = IsolationForest(n_estimators=48, random_state=7).fit(
                [[x] for x in self.samples]
            )
        unusual = (
            self.model is not None
            and ms > max(50, 2 * sorted(self.samples)[len(self.samples) // 2])
            and self.model.predict([[ms]])[0] == -1
        )
        if not unusual and ms < limit:
            self.samples = (self.samples + [ms])[-120:]
            self.count += 1
        return bool(unusual)


class Ledger:
    def __init__(self, path, dsn=""):
        self.pg = bool(dsn)
        if dsn:
            import psycopg
            from psycopg.rows import dict_row

            self.db = psycopg.connect(dsn, row_factory=dict_row, autocommit=True)
        else:
            self.db = sqlite3.connect(path, isolation_level=None)
            self.db.row_factory = sqlite3.Row
        key = "BIGSERIAL" if dsn else "INTEGER"
        self.query(f"""CREATE TABLE IF NOT EXISTS incidents (
            id {key} PRIMARY KEY, service TEXT, reason TEXT, opened BIGINT,
            acknowledged BIGINT, resolved BIGINT, hint TEXT, signals TEXT, actor TEXT, evidence TEXT)""")
        self.query(
            "CREATE UNIQUE INDEX IF NOT EXISTS active ON incidents(service) WHERE resolved IS NULL"
        )
        self.query(
            "CREATE TABLE IF NOT EXISTS accounts (name TEXT PRIMARY KEY, secret TEXT, permission TEXT, enabled INTEGER)"
        )
        self.query(
            "CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, threshold INTEGER, recover INTEGER)"
        )
        self.query(
            f"""CREATE TABLE IF NOT EXISTS readings (id {key} PRIMARY KEY, service TEXT, at_sec BIGINT, ms REAL, tcp REAL, ok INTEGER, reason TEXT, ratio REAL, risk REAL, run TEXT, cpu REAL, ram REAL, disk REAL)"""
        )
        self.query(
            "CREATE INDEX IF NOT EXISTS readings_time ON readings(service,at_sec)"
        )
        self.query(
            f"CREATE TABLE IF NOT EXISTS events (id {key} PRIMARY KEY, at_sec BIGINT, detail TEXT)"
        )
        self.streak = {}

    def log(self, detail):
        self.query(
            "INSERT INTO events(at_sec,detail) VALUES(?,?)", (int(time.time()), detail)
        )

    def list(self, sql, args=()):
        return [dict(x) for x in self.query(sql, args)]

    def history(self, name, since):
        return self.list(
            "SELECT * FROM readings WHERE service=? AND at_sec>=? ORDER BY id",
            (name, since),
        )

    def query(self, sql, values=()):
        return self.db.execute(sql.replace("?", "%s") if self.pg else sql, values)

    def rows(self, limit=""):
        return [
            dict(x)
            for x in self.query("SELECT * FROM incidents ORDER BY id DESC " + limit)
        ]

    def record(self, name, reason, hint="", signals="", evidence=""):
        bad, count = self.streak.get(name, (False, 0))
        count = count + 1 if bad == bool(reason) else 1
        self.streak[name] = bool(reason), count
        if count != 2:
            return
        now = int(time.time())
        if reason:
            row = self.query(
                "INSERT INTO incidents(service,reason,opened,hint,signals,evidence) VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING RETURNING id",
                (name, reason, now, hint, signals, evidence),
            ).fetchone()
            if row:
                return f"Opened #{row['id']} · {name} · {reason}"
        else:
            row = self.query(
                "UPDATE incidents SET resolved=? WHERE service=? AND resolved IS NULL RETURNING id",
                (now, name),
            ).fetchone()
            if row:
                return f"Resolved #{row['id']} · {name}"


def mail_enabled():
    return bool(os.getenv("SMTP_FROM") and os.getenv("SMTP_TO")
                and (os.getenv("RESEND_API_KEY") or os.getenv("SMTP_HOST")))


def notify(event):
    env = os.environ
    if env.get("RESEND_API_KEY"):
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + env["RESEND_API_KEY"]},
            json={"from": env["SMTP_FROM"], "to": [env["SMTP_TO"]],
                  "subject": "PulseOps | " + event, "text": event},
            timeout=10, follow_redirects=False,
        )
        response.raise_for_status()
        return
    message = EmailMessage()
    message["Subject"] = "PulseOps | " + event
    message["From"], message["To"] = env["SMTP_FROM"], env["SMTP_TO"]
    message.set_content(event)
    with smtplib.SMTP(
        env["SMTP_HOST"], int(env.get("SMTP_PORT", "587")), timeout=10
    ) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if env.get("SMTP_USER"):
            smtp.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
        smtp.send_message(message)
