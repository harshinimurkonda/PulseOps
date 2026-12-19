# PulseOps 2.0

A Python and React monitoring console for a laptop or a single server. Track response times and connection failures, diagnose incidents, forecast short-term risk and test automatic restarts with a local service.

## Run locally

Windows users can follow **START-HERE.txt**. Extract the folder and run **Start-Windows.bat**. No Node.js, VS Code, Docker, SMTP or cloud account is required for the local demo. The launcher is unsigned. Inspect it in a text editor before running if needed.

To run manually with 64-bit Python 3.12 on Windows in Command Prompt:

    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python launch.py

On Linux or macOS:

    python3.12 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python launch.py

Open the printed address, normally http://127.0.0.1:8020. The launcher picks another port if needed. First local visit creates the admin account. Keep the server bound to loopback. Pick a unique password and save it privately. The app stores salted scrypt hashes. Sessions expire after eight hours or a restart. Use Team to register accounts, disable or enable them and change roles. Viewers can inspect services and download reports. They cannot operate the demo, change settings or manage accounts. Admins cannot disable themselves or the original admin.

This is a fresh database. Keep version 1 in its own directory. Leave old credentials and data out of version 2. If returning to version 1, stop it, remove the exposed version 1 data/login.txt file and restart it to generate new credentials. Do not upload either data directory.

## Demo and measurements

- Overview shows actual CPU, memory and disk use visible to the Python process. Click a card to switch the history chart. Container metrics can differ from host readings.
- Stop closes the local listener. Two consecutive bad checks open a ticket. Click Acknowledge to record the user and time. Normal restarts the listener. Two healthy checks resolve the ticket. An acknowledgement is optional.
- Enable Auto-restart on outage in Settings before testing Stop. PulseOps attempts one restart of the embedded listener after two failures. It cannot control remote websites, operating system services or arbitrary processes. If restarting fails, check the activity log and try Normal.
- Slow adds 850 ms before the response. The default threshold is 700 ms and can be changed independently for each site from 50 to 2,900 ms. A late HTTP 200 counts as available. Turn off Slow with Normal.
- Availability is the fraction of HTTP 2xx results. Overview uses the latest 100 checks since startup. Requests are concurrent with a three-second deadline, no redirects and a fresh connection. TCP + DNS measures elapsed time until TCP connects, including resolver and scheduling time. Response time includes TLS where applicable and runs to response headers. Neither is an ICMP ping.
- Analytics uses stored samples for 1 hour, 24 hours or 7 days. It groups samples into up to 96 buckets and refreshes every 15 seconds. The p95 implementation takes the value at floor(0.95 × (n−1)) in the sorted timings. Missing timings are excluded. The monitor trims readings older than seven days on startup and hourly. Tickets and audit events remain in the database. The dashboard shows the last 100 tickets. Reports include all tickets in UTC. Browser times are local.
- Diagnosis & timeline records the two failing observations, a likely explanation, and log signal categories. For a service named Shop, place an authorised application log in data/logs/Shop.log. The analysis reads the last 8 KiB if modified within 90 seconds of ticket creation. It recognises memory pressure, connection pool exhaustion, connection refusals, deadlocks and timeouts. Raw log text stays off the dashboard. These clues can be unrelated, so verify the original logs before acting.

## Monitor up to 12 additional websites

Use the Windows **Manage-Websites** editor, or put a JSON object in data/sites.json. Use unique service names with letters, numbers, spaces, underscores or hyphens. Start with a letter or number. Example placeholders:

    {"Shop":"https://shop.example/health","Billing":"https://billing.example/ready"}

Replace the examples with authorised endpoints. A check runs approximately every three seconds per site. Use a low-cost health endpoint with permission for this frequency. Do not include secrets in URLs. Restart to apply changes. Resolve incidents before removing a service. TARGETS_JSON in the environment takes precedence over the file. TCP measurements and HTTP results apply to remote sites. CPU, RAM and disk apply only to the machine running PulseOps.

## Machine learning

The Isolation Forest is a per-service anomaly detector. It learns from up to 120 accepted timings, begins scoring after 30 and refits every 20 accepted observations. A flagged reading must exceed both twice the baseline median and 50 ms. HTTP failures and the absolute latency threshold work during warm-up.

A separate random forest estimates whether any of the next three checks will fail or reach the threshold. Its eight inputs are successive latency-to-threshold ratios, capped at 10. HTTP failures use 3. Features include level, spread, trend and the count of late or failed checks. Predictions are advisory. This score can reflect an outage already in progress and does not establish the time or cause of a future crash.

**Synthetic holdout** uses 1,800 independent simulated sequences with drift, noise and occasional failures. The first 1,440 train the model, the remaining 360 evaluate it. Run python forecast.py to reproduce the local model summary. Synthetic scores are learning examples. The observed panel compares saved forecasts with subsequent checks at a 50% cutoff. It includes demo actions and multiple runs within the selected range. Eleven consecutive readings in one run are required for the first scored window. Accuracy can look high when failures are rare. Check recall, false positives and missed failures.

