import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from app.main import create_app


class DoorwayTest(unittest.TestCase):
    def test_sequences_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            url = f"sqlite:///{Path(directory) / 'doorway.db'}"
            api = create_app(url)
            try:
                with TestClient(api) as client:
                    room = client.post("/api/v1/classrooms", json={
                        "code": "D1", "name": "Doorway", "capacity": 40
                    }).json()["id"]

                    def beam(uid, side, second):
                        return client.post("/api/v1/sensors/doorway", json={
                            "event_id": uid, "classroom_id": room, "beam": side,
                            "occurred_at": f"2026-12-27T10:00:{second:02d}Z"
                        }).json()

                    self.assertEqual(beam("1", "A", 1)["result"], "waiting")
                    self.assertEqual(beam("2", "B", 2)["occupancy"], 1)
                    self.assertTrue(beam("2", "B", 2)["duplicate"])
                    self.assertEqual(beam("3", "B", 3)["result"], "waiting")
                    self.assertEqual(beam("4", "A", 4)["occupancy"], 0)
                    beam("5", "A", 5)
                    self.assertEqual(beam("6", "B", 9)["result"], "waiting")
                    self.assertEqual(beam("7", "A", 8)["result"], "out_of_order")
            finally:
                api.state.engine.dispose()
            restarted = create_app(url)
            try:
                with TestClient(restarted) as client:
                    response = client.post("/api/v1/sensors/doorway", json={
                        "event_id": "8", "classroom_id": room, "beam": "A",
                        "occurred_at": "2026-12-27T10:00:10Z"
                    }).json()
                    self.assertEqual(response["result"], "exit")
                    self.assertEqual(response["occupancy"], 0)
            finally:
                restarted.state.engine.dispose()
