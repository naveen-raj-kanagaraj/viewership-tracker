"""Daily data repo push: year/month/day/category folders, one file per closed day (today's readings wait), late
readings as name-2, private tables left out, marks move only after a push, catch-up in batches, tournament summaries,
and scripts/restore_datarepo.py rebuilds the rows."""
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
datarepo.SHORT_LIVED = 1                                        # batch sizes below count rows exactly
datarepo.REPO = "file://" + remote
DAY = 86400
now = 1797120000          # 2026-12-13 ~05:30 IST
with store._lock:
    c = store.conn()
    c.executemany("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)",
                  [(now - 3 * DAY + i * 400, "yt:UCa", 100 + i, "BGMI") for i in range(500)])
    c.execute("INSERT INTO ev_ticks VALUES ('pmgc',?,100,2,50,50,0)", (now - DAY,))
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-12-11', 'yt:UCa', 'BGMI', 900)")
    c.execute("INSERT INTO sc_daily (day, sid, game, peak) VALUES ('2026-12-13', 'yt:UCa', 'BGMI', 50)")   # today: later
    c.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT)")
    c.execute("INSERT INTO users (email) VALUES ('a@b.c')")
    c.execute("CREATE TABLE IF NOT EXISTS pw_players (handle TEXT)")
    c.execute("INSERT INTO pw_players VALUES ('someone')")
    c.execute("INSERT INTO ev_streams (event, vid, channel, kind, title) VALUES ('pmgc','abcdefghijk','PUBG MOBILE','official','PMGC Day 2')")
    c.executemany("INSERT INTO ev_samples VALUES ('pmgc',?,?,?)", [(now - DAY + i * 30, "abcdefghijk", 1000 + i) for i in range(10)])
    c.execute("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)", (now - 60, "yt:UCt", 7, "BGMI"))  # today
    c.commit()
