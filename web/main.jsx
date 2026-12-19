import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  LayoutDashboard,
  Ticket,
  ChartNoAxesCombined,
  Settings,
  Users,
  Sun,
  Moon,
  LogOut,
  Cpu,
  MemoryStick,
  HardDrive,
  ArrowUpRight,
  ShieldCheck,
  Server,
  Download,
  Radio,
  FlaskConical,
  Clock3,
  CheckCircle2,
} from "lucide-react";
const last = (a) => a[a.length - 1],
  clock = (t) => new Date(t * 1000).toLocaleTimeString("en-GB"),
  date = (t) => (t ? new Date(t * 1000).toLocaleString() : "—"),
  pct = (n) => (n == null ? "—" : Math.round(n * 1000) / 10 + "%"),
  ms = (n) => (n == null ? "—" : n + " ms");
const logo = (
  <div className="brand">
    <i>
      <Activity />
    </i>
    PulseOps <small>2.0</small>
  </div>
);
const metrics = [
  ["cpu", "CPU usage", Cpu, "#0caa91"],
  ["ram", "Memory", MemoryStick, "#8373ef"],
  ["disk", "Disk usage", HardDrive, "#438cde"],
];
async function api(url, body) {
  const res = await fetch(
    url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const x = await res.json();
  if (!res.ok)
    throw Error(
      typeof x.detail === "string" ? x.detail : "Request failed. Try again.",
    );
  return x;
}
function Login({ me, set }) {
  const [error, E] = useState(""),
    [busy, B] = useState(false);
  async function submit(e) {
    e.preventDefault();
    B(true);
    E("");
    const v = Object.fromEntries(new FormData(e.target));
    try {
      if (me.setup) {
        if (v.password !== v.confirm) throw Error("Passwords do not match.");
        await api("/setup", { password: v.password });
        v.name = "admin";
      }
      set(await api("/login", v));
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <main className="login">
      <form onSubmit={submit}>
        {logo}
        <h1>{me.setup ? "Create your admin password" : "Welcome back"}</h1>
        <p>
          {me.setup
            ? "This is your first visit. Choose a new password for the admin account and keep it private."
            : "Sign in to your operations dashboard."}
        </p>
        <label>
          Username
          <input
            name="name"
            autoComplete="username"
            defaultValue={me.setup ? "admin" : ""}
            readOnly={me.setup}
            required
          />
        </label>
        <label>
          Password
          <input
            name="password"
            type="password"
            minLength={12}
            maxLength={128}
            autoComplete={me.setup ? "new-password" : "current-password"}
            placeholder="At least 12 characters"
            required
          />
        </label>
        {me.setup && (
          <label>
            Confirm password
            <input
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
            />
          </label>
        )}
        {error && <p className="warning">{error}</p>}
        <button className="primary" disabled={busy}>
          Open dashboard <ArrowUpRight />
        </button>
      </form>
    </main>
  );
}
function Plot({ values, color = "#0caa91", mini = false, id, scale = 100 }) {
  const w = mini ? 120 : 800,
    h = mini ? 38 : 174;
  const pts = values.map((v, i) => [
    4 + (i * (w - 8)) / Math.max(values.length - 1, 1),
    h - 4 - ((h - 8) * (v || 0)) / scale,
  ]);
  if (!pts.length) return null;
  return (
    <svg
      aria-label={id + " chart"}
      className={mini ? "mini" : "chart"}
      viewBox={"0 0 " + w + " " + h}
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor={color} stopOpacity=".26" />
          <stop offset="100%" stopColor={color} stopOpacity=".01" />
        </linearGradient>
      </defs>
      {!mini &&
        [0, 0.25, 0.5, 0.75, 1].map((i) => (
          <path
            key={i}
            d={"M4 " + (4 + i * (h - 8)) + " H800"}
            stroke="var(--line)"
            strokeDasharray="4 4"
          />
        ))}
      <polygon
        points={"4," + h + " " + pts.join(" ") + " " + last(pts)[0] + "," + h}
        fill={"url(#" + id + ")"}
      />
      <polyline
        points={pts.join(" ")}
        stroke={color}
        strokeWidth="2.5"
        fill="none"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
      <circle cx={last(pts)[0]} cy={last(pts)[1]} r="3.5" fill={color} />
    </svg>
  );
}
function Graph({ data, k, color, scale = 100, unit = "%" }) {
  return (
    <>
      <div className="graph">
        <small>
          {[1, 0.75, 0.5, 0.25, 0].map((i) => (
            <span key={i}>
              {Math.round(scale * i)}
              {unit}
            </span>
          ))}
        </small>
        <Plot
          id="large"
          values={data.map((r) => r[k])}
          color={color}
          scale={scale}
        />
      </div>
      <div className="row axis">
        <small>{date(data[0]?.time)}</small>
        <small>{clock(last(data)?.time)}</small>
      </div>
    </>
  );
}
function Overview({ d, admin, act, go }) {
  const [m, M] = useState(0),
    h = d.history,
    cur = metrics[m];
  return (
    <>
      <div className="cards">
        {metrics.map(([k, name, Icon, c], i) => (
          <button
            key={k}
            onClick={() => M(i)}
            className={"card " + (m === i ? "chosen" : "")}
            style={{ "--accent": c }}
          >
            <span>
              <Icon />
              {name}
            </span>
            <div>
              <b>
                {last(h)[k]}
                <small>%</small>
              </b>
              <Plot values={h.map((r) => r[k])} color={c} mini id={k} />
            </div>
          </button>
        ))}
        <button className="card" onClick={() => go(1)}>
          <span>
            <Ticket />
            Active incidents
          </span>
          <div>
            <b>{d.active}</b>
            <ArrowUpRight />
          </div>
        </button>
      </div>
      <div className="split">
        <section>
          <div className="row">
            <h2>{cur[1]} history</h2>
            <small>{h.length} samples</small>
          </div>
          <Graph data={h} k={cur[0]} color={cur[3]} />
        </section>
        <section>
          <h2>
            <FlaskConical />
            Demo controls
          </h2>
          <p>Change the local Checkout API to test detection and recovery.</p>
          <div className="modes">
            {["normal", "slow", "stop"].map((mode, i) => (
              <button
                key={mode}
                disabled={!admin}
                onClick={() => act("/demo/" + mode)}
                className={d.mode === mode ? "on" : ""}
              >
                {["Normal", "Slow", "Stop"][i]}
              </button>
            ))}
          </div>
          <p>
            {!admin
              ? "Demo controls require admin access."
              : d.settings["Checkout API"].recover
                ? "Auto-recovery will restart the stopped service after two failures."
                : "Two bad checks open a ticket. Two good checks resolve it."}
          </p>
          <small>
            Auto-recovery · {d.settings["Checkout API"].recover ? "On" : "Off"}
          </small>
        </section>
      </div>
      <section>
        <div className="row">
          <h2>
            <Server />
            Service health
          </h2>
          <button onClick={() => go(2)}>
            Analytics <ArrowUpRight />
          </button>
        </div>
        {d.services.map((s) => {
          const c = last(s.checks),
            available = s.checks.filter((c) => c.ok).length / s.checks.length;
          return (
            <div className="service" key={s.name}>
              <div>
                <strong>{s.name}</strong>
                <small>
                  {s.reason || "HTTP 2xx"} · {ms(c.ms)}
                </small>
              </div>
              <span className={"pill " + s.status}>{s.status}</span>
              <div>
                <strong>{pct(available)} available</strong>
                <div className="ticks">
                  {s.checks.map((c, i) => (
                    <i
                      key={i}
                      className={
                        c.ok ? (c.reason ? "Slow" : "Healthy") : "Down"
                      }
                      title={clock(c.time) + " · " + (c.reason || ms(c.ms))}
                    />
                  ))}
                </div>
              </div>
              <div>
                <strong>{ms(c.tcp)}</strong>
                <small>TCP + DNS</small>
              </div>
              <div>
                <strong>
                  {s.risk === null ? "Learning" : pct(s.risk) + " risk"}
                </strong>
                <small>
                  {s.ready
                    ? "Anomaly model active"
                    : "Baseline " + s.samples + "/30"}
                </small>
              </div>
            </div>
          );
        })}
        <small>
          Availability covers up to 100 checks. Risk estimates a failed or late
          response in the next three checks · {d.model.source} training.
        </small>
      </section>
      <Tickets d={d} admin={admin} act={act} go={go} />
    </>
  );
}
function Tickets({ d, admin, act, go }) {
  const [filter, F] = useState("All");
  const status = (t) =>
    t.resolved ? "Resolved" : t.acknowledged ? "Acknowledged" : "Open";
  const rows = go
    ? d.tickets.slice(0, 3)
    : d.tickets.filter((t) => filter === "All" || status(t) === filter);
  return (
    <section>
      <div className="row">
        <h2>
          <Ticket />
          {go ? "Recent incidents" : "Latest 100 tickets"}
        </h2>
        {go ? (
          <button onClick={() => go(1)}>
            View all <ArrowUpRight />
          </button>
        ) : (
          <div className="actions">
            <a href="/report.pdf">
              <Download />
              PDF report
            </a>
            <a href="/report.csv">Export all CSV</a>
          </div>
        )}
      </div>
      {!go && (
        <select
          aria-label="Filter tickets"
          value={filter}
          onChange={(e) => F(e.target.value)}
        >
          {["All", "Open", "Acknowledged", "Resolved"].map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      )}
      {!rows.length && (
        <p className="empty">
          <CheckCircle2 />
          No incidents to show
        </p>
      )}
      {rows.map((t) => (
        <div key={t.id} className="ticket">
          <div className="row">
            <strong>
              #{t.id} · {t.service}
            </strong>
            <span className={"pill " + status(t)}>{status(t)}</span>
          </div>
          <div className="row">
            <p>
              {t.reason} · {date(t.opened)}
            </p>
            {status(t) === "Open" && admin ? (
              <button className="primary" onClick={() => act("/ack/" + t.id)}>
                Acknowledge
              </button>
            ) : (
              <small>
                {t.resolved
                  ? "Resolved " +
                    date(t.resolved) +
                    " · " +
                    (t.resolved - t.opened) +
                    "s"
                  : t.actor
                    ? "Seen by " + t.actor
                    : ""}
              </small>
            )}
          </div>
          <details>
            <summary>Diagnosis & timeline</summary>
            <p>
              <strong>Likely cause</strong> · {t.hint}
            </p>
            <p>Checks · {t.evidence}</p>
            <p>Log signals · {t.signals}</p>
            <p>
              Acknowledged · {date(t.acknowledged)} {t.actor}
            </p>
            <p>Resolved · {date(t.resolved)}</p>
          </details>
        </div>
      ))}
    </section>
  );
}
function Scores({ s, title }) {
  return (
    <section>
      <h2>{title}</h2>
      {s ? (
        <>
          <p>
            {s.n} evaluated windows{" "}
            {s.train ? "· " + s.train + " training windows" : ""}
          </p>
          <div className="scores">
            {["accuracy", "precision", "recall", "f1"].map((k) => (
              <div key={k}>
                <small>{k}</small>
                <strong>{pct(s[k])}</strong>
              </div>
            ))}
          </div>
          <p>
            True positive {s.matrix[1][1]} · False positive {s.matrix[0][1]}
            <br />
            True negative {s.matrix[0][0]} · Missed {s.matrix[1][0]}
          </p>
        </>
      ) : (
        <p>Waiting for 11 consecutive samples.</p>
      )}
    </section>
  );
}
function Analytics({ d }) {
  const [name, N] = useState("Checkout API"),
    [hours, H] = useState(1),
    [a, A] = useState(),
    [k, K] = useState("ms");
  const query = "?name=" + encodeURIComponent(name) + "&hours=" + hours;
  useEffect(() => {
    let active = true;
    A(null);
    const get = () =>
      api("/analytics" + query)
        .then((v) => active && A(v))
        .catch(() => active && A({ error: true }));
    get();
    const timer = setInterval(get, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [query]);
  return (
    <>
      <section>
        <div className="row">
          <h2>Performance history</h2>
          <div className="actions">
            <select
              aria-label="Service"
              value={name}
              onChange={(e) => N(e.target.value)}
            >
              {d.services.map((s) => (
                <option key={s.name}>{s.name}</option>
              ))}
            </select>
            <select
              aria-label="Time range"
              value={hours}
              onChange={(e) => H(e.target.value)}
            >
              {[1, 24, 168].map((n, i) => (
                <option key={n} value={n}>
                  {["Last hour", "24 hours", "7 days"][i]}
                </option>
              ))}
            </select>
          </div>
        </div>
        {a?.error ? (
          <p>History unavailable. Retrying…</p>
        ) : a?.points?.length ? (
          <>
            <p>
              {a.total} checks · {a.availability}% available · 95th percentile
              response {ms(a.p95)}
            </p>
            <div className="actions">
              {["ms", "tcp", "availability"].map((v, i) => (
                <button
                  key={v}
                  className={v === k ? "on" : ""}
                  onClick={() => K(v)}
                >
                  {["Response", "TCP + DNS", "Availability"][i]}
                </button>
              ))}
            </div>
            <Graph
              data={a.points}
              k={k}
              scale={
                k === "availability"
                  ? 100
                  : Math.max(
                      5,
                      Math.ceil(Math.max(...a.points.map((p) => p[k]))),
                    )
              }
              unit={k === "availability" ? "%" : "ms"}
            />
            <small>
              Grouped by check count. Times show the 95th percentile. Buckets
              without a timing appear at zero.
            </small>
          </>
        ) : (
          <p>Loading checks…</p>
        )}
      </section>
      <div className="split equal">
        <Scores s={d.model} title={d.model.source + " holdout"} />
        <Scores s={a?.live} title="Observed forecasts" />
      </div>
      <section>
        <h2>How the forecast works</h2>
        <p>
          Eight recent checks predict whether any of the next three will fail or
          reach the latency threshold. The risk cutoff is 50%. The observed
          panel includes demo actions. With no failures, accuracy alone can
          mislead.
        </p>
        <a href={"/training.csv" + query}>
          Download labelled windows · up to 7 days <Download />
        </a>
      </section>
    </>
  );
}
function SettingsPage({ d, act }) {
  return (
    <>
      <section>
        <h2>Service policies</h2>
        <p>
          Only monitor endpoints you are authorised to check. On Windows, open
          Manage-Websites, add your sites, then save and restart PulseOps. You
          can also edit data/sites.json.
        </p>
        {Object.values(d.settings).map((s) => (
          <form
            key={s.name}
            className="policy"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.target);
              act("/settings", {
                name: s.name,
                limit: Number(f.get("limit")),
                recover: f.has("recover"),
              });
            }}
          >
            <strong>{s.name}</strong>
            <label>
              Alert threshold (ms)
              <input
                type="number"
                name="limit"
                min="50"
                max="2900"
                required
                defaultValue={s.threshold}
              />
            </label>
            {s.name === "Checkout API" && (
              <label className="check">
                <input
                  type="checkbox"
                  name="recover"
                  defaultChecked={!!s.recover}
                />
                Auto-restart on outage
              </label>
            )}
            <button className="primary">Save policy</button>
          </form>
        ))}
      </section>
      <section>
        <h2>Email alerts · {d.mail}</h2>
        <p>
          Configure Resend or SMTP on the server, then restart. Alerts are sent
          when a ticket opens or resolves.
        </p>
        <button disabled={d.mail === "Off"} onClick={() => act("/mail-test")}>
          Send test email
        </button>
      </section>
      <section>
        <h2>
          <Clock3 />
          Activity log
        </h2>
        {d.events.map((r) => (
          <p key={r.id}>
            {date(r.at_sec)} · {r.detail}
          </p>
        ))}
      </section>
    </>
  );
}
function Team({ d, act, me }) {
  return (
    <>
      <section>
        <h2>Register a teammate</h2>
        <form
          className="policy"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.target;
            if (await act("/accounts", Object.fromEntries(new FormData(f))))
              f.reset();
          }}
        >
          <label>
            Username
            <input name="name" required pattern="[A-Za-z][A-Za-z0-9_]{2,24}" />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              minLength={12}
              maxLength={128}
              placeholder="12+ characters"
              autoComplete="new-password"
              required
            />
          </label>
          <select name="permission" aria-label="Role">
            <option value="viewer">Viewer</option>
            <option value="admin">Admin</option>
          </select>
          <button className="primary">Create account</button>
        </form>
      </section>
      <section>
        <h2>Access</h2>
        {d.accounts.map((a) => (
          <div key={a.name} className="row ticket">
            <strong>
              {a.name} · {a.permission}
            </strong>
            {a.name !== "admin" && me.name !== a.name && (
              <div className="actions">
                {[
                  a.enabled ? "disable" : "enable",
                  a.permission === "admin" ? "viewer" : "admin",
                ].map((action, i) => (
                  <button
                    key={action}
                    onClick={() => act("/accounts", { name: a.name, action })}
                  >
                    {i ? "Make " + action : action}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
      </section>
    </>
  );
}
const pages = [
  ["Overview", LayoutDashboard],
  ["Incidents", Ticket],
  ["Analytics", ChartNoAxesCombined],
  ["Settings", Settings],
  ["Team", Users],
];
function App() {
  const [me, U] = useState(),
    [d, D] = useState(),
    [page, P] = useState(0),
    [live, L] = useState(false),
    [note, E] = useState(""),
    [dark, T] = useState(localStorage.theme === "dark");
  useEffect(() => {
    document.body.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    api("/me")
      .then(U)
      .catch(() => U({}));
  }, []);
  useEffect(() => {
    if (!me?.role) return;
    let alive = true,
      ws,
      timer;
    function connect() {
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss" : "ws") +
          "://" +
          location.host +
          "/live",
      );
      ws.onmessage = (e) => {
        if (alive) {
          D(JSON.parse(e.data));
          L(true);
        }
      };
      ws.onclose = async () => {
        if (!alive) return;
        L(false);
        try {
          if (!(await api("/me")).role) {
            if (alive) U({});
            return;
          }
        } catch {}
        if (alive) timer = setTimeout(connect, 2000);
      };
    }
    connect();
    return () => {
      alive = false;
      ws.close();
      clearTimeout(timer);
      P(0);
      D(null);
      L(false);
      E("");
    };
  }, [me]);
  if (!me) return null;
  if (!me.role) return <Login me={me} set={U} />;
  async function act(url, body = {}) {
    E("");
    try {
      const r = await api(url, body);
      if (url === "/logout") U({});
      else if (r.mode) D((d) => ({ ...d, mode: r.mode }));
      else E(r.result ? "Email · " + r.result : "Changes saved");
      return true;
    } catch (e) {
      E(e.message);
      return false;
    }
  }
  const admin = me.role === "admin",
    ok = live && !d?.stopped,
    props = { d, act, admin: admin && ok, me };
  const Page = [Overview, Tickets, Analytics, SettingsPage, Team][page];
  return (
    <div className="shell">
      <aside>
        {logo}
        <small>WORKSPACE</small>
        <nav>
          {pages.slice(0, admin ? 5 : 3).map(([v, Icon], i) => (
            <button
              key={v}
              className={page === i ? "selected" : ""}
              onClick={() => {
                P(i);
                E("");
              }}
            >
              <Icon />
              {v}
            </button>
          ))}
        </nav>
        <div className="foot">
          <ShieldCheck />
          {me.name}
          <small>{me.role}</small>
        </div>
      </aside>
      <main className="main">
        <header className="row">
          <div className="actions">
            <span className={"pill " + (ok ? "Healthy" : "Slow")}>
              <Radio />
              {ok ? "Live" : d?.stopped ? "Monitor stopped" : "Connecting"}
            </span>
            <small>
              {d?.history.length
                ? clock(last(d.history).time) + " · Checks every 3s"
                : ""}
            </small>
          </div>
          <div className="actions">
            <button title="Toggle theme" onClick={() => T(!dark)}>
              {dark ? <Sun /> : <Moon />}
            </button>
            <button title="Sign out" onClick={() => act("/logout")}>
              <LogOut />
              Sign out
            </button>
          </div>
        </header>
        <div className="row heading">
          <h1>
            {
              [
                "System overview",
                "Incident history",
                "Analytics",
                "Settings",
                "Team access",
              ][page]
            }
          </h1>
          {!page && (
            <a href="/report.pdf">
              <Download />
              PDF report
            </a>
          )}
        </div>
        {note && (
          <div role="status" className="notice">
            <span>{note}</span>
            <button onClick={() => E("")}>Dismiss</button>
          </div>
        )}
        {d?.history.length ? (
          <Page {...props} go={page === 0 ? P : undefined} />
        ) : (
          <p>Waiting for the first sample…</p>
        )}
      </main>
    </div>
  );
}
createRoot(document.querySelector("#root")).render(<App />);
