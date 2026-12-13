"""Daily data repo push: files by day, private tables left out, marks move only after a push, catch-up in batches,
the local folder holds no blobs, and scripts/restore_datarepo.py rebuilds the rows."""
import gzip, os, subprocess, sys, tempfile, time
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/d.db"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from tracker import store, events, scene, ytextra, datarepo
import restore_datarepo
events._db(); scene._db()
try:
    ytextra._db()
except Exception:
    pass
tmpd = tempfile.mkdtemp()
datarepo.DATA = tmpd
datarepo.WORK = os.path.join(tmpd, "work")
remote = os.path.join(tmpd, "remote.git")
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", remote], check=True)
subprocess.run(["git", "-C", remote, "config", "uploadpack.allowFilter", "true"], check=True)
subprocess.run(["git", "-C", remote, "config", "uploadpack.allowAnySHA1InWant", "true"], check=True)
datarepo.REPO = "file://" + remote
DAY = 86400
now = 1797120000          # 2026-12-13 ~05:30 IST
with store._lock:
    c = store.conn()
    c.executemany("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)",
                  [(now - 3 * DAY + i * 600, "yt:UCa", 100 + i, "BGMI") for i in range(500)])
    c.execute("INSERT INTO ev_ticks VALUES ('pmgc',?,100,2,50,50,0)", (now - DAY,))
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-12-11', 'yt:UCa', 'BGMI', 900)")
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-12-13', 'yt:UCa', 'BGMI', 50)")   # today: later
    c.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT)")
    c.execute("INSERT INTO users (email) VALUES ('a@b.c')")
    c.execute("CREATE TABLE IF NOT EXISTS pw_players (handle TEXT)")
    c.execute("INSERT INTO pw_players VALUES ('someone')")
    c.commit()

# 1) catch-up in batches: 200 rows per run
out = datarepo.run(now, batch=200)
assert out["result"] == "ok", out
assert store.kv_get("datarepo_rowid:sc_samples") == 200 and store.kv_get("datarepo_behind") is True
assert not os.path.exists(datarepo.WORK)                       # nothing kept locally
ls = subprocess.run(["git", "-C", remote, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout.split()
assert "README.md" in ls and "state/schema.sql" in ls, ls
assert any(p.startswith("days/2026-12-10/sc_samples-r1") for p in ls), ls
assert "days/2026-12-11/sc_daily.csv.gz" in ls and not any("2026-12-13/sc_daily" in p for p in ls), ls
assert not any("users" in p or "pw_players" in p or p.endswith("/kv.csv.gz") for p in ls), ls
schema = subprocess.run(["git", "-C", remote, "show", "main:state/schema.sql"], capture_output=True, text=True).stdout
assert "sc_samples" in schema and "users" not in schema and "pw_players" not in schema, schema[:300]
assert datarepo.due(now + 1000) == "catchup"
# 2) catch-up runs only the insert-only tables, until done
n = 0
while store.kv_get("datarepo_behind"):
    out = datarepo.run(now + 1000 + n, batch=200)
    assert out["result"] == "ok", out
    n += 1
assert n == 2 and store.kv_get("datarepo_rowid:sc_samples") == 500, (n, store.kv_get("datarepo_rowid:sc_samples"))
log = subprocess.run(["git", "-C", remote, "log", "--oneline", "main"], capture_output=True, text=True).stdout.splitlines()
assert len(log) == 3, log
# 3) a failed push moves no marks
datarepo.REPO = "file://" + os.path.join(tmpd, "missing.git")
with store._lock:
    c = store.conn()
    c.execute("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)", (now + 100, "yt:UCb", 5, "BGMI"))
    c.commit()
out = datarepo.run(now + 5000, batch=200)
assert out["result"].startswith("failed"), out
assert store.kv_get("datarepo_rowid:sc_samples") == 500
assert datarepo.due(now + 5100) is None                         # after a failure: an hour's pause
datarepo.REPO = "file://" + remote
out = datarepo.run(now + 9000, batch=200)
assert out["result"] == "ok" and store.kv_get("datarepo_rowid:sc_samples") == 501, out
# 4) restore: every sc_samples row back once, private tables absent
clone = os.path.join(tmpd, "clone")
subprocess.run(["git", "clone", "-q", remote, clone], check=True)
dst = os.path.join(tmpd, "restored.db")
counts = restore_datarepo.restore(clone, dst)
assert counts["sc_samples"] == 501 and counts["sc_daily"] == 1, counts
import sqlite3
r = sqlite3.connect(dst)
assert r.execute("SELECT COUNT(*), SUM(viewers) FROM sc_samples").fetchone() == (501, sum(100 + i for i in range(500)) + 5)
assert r.execute("SELECT name FROM sqlite_master WHERE name IN ('users','pw_players')").fetchall() == []
# 5) same rows, same bytes (an unchanged state table adds nothing)
g1, g2 = os.path.join(tmpd, "g1"), os.path.join(tmpd, "g2")
os.makedirs(g1); os.makedirs(g2)
for g in (g1, g2):
    w = datarepo._Gz(g, "state/x", ["a"]); w.row([1]); w.close()
assert open(g1 + "/state__x.csv.gz", "rb").read() == open(g2 + "/state__x.csv.gz", "rb").read()
# 6) the schedule: 01:00-12:00 IST, daily once after 04:30
store.kv_set("datarepo_behind", False)
store.kv_set("datarepo_daily", "2026-12-12")
store.kv_set("datarepo_last", {"result": "ok", "ts": 0})
from datetime import datetime
from tracker.datarepo import IST
t = lambda h, m: datetime(2026, 12, 13, h, m, tzinfo=IST).timestamp()
assert datarepo.due(t(4, 0)) is None and datarepo.due(t(4, 31)) == "daily" and datarepo.due(t(13, 0)) is None
store.kv_set("datarepo_daily", "2026-12-13")
assert datarepo.due(t(6, 0)) is None
print("ok")
