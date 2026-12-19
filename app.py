import asyncio
import csv
import hashlib
import io
import json
import os
import re
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from engine import Engine
from forecast import scores, windows
from insights import pdf
from monitor import Demo, Ledger, mail_enabled

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", interpolate=False)
DATA = Path(os.getenv("DATA_DIR", ROOT / "data"))
sessions = {}
attempts = {}
demo = Demo()
CLOUD = os.getenv("PUBLIC_HOST") or os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
COOKIE = "pulse2"


def encode(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32
        ).hex()
    )


def account(name):
    row = ledger.query("SELECT * FROM accounts WHERE name=?", (name,)).fetchone()
    return dict(row) if row else None


async def create(name, password, permission):
    if (
        not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{2,24}", name)
        or not 12 <= len(password) <= 128
        or permission not in ("admin", "viewer")
    ):
        raise HTTPException(
            400,
            "Use a 3–25 character username starting with a letter and a 12–128 character password.",
        )
    secret = await asyncio.to_thread(encode, password)
    if not ledger.query(
        "INSERT INTO accounts VALUES(?,?,?,1) ON CONFLICT DO NOTHING",
        (name, secret, permission),
    ).rowcount:
        raise HTTPException(409, "Username already in use.")
    ledger.log("Registered " + permission + " account " + name)


@asynccontextmanager
async def lifespan(app):
    global ledger, worker, engine
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "logs").mkdir(exist_ok=True)
    ledger = Ledger(DATA / "pulse2.db", os.getenv("DATABASE_URL"))
    sessions.clear()
    attempts.clear()
    if not account("admin") and os.getenv("INITIAL_PASSWORD"):
        await create("admin", os.environ["INITIAL_PASSWORD"], "admin")
    if not account("admin") and (CLOUD or os.getenv("CONTAINER")):
        raise RuntimeError("Set INITIAL_PASSWORD before deployment")
    # Never overwrite or re-enable an existing account.
    if os.getenv("DEMO_PASSWORD") and not account("demo"):
        await create("demo", os.environ["DEMO_PASSWORD"], "viewer")
    await demo.change("normal")
    targets = {"Checkout API": f"http://127.0.0.1:{demo.port}/health"}
    path = DATA / "sites.json"
    if not path.exists():
        path.write_text("{}")
    extra = json.loads(
        os.getenv("TARGETS_JSON") or path.read_text(encoding="utf-8-sig")
    )
    if not isinstance(extra, dict) or len(extra) > 12:
        raise ValueError("Use up to 12 additional endpoints")
    for name, url in extra.items():
        u = urlsplit(url)
        if u.port == 0:
            raise ValueError("Invalid port")
        if (
            name in targets
            or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9 _-]{0,31}", name)
            or u.scheme not in ("https", "http")
            or not u.hostname
            or u.username is not None
            or u.fragment
        ):
            raise ValueError("Check service name and URL in sites.json")
        targets[name] = url
    engine = Engine(ledger, targets, demo, DATA)
    worker = asyncio.create_task(engine.run())
    try:
        yield
    finally:
        worker.cancel()
        await asyncio.gather(worker, *engine.pending, return_exceptions=True)
        await demo.change("stop")
        ledger.db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[CLOUD] if CLOUD else ["127.0.0.1", "localhost", "testserver"],
)
app.mount("/static", StaticFiles(directory=ROOT / "static"))


@app.get("/")
def index():
    return FileResponse(ROOT / "static/index.html")


def same_origin(req):
    origin = req.headers.get("origin")
    return not origin or origin == (
        "https://" if CLOUD else "http://"
    ) + req.headers.get("host", "")


def user(req):
    name, expires = sessions.get(req.cookies.get(COOKIE), (None, 0))
    return name if time.time() < expires else None


def role(req):
    a = account(user(req))
    return a["permission"] if a and a["enabled"] else None


def require(req, admin=False):
    if not same_origin(req):
        raise HTTPException(403)
    if not role(req):
        raise HTTPException(401)
    if admin and role(req) != "admin":
        raise HTTPException(403)


