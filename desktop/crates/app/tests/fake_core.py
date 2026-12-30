"""A core for the tests of link.rs: it greets, beats, and then behaves badly.

    fake_core.py freeze|fail NOTES
"""

import json
import os
import socket
import struct
import sys
import threading
import time
from pathlib import Path

mode, notes = sys.argv[1], Path(sys.argv[2])
invitation = json.loads(sys.stdin.readline())
if mode == "fail":
    sys.exit(1)

resume = invitation.get("resume")
before = len(notes.read_text().splitlines()) if notes.exists() else 0
with notes.open("a") as file:
    told = "{chat} {muted} {locked}".format(**resume) if resume else "-"
    file.write(told + "\n")

base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
folder = Path(base) / f"jarvis-{os.getuid()}"
folder.mkdir(mode=0o700, exist_ok=True)
path = folder / f"{invitation['endpoint']}.sock"
server = socket.socket(socket.AF_UNIX)
server.bind(str(path))
server.listen(1)
stream, _ = server.accept()
path.unlink()


def send(kind, name="", id=0, payload=None):
    body = {"kind": kind, "type": name, "id": id, "seq": 0, "payload": payload or {}}
    data = json.dumps(body).encode()
    stream.sendall(struct.pack("<I", len(data)) + data)


size = struct.unpack("<I", stream.recv(4, socket.MSG_WAITALL))[0]
stream.recv(size, socket.MSG_WAITALL)
send("ok", "hello", 1)
examples = Path(__file__).parents[2] / "protocol" / "tests" / "examples.json"
events = json.loads(examples.read_text("utf-8"))["events"]
snapshot = next(one["payload"] for one in events if one["type"] == "snapshot")
snapshot.update(chat_id="chat-1", muted=True, state="listening")
send("event", "snapshot", payload=snapshot)


stuck = threading.Event()


def leave() -> None:
    sys.stdin.read()
    if not stuck.is_set():
        os._exit(0)


threading.Thread(target=leave, daemon=True).start()
beats = 0
while True:
    send("event", "alive")
    beats += 1
    if before < 10 and beats == 3:
        stuck.set()
        time.sleep(600)  # stuck: it no longer hears that the window wants it gone
        break
    time.sleep(0.05)
