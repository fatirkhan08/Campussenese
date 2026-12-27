import React, { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Room = { id: number; code: string; name: string; capacity: number; occupancy: number };
type Channel = { id: number; name: string; kind: string; power_w: number; reported_on: boolean | null };
type Energy = { energy_kwh: number; calculation_type: string; channels: { has_reports: boolean }[] };
type Command = { id: string; channel_id: number; desired_on: boolean };

async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json() as Promise<T>;
}

function App() {
  const [rooms, setRooms] = useState<Room[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [energy, setEnergy] = useState<Energy | null>(null);
  const [demoRoom, setDemoRoom] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [updated, setUpdated] = useState("");
  const [activity, setActivity] = useState<string[]>([]);

  const refresh = useCallback(async () => {
    const list = await api<Room[]>("/classrooms");
    setRooms(list);
    const id = selected ?? list[0]?.id ?? null;
    if (id !== selected) setSelected(id);
    if (id !== null) {
      const [devices, usage] = await Promise.all([
        api<Channel[]>(`/classrooms/${id}/channels`),
        api<Energy>(`/classrooms/${id}/energy`),
      ]);
      setChannels(devices);
      setEnergy(usage);
    } else {
      setChannels([]);
      setEnergy(null);
    }
    setUpdated(new Date().toLocaleTimeString());
    setError("");
  }, [selected]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function update() {
      try { await refresh(); } catch (e) { if (!stopped) setError(String(e)); }
      if (!stopped) timer = setTimeout(update, 1500);
    }
    void update();
    return () => { stopped = true; clearTimeout(timer); };
  }, [refresh]);

  // Only the classroom created by this dashboard is simulated.
  useEffect(() => {
    if (demoRoom === null) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function simulateDevices() {
      try {
        const commands = await api<Command[]>(`/classrooms/${demoRoom}/commands/poll`, "POST");
        for (const command of commands) {
          await api(`/commands/${command.id}/ack`, "POST");
          await api(`/channels/${command.channel_id}/state-reports`, "POST", {
            is_on: command.desired_on, command_id: command.id,
          });
        }
      } catch (e) { if (!stopped) setError(String(e)); }
      if (!stopped) timer = setTimeout(simulateDevices, 1000);
    }
    void simulateDevices();
    return () => { stopped = true; clearTimeout(timer); };
  }, [demoRoom]);

  async function action(fn: () => Promise<void>) {
    setBusy(true);
    try { await fn(); } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function createDemo() {
    const room = await api<Room>("/classrooms", "POST", {
      code: "DEMO-" + crypto.randomUUID().slice(0, 8), name: "Demo classroom", capacity: 60,
    });
    for (const [name, kind, power] of [["Ceiling light", "light", 20], ["Ceiling fan", "fan", 60]] as const) {
      const channel = await api<Channel>("/channels", "POST", {
        classroom_id: room.id, name, kind, power_w: power,
      });
      await api(`/channels/${channel.id}/state-reports`, "POST", { is_on: false });
    }
    await api(`/classrooms/${room.id}/automation`, "PUT", { delay_seconds: 5 });
    setDemoRoom(room.id);
    setSelected(room.id);
    setActivity(["Demo classroom created"]);
  }

  async function crossing(kind: "entry" | "exit") {
    if (selected === null) return;
    await api("/sensors/events", "POST", {
      event_id: crypto.randomUUID(), classroom_id: selected, event_type: kind,
    });
    setActivity(items => [kind === "entry" ? "Person entered" : "Person exited", ...items].slice(0, 8));
  }

  const room = rooms.find(r => r.id === selected);
  return <main>
    <header>
      <div className="brand"><span className="logo">C</span><div><strong>CampusSense</strong><small>Classroom operations</small></div></div>
      <span className="live"><i /> Local dashboard</span>
    </header>
    <section className="intro">
      <div><p className="eyebrow">SMART CAMPUS</p><h1>Classroom overview</h1>
        <p className="muted">Occupancy, device activity and energy in one view.</p></div>
      <button disabled={busy} onClick={() => void action(createDemo)}>+ Create demo classroom</button>
    </section>
    {error && <p className="error">{error}. Check that the backend is running.</p>}
    <section className="toolbar">
      <label>Classroom <select value={selected ?? ""} onChange={e => setSelected(Number(e.target.value))}>
        {rooms.length === 0 && <option value="">No classrooms</option>}
        {rooms.map(r => <option key={r.id} value={r.id}>{r.code} · {r.name}</option>)}
      </select></label>
      <small>Last updated {updated || "—"}</small>
    </section>
    {!room ? <section className="panel">Create a demo classroom to start the simulation.</section> : <>
      <section className="cards">
        <article><small>Estimated occupancy</small><strong>{room.occupancy}</strong><span>of {room.capacity} capacity</span></article>
        <article><small>Room status</small><strong className="status">{room.occupancy ? "Occupied" : "Vacant"}</strong><span>From doorway events</span></article>
        <article><small>Estimated energy</small><strong>{energy ? energy.energy_kwh.toFixed(4) : "—"} <em>kWh</em></strong><span>Reported runtime × rated power</span></article>
      </section>
      <section className="panel">
        <h2>Device states</h2>
        {channels.length === 0 && <p className="muted">No channels configured.</p>}
        {channels.map(c => <div className="device" key={c.id}>
          <div><b>{c.name}</b><small>{c.kind} · {c.power_w} W</small></div>
          <span className={`badge ${c.reported_on === true ? "on" : ""}`}>{c.reported_on === null ? "Unknown" : c.reported_on ? "ON" : "OFF"}</span>
        </div>)}
      </section>
      {selected === demoRoom && <section className="panel">
        <h2>Simulation controls</h2>
        <p className="muted">Generate doorway events. Devices are simulated in this browser.</p>
        <div className="actions">
          <button disabled={busy} onClick={() => void action(() => crossing("entry"))}>Person enters</button>
          <button className="secondary" disabled={busy || room.occupancy === 0} onClick={() => void action(() => crossing("exit"))}>Person exits</button>
        </div>
        <ul>{activity.map((item, i) => <li key={i}>{item}</li>)}</ul>
      </section>}
    </>}
  </main>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
