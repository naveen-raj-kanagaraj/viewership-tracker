"""A page that fails says what failed (2 Jan: an update was rolled back for a 500 nobody could explain), and a read the
database stopped is tried once more instead of answering 500."""
import os
import sqlite3
import sys
import tempfile

os.environ.update(SMOKE="1", TRACKER_DB=os.path.join(tempfile.mkdtemp(), "t.db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import scene, web  # noqa: E402

c = web.app.test_client()
n = []


def once(*a):
    n.append(1)
    if len(n) == 1:
        raise sqlite3.OperationalError("interrupted")
    return {"live": []}


scene.live_data = once
assert c.get("/api/scene/live").status_code == 200 and len(n) == 2


def broken(*a):
    raise KeyError("https://x.test/?key=SECRET")


scene.live_data = broken
web._MEMO.clear()
assert c.get("/api/scene/live").status_code == 500
msg = web.PAGE_ERR["/api/scene/live"][1]
assert msg.startswith("KeyError") and "web.py" in msg and "SECRET" not in msg, msg
print("PAGE ERRORS OK")
