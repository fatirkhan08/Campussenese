import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.automation import AutomationState, StateReport, now, tick
from app.main import Classroom, create_app


class AutomationTest(unittest.TestCase):
    def test_command_vacancy_and_energy(self):
        with tempfile.TemporaryDirectory() as directory:
            api = create_app(f"sqlite:///{Path(directory) / 'test.db'}")
            try:
                with TestClient(api) as client:
                    room = client.post("/api/v1/classrooms", json={
                        "code": "A1", "name": "Room", "capacity": 30
                    }).json()["id"]
                    channel = client.post("/api/v1/channels", json={
                        "classroom_id": room, "name": "Light", "kind": "light", "power_w": 20
                    }).json()["id"]

                    def event(uid, kind):
                        return client.post("/api/v1/sensors/events", json={
                            "event_id": uid, "classroom_id": room, "event_type": kind
                        })

                    event("entry", "entry")
                    command = client.post(f"/api/v1/classrooms/{room}/commands/poll").json()[0]
                    self.assertTrue(command["desired_on"])
                    self.assertEqual(client.post(f"/api/v1/commands/{command['id']}/ack").status_code, 200)
                    client.post(f"/api/v1/channels/{channel}/state-reports", json={
                        "is_on": True, "command_id": command["id"]
                    })
                    event("exit", "exit")
                    event("reentry", "entry")
                    with Session(api.state.engine) as db:
                        self.assertIsNone(db.get(AutomationState, room).off_due)
                    event("exit2", "exit")
                    with Session(api.state.engine) as db:
                        db.get(AutomationState, room).off_due = now() - timedelta(seconds=1)
                        db.commit()
                        tick(db, Classroom)
                    off = client.post(f"/api/v1/classrooms/{room}/commands/poll").json()[0]
                    self.assertFalse(off["desired_on"])
                    client.post(f"/api/v1/channels/{channel}/state-reports", json={
                        "is_on": False, "command_id": off["id"]
                    })
                    with Session(api.state.engine) as db:
                        reports = db.query(StateReport).filter_by(channel_id=channel).order_by(StateReport.id).all()
                        reports[0].reported_at = reports[1].reported_at - timedelta(hours=1)
                        db.commit()
                    energy = client.get(f"/api/v1/classrooms/{room}/energy").json()
                    self.assertEqual(energy["calculation_type"], "estimated")
                    self.assertEqual(energy["energy_kwh"], 0.02)
                    commands = client.get(f"/api/v1/classrooms/{room}/commands").json()
                    self.assertEqual([c["status"] for c in commands], ["executed", "executed"])
            finally:
                api.state.engine.dispose()
