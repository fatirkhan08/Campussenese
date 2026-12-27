import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import LoginPreview from "./LoginPreview";
import "./style.css";

type Room = { id: number; code: string; name: string; capacity: number; occupancy: number };
type Channel = { id: number; name: string; kind: string; power_w: number; reported_on: boolean | null };
type Energy = { energy_kwh: number; calculation_type: string; channels: { channel_id: number; energy_kwh: number; has_reports: boolean }[] };
type Command = { id: string; channel_id: number; desired_on: boolean; status: string };
type SensorEvent = { event_id: string; event_type: string; received_at: string };
type Settings = { delay_seconds: number; off_due: string | null };
type Alert = { id: number; kind: string; severity: string; message: string; status: string; occurrences: number; updated_at: string };
type Page = "Overview" | "Activity" | "Devices" | "Energy" | "Alerts" | "Settings";
const pages: Page[] = ["Overview", "Activity", "Devices", "Energy", "Alerts", "Settings"];
const symbols: Record<Page, string> = { Overview: "◫", Activity: "↗", Devices: "▣", Energy: "ϟ", Alerts: "!", Settings: "⚙" };

function displayTime(value: string) {
  const utc = /(?:Z|[+-]\d\d:\d\d)$/.test(value) ? value : value + "Z";
  const date = new Date(utc);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-IN", { timeZone: "Asia/Kolkata" });
}

async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method, headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}

