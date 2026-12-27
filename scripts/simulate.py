import json
import sys
import uuid
from urllib.request import Request, urlopen


def post(path, data):
    request = Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


if __name__ == "__main__":
    room_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    for event_type in ["entry", "entry", "exit", "exit"]:
        result = post("/api/v1/sensors/events", {
            "event_id": str(uuid.uuid4()),
            "classroom_id": room_id,
            "event_type": event_type,
        })
        print(event_type, result)
