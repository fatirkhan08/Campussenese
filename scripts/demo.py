"""Run against a local CampusSense server to demonstrate the automation loop."""
import json
import time
import uuid
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def request(path, data=None, method="POST"):
    req = Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
                  headers={"Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def run():
    room = request("/api/v1/classrooms", {
        "code": "DEMO-" + uuid.uuid4().hex[:8], "name": "Demo classroom", "capacity": 60
    })["id"]
    channel = request("/api/v1/channels", {
        "classroom_id": room, "name": "Demo light", "kind": "light", "power_w": 20
    })["id"]
    request(f"/api/v1/classrooms/{room}/automation", {"delay_seconds": 2}, "PUT")

    def event(kind):
        return request("/api/v1/sensors/events", {
            "event_id": str(uuid.uuid4()), "classroom_id": room, "event_type": kind
        })

    def execute():
        commands = request(f"/api/v1/classrooms/{room}/commands/poll")
        for command in commands:
            request(f"/api/v1/commands/{command['id']}/ack")
            request(f"/api/v1/channels/{channel}/state-reports", {
                "is_on": command["desired_on"], "command_id": command["id"]
            })
            print("Simulated light", "ON" if command["desired_on"] else "OFF")

    print("Classroom", room, "entry", event("entry"))
    execute()
    time.sleep(1)
    print("Exit", event("exit"))
    time.sleep(3)
    execute()
    print("Estimated energy", request(f"/api/v1/classrooms/{room}/energy", method="GET"))


if __name__ == "__main__":
    run()
