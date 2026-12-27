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

This local prototype assumes each entry/exit event already represents a validated directional crossing. Motion does not change the count. Hardware sequence interpretation, device commands, vacancy timers, energy estimates and dashboard integration remain to be built. The database is created automatically in the current directory as campussense.db. Use only locally for this initial slice.