@app.post("/setup")
async def setup(request: Request, payload: dict):
    if not same_origin(request) or CLOUD or account("admin"):
        raise HTTPException(403)
    await create("admin", str(payload.get("password") or ""), "admin")
    return {}


@app.post("/login")
async def login(request: Request, response: Response, payload: dict):
    if not same_origin(request):
        raise HTTPException(403)
    now = time.time()
    ip = request.client.host
    misses = attempts[ip] = [t for t in attempts.get(ip, []) if now - t < 60]
    if len(misses) >= 10:
        raise HTTPException(429, "Try again in one minute.")
    misses.append(now)
    a = account(str(payload.get("name")))
    pw = str(payload.get("password") or "")
    if (
        not a
        or not a["enabled"]
        or len(pw) > 128
        or not secrets.compare_digest(
            a["secret"], await asyncio.to_thread(encode, pw, a["secret"].split(":")[0])
        )
    ):
        raise HTTPException(401, "Check your username and password.")
    if now in misses:
        misses.remove(now)
    for key in list(sessions):
        if sessions[key][1] <= now:
            sessions.pop(key)
    sid = secrets.token_urlsafe(32)
    sessions[sid] = a["name"], now + 28800
    response.set_cookie(
        COOKIE, sid, httponly=True, samesite="strict", secure=bool(CLOUD), max_age=28800
    )
    return {"role": a["permission"], "name": a["name"]}


@app.post("/logout")
async def logout(request: Request, response: Response):
    require(request)
    sessions.pop(request.cookies.get(COOKIE), None)
    response.delete_cookie(COOKIE)
    return {}


@app.get("/me")
async def me(request: Request):
    return {"role": role(request), "name": user(request), "setup": not account("admin")}


@app.post("/accounts")
async def accounts(request: Request, payload: dict):
    require(request, True)
    name = str(payload.get("name"))
    action = payload.get("action", "create")
    if action == "create":
        await create(
            name,
            str(payload.get("password") or ""),
            payload.get("permission", "viewer"),
        )
    else:
        if not account(name) or name == "admin" or name == user(request):
            raise HTTPException(403)
        if action in ("enable", "disable"):
            ledger.query(
                "UPDATE accounts SET enabled=? WHERE name=?",
                (int(action == "enable"), name),
            )
        elif action in ("viewer", "admin"):
            ledger.query(
                "UPDATE accounts SET permission=? WHERE name=?", (action, name)
            )
        else:
            raise HTTPException(400)
        for token, (n, _) in list(sessions.items()):
            if n == name:
                sessions.pop(token)
        ledger.log(user(request) + " changed " + name + " / " + action)
    return {}


@app.post("/settings")
async def settings(request: Request, payload: dict):
    require(request, True)
    name = payload.get("name")
    limit = payload.get("limit")
    if (
        not isinstance(name, str)
        or name not in engine.settings
        or type(limit) != int
        or not 50 <= limit <= 2900
    ):
        raise HTTPException(400, "Enter a threshold from 50 to 2900 ms.")
    recover = int(name == "Checkout API" and payload.get("recover") is True)
    async with engine.lock:
        ledger.query(
            "UPDATE settings SET threshold=?,recover=? WHERE name=?",
            (limit, recover, name),
        )
        if limit != engine.settings[name]["threshold"]:
            engine.reset(name)
        if not recover and name == "Checkout API":
            engine.restarted = False
        engine.settings[name].update(threshold=limit, recover=recover)
        ledger.log(
            f"{user(request)} set {name} to {limit} ms / recovery {bool(recover)}"
        )
    return {}


@app.post("/demo/{mode}")
async def change(request: Request, mode: str):
    require(request, True)
    if mode not in ("stop", "normal", "slow"):
        raise HTTPException(400)
    async with engine.lock:
        await demo.change(mode)
        engine.restarted = False
        ledger.log(user(request) + " selected " + mode)
    return {"mode": demo.mode}


