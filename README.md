# CampusSense hackathon backend

This first slice stores classrooms and simulated entry, exit and motion events in SQLite. It tracks a persistent occupancy estimate and ignores repeated event IDs.

## Run on Windows PowerShell

From this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs . Use POST /api/v1/classrooms to create a classroom with code CS101, name Lab and capacity 60. Then run in another terminal

```powershell
.\.venv\Scripts\python.exe scripts\simulate.py 1
```

Replace 1 with the returned classroom ID. GET /api/v1/classrooms shows the current count.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Current scope

This local prototype assumes each entry/exit event already represents a validated directional crossing. Motion does not change the count. The database is created automatically in the current directory as campussense.db. Use only locally for this initial slice.

## Automated demo

With the server running, open a second PowerShell window in this folder and run

```powershell
.\.venv\Scripts\python.exe scripts\demo.py
```

This creates a demo classroom and light, simulates entry and exit, polls and acknowledges commands, reports simulated light states, and prints estimated energy. A two-second vacancy delay is used for the demo. The server checks pending actions once per second.

## Automation API

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/channels | Create a light or fan with rated power |
| GET | /api/v1/classrooms/{id}/channels | List reported channel states |
| PUT | /api/v1/classrooms/{id}/automation | Set delay_seconds |
| POST | /api/v1/classrooms/{id}/commands/poll | Retrieve pending commands |
| POST | /api/v1/commands/{id}/ack | Acknowledge receipt |
| POST | /api/v1/channels/{id}/state-reports | Report is_on and optional command_id |
| GET | /api/v1/classrooms/{id}/commands | View command history |
| GET | /api/v1/classrooms/{id}/energy | View estimated energy |

Energy uses rated watts and elapsed time between reported state changes. An open ON interval is estimated through the current time. Missing reports do not establish consumption. The demo reports simulated states and has no physical power meter.

Remaining work includes physical hardware integration, calibration and deployment prerequisites from the specification.

## Doorway event contract

POST `/api/v1/sensors/doorway` for each beam activation edge, with a unique event ID and a timezone-aware timestamp.

```json
{
  "event_id": "door-a-001",
  "classroom_id": 1,
  "beam": "A",
  "occurred_at": "2026-12-27T10:00:00Z"
}
```

A followed by B within 1.5 seconds counts as entry. B followed by A counts as exit. Equal timestamps are ambiguous, repeated beams do not count, and older events are flagged as out of order. The prototype supports one doorway per classroom. Send activation edges only and calibrate the A/B orientation and timing on the actual doorway. PIR motion can be sent to `/api/v1/sensors/events` as `motion` and does not change the count.

For manual reconciliation, POST `{"occupancy": 3, "reason": "Manual count"}` to `/api/v1/classrooms/{id}/occupancy/corrections`. Corrections retain the previous count and reason. Recent processed events are available at `GET /api/v1/classrooms/{id}/sensor-events`.

## React dashboard

Start the backend as described above. In a second PowerShell window, from the repository root, run

```powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
```

Open the local URL printed by Vite. Select **Create demo classroom**, then use **Person enters** and **Person exits**. The browser simulates the demo room's light and fan, and the backend applies the vacancy delay. The dashboard refreshes approximately every 1.5 seconds. Keep the tab open during the simulation. Creating a new demo room is required after a page reload to use the simulation controls again.

To check the frontend build, run `npm.cmd run build` from `frontend`. The Vite development server forwards API requests to the backend on port 8000.

The dashboard includes Overview, Activity, Devices, Energy, Alerts and Settings views. Activity shows recent processed events, Devices shows command history, and Settings can update the vacancy delay. Data refreshes by polling the REST API.

## Run the integrated app on one port

From the repository root, build the frontend first

```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ for the dashboard or http://127.0.0.1:8000/docs for the API. The login preview is at http://127.0.0.1:8000/login-preview and remains visual-only. FastAPI serves the built files when `frontend/dist/index.html` exists at startup. Rebuild and restart the server after frontend changes, or use the Vite development workflow above for live editing.

Alerts are stored for over-capacity rooms and expired or failed commands. The Alerts view supports acknowledgement and resolution. Capacity alerts resolve automatically when the count returns within capacity.
