import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.automation import Command, now, tick
from app.main import Classroom, create_app


class AlertsTest(unittest.TestCase):
    def test_capacity_and_command_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            api = create_app(f"sqlite:///{Path(directory) / 'alerts.db'}")
            try:
                with TestClient(api) as client:
                    room = client.post("/api/v1/classrooms", json={
                        "code": "A", "name": "Lab", "capacity": 1
                    }).json()["id"]
                    client.post("/api/v1/channels", json={
                        "classroom_id": room, "name": "Light", "kind": "light", "power_w": 20
                    })
                    for i in range(3):
                        client.post("/api/v1/sensors/events", json={
                            "event_id": str(i), "classroom_id": room, "event_type": "entry"
                        })
                    alerts = client.get(f"/api/v1/alerts?classroom_id={room}").json()
                    self.assertEqual(len(alerts), 1)
                    self.assertEqual(alerts[0]["kind"], "over_capacity")
                    aid = alerts[0]["id"]
                    self.assertEqual(client.patch(f"/api/v1/alerts/{aid}", json={
                        "status": "acknowledged"
                    }).json()["status"], "acknowledged")
                    client.post(f"/api/v1/classrooms/{room}/occupancy/corrections", json={
                        "occupancy": 0, "reason": "Manual count"
                    })
                    self.assertEqual(client.get("/api/v1/alerts?status=resolved").json()[0]["id"], aid)
                    with Session(api.state.engine) as db:
                        command = db.query(Command).first()
                        command.expires_at = now() - timedelta(seconds=1)
                        db.commit()
                        tick(db, Classroom)
                    kinds = [a["kind"] for a in client.get("/api/v1/alerts?status=open").json()]
                    self.assertIn("command_timeout", kinds)
            finally:
                api.state.engine.dispose()
