import React, { useMemo, useState } from "react";

type User = {
  user_id: string;
  is_premium: boolean;
  updated_at_ms: number;
};

type EventRow = {
  event_id: string;
  event_type: string;
  received_at_ms: number;
  processed_at_ms: number | null;
  status: string;
  attempts: number;
  last_error: string | null;
};

const defaultApiBase = "http://127.0.0.1:8001";

async function jsonFetch<T>(
  url: string,
  init?: RequestInit,
): Promise<{ data: T; headers: Headers; status: number }> {
  const res = await fetch(url, init);
  const text = await res.text();
  const data = (text ? JSON.parse(text) : null) as T;
  return { data, headers: res.headers, status: res.status };
}

function formatTime(ms: number | null) {
  if (!ms) return "-";
  return new Date(ms).toLocaleString();
}

export function App() {
  const [apiBase, setApiBase] = useState(defaultApiBase);
  const [userId, setUserId] = useState("user_123");
  const [eventId, setEventId] = useState(() => `evt_${Date.now()}`);
  const [simulateFailure, setSimulateFailure] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [studentHeader, setStudentHeader] = useState<string | null>(null);
  const webhookPayload = useMemo(
    () => ({
      id: eventId,
      type: "user.subscription.canceled",
      data: { user_id: userId },
    }),
    [eventId, userId],
  );

  async function refresh() {
    try {
      const u = await jsonFetch<User>(`${apiBase}/users/${encodeURIComponent(userId)}`);
      setUser(u.data);
      setStudentHeader(u.headers.get("x-student-id"));
    } catch {
      setUser(null);
    }

    try {
      const e = await jsonFetch<{ ok: boolean; events: EventRow[] }>(`${apiBase}/events?limit=50`);
      setEvents(e.data.events);
    } catch {
      setEvents([]);
    }
  }

  async function makePremium() {
    const r = await jsonFetch<{ ok: boolean; user: User }>(
      `${apiBase}/users/${encodeURIComponent(userId)}/make-premium`,
      { method: "POST" },
    );
    setUser(r.data.user);
    setStudentHeader(r.headers.get("x-student-id"));
    await refresh();
  }

  async function makeFree() {
    const r = await jsonFetch<{ ok: boolean; user: User }>(
      `${apiBase}/users/${encodeURIComponent(userId)}/make-free`,
      { method: "POST" },
    );
    setUser(r.data.user);
    setStudentHeader(r.headers.get("x-student-id"));
    await refresh();
  }

  async function sendWebhook(simulate: boolean) {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (simulate) headers["X-Simulate-Failure"] = "true";

    const res = await fetch(`${apiBase}/webhooks/clerk`, {
      method: "POST",
      headers,
      body: JSON.stringify(webhookPayload),
    });

    await res.text();
    setStudentHeader(res.headers.get("x-student-id"));
    await refresh();
  }

  return (
    <div style={styles.page}>
      <div style={styles.header}>
        <div>
          <div style={styles.title}>StudySync — Webhook Resilience Playground</div>
          <div style={styles.subtitle}>
            Test idempotency + retry-safe webhook processing (Problem 2). Header requirement:{" "}
            <code>X-Student-ID: bscs23057</code>
          </div>
        </div>
        <button style={styles.btn} onClick={refresh}>
          Refresh
        </button>
      </div>

      <div style={styles.grid}>
        <div style={styles.card}>
          <div style={styles.cardTitle}>Backend Connection</div>
          <label style={styles.label}>
            API Base URL
            <input style={styles.input} value={apiBase} onChange={(e) => setApiBase(e.target.value)} />
          </label>
          <div style={styles.muted}>
            Swagger UI:{" "}
            <a href={`${apiBase}/docs`} target="_blank" rel="noreferrer">
              {apiBase}/docs
            </a>
          </div>
          <div style={styles.muted}>
            Latest <code>X-Student-ID</code> seen: <b>{studentHeader ?? "-"}</b>
          </div>
        </div>

        <div style={styles.card}>
          <div style={styles.cardTitle}>User Controls</div>
          <label style={styles.label}>
            User ID
            <input style={styles.input} value={userId} onChange={(e) => setUserId(e.target.value)} />
          </label>
          <div style={styles.row}>
            <button style={styles.btnPrimary} onClick={makePremium}>
              Make Premium
            </button>
            <button style={styles.btn} onClick={makeFree}>
              Make Free
            </button>
          </div>
          <div style={styles.kv}>
            <div style={styles.k}>Current state</div>
            <div style={styles.v}>
              {user ? (
                <>
                  premium=<b>{String(user.is_premium)}</b> · updated={formatTime(user.updated_at_ms)}
                </>
              ) : (
                <span style={styles.muted}>No user loaded</span>
              )}
            </div>
          </div>
        </div>

        <div style={styles.card}>
          <div style={styles.cardTitle}>Webhook Tester</div>
          <label style={styles.label}>
            Event ID (idempotency key)
            <input style={styles.input} value={eventId} onChange={(e) => setEventId(e.target.value)} />
          </label>

          <label style={styles.checkbox}>
            <input
              type="checkbox"
              checked={simulateFailure}
              onChange={(e) => setSimulateFailure(e.target.checked)}
            />
            Simulate transient failure (first attempt should 500; retry should succeed)
          </label>

          <div style={styles.row}>
            <button
              style={styles.btnPrimary}
              onClick={async () => {
                setSimulateFailure(true);
                await sendWebhook(true);
              }}
            >
              Send (simulate failure)
            </button>
            <button
              style={styles.btn}
              onClick={async () => {
                setSimulateFailure(false);
                await sendWebhook(false);
              }}
            >
              Retry (no failure)
            </button>
            <button style={styles.btn} onClick={() => setEventId(`evt_${Date.now()}`)}>
              New Event ID
            </button>
          </div>

          <div style={styles.muted}>
            Payload sent:
            <pre style={styles.pre}>{JSON.stringify(webhookPayload, null, 2)}</pre>
          </div>
        </div>

        <div style={{ ...styles.card, gridColumn: "1 / -1" }}>
          <div style={styles.cardTitle}>Event Log (DB)</div>
          <div style={styles.tableWrap}>
            <table style={styles.table}>
              <thead>
                <tr>
                  <th style={styles.th}>event_id</th>
                  <th style={styles.th}>type</th>
                  <th style={styles.th}>status</th>
                  <th style={styles.th}>attempts</th>
                  <th style={styles.th}>received</th>
                  <th style={styles.th}>processed</th>
                  <th style={styles.th}>last_error</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.event_id}>
                    <td style={styles.tdMono}>{e.event_id}</td>
                    <td style={styles.td}>{e.event_type}</td>
                    <td style={styles.td}>
                      <b>{e.status}</b>
                    </td>
                    <td style={styles.td}>{e.attempts}</td>
                    <td style={styles.td}>{formatTime(e.received_at_ms)}</td>
                    <td style={styles.td}>{formatTime(e.processed_at_ms)}</td>
                    <td style={styles.td}>{e.last_error ?? "-"}</td>
                  </tr>
                ))}
                {events.length === 0 ? (
                  <tr>
                    <td style={styles.td} colSpan={7}>
                      <span style={styles.muted}>No events yet.</span>
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: {
    fontFamily:
      'ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, "Apple Color Emoji", "Segoe UI Emoji"',
    background: "radial-gradient(1200px 600px at 10% 10%, #1b2a5a 0%, #0b1020 40%, #070a12 100%)",
    minHeight: "100vh",
    color: "#e8ecff",
    padding: 24,
  },
  header: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 16,
    marginBottom: 18,
  },
  title: { fontSize: 22, fontWeight: 800, letterSpacing: 0.2 },
  subtitle: { opacity: 0.85, marginTop: 6, lineHeight: 1.3 },
  grid: {
    display: "grid",
    gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
    gap: 14,
  },
  card: {
    background: "rgba(255,255,255,0.06)",
    border: "1px solid rgba(255,255,255,0.10)",
    borderRadius: 14,
    padding: 14,
    backdropFilter: "blur(10px)",
  },
  cardTitle: { fontWeight: 800, marginBottom: 10 },
  label: { display: "flex", flexDirection: "column", gap: 6, marginBottom: 10, fontSize: 13, opacity: 0.95 },
  input: {
    padding: "10px 10px",
    borderRadius: 10,
    border: "1px solid rgba(255,255,255,0.18)",
    outline: "none",
    background: "rgba(0,0,0,0.25)",
    color: "#e8ecff",
  },
  checkbox: { display: "flex", gap: 10, alignItems: "center", marginBottom: 10, opacity: 0.95 },
  row: { display: "flex", gap: 10, flexWrap: "wrap" },
  btn: {
    padding: "10px 12px",
    borderRadius: 10,
    border: "1px solid rgba(255,255,255,0.18)",
    background: "rgba(0,0,0,0.25)",
    color: "#e8ecff",
    cursor: "pointer",
    fontWeight: 700,
  },
  btnPrimary: {
    padding: "10px 12px",
    borderRadius: 10,
    border: "1px solid rgba(255,255,255,0.18)",
    background: "linear-gradient(135deg, #6d5cff, #00d4ff)",
    color: "#071021",
    cursor: "pointer",
    fontWeight: 900,
  },
  muted: { opacity: 0.85, fontSize: 13, marginTop: 8 },
  kv: { display: "flex", gap: 10, marginTop: 12, alignItems: "baseline" },
  k: { opacity: 0.8, fontSize: 12 },
  v: { fontSize: 13 },
  pre: {
    whiteSpace: "pre-wrap",
    marginTop: 8,
    padding: 10,
    borderRadius: 10,
    background: "rgba(0,0,0,0.25)",
    border: "1px solid rgba(255,255,255,0.10)",
    overflowX: "auto",
  },
  tableWrap: {
    overflowX: "auto",
    borderRadius: 12,
    border: "1px solid rgba(255,255,255,0.10)",
  },
  table: { width: "100%", borderCollapse: "collapse", fontSize: 13 },
  th: {
    textAlign: "left",
    padding: "10px 10px",
    background: "rgba(255,255,255,0.06)",
    borderBottom: "1px solid rgba(255,255,255,0.10)",
    position: "sticky",
    top: 0,
  },
  td: { padding: "9px 10px", borderBottom: "1px solid rgba(255,255,255,0.08)" },
  tdMono: {
    padding: "9px 10px",
    borderBottom: "1px solid rgba(255,255,255,0.08)",
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New', monospace",
  },
};

