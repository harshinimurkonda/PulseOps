"""Incident evidence, log correlations and PDF export."""

import re
import time
from datetime import datetime, timezone
from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def stamp(t):
    return (
        datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if t
        else "-"
    )


def explain(reason, mode, ms, tcp, logfile=None):
    signals = []
    if logfile and logfile.is_file() and time.time() - logfile.stat().st_mtime < 90:
        with logfile.open("rb") as f:
            f.seek(max(0, logfile.stat().st_size - 8192))
            tail = f.read().decode("utf8", "replace").lower()
        for pattern, msg in [
            ("out of memory|oomkill", "memory pressure"),
            ("too many connections|pool exhausted", "connection pool exhaustion"),
            ("connection refused", "refused upstream connection"),
            ("deadlock", "database lock contention"),
            ("timed? ?out", "timeout"),
        ]:
            if re.search(pattern, tail):
                signals.append(msg)
    if mode == "stop":
        hint = "Local listener stopped by demo control. Restart with Normal."
    elif mode == "slow":
        hint = "Demo control added 850 ms before response. Switch to Normal."
    elif signals:
        hint = (
            "Recent log suggests "
            + signals[0]
            + ". Verify event times in service logs."
        )
    elif reason.startswith("HTTP 5"):
        hint = "Server or upstream error. Inspect application and proxy logs."
    elif reason.startswith("HTTP 4"):
        hint = "Request rejected. Check route and access settings."
    elif reason.startswith("HTTP 3"):
        hint = "Redirect detected. Use the final health URL."
    elif "Timeout" in reason:
        hint = "Deadline exceeded. Check network and upstream load."
    elif tcp is not None and ms and tcp > ms * 0.6:
        hint = "Connection setup dominates. Check DNS and network path."
    elif reason in ("High latency", "Latency anomaly"):
        hint = "Delay after connection. Inspect TLS, application and database timing."
    else:
        hint = "Connection failed. Verify DNS, certificate and listener status."
    return hint, ", ".join(signals) or "No matching log signals"


def pdf(rows):
    stream = BytesIO()
    p = Canvas(stream, pagesize=A4)
    p.setTitle("PulseOps | Incident report")
    closed = [r for r in rows if r["resolved"]]
    avg = (
        round(sum(r["resolved"] - r["opened"] for r in closed) / len(closed), 1)
        if closed
        else "-"
    )

    def label(x, y, s, size=10, bold=False, color="#18263a"):
        p.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        p.setFillColor(color)
        p.drawString(x, y, str(s))

    for page in range(max(1, (len(rows) + 7) // 8)):
        label(36, 794, "PULSEOPS    /    OPERATIONS", 10, True, "#5347c3")
        label(36, 750, "Incident report", 26, True)
        label(354, 752, stamp(time.time()) + " UTC")
        label(
            36,
            712,
            f"{len(rows)} total     /     {len(closed)} resolved     /     {avg} s mean resolution time",
            12,
            True,
        )
        if not rows:
            label(36, 650, "No incidents recorded.")
        for i, r in enumerate(rows[page * 8 : page * 8 + 8]):
            y = 665 - 78 * i
            p.setStrokeColor("#d8dce9")
            p.line(36, y + 16, 557, y + 16)
            label(
                36, y, f"#{r['id']}    {r['service']}    /    {r['reason']}", 11, True
            )
            label(
                454,
                y,
                "Resolved"
                if r["resolved"]
                else "Acknowledged"
                if r["acknowledged"]
                else "Open",
                10,
                True,
                "#126e62",
            )
            label(
                36,
                y - 17,
                "Opened "
                + stamp(r["opened"])
                + "     Ack "
                + stamp(r["acknowledged"])
                + "     Closed "
                + stamp(r["resolved"]),
                9,
            )
            label(
                36,
                y - 34,
                "Assessment: " + (r.get("hint") or "No evidence captured")[:105],
                9,
            )
        label(
            36,
            32,
            "Times in UTC   /   Assessments are diagnostic clues, not confirmed causes.",
            9,
        )
        label(508, 32, "Page " + str(page + 1), 9)
        p.showPage()
    p.save()
    return stream.getvalue()
