"""Backups: one consistent copy, never started when the disk can't hold it, half-made copies removed; the report zip
stops before the disk fills (28 Nov: 3.8 GB free while a 6.4 GB backup was being made).
Run: python3 tests/test_backup_disk.py"""
import os, sys, tempfile, threading, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/b.db"
os.environ["BACKUP_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sqlite3
from tracker import store, backup, reportzip, events
events._db()
with store._lock:
    c = store.conn()
    c.execute("CREATE TABLE IF NOT EXISTS big (x TEXT)")
    c.executemany("INSERT INTO big VALUES (?)", [("y" * 500,)] * 20000)
    c.commit()
# writes while the copy runs (every few ms) no longer keep restarting it
stop = []
def writer():
    while not stop:
        with store._lock:
            store.conn().execute("INSERT INTO big VALUES ('w')"); store.conn().commit()
        time.sleep(0.005)
th = threading.Thread(target=writer); th.start()
from tracker import ask                                   # the Ask box's counts go in the same backup (4 Dec)
assert ask.DB_PATH.startswith(os.path.dirname(os.environ["TRACKER_DB"]))
ask._count(["u:1"])
open(os.path.join(backup.folder(), "tracker-2026-11-27.db.part"), "w").write("half")
t = time.time(); p = backup.make(); stop.append(1); th.join()
assert time.time() - t < 30 and os.path.exists(p), time.time() - t
assert sqlite3.connect(p).execute("SELECT COUNT(*) FROM big").fetchone()[0] >= 20000
assert not [f for f in os.listdir(backup.folder()) if f.endswith(".part")]           # the half-made copy is gone
ak = [f for f in os.listdir(backup.folder()) if f.startswith("ask-")]
assert ak and sqlite3.connect(os.path.join(backup.folder(), ak[0])).execute("SELECT n FROM usage").fetchone()[0] == 1, ak
# not enough room: refused, nothing written
backup.MARGIN = 1e15
try:
    backup.make(); assert False, "should refuse"
except RuntimeError as e:
    assert "not enough disk" in str(e)
backup.MARGIN = 3e9
# report zip: below the floor it doesn't start, and a build that runs low stops (not sent, tried again later)
reportzip.OUT = tempfile.mkdtemp()
reportzip.MIN_FREE = 1e15
started = []
reportzip.due = lambda now=None: ("weekly", 0, 1, "x", "f")
reportzip.threading = type("T", (), {"Thread": lambda *a, **k: started.append(1) or type("X", (), {"start": lambda s: None})()})
reportzip.tick()
assert not started
try:
    reportzip.build(0, int(time.time()) + 60, "low"); assert False, "should stop"
except RuntimeError as e:
    assert "disk nearly full" in str(e)
assert not os.path.exists(os.path.join(reportzip.OUT, "low.tmp"))
# keep 2 (owner, 28 Nov), whatever the old BACKUP_KEEP says; pruned at start, not only after the next backup
os.environ["BACKUP_KEEP"] = "3"
for d in ("2026-11-25", "2026-11-26", "2026-11-27"):
    open(os.path.join(backup.folder(), f"tracker-{d}.db"), "w").write("x")
backup.prune()
left = sorted(f for f in os.listdir(backup.folder()) if f.startswith("tracker-") and f.endswith(".db"))
assert len(left) == 2 and left[-1] > "tracker-2026-11-27", left
print("BACKUP DISK OK")

# once the GitHub data repo has the data, no more full copies on the server (owner, 16 Dec)
import time as _t
from datetime import datetime as _d
from tracker import backup as _b, store as _s
_s.kv_set("datarepo_last", {"result": "failed: Permission denied (publickey)", "ts": int(_t.time())})
assert not _b.github_has_it()
_s.kv_set("datarepo_last", {"result": "ok", "ts": int(_t.time())})
_s.kv_set("datarepo_daily", _d.utcnow().strftime("%Y-%m-%d"))
_s.kv_set("datarepo_behind", {})
assert _b.github_has_it()
_s.kv_set("datarepo_behind", {"sc_samples": 5})
assert not _b.github_has_it()                          # history not all in GitHub yet: keep the server copy
_s.kv_set("datarepo_behind", {})
_s.kv_set("datarepo_daily", "2026-01-01")
assert not _b.github_has_it()                          # GitHub stopped getting data: copies again
print("GITHUB BACKUP OK")