function App() {
  const [page, setPage] = useState<Page>("Overview");
  const [rooms, setRooms] = useState<Room[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [energy, setEnergy] = useState<Energy | null>(null);
  const [events, setEvents] = useState<SensorEvent[]>([]);
  const [commands, setCommands] = useState<Command[]>([]);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [delay, setDelay] = useState("15");
  const [demoRoom, setDemoRoom] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [updated, setUpdated] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const list = await api<Room[]>("/classrooms");
        const id = selected ?? list[0]?.id ?? null;
        const data = id === null ? null : await Promise.all([
          api<Channel[]>(`/classrooms/${id}/channels`),
          api<Energy>(`/classrooms/${id}/energy`),
          api<SensorEvent[]>(`/classrooms/${id}/sensor-events`),
          api<Command[]>(`/classrooms/${id}/commands`),
          api<Settings>(`/classrooms/${id}/automation`),
          api<Alert[]>(`/alerts?classroom_id=${id}`),
        ]);
        if (stopped) return;
        setRooms(list);
        if (selected === null && id !== null) setSelected(id);
        if (data) {
          setChannels(data[0]); setEnergy(data[1]); setEvents(data[2]);
          setCommands(data[3]); setSettings(data[4]);
          setAlerts(data[5]);
        }
        setUpdated(new Date().toLocaleTimeString());
        setError("");
      } catch (e) { if (!stopped) setError(String(e)); }
      if (!stopped) timer = setTimeout(refresh, 1500);
    }
    void refresh();
    return () => { stopped = true; clearTimeout(timer); };
  }, [selected]);

  useEffect(() => {
    if (demoRoom === null) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function simulate() {
      try {
        const pending = await api<Command[]>(`/classrooms/${demoRoom}/commands/poll`, "POST");
        for (const command of pending) {
          await api(`/commands/${command.id}/ack`, "POST");
          await api(`/channels/${command.channel_id}/state-reports`, "POST", {
            is_on: command.desired_on, command_id: command.id,
          });
        }
      } catch (e) { if (!stopped) setError(String(e)); }
      if (!stopped) timer = setTimeout(simulate, 1000);
    }
    void simulate();
    return () => { stopped = true; clearTimeout(timer); };
  }, [demoRoom]);

  async function action(fn: () => Promise<void>) {
    setBusy(true); setNotice("");
    try { await fn(); } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function createDemo() {
    const room = await api<Room>("/classrooms", "POST", {
      code: "DEMO-" + crypto.randomUUID().slice(0, 8), name: "Demo classroom", capacity: 60,
    });
    for (const [name, kind, power_w] of [["Ceiling light", "light", 20], ["Ceiling fan", "fan", 60]] as const) {
      const channel = await api<Channel>("/channels", "POST", { classroom_id: room.id, name, kind, power_w });
      await api(`/channels/${channel.id}/state-reports`, "POST", { is_on: false });
    }
    await api(`/classrooms/${room.id}/automation`, "PUT", { delay_seconds: 5 });
    setDemoRoom(room.id); setSelected(room.id); setPage("Overview"); setNotice("Demo classroom created.");
  }

  async function crossing(kind: "entry" | "exit") {
    if (selected === null) return;
    await api("/sensors/events", "POST", {
      event_id: crypto.randomUUID(), classroom_id: selected, event_type: kind,
    });
    setNotice(kind === "entry" ? "Entry recorded." : "Exit recorded.");
  }

  const room = rooms.find(r => r.id === selected);
  const isDemo = selected !== null && selected === demoRoom;
  const activeAlerts = alerts.filter(a => a.status !== "resolved");
  const channelName = (id: number) => channels.find(c => c.id === id)?.name ?? `Channel ${id}`;
  const deviceList = <div className="device-list">{channels.length === 0
    ? <p className="muted">No devices configured.</p>
    : channels.map(c => <div className="device" key={c.id}>
      <div className="device-icon">{c.kind === "light" ? "☼" : "✣"}</div>
      <div className="grow"><b>{c.name}</b><small>{c.kind} · {c.power_w} W rated</small></div>
      <span className={`badge ${c.reported_on ? "on" : ""}`}>{c.reported_on === null ? "Unknown" : c.reported_on ? "ON" : "OFF"}</span>
    </div>)}</div>;

  return <div className="shell">
    <aside>
      <div className="brand"><span className="logo">C</span><div><strong>CampusSense</strong><small>Campus operations</small></div></div>
      <p className="nav-label">WORKSPACE</p>
      <nav aria-label="Dashboard navigation">{pages.map(p => <button key={p}
        className={page === p ? "nav active" : "nav"} onClick={() => { setPage(p); setNotice(""); }}>
        <span aria-hidden="true">{symbols[p]}</span>{p}</button>)}</nav>
      <div className="aside-note"><i /> Local workspace</div>
      <a className="preview-link" href="/login-preview">Login screen preview</a>
    </aside>
    <main>
      <div className="topbar"><span>Campus operations / {page}</span><span className="live"><i /> {error ? "Connection issue" : "Local dashboard"}</span></div>
      <section className="intro">
        <div><p className="eyebrow">SMART CAMPUS</p><h1>{page === "Overview" ? "Classroom overview" : page}</h1>
          <p className="muted">{
            { Overview: "Monitor occupancy and classroom activity.",
              Activity: "Recent processed doorway and motion events.",
              Devices: "Reported device states and command history.",
              Energy: "Estimated consumption from reported runtime.",
              Alerts: "Classroom conditions and command failures requiring attention.",
              Settings: "Configure the classroom vacancy delay." }[page]
          }</p></div>
        <button disabled={busy} onClick={() => void action(createDemo)}>+ Create demo classroom</button>
      </section>
      {error && <p className="error" role="alert">{error}. Check the backend connection.</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      <section className="toolbar">
        <label>Classroom <select value={selected ?? ""} onChange={e => setSelected(Number(e.target.value))}>
          {rooms.length === 0 && <option value="">No classrooms</option>}
          {rooms.map(r => <option key={r.id} value={r.id}>{r.code} · {r.name}</option>)}
        </select></label>
        <small>Updated {updated || "—"}</small>
      </section>
      {!room ? <section className="panel">Create a demo classroom to begin.</section> : <>
        {page === "Overview" && <>
          <section className="cards">
            <article><small>Estimated occupancy</small><strong>{room.occupancy}</strong><span>of {room.capacity} capacity</span>
              <div className="track"><div style={{ width: `${Math.min(100, room.occupancy / room.capacity * 100)}%` }} /></div></article>
            <article><small>Room status</small><strong className="status">{room.occupancy ? "Occupied" : "Vacant"}</strong><span>From doorway events</span></article>
            <article><small>Estimated energy</small><strong>{energy?.energy_kwh.toFixed(4) ?? "—"} <em>kWh</em></strong><span>Reported runtime × rated power</span></article>
          </section>
          <section className="panel"><h2>Device states</h2>{deviceList}</section>
          {activeAlerts.length > 0 && <section className="panel">
            <h2>Active alerts</h2>
            {activeAlerts.map(a => <p className="alert-item" key={a.id}>{a.message}</p>)}
            <button className="secondary" onClick={() => setPage("Alerts")}>View alerts</button>
          </section>}
          {isDemo && <section className="panel"><h2>Simulation controls</h2>
            <p className="muted">The browser simulates this classroom’s devices.</p>
            <div className="actions">
              <button disabled={busy} onClick={() => void action(() => crossing("entry"))}>Person enters</button>
              <button className="secondary" disabled={busy || !room.occupancy} onClick={() => void action(() => crossing("exit"))}>Person exits</button>
            </div>
            {settings?.off_due && <p className="muted">Vacancy shutdown pending.</p>}
          </section>}
        </>}
        {page === "Activity" && <section className="panel"><h2>Recent events</h2>
          {events.length === 0 ? <p className="muted">No events recorded yet.</p> :
            <div className="table-wrap"><table><thead><tr><th>Event</th><th>Received</th><th>ID</th></tr></thead>
              <tbody>{events.map(e => <tr key={e.event_id}><td><span className="badge">{e.event_type}</span></td>
                <td>{displayTime(e.received_at)}</td><td className="mono">{e.event_id}</td></tr>)}</tbody></table></div>}
        </section>}
        {page === "Devices" && <>
          <section className="panel"><h2>Reported states</h2>{deviceList}</section>
          <section className="panel"><h2>Command history</h2>
            {commands.length === 0 ? <p className="muted">No commands recorded yet.</p> :
              <div className="table-wrap"><table><thead><tr><th>Device</th><th>Requested</th><th>Status</th></tr></thead>
                <tbody>{[...commands].reverse().map(c => <tr key={c.id}><td>{channelName(c.channel_id)}</td>
                  <td>{c.desired_on ? "ON" : "OFF"}</td><td><span className="badge">{c.status}</span></td></tr>)}</tbody></table></div>}
          </section>
        </>}
        {page === "Energy" && <section className="panel"><h2>Estimated consumption</h2>
          <p className="muted">Cumulative estimate using rated watts and reported ON intervals.</p>
          <div className="big-number">{energy?.energy_kwh.toFixed(4) ?? "—"} <em>kWh</em></div>
          {energy?.channels.map(c => <div className="energy-row" key={c.channel_id}>
            <div className="row-label"><b>{channelName(c.channel_id)}</b><span>{c.has_reports ? c.energy_kwh.toFixed(4) + " kWh" : "No reports"}</span></div>
            <div className="track"><div style={{ width: `${energy.energy_kwh ? c.energy_kwh / energy.energy_kwh * 100 : 0}%` }} /></div>
          </div>)}
          <p className="muted">Open ON intervals are estimated through the current time. A physical meter is not connected.</p>
        </section>}
        {page === "Alerts" && <section className="panel"><h2>Alert history</h2>
          {alerts.length === 0 ? <p className="muted">No alerts recorded for this classroom.</p> :
            alerts.map(a => <div className="alert-item" key={a.id}>
              <div className="row-label"><b>{a.kind.replaceAll("_", " ")}</b><span className="badge">{a.status}</span></div>
              <p>{a.message}</p><small>{displayTime(a.updated_at)} · {a.severity} · {a.occurrences} occurrence(s)</small>
              {a.status !== "resolved" && <div className="actions">
                {a.status === "open" && <button className="secondary" disabled={busy} onClick={() => void action(async () => {
                  await api(`/alerts/${a.id}`, "PATCH", { status: "acknowledged" });
                  setNotice("Alert acknowledged.");
                })}>Acknowledge</button>}
                <button className="secondary" disabled={busy} onClick={() => void action(async () => {
                  await api(`/alerts/${a.id}`, "PATCH", { status: "resolved" });
                  setNotice("Alert marked resolved.");
                })}>Resolve</button>
              </div>}
            </div>)}
        </section>}
        {page === "Settings" && <section className="panel"><h2>Vacancy automation</h2>
          <p className="muted">Devices receive an OFF request after the room stays vacant for this delay.</p>
          <p>Current delay {settings?.delay_seconds ?? "—"} seconds</p>
          <form className="actions" onSubmit={e => {
            e.preventDefault();
            if (selected !== null) void action(async () => {
              await api(`/classrooms/${selected}/automation`, "PUT", { delay_seconds: Number(delay) });
              setNotice("Vacancy delay saved.");
            });
          }}>
            <label>Seconds <input type="number" min="1" max="3600" required value={delay} onChange={e => setDelay(e.target.value)} /></label>
            <button disabled={busy} type="submit">Save delay</button>
          </form>
        </section>}
      </>}
    </main>
  </div>;
}

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>{window.location.pathname === "/login-preview" ? <LoginPreview /> : <App />}</React.StrictMode>
);
