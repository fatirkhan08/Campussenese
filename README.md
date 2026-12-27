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

Remaining work includes physical sensor sequence interpretation, hardware integration and deployment prerequisites from the specification.

## React dashboard

Start the backend as described above. In a second PowerShell window, from the repository root, run

```powershell
Set-Location frontend
npm.cmd install
npm.cmd run dev
```

Open the local URL printed by Vite. Select **Create demo classroom**, then use **Person enters** and **Person exits**. The browser simulates the demo room's light and fan, and the backend applies the vacancy delay. The dashboard refreshes approximately every 1.5 seconds. Keep the tab open during the simulation. Creating a new demo room is required after a page reload to use the simulation controls again.

To check the frontend build, run `npm.cmd run build` from `frontend`. The Vite development server forwards API requests to the backend on port 8000.
