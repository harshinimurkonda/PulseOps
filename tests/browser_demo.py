import os
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATA_DIR=tmp.name,
    SMTP_HOST="",
    PUBLIC_HOST="",
    CONTAINER="",
    INITIAL_PASSWORD="",
    TARGETS_JSON="",
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", ""),
)
p = subprocess.Popen([sys.executable, "app.py"])
try:
    for attempt in range(150):
        try:
            with socket.create_connection(("127.0.0.1", 8020), timeout=0.3):
                break
        except OSError:
            if p.poll() is not None:
                raise RuntimeError("Dashboard failed to start")
            time.sleep(0.2)
    with sync_playwright() as pl:
        b = pl.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        a = b.new_page(viewport={"width": 1366, "height": 940})
        a.on("pageerror", lambda err: print("ERROR", err))
        a.set_default_timeout(14000)
        a.goto("http://127.0.0.1:8020")

        def click(s):
            a.get_by_text(s, exact=True).first.click()

        def see(s):
            a.get_by_text(s, exact=True).first.wait_for()

        import secrets

        pw = secrets.token_urlsafe(20)
        a.fill("[name=password]", pw)
        a.fill("[name=confirm]", pw)
        click("Open dashboard")
        see("Live")
        see("Healthy")
        for mode, result in [
            ("Stop", "Acknowledge"),
            ("Normal", "Resolved"),
            ("Slow", "Acknowledge"),
        ]:
            click(mode)
            start = time.monotonic()
            see(result)
            print(mode, time.monotonic() - start, flush=True)
            if mode == "Stop":
                click(result)
                see("Acknowledged")
        a.evaluate("window.scrollTo(0,0)")
        click("Normal")
        see("Healthy")
        a.wait_for_timeout(4500)
        click("View all")
        with a.expect_download() as dl:
            click("Export all CSV")
        report = dl.value.path().read_text()
        assert "High latency" in report and "ConnectError" in report
        print(report)
        with a.expect_download() as dl:
            click("PDF report")
        assert dl.value.path().read_bytes().startswith(b"%PDF")
        click("Analytics")
        see("Synthetic holdout")
        see("Observed forecasts")
        a.click('[title="Toggle theme"]')
        click("Settings")
        a.check("[name=recover]")
        click("Save policy")
        see("Changes saved")
        click("Overview")
        see("Healthy")

        click("Stop")
        see("Down")
        see("Healthy")
        a.wait_for_timeout(4500)
        assert a.locator(".ticket .Resolved").count() == 3
        print("Recovery passed")
        click("Team")
        a.fill("[name=name]", "viewer")
        a.fill("[name=password]", pw)
        click("Create account")
        see("disable")
        a.click('[title="Sign out"]')
        a.fill("[name=name]", "viewer")
        a.fill("[name=password]", pw)
        click("Open dashboard")
        see("Live")
        assert a.get_by_text("Stop", exact=True).first.is_disabled()
        a.set_viewport_size({"width": 375, "height": 820})
        assert a.evaluate("document.body.scrollWidth") <= 375
        print("Viewer and mobile checks passed")
        b.close()
finally:
    p.terminate()
    p.wait()
    tmp.cleanup()
