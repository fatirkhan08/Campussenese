import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


class ApiTest(unittest.TestCase):
  def test_classroom_and_events(self):
    with tempfile.TemporaryDirectory() as directory:
      api = create_app(f"sqlite:///{Path(directory) / 'test.db'}")
      try:
        with TestClient(api) as client:
          self.check_events(client)
      finally:
        api.state.engine.dispose()

  def check_events(self, client):
    room = client.post("/api/v1/classrooms", json={
        "code": "CS101", "name": "Lab", "capacity": 60
    })
    assert room.status_code == 201
    room_id = room.json()["id"]
    event = {"event_id": "one", "classroom_id": room_id, "event_type": "entry"}
    assert client.post("/api/v1/sensors/events", json=event).json()["occupancy"] == 1
    duplicate = client.post("/api/v1/sensors/events", json=event).json()
    assert duplicate == {"duplicate": True, "occupancy": 1}
    event.update(event_id="two", event_type="exit")
    assert client.post("/api/v1/sensors/events", json=event).json()["occupancy"] == 0
    event.update(event_id="three")
    assert client.post("/api/v1/sensors/events", json=event).json()["occupancy"] == 0
    assert client.get(f"/api/v1/classrooms/{room_id}").json()["occupancy"] == 0
    correction = client.post(f"/api/v1/classrooms/{room_id}/occupancy/corrections",
                             json={"occupancy": 4, "reason": "Manual count"})
    assert correction.status_code == 201
    assert correction.json()["occupancy"] == 4
    assert len(client.get(f"/api/v1/classrooms/{room_id}/sensor-events").json()) == 3
    assert client.post("/api/v1/classrooms", json={
        "code": "CS101", "name": "Lab", "capacity": 60
    }).status_code == 409
