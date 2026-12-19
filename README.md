# PulseOps 2.0

[Live dashboard](https://pulseops-monitor.onrender.com) · [Setup guide](GUIDE.md) · [Run a recovery test](#try-a-failure-and-watch-the-recovery)

PulseOps checks a service every three seconds and turns repeated failures into a single incident. The dashboard shows response time, availability, host metrics and the incident timeline as they change.

The hosted demo requires sign-in. Ask the project owner for viewer access. The free host can take a minute to wake up. The walkthrough below is available without an account.

## From outage to recovery

| 1. Checkout API stopped | 2. Normal service restored |
| --- | --- |
| Two failed checks opened ticket #1. The viewer could inspect the diagnosis while the controls stayed locked. | After the admin restored the service, two successful checks resolved the ticket. Availability still reflects earlier failures in the last 100 checks. |

This walkthrough describes a controlled outage on the hosted demo. The risk estimate uses synthetic training data.

**Python 3.12 · FastAPI · React · WebSockets · SQLite / PostgreSQL · scikit-learn**

## Run it

On Windows, extract the project, open **Start-Windows.bat** and keep the terminal open. The launcher creates a local Python environment and opens the dashboard. Choose a new admin password of at least 12 characters.

On Linux or macOS, run these commands from the project directory.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

Use the URL printed in the terminal. The default is http://127.0.0.1:8020. The React bundle is included. No cloud account is needed.

## Free Render demo

[Deploy to Render](https://dashboard.render.com/blueprint/new?repo=https://github.com/harshinimurkonda/PulseOps)

The Blueprint creates one Free Docker web service in Singapore. Check the plan before deploying. Sign in as `admin` with the generated `INITIAL_PASSWORD` from the service's Environment tab. Keep that value private. Share a Viewer account for demonstrations.

The demo measures the cloud host and built-in Checkout API. It sleeps after 15 minutes without incoming traffic. Local SQLite data, including incidents, policy changes and added accounts, disappears on sleep, restart or redeploy. The admin account is recreated from the same environment secret. For persistent data, configure a separate PostgreSQL database with `DATABASE_URL` before use. No database service is provisioned by this Blueprint. Automatic deploys are off.

## Try a failure and watch the recovery

1. In **Settings**, enable **Auto-restart on outage** for Checkout API and save the policy.
2. In **Overview**, select **Stop** once. Leave the controls untouched for about 15 seconds.
3. Open **Incidents** and expand **Diagnosis & timeline**. Compare the failed checks with the restart event under **Settings → Activity log**.
4. Select **Slow** to add 850 ms of delay. The service still responds, but it exceeds the default 700 ms limit. Select **Normal** to end the delay.
5. Download a PDF or CSV from **Incidents**.

Only the built-in service can be restarted. Additional websites receive read-only HTTP health checks. Monitor only endpoints you have permission to check.

## How it works

| Component | Responsibility |
| --- | --- |
| FastAPI and WebSockets | Authenticate users and stream dashboard updates |
| Monitoring loop | Check up to 12 additional endpoints concurrently every three seconds |
| Incident ledger | Open a ticket after two bad checks, prevent duplicates and resolve after two healthy checks |
| Diagnostic rules | Compare HTTP errors, connection timings and recent log patterns to suggest likely causes |
| Analytics | Show availability and response times over one hour, one day or seven days |
| Team access | Give viewers read-only access and reserve changes for administrators |

### Two different machine learning tasks

Isolation Forest flags unusual response times after learning a baseline. A random forest uses eight recent checks to estimate whether a failed or late response will occur in the next three checks. Forecasts are advisory. An abrupt failure may have no visible warning.

The bundled benchmark uses **synthetic data**. On 360 held-out windows the model detected 38 of 52 positive cases and produced five false alarms. The dashboard reports observed outcomes separately. See the [guide](GUIDE.md#machine-learning) for custom data and evaluation.

## Development

Run from an activated Python environment. The browser test needs port 8020 free.

```bash
python -m unittest discover -s tests -v
python forecast.py
python -m pip install playwright
python -m playwright install chromium
python tests/browser_demo.py
```

After changing the React source, run `npm ci` and `npm run build`. The [setup guide](GUIDE.md) covers SMTP, website management, Docker Compose, PostgreSQL and HTTPS hosting. The [third-party notices](THIRD_PARTY.txt) cover bundled frontend dependencies.

Keep local databases, credentials, logs and exports out of Git. This project is a single-process monitoring demonstration. Monitoring pauses when the process stops.
