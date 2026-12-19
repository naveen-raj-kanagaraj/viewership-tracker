"""Disk emergency: the log is reset even while reads overlap all the time (store.hard_reset, 19 Dec).
Run: python3 tests/test_wal_emergency.py"""
import os, sys, tempfile, threading, time, sqlite3
os.environ["TRACKER_DB"] = tempfile.mkdtemp() + "/a.db"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tracker import store
c = store.main()
c.execute("CREATE TABLE t (a INTEGER, b TEXT)")
with store._lock:
    for i in range(40):
        c.executemany("INSERT INTO t VALUES (?,?)", ((j, "x" * 200) for j in range(5000)))
        c.commit()
wal = lambda: os.path.getsize(store.DB_PATH + "-wal")
assert wal() > 30e6, wal()
stop, errs, reads = [False], [], [0]
def reader(prot):
    while not stop[0]:
        try:
            if prot:
                with store.protected(), store.reading():
                    store.conn().execute("SELECT COUNT(*), SUM(length(b)) FROM t t1").fetchone()
            else:
                with store.reading():
                    store.conn().execute("SELECT COUNT(*) FROM t a, (SELECT 1 FROM t LIMIT 20) b").fetchone()   # ~0.5 s, always one running
            reads[0] += 1
        except sqlite3.Error as e:          # an interrupted read fails once: fine
            errs.append(str(e))
ts = [threading.Thread(target=reader, args=(i == 0,), daemon=True) for i in range(12)]
[t.start() for t in ts]
print("log before readers", round(wal()/1e6)); time.sleep(1); print("log after 1s of reads", round(wal()/1e6))
ck = sqlite3.connect(store.DB_PATH, check_same_thread=False, isolation_level=None)
ck.execute("PRAGMA busy_timeout=200")
assert store.hard_reset(ck), store.EMERG
assert wal() < 1e6 and store.EMERG["result"] == "reset done" and store.EMERG["freed_mb"] > 30, (wal(), store.EMERG)
n0 = reads[0]; time.sleep(1.5)
assert reads[0] > n0, "reads go on after the reset"
with store._lock:                           # writes go on too
    store.main().execute("INSERT INTO t VALUES (1,'y')"); store.main().commit()
stop[0] = True
# the tight check
store.EMERG_FREE_GB = 10 ** 6
assert store._tight()[0] and "free" in store._tight()[1]
store.EMERG_FREE_GB, store.EMERG_WAL_GB = 0, 0.000001
with store._lock:
    store.main().execute("INSERT INTO t VALUES (2,'z')"); store.main().commit()
assert store._tight()[0] and "log" in store._tight()[1]
print("WAL EMERGENCY OK", "interrupted reads:", len(errs))