@app.post("/ack/{ticket}")
async def acknowledge(request: Request, ticket: int):
    require(request, True)
    if ledger.query(
        "UPDATE incidents SET acknowledged=?,actor=? WHERE id=? AND resolved IS NULL AND acknowledged IS NULL",
        (int(time.time()), user(request), ticket),
    ).rowcount:
        ledger.log(f"{user(request)} acknowledged #{ticket}")
    return {}


@app.post("/mail-test")
async def test_mail(request: Request):
    require(request, True)
    if not mail_enabled():
        raise HTTPException(400, "Configure a mail provider, sender and recipient first.")
    await engine.email("Test message from PulseOps")
    return {"result": engine.state["mail"]}


@app.get("/analytics")
async def analytics(request: Request, name: str, hours: int = 1):
    require(request)
    if name not in engine.targets or hours not in (1, 24, 168):
        raise HTTPException(400)
    rows = ledger.history(name, int(time.time()) - hours * 3600)
    pairs = list(windows(rows))

    def stats(values):
        v = sorted(x for x in values if x is not None)
        return round(v[int(0.95 * (len(v) - 1))], 1) if v else None

    step = max(1, (len(rows) + 95) // 96)
    buckets = []
    for i in range(0, len(rows), step):
        block = rows[i : i + step]
        buckets.append(
            dict(
                time=block[0]["at_sec"],
                ms=stats(x["ms"] for x in block),
                tcp=stats(x["tcp"] for x in block),
                availability=round(sum(x["ok"] for x in block) * 100 / len(block), 2),
            )
        )
    return dict(
        points=buckets,
        total=len(rows),
        p95=stats(r["ms"] for r in rows),
        availability=round(sum(r["ok"] for r in rows) * 100 / max(1, len(rows)), 2),
        live=scores([y for _, y, _ in pairs], [int(r >= 0.5) for _, _, r in pairs])
        if pairs
        else None,
    )


@app.get("/training.csv")
async def training(request: Request, name: str):
    require(request)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([f"x{i}" for i in range(8)] + ["failure"])
    for x, y, _ in windows(ledger.history(name, 0)):
        w.writerow([*x, y])
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=windows.csv"},
    )


@app.get("/report.pdf")
async def export(request: Request):
    require(request)
    return Response(
        await asyncio.to_thread(pdf, ledger.rows()),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=pulseops.pdf"},
    )


@app.get("/report.csv")
async def report(request: Request):
    require(request)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "id",
            "service",
            "reason",
            "opened UTC",
            "acknowledged UTC",
            "resolved UTC",
            "duration seconds",
        ]
    )
    for r in ledger.rows():
        dates = [
            time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(r[k])) if r[k] else ""
            for k in ("opened", "acknowledged", "resolved")
        ]
        writer.writerow(
            [
                r["id"],
                r["service"],
                r["reason"],
                *dates,
                r["resolved"] - r["opened"] if r["resolved"] else "",
            ]
        )
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="pulseops.csv"'},
    )


@app.websocket("/live")
async def live(ws: WebSocket):
    if not same_origin(ws) or not role(ws):
        await ws.close()
        return
    await ws.accept()
    try:
        while role(ws):
            await ws.send_json(
                dict(
                    **engine.state,
                    mode=demo.mode,
                    settings=engine.settings,
                    accounts=ledger.list(
                        "SELECT name,permission,enabled FROM accounts ORDER BY name"
                    )
                    if role(ws) == "admin"
                    else [],
                    events=ledger.list(
                        "SELECT * FROM events ORDER BY id DESC LIMIT 30"
                    ),
                    tickets=ledger.rows("LIMIT 100"),
                    active=ledger.query(
                        "SELECT COUNT(*) AS n FROM incidents WHERE resolved IS NULL"
                    ).fetchone()["n"],
                    stopped=worker.done(),
                )
            )
            await asyncio.sleep(1)
        await ws.close(code=4001)
    except (WebSocketDisconnect, OSError):
        pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8020)