**Custom data** — Analytics exports labelled windows for the selected service across up to seven days. Collect representative data first. Save a chronological CSV as data/training.csv with headers x0 through x7 followed by failure. Use at least 100 rows, eight ratios per row in [0,10] and a final 0 or 1. Include both outcomes in the training and evaluation portions. The first 80% minus a 10-row gap train the model, and the final 20% evaluate it. The gap prevents adjacent overlapping sequences crossing that split. The model is shared across services. Run python forecast.py to validate, then restart. Remove the custom file to return to the synthetic example. For independent validation collect new data after training and evaluate outside the training period.

## Optional email

Copy .env.example to .env and set SMTP_HOST, SMTP_PORT (default 587), SMTP_FROM and SMTP_TO. For authenticated mail set SMTP_USER and SMTP_PASSWORD with a provider-issued app password. Use a STARTTLS-capable provider. Restart and click Settings → Send test email to check delivery. The server attempts one message per opening or resolution. Failed delivery appears in the activity log. Check your inbox for receipt. Do not put credentials in Git or send them in screenshots.

## PostgreSQL and deployment

Local SQLite stores data in data/pulse2.db. To use an existing PostgreSQL instance, set DATABASE_URL to a URI for a fresh database with table creation privileges. Keep a single app worker. Monitoring stops when the process stops. Periodically back up the database and configuration.

Docker Compose provisions PostgreSQL 16 and the app on localhost port 8020. Stop any local launcher first. In .env set DB_PASSWORD to a long random alphanumeric value and INITIAL_PASSWORD to a different strong admin password of at least 12 characters. Leave PUBLIC_HOST unset locally. Run:

    docker compose up --build -d
    docker compose logs dashboard

Sign in as admin with INITIAL_PASSWORD. This value only creates the account on the first start. Docker volumes persist between runs. Stop with docker compose down. Use TARGETS_JSON for container checks. Loopback inside a container refers to the container itself.

For a cloud VM, use a domain you control, DNS pointing to the VM, Docker Compose and inbound HTTP/HTTPS on ports 80 and 443. Set PUBLIC_HOST in .env to the exact hostname without a scheme or path. Run:

    docker compose -f compose.yaml -f cloud.yaml up --build -d
    docker compose -f compose.yaml -f cloud.yaml logs proxy dashboard

Caddy terminates HTTPS and forwards WebSockets. Visit the HTTPS hostname, confirm the Live badge and test a demo outage. Keep database and app ports private. Use a controlled test environment and review access, backups and monitoring before handling sensitive production workloads. The included configuration has no high-availability failover or external uptime watchdog.

## Development and verification

- app.py handles FastAPI, accounts, role checks, reports, analytics and WebSocket snapshots.
- engine.py coordinates checks, history, alert delivery and local recovery. monitor.py contains the listener, probes, anomaly detector and SQL ledger. forecast.py and insights.py contain the forecast, diagnostic rules and PDF generator.
- web/main.jsx is React source. static/style.css is the theme. The bundle is prebuilt. With Node.js 22 installed, run npm ci and npm run build after changing React.
- Run the following in the Python environment with port 8020 free:

    python -m unittest discover -s tests -v
    python -m pip install playwright
    python -m playwright install chromium
    python tests/browser_demo.py

The browser test uses temporary data and disables email. Set TEST_DATABASE_URL only to a fresh disposable PostgreSQL database for a PostgreSQL run. GitHub Actions configuration in .github/workflows runs tests on Linux and Windows after upload.

If you see a blank page, verify the printed URL and keep the terminal open. If startup fails after customising settings, check .env, sites.json and training.csv. If the monitor stops, inspect the terminal and database connection, then restart. If you forget your local password, preserve data/pulse2.db as a private backup before switching to a fresh data directory. A new database starts with empty history.

## Hosting on Render Free

Keep a single worker. Before a redeploy, export tickets as CSV and PDF. Changing databases starts an empty history and does not transfer existing SQLite records or passwords. Export files are reports, not a database backup.

1. Create a dedicated PostgreSQL database. Set Render's `DATABASE_URL` to its direct TLS connection URI. Keep credentials out of Git and screenshots. Keep `INITIAL_PASSWORD` for first admin creation.
2. Set `DEMO_PASSWORD` to a unique 12–128 character secret different from the admin password. On startup a missing lowercase `demo` account is created as a viewer. Existing accounts retain their roles, passwords and disabled status. With temporary SQLite, this restores only that viewer and the admin after a reset. Use PostgreSQL to keep account changes and tickets.
3. For email on Render Free use the Resend HTTPS API. Set `RESEND_API_KEY`, `SMTP_FROM` (an approved sender) and `SMTP_TO` (one authorized recipient). The HTTPS option takes precedence over SMTP. The provider receives the incident subject and text. Leave email unset to opt out.
4. Save and deploy. Verify **Team**. Use **Settings → Send test email** only with the recipient's permission. Check delivery in the inbox. Test a viewer session in a separate browser and confirm controls are disabled. Verify that a test ticket remains after restart before relying on persistence.

The free host sleeps when idle, so checks pause. Monitor database compute and storage allowances separately. A running monitor reads and writes regularly. Keep the database in the same region when possible.