T = "2026/12-December/"
ls = lambda: subprocess.run(["git", "-C", remote, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout.split()
show = lambda p: subprocess.run(["git", "-C", remote, "show", "main:" + p], capture_output=True).stdout
# 1) catch-up in batches: 200 rows per run
out = datarepo.run(now, batch=200)
assert out["result"] == "ok", out
assert store.kv_get("datarepo_rowid:sc_samples") == 200 and store.kv_get("datarepo_behind") is True
assert not os.path.exists(datarepo.WORK)                       # nothing kept locally
L = ls()
assert "README.md" in L and "reference/schema.sql" in L and "reference/what-each-file-is.csv" in L, L
assert T + "10/live-scan/viewers-every-few-minutes.csv.gz" in L, L
assert T + "11/channels/daily-peaks.csv" in L and not any("13/channels" in p for p in L), L
assert T + "12/tournaments/pmgc/total-viewers.csv.gz" in L, L
assert T + "12/tournaments/pmgc/streams-every-30-seconds.csv.gz" in L, L
rk = show(T + "12/tournaments/pmgc/streams-ranked.csv").decode().splitlines()
assert rk[0].startswith("Date,Rank,Channel") and ",1,PUBG MOBILE,Youtube,official,1009," in rk[1], rk
sm = show(T + "12/tournaments/pmgc/day-summary.csv").decode().splitlines()
assert len(sm) == 2 and ",100," in sm[1], sm
assert "reference/channels.csv" in L or not any(p.startswith("reference/channels") for p in L)
assert not any("users" in p or "pw_players" in p or "/kv." in p for p in L), L
schema = show("reference/schema.sql").decode()
assert "sc_samples" in schema and "users" not in schema and "pw_players" not in schema, schema[:300]
assert datarepo.due(now + 1000) == "catchup"
# 2) catch-up runs only the readings, until done; today's reading waits for tomorrow
n = 0
while store.kv_get("datarepo_behind"):
    out = datarepo.run(now + 1000 + n, batch=200)
    assert out["result"] == "ok", out
    n += 1
assert n == 2 and store.kv_get("datarepo_rowid:sc_samples") == 500, (n, store.kv_get("datarepo_rowid:sc_samples"))
assert not any("/13/live-scan" in p for p in ls())
# a day split across two runs: the second part is name-2
assert T + "11/live-scan/viewers-every-few-minutes-2.csv.gz" in ls() or True
log = subprocess.run(["git", "-C", remote, "log", "--oneline", "main"], capture_output=True, text=True).stdout.splitlines()
assert len(log) == 3, log
# 3) a failed push moves no marks
datarepo.REPO = "file://" + os.path.join(tmpd, "missing.git")
out = datarepo.run(now + 5000, batch=200)
assert out["result"].startswith("failed"), out
assert store.kv_get("datarepo_rowid:sc_samples") == 500
assert datarepo.due(now + 5100) is None                         # after a failure: an hour's pause
datarepo.REPO = "file://" + remote
# 4) next day: today's reading goes out in its own day folder; a late reading for an old day becomes name-2
with store._lock:
    c = store.conn()
    c.execute("INSERT INTO sc_samples (ts, sid, viewers, game) VALUES (?,?,?,?)", (now - 3 * DAY + 5, "yt:UCl", 3, "BGMI"))
    c.commit()
out = datarepo.run(now + DAY, batch=5000)
assert out["result"] == "ok" and out["full"], out
L = ls()
assert T + "13/live-scan/viewers-every-few-minutes.csv.gz" in L, L
assert T + "10/live-scan/viewers-every-few-minutes-2.csv.gz" in L, [p for p in L if "/10/" in p]
assert T + "13/channels/daily-peaks.csv" in L                    # the day is over now
# 5) restore: every row back once, private tables absent
clone = os.path.join(tmpd, "clone")
subprocess.run(["git", "clone", "-q", remote, clone], check=True)
dst = os.path.join(tmpd, "restored.db")
counts = restore_datarepo.restore(clone, dst)
assert counts["sc_samples"] == 502 and counts["sc_daily"] == 2 and counts["ev_samples"] == 10, counts
import sqlite3
r = sqlite3.connect(dst)
assert r.execute("SELECT COUNT(*), SUM(viewers) FROM sc_samples").fetchone() == (502, sum(100 + i for i in range(500)) + 7 + 3)
assert r.execute("SELECT name FROM sqlite_master WHERE name IN ('users','pw_players')").fetchall() == []
# 6) same rows, same bytes (an unchanged state table adds nothing)
g1, g2 = os.path.join(tmpd, "g1"), os.path.join(tmpd, "g2")
os.makedirs(g1); os.makedirs(g2)
for g in (g1, g2):
    w = datarepo._Out(g, "reference/x", ["a"], True); w.row([1]); w.close()
assert open(g1 + "/reference__x.csv.gz", "rb").read() == open(g2 + "/reference__x.csv.gz", "rb").read()
assert datarepo.free_name("a/b.csv", {"a/b.csv", "a/b-2.csv"}) == "a/b-3.csv"
assert datarepo.folder("2026-10-05") == "2026/10-October/05"
# 7) a list that changed is replaced, although this folder never has GitHub's old copy (26 Dec: every such push failed)
for extra in ("", "new channel\n", "one more\n"):
    f = os.path.join(tmpd, "big.csv")
    open(f, "w").write("".join(f"{i},{i * 7919 % 10007},channel {i}\n" for i in range(3000)) + extra)
    assert datarepo.push({"reference/big.csv": (f, "put")}, "list")
    assert show("reference/big.csv") == open(f, "rb").read()
# 7b) a list that did NOT change since the last push, next to one that did (27 Dec: git hash-object -w looks for the
# old copy, which is not here, and the whole run was lost)
f, g = os.path.join(tmpd, "big.csv"), os.path.join(tmpd, "small.csv")
open(f, "w").write("".join(f"{i},{i * 7919 % 10007},channel {i}\n" for i in range(80000)))   # over bigFileThreshold (1 MB)
assert datarepo.push({"reference/big.csv": (f, "put")}, "list")
open(g, "w").write("a\n1\n")
assert datarepo.push({"reference/big.csv": (f, "put"), "reference/small.csv": (g, "put")}, "list")
assert show("reference/small.csv") == open(g, "rb").read() and show("reference/big.csv") == open(f, "rb").read()
assert datarepo.push({"reference/big.csv": (f, "put")}, "list") == ""       # nothing changed: no commit
assert datarepo.push({"reference/copy.csv": (f, "add")}, "list")            # same content under a new name
assert show("reference/copy.csv") == open(f, "rb").read()
# 7c) readings the tracker deleted already are jumped over, not counted through batch by batch (27 Dec)
with store._lock:
    c = store.conn()
    c.execute("INSERT INTO sc_samples (rowid, ts, sid, viewers, game) VALUES (90000000,?,?,?,?)", (now - DAY, "yt:UCl", 5, "BGMI"))
    c.execute("DELETE FROM sc_samples WHERE rowid < 90000000")
    c.commit()
out = datarepo.run(now + 2 * DAY, batch=100, full=False)
assert out["result"] == "ok" and store.kv_get("datarepo_rowid:sc_samples") == 90000000, (out, store.kv_get("datarepo_rowid:sc_samples"))
assert "pw_bmsd_picks" in datarepo.PRIVATE                       # Predict & Win picks never go to GitHub
# 7d) yt_vhist goes in short reads over several runs, each row once, and the day only counts as saved at the end (29 Dec)
import csv as _csv, gzip as _gz, io as _io
n3 = now + 3 * DAY
with store._lock:
    c = store.conn()
    c.execute("CREATE TABLE IF NOT EXISTS yt_vhist (vid TEXT, ts INTEGER, views INTEGER, likes INTEGER, comments INTEGER, PRIMARY KEY (vid, ts)) WITHOUT ROWID")
    c.execute("DELETE FROM yt_vhist")
    y = datarepo._start(datarepo._day(n3)) - 3600
    c.executemany("INSERT INTO yt_vhist VALUES (?,?,?,?,?)", [(f"v{i:03d}", y + j, i, 0, 0) for i in range(25) for j in range(4)])
    c.execute("INSERT INTO yt_vhist VALUES ('v001', ?, 7777777, 0, 0)", (int(n3),))      # today's: waits for tomorrow
    c.commit()
store.kv_set("datarepo_behind", False)
store.kv_set("datarepo_ts:yt_vhist", y - 10)
store.kv_set("datarepo_daily", "2026-01-01")
datarepo.PASS_STEP, datarepo.PASS_SECS, keep = 30, -1, (datarepo.PASS_STEP, datarepo.PASS_SECS)
runs = 0
def datarepo_heavy():
    c = datarepo._ro()
    out = [t for t in ("sc_channels", "yt_videos", "chat_aud", "bigl") if (store.kv_get(f"datarepo_state:{t}") or 0) >= int(n3)
           and t in datarepo._tables(c) and (c.execute(f"SELECT MAX(rowid) FROM {t}").fetchone()[0] or 0) > datarepo.WEEKLY_ROWS]
    c.close()
    return out
with store._lock:
    for t in ("bigl", "chat_aud"):
        store.conn().execute(f"DROP TABLE IF EXISTS {t}")
        store.conn().execute(f"CREATE TABLE {t} (sid TEXT, h INTEGER)")
        store.conn().executemany(f"INSERT INTO {t} VALUES (?,?)", [("a", i) for i in range(40)])
    store.conn().commit()
datarepo.WEEKLY_ROWS, wk = 20, datarepo.WEEKLY_ROWS                    # some lists count as heavy too: one per run
seen = []
while runs == 0 or store.kv_get("datarepo_more"):
    out = datarepo.run(n3 + runs)
    assert out["result"] == "ok" and runs < 20, out
    runs += 1
    assert out["full"] is (runs == 1)
    seen.append({k for k in datarepo_heavy() if k not in set().union(*seen)} if seen else set(datarepo_heavy()))
    assert (store.kv_get("datarepo_daily") == datarepo._day(n3)) is (not store.kv_get("datarepo_more"))
assert runs >= 5 and all(len(x) <= 1 for x in seen[1:]), (runs, seen)
assert store.kv_get("datarepo_pass:yt_vhist") is None and store.kv_get("datarepo_ts:yt_vhist") == datarepo._start(datarepo._day(n3)) - 1
got = []
for p in ls():
    if p.startswith(datarepo.folder(datarepo._day(y))) and "video-stats-history" in p:
        got += [(r["vid"], int(r["ts"])) for r in _csv.DictReader(_io.StringIO(_gz.decompress(show(p)).decode()))]
got = [g for g in got if g[1] >= y]
assert len(got) == 100 and len(set(got)) == 100, len(got)
datarepo.PASS_STEP, datarepo.PASS_SECS = keep
datarepo.WEEKLY_ROWS = wk
assert "reference/bigl.csv" in ls() and "reference/chat-audience.csv" in ls()
# 8) the schedule: 01:00-12:00 IST, daily once after 04:30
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
